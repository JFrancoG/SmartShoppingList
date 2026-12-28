"""One frozen PostgreSQL timeline. Retire deletion evidence only after every dependent restore point."""
from datetime import timedelta
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time

from psycopg import sql

from archive import Archives, private, publish, require
from evidence_retention import AGE, age_terminal, events, install_tracking, records, retirement_floor
from integrated import isolated
from interrupted_deletion import confirm_job
from joint_handoff import disable
from local import Cluster, HERE
from origin_loss import NAME, connect
import pitr
from pitr_archive import Repository, SIZE, check_root
from receipt_continuity import READY, check_store, compare, install_pair, receipts, verify
from reconcile import refused
from rehearse_rotation import interrupt_between_vaults
import vault
from wal_rotation import CUT, MAX_AGE, catalog, classify, inspect, retire, rotation_intent
import witness
from witness_handoff import destroy_source, pin, trusted
from witness_recovery import proof, writer


def start(root):
    with connect(root / "source") as db, db.transaction():
        db.execute((HERE / "install.sql").read_text())
    repo, first = pitr.prepare_archive(root, baseline=3, versioned=True)
    repo.save("initial", json.dumps(first).encode(), ("control",))
    with connect(root / "source") as db, receipts(root) as store:
        isolated(store, root / "receipts")
        db.execute((HERE / "witness_guard.sql").read_text())
        promotion = os.environ.get("SL_LIVE_PROMOTION") == "1"
        if promotion:
            from live_promotion import seed
            seed(repo, first, db)
        install_pair(root, db, store, failover=promotion)
        install_tracking(db)
    print("PASS coordinated, original physical base and two synchronous stores ready", flush=True)


def live(root, db, sub, store, floor, *, count=1):
    trusted(root, sub, True)
    check_store(root, store, failover=os.environ.get("SL_LIVE_PROMOTION") == "1")
    require(db.execute(READY).fetchone() == (True,), "lost synchronous coverage")
    observed = compare(root, sub, store, expected_floor=floor)
    require(observed == compare(root, db, db, expected_floor=floor) and observed[0] == count
            and events(db) == events(sub), "different independent evidence")


def confirm(root):
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        live(root, db, sub, store, 0)
        confirm_job(db, 1)
        row, = records(db)
        refused(lambda: retirement_floor(0, 1, [row], row[1] + AGE, [1]), "unresolved deletion")


def terminal(root):
    with writer(root) as db:
        age_terminal(db)


def held(repo, sub, store):
    rows = sub.execute("SELECT position, account, recorded_at FROM local_history.held").fetchall()
    copies = store.execute("SELECT position, source, fingerprint FROM local_history.held").fetchall()
    origin, = sub.execute("SELECT source FROM local_history.cursor_state").fetchone()
    verify(pin(repo.root, "origin"), (origin, 1, 0), rows, copies)
    require(proof(origin, rows, 1) == repo.read("control", "hold"), "changed held deletion")
    return rows[0]


