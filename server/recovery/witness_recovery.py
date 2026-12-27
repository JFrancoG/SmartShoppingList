"""Restart and replace one disposable subscriber while the original writer survives."""
from datetime import timezone
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

from psycopg import sql
from psycopg.conninfo import make_conninfo

from archive import private, publish, require
from integrated import isolated
from local import Cluster, state
from monitor import witness_checks
from origin_loss import NAME, connect, control, source_instance
from pitr_archive import check_root
from reconcile import fingerprint, refused
import witness
from witness_handoff import (check_rows, digest, grant, lose_backup, pin, prepare_backup,
                             reject_commit, restore_backup, subscription, trusted)

STREAMING = "SELECT EXISTS (SELECT FROM local_history.witness_sender)"
OFFLINE = """
    SELECT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name = 'loss_witness'
        AND database = current_database() AND plugin = 'pgoutput' AND failover AND NOT active
        AND NOT temporary AND invalidation_reason IS NULL AND restart_lsn IS NOT NULL
        AND confirmed_flush_lsn IS NOT NULL)
"""


def check_candidate(previous, candidate, old_subscription, new_subscription, *, replacement):
    old_system, old_boot = previous.split(b"/")
    system, boot = candidate.split(b"/")
    if replacement:
        require(system != old_system, "old witness returned")
    else:
        require(system == old_system and boot != old_boot, "not a restart")
        require(old_subscription == new_subscription, "replaced subscription")


def proof(origin, rows, expected, *, floor=0):
    # Include the original event times. Resynchronization must not renew retention.
    history = check_rows(origin, expected, floor, [(n, user) for n, user, _ in rows], expected,
                         expected_floor=floor)
    require(all(time.tzinfo is not None for _, _, time in rows), "ambiguous event time")
    times = [time.astimezone(timezone.utc).isoformat() for _, _, time in rows]
    return fingerprint([history.hex(), times])


def evidence(db, expected, *, expected_floor=0, corrupt=False):
    with db.transaction(force_rollback=corrupt):
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        if corrupt:
            require(db.execute("UPDATE local_history.acceptances SET account = gen_random_uuid() WHERE position = %s",
                               (expected_floor + 1,)).rowcount == 1, "missing event fault")
        return read_evidence(db, expected, expected_floor=expected_floor)


def read_evidence(db, expected, *, expected_floor):
    """Read inside the caller's repeatable-read transaction, including fault injections."""
    header, = db.execute("SELECT source, last_id, floor_id FROM local_history.cursor_state").fetchall()
    origin, last, floor = header
    require(last == expected and floor == expected_floor, "unexpected cursor")
    rows = db.execute("""
        SELECT position, account, recorded_at FROM local_history.acceptances ORDER BY position
    """).fetchall()
    return proof(origin, rows, expected, floor=floor)


def require_confirmation(observed, expected):
    require(observed == expected, "unconfirmed history")


def writer(root):
    require((root / "source/db/postmaster.pid").is_file(), "no surviving writer")
    require(source_instance(root / "source") == pin(root, "source"), "writer changed")
    return connect(root / "source")


def progress(sub, name="loss_witness"):
    position, = sub.execute("""
        SELECT COALESCE(pg_replication_origin_progress('pg_' || oid::text, true), '0/0') - '0/0'::pg_lsn
        FROM pg_subscription WHERE subname = %s
    """, (name,)).fetchone()
    return position


def synced(db, sub):
    witness.wait_until(db, STREAMING)
    before = progress(sub)
    witness.check_synchronous_wait(Cluster(), db, sub)
    witness.wait_until(db, STREAMING)
    require(progress(sub) > before, "subscriber did not apply probe")


def start(root):
    source = root / "source"
    with connect(source) as db:
        prepare_backup(root, db)
        witness.subscribe(root, failover=True)
        with witness.connect(root) as sub:
            isolated(sub, root / "witness")
            synced(db, sub)
            require(digest(db, 0) == digest(sub, 0), "unexpected initial history")
            publish(root / "control/source", source_instance(source))
            publish(root / "control/subscription", subscription(sub, True))
            trusted(root, sub, True)
            grant(db, "loss_witness")
    print("PASS witness recovery, encrypted snapshot and synchronous witness ready", flush=True)


def check_prefix(origin, rows, previous):
    require(proof(origin, rows[:-1], len(rows) - 1) == previous, "previous confirmation changed")


def checkpoint(root, db, sub, count):
    trusted(root, sub, True)
    isolated(sub, root / "witness")
    require(not any(witness_checks(root, state(db)).values()), "witness alarm")
    observed = evidence(sub, count)
    require_confirmation(evidence(db, count), observed)
    if count > 1:
        rows = sub.execute("""
            SELECT position, account, recorded_at FROM local_history.acceptances ORDER BY position
        """).fetchall()
        check_prefix(state(db)["source"], rows, pin(root, f"confirmed-{count - 1}"))
    jobs = db.execute("""
        SELECT user_id FROM account_deletion_jobs WHERE state = 'accepted' AND accepted_at IS NOT NULL
        ORDER BY accepted_at
    """).fetchall()
    require(len(jobs) == count and jobs == sub.execute("""
        SELECT account FROM local_history.acceptances ORDER BY position
    """).fetchall(), "wrong accepted accounts")
    publish(root / "control" / f"confirmed-{count}", observed)


