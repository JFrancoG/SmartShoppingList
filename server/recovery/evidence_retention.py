"""Expire a verified prefix of the deletion history in a disposable, socket-only lab."""
from contextlib import contextmanager
from datetime import timedelta
import os
import shutil
from pathlib import Path
import sys
import time

from archive import Archives, LIFETIME, SNAPSHOT, private, publish, require
from interrupted_deletion import GUARD, confirm_job
import joint_handoff as joint
from local import Cluster, backup, checkpoint
from origin_loss import NAME, connect, control
from pitr_archive import check_root
from receipt_continuity import check_store, compare, receipts
from reconcile import fingerprint, refused
import vault
import witness
from witness_handoff import destroy_source, grant, lose_backup, pin, restore_confirmed, trusted
from witness_recovery import writer

AGE = timedelta(seconds=LIFETIME)
CONTROLS = {"source", "origin", "snapshot", "standby", "subscription", "witness",
            "receipt-store", "receipt-oid", "senders"}
EXPIRED = {"confirmed-1", "confirmed-2", "old-snapshot"}


def retirement_floor(floor, last, records, now, cuts):
    """Use original event times, never the date of the latest export or replica."""
    require(now.tzinfo is not None and 0 <= floor <= last, "invalid retention clock or cursor")
    require(cuts and all(floor <= cut <= last for cut in cuts), "missing recovery coverage")
    require([row[0] for row in records] == list(range(floor + 1, last + 1)), "incomplete retention inventory")
    result = floor
    for position, recorded, purged in records:
        require(recorded.tzinfo is not None and recorded <= now, "invalid event time")
        if now - recorded >= AGE:
            require(position == result + 1, "noncontiguous expiry")
            require(purged is True, "unresolved deletion")
            require(position <= min(cuts), "backup needs deletion")
            result = position
    return result


def events(db):
    return db.execute("""
        SELECT position, account, recorded_at FROM local_history.acceptances ORDER BY position
    """).fetchall()


def records(db):
    return db.execute("""
        SELECT e.position, e.recorded_at, p.position IS NOT NULL AND u.id IS NULL
        FROM local_history.acceptances e LEFT JOIN local_history.purged_positions p USING (position)
        LEFT JOIN users u ON u.id = e.account
        ORDER BY e.position
    """).fetchall()


def senders(db):
    rows = db.execute("""
        SELECT w.pid, w.backend_start, r.pid, r.backend_start, p.pid, p.backend_start
        FROM local_history.witness_sender w CROSS JOIN local_history.receipt_sender r
        CROSS JOIN pg_stat_replication p WHERE p.application_name = 'handoff_replica'
          AND p.state = 'streaming' AND p.sync_state = 'sync'
          AND current_setting('synchronous_commit') = 'remote_apply'
          AND current_setting('synchronous_standby_names') = %s
    """, (joint.TRIO,)).fetchall()
    require(len(rows) == 1, "incomplete synchronous coverage")
    return fingerprint([str(value) for value in rows[0]])


@contextmanager
def cluster(root):
    with (writer(root) as db, connect(root / "target") as replica,
          witness.connect(root) as sub, receipts(root) as store):
        require(witness.identity(replica) == pin(root, "standby")
                and replica.execute("SELECT pg_is_in_recovery()").fetchone() == (True,), "unexpected replica")
        joint.subscribers(root, sub, store, {joint.WITNESS, joint.RECEIPTS})
        require(senders(db) == pin(root, "senders"), "changed synchronous senders")
        yield db, replica, sub, store


def verify_live(root, nodes, floor, last):
    db, replica, sub, store = nodes
    count, proof = compare(root, sub, store, expected_floor=floor)
    require(count == last - floor, "unexpected retained count")
    for node in (db, replica):
        require(compare(root, node, node, expected_floor=floor) == (count, proof)
                and events(node) == events(sub), "different retained history")
    joint.coverage(replica, sub, store)
    return proof


def journals(root, name):
    return [vault.version(root, location, name) / "history.enc" for location in vault.VAULTS]


def check_files(directory, names):
    paths = list(private(directory, directory=True).iterdir())
    require({path.name for path in paths} == set(names), "unexpected recovery files")
    for path in paths:
        require(private(path).stat().st_nlink == 1, "linked recovery file")