def replace(root):
    repo = Repository(root)
    first = json.loads(repo.read("control", "initial"))
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        live(root, db, sub, store, 0)
        record, = records(db)
        require(record[2], "unconfirmed purge")
        refused(lambda: retirement_floor(0, 1, [record], record[1] + AGE, [0]), "backup needs deletion")
        # Subscriber-local tables stay outside the publication and the publisher's new physical bases.
        sub.execute("CREATE TABLE local_history.held AS SELECT * FROM local_history.acceptances")
        store.execute("CREATE TABLE local_history.held AS SELECT * FROM local_history.receipts")
        repo.save("hold", proof(first["source"], events(db), 1), ("control",))
        require([held(repo, sub, store)] == events(db), "missing independent hold")
        with db.transaction():
            db.execute("LOCK TABLE account_deletion_jobs IN SHARE ROW EXCLUSIVE MODE")
            db.execute("SELECT 1 FROM local_history.cursor_state FOR UPDATE")
            require(records(db) == [record], "changed purge")
            for table in ("receipts", "acceptances"):
                require(db.execute(f"DELETE FROM local_history.{table} WHERE position = 1").rowcount == 1,
                        "unexpected history count")
            require(db.execute("""
                UPDATE local_history.cursor_state SET floor_id = 1 WHERE floor_id = 0 AND last_id = 1
            """).rowcount == 1, "unexpected cursor")
        require(compare(root, sub, store, expected_floor=1)[0] == 0, "dirty active history")
        held(repo, sub, store)
        print("PASS coordinated, pending purge refused and old evidence held independently", flush=True)
        cluster = Cluster()
        system = private(root / "control/system").read_text()
        generations = [first]
        for _ in range(2):
            generations.append(pitr.capture(cluster, db, root, repo, system, SIZE, versioned=True, expected_cursor=1))
        repo.save("generations", json.dumps(generations).encode(), ("control",))
        # Leave time for the simulated two-second cleanup retry before the second event expires.
        witness.wait_until(db, sql.SQL("SELECT clock_timestamp() > {}::timestamptz + interval '3 seconds'")
                           .format(sql.Literal(record[1])))


def seal(root):
    repo = Repository(root)
    rows = json.loads(repo.read("control", "generations"))
    with writer(root) as db, witness.connect(root) as sub, receipts(root) as store:
        live(root, db, sub, store, 1)
        held(repo, sub, store)
        confirm_job(db, 2)
        index = catalog(repo, rows)
        names = classify(index, CUT - 1).keep
        index.update(coordinated=True, active=proof(rows[0]["source"], events(sub), 2, floor=1).hex(),
                     pins={name: hashlib.sha256(repo.read("vault_b", name)).hexdigest() for name in names})
        repo.save("receipt", json.dumps(index, sort_keys=True).encode(), ("control",))
        for name in ("initial", "generations"):
            private(repo.path("control", name)).unlink()
    print("PASS coordinated, three bases sealed and later deletion confirmed beyond WAL", flush=True)
    if os.environ.get("SL_LIVE_PROMOTION") == "1":
        return  # Drop Swift connections before destroying the publisher mid-rotation.
    if os.environ.get("SL_LIVE_BACKUPS") == "1":
        from live_backups import exercise
        exercise(repo)
    elif os.environ.get("SL_LIVE_DELETIONS") == "1":
        from live_deletions import exercise
        exercise(repo)
    elif os.environ.get("SL_LIVE_ROTATION") == "1":
        from live_rotation import exercise
        exercise(repo)


def lose(root):
    destroy_source(root)
    private(root / "keys/recovery.key").unlink()
    with witness.connect(root) as sub, receipts(root) as store:
        trusted(root, sub, True)
        check_store(root, store)
        disable(sub, "loss_witness")
        disable(store, "loss_receipts")


def active(root, index, sub, store, *, enabled=False):
    trusted(root, sub, enabled)
    check_store(root, store, enabled=enabled, failover=os.environ.get("SL_LIVE_PROMOTION") == "1")
    require(compare(root, sub, store, expected_floor=1)[0] == 1, "missing active deletion")
    rows = events(sub)
    require(proof(index["records"][0]["source"], rows, 2, floor=1).hex() == index["active"],
            "changed active deletion")
    return rows[0]


def rotation(index, now, earlier, later, *additional):
    plan = classify(index, now)
    rows = index["records"]
    require(index["coordinated"] is True and len(rows) == 3 and plan.bases == tuple(r["base"] for r in rows[1:]),
            "two live replacements required")
    require(len({row["source"] for row in rows}) == 1 and rows[0]["last"] == rows[0]["floor"] == 0
            and all(row["last"] == row["floor"] == 1 for row in rows[1:]), "wrong recovery boundary")
    require(set(index["pins"]) == plan.keep | plan.retire, "untracked recovery dependency")
    instant = earlier[2] + AGE + timedelta(seconds=now - CUT)
    evidence = [(earlier[0], earlier[2], True), (later[0], later[2], False)]
    evidence.extend((number, recorded, False) for number, _, recorded in additional)
    require(retirement_floor(0, len(evidence), evidence, instant, [row["last"] for row in rows[1:]]) == 1,
            "wrong expiry boundary")
    return plan


