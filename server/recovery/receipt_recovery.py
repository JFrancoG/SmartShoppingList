"""Rebuild one lost receipt subscriber in the disposable, single-writer lab."""
import os
from pathlib import Path
import secrets
import shutil
import sys
from threading import Event, Thread

from psycopg import sql

from archive import private, publish, require
from integrated import isolated
from origin_loss import NAME, control
from pitr_archive import check_root
from receipt_continuity import (PAIR, READY, check_store, compare, lose_writer, reader_info, receipt_oid,
                                receipts, recovery_cut, start, subscribe)
from reconcile import refused
import witness
from witness_handoff import grant, pin, reject_commit, restore_confirmed, trusted
from witness_recovery import boot_subscriber, checkpoint, evidence, progress, writer

OFFLINE = """
    SELECT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name = 'loss_receipts'
        AND slot_type = 'logical' AND database = current_database() AND plugin = 'pgoutput'
        AND NOT active AND NOT temporary AND invalidation_reason IS NULL
        AND restart_lsn IS NOT NULL AND confirmed_flush_lsn IS NOT NULL)
"""
SEEDING = """
    SELECT EXISTS (SELECT FROM pg_stat_replication r JOIN pg_replication_slots s ON r.pid = s.active_pid
        WHERE s.slot_name = 'loss_receipts' AND r.usename = 'receipt_builder'
          AND r.application_name = 'loss_receipts' AND r.state = 'streaming' AND r.sync_state = 'sync')
"""


def provision_builder(root, db):
    # This reader may seed the replacement but never matches the admission view.
    password = secrets.token_hex(24)
    publish(root / "control/builder.pass", f"*:*:*:receipt_builder:{password}\n".encode())
    db.execute(sql.SQL("CREATE ROLE receipt_builder LOGIN REPLICATION PASSWORD {}").format(sql.Literal(password)))
    db.execute("""
        GRANT USAGE ON SCHEMA local_history TO receipt_builder;
        GRANT SELECT ON local_history.receipts TO receipt_builder
    """)


def setup(root):
    start(root)
    with writer(root) as db:
        provision_builder(root, db)
        db.execute("""
            CREATE TRIGGER guard_receipt_lease BEFORE UPDATE OF lease_id ON account_deletion_jobs
            FOR EACH ROW WHEN (OLD.state = 'accepted' AND NEW.lease_id IS DISTINCT FROM OLD.lease_id
                               AND NEW.lease_id IS NOT NULL)
            EXECUTE FUNCTION local_history.require_receipts()
        """)


def confirmed(root, count):
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        trusted(root, sub, True)
        check_store(root, store)
        require(db.execute(READY).fetchone() == (True,), "missing synchronous store")
        require(compare(root, sub, store) == compare(root, sub, db), "different receipt history")
        checkpoint(root, db, sub, count)


def lose(root):
    confirmed(root, 2)
    directory = private(root / "receipts", directory=True)
    with writer(root) as db:
        control(directory, "stop")
        require(not (directory / "db/postmaster.pid").exists(), "receipt store still running")
        witness.wait_until(db, OFFLINE)
        shutil.rmtree(directory)
        reject_commit(db)
    print("PASS receipt recovery, original store destroyed after two confirmed deletions", flush=True)


def check_history(sealed, local, external):
    require(len(sealed) == 32 and local == external == sealed, "unconfirmed deletion history")


def survivors(root, db, sub, sealed):
    require(not (root / "control/quarantined").exists(), "recovery quarantined")
    trusted(root, sub, True)
    check_history(sealed, evidence(db, 2), evidence(sub, 2))
    # Verify the original receipts still held by the writer against the independent
    # events, including their original times. Never invent a missing receipt.
    require(compare(root, sub, db)[0] == 2, "wrong receipt count")


def replacement(previous, candidate):
    old_system, _, old_boot = previous.partition(b"/")
    system, _, boot = candidate.partition(b"/")
    require(old_system.isdigit() and system.isdigit() and old_boot and boot, "invalid receipt identity")
    require(old_system != system, "original receipt store returned")


def validate(root, db, sub, store):
    isolated(store, root / "receipts")
    replacement(pin(root, "receipt-store"), witness.identity(store))
    survivors(root, db, sub, pin(root, "confirmed-2"))
    require(compare(root, sub, store)[0] == 2, "wrong receipt count")


def change_reader(root, db, store, *, ready=READY):
    password = secrets.token_hex(24)
    destination = root / "receipts/reader.pass"
    publish(destination, f"*:*:*:receipt_reader:{password}\n".encode())
    db.execute(sql.SQL("ALTER ROLE receipt_reader PASSWORD {}").format(sql.Literal(password)))
    info = reader_info(root, "receipt_reader", destination)
    store.execute(sql.SQL("ALTER SUBSCRIPTION loss_receipts CONNECTION {}").format(sql.Literal(info)))
    witness.wait_until(db, ready)
    db.execute("ALTER ROLE receipt_builder NOLOGIN NOREPLICATION PASSWORD NULL")
    private(root / "control/builder.pass").unlink()


