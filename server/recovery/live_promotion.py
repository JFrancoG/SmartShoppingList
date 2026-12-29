"""One physical handoff between vaults of a live, sealed retirement in the private lab."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile

from psycopg import sql

from archive import private, publish, require
import coordinated_retention as retention
import joint_handoff as handoff
import live_deletions
import live_rotation as live
import promotion_deletions as admissions
from origin_loss import NAME, connect, control, eligible, promote, source_instance
import pitr
from pitr_archive import SIZE, check_root, tail_proof
from promotion_archive import HISTORY, PromotionRepository, attestation, dependencies, position
from receipt_continuity import PAIR, READY, compare, receipts
from reconcile import refused
import vault
from wal_rotation import CUT, classify, inspect, remove_prefix, rotation_intent
import witness
from witness_handoff import destroy_source, pin, seed_handoff
from witness_recovery import writer


def seed(repo, first, db):
    # Reuse the initial physical backup. No fourth backup history enters the rotation.
    root = repo.root

    def unpack(target):
        with tarfile.open(fileobj=io.BytesIO(repo.read("vault_b", "base." + first["first"])), mode="r:gz") as backup:
            backup.extractall(target, filter="data")
        pitr.verify_backup(target / "db", root / "source/db/pg_wal")

    seed_handoff(db, root / "source", root / "target", archive_seed=unpack)
    with connect(root / "target") as replica:
        publish(root / "control/standby", witness.identity(replica))


def check_standby(repo, receipt):
    root = repo.root
    require((root / "source").exists(), "old writer fenced")
    require(not (root / "target/wal").exists() and
            repo.read("control", "successor") == hashlib.sha256(receipt).digest(), "unverified replacement")
    with connect(root / "target") as replica:
        require(witness.identity(replica) == pin(root, "standby") and
                replica.execute("SELECT pg_is_in_recovery()").fetchone() == (True,), "unexpected standby")


def replayed(repo, replica, sub, store, index, record):
    handoff.coverage(replica, sub, store)
    retention.held(repo, sub, store)
    require(compare(repo.root, replica, replica, expected_floor=1) ==
            compare(repo.root, sub, store, expected_floor=1), "different replayed receipts")
    require(replica.execute("SELECT position FROM rotation_probe ORDER BY position").fetchall()
            == [(1,), (2,), (3,)], "missing acknowledged change")
    if "pending" in record:
        require(admissions.pending(repo.root, index, replica, sub, store) == record["pending"],
                "changed pending operation")
        return
    row, = retention.events(sub)
    require(replica.execute("SELECT position, account FROM local_history.confirmed_jobs").fetchall()
            == [row[:2]], "missing confirmation")


def cutover(repo, receipt, plan, end, *, destroy=destroy_source):
    root = repo.root
    index = json.loads(receipt)
    record = dict(index["records"][-1], end=end)
    http = None
    if os.environ.get("SL_CLIENT_RESTART") == "1":
        from client_restart import RestartHTTP
        http = RestartHTTP(root)
    elif os.environ.get("SL_HTTP_DELETIONS") == "1":
        from http_deletions import DeletionHTTP
        http = DeletionHTTP(root)
    with (writer(root) as db, connect(root / "target") as replica,
          witness.connect(root) as sub, receipts(root) as store):
        refused(lambda: eligible(replica, root, pin(root, "standby")), "primary not destroyed")
        live.live_event(repo, index, db, sub, store)
        witness.wait_until(replica, "SELECT count(*) = 2 FROM (" + handoff.SLOTS + ") AS ready")
        handoff.set_policy(db, handoff.TRIO)
        witness.wait_until(db, """
            SELECT EXISTS (SELECT FROM pg_stat_replication WHERE application_name = 'handoff_replica'
                        AND state = 'streaming' AND sync_state = 'sync' AND usename = 'origin_stream')
              AND EXISTS (SELECT FROM local_history.witness_sender)
              AND EXISTS (SELECT FROM local_history.receipt_sender)
        """)
        if os.environ.get("SL_PROMOTION_DELETIONS") == "1":
            record["pending"] = admissions.accept_before_loss(root, index, db, sub, store, replica, http=http)
        with db.transaction():
            db.execute("INSERT INTO rotation_probe VALUES (3)")
            pitr.change_items(db, "Live 3")
        record["ack"], = db.execute("SELECT pg_current_wal_insert_lsn()::text").fetchone()
        witness.wait_until(replica, sql.SQL("SELECT pg_last_wal_replay_lsn() >= {}::pg_lsn")
                           .format(sql.Literal(record["ack"])))
        replayed(repo, replica, sub, store, index, record)
        require(live.archive_tip(db) == end, "unexpected parent frontier")
        parent = live.tail(repo, receipt, end, 2)
        inspect(repo, plan.keep | parent.keys(), plan.retire, pins=index["pins"] | parent)
        require(all(not repo.path("vault_a", name).exists() and repo.path("vault_b", name).exists()
                    for name in plan.retire), "wrong interruption point")
    destroy(root)
    print("PASS live promotion, writer lost between vaults with an acknowledged open segment", flush=True)
    with (connect(root / "target") as replica, witness.connect(root) as sub, receipts(root) as store):
        handoff.stores(root, sub, store, {handoff.WITNESS, handoff.RECEIPTS})
        handoff.disable(sub, handoff.WITNESS)
        handoff.disable(store, handoff.RECEIPTS)
        witness.wait_until(replica, """
            SELECT NOT EXISTS (SELECT FROM pg_stat_wal_receiver)
              AND pg_last_wal_replay_lsn() >= pg_last_wal_receive_lsn()
        """)
        eligible(replica, root, pin(root, "standby"))
        if "pending" in record:
            handoff.stores(root, sub, store, set())
        else:
            retention.active(root, index, sub, store)
        replayed(repo, replica, sub, store, index, record)
        record["fork"], = replica.execute("SELECT pg_last_wal_replay_lsn()::text").fetchone()
        require(position(record["ack"]) <= position(record["fork"]), "acknowledgement beyond fork")
        repo.save("promotion", attestation(record), ("control",))
        promote(replica, root / "target")
        publish(root / "control/promoted", source_instance(root / "target"))
        replica.execute("CHECKPOINT")
        require(replica.execute("SELECT timeline_id FROM pg_control_checkpoint()").fetchone() == (2,),
                "wrong promoted timeline")
        handoff.redirect(root, replica, sub, handoff.WITNESS, "loss_reader")
        handoff.redirect(root, replica, store, handoff.RECEIPTS, "receipt_reader")
        if "pending" in record:
            record["deletions"] = admissions.admit(repo, index, replica, sub, store, record["pending"], http=http)
        else:
            handoff.set_policy(replica, PAIR)
            handoff.enable(sub, handoff.WITNESS)
            handoff.enable(store, handoff.RECEIPTS)
            witness.wait_until(replica, READY)
            handoff.probe_senders(root, replica, sub, store)
            live.live_event(repo, index, replica, sub, store)
        pitr.switch(replica)
        with replica.transaction():
            replica.execute("INSERT INTO rotation_probe VALUES (4)")
            pitr.change_items(replica, "Live 4")
        record["late_lsn"], = replica.execute("SELECT pg_current_wal_insert_lsn()::text").fetchone()
        record["child_end"] = pitr.switch(replica)
        witness.wait_until(replica, sql.SQL("SELECT last_archived_wal = {} FROM pg_stat_archiver")
                           .format(sql.Literal(record["child_end"])))
        require(live.archive_tip(replica) == record["child_end"], "unexpected child frontier")
    print("PASS live promotion, both original subscriptions followed the promoted writer", flush=True)
    return record


def decision(receipt, plan, record):
    original = json.loads(receipt)["records"][-1]
    require(all(record.get(k) == v for k, v in original.items() if k not in ("end", "late_lsn")),
            "different successor")
    return json.dumps([json.loads(rotation_intent(receipt, plan)), record], sort_keys=True).encode()


def verify(repo, receipt, plan, record, *, retiring=False, recovery=False):
    index = json.loads(receipt)
    require(classify(index, CUT + 2) == plan and
            repo.read("control", "rotation") == rotation_intent(receipt, plan), "different rotation")
    require(repo.read("control", "successor") == hashlib.sha256(receipt).digest(), "unverified replacement")
    require(repo.read("control", "promotion") == attestation(record), "unconfirmed branch point")
    if os.environ.get("SL_PROMOTION_DELETIONS") == "1":
        require(record.get("deletions") == repo.read("control", "deletions.4").hex(), "different deletion frontier")
    sealed = decision(receipt, plan, record)
    if recovery or repo.path("control", "release").exists():
        require(not retiring and repo.read("control", "release") == sealed, "different release")
    suffix = live.tail(repo, receipt, record["end"], 2)
    parent, child = dependencies(record, repo.read("vault_b", HISTORY))
    require(set(parent) <= plan.keep | suffix.keys(), "unprotected parent")
    # PostgreSQL may also publish the parent's unfinished segment. It cannot replace child[0].
    partial = "00000001" + child[0][8:] + ".partial"
    extra = [HISTORY, *child]
    if repo.path("vault_b", partial).exists():
        extra.append(partial)
    cut = rotation_intent(receipt, plan) + attestation(record)
    for name in extra:
        data = repo.read("vault_b", name)
        require(name == HISTORY or len(data) == SIZE, "invalid promoted WAL")
        require(repo.read("control", "proof." + name) == tail_proof(cut, name, data), "wrong promoted proof")
        suffix[name] = hashlib.sha256(data).hexdigest()
    if "replacement" in record:
        from interrupted_backup import replacement_pins
        suffix.update(replacement_pins(repo, cut, record, child))
    else:
        require(not repo.path("control", "restart").exists(), "unfinished replacement")
    inspect(repo, plan.keep | suffix.keys(), plan.retire if retiring else frozenset(),
            pins=index["pins"] | suffix, destinations=("vault_b",) if recovery else vault.VAULTS)
    if not retiring and os.environ.get("SL_INTERRUPTED_BACKUP") == "1":
        require("replacement" in record, "missing verified replacement")
    return [*parent, HISTORY, *child]


def resume(repo, receipt, plan, record, *, retiring=False, interrupt=False, during=None):
    root = repo.root
    index = json.loads(receipt)
    with live.exclusive(repo.path("control", "receipt"), "other cleaner"):
        with (live.exclusive(root / "control/system", "archive in flight"),
              handoff.promoted(root) as db, witness.connect(root) as sub, receipts(root) as store):
            require(repo.read("control", "receipt") == receipt, "changed catalog")
            require(live.archive_tip(db) == record["child_end"], "stale promoted frontier")
            later = live.pending(repo, index, db, sub, store, 4 if "deletions" in record else 2)
            if "deletions" in record:
                admissions.check_jobs(db, index, later, record["pending"])
            verify(repo, receipt, plan, record, retiring=retiring)
            if not repo.path("control", "release").exists():
                require(retention.rotation(index, CUT + 2, retention.held(repo, sub, store), *later) == plan,
                        "changed retirement plan")
                if not retiring:
                    repo.save("release", decision(receipt, plan, record), ("control",))
            if not retiring:
                release(repo, index, record, db, sub, store, interrupt)
                return
        # The publication lock protects the snapshot, never the unlinks.
        remove_prefix(repo, "vault_b", plan, after_unlink=during)


def release(repo, index, record, db, sub, store, interrupt):
    last = 4 if "deletions" in record else 2

    def before_witness():
        if interrupt:
            raise InterruptedError("stop after promoted receipt")
        live.pending(repo, index, db, sub, store, last)

    retention.remove_held(repo, record["source"], sub, store, before_witness)
    live.pending(repo, index, db, sub, store, last)
    hold = repo.path("control", "hold")
    if hold.exists():
        private(hold).unlink()


def finish(repo, receipt, plan, record):
    root = repo.root
    parent, child = dependencies(record, repo.read("vault_b", HISTORY))
    for name in (HISTORY, parent[-1], child[0]):
        path = repo.path("vault_b", name)
        sealed = private(path).read_bytes()
        path.unlink()
        refused(lambda: resume(repo, receipt, plan, record, retiring=True), "missing archive object")
        publish(path, sealed)
    refused(lambda: resume(repo, receipt, plan, dict(record, fork="0/1"), retiring=True),
            "unconfirmed branch point")
    refused(lambda: resume(repo, receipt, plan, record), "incomplete or unknown inventory")
    if "deletions" in record:
        stale = dict(record, deletions=repo.read("control", "deletions.3").hex())
        refused(lambda: resume(repo, receipt, plan, stale, retiring=True), "different deletion frontier")
        live_deletions.fault(repo, lambda: resume(repo, receipt, plan, record, retiring=True))
        print("PASS promotion deletions, missing and divergent receipts blocked vault retirement", flush=True)
    require(all(repo.path("vault_b", n).exists() for n in plan.retire), "premature prefix removal")
    with witness.connect(root) as sub, receipts(root) as store:
        retention.held(repo, sub, store)
    print("PASS live promotion, stale cleaner and incomplete branch blocked retirement", flush=True)
    frontier = {}

    def during_removal():
        # Require a full child publication after the first unlink and before the last.
        remaining = sum(repo.path("vault_b", n).exists() for n in plan.retire)
        require(0 < remaining < len(plan.retire), "not rotating vault B")
        with handoff.promoted(root) as db:
            lsn, = db.execute("SELECT pg_create_restore_point('physical_retirement')::text").fetchone()
            end = pitr.switch(db)
            witness.wait_until(db, sql.SQL("SELECT last_archived_wal = {} FROM pg_stat_archiver")
                               .format(sql.Literal(end)))
        frontier.update(child_end=end, late_lsn=lsn)

    resume(repo, receipt, plan, record, retiring=True, during=during_removal)
    refused(lambda: resume(repo, receipt, plan, record), "stale promoted frontier")
    record.update(frontier)
    resume(repo, receipt, plan, record, retiring=True)
    if os.environ.get("SL_INTERRUPTED_BACKUP") == "1":
        from interrupted_backup import capture, check_faults
        refused(lambda: resume(repo, receipt, plan, record), "missing verified replacement")
        capture(repo, receipt, plan, record)
        check_faults(repo, receipt, plan, record, resume)
    try:
        resume(repo, receipt, plan, record, interrupt=True)
    except InterruptedError as error:
        require(str(error) == "stop after promoted receipt", "wrong fault")
    else:
        raise AssertionError("release did not stop")
    path = repo.path("vault_a", record["child_end"])
    original = private(path).read_bytes()
    publish(path, original[:-1] + bytes([original[-1] ^ 1]), replace=True)
    refused(lambda: resume(repo, receipt, plan, record), "archive authentication failed")
    with witness.connect(root) as sub, receipts(root) as store:
        require(sub.execute("SELECT position FROM local_history.held").fetchall() == [(1,)]
                and not store.execute("SELECT FROM local_history.held").fetchall(), "wrong release progress")
    publish(path, original, replace=True)
    resume(repo, receipt, plan, record)
    resume(repo, receipt, plan, record)
    print("PASS live promotion, new WAL verified before resuming interrupted evidence release", flush=True)
    target = root / "target"
    require(not (root / "source").exists() and pin(root, "promoted") == source_instance(target),
            "unexpected second writer")
    control(target, "stop")
    require(not (target / "db/postmaster.pid").exists(), "promoted writer still running")
    shutil.rmtree(target)
    target.mkdir(mode=0o700)
    private(root / "keys/recovery.key").unlink()
    shutil.rmtree(private(root / "vault_a", directory=True))
    with witness.connect(root) as sub, receipts(root) as store:
        handoff.stores(root, sub, store, {handoff.WITNESS, handoff.RECEIPTS})
        handoff.disable(sub, handoff.WITNESS)
        handoff.disable(store, handoff.RECEIPTS)


def recover(root):
    require(not any((root / p).exists() for p in ("source", "target/db", "vault_a", "keys/recovery.key")),
            "incomplete loss")
    vault.unseal(root)
    repo = PromotionRepository(root)
    receipt = repo.read("control", "receipt")
    index = json.loads(receipt)
    plan = classify(index, CUT + 2)
    _, record = json.loads(repo.read("control", "release"))
    require(not repo.path("control", "hold").exists(), "unfinished cleanup")
    names = verify(repo, receipt, plan, record, recovery=True)
    rows = None
    if "deletions" in record:
        with witness.connect(root) as sub, receipts(root) as store:
            rows = live_deletions.verify_recovery(repo, index, sub, store)
        retention.restore_rows(root, repo, index["records"][1], rows, "earlier", True, last=4)
    else:
        with witness.connect(root) as sub, receipts(root) as store, store.transaction(force_rollback=True):
            require(store.execute("DELETE FROM local_history.receipts WHERE position = 2").rowcount == 1,
                    "fault not injected")
            refused(lambda: retention.active(root, index, sub, store), "receipt gap")
        retention.replay(repo, index, CUT + 2, index["records"][1], "earlier", True)
    print("PASS live promotion, parent restored with the surviving deletion after second loss", flush=True)

    def stage(lab, archive, candidate):
        # validate() covers the original timeline. verify() checked the promoted range and manifest pins.
        pitr.validate(record)
        target = private(lab / "target", directory=True)
        require(not (target / "wal").exists(), "WAL already staged")
        with tempfile.TemporaryDirectory(dir=target) as scratch:
            segments = names
            if candidate.get("base_timeline") == 2:
                first = candidate["first"]
                segments = [HISTORY, *names[names.index(first):]]
            for name in segments:
                publish(Path(scratch) / name, archive.read("vault_b", name))
            Path(scratch).rename(target / "wal")

    if os.environ.get("SL_INTERRUPTED_BACKUP") == "1":
        row = record["replacement"]
        fresh = dict(record, **row, base_timeline=2)
        live.restore_latest(repo, index, fresh, rows, "replacement", stage=stage)
        pitr.stop_restore(root / "target")
        shutil.rmtree(root / "target/wal")
        print("PASS interrupted backup, promoted base recovered the post-backup commit and deletion", flush=True)
    live.restore_latest(repo, index, record, rows, "latest", stage=stage)
    print("PASS live promotion, child recovered all four changes and the pending confirmation", flush=True)


def exercise(repo):
    receipt = repo.read("control", "receipt")
    plan = classify(json.loads(receipt), CUT)
    live.preview(repo, receipt)
    live.advance(repo, 1)
    result = {}

    interrupted = os.environ.get("SL_INTERRUPTED_BACKUP") == "1"

    def during():
        if interrupted:
            # Starting the physical backup will close this segment.
            with writer(repo.root) as db, db.transaction():
                db.execute("INSERT INTO rotation_probe VALUES (2)")
                pitr.change_items(db, "Live 2")
                result["end"], = db.execute("SELECT pg_walfile_name(pg_current_wal_insert_lsn())").fetchone()
        else:
            result["end"], _ = live.advance(repo, 2)

    def between():
        if interrupted:
            from interrupted_backup import interrupt
            result["record"] = interrupt(repo, receipt, plan, result["end"], cutover)
        else:
            result["record"] = cutover(repo, receipt, plan, result["end"])

    refused(lambda: live.cleanup(repo, 1, during_first=during, after_first=between), "no surviving writer")
    refused(lambda: live.cleanup(repo, 2, release=True), "old writer fenced")
    finish(repo, receipt, plan, result["record"])


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_LIVE_PROMOTION") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong live promotion lab")
    if sys.argv[1:] == ["promote"]:
        exercise(PromotionRepository(root))
    elif sys.argv[1:] == ["recover"]:
        recover(root)
    else:
        raise SystemExit(2)
