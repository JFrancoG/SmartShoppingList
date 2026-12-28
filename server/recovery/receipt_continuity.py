"""Two independent synchronous subscribers in a disposable, socket-only lab."""
from datetime import timezone
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from archive import private, publish, require
from integrated import isolated
from local import HERE
from origin_loss import NAME, connect, control, source_instance
from pitr_archive import check_root
from reconcile import refused
from rehearse_wal import denied
import witness
from witness_handoff import (check_rows, grant, lose_backup, pin, prepare_backup, restore_confirmed,
                             subscription, trusted)
from witness_recovery import writer

PAIR = "FIRST 2 (loss_witness, loss_receipts)"
READY = """
    SELECT EXISTS (SELECT FROM local_history.witness_sender)
       AND EXISTS (SELECT FROM local_history.receipt_sender)
       AND current_setting('synchronous_commit') = 'remote_apply'
       AND current_setting('synchronous_standby_names') = 'FIRST 2 (loss_witness, loss_receipts)'
"""


def receipts(root):
    path = private(root / "receipts", directory=True)
    return psycopg.connect(host=str(path), port=int(os.environ["SL_RECEIPT_PORT"]), user="vapor_test",
                           dbname="postgres", connect_timeout=5, autocommit=True,
                           password=private(path / "password").read_text().strip())


def receipt_oid(db, *, enabled=True, failover=False):
    rows = db.execute("""
        SELECT s.oid FROM pg_subscription s JOIN pg_subscription_rel r ON r.srsubid = s.oid
        WHERE subname = 'loss_receipts' AND subenabled = %s AND subfailover = %s AND subsynccommit = 'on'
          AND subdbid = (SELECT oid FROM pg_database WHERE datname = current_database())
          AND (SELECT count(*) FROM pg_subscription_rel WHERE srsubid = s.oid) = 1
          AND subslotname = 'loss_receipts' AND subpublications = ARRAY['receipt_events']
          AND srrelid = 'local_history.receipts'::regclass AND srsubstate = 'r'
    """, (enabled, failover)).fetchall()
    require(len(rows) == 1, "wrong receipt subscription")
    return str(rows[0][0]).encode()


def check_store(root, db, *, restarted=False, enabled=True, failover=False):
    isolated(db, root / "receipts")
    require(receipt_oid(db, enabled=enabled, failover=failover) == pin(root, "receipt-oid"),
            "replaced receipt subscription")
    current = witness.identity(db)
    previous = pin(root, "receipt-store")
    if restarted:
        require(previous.split(b"/")[0] == current.split(b"/")[0] and current != previous,
                "unexpected receipt restart")
    else:
        require(current == previous, "untrusted receipts")
    return current


def verify(origin, header, events, proofs, *, expected_floor=0):
    source, last, floor = header
    require(str(source).encode() == origin, "wrong origin")
    require(len(events) == len(proofs), "receipt gap")
    rows = [(n, user) for n, user, _ in events]
    confirmed = check_rows(source, last, floor, rows, expected_floor + len(proofs), expected_floor=expected_floor)
    for (number, user, instant), (position, issuer, value) in zip(events, proofs, strict=True):
        require((number, source) == (position, issuer), "misplaced receipt")
        require(instant.tzinfo is not None, "ambiguous time")
        stamp = instant.astimezone(timezone.utc).replace(tzinfo=None).isoformat(timespec="microseconds")
        expected = hashlib.sha256(f"{source}/{number}/{user}/{stamp}".encode()).digest()
        require(value == expected, "divergent receipt")
    return confirmed


def compare(root, sub, store, *, expected_floor=0):
    with sub.transaction():
        sub.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        header, = sub.execute("SELECT source, last_id, floor_id FROM local_history.cursor_state").fetchall()
        events = sub.execute("""
            SELECT position, account, recorded_at FROM local_history.acceptances ORDER BY position
        """).fetchall()
    proofs = store.execute("""
        SELECT position, source, fingerprint FROM local_history.receipts ORDER BY position
    """).fetchall()
    return len(proofs), verify(pin(root, "origin"), header, events, proofs, expected_floor=expected_floor)