def check_restores(repo, receipt):
    target = private(repo.root / "target", directory=True)
    require(not any(p.name in ("db", "wal") for p in target.iterdir()), "restore in progress")
    require(repo.read("control", "successor") == hashlib.sha256(receipt).digest(), "unverified replacement")


def authorize(repo, receipt, index, now):
    check_restores(repo, receipt)
    with witness.connect(repo.root) as sub, receipts(repo.root) as store:
        later = active(repo.root, index, sub, store)
        return rotation(index, now, held(repo, sub, store), later)


def replay(repo, index, now, record, marker, earlier):
    root = repo.root
    require(record["base"] in classify(index, now).bases, "expired generation")
    with witness.connect(root) as sub, receipts(root) as store:
        rows = [active(root, index, sub, store)]
        if record["last"] == 0:
            rows.insert(0, held(repo, sub, store))
    restore_rows(root, repo, record, rows, marker, earlier)


def restore_rows(root, repo, record, rows, marker, earlier, *, last=2):
    cluster = Cluster()
    require(cluster.socket == private(root / "target", directory=True), "unexpected target")
    journal = dict(source=record["source"], last=last, floor=record["last"], time=int(time.time()),
                   rows=[[n, str(account)] for n, account, _ in rows])
    with Archives() as archives:
        archives.write(archives.journal, journal)
        try:
            accounts = archives.coverage(record, journal["source"] + f":{last}")
            require(accounts == [account for _, account, _ in rows], "incorrect replay set")
        finally:
            private(archives.journal).unlink()
    pitr.stage(root, repo, record)
    pitr.restore(root, repo, cluster, record, accounts, earlier, marker=marker, baseline=3,
                 expected_cursor=record["last"])
    shutil.rmtree(root / "target/wal")


def release(repo, now, *, after_receipt=None):
    """Only the sealed decision permits a retry with a partially removed hold."""
    root = repo.root
    check_root(root)
    require(not (root / "source").exists(), "publisher still present")
    with private(repo.path("control", "receipt")).open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt = repo.read("control", "receipt")
        index = json.loads(receipt)
        check_restores(repo, receipt)
        plan = classify(index, now)
        inspect(repo, plan.keep, pins=index["pins"])
        intent = rotation_intent(receipt, plan)
        require(repo.read("control", "rotation") == intent, "different rotation")
        with witness.connect(root) as sub, receipts(root) as store:
            later = active(root, index, sub, store)
            if not repo.path("control", "release").exists():
                earlier = held(repo, sub, store)
                require(rotation(index, now, earlier, later) == plan, "changed expiry plan")
                repo.save("release", intent, ("control",))
            require(repo.read("control", "release") == intent, "different release")
            remove_held(repo, index["records"][0]["source"], sub, store, after_receipt)
            active(root, index, sub, store)
        path = repo.path("control", "hold")
        if path.exists():
            private(path).unlink()
        require(now <= index["records"][0]["original"] + MAX_AGE, "late evidence removal")


def remove_held(repo, origin, sub, store, after_receipt=None):
    # Remove the receipt first. The dated witness can still be checked independently on retry.
    with store.transaction():
        store.execute("LOCK TABLE local_history.held IN EXCLUSIVE MODE")
        if store.execute("SELECT FROM local_history.held").fetchone() is not None:
            held(repo, sub, store)
            require(store.execute("DELETE FROM local_history.held WHERE position = 1").rowcount == 1,
                    "missing held receipt")
    if after_receipt:
        after_receipt()
    with sub.transaction():
        sub.execute("LOCK TABLE local_history.held IN EXCLUSIVE MODE")
        rows = sub.execute("SELECT position, account, recorded_at FROM local_history.held").fetchall()
        if rows:
            require(proof(origin, rows, 1) == repo.read("control", "hold"),
                    "changed held deletion")
            require(sub.execute("DELETE FROM local_history.held WHERE position = 1").rowcount == 1,
                    "missing held deletion")
    for node in (sub, store):
        require(not node.execute("SELECT FROM local_history.held").fetchall(), "expired evidence retained")


