"""Reconcile a lost deletion COMMIT from an isolated promoted replica, never from a client retry."""
import os
from pathlib import Path
import sys

from archive import publish, require
from interrupted_deletion import GUARD, confirm_job, wait_for_gap
from joint_handoff import (RECEIPTS, WITNESS, coverage, disable, enable, history, probe_senders,
                           promoted, redirect, restore, set_policy, start, stores, subscribers)
from origin_loss import NAME, connect, eligible, promote, source_instance
from pitr_archive import check_root
from receipt_continuity import PAIR, READY, compare, receipts, recovery_cut, verify
from receipt_recovery import bind_grant, check_history
from reconcile import fingerprint, refused
import witness
from witness_handoff import destroy_source, lose, pin, reject_commit
from witness_recovery import check_prefix, checkpoint, evidence, progress, writer

BOTH = {WITNESS, RECEIPTS}


def setup(root):
    start(root)
    with writer(root) as db:
        db.execute(GUARD)


def first(root):
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        stores(root, sub, store, BOTH)
        checkpoint(root, db, sub, 1)
        history(root, db, sub, store, 1)
        confirm_job(db, 1)
    print("PASS pending, first deletion independently confirmed", flush=True)


def job_proof(rows, accepted):
    require(len(rows) == 1, "ambiguous operation")
    job, account, secret_hash, sessions, revoked, event = rows[0]
    require(job and account and secret_hash and len(sessions) == len(set(sessions)) == 2
            and all(sessions), "invalid operation")
    require(revoked == (2 if accepted else 0) and event == (account if accepted else None),
            "different acceptance or sessions")
    return fingerprint([str(job), str(account), secret_hash, sorted(sessions)])


def operation(db, *, accepted):
    rows = db.execute("""
        SELECT j.id, j.user_id, j.secret_hash, array_agg(s.token_hash),
               count(*) FILTER (WHERE s.revoked_at IS NOT NULL),
               (SELECT account FROM local_history.acceptances WHERE position = 2)
        FROM account_deletion_jobs j JOIN app_sessions s ON s.user_id = j.user_id
        WHERE j.state = %s AND (j.accepted_at IS NOT NULL) = %s AND j.lease_id IS NULL
        GROUP BY j.id
    """, ("accepted" if accepted else "prepared", accepted)).fetchall()
    return job_proof(rows, accepted)


def interrupt(root):
    control = root / "control"
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        stores(root, sub, store, BOTH)
        history(root, db, sub, store, 1)
        publish(control / "operation", operation(db, accepted=False))
        with store.transaction():
            store.execute("LOCK TABLE local_history.receipts IN SHARE MODE")
            publish(control / "loss", b"locked")
            wait_for_gap(root, db, sub, store, 2)
            # No final query, drain or checkpoint on the publisher.
            db.close()
            destroy_source(root)
            publish(control / "quarantined", evidence(sub, 2))
            # Stop the blocked worker before unlocking so that the original sender
            # cannot complete the delayed apply from buffered data.
            with receipts(root) as admin:
                admin.execute("ALTER SUBSCRIPTION loss_receipts DISABLE")
                # DISABLE alone can leave a worker waiting for this transaction's lock.
                # Only interrupt the subscriber blocked by our own private test session.
                stopped = admin.execute("""
                    SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_subscription
                    WHERE subname = 'loss_receipts' AND %s = ANY(pg_blocking_pids(pid))
                """, (store.info.backend_pid,)).fetchall()
                require(stopped in ([], [(True,)]), "unexpected receipt worker")
                witness.wait_until(admin, "SELECT NOT EXISTS (SELECT FROM pg_stat_subscription WHERE pid IS NOT NULL)")
            disable(sub, WITNESS)
            refused(lambda: compare(root, sub, store), "receipt gap")
    print("PASS pending, writer lost in SyncRep with second receipt unapplied", flush=True)


def check_pending(root, db, sub):
    check_history(pin(root, "quarantined"), evidence(db, 2), evidence(sub, 2))
    origin, = sub.execute("SELECT source FROM local_history.cursor_state").fetchone()
    rows = sub.execute("""
        SELECT position, account, recorded_at FROM local_history.acceptances ORDER BY position
    """).fetchall()
    check_prefix(origin, rows, pin(root, "confirmed-1"))
    require(operation(db, accepted=True) == pin(root, "operation"), "changed pending operation")
    require(compare(root, sub, db)[0] == 2, "missing local proof")
    require(db.execute("SELECT position FROM local_history.confirmed_jobs").fetchall() == [(1,)],
            "premature confirmation")