def inventory(root, archives, names):
    """Only retire the exact authenticated versions present in every location."""
    require(names and all(SNAPSHOT.fullmatch(name) for name in names), "unexpected snapshot name")
    check_files(archives.backups, names)
    for location in vault.VAULTS:
        directories = private(root / location, directory=True)
        require({p.name for p in directories.iterdir()} == set(names), "different vault inventory")
        for name in names:
            version = vault.version(root, location, name)
            check_files(version, (name, "history.enc"))
            snapshot = archives.snapshot(name)
            require(archives.read(version / name) == snapshot, "different backup")
            header, _ = snapshot
            history, payload = archives.read(version / "history.enc")
            require(not payload and history["source"] == header["source"] == pin(root, "origin").decode()
                    and history["last"] == header["last"], "different vault history")


def install_tracking(db):
    db.execute(GUARD)
    # Tracking jobs expire before the recovery window. Do not retain their session hashes.
    db.execute("""
        CREATE TABLE local_history.purged_positions (
            position bigint PRIMARY KEY REFERENCES local_history.acceptances(position) ON DELETE CASCADE
        );
        CREATE FUNCTION local_history.retire_confirmation() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE n bigint;
        BEGIN
            DELETE FROM local_history.confirmed_jobs WHERE job = OLD.id RETURNING position INTO STRICT n;
            INSERT INTO local_history.purged_positions(position) VALUES(n);
            RETURN OLD;
        END $$;
        CREATE TRIGGER retire_confirmation AFTER DELETE ON account_deletion_jobs
        FOR EACH ROW WHEN (OLD.state = 'completed' AND OLD.completed_at IS NOT NULL AND OLD.lease_id IS NULL)
        EXECUTE FUNCTION local_history.retire_confirmation();
    """)


def setup(root):
    joint.start(root)
    with writer(root) as db:
        install_tracking(db)
        publish(root / "control/senders", senders(db))


def first(root):
    with cluster(root) as nodes:
        db = nodes[0]
        publish(root / "control/confirmed-1", verify_live(root, nodes, 0, 1))
        confirm_job(db, 1)
        with Archives() as archives, db.transaction(force_rollback=True):
            db.execute("UPDATE local_history.acceptances SET recorded_at = clock_timestamp() - interval '15 days'")
            refused(lambda: checkpoint(db, archives), "joint retention required")
        record, = records(db)
        refused(lambda: retirement_floor(0, 1, [record], record[1] + AGE, [1]), "unresolved deletion")
    print("PASS retention, pending job protected even at expiry", flush=True)


def terminal(root):
    # Age just the completed fixture. The real worker performs the tracking cleanup.
    with cluster(root) as nodes:
        age_terminal(nodes[0])


def age_terminal(db):
    require(db.execute("""
        UPDATE account_deletion_jobs SET completed_at = clock_timestamp() - interval '7 days 1 second',
            expires_at = clock_timestamp() - interval '1 second'
        WHERE state = 'completed' AND lease_id IS NULL
          AND id IN (SELECT job FROM local_history.confirmed_jobs WHERE position = 1)
    """).rowcount == 1, "wrong terminal job")


def rotate(root):
    with cluster(root) as nodes, Archives() as archives:
        db, replica, sub, store = nodes
        require(verify_live(root, nodes, 0, 1) == pin(root, "confirmed-1"), "changed first acceptance")
        record, = records(db)
        require(record[2], "first deletion not purged")
        for node in (db, replica):
            require(node.execute("""
                SELECT NOT EXISTS (SELECT FROM local_history.confirmed_jobs)
                   AND NOT EXISTS (SELECT FROM account_deletion_jobs WHERE state = 'completed')
                   AND (SELECT count(*) FROM deleted_session_receipts) = 2
            """).fetchone() == (True,), "unexpected terminal cleanup")
        print("PASS retention, terminal cleanup kept only the purged position", flush=True)
        refused(lambda: retirement_floor(0, 1, [record], record[1] + AGE, [0, 1]), "backup needs deletion")
        old = vault.latest(root)
        publish(root / "control/old-snapshot", old.encode())
        # Snapshot headers have second resolution. The new version must be strictly younger.
        witness.wait_until(db, "SELECT date_trunc('second', clock_timestamp()) > recorded_at "
                               "FROM local_history.acceptances WHERE position = 1")
        name = backup(db, Cluster(), NAME, archives, publications=False)
        checkpoint(db, archives)
        vault.replicate(root, archives, name)
        inventory(root, archives, {old, name})
        for path in journals(root, name):
            require(archives.read(path) == archives.read(archives.journal), "different exported history")
    print("PASS retention, dependent backup blocked expiry until two verified copies", flush=True)