def initialize(root, db, store, *, failover=False):
    password = secrets.token_hex(24)
    passfile = root / "receipts/reader.pass"
    publish(passfile, f"*:*:*:receipt_reader:{password}\n".encode())
    db.execute(sql.SQL("CREATE ROLE receipt_reader LOGIN REPLICATION PASSWORD {}").format(sql.Literal(password)))
    db.execute("""
        GRANT USAGE ON SCHEMA local_history TO receipt_reader;
        GRANT SELECT ON local_history.receipts TO receipt_reader;
        CREATE PUBLICATION receipt_events FOR TABLE local_history.receipts
    """)
    subscribe(store, reader_info(root, "receipt_reader", passfile), create_slot=True, failover=failover)
    publish(root / "control/receipt-oid", receipt_oid(store, failover=failover))
    publish(root / "control/receipt-store", witness.identity(store))


def reader_info(root, role, passfile):
    return make_conninfo(host=str(root / "source"), port=int(os.environ["SL_PORT"]), user=role,
                         dbname=NAME, passfile=str(private(passfile)), application_name="loss_receipts",
                         connect_timeout=3)


def subscribe(store, info, *, create_slot, failover=False):
    store.execute("""
        CREATE SCHEMA local_history;
        CREATE TABLE local_history.receipts (
            position bigint PRIMARY KEY, source uuid NOT NULL, fingerprint bytea NOT NULL
        )
    """)
    store.execute(sql.SQL("""
        CREATE SUBSCRIPTION loss_receipts CONNECTION {} PUBLICATION receipt_events
        WITH (synchronous_commit = 'on', copy_data = true, create_slot = {}, failover = {})
    """).format(sql.Literal(info), sql.Literal(create_slot), sql.Literal(failover)))
    witness.wait_until(store, "SELECT count(*) = 1 AND bool_and(srsubstate = 'r') FROM pg_subscription_rel")


def install_pair(root, db, store, *, failover=False):
    db.execute((HERE / "receipt_guard.sql").read_text())
    origin, = db.execute("SELECT source FROM local_history.cursor_state").fetchone()
    publish(root / "control/origin", str(origin).encode())
    publish(root / "control/source", source_instance(root / "source"))
    witness.subscribe(root, failover=True)
    initialize(root, db, store, failover=failover)
    db.execute(sql.SQL("ALTER SYSTEM SET synchronous_standby_names = {}").format(sql.Literal(PAIR)))
    db.execute("SELECT pg_reload_conf()")
    witness.wait_until(db, READY)
    with witness.connect(root) as sub:
        publish(root / "control/subscription", subscription(sub, True))
        trusted(root, sub, True)
        check_store(root, store, failover=failover)
        require(compare(root, sub, store)[0] == 0, "dirty history")
        grant(db, PAIR)


def start(root):
    source = root / "source"
    with connect(source) as db, receipts(root) as store:
        isolated(store, root / "receipts")
        prepare_backup(root, db)
        install_pair(root, db, store)
        # The deferred check must undo the acceptance and both local writes.
        for change in ["DELETE FROM local_history.receipts",
                       "UPDATE local_history.receipts SET fingerprint = sha256('wrong'::bytea)"]:
            with denied("P5402"), db.transaction():
                db.execute("UPDATE account_deletion_jobs SET accepted_at = now() WHERE state = 'prepared'")
                require(db.execute(change).rowcount == 3, "missing receipt fault")
            require(db.execute("""
                SELECT last_id = 0 AND NOT EXISTS (SELECT FROM local_history.acceptances)
                    AND NOT EXISTS (SELECT FROM local_history.receipts)
                    AND NOT EXISTS (SELECT FROM account_deletion_jobs WHERE accepted_at IS NOT NULL)
                FROM local_history.cursor_state
            """).fetchone() == (True,), "failed transaction persisted")
    print("PASS receipts, two synchronous stores and missing receipt rollback verified", flush=True)