def isolated_promotion(root):
    target = root / "target"
    with connect(target) as standby, witness.connect(root) as sub, receipts(root) as store:
        subscribers(root, sub, store, set())
        witness.wait_until(standby, """
            SELECT NOT EXISTS (SELECT FROM pg_stat_wal_receiver)
                AND pg_last_wal_replay_lsn() >= pg_last_wal_receive_lsn()
        """)
        eligible(standby, root, pin(root, "standby"))
        coverage(standby, sub, store)
        check_pending(root, standby, sub)
        require(store.execute("SELECT position FROM local_history.receipts").fetchall() == [(1,)],
                "unexpected receipt prefix")
        # Validate even the surviving first receipt before allowing isolated replay.
        compare_prefix(root, sub, store)
        refused(lambda: stores(root, sub, store, set()), "recovery quarantined")
        promote(standby, target)
        publish(root / "control/promoted", source_instance(target))
    print("PASS pending, isolated promotion covered the exact operation and both origins", flush=True)


def compare_prefix(root, sub, store):
    source, = sub.execute("SELECT source FROM local_history.cursor_state").fetchone()
    events = sub.execute("SELECT position, account, recorded_at FROM local_history.acceptances WHERE position = 1")
    proofs = store.execute("SELECT position, source, fingerprint FROM local_history.receipts")
    verify(pin(root, "origin"), (source, 1, 0), events.fetchall(), proofs.fetchall())


def reconnect(root):
    with promoted(root) as db, witness.connect(root) as sub, receipts(root) as store:
        subscribers(root, sub, store, set())
        check_pending(root, db, sub)
        refused(lambda: compare(root, sub, store), "receipt gap")
        before = progress(store, RECEIPTS)
        redirect(root, db, sub, WITNESS, "loss_reader")
        redirect(root, db, store, RECEIPTS, "receipt_reader")
        set_policy(db, PAIR)
        enable(sub, WITNESS)
        enable(store, RECEIPTS)
        witness.wait_until(db, READY)
        witness.wait_until(store, "SELECT count(*) = 2 FROM local_history.receipts")
        require(progress(store, RECEIPTS) > before, "no replay from promoted writer")
        subscribers(root, sub, store, BOTH)
        check_pending(root, db, sub)
        require(compare(root, sub, store)[0] == 2, "receipt not applied")
        refused(lambda: recovery_cut(root, sub, store, 2, failover=True), "recovery quarantined")
    print("PASS pending, original subscription replayed receipt without lifting quarantine", flush=True)


def validate(root, db, sub, store):
    subscribers(root, sub, store, BOTH)
    require(db.execute(READY).fetchone() == (True,), "missing synchronous store")
    check_pending(root, db, sub)
    require(compare(root, sub, store)[0] == 2, "missing external proof")


def admit_job(db, expected, senders):
    with db.transaction():
        db.execute("LOCK TABLE account_deletion_jobs, app_sessions IN SHARE ROW EXCLUSIVE MODE")
        require(operation(db, accepted=True) == expected, "changed pending operation")
        bind_grant(db, senders)
        confirm_job(db, 2)


def reconcile(root):
    with promoted(root) as db, witness.connect(root) as sub, receipts(root) as store:
        refused(lambda: stores(root, sub, store, BOTH), "recovery quarantined")
        for change, reason in [
            ("DELETE FROM local_history.receipts WHERE position = 2", "receipt gap"),
            ("UPDATE local_history.receipts SET fingerprint = sha256('wrong'::bytea) WHERE position = 2",
             "divergent receipt"),
        ]:
            with store.transaction(force_rollback=True):
                require(store.execute(change).rowcount == 1, "fault not injected")
                refused(lambda: validate(root, db, sub, store), reason)
        reject_commit(db)
        print("PASS pending, stale grant and missing or divergent proofs refused", flush=True)
        validate(root, db, sub, store)
        senders = probe_senders(root, db, sub, store)
        expected = pin(root, "operation")
        refused(lambda: admit_job(db, pin(root, "confirmed-1"), senders), "changed pending operation")
        refused(lambda: admit_job(db, expected, (0, *senders[1:])), "unverified sender change")
        reject_commit(db)
        validate(root, db, sub, store)
        admit_job(db, expected, senders)
        (root / "control/quarantined").rename(root / "control/reconciled")
    print("PASS pending, verified senders and original job admitted together", flush=True)


def final(root):
    with promoted(root) as db, witness.connect(root) as sub, receipts(root) as store:
        stores(root, sub, store, BOTH)
        check_history(pin(root, "reconciled"), evidence(db, 2), evidence(sub, 2))
        require(db.execute("""
            SELECT c.position FROM local_history.confirmed_jobs c JOIN account_deletion_jobs j ON j.id = c.job
            WHERE j.state = 'completed' AND j.lease_id IS NULL ORDER BY c.position
        """).fetchall() == [(1,), (2,)], "unfinished jobs")
        publish(root / "control/confirmed-2", pin(root, "reconciled"))
        publish(root / "control/accepted", history(root, db, sub, store, 2))
    print("PASS pending, original status recovered and worker finished once", flush=True)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_PENDING_HANDOFF") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong pending handoff lab")
    phase = sys.argv[1].removeprefix("pending-")
    {"start": setup, "first": first, "loss": interrupt, "promote": isolated_promotion,
     "reconnect": reconnect, "reconcile": reconcile, "final": final, "lose": lose, "restore": restore}[phase](root)
