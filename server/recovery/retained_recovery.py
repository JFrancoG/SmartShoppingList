"""Rebuild one subscriber after verified expiry, with the original writer still alive."""
import os
from pathlib import Path
import shutil
import sys

from psycopg import sql

from archive import Archives, private, publish, require
from dual_loss import OTHER, PINS, SLOT, check_identity, check_original, subscriber
from evidence_retention import CONTROLS, check_files, cluster, events, inventory, journals, senders, verify_live
from integrated import isolated
import joint_handoff as joint
from origin_loss import NAME, connect, control
from pitr_archive import check_root
from receipt_continuity import compare, reader_info, receipt_oid, receipts, subscribe
from receipt_recovery import SEEDING, change_reader, check_history, probe, provision_builder
from reconcile import fingerprint, refused
import vault
import witness
from witness_handoff import grant, pin, reject_commit, subscription
from witness_recovery import (STREAMING, boot_subscriber, evidence, progress, read_evidence, rotate_reader,
                              seed_replacement, writer)

# The preceding retention drill committed this boundary. Never derive it from a replacement.
FLOOR, LAST = 1, 2
TEMPORARY = {"quarantined", "dated-proof", "slot-progress", "candidate"}
RECEIPT_READY = "SELECT EXISTS (SELECT FROM local_history.receipt_sender)"


def history(db):
    return evidence(db, LAST, expected_floor=FLOOR)


def check_slot(rows, minimum):
    require(len(rows) == 1 and rows[0][0] and rows[0][0] >= minimum > 0, "missing or rewound slot")


def original_slot(db, lost, minimum):
    rows = db.execute("""
        SELECT confirmed_flush_lsn - '0/0'::pg_lsn FROM pg_replication_slots
        WHERE slot_name = %s AND database = current_database() AND plugin = 'pgoutput'
          AND slot_type = 'logical' AND failover AND NOT active AND NOT temporary
          AND invalidation_reason IS NULL AND restart_lsn IS NOT NULL
    """, (SLOT[lost],)).fetchall()
    check_slot(rows, minimum)


def retained(root, sub, store):
    count, proof = compare(root, sub, store, expected_floor=FLOOR)
    require(count == LAST - FLOOR and proof == pin(root, "retained"), "unexpected retained prefix")


def check_backup(root, archives, db):
    name = vault.latest(root)
    inventory(root, archives, {name})
    snapshot, _ = archives.snapshot(name)
    require(snapshot["last"] == FLOOR, "wrong retained backup")
    for path in journals(root, name):
        exported, _ = archives.read(path)
        require(exported["floor"] == FLOOR and exported["rows"] == [], "expired vault evidence")
    current, _ = archives.read(archives.journal)
    require(current["floor"] == FLOOR, "wrong journal floor")
    cutoff = pin(root, "origin").decode() + f":{LAST}"
    require(archives.coverage(snapshot, cutoff) == [account for _, account, _ in events(db)],
            "different replay accounts")


def outage(root, lost):
    with cluster(root) as nodes, Archives() as archives:
        db, replica, sub, store = nodes
        check_files(root / "control", CONTROLS | {"retained"})
        require(verify_live(root, nodes, FLOOR, LAST) == pin(root, "retained"), "changed retention cut")
        check_backup(root, archives, db)
        dated = history(db)
        check_history(dated, history(replica), history(sub))
        if lost == "receipts":
            provision_builder(root, db)
        before = progress(sub if lost == "witness" else store, SLOT[lost])
        require(before > 0, "unconfirmed subscriber")
        # Do not stop a subscriber until its last durable position has reached the original slot.
        witness.wait_until(db, sql.SQL("""
            SELECT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name = {} AND active AND failover
                           AND confirmed_flush_lsn - '0/0'::pg_lsn >= {})
        """).format(sql.Literal(SLOT[lost]), sql.Literal(before)))
        publish(root / "control/slot-progress", str(int(before)).encode())
        publish(root / "control/dated-proof", dated)
        publish(root / "control/quarantined", lost.encode())
        publish(archives.history / ".rebuilding", lost.encode())

    directory = private(root / lost, directory=True)
    control(directory, "stop")
    require(not (directory / "db/postmaster.pid").exists(), "subscriber still running")
    with writer(root) as db:
        witness.wait_until(db, sql.SQL("""
            SELECT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name = {} AND NOT active)
        """).format(sql.Literal(SLOT[lost])))
        original_slot(db, lost, before)
        shutil.rmtree(directory)
        reject_commit(db)
    print(f"PASS retained {lost}, subscriber destroyed after expiry with pending work fenced", flush=True)


def check_survivors(root, lost, db, replica, remaining):
    require(pin(root, "quarantined") == lost.encode(), "different incident")
    require(witness.identity(replica) == pin(root, "standby")
            and replica.execute("SELECT pg_is_in_recovery()").fetchone() == (True,), "unexpected replica")
    check_original(root, OTHER[lost], remaining, True)
    check_history(pin(root, "dated-proof"), history(db), history(replica))
    retained(root, db, db)
    retained(root, replica, replica)
    if lost == "witness":
        retained(root, db, remaining)
    else:
        check_history(pin(root, "dated-proof"), history(db), history(remaining))
        retained(root, remaining, db)


def seed(root, lost, db, new):
    if lost == "witness":
        seed_replacement(root, new)
        witness.wait_until(db, STREAMING)
        rotate_reader(root, db)
        # Reconnect with the rotated credential before probing synchronous apply.
        joint.disable(new, SLOT[lost])
        joint.enable(new, SLOT[lost])
        witness.wait_until(db, STREAMING)
    else:
        info = reader_info(root, "receipt_builder", root / "control/builder.pass")
        subscribe(new, info, create_slot=False, failover=True)
        witness.wait_until(db, SEEDING)
        reject_commit(db)
        change_reader(root, db, new, ready=RECEIPT_READY)