def history_after(db, floor, last):
    rows = [[p, str(account)] for p, account, _ in events(db) if p > floor]
    require([row[0] for row in rows] == list(range(floor + 1, last + 1)), "missing retained event")
    origin, = db.execute("SELECT source FROM local_history.cursor_state").fetchone()
    return dict(source=str(origin), last=last, floor=floor, rows=rows, time=int(time.time()))


def interrupt(root):
    with cluster(root) as nodes, Archives() as archives:
        db, replica, sub, store = nodes
        require(not (root / "control/quarantined").exists(), "recovery quarantined")
        publish(root / "control/confirmed-2", verify_live(root, nodes, 0, 2))
        confirm_job(db, 2)
        checkpoint(db, archives)
        old, fresh = pin(root, "old-snapshot").decode(), vault.latest(root)
        check_files(root / "control", CONTROLS | EXPIRED)
        check_files(archives.history, (".lock", "history.enc"))
        inventory(root, archives, {old, fresh})
        recorded = history_after(db, 0, 2)
        for version, last in ((old, 0), (fresh, 1)):
            for path in journals(root, version):
                history, _ = archives.read(path)
                require(history["floor"] == 0 and history["last"] == last
                        and history["rows"] == recorded["rows"][:last], "wrong archived prefix")
        exported, _ = archives.read(archives.journal)
        require(exported["rows"] == recorded["rows"] and exported["floor"] == 0
                and exported["last"] == 2, "wrong local history")
        previous, _ = archives.snapshot(old)
        current, _ = archives.snapshot(fresh)
        rows = records(db)
        now = rows[0][1] + AGE
        require(previous["last"] == 0 and current["last"] == 1
                and previous["time"] + LIFETIME <= now.timestamp() < current["time"] + LIFETIME,
                "unexpected backup ages")
        require(retirement_floor(0, 2, rows, now - timedelta(microseconds=1), [0, 1]) == 0,
                "premature expiry")
        require(retirement_floor(0, 2, rows, now, [current["last"]]) == 1, "unexpected expiry")
        with store.transaction(force_rollback=True):
            store.execute("UPDATE local_history.receipts SET fingerprint = sha256('wrong'::bytea) WHERE position = 1")
            refused(lambda: verify_live(root, nodes, 0, 2), "divergent receipt")
        require(verify_live(root, nodes, 0, 2) == pin(root, "confirmed-2"), "different cutoff")
        print("PASS retention, early expiry and divergent evidence refused", flush=True)

        # Freeze acceptance and worker claims before retiring the dependent versions.
        publish(root / "control/quarantined", fresh.encode())
        publish(archives.history / ".retiring", fresh.encode())
        with db.transaction():
            db.execute("LOCK TABLE account_deletion_jobs IN SHARE ROW EXCLUSIVE MODE")
            db.execute("SELECT 1 FROM local_history.cursor_state FOR UPDATE")
            require(records(db) == rows and db.execute("DELETE FROM local_history.admission").rowcount == 1,
                    "changed retention plan")
        for location in vault.VAULTS:
            directory = vault.version(root, location, old)
            for name in ("history.enc", old):
                private(directory / name).unlink()
            directory.rmdir()
        private(archives.backups / old).unlink()
        inventory(root, archives, {fresh})
        with db.transaction():
            db.execute("LOCK TABLE account_deletion_jobs IN SHARE ROW EXCLUSIVE MODE")
            db.execute("SELECT 1 FROM local_history.cursor_state FOR UPDATE")
            require(records(db) == rows and senders(db) == pin(root, "senders"), "changed retention plan")
            for table in ("receipts", "acceptances"):
                result = db.execute(f"DELETE FROM local_history.{table} WHERE position = 1")
                require(result.rowcount == 1, "wrong deletion count")
            require(db.execute("""
                UPDATE local_history.cursor_state SET floor_id = 1 WHERE floor_id = 0 AND last_id = 2
            """).rowcount == 1, "unexpected cursor")
        # Simulate the coordinator exiting after COMMIT, before rewriting the encrypted journals.
        publish(root / "control/retained", verify_live(root, nodes, 1, 2))
    print("PASS retention, expired prefix removed synchronously with cleanup still fenced", flush=True)


