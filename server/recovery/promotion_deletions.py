"""Private handoff of an accepted operation and admission of its successor."""
from contextlib import nullcontext
import hashlib
import os

from archive import publish, require
from evidence_retention import events
from interrupted_deletion import WAITER, wait_signal
import joint_handoff as handoff
from live_deletions import commitment, confirmed
from receipt_continuity import PAIR, READY, compare
from receipt_recovery import bind_grant
from reconcile import refused
from rehearse_wal import denied
import witness
from witness_handoff import grant


def operation_digest(history, job):
    return hashlib.sha256(history + job.bytes).hexdigest()


def pending_digest(index, rows, jobs, confirmations):
    history = commitment(index, rows, 3)
    require(confirmations == [rows[0][:2]], "wrong confirmation boundary")
    require(len(jobs) == 1 and jobs[0][0] == rows[1][1], "different pending account")
    return operation_digest(history, jobs[0][1])


def pending(root, index, db, sub, store):
    require(compare(root, db, db, expected_floor=1) == compare(root, sub, store, expected_floor=1),
            "different pending receipts")
    jobs = db.execute("""
        SELECT j.user_id, j.id FROM account_deletion_jobs j JOIN rehearsal_future f ON f.id = j.user_id
        WHERE f.position = 3 AND j.state = 'accepted' AND j.lease_id IS NULL
    """).fetchall()
    confirmations = db.execute("SELECT position, account FROM local_history.confirmed_jobs").fetchall()
    return pending_digest(index, events(sub), jobs, confirmations)


def accept_before_loss(root, index, db, sub, store, replica, *, http=None):
    handoff.stores(root, sub, store, {handoff.WITNESS, handoff.RECEIPTS})
    handoff.install_lease_guards(db)
    grant(db, handoff.TRIO)
    publish(root / "control/accept-3", b"ready")
    if registry := os.environ.get("SL_REGISTRY_LOAD"):
        from registry_load import physical
        http.lose_response(acceptance=physical(http, db, sub, store, replica, registry))
    elif http:
        http.lose_response()
    wait_signal(root / "control/observed-3")
    digest = pending(root, index, db, sub, store)
    print("PASS promotion deletions, accepted job still unconfirmed on the original writer", flush=True)
    return digest


def unconfirmed(repo, db, n):
    require(not repo.path("control", f"deletions.{n}").exists()
            and not db.execute("SELECT FROM local_history.confirmed_jobs WHERE position = %s", (n,)).fetchall(),
            "premature independent confirmation")


def blocked_lease(db, n):
    with denied("P5403"), db.transaction(force_rollback=True):
        db.execute("""
            UPDATE account_deletion_jobs SET lease_id = gen_random_uuid()
            WHERE user_id = (SELECT id FROM rehearsal_future WHERE position = %s)
        """, (n,))


def check_jobs(db, index, rows, expected):
    # A confirmation for the right position but the wrong operation or device cannot release a purge.
    jobs = db.execute("""
        SELECT c.position, c.account, c.job FROM local_history.confirmed_jobs c
        JOIN account_deletion_jobs j ON j.id = c.job AND j.user_id = c.account
        WHERE j.state = 'accepted' AND j.lease_id IS NULL
          AND ARRAY(SELECT unnest(c.sessions) ORDER BY 1) = ARRAY(
              SELECT token_hash FROM app_sessions WHERE user_id = c.account AND revoked_at IS NOT NULL ORDER BY 1
          )
        ORDER BY c.position
    """).fetchall()
    require(len(jobs) == 3 and [job[:2] for job in jobs] == [row[:2] for row in rows],
            "wrong confirmed operation or sessions")
    require(operation_digest(commitment(index, rows[:2], 3), jobs[1][2]) == expected,
            "changed pending operation")


def interrupt_acceptance(http, db, sub, store, repo, confirm):
    control = repo.root / "control"
    inflight = None
    if os.environ.get("SL_INFLIGHT_COVERAGE") == "1":
        from inflight_coverage import Inflight
        inflight = Inflight(http, db, sub, store)
        inflight.before_claim()
        inflight.before_reply()
    # The witness can advance while receipt apply and the service COMMIT are held.
    with store.transaction():
        store.execute("LOCK TABLE local_history.receipts IN SHARE MODE")
        if not http:
            publish(control / "accept-4", b"ready")
        with http.second.accept() if http else nullcontext() as client:
            witness.wait_until(sub, "SELECT last_id = 4 FROM local_history.cursor_state")
            witness.wait_until(db, "SELECT EXISTS(SELECT 1 " + WAITER + ")")
            refused(lambda: confirm(4), "receipt gap")
            unconfirmed(repo, db, 4)
            if inflight:
                inflight.interrupt(client)
            elif http:
                http.interrupt(db, store, client)
            else:
                require(not (control / "observed-4").exists(), "early client response")
    if http:
        witness.wait_until(store, "SELECT EXISTS (SELECT FROM local_history.receipts WHERE position = 4)")
        if inflight:
            inflight.reconcile()
        else:
            http.second.withheld()
    else:
        wait_signal(control / "observed-4")