def interrupted_release(repo):
    def stop():
        raise InterruptedError("simulated stop")

    try:
        release(repo, CUT + 1, after_receipt=stop)
    except InterruptedError as error:
        require(str(error) == "simulated stop", "unexpected interruption")
    else:
        raise AssertionError("release did not stop")
    with witness.connect(repo.root) as sub, receipts(repo.root) as store:
        require(sub.execute("SELECT position FROM local_history.held").fetchall() == [(1,)]
                and not store.execute("SELECT FROM local_history.held").fetchall(), "unexpected release progress")


def recover(root):
    require(not (root / "source").exists() and not (root / "keys/recovery.key").exists(), "incomplete loss")
    vault.unseal(root)
    repo = Repository(root)
    receipt = repo.read("control", "receipt")
    index = json.loads(receipt)
    old, middle, latest = index["records"]
    before, after = classify(index, CUT - 1), classify(index, CUT)
    inspect(repo, before.keep, pins=index["pins"])
    replay(repo, index, CUT - 1, old, "before", True)
    print("PASS coordinated, original target required both independent deletions", flush=True)
    refused(lambda: retire(repo, CUT), "missing archive object")
    successor = dict(middle, end=latest["end"], late_lsn=latest["late_lsn"])
    replay(repo, index, CUT - 1, successor, "successor", False)
    replay(repo, index, CUT - 1, latest, "newest", True)
    repo.save("successor", hashlib.sha256(receipt).digest(), ("control",))
    print("PASS coordinated, both successors recovered without the expired event", flush=True)
    refused(lambda: replay(repo, index, CUT, old, "expired", True), "expired generation")
    refused(lambda: release(repo, CUT), "incomplete or unknown inventory")
    with witness.connect(root) as sub, receipts(root) as store, store.transaction(force_rollback=True):
        require(store.execute("UPDATE local_history.held SET fingerprint = sha256('wrong'::bytea)").rowcount == 1,
                "fault not injected")
        refused(lambda: held(repo, sub, store), "divergent receipt")
    shared = repo.path("vault_b", latest["first"])
    data = private(shared).read_bytes()
    shared.unlink()
    refused(lambda: retire(repo, CUT), "incomplete or unknown inventory")
    publish(shared, data)
    require(not repo.path("control", "rotation").exists(), "premature retirement")
    print("PASS coordinated, obsolete restore, divergent evidence and missing shared WAL refused", flush=True)
    interrupt_between_vaults(root, before, after)
    refused(lambda: release(repo, CUT), "incomplete or unknown inventory")
    retire(repo, CUT + 1)
    print("PASS coordinated, hold survived interrupted cleanup until both vaults agreed", flush=True)
    interrupted_release(repo)
    release(repo, CUT + 2)
    release(repo, CUT + 2)
    require(not repo.path("control", "hold").exists(), "obsolete proof retained")
    print("PASS coordinated, interrupted receipt removal resumed without reviving the held event", flush=True)
    shutil.rmtree(private(root / "vault_a", directory=True))
    replay(repo, index, CUT + 2, middle, "earlier", True)
    replay(repo, index, CUT + 2, latest, "latest", False)
    print("PASS coordinated, both remaining bases replayed only the later deletion", flush=True)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_COORDINATED_RETENTION") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong coordinated retention lab")
    phase = sys.argv[1].removeprefix("coordinated-")
    {"start": start, "confirm": confirm, "terminal": terminal, "replace": replace,
     "seal": seal, "lose": lose, "recover": recover}[phase](root)
