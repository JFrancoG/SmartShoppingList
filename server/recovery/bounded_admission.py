"""Bound the deletion queue before database access on the promoted, socket-only lab host."""
from contextlib import ExitStack
import json
from time import monotonic_ns

from archive import publish, require
from coordinated_retention import live
from http_deletions import check_signal, check_status, receive
from inflight_coverage import Inflight, quiet
from interrupted_deletion import WAITER, wait_signal
from registry_load import SESSION, delayed, distribution, elapsed, prepare, sessions, token


STATUS = "deletions/status"


def refused(client, start, *, queued=False):
    receive(client, 503)
    duration = elapsed(start)
    if queued:
        require(1000 <= duration < 2000, "private read missed its admission deadline")
    else:
        require(duration < 750, "overflow waited for the queue")
    return duration


def early_release(http, pair, registry):
    first, second = http.first, http.second
    with http.send(STATUS, body=first.receipt, hold="status") as active:
        wait_signal(http.control / "paused-status")
        # A mutation cannot borrow even the empty waiting position.
        start = monotonic_ns()
        with second.accept() as submission:
            refused(submission, start)
        pair.prepared()
        start = monotonic_ns()
        with http.send(STATUS, body=second.receipt) as queued:
            wait_signal(http.control / "queued-1")
            quiet(active)
            quiet(queued)
            publish(http.control / "resume-status", b"resume")
            check_status(receive(active, 200), first.receipt, "accepted")
            check_status(receive(queued, 200), second.receipt, "prepared")
            resumed = elapsed(start)
            require(resumed < 1000, "private read did not resume inside its budget")
    pair.prepared()
    print(f"PASS bounded admission, {registry} refused mutation intact and resumed one waiting read", flush=True)
    return resumed


def probe_limit(http):
    with http.send(SESSION, token(http, 0), {}, hold="session") as active:
        wait_signal(http.control / "paused-session")
        start = monotonic_ns()
        with http.send(SESSION, token(http, 1), {}) as extra:
            refused(extra, start)
        quiet(active)
        publish(http.control / "resume-session", b"resume")
        check_signal(receive(active, 200), True)


def burst(http):
    # Every socket is opened before reading any reply. All overflow must finish
    # before the one waiting read is refused, while the actual commit is held.
    with ExitStack() as stack:
        pending = []
        for i in range(20):
            start = monotonic_ns()
            path = STATUS if i % 2 == 0 else "deletions/cancel"
            client = stack.enter_context(http.send(path, body=http.first.receipt))
            pending.append((client, start))
        return distribution([refused(client, start) for client, start in pending])


def only_commit(db):
    require(db.execute("SELECT count(*) " + WAITER).fetchone() == (1,), "missing synchronous wait")
    require(db.execute("""
        SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()
          AND application_name = 'deletion_lab' AND state = 'active'
    """).fetchone() == (1,), "another request occupied the reserved connection")


def pressure(http, db, registry, report):
    start = monotonic_ns()
    with http.send(STATUS, body=http.first.receipt) as queued:
        wait_signal(http.control / "queued-2")
        report["overflow_503"] = burst(http)
        quiet(queued)
        only_commit(db)
        report["queued_503"] = refused(queued, start, queued=True)
    print(f"PASS bounded admission, {registry} refused overflow and expired one private read", flush=True)

    # Prove the expired request did not leak the waiting position, or get
    # dispatched later. The second queue must also expire on its own.
    start = monotonic_ns()
    with http.send(STATUS, body=http.first.receipt) as queued:
        wait_signal(http.control / "queued-3")
        probe_limit(http)
        report["free_200"] = sessions(http, 200)
        # A concurrent reader still sees the pre-commit account. A negative
        # session signal from that snapshot would be misleading.
        require(db.execute("""
            SELECT EXISTS (
                SELECT FROM rehearsal_future f JOIN account_deletion_jobs j ON j.user_id = f.id
                JOIN account_deletion_challenges c ON c.job_id = j.id
                JOIN app_sessions s ON s.user_id = f.id
                WHERE f.position = 4 AND j.state = 'prepared' AND c.claimed_at IS NOT NULL
                  AND s.revoked_at IS NULL
                  AND NOT EXISTS (SELECT FROM deleted_session_receipts WHERE token_hash = s.token_hash)
            )
        """).fetchone() == (True,), "missing ambiguous session snapshot")
        http.second.sessions(None)
        quiet(queued)
        only_commit(db)
        report["reused_503"] = refused(queued, start, queued=True)
    print(f"PASS bounded admission, {registry} reserved probes stayed responsive and queue was reusable", flush=True)


def exercise(http, db, sub, store, registry):
    report = prepare(http, db, sub, store, registry)
    pair = Inflight(http, db, sub, store)
    report["resumed_200"] = early_release(http, pair, registry)
    with ExitStack() as stack:
        with delayed(sub, store, registry, 4) as verify:
            start = monotonic_ns()
            acceptance = stack.enter_context(http.second.accept())
            verify(db)
            pressure(http, db, registry, report)
            only_commit(db)
            quiet(acceptance)
            require(not (http.control / "raw-4").exists(), "premature local acceptance")
        report["submit_503"] = refused_submission(acceptance, start)
    require((http.control / "raw-4").is_file(), "missing local acceptance")
    live(http.control.parent, db, sub, store, 1, count=3)
    http.second.withheld()
    http.first.confirmed()
    idle = db.execute("""
        SELECT count(DISTINCT f.position), count(*) FROM account_deletion_jobs j JOIN rehearsal_future f ON f.id = j.user_id
        WHERE f.position IN (3, 4) AND j.state = 'accepted' AND j.lease_id IS NULL
    """).fetchone()
    require(idle == (2, 2), "lost or duplicated deletion")
    print(f"PASS bounded admission, {registry} released permits without confirming the pending deletion", flush=True)
    print("BOUNDED_ADMISSION " + json.dumps(report, sort_keys=True), flush=True)


def refused_submission(client, start):
    receive(client, 503)
    duration = elapsed(start)
    require(duration < 5000, "submission missed the HTTP deadline")
    return duration