def admit(repo, index, db, sub, store, expected, *, http=None):
    root = repo.root
    control = root / "control"

    def blocked(phase, enabled):
        handoff.stores(root, sub, store, enabled)
        publish(control / phase, b"ready")
        if http:
            http.blocked(db)
        wait_signal(control / ("checked-" + phase))
        require(pending(root, index, db, sub, store) == expected, "changed pending operation")

    blocked("offline", set())
    handoff.set_policy(db, PAIR)
    handoff.enable(sub, handoff.WITNESS)
    witness.wait_until(db, """SELECT EXISTS (SELECT FROM local_history.witness_sender)
                                 AND NOT EXISTS (SELECT FROM local_history.receipt_sender)""")
    blocked("witness-only", {handoff.WITNESS})
    handoff.disable(sub, handoff.WITNESS)
    handoff.enable(store, handoff.RECEIPTS)
    witness.wait_until(db, """SELECT NOT EXISTS (SELECT FROM local_history.witness_sender)
                                 AND EXISTS (SELECT FROM local_history.receipt_sender)""")
    blocked("receipts-only", {handoff.RECEIPTS})
    handoff.enable(sub, handoff.WITNESS)
    witness.wait_until(db, READY)
    blocked("unverified", {handoff.WITNESS, handoff.RECEIPTS})
    if http:
        print("PASS HTTP deletions, four admission states returned bounded retryable responses", flush=True)
    print("PASS promotion deletions, admission and worker blocked until sender verification", flush=True)

    senders = handoff.probe_senders(root, db, sub, store)
    refused(lambda: bind_grant(db, (*senders[:2], -1, senders[3])), "unverified sender change")
    require(pending(root, index, db, sub, store) == expected, "changed pending operation")
    bind_grant(db, senders)

    def confirm(n):
        confirmed(repo, index, sub, store, n, db=db, accepting=True)

    with store.transaction(force_rollback=True):
        require(store.execute("DELETE FROM local_history.receipts WHERE position = 3").rowcount == 1,
                "missing handoff fault")
        refused(lambda: confirm(3), "receipt gap")
    if http:
        http.first.withheld()
    unconfirmed(repo, db, 3)
    blocked_lease(db, 3)
    confirm(3)
    print("PASS promotion deletions, original operation confirmed only with both histories", flush=True)

    if http:
        http.prepare_promoted()
    registry = os.environ.get("SL_REGISTRY_LOAD")
    traffic = nullcontext()
    if os.environ.get("SL_SELECTIVE_ADMISSION") == "1":
        from selective_admission import exercise
        traffic = exercise(http, db, sub, store, registry)
    elif mode := os.environ.get("SL_MIXED_LOAD"):
        from mixed_load import exercise
        traffic = exercise(http, db, sub, store, registry, mode)
    elif os.environ.get("SL_TRAFFIC_READINESS") == "1":
        from traffic_readiness import exercise
        traffic = exercise(http, db, sub, store, registry)
    elif registry:
        if os.environ.get("SL_BOUNDED_ADMISSION") == "1":
            from bounded_admission import exercise
        else:
            from registry_load import exercise
        exercise(http, db, sub, store, registry)
    else:
        interrupt_acceptance(http, db, sub, store, repo, confirm)
    with traffic:
        blocked_lease(db, 4)
        refused(lambda: confirmed(repo, index, sub, store, 3, db=db), "different independent evidence")
        confirm(4)
    if http:
        http.finish()
    else:
        publish(control / "confirmed-4", b"ready")
    wait_signal(control / "checked-4")
    if http:
        print("PASS HTTP deletions, both private receipts and four sessions reconciled without duplicate exchange",
              flush=True)
    rows = events(sub)
    with db.transaction(force_rollback=True):
        db.execute("""
            UPDATE local_history.confirmed_jobs SET sessions =
                (SELECT sessions FROM local_history.confirmed_jobs WHERE position = 3) WHERE position = 4
        """)
        refused(lambda: check_jobs(db, index, rows, expected), "wrong confirmed operation or sessions")
    check_jobs(db, index, rows, expected)
    if registry:
        print(f"PASS registry load, {registry} reconciled with one exchange per account", flush=True)
    else:
        print("PASS promotion deletions, delayed receipt held commit and retries exchanged once", flush=True)
    return repo.read("control", "deletions.4").hex()
