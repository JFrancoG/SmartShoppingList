"""Measure private HTTP availability and remote_apply with either registry delayed."""
from contextlib import ExitStack, contextmanager
import json
import select
from time import monotonic_ns

from psycopg import sql

from archive import require
from coordinated_retention import live
from http_deletions import check_signal, check_status, receive
from inflight_coverage import Inflight, quiet
from interrupted_deletion import WAITER
from rehearse_wal import denied
import joint_handoff as handoff
import witness
from witness_recovery import progress


SATURATED = f"""
    SELECT count(*) = 1 FROM pg_stat_activity
    WHERE datname = current_database() AND application_name = 'deletion_lab'
      AND wait_event_type = 'Lock' AND wait_event = 'advisory'
      AND (SELECT pid {WAITER}) = ANY(pg_blocking_pids(pid))
"""
SESSION = "deletion-session-status"


def elapsed(start):
    return (monotonic_ns() - start) / 1_000_000


def distribution(samples):
    ordered = sorted(samples)
    n = len(ordered)
    return dict(n=n, min=ordered[0], p50=ordered[(n - 1) // 2], p95=ordered[(95 * n - 1) // 100], max=ordered[-1])


def write_pair(db):
    # Write both published tables without creating any synthetic extra deletions.
    with db.transaction():
        require(db.execute("UPDATE local_history.cursor_state SET last_id = last_id").rowcount == 1,
                "missing witness cursor")
        require(db.execute("UPDATE local_history.receipts SET fingerprint = fingerprint "
                           "WHERE position = 3").rowcount == 1, "missing receipt")


def baseline(db, sub, store, *, count=20, summarize=distribution):
    previous = progress(sub), progress(store, handoff.RECEIPTS)
    samples = []
    for _ in range(count):
        start = monotonic_ns()
        write_pair(db)
        samples.append(elapsed(start))
    require(progress(sub) > previous[0] and progress(store, handoff.RECEIPTS) > previous[1],
            "replication origins did not advance")
    return summarize(samples)


def token(http, i):
    return http.first.credentials[("token", "other")[i % 2]]


def sessions(http, expected):
    samples = []
    for i in range(20):
        start = monotonic_ns()
        body = http.request(SESSION, token(http, i), {}, expected)
        if expected == 200:
            check_signal(body, True)
        samples.append(elapsed(start))
    return distribution(samples)


def hold(clients):
    sockets = [client.sock for client in clients]
    require(not select.select(sockets, [], [], 0.25)[0], "early reply or closed connection under saturation")


def drain(http, pending, report):
    # Read each reply when ready. An earlier submission may complete last.
    samples = []
    remaining = {client.sock: (client, start, kind) for client, start, kind in pending}
    require(len(remaining) == 22, "missing concurrent HTTP connection")
    while remaining:
        ready, _, _ = select.select(list(remaining), [], [], 5)
        require(ready, "HTTP burst stalled")
        for sock in ready:
            client, start, kind = remaining.pop(sock)
            body = receive(client, 503 if kind == "submit_503" else 200)
            duration = elapsed(start)
            require(duration < 5000, "HTTP deadline exceeded under saturation")
            if kind == "queued_200":
                check_signal(body, True)
                samples.append(duration)
            else:
                report[kind] = duration
                if kind == "status_200":
                    check_status(body, http.first.receipt, "accepted")
                else:
                    require((http.control / "raw-4").is_file(), "missing local acceptance")
    report["queued_200"] = distribution(samples)


@contextmanager
def delayed(sub, store, registry, position):
    # Only the selected subscriber stops applying changes. Keep both senders connected.
    slow, other, table = {
        "witness": (sub, store, "cursor_state"),
        "receipts": (store, sub, "receipts"),
    }[registry]
    advanced = ("SELECT EXISTS (SELECT FROM local_history.receipts WHERE position = {})"
                if registry == "witness" else "SELECT last_id = {} FROM local_history.cursor_state")
    blocked = sql.SQL("""
        SELECT EXISTS (SELECT FROM pg_stat_subscription s JOIN pg_locks l ON s.pid = l.pid
            WHERE s.subname = {} AND NOT l.granted AND l.relation = {}::regclass)
    """).format(sql.Literal("loss_" + registry), sql.Literal("local_history." + table))

    def verify(db):
        witness.wait_until(other, sql.SQL(advanced).format(sql.Literal(position)))
        witness.wait_until(slow, blocked)
        witness.wait_until(db, "SELECT count(*) = 1 " + WAITER)

    with slow.transaction():
        slow.execute(sql.SQL("LOCK TABLE local_history.{} IN SHARE MODE").format(sql.Identifier(table)))
        yield verify
        require(slow.execute(blocked).fetchone() == (True,), "lost subscriber pressure")


@contextmanager
def physical(http, db, sub, store, replica, registry):
    with ExitStack() as stack:
        with delayed(sub, store, registry, 3) as verify:
            client = stack.enter_context(http.first.accept())
            verify(db)
            lsn, = db.execute("SELECT pg_current_wal_flush_lsn()::text").fetchone()
            witness.wait_until(db, sql.SQL("""
                SELECT EXISTS (SELECT FROM pg_stat_replication WHERE application_name = 'handoff_replica'
                    AND state = 'streaming' AND sync_state = 'sync' AND replay_lsn >= {}::pg_lsn)
            """).format(sql.Literal(lsn)))
            require(replica.execute("""
                SELECT pg_is_in_recovery() AND EXISTS (SELECT FROM local_history.receipts WHERE position = 3)
                  AND NOT EXISTS (SELECT FROM local_history.confirmed_jobs WHERE position = 3)
            """).fetchone() == (True,), "missing replay of unconfirmed acceptance")
            require(db.execute("SELECT count(*) " + WAITER).fetchone() == (1,), "physical replay released commit")
            quiet(client)
            print(f"PASS registry load, physical replay could not replace {registry}", flush=True)
        yield client


def saturated(http, db, sub, store, registry, report):
    # The acceptance holds the exclusive account lock until remote_apply. A private
    # status read takes the other connection waiting for that lock in shared mode.
    with ExitStack() as stack:
        with delayed(sub, store, registry, 4) as verify:
            accepted_at = monotonic_ns()
            acceptance = stack.enter_context(http.second.accept())
            verify(db)
            waiting = monotonic_ns()
            report["free_200"] = sessions(http, 200)
            quiet(acceptance)
            print(f"PASS registry load, {registry} delayed while confirmed sessions remained available", flush=True)

            status_at = monotonic_ns()
            status = stack.enter_context(http.send("deletions/status", body=http.first.receipt))
            witness.wait_until(db, SATURATED)
            pending = [(acceptance, accepted_at, "submit_503"), (status, status_at, "status_200")]
            for i in range(20):
                start = monotonic_ns()
                client = stack.enter_context(http.send(SESSION, token(http, i), {}))
                pending.append((client, start, "queued_200"))
            pause = monotonic_ns()
            hold([client for client, _, _ in pending])
            report["pause"] = elapsed(pause)
            require(db.execute(SATURATED).fetchone() == (True,), "pool no longer saturated")
            require(db.execute("SELECT count(*) FROM local_history.confirmed_jobs WHERE position = 4")
                    .fetchone() == (0,), "premature independent confirmation")
            print(f"PASS registry load, {registry} blocked both connections and queued the burst", flush=True)
            released = monotonic_ns()
            report["sync_wait"] = (released - waiting) / 1_000_000
        drain(http, pending, report)
        report["drain"] = elapsed(released)
    require(db.execute("SELECT count(*) " + WAITER).fetchone() == (0,), "commit still waiting")
    live(http.control.parent, db, sub, store, 1, count=3)
    http.second.withheld()
    http.first.sessions(True)
    print(f"PASS registry load, {registry} drained without releasing the unconfirmed job", flush=True)


def prepare(http, db, sub, store, registry):
    lost = {"witness": handoff.WITNESS, "receipts": handoff.RECEIPTS}[registry]
    pair = Inflight(http, db, sub, store)
    report = dict(registry=registry, transaction=baseline(db, sub, store), healthy_200=sessions(http, 200))
    live(http.control.parent, db, sub, store, 1, count=2)
    print(f"PASS registry load, {registry} baseline advanced both independent histories", flush=True)
    pair.disconnect(lost)
    report["offline_503"] = sessions(http, 503)
    http.request("deletions", http.second.credentials["token"], http.second.payload, 503)
    pair.prepared()
    start = monotonic_ns()
    pair.reconnect(lost)
    with denied("P5401"):
        pair.probe_lease()
    pair.verify(lost, 2)
    pair.probe_lease()
    pair.prepared()
    http.second.sessions(False)
    report["readmission"] = elapsed(start)
    print(f"PASS registry load, {registry} outage fenced requests and worker until verified readmission", flush=True)
    return report


def exercise(http, db, sub, store, registry):
    report = prepare(http, db, sub, store, registry)
    saturated(http, db, sub, store, registry, report)
    print("REGISTRY_LOAD " + json.dumps(report, sort_keys=True), flush=True)