def candidate(root, lost, nodes):
    db, replica, sub, store = nodes
    new, remaining = (sub, store) if lost == "witness" else (store, sub)
    check_survivors(root, lost, db, replica, remaining)
    isolated(new, root / lost)
    identity = witness.identity(new)
    check_identity(pin(root, PINS[lost][0]), identity, witness.identity(remaining))
    oid = subscription(sub, True) if lost == "witness" else receipt_oid(store, failover=True)
    check_history(pin(root, "dated-proof"), history(db), history(sub))
    retained(root, sub, store)
    return identity, oid


def binding(identity, oid, connections):
    return fingerprint([identity.hex(), oid.hex(), connections.hex()])


def blocked_restore(root):
    from rehearsal import cli

    cli("restore", vault.latest(root), pin(root, "origin").decode() + f":{LAST}",
        refusal="subscriber recovery pending")


def rebuild(root, lost):
    blocked_restore(root)
    require(not (root / lost).exists(), "old subscriber present")
    with (writer(root) as db, connect(root / "target") as replica,
          subscriber(root, OTHER[lost]) as remaining):
        check_survivors(root, lost, db, replica, remaining)
        original_slot(db, lost, int(pin(root, "slot-progress")))
        reject_commit(db)
        port = os.environ["SL_WITNESS_PORT" if lost == "witness" else "SL_RECEIPT_PORT"]
        boot_subscriber(root / lost, int(port), replacement=True)
        with subscriber(root, lost) as new:
            isolated(new, root / lost)
            check_identity(pin(root, PINS[lost][0]), witness.identity(new), witness.identity(remaining))
            seed(root, lost, db, new)
            sub, store = (new, remaining) if lost == "witness" else (remaining, new)
            nodes = db, replica, sub, store
            identity, oid = candidate(root, lost, nodes)
            publish(root / "control/candidate", binding(identity, oid, senders(db)))
            reject_commit(db)
    print(f"PASS retained {lost}, original slot copied only the retained suffix in quarantine", flush=True)


def reject_faults(root, lost, nodes):
    _, _, sub, store = nodes
    if lost == "witness":
        faults = [
            ("INSERT INTO local_history.acceptances SELECT 1, gen_random_uuid(), recorded_at - interval '14 days' "
             "FROM local_history.acceptances", "incomplete deletion history"),
            ("UPDATE local_history.cursor_state SET floor_id = 0", "unexpected cursor"),
            ("UPDATE local_history.acceptances SET recorded_at = recorded_at + interval '1 second'",
             "unconfirmed deletion history"),
            ("UPDATE local_history.acceptances SET position = 1", "incomplete deletion history"),
        ]
    else:
        faults = [
            ("INSERT INTO local_history.receipts SELECT 1, source, fingerprint FROM local_history.receipts",
             "receipt gap"),
            ("DELETE FROM local_history.receipts", "receipt gap"),
            ("UPDATE local_history.receipts SET position = 1", "misplaced receipt"),
            ("UPDATE local_history.receipts SET fingerprint = sha256('wrong'::bytea)", "divergent receipt"),
        ]
    new = sub if lost == "witness" else store
    for change, reason in faults:
        with new.transaction(force_rollback=True):
            new.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            require(new.execute(change).rowcount == 1, "fault not injected")
            if lost == "witness":
                refused(lambda: check_history(pin(root, "dated-proof"), history(nodes[0]),
                                              read_evidence(sub, LAST, expected_floor=FLOOR)), reason)
            else:
                refused(lambda: candidate(root, lost, nodes), reason)


def admit(root, lost):
    blocked_restore(root)
    marker = private(Path(os.environ["SL_HISTORY"]) / ".rebuilding")
    require(marker.read_bytes() == lost.encode(), "wrong recovery marker")
    with (writer(root) as db, connect(root / "target") as replica,
          witness.connect(root) as sub, receipts(root) as store):
        nodes = db, replica, sub, store
        check_files(root / "control", CONTROLS | TEMPORARY | {"retained"})
        identity, oid = candidate(root, lost, nodes)
        connections = senders(db)
        require(binding(identity, oid, connections) == pin(root, "candidate"), "changed candidate")
        reject_faults(root, lost, nodes)
        reject_commit(db)
        print(f"PASS retained {lost}, expired positions and divergent evidence refused", flush=True)
        for reader, name in ((sub, joint.WITNESS), (store, joint.RECEIPTS)):
            probe(db, reader, lambda: writer(root), name=name)
        require(candidate(root, lost, nodes) == (identity, oid), "changed subscriber")
        require(verify_live(root, nodes, FLOOR, LAST) == pin(root, "retained"), "changed retention cut")
        for key, value in zip(PINS[lost], (identity, oid), strict=True):
            publish(root / "control" / key, value, replace=True)
        joint.subscribers(root, sub, store, set(SLOT.values()))
        with db.transaction():
            grant(db, joint.TRIO)
            require(senders(db) == connections, "changed synchronous senders")
        reject_commit(db, local=True)
        publish(root / "control/senders", connections, replace=True)
        for key in TEMPORARY:
            private(root / "control" / key).unlink()
        marker.unlink()
    print(f"PASS retained {lost}, both senders proved synchronous apply before readmission", flush=True)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    lost = os.environ.get("SL_RETAINED_LOSS")
    require(lost in OTHER and os.environ.get("SL_SOURCE") == NAME
            and os.environ.get("SL_EVIDENCE_RETENTION") == "1", "wrong retention recovery lab")
    {"retained-outage": outage, "retained-rebuild": rebuild, "retained-admit": admit}[sys.argv[1]](root, lost)
