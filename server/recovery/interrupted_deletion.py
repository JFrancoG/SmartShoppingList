"""Interrupt the committing connection only inside the private deletion lab."""
import os
from pathlib import Path
import sys
import time

from archive import publish, require
from origin_loss import NAME
from pitr_archive import check_root
from receipt_continuity import READY, check_store, compare, lose_writer, receipts, recovery_cut, start
from reconcile import refused
import witness
from witness_handoff import trusted
from witness_recovery import writer


# The service and second session can see a local commit. Only the lab coordinator
# can release a particular job after matching both independent histories.
GUARD = """
CREATE TABLE local_history.confirmed_jobs (
    job uuid PRIMARY KEY, position bigint UNIQUE NOT NULL, account uuid UNIQUE NOT NULL,
    sessions text[] NOT NULL CHECK (cardinality(sessions) = 2)
);
CREATE FUNCTION local_history.guard_lease() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT FROM local_history.confirmed_jobs
                   WHERE job = NEW.id AND account = NEW.user_id) THEN
        RAISE EXCEPTION 'awaiting independent receipt' USING ERRCODE = 'P5403';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER require_confirmation BEFORE UPDATE OF lease_id ON account_deletion_jobs
FOR EACH ROW WHEN (NEW.lease_id IS NOT NULL AND NEW.lease_id IS DISTINCT FROM OLD.lease_id)
EXECUTE FUNCTION local_history.guard_lease();
"""
WAITER = """
    FROM pg_stat_activity WHERE datname = current_database() AND backend_type = 'client backend'
      AND application_name = 'deletion_lab'
      AND usename = current_user AND client_addr IS NULL AND wait_event = 'SyncRep'
      AND state = 'active' AND upper(trim(trailing ';' from query)) = 'COMMIT'
"""


def release(db, root, sub, store, expected):
    trusted(root, sub, True)
    check_store(root, store)
    require(db.execute(READY).fetchone() == (True,), "lost synchronous coverage")
    match_cut(expected, compare(root, sub, store), compare(root, db, store))
    confirm_job(db, expected)


def confirm_job(db, expected):
    with db.transaction():
        inserted = db.execute("""
            INSERT INTO local_history.confirmed_jobs
            SELECT j.id, e.position, e.account,
                   ARRAY(SELECT token_hash FROM app_sessions WHERE user_id = e.account AND revoked_at IS NOT NULL)
            FROM local_history.acceptances e
            JOIN account_deletion_jobs j ON j.user_id = e.account
            WHERE e.position = %s AND j.state = 'accepted' AND j.lease_id IS NULL
        """, (expected,)).rowcount
        require(inserted == 1, "wrong pending job")


def match_cut(expected, external, local):
    require(expected > 0 and external[0] == local[0] == expected, "unexpected receipt position")
    require(external[1] == local[1], "different witness history")


def wait_signal(path):
    deadline = time.monotonic() + 30
    while not path.exists():
        require(time.monotonic() < deadline, "client probes timed out")
        time.sleep(0.05)


def interrupt_commit(db, *, disconnect=False):
    # A scalar subquery refuses an ambiguous target before signalling any backend.
    action = "pg_terminate_backend" if disconnect else "pg_cancel_backend"
    result = db.execute(f"SELECT {action}((SELECT pid {WAITER}))").fetchone()
    require(result == (True,), "commit wait not interrupted")


def wait_for_gap(root, db, sub, store, position):
    witness.wait_until(sub, f"SELECT last_id = {position} FROM local_history.cursor_state")
    witness.wait_until(store, """
        SELECT EXISTS (SELECT FROM pg_stat_subscription s JOIN pg_locks l ON s.pid = l.pid
            WHERE s.subname = 'loss_receipts' AND NOT l.granted
              AND l.relation = 'local_history.receipts'::regclass)
    """)
    witness.wait_until(db, "SELECT count(*) = 1 " + WAITER)
    refused(lambda: compare(root, sub, store), "receipt gap")
    require(db.execute("SELECT count(*) FROM local_history.confirmed_jobs").fetchone() == (position - 1,),
            "early release")


def interrupt(root, mode):
    position = {"cancel": 1, "disconnect": 2, "loss": 3}[mode]
    control = root / "control"
    with witness.connect(root) as sub, receipts(root) as store, writer(root) as db:
        trusted(root, sub, True)
        check_store(root, store)
        require(compare(root, sub, store)[0] == position - 1, "wrong initial cut")
        with store.transaction():
            store.execute("LOCK TABLE local_history.receipts IN SHARE MODE")
            publish(control / mode, b"locked")
            wait_for_gap(root, db, sub, store, position)
            if mode == "loss":
                db.close()
                lose_writer(root)
                refused(lambda: recovery_cut(root, sub, store, position), "receipt gap")
                publish(control / "quarantined", b"receipt gap")
                print("PASS interruption, writer lost during pending apply and recovery refused", flush=True)
                return
            interrupt_commit(db, disconnect=mode == "disconnect")
            # The private status lookup takes a row lock. Interrupt that second
            # commit as well, so even its locally visible answer must be gated.
            wait_signal(control / (mode + "-lookup"))
            witness.wait_until(db, "SELECT count(*) = 1 " + WAITER)
            interrupt_commit(db)
            wait_signal(control / (mode + "-checked"))
            refused(lambda: release(db, root, sub, store, position), "receipt gap")
            require(db.execute("""
                SELECT count(*) FROM account_deletion_jobs WHERE state = 'accepted' AND lease_id IS NULL
            """).fetchone() == (1,), "job changed before confirmation")
            print(f"PASS interruption, {mode} local signals withheld and worker blocked", flush=True)
        witness.wait_until(store, f"SELECT count(*) = {position} FROM local_history.receipts")
        release(db, root, sub, store, position)
        print(f"PASS interruption, {mode} reconciled against both subscribers", flush=True)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_INTERRUPTED_DELETION") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong interruption lab")
    mode = sys.argv[1].removeprefix("interruption-")
    if mode == "start":
        start(root)
        with writer(root) as db:
            db.execute(GUARD)
    elif mode == "quarantine":
        with witness.connect(root) as sub, receipts(root) as store:
            refused(lambda: recovery_cut(root, sub, store, 3), "recovery quarantined")
    else:
        interrupt(root, mode)
