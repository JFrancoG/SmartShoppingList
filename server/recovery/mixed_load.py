"""Measure deletion traffic and synchronous writes with two private readiness policies."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
import json
import os
from threading import Barrier, Event
from time import monotonic, monotonic_ns, sleep

from archive import require
from bounded_admission import only_commit, refused_submission
from coordinated_retention import live
from http_deletions import check_response, check_signal, check_status, read_response
from inflight_coverage import Inflight, quiet
import joint_handoff as handoff
from readiness_proxy import Route, router
from registry_load import SESSION, delayed, distribution, elapsed, token, write_pair
from rehearse_wal import denied
from traffic_readiness import live_but_unready, refused, reopen
from witness_recovery import progress


INTERVAL = 0.05
ROUNDS = 20


class MeteredRoute(Route):
    """Only periodic mode consults a cached observation. It never renews it on demand."""

    def __init__(self, path, mode):
        super().__init__(path)
        require(mode in ("request", "periodic"), "unknown readiness policy")
        self.periodic = mode == "periodic"
        self.probes = []
        self.successes = 0
        self.revision = 0

    def sample(self):
        start = monotonic_ns()
        epoch = super().sample()
        self.probes.append(elapsed(start))
        self.successes += int(epoch is not None)
        return epoch

    def withdraw(self):
        with self.lock:
            self.revision += 1
            self.observe(None, 0, 0)

    def cached_request(self, now):
        if not self.open or now >= self.until:
            self.open = False
            return False
        self.forwarded += 1
        return True

    def poll(self, *, request=False):
        if not self.periodic:
            return super().poll(request=request)
        with self.lock:
            if request:
                return self.cached_request(monotonic())
            revision = self.revision
        # The single supervisor never holds the routing lock over HTTP.
        start = monotonic()
        epoch = self.sample()
        with self.lock:
            if revision != self.revision:
                return False
            return self.observe(epoch, start, monotonic())

    def supervise(self, stop):
        while not stop.wait(INTERVAL):
            # A closed route always needs two independent successes to rearm.
            if self.periodic or not self.open:
                self.poll()

    @contextmanager
    def monitoring(self):
        stop = Event()
        with ThreadPoolExecutor(max_workers=1) as pool:
            worker = pool.submit(self.supervise, stop)
            try:
                yield
            finally:
                stop.set()
                worker.result(timeout=2)

    def detect(self):
        # Start from an open route after the fault is verified by PostgreSQL.
        require(self.open and monotonic() < self.until, "expired before detection")
        start = monotonic_ns()
        if self.periodic:
            with self.monitoring():
                while self.open and elapsed(start) < 1000:
                    sleep(0.001)
        else:
            require(not self.poll(request=True), "failed preflight admitted traffic")
        duration = elapsed(start)
        require(not self.open and self.epoch is None and duration < 1000, "missing withdrawal")
        return duration


def request(edge, http, index, barrier):
    receipt = http.second.receipt if index == 2 else http.first.receipt
    path = (SESSION, "deletions/status", "deletions/status", "deletions/cancel")[index]
    args = (token(http, 0), {}) if index == 0 else (None, receipt)
    barrier.wait(timeout=3)
    start = monotonic_ns()
    with edge.send(path, *args) as client:
        status, retry, body = read_response(client)
    duration = elapsed(start)
    require(status in (200, 503) and duration < 5000, "unexpected mixed HTTP result")
    if status == 503:
        check_response(status, 503, retry, body)
    else:
        if index == 0:
            check_signal(body, True)
        else:
            check_status(body, receipt, "prepared" if index == 2 else "accepted")
    return status, duration


def pressure(edge, route, pair, *, breakdown=False):
    db = pair.db
    before = progress(pair.sub), progress(pair.store, handoff.RECEIPTS)
    forwarded = route.forwarded
    route.probes.clear()
    route.successes = 0
    writes, ok, refused_times = [], [], []
    clients_ok = [0] * 4
    samples = []
    limit = int(os.environ.get("SL_READ_POOL_SIZE", "2")) if breakdown else 2
    require(limit in (2, 4), "unsupported Vapor pool size")
    if breakdown:
        route.start_window()
    with ThreadPoolExecutor(max_workers=4) as pool, route.monitoring():
        start = monotonic_ns()
        for _ in range(ROUNDS):
            barrier = Barrier(5)
            clients = [pool.submit(request, edge, pair.http, i, barrier) for i in range(4)]
            barrier.wait(timeout=3)
            tick = monotonic_ns()
            write_pair(db)
            writes.append(elapsed(tick))
            # Use the coordinator connection, outside the measured Vapor pool.
            while True:
                active, total = db.execute("""
                    SELECT count(*) FILTER (WHERE state = 'active'), count(*) FROM pg_stat_activity
                    WHERE datname = current_database() AND application_name = 'deletion_lab'
                """).fetchone()
                require(0 <= active <= total <= limit and total > 0, "unexpected Vapor pool size")
                samples.append(active)
                if all(f.done() for f in clients):
                    break
                sleep(0.002)
            for index, future in enumerate(clients):
                status, duration = future.result()
                clients_ok[index] += int(status == 200)
                (ok if status == 200 else refused_times).append(duration)
            # Same minimum spacing for both policies, even if a burst is refused immediately.
            sleep(max(0, 0.08 - elapsed(tick) / 1000))
        window = elapsed(start)
    detail = {}
    if breakdown:
        # Include the last supervisor response, after both the clients and the poller have joined.
        end = monotonic_ns()
        window = (end - start) / 1_000_000
        detail = dict(clients_ok=clients_ok, diagnostics=route.diagnostics.report(end / 1e9))
        if "SL_READ_POOL_SIZE" in os.environ:
            detail["pool_size"] = limit
    require(progress(pair.sub) > before[0] and progress(pair.store, handoff.RECEIPTS) > before[1],
            "mixed writes failed to reach both registries")
    pair.prepared()
    live(pair.root, db, pair.sub, pair.store, 1, count=2)
    sent = route.forwarded - forwarded
    require(ok and route.successes and len(ok) <= sent <= ROUNDS * 4, "no verified mixed traffic")
    return dict(**detail,
                ok=distribution(ok), refused=distribution(refused_times) if refused_times else None,
                proxy_503=ROUNDS * 4 - sent, vapor_503=sent - len(ok), writes=distribution(writes),
                probes=distribution(route.probes), ready=route.successes,
                active_peak=max(samples), observations=len(samples), window_ms=window,
                http_per_s=ROUNDS * 4000 / window, ok_per_s=len(ok) * 1000 / window)


def outage(edge, route, pair, registry, *, submit=False):
    lost = {"witness": handoff.WITNESS, "receipts": handoff.RECEIPTS}[registry]
    previous = route.epoch
    pair.disconnect(lost)
    if submit:
        # Force the race between a valid sample and the next tick. The cached policy
        # reaches Vapor, whose own coverage check must reject before claiming the challenge.
        require(route.open and monotonic() < route.until, "no live sample at loss")
        before = route.forwarded
        second = pair.http.second
        edge.request("deletions", second.credentials["token"], second.payload, 503)
        require(not route.open and route.forwarded - before == int(route.periodic),
                "wrong layer rejected the submission")
        pair.prepared()
        duration = None
    else:
        duration = route.detect()
    live_but_unready(pair.http)
    refused(edge, route, pair.http)
    restore_sender(edge, route, pair, lost, previous)
    return duration


def restore_sender(edge, route, pair, lost, previous):
    pair.reconnect(lost)
    require(not route.poll() and route.epoch is None, "unverified sender admitted")
    with denied("P5401"):
        pair.probe_lease()
    pair.verify(lost, 2)
    pair.probe_lease()
    pair.prepared()
    reopen(edge, route, pair.http)
    require(route.epoch != previous, "stale epoch after sender replacement")


def stall(edge, route, pair, registry, *, submit=None):
    http, db = pair.http, pair.db
    second = http.second
    before = route.forwarded
    with ExitStack() as stack:
        with delayed(pair.sub, pair.store, registry, 4) as verify:
            start = monotonic_ns()
            if submit is None:
                pending = stack.enter_context(edge.send("deletions", second.credentials["token"], second.payload))
            else:
                pending = submit(stack, edge, route, pair)
            verify(db)
            duration = route.detect()
            live_but_unready(http)
            refused(edge, route, http)
            only_commit(db)
            quiet(pending)
        refused_submission(pending, start)
    # The fair drill also forwards one blocking status read before the queued submission.
    require(route.forwarded == before + 1 + int(submit is not None) and (http.control / "raw-4").is_file(),
            "missing single submission")
    live(pair.root, db, pair.sub, pair.store, 1, count=3)
    live_but_unready(http)
    require(not route.poll() and route.epoch is None, "pending job reopened traffic")
    http.second.withheld()
    return duration


@contextmanager
def exercise(http, db, sub, store, registry, mode):
    pair = Inflight(http, db, sub, store)
    label = f"PASS mixed load, {registry} {mode}"
    with router(http, MeteredRoute(http.path, mode)) as (edge, route):
        reopen(edge, route, http)
        report = pressure(edge, route, pair)
        report.update(registry=registry, mode=mode)
        print(f"{label} mixed HTTP and synchronous writes reconciled", flush=True)
        route.withdraw()
        reopen(edge, route, http)
        with reconcile(edge, route, pair, registry, report, label):
            yield
        print("MIXED_LOAD " + json.dumps(report, sort_keys=True), flush=True)


@contextmanager
def reconcile(edge, route, pair, registry, report, label, *, submit=None):
    http = pair.http
    report["offline_ms"] = outage(edge, route, pair, registry)
    print(f"{label} sender loss fenced traffic and worker", flush=True)
    outage(edge, route, pair, registry, submit=True)
    print(f"{label} recent sample could not authorize a new deletion", flush=True)
    report["busy_ms"] = stall(edge, route, pair, registry, submit=submit)
    print(f"{label} stalled submission drained once without early reopening", flush=True)
    yield
    report["reopen_ms"] = reopen(edge, route, http)
    second = http.second
    check_status(edge.request("deletions/status", body=second.receipt), second.receipt, "accepted")
    for key in ("token", "other"):
        check_signal(edge.request(SESSION, second.credentials[key], {}), True)
    require(not route.lost_reply, "transport loss cannot count as a Vapor refusal")
    print(f"{label} confirmed receipts and sessions restored", flush=True)