def resume(root):
    from rehearsal import cli

    name = vault.latest(root)
    require(pin(root, "quarantined") == name.encode(), "unexpected cleanup")
    cli("restore", name, pin(root, "origin").decode() + ":2", refusal="retention interrupted")
    with cluster(root) as nodes, Archives(resume_retention=True) as archives:
        db, replica, sub, store = nodes
        check_files(root / "control", CONTROLS | EXPIRED | {"quarantined", "retained"})
        check_files(archives.history, (".lock", "history.enc", ".retiring"))
        require(private(archives.history / ".retiring").read_bytes() == name.encode(), "missing cleanup marker")
        refused(lambda: compare(root, sub, store), "incomplete deletion history")
        require(verify_live(root, nodes, 1, 2) == pin(root, "retained"), "changed retained evidence")
        require(db.execute("SELECT count(*) FROM local_history.admission").fetchone() == (0,),
                "premature admission")
        inventory(root, archives, {name})
        require(archives.snapshot(name)[0]["last"] == 1, "wrong surviving cutoff")
        journal = history_after(db, 1, 2)
        previous, _ = archives.read(journals(root, name)[0])
        clean = dict(source=journal["source"], time=previous["time"], floor=1, last=1, rows=[])
        archives.write(archives.journal, clean)
        for path in journals(root, name):
            publish(path, private(archives.journal).read_bytes(), replace=True)
            require(archives.read(path) == (clean, b""), "vault journal not cleaned")
        archives.write(archives.journal, journal)
        cutoff = journal["source"] + ":2"
        refused(lambda: archives.coverage(dict(journal, last=0), cutoff), "missing coverage")
        require(len(archives.coverage(archives.snapshot(name)[0], cutoff)) == 1, "wrong replay count")
        require(archives.read(archives.journal) == (journal, b""), "local journal not cleaned")
        for item in EXPIRED:
            private(root / "control" / item).unlink()
        check_files(root / "control", CONTROLS | {"quarantined", "retained"})
        for node in (db, replica):
            require(not node.execute("SELECT position FROM local_history.purged_positions").fetchall(),
                    "expired position retained")
            require(node.execute("SELECT position FROM local_history.confirmed_jobs").fetchall() == [(2,)],
                    "expired confirmation retained")
        require(verify_live(root, nodes, 1, 2) == pin(root, "retained"), "different retained evidence")
        require(senders(db) == pin(root, "senders"), "unverified senders")
        grant(db, joint.TRIO)
        (archives.history / ".retiring").unlink()
        (root / "control/quarantined").unlink()
    print("PASS retention, restart cleaned both vaults and rejected obsolete restore", flush=True)


def final(root):
    with cluster(root) as nodes:
        check_files(root / "control", CONTROLS | {"retained"})
        db = nodes[0]
        proof = verify_live(root, nodes, 1, 3)
        confirm_job(db, 3)
        publish(root / "control/retained", proof, replace=True)
    print("PASS retention, worker resumed and next acceptance kept its original sequence", flush=True)


def lose(root):
    with cluster(root) as nodes:
        require(verify_live(root, nodes, 1, 3) == pin(root, "retained"), "different final proof")
    destroy_source(root)
    control(root / "target", "stop")
    shutil.rmtree(root / "target")
    (root / "target").mkdir(mode=0o700)
    lose_backup(root)


def restore(root):
    with witness.connect(root) as sub, receipts(root) as store:
        trusted(root, sub, True)
        check_store(root, store, failover=True)
        count, proof = compare(root, sub, store, expected_floor=1)
        require(count == 2 and proof == pin(root, "retained"), "unconfirmed final history")
    restore_confirmed(root, 3, proof, expected_floor=1)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_EVIDENCE_RETENTION") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong evidence retention lab")
    phase = sys.argv[1].removeprefix("retention-")
    {"start": setup, "first": first, "terminal": terminal, "backup": rotate, "interrupt": interrupt,
     "resume": resume, "final": final, "lose": lose, "restore": restore}[phase](root)
