"""Fixed-rate shopping and deletion traffic on one disposable promoted Vapor host."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from hashlib import sha256
import json
import os
import secrets
from time import monotonic, sleep
from uuid import uuid4

from archive import require
from availability import LocalHTTP
import burst_order
from coordinated_retention import live
from fast_rearm import Rearm
import group_load
from host_latency import measure, percentiles
from http_deletions import check_response, check_signal, check_status, read_response
import joint_handoff as handoff
from link_delay import delayed_link
from load_generator import Attempt, Expired, executors, timings
from read_control import control as read_control, measure_pool
import read_wait
from readiness_proxy import router
from registry_load import SESSION, token, write_pair
from selective_admission import SelectiveRoute
from service_objectives import CONTROL_PREFIX, CROSS_SECONDS, ORDER, PHASES, TARGETS, schedule, summarize
from traffic_readiness import reopen
from witness_recovery import progress


def batch(name):
    item = dict(name=name, quantity=None, store={"newName": "Casa"})
    return dict(operationId=str(uuid4()), items=[item])


class Household:
    """An authenticated writer and a different member observing the same store."""

    def __init__(self, http, db):
        self.path = http.path
        self.group = uuid4()
        self.users = []
        self.writer, self.reader = (secrets.token_urlsafe(32) for _ in range(2))
        with db.transaction():
            for key in (self.writer, self.reader):
                user, grant = uuid4(), uuid4()
                self.users.append(user)
                db.execute("INSERT INTO users(id,apple_subject) VALUES (%s,%s)", (user, str(user)))
                if key == self.writer:
                    db.execute("""
                        INSERT INTO groups(id,name,creator_user_id,administrator_user_id)
                        VALUES (%s,'Casa',%s,%s)
                    """, (self.group, user, user))
                db.execute("UPDATE users SET group_id = %s WHERE id = %s", (self.group, user))
                db.execute("INSERT INTO group_memberships(group_id,user_id) VALUES (%s,%s)", (self.group, user))
                db.execute("""
                    INSERT INTO apple_grants(id,user_id,encrypted_refresh_token,key_version,last_validated_at)
                    VALUES (%s,%s,''::bytea,'test',now())
                """, (grant, user))
                db.execute("""
                    INSERT INTO app_sessions(id,user_id,apple_grant_id,token_hash,expires_at)
                    VALUES (gen_random_uuid(),%s,%s,%s,now()+interval '1 day')
                """, (user, grant, sha256(key.encode()).hexdigest()))
        self.seed = batch("Arroz")
        self.original = self.call(self.seed)
        self.store = self.original["items"][0]["storeId"]
        self.verify(db, [])

    def call(self, payload=None, *, timing=None):
        headers = {"Authorization": "Bearer " + (self.writer if payload else self.reader),
                   "X-SmartList-Contract": "0.6", "Content-Type": "application/json"}
        base = f"/v1/groups/{self.group}/"
        with closing(LocalHTTP(self.path)) as client:
            data = json.dumps(payload) if payload else None
            if timing is not None:
                timing.dispatch()
            if payload:
                client.request("POST", base + "item-batches", data, headers)
            else:
                client.request("GET", base + "stores?state=active", headers=headers)
            status, _, body = read_response(client, timing=timing)
        require(status == (201 if payload else 200), f"unexpected shopping HTTP {status}")
        if payload:
            require(len(body["items"]) == 1 and body["items"][0]["name"] == payload["items"][0]["name"],
                    "wrong item created")
            return body
        stores = body["stores"]
        require(len(stores) == 1 and stores[0]["id"] == self.store, "wrong shared store")
        return stores[0]["pendingItemCount"]

    def verify(self, db, names):
        rows = db.execute("SELECT name FROM items WHERE group_id = %s AND status = 'pending'",
                          (self.group,)).fetchall()
        require(sorted(row[0] for row in rows) == sorted(["Arroz", *names]), "lost or duplicated shared item")
        require(self.call() == len(rows), "reader did not observe every committed item")
        receipts = db.execute("""
            SELECT count(*) FROM mutation_receipts WHERE group_id = %s AND user_id = %s AND status = 201
        """, (self.group, self.users[0])).fetchone()
        require(receipts == (len(rows),), "missing or duplicated shopping receipt")

    def retire(self, db, count):
        # Preserve the original exact survivor checks on every physical restore.
        with db.transaction():
            for table, expected in (("mutation_receipts", count), ("items", count), ("stores", 1),
                                    ("group_memberships", 2)):
                deleted = db.execute(f"DELETE FROM {table} WHERE group_id = %s", (self.group,))
                require(deleted.rowcount == expected, "unexpected shopping fixture size")
            for table in ("app_sessions", "apple_grants"):
                deleted = db.execute(f"DELETE FROM {table} WHERE user_id = ANY(%s)", (self.users,))
                require(deleted.rowcount == 2, "unexpected synthetic credentials")
            db.execute("UPDATE users SET group_id = NULL WHERE id = ANY(%s)", (self.users,))
            db.execute("DELETE FROM groups WHERE id = %s", (self.group,))
            require(db.execute("DELETE FROM users WHERE id = ANY(%s)", (self.users,)).rowcount == 2,
                    "incomplete shopping fixture cleanup")


def deletion(edge, http, op, cycle, phase, timing):
    if op == "session":
        path, key, payload = SESSION, token(http, cycle), {}
    else:
        prepared = op == "status" and cycle % 2
        path, key = "deletions/" + op, None
        payload = (http.second if prepared else http.first).receipt
    with edge.send(path, key, payload, phase=phase, timing=timing) as client:
        status, retry, body = read_response(client, timing=timing)
    if status == 503:
        check_response(status, 503, retry, body)
        return "refused"
    check_response(status, 200, retry, body)
    if op == "session":
        check_signal(body, True)
    else:
        check_status(body, payload, "prepared" if prepared else "accepted")
    return "ok"


def request(due, op, cycle, home, edge, http, phase=None, timing=None):
    if timing is None and monotonic() - due >= 1:
        return "missed", None
    try:
        if timing is not None:
            timing.begin()
        outcome = "ok"
        if op == "read":
            require(1 <= home.call(timing=timing) <= 50, "invalid pending count")
        elif op == "add":
            home.call(batch(f"Producto {cycle}"), timing=timing)
        elif op == "replay":
            require(home.call(home.seed, timing=timing) == home.original, "non-idempotent batch retry")
        else:
            outcome = deletion(edge, http, op, cycle, phase, timing)
    except Expired:
        return "missed", None
    # Keep the existing objective inclusive of client wait and response validation.
    return outcome, (monotonic() - due) * 1000


def window(pair, edge, route, seconds, fast, link=None, generator=None, pool_size=None):
    # A store has 50 slots, one occupied by the replay seed. Keep the four
    # historical households for short and 15 s runs. A 20 s run needs five.
    homes = [Household(pair.http, pair.db) for _ in range(5 if seconds == CROSS_SECONDS else 4)]
    before = progress(pair.sub), progress(pair.store, handoff.RECEIPTS)
    reopen(edge, route, pair.http)
    route.start_window()
    route.rearm = Rearm(fast, trace=seconds == CROSS_SECONDS)
    forwarded = route.forwarded
    probes, ready = len(route.probes), route.successes
    requests, writes = [], []
    trace = generator == "reserved" and os.environ.get("SL_READ_WAIT") == "1"
    profile = os.environ.get("SL_GROUP_PROFILE")
    if profile is not None:
        require(trace and pool_size in (2, 4) and len(homes) == group_load.GROUPS
                and profile in group_load.ALL_PROFILES and os.environ.get("SL_LINK_MS") == "10",
                "invalid shopping group experiment")
    order = os.environ.get("SL_BURST_ORDER")
    mapping = None
    if order is not None:
        burst_order.check_options(order, profile, pool_size, int(os.environ["SL_CROSS_LEG"]))
        mapping = burst_order.permutation(profile, order)
    arrivals = []
    ordinals = defaultdict(int)
    assigned = defaultdict(list)
    reads = defaultdict(list)
    with (executors(generator) as clients, ThreadPoolExecutor(1) as writer,
          read_wait.observers(pair, tuple(PHASES), seconds, trace, pool_size or 2,
                              detail=profile is not None) as launch, route.monitoring()):
        start = monotonic()
        if launch:
            activity, checkout = launch(start)
        for offset, phase, cycle, op in schedule(seconds):
            due = start + offset
            sleep(max(0, due - monotonic()))
            if op == "add":
                writes.append(writer.submit(measure, write_pair, pair.db) if link is not None
                              else writer.submit(write_pair, pair.db))
            index = cycle % len(homes)
            if profile and op == "read":
                ordinals[cycle] += 1
                ordinal = ordinals[cycle]
                if mapping and phase == "stress":
                    ordinal = mapping[ordinal - 1]
                index = group_load.destination(profile, cycle, ordinal)
            home = homes[index]
            attempt = read_wait.ReadAttempt if trace and op == "read" else Attempt
            if mapping and phase == "stress":
                if op == "read":
                    attempt = burst_order.TimedRead
                elif op in ("add", "replay"):
                    attempt = burst_order.TimedWrite
            timing = attempt(due) if generator else None
            future = clients[op].submit(request, due, op, cycle, home, edge, pair.http, phase, timing)
            requests.append((phase, cycle, op, offset, future, timing, index))
        sleep(max(0, start + seconds * len(PHASES) - monotonic()))
        durations = [write.result() for write in writes]
        if link is not None:
            link["writes"] = percentiles([ms for _, ms in durations])
        results, added = defaultdict(list), defaultdict(list)
        samples = defaultdict(list)
        for phase, cycle, op, offset, future, timing, index in requests:
            result = future.result()
            if timing is not None:
                samples[phase, op].append((result[0], timing.sample(result[0])))
            if mapping and phase == "stress" and op in ("read", "add", "replay"):
                arrivals.append((cycle, op, index, result[0], getattr(timing, "arrival", None)))
            if profile and op == "read":
                assigned[phase].append((cycle, index, result[0]))
            if trace and op == "read" and result[0] == "ok":
                reads[phase].append(timing.read)
            results[phase, op].append((*result, (offset % seconds) * 1000))
            if op == "add" and result[0] == "ok":
                added[index].append(f"Producto {cycle}")
    # All clients and the supervisor have drained. Exclude both the warm-up and the final rearm.
    stats = route.diagnostics
    timing = route.rearm.report(stats, route.probes[probes:])
    if route.rearm.trace:
        timing["hints"] = route.rearm.hints()
    route.rearm = None
    diagnostics = dict(proxy=dict(stats.proxy), server=dict(stats.server), withdrawals=dict(stats.withdrawals),
                       probes=dict(stats.probes), checks=len(route.probes) - probes, ready=route.successes - ready,
                       forwarded=route.forwarded - forwarded)
    rows = {}
    for phase in PHASES:
        rows[phase] = {}
        for op in TARGETS:
            row = summarize(phase, op, results[phase, op])
            row["reasons"] = dict(stats.by_phase.get((phase, op), {}))
            if generator:
                row["client"] = timings(samples[phase, op])
            if trace and op == "read":
                groups = group_load.summarize(profile, assigned[phase],
                                              ordinals=mapping if phase == "stress" else None) if profile else None
                row["read_wait"] = read_wait.aggregate(
                    reads[phase], activity.result()[phase], checkout.result()[phase], pool_size,
                    groups=groups)
            rows[phase][op] = row
    require(not route.lost_reply and diagnostics["ready"], "lost HTTP response or missing periodic probe")
    require(progress(pair.sub) > before[0] and progress(pair.store, handoff.RECEIPTS) > before[1],
            "sustained writes did not reach both registries")
    pair.prepared()
    live(pair.root, pair.db, pair.sub, pair.store, 1, count=2)
    for i, home in enumerate(homes):
        home.verify(pair.db, added[i])
        home.retire(pair.db, 1 + len(added[i]))
    route.withdraw()
    reopen(edge, route, pair.http)
    return rows, diagnostics, timing, burst_order.summarize(order, arrivals) if mapping else None


def compare(pair, registry, fair, *, focused=None):
    seconds = 15 if os.environ.get("SL_SUSTAINED") == "1" else 1
    leg = os.environ.get("SL_CROSS_LEG")
    if leg:
        seconds = CROSS_SECONDS
    # The long runs use separate labs to stay within the promoted server deadline.
    variants = [os.environ.get("SL_FAST_REARM") == "1"] if seconds > 1 else [False, True]
    if registry == "receipts":
        variants.reverse()
    generator = os.environ.get("SL_GENERATOR")
    pool_size = None
    if "SL_READ_POOL_SIZE" in os.environ:
        pool_size = int(os.environ["SL_READ_POOL_SIZE"])
        require(pool_size in (2, 4), "invalid connection limit")
        control = measure_pool(pair, registry, [Household(pair.http, pair.db) for _ in range(pool_size)])
    delay = os.environ.get("SL_LINK_MS")
    with (delayed_link(pair, registry, int(delay)) if delay is not None else nullcontext()) as link:
        for fast in variants:
            for mode in ORDER[registry]:
                policy = fair if mode == "fair" else SelectiveRoute
                with router(pair.http, policy(pair.http.path)) as (edge, route):
                    phases, diagnostics, timing, arrivals = window(
                        pair, edge, route, seconds, fast, link, generator, pool_size)
                    report = dict(registry=registry, mode=mode, seconds=seconds, phases=phases,
                                  diagnostics=diagnostics, rearm=timing)
                    if arrivals is not None:
                        report["arrivals"] = arrivals
                    if pool_size is not None:
                        report["pool"] = control
                    if generator:
                        report["generator"] = generator
                    if link is not None:
                        report["latency"] = link
                    if leg:
                        report["leg"] = int(leg)
                    print(("FAST_LOAD " if fast else "SERVICE_LOAD ") + json.dumps(report, sort_keys=True), flush=True)
        if focused is not None:
            require(link is not None and seconds == 1, "invalid prepared cancellation profile")
            for mode in ORDER[registry]:
                policy = fair if mode == "fair" else SelectiveRoute
                for pressure in ("occupied", "queued"):
                    with router(pair.http, policy(pair.http.path)) as (edge, route):
                        evidence = focused(edge, route, pair, registry, mode, pressure, link["rtt_ms"])
                    print(CONTROL_PREFIX + json.dumps(evidence, sort_keys=True), flush=True)
    if os.environ.get("SL_READ_CONTROL") == "1":
        read_control(pair, registry, [Household(pair.http, pair.db) for _ in range(2)])
    print(f"PASS service load, {registry} shared items, replays and deletion evidence reconciled", flush=True)