def outage(root, count):
    directory = root / "witness"
    with writer(root) as db:
        with witness.connect(root) as sub:
            checkpoint(root, db, sub, count)
        control(directory, "stop")
        require(not (directory / "db/postmaster.pid").exists(), "witness still running")
        witness.wait_until(db, OFFLINE)
        if count == 2:
            shutil.rmtree(private(directory, directory=True))
        reject_commit(db)
        require(evidence(db, count) == pin(root, f"confirmed-{count}"), "offline acceptance")
    if count == 1:
        print("PASS witness recovery, stopped witness and refused unconfirmed commit", flush=True)
    else:
        print("PASS witness recovery, original witness destroyed after two confirmations", flush=True)


def boot(root, replacement):
    boot_subscriber(root / "witness", int(os.environ["SL_WITNESS_PORT"]), replacement)


def boot_subscriber(directory, port, replacement):
    if replacement:
        directory.mkdir(mode=0o700)
        publish(directory / "password", (secrets.token_hex(24) + "\n").encode())
        subprocess.run(["initdb", "-D", directory / "db", "--locale=C", "--encoding=UTF8",
                        "--auth=scram-sha-256", "--pwfile", directory / "password", "-U", "vapor_test"],
                       capture_output=True, check=True, timeout=60)
    private(directory / "db", directory=True)
    subprocess.run(["pg_ctl", "-D", directory / "db", "-l", directory / "server.log",
                    "-o", f"-h '' -p {port} -k {directory}", "-w", "-t", "45", "start"],
                   capture_output=True, check=True, timeout=55)


def seed_replacement(root, sub):
    cluster = Cluster()
    require(cluster.socket == (root / "source").resolve(), "unexpected publisher")
    info = make_conninfo(host=str(cluster.socket), port=cluster.port, user="loss_reader",
                         passfile=str(private(cluster.socket / "replication.pass")), dbname=NAME,
                         connect_timeout=3, application_name="loss_witness")
    # Copy both tables into the empty cluster, retaining the publisher's slot.
    witness.initialize(sub, info, failover=True, create_slot=False)


def rotate_reader(root, db):
    # The replacement must reconnect using a fresh credential before admission.
    password = secrets.token_hex(24)
    db.execute(sql.SQL("ALTER ROLE loss_reader PASSWORD {}").format(sql.Literal(password)))
    publish(root / "source" / "replication.pass", f"*:*:*:loss_reader:{password}\n".encode(), replace=True)


def recover(root, count):
    replacement = count == 2
    expected = pin(root, f"confirmed-{count}")
    with writer(root) as db:
        require(db.execute(OFFLINE).fetchone() == (True,), "missing or active slot")
        current = evidence(db, count)
        if replacement:
            refused(lambda: require_confirmation(current, pin(root, "confirmed-1")), "unconfirmed history")
        require_confirmation(current, expected)
        reject_commit(db)
        boot(root, replacement)
        with witness.connect(root) as sub:
            isolated(sub, root / "witness")
            refused(lambda: trusted(root, sub, True), "untrusted witness")
            refused(lambda: witness_checks(root, state(db)), "untrusted witness")
            if replacement:
                seed_replacement(root, sub)
            witness.wait_until(db, STREAMING)
            reject_commit(db)
            identity = witness.identity(sub)
            oid = subscription(sub, True)
            check_candidate(pin(root, "witness"), identity, pin(root, "subscription"), oid, replacement=replacement)
            refused(lambda: require_confirmation(evidence(sub, count, corrupt=True), expected),
                    "unconfirmed history")
            require_confirmation(evidence(sub, count), expected)
            if replacement:
                rotate_reader(root, db)
            synced(db, sub)
            require(witness.identity(sub) == identity and subscription(sub, True) == oid, "candidate changed")
            require_confirmation(evidence(db, count), expected)
            require_confirmation(evidence(sub, count), expected)
            publish(root / "control/subscription", oid, replace=True)
            publish(root / "control/witness", identity, replace=True)
            trusted(root, sub, True)
            require(not any(witness_checks(root, state(db)).values()), "unhealthy candidate")
            grant(db, "loss_witness")
    if replacement:
        print("PASS witness recovery, replacement reseeded from verified writer and readmitted", flush=True)
    else:
        print("PASS witness recovery, restarted subscriber revalidated before retry", flush=True)


def confirm(root):
    with writer(root) as db, witness.connect(root) as sub:
        checkpoint(root, db, sub, 3)
        publish(root / "control/accepted", digest(sub, 3))
    print("PASS witness recovery, three receipts and three witnessed acceptances verified", flush=True)


def retire(root):
    with writer(root) as db, witness.connect(root) as sub:
        trusted(root, sub, True)
        require(evidence(db, 3) == evidence(sub, 3) == pin(root, "confirmed-3"), "changed final history")
    source = root / "source"
    require(source_instance(source) == pin(root, "source"), "writer changed")
    control(source, "stop")
    require(not (source / "db/postmaster.pid").exists(), "writer still running")
    shutil.rmtree(source)
    lose_backup(root)
    refused(lambda: writer(root), "no surviving writer")


def restore(root):
    with witness.connect(root) as sub:
        trusted(root, sub, True)
        require_confirmation(evidence(sub, 3), pin(root, "confirmed-3"))
    restore_backup(root, 3)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_WITNESS_RECOVERY") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong recovery lab")
    actions = {"recover-witness-start": start, "recover-witness-stop": lambda r: outage(r, 1),
               "recover-witness-restart": lambda r: recover(r, 1), "recover-witness-lose": lambda r: outage(r, 2),
               "recover-witness-rebuild": lambda r: recover(r, 2), "recover-witness-confirm": confirm,
               "retire": retire, "restore": restore}
    actions[sys.argv[1]](root)