def interrupt(root):
    directory = root / "receipts"
    with writer(root) as db, witness.connect(root) as sub:
        trusted(root, sub, True)
        store = receipts(root)
        try:
            check_store(root, store)
            store.execute("BEGIN")
            store.execute("LOCK TABLE local_history.receipts IN SHARE MODE")
            publish(root / "control/locked", b"ready")
            witness.wait_until(sub, "SELECT last_id = 1 FROM local_history.cursor_state")
            witness.wait_until(store, """
                SELECT EXISTS (SELECT FROM pg_stat_subscription s JOIN pg_locks l ON s.pid = l.pid
                    WHERE s.subname = 'loss_receipts' AND NOT l.granted
                      AND l.relation = 'local_history.receipts'::regclass)
            """)
            witness.wait_until(db, "SELECT EXISTS (SELECT FROM pg_stat_activity WHERE wait_event = 'SyncRep')")
            refused(lambda: compare(root, sub, store), "receipt gap")
            require(not (root / "control/returned").exists(), "early acceptance")
            print("PASS receipts, witness ahead and reply held before receipt apply", flush=True)
            control(directory, "stop")
        finally:
            store.close()
        try:
            witness.wait_until(db, "SELECT NOT EXISTS (SELECT FROM local_history.receipt_sender)")
            require(db.execute("SELECT EXISTS (SELECT FROM pg_stat_activity WHERE wait_event = 'SyncRep')")
                    .fetchone() == (True,), "synchronous wait lost")
            require(not (root / "control/returned").exists(), "accepted during outage")
        finally:
            port = int(os.environ["SL_RECEIPT_PORT"])
            subprocess.run(["pg_ctl", "-D", directory / "db", "-l", directory / "server.log",
                            "-o", f"-h '' -p {port} -k {directory}", "-w", "-t", "45", "start"],
                           capture_output=True, check=True, timeout=55)
        witness.wait_until(db, READY)
        with receipts(root) as store:
            identity = check_store(root, store, restarted=True)
            witness.wait_until(store, "SELECT count(*) = 1 FROM local_history.receipts")
            require(compare(root, sub, store)[0] == 1, "pending receipt lost")
            publish(root / "control/receipt-store", identity, replace=True)
    print("PASS receipts, interrupted subscriber restarted and pending receipt applied", flush=True)


def readmit(root):
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        trusted(root, sub, True)
        check_store(root, store)
        require(compare(root, sub, store)[0] == 1, "duplicate acceptance")
        witness.wait_until(db, READY)
        grant(db, PAIR)
    print("PASS receipts, lost reply reconciled once and stale connection rejected", flush=True)


def lose_writer(root):
    # No final query, drain or checkpoint on the publisher.
    source = root / "source"
    require(source_instance(source) == pin(root, "source"), "writer changed")
    control(source, "stop")
    require(not (source / "db/postmaster.pid").exists(), "writer still running")
    shutil.rmtree(source)
    lose_backup(root)
    publish(root / "control/retired", b"offline")


def crash(root):
    lose_writer(root)
    print("PASS receipts, concurrent acceptances followed by immediate writer loss", flush=True)


def recovery_cut(root, sub, store, expected, *, failover=False):
    require(not (root / "source").exists(), "publisher still present")
    require(not (root / "control/quarantined").exists(), "recovery quarantined")
    trusted(root, sub, True)
    check_store(root, store, failover=failover)
    count, confirmed = compare(root, sub, store)
    require(count == expected, "missing acknowledged deletion")
    return confirmed


def restore(root):
    require(not (root / "source").exists(), "publisher still present")
    with witness.connect(root) as sub, receipts(root) as store:
        trusted(root, sub, True)
        check_store(root, store)
        for change, reason in [
            ("DELETE FROM local_history.receipts WHERE position = 3", "receipt gap"),
            ("DELETE FROM local_history.receipts WHERE position = 2", "receipt gap"),
            ("UPDATE local_history.receipts SET fingerprint = sha256('wrong'::bytea) WHERE position = 1",
             "divergent receipt"),
        ]:
            with store.transaction(force_rollback=True):
                require(store.execute(change).rowcount == 1, "fault not injected")
                refused(lambda: compare(root, sub, store), reason)
        confirmed = recovery_cut(root, sub, store, 3)
    print("PASS receipts, stale incomplete and divergent evidence refused", flush=True)
    restore_confirmed(root, 3, confirmed)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_RECEIPT_CONTINUITY") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong receipt lab")
    actions = {"receipts-start": start, "receipts-interrupt": interrupt, "receipts-readmit": readmit,
               "receipts-crash": crash, "restore": restore}
    actions[sys.argv[1]](root)
