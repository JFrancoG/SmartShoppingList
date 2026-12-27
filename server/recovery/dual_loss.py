"""Lose the primary and one synchronous subscriber together in a fresh private lab."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import sys

from archive import private, publish, require
from integrated import isolated
import joint_handoff as joint
from origin_loss import NAME, connect, control, eligible, promote, source_instance
from pitr_archive import check_root
from receipt_continuity import PAIR, READY, check_store, compare, receipt_oid, receipts, recovery_cut, subscribe
from receipt_recovery import bind_grant, check_history
from reconcile import fingerprint, refused
import witness
from witness_handoff import lose, pin, reject_commit, subscription, trusted
from witness_recovery import boot_subscriber, checkpoint, evidence, progress, writer

OTHER = {"witness": "receipts", "receipts": "witness"}
SLOT = {"witness": joint.WITNESS, "receipts": joint.RECEIPTS}
ROLE = {"witness": "loss_reader", "receipts": "receipt_reader"}
PINS = {"witness": ("witness", "subscription"), "receipts": ("receipt-store", "receipt-oid")}


def subscriber(root, name):
    return {"witness": witness.connect, "receipts": receipts}[name](root)


def check_original(root, name, db, enabled):
    if name == "witness":
        trusted(root, db, enabled)
    else:
        check_store(root, db, enabled=enabled, failover=True)


def check_positions(sealed, survivor, current, slots, replay):
    require(set(sealed) == set(SLOT.values()) and survivor in sealed, "missing pre-loss position")
    require(current and sealed[survivor] and current >= sealed[survivor] > 0, "subscriber rolled back")
    joint.require_coverage(slots, {**sealed, survivor: current}, replay)


def pending_job(db):
    rows = db.execute("""
        SELECT j.id, j.user_id, j.secret_hash FROM account_deletion_jobs j
        JOIN local_history.acceptances a ON a.account = j.user_id AND a.position = 1
        WHERE j.state = 'accepted' AND j.accepted_at IS NOT NULL AND j.lease_id IS NULL
    """).fetchall()
    require(len(rows) == 1, "missing pending job")
    job, account, secret_hash = rows[0]
    return fingerprint([str(job), str(account), secret_hash])


def seal(root, lost):
    with (writer(root) as db, connect(root / "target") as standby,
          witness.connect(root) as sub, receipts(root) as store):
        joint.stores(root, sub, store, set(SLOT.values()))
        checkpoint(root, db, sub, 1)
        joint.history(root, db, sub, store, 1)
        joint.history(root, standby, sub, store, 1)
        joint.coverage(standby, sub, store)
        publish(root / "control/pending-job", pending_job(db))
        for name, reader in (("witness", sub), ("receipts", store)):
            publish(root / "control" / (name + "-lsn"), str(int(progress(reader, SLOT[name]))).encode())
        publish(root / "control/quarantined", lost.encode())


def destroy_both(root, lost):
    require(source_instance(root / "source") == pin(root, "source"), "writer changed")
    with subscriber(root, lost) as db:
        isolated(db, root / lost)
        check_original(root, lost, db, True)
    paths = [private(root / name, directory=True) for name in ("source", lost)]
    # Issue both immediate stops before waiting for either one. No drain or
    # recovery query may run between them, even if one postmaster stops first.
    with ThreadPoolExecutor(max_workers=2) as pool:
        stops = [pool.submit(control, directory, "stop") for directory in paths]
        for stop in stops:
            stop.result()
    require(all(not (path / "db/postmaster.pid").exists() for path in paths), "incomplete double loss")
    for path in paths:
        shutil.rmtree(path)


def surviving_history(root, lost, db, remaining, enabled):
    require(pin(root, "quarantined") == lost.encode(), "different incident")
    check_original(root, OTHER[lost], remaining, enabled)
    expected = pin(root, "confirmed-1")
    local = evidence(db, 1)
    require(local == expected and len(expected) == 32, "different replica history")
    # The receipt subscriber stores no user IDs. Match its original fingerprint
    # against the replica's event rather than deriving a new event from it.
    if lost == "witness":
        require(compare(root, db, remaining) == compare(root, db, db), "different independent receipt")
    else:
        check_history(expected, local, evidence(remaining, 1))
        require(compare(root, remaining, db)[0] == 1, "missing local receipt")
    require(pending_job(db) == pin(root, "pending-job"), "different pending job")


def promote_isolated(root, lost):
    seal(root, lost)
    destroy_both(root, lost)
    target = root / "target"
    other = OTHER[lost]
    with connect(target) as standby, subscriber(root, other) as remaining:
        require(not (root / lost).exists(), "old subscriber still present")
        check_original(root, other, remaining, True)
        joint.disable(remaining, SLOT[other])
        witness.wait_until(standby, """
            SELECT NOT EXISTS (SELECT FROM pg_stat_wal_receiver)
                AND pg_last_wal_replay_lsn() >= pg_last_wal_receive_lsn()
        """)
        eligible(standby, root, pin(root, "standby"))
        positions = {slot: int(pin(root, name + "-lsn")) for name, slot in SLOT.items()}
        replay, = standby.execute("SELECT pg_last_wal_replay_lsn() - '0/0'::pg_lsn").fetchone()
        check_positions(positions, SLOT[other], progress(remaining, SLOT[other]),
                        dict(standby.execute(joint.SLOTS).fetchall()), replay)
        surviving_history(root, lost, standby, remaining, False)
        if lost == "witness":
            with remaining.transaction(force_rollback=True):
                require(remaining.execute("DELETE FROM local_history.receipts").rowcount == 1, "fault not injected")
                refused(lambda: surviving_history(root, lost, standby, remaining, False), "receipt gap")
        else:
            refused(lambda: check_history(pin(root, "confirmed-1"), evidence(standby, 1),
                                          evidence(remaining, 1, corrupt=True)), "unconfirmed deletion history")
        surviving_history(root, lost, standby, remaining, False)
        promote(standby, target)
        publish(root / "control/promoted", source_instance(target))
    print(f"PASS dual {lost}, both clusters destroyed and isolated promotion verified", flush=True)


def survivor(root, lost):
    other = OTHER[lost]
    with joint.promoted(root) as db, subscriber(root, other) as remaining:
        require(not (root / lost).exists(), "replacement already present")
        surviving_history(root, lost, db, remaining, False)
        reject_commit(db)
        joint.rotate_reader(root, db, ROLE[lost])
        joint.redirect(root, db, remaining, SLOT[other], ROLE[other])
        joint.set_policy(db, PAIR)
        joint.enable(remaining, SLOT[other])
        view = "receipt_sender" if lost == "witness" else "witness_sender"
        witness.wait_until(db, f"SELECT EXISTS (SELECT FROM local_history.{view})")
        surviving_history(root, lost, db, remaining, True)
        reject_commit(db)
    print(f"PASS dual {lost}, survivor alone kept acceptance fenced", flush=True)


def check_identity(previous, candidate, survivor):
    systems = [value.partition(b"/") for value in (previous, candidate, survivor)]
    require(all(system.isdigit() and int(system) > 0 and boot for system, _, boot in systems),
            "invalid cluster identity")
    require(len({system for system, _, _ in systems}) == 3, "reused subscriber")


def candidate(root, lost, db, sub, store):
    new, remaining = (sub, store) if lost == "witness" else (store, sub)
    isolated(new, root / lost)
    identity = witness.identity(new)
    check_identity(pin(root, PINS[lost][0]), identity, witness.identity(remaining))
    oid = subscription(sub, True) if lost == "witness" else receipt_oid(store, failover=True)
    require(db.execute(READY).fetchone() == (True,), "missing synchronous store")
    surviving_history(root, lost, db, remaining, True)
    joint.history(root, db, sub, store, 1)
    return identity, oid


def rebuild(root, lost):
    with joint.promoted(root) as db, subscriber(root, OTHER[lost]) as remaining:
        surviving_history(root, lost, db, remaining, True)
        require(db.execute("""
            SELECT count(*) FROM pg_replication_slots WHERE slot_name = %s AND failover AND NOT active
              AND slot_type = 'logical' AND database = current_database() AND plugin = 'pgoutput'
              AND NOT temporary AND invalidation_reason IS NULL AND restart_lsn IS NOT NULL
              AND confirmed_flush_lsn IS NOT NULL
        """, (SLOT[lost],)).fetchone() == (1,), "missing retained slot")
        port = os.environ["SL_WITNESS_PORT" if lost == "witness" else "SL_RECEIPT_PORT"]
        boot_subscriber(root / lost, int(port), replacement=True)
        with subscriber(root, lost) as new:
            isolated(new, root / lost)
            check_identity(pin(root, PINS[lost][0]), witness.identity(new), witness.identity(remaining))
            info = joint.promoted_reader(root, SLOT[lost], ROLE[lost])
            seed = witness.initialize if lost == "witness" else subscribe
            seed(new, info, failover=True, create_slot=False)
            witness.wait_until(db, READY)
            sub, store = (new, remaining) if lost == "witness" else (remaining, new)
            identity, oid = candidate(root, lost, db, sub, store)
            publish(root / "control/candidate", identity)
            publish(root / "control/candidate-oid", oid)
            refused(lambda: recovery_cut(root, sub, store, 1, failover=True), "recovery quarantined")
            reject_commit(db)
    print(f"PASS dual {lost}, retained slot seeded a replacement still in quarantine", flush=True)


def admit(root, lost):
    with joint.promoted(root) as db, witness.connect(root) as sub, receipts(root) as store:
        expected = pin(root, "candidate"), pin(root, "candidate-oid")
        require(candidate(root, lost, db, sub, store) == expected, "different replacement")
        if lost == "witness":
            refused(lambda: check_history(pin(root, "confirmed-1"), evidence(db, 1),
                                          evidence(sub, 1, corrupt=True)), "unconfirmed deletion history")
        else:
            with store.transaction(force_rollback=True):
                require(store.execute("UPDATE local_history.receipts SET fingerprint = sha256('wrong'::bytea)")
                        .rowcount == 1, "fault not injected")
                refused(lambda: candidate(root, lost, db, sub, store), "divergent receipt")
        reject_commit(db)
        senders = joint.probe_senders(root, db, sub, store)
        require(candidate(root, lost, db, sub, store) == expected, "different replacement")
        refused(lambda: bind_grant(db, (0, *senders[1:])), "unverified sender change")
        reject_commit(db)
        for name, value in zip(PINS[lost], expected, strict=True):
            publish(root / "control" / name, value, replace=True)
        joint.subscribers(root, sub, store, set(SLOT.values()))
        bind_grant(db, senders)
        reject_commit(db, local=True)
        (root / "control/quarantined").rename(root / "control/replaced")
    print(f"PASS dual {lost}, divergent evidence refused and both senders verified", flush=True)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    lost = os.environ.get("SL_DUAL_LOSS")
    require(lost in OTHER and os.environ.get("SL_SOURCE") == NAME, "wrong dual loss lab")
    phase = sys.argv[1].removeprefix("dual-")
    if phase in ("promote", "survivor", "rebuild", "admit"):
        {"promote": promote_isolated, "survivor": survivor, "rebuild": rebuild, "admit": admit}[phase](root, lost)
    else:
        {"start": joint.start, "confirm": joint.confirm, "final": joint.final,
         "lose": lose, "restore": joint.restore}[phase](root)