def rebuild(root):
    require(not (root / "receipts").exists(), "old receipt directory present")
    with writer(root) as db, witness.connect(root) as sub:
        require(db.execute(OFFLINE).fetchone() == (True,), "missing or active receipt slot")
        refused(lambda: survivors(root, db, sub, pin(root, "confirmed-1")), "unconfirmed deletion history")
        survivors(root, db, sub, pin(root, "confirmed-2"))
        with db.transaction(force_rollback=True):
            require(db.execute("DELETE FROM local_history.receipts WHERE position = 1").rowcount == 1,
                    "missing source receipt fault")
            refused(lambda: compare(root, sub, db), "receipt gap")
        reject_commit(db)
        boot_subscriber(root / "receipts", int(os.environ["SL_RECEIPT_PORT"]), replacement=True)
        with receipts(root) as store:
            isolated(store, root / "receipts")
            identity = witness.identity(store)
            replacement(pin(root, "receipt-store"), identity)
            info = reader_info(root, "receipt_builder", root / "control/builder.pass")
            subscribe(store, info, create_slot=False)
            witness.wait_until(db, SEEDING)
            oid = receipt_oid(store)
            reject_commit(db)
            validate(root, db, sub, store)
            for change, reason in [
                ("DELETE FROM local_history.receipts WHERE position = 2", "receipt gap"),
                ("UPDATE local_history.receipts SET fingerprint = sha256('wrong'::bytea) WHERE position = 1",
                 "divergent receipt"),
            ]:
                with store.transaction(force_rollback=True):
                    require(store.execute(change).rowcount == 1, "fault not injected")
                    refused(lambda: validate(root, db, sub, store), reason)
            print("PASS receipt recovery, stale checkpoint and incomplete or divergent copies refused", flush=True)
            change_reader(root, db, store)
            reject_commit(db)
            validate(root, db, sub, store)
            require(identity == witness.identity(store) and oid == receipt_oid(store), "replacement changed")
            publish(root / "control/candidate", identity)
            publish(root / "control/candidate-oid", oid)
    print("PASS receipt recovery, reseeded with retained slot and rotated reader still fenced", flush=True)


def probe(db, subscriber, open_writer, *, name):
    # Exercise remote_apply without changing the recorded event or creating a job.
    table, query = {
        "loss_receipts": ("receipts", "UPDATE local_history.receipts SET fingerprint = fingerprint "
                                     "WHERE position = (SELECT min(position) FROM local_history.receipts)"),
        "loss_witness": ("cursor_state", "UPDATE local_history.cursor_state SET last_id = last_id"),
    }[name]
    before = progress(subscriber, name)
    done = Event()

    def update():
        with open_writer() as connection:
            if connection.execute(query).rowcount == 1:
                done.set()

    with subscriber.transaction():
        subscriber.execute(sql.SQL("LOCK TABLE local_history.{} IN SHARE MODE").format(sql.Identifier(table)))
        Thread(target=update, daemon=True).start()
        witness.wait_until(subscriber, sql.SQL("""
            SELECT EXISTS (SELECT FROM pg_stat_subscription s JOIN pg_locks l ON s.pid = l.pid
                WHERE s.subname = {} AND NOT l.granted AND l.relation = {}::regclass)
        """).format(sql.Literal(name), sql.Literal("local_history." + table)))
        witness.wait_until(db, sql.SQL("""
            SELECT EXISTS (SELECT FROM pg_stat_activity WHERE wait_event = 'SyncRep' AND query = {})
        """).format(sql.Literal(query)))
        require(not done.is_set(), "commit returned too early")
    require(done.wait(30), "commit did not resume")
    require(progress(subscriber, name) > before, "probe not applied by subscriber")


def bind_grant(db, expected):
    with db.transaction():
        grant(db, PAIR)
        actual = db.execute("""
            SELECT sender, connected, receipt_pid, receipt_start FROM local_history.admission
        """).fetchall()
        require(actual == [expected], "unverified sender change")


def admit(root):
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        validate(root, db, sub, store)
        require(db.execute(READY).fetchone() == (True,), "missing synchronous store")
        reject_commit(db)
        senders, = db.execute("""
            SELECT w.pid, w.backend_start, r.pid, r.backend_start
            FROM local_history.witness_sender w CROSS JOIN local_history.receipt_sender r
        """).fetchall()
        probe(db, store, lambda: writer(root), name="loss_receipts")
        # A different sender must roll back the entire grant, including the witness.
        refused(lambda: bind_grant(db, (*senders[:2], -1, senders[3])), "unverified sender change")
        reject_commit(db)
        validate(root, db, sub, store)
        require(witness.identity(store) == pin(root, "candidate")
                and receipt_oid(store) == pin(root, "candidate-oid"), "replacement changed")
        publish(root / "control/receipt-oid", receipt_oid(store), replace=True)
        publish(root / "control/receipt-store", witness.identity(store), replace=True)
        check_store(root, store)
        bind_grant(db, senders)
    print("PASS receipt recovery, replacement held synchronous commit before readmission", flush=True)


def retire(root):
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        trusted(root, sub, True)
        check_store(root, store)
        check_history(pin(root, "confirmed-3"), evidence(db, 3), evidence(sub, 3))
        require(compare(root, sub, store)[0] == 3, "missing final receipt")
    lose_writer(root)
    refused(lambda: writer(root), "no surviving writer")
    print("PASS receipt recovery, third acceptance and resumed worker followed by writer loss", flush=True)


def restore(root):
    with witness.connect(root) as sub, receipts(root) as store:
        history = recovery_cut(root, sub, store, 3)
        require(evidence(sub, 3) == pin(root, "confirmed-3"), "changed final history")
    restore_confirmed(root, 3, history)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_RECEIPT_RECOVERY") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong receipt recovery lab")
    actions = {"recover-receipts-start": setup, "recover-receipts-first": lambda r: confirmed(r, 1),
               "recover-receipts-lose": lose, "recover-receipts-rebuild": rebuild,
               "recover-receipts-admit": admit, "recover-receipts-confirm": lambda r: confirmed(r, 3),
               "recover-receipts-retire": retire, "restore": restore}
    actions[sys.argv[1]](root)
