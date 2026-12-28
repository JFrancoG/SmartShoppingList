"""One rotation on an active PostgreSQL 18 timeline in the private recovery lab."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

from psycopg import sql

from archive import Blocked, private, publish, require
import coordinated_retention as retention
from evidence_retention import events
from integrated import isolated, ledger
from local import Cluster, state
from origin_loss import NAME
import pitr
from pitr_archive import LIVE_SEGMENTS, Repository, append_live, chain, check_root, live_limit, tail_proof
from receipt_continuity import compare, receipts
from reconcile import refused
import vault
from wal_rotation import CUT, classify, inspect, remove_prefix, retire, rotation_intent
import witness
from witness_recovery import writer


@contextmanager
def exclusive(path, label):
    with private(path).open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise Blocked(label) from error
        yield


def frontier(receipt, end, position):
    """The WAL suffix can extend coverage but never move the retirement boundary."""
    index = json.loads(receipt)
    start = index["records"][-1]["end"]
    names = chain(start, end)[1:]
    require(1 <= len(names) == position <= live_limit(), "wrong archive frontier")
    return names


def tail(repo, receipt, end, position):
    pins = {}
    for i, name in enumerate(frontier(receipt, end, position), 1):
        data = repo.segment(name)
        require(repo.read("control", f"tail.{i}") == tail_proof(receipt, name, data), "wrong WAL proof")
        pins[name] = hashlib.sha256(data).hexdigest()
    return pins


def live_event(repo, index, db, sub, store):
    retention.live(repo.root, db, sub, store, 1)
    return retention.active(repo.root, index, sub, store, enabled=True)


def preview(repo, receipt):
    """Boot disposable, socket-only clones. Neither clone can archive or serve clients."""
    root = repo.root
    index = json.loads(receipt)
    old, middle, latest = index["records"]
    inspect(repo, classify(index, CUT - 1).keep, pins=index["pins"])
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        second = live_event(repo, index, db, sub, store)
        first = retention.held(repo, sub, store)
    lab = root / "preview"
    lab.mkdir(mode=0o700)
    for child in ("control", "target"):
        (lab / child).mkdir(mode=0o700)
    publish(lab / "control/system", private(root / "control/system").read_bytes())
    successor = dict(middle, end=latest["end"], late_lsn=latest["late_lsn"])
    with patch.dict(os.environ, SL_SOCKET_DIR=str(lab / "target")):
        retention.restore_rows(lab, repo, old, [first, second], "before", True)
        retention.restore_rows(lab, repo, successor, [second], "successor", False)
        retention.restore_rows(lab, repo, latest, [second], "newest", True)
    shutil.rmtree(lab)
    repo.save("successor", hashlib.sha256(receipt).digest(), ("control",))
    print("PASS live rotation, three isolated restores verified with publisher online", flush=True)


def advance(repo, position, partial=None):
    """Commit a distinguishable change and wait for PostgreSQL, not just a local file."""
    root = repo.root
    pause = root / "control/pause"
    with writer(root) as db:
        if position == 1:
            db.execute("CREATE TABLE rotation_probe (position integer PRIMARY KEY)")
        with db.transaction():
            db.execute("INSERT INTO rotation_probe VALUES (%s)", (position,))
            pitr.change_items(db, f"Live {position}")
        lsn = db.execute("SELECT pg_current_wal_insert_lsn()::text").fetchone()[0]
        if partial:
            publish(pause, b"pause")
        try:
            end = pitr.switch(db)
            if partial:
                deadline = time.monotonic() + 30
                while not repo.path("vault_a", end).exists():
                    require(time.monotonic() < deadline, "archive did not start")
                    time.sleep(0.05)
                require(not repo.path("vault_b", end).exists(), "partial delivery not observed")
                partial()
        finally:
            if partial:
                private(pause).unlink()
        witness.wait_until(db, sql.SQL("SELECT last_archived_wal = {} FROM pg_stat_archiver")
                           .format(sql.Literal(end)))
        require(repo.segment(end) == repo.read("vault_a", end), "divergent live suffix")
        return end, lsn


def inventory(repo, receipt, end, position):
    if os.environ.get("SL_LIVE_BACKUPS") == "1":
        from live_backups import additions
        return additions(repo, receipt, end, position)
    return tail(repo, receipt, end, position), []


def archive_tip(db):
    end, healthy = db.execute("""
        SELECT last_archived_wal, failed_count = 0 AND NOT pg_is_in_recovery()
          AND current_setting('archive_mode') = 'on'
          AND NOT EXISTS (SELECT FROM pg_ls_archive_statusdir() WHERE name LIKE '%.ready')
        FROM pg_stat_archiver
    """).fetchone()
    require(healthy and end, "archive not caught up")
    return end


def checked_suffix(repo, receipt, index, position, db):
    pins, _ = inventory(repo, receipt, archive_tip(db), position)
    require(not pins.keys() & index["pins"].keys(), "overlapping archive suffix")
    return pins


def pending(repo, index, db, sub, store, last):
    if last == 2:
        return [live_event(repo, index, db, sub, store)]
    from live_deletions import confirmed
    return confirmed(repo, index, sub, store, last, db=db)


def cleanup(repo, position, *, last=2, release=False, during_first=None, after_first=None, after_receipt=None,
            backup_folder=None):
    root = repo.root
    check_root(root)
    with exclusive(repo.path("control", "receipt"), "other cleaner"):
        receipt = repo.read("control", "receipt")
        index = json.loads(receipt)
        now = CUT + position - 1
        plan = classify(index, now)
        intent = rotation_intent(receipt, plan)
        require(not (root / "preview").exists(), "preview in progress")
        if os.environ.get("SL_LIVE_PROMOTION") == "1":
            from live_promotion import check_standby
            check_standby(repo, receipt)
        else:
            retention.check_restores(repo, receipt)
        for folder in (() if release else vault.VAULTS):
            # Snapshot both inventories under the publication lock. Only the sealed prefix may be removed.
            with exclusive(root / "control/system", "archive in flight"), writer(root) as db, \
                    witness.connect(root) as sub, receipts(root) as store:
                later = pending(repo, index, db, sub, store, last)
                require(retention.rotation(index, now, retention.held(repo, sub, store), *later) == plan,
                        "changed retirement plan")
                suffix = checked_suffix(repo, receipt, index, position, db)
                keep = plan.keep | suffix.keys()
                pins = index["pins"] | suffix
                if repo.path("control", "rotation").exists():
                    require(repo.read("control", "rotation") == intent, "different rotation")
                    inspect(repo, keep, plan.retire, pins=pins)
                else:
                    inspect(repo, keep | plan.retire, pins=pins)
                    repo.save("rotation", intent, ("control",))

            # The archiver is free to append throughout the unlinks and directory sync.
            if folder == backup_folder:
                from live_backups import capture
                capture(repo, receipt, folder, plan, position)
            else:
                remove_prefix(repo, folder, plan, after_unlink=during_first if folder == "vault_a" else None)
            if folder == "vault_a" and after_first:
                after_first()
        if not release:
            return
        with exclusive(root / "control/system", "archive in flight"), writer(root) as db, \
                witness.connect(root) as sub, receipts(root) as store:
            later = pending(repo, index, db, sub, store, last)
            suffix = checked_suffix(repo, receipt, index, position, db)
            inspect(repo, plan.keep | suffix.keys(), pins=index["pins"] | suffix)
            require(repo.read("control", "rotation") == intent, "different rotation")
            if not repo.path("control", "release").exists():
                require(retention.rotation(index, now, retention.held(repo, sub, store), *later) == plan,
                        "changed release plan")
                repo.save("release", intent, ("control",))
            require(repo.read("control", "release") == intent, "different release")

            def before_witness():
                if after_receipt:
                    after_receipt()
                # Release spans two independent commits. Recheck the accepted frontier in between.
                pending(repo, index, db, sub, store, last)

            retention.remove_held(repo, index["records"][0]["source"], sub, store, before_witness)
            pending(repo, index, db, sub, store, last)
            hold = repo.path("control", "hold")
            if hold.exists():
                private(hold).unlink()


def crash(repo):
    def during_removal():
        refused(lambda: cleanup(repo, 1), "other cleaner")
        advance(repo, 2)

    cleanup(repo, 1, during_first=during_removal, after_first=lambda: os._exit(75))
    raise AssertionError("cleaner did not stop")


def exercise(repo):
    root = repo.root
    receipt = repo.read("control", "receipt")
    index = json.loads(receipt)
    refused(lambda: retire(repo, CUT), "publisher still present")
    refused(lambda: cleanup(repo, 1), "missing archive object")
    preview(repo, receipt)
    end, _ = advance(repo, 1, lambda: refused(lambda: cleanup(repo, 1), "archive in flight"))
    path = repo.path("vault_a", end)
    original = private(path).read_bytes()
    path.unlink()
    refused(lambda: cleanup(repo, 1), "incomplete or unknown inventory")
    publish(path, original)
    require(not repo.path("control", "rotation").exists(), "premature retirement")
    print("PASS live rotation, partial publication and missing suffix blocked cleanup", flush=True)

    process = subprocess.run([sys.executable, __file__, "crash"], timeout=90)
    require(process.returncode == 75, "unexpected interruption")
    plan = classify(index, CUT)
    require(all(not repo.path("vault_a", name).exists() and repo.path("vault_b", name).exists()
                for name in plan.retire), "wrong interruption point")
    refused(lambda: cleanup(repo, 2, release=True), "incomplete or unknown inventory")
    with witness.connect(root) as sub, receipts(root) as store:
        retention.held(repo, sub, store)
    cleanup(repo, 2)
    refused(lambda: append_live(repo, index["start"], repo.segment(end)), "outside live suffix")
    require(not repo.path("vault_a", index["start"]).exists(), "retired prefix recreated")
    print("PASS live rotation, WAL advanced during removal and the sealed cleanup resumed", flush=True)

    def interrupted():
        raise InterruptedError("stop after receipt")

    try:
        cleanup(repo, 2, release=True, after_receipt=interrupted)
    except InterruptedError as error:
        require(str(error) == "stop after receipt", "unexpected interruption")
    else:
        raise AssertionError("release did not stop")
    with witness.connect(root) as sub, receipts(root) as store:
        require(sub.execute("SELECT position FROM local_history.held").fetchall() == [(1,)]
                and not store.execute("SELECT FROM local_history.held").fetchall(), "wrong release progress")
    third, _ = advance(repo, 3)
    # Even a sealed release must stop on corruption before dropping the remaining witness.
    path = repo.path("vault_b", third)
    original = private(path).read_bytes()
    publish(path, original[:-1] + bytes([original[-1] ^ 1]), replace=True)
    refused(lambda: cleanup(repo, 3, release=True), "archive authentication failed")
    require(repo.path("control", "hold").exists(), "premature proof removal")
    with witness.connect(root) as sub:
        require(sub.execute("SELECT position FROM local_history.held").fetchall() == [(1,)],
                "premature witness removal")
    publish(path, original, replace=True)
    cleanup(repo, 3, release=True)
    cleanup(repo, 3, release=True)
    require(not repo.path("control", "hold").exists(), "expired evidence retained")
    print("PASS live rotation, WAL advanced during interrupted evidence release", flush=True)
    finish(repo, receipt, plan)


def finish(repo, receipt, plan):
    index = json.loads(receipt)
    end, lsn = advance(repo, LIVE_SEGMENTS)
    pins, _ = inventory(repo, receipt, end, LIVE_SEGMENTS)
    inspect(repo, plan.keep | pins.keys(), pins=index["pins"] | pins)
    repo.save("live-end", json.dumps([hashlib.sha256(receipt).hexdigest(), end, lsn]).encode(), ("control",))
    print("PASS live rotation, final post-cleanup commit archived in both vaults", flush=True)


def recover(root):
    require(not (root / "source").exists() and not (root / "keys/recovery.key").exists(), "incomplete loss")
    shutil.rmtree(private(root / "vault_a", directory=True))
    vault.unseal(root)
    repo = Repository(root)
    receipt = repo.read("control", "receipt")
    index = json.loads(receipt)
    digest, end, lsn = json.loads(repo.read("control", "live-end"))
    require(digest == hashlib.sha256(receipt).hexdigest(), "different final cut")
    plan = classify(index, CUT + 2)
    require(repo.read("control", "release") == rotation_intent(receipt, plan)
            and not repo.path("control", "hold").exists(), "unfinished cleanup")
    pins, added = inventory(repo, receipt, end, LIVE_SEGMENTS)
    require({p.name for p in (root / "vault_b").iterdir()} == plan.keep | pins.keys(), "unexpected survivors")
    survivors = index["pins"] | pins
    for name in plan.keep | pins.keys():
        require(hashlib.sha256(repo.read("vault_b", name)).hexdigest() == survivors[name],
                "changed survivor")
    _, middle, latest = index["records"]
    rows = None
    if os.environ.get("SL_LIVE_DELETIONS") == "1":
        from live_deletions import verify_recovery
        with witness.connect(root) as sub, receipts(root) as store:
            rows = verify_recovery(repo, index, sub, store)
        require(middle["base"] in plan.bases, "expired generation")
        retention.restore_rows(root, repo, middle, rows, "earlier", True, last=4)
        print("PASS live deletions, early restore replayed all three pending deletions", flush=True)
    else:
        retention.replay(repo, index, CUT + 2, middle, "earlier", True)
    for slot, extra in enumerate(added, 1):
        restore_latest(repo, index, dict(extra, end=end, late_lsn=lsn), rows, f"added-{slot}")
        pitr.stop_restore(root / "target")
        shutil.rmtree(root / "target/wal")
        print(f"PASS live backups, new base {slot} recovered all changes and deletions", flush=True)
    restore_latest(repo, index, dict(latest, end=end, late_lsn=lsn), rows, "latest")
    if rows is not None:
        print("PASS live deletions, latest restore matched three confirmations and four changes before purge")
    else:
        print("PASS live rotation, both successors recovered and all concurrent commits and deletions verified")


def restore_latest(repo, index, record, rows, marker, *, stage=pitr.stage):
    from rehearsal import verify_survivor

    root = repo.root
    concurrent = rows is not None
    cluster = Cluster()
    require(cluster.socket == private(root / "target", directory=True), "unexpected restore target")
    stage(root, repo, record)
    name = pitr.boot(root, repo, cluster, record, False)
    with cluster.connect(name) as db, witness.connect(root) as sub, receipts(root) as store:
        isolated(db, root / "target")
        ledger(db, 3, 12)
        if concurrent:
            from live_deletions import confirmed
            require(confirmed(repo, index, sub, store, 4) == rows, "changed recovery evidence")
        else:
            rows = [retention.active(root, index, sub, store)]
        accounts = [row[1] for row in rows]
        require(events(db) == rows and compare(root, db, db, expected_floor=1) ==
                compare(root, sub, store, expected_floor=1), "different replayed deletion")
        require(state(db)["last"] == rows[-1][0] and {row[0] for row in db.execute("""
            SELECT id FROM users WHERE deleting_at IS NOT NULL
        """)} == set(accounts), "missing pending purge")
        if concurrent or "fork" in record:
            require(db.execute("""
                SELECT position, account FROM local_history.confirmed_jobs ORDER BY position
            """).fetchall() == [(n, user) for n, user, _ in rows], "missing confirmation in WAL")
        if "deletions" in record:
            from promotion_deletions import check_jobs
            check_jobs(db, index, rows, record["pending"])
        if "replacement" in record:
            require(db.execute("SELECT marker FROM after_replacement").fetchall() == [(1,)],
                    "missing post-backup change")
        require(db.execute("SELECT position FROM rotation_probe ORDER BY position").fetchall()
                == [(i,) for i in range(1, LIVE_SEGMENTS + 1)], "lost live change")
        require(db.execute("SELECT name FROM items WHERE created_by IN (SELECT id FROM rehearsal_control)")
                .fetchall() == [(f"Live {LIVE_SEGMENTS}",)] * 3, "missing final change")
        db.execute("DROP SCHEMA local_history CASCADE")
        cluster.apply_deletions(db, name, accounts)
    verify_survivor(cluster, name, marker=marker)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_LIVE_ROTATION") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong live rotation lab")
    if sys.argv[1:] == ["crash"]:
        crash(Repository(root))
    elif sys.argv[1:] == ["recover"]:
        recover(root)
    else:
        raise SystemExit(2)
