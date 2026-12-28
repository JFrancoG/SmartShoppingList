"""Physical backup and two isolated restorations after loss of the source and first vault."""
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid

from psycopg import sql

from archive import Archives, LIFETIME, private, publish, require
from integrated import isolated, ledger
from local import Cluster, HERE, state
from pitr_archive import Repository, SEGMENT, SIZE, chain, check_root
from promotion_archive import CHILD
from reconcile import refused
import vault
import witness


def verify_backup(directory, wal):
    subprocess.run(["pg_verifybackup", "--wal-directory", wal, directory], check=True,
                   capture_output=True, timeout=60)


def physical(cluster, root, repo, system, versioned, *, promoted=False):
    publisher = root / ("target" if promoted else "source")
    require(cluster.socket == publisher.resolve() and (not promoted or not (root / "source").exists()),
            "unexpected backup publisher")
    directory = publisher / "base"
    subprocess.run(["pg_basebackup", "-D", directory, "--no-password", "--checkpoint=fast",
                    "--wal-method=none", "--manifest-checksums=SHA256"], env=cluster.env,
                   check=True, capture_output=True, timeout=90)
    manifest = json.loads((directory / "backup_manifest").read_bytes())
    require(str(manifest["System-Identifier"]) == system and
            [r["Timeline"] for r in manifest["WAL-Ranges"]] == [2 if promoted else 1], "foreign backup")
    first = (directory / "backup_label").read_text().split("(file ", 1)[1].split(")", 1)[0]
    require((CHILD if promoted else SEGMENT).fullmatch(first), "unexpected first segment")
    verify_backup(directory, publisher / "db/pg_wal")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz", compresslevel=1) as output:
        output.add(directory, arcname="db")
    repo.save(f"base.{first}" if versioned else "base", buffer.getvalue())
    shutil.rmtree(directory)
    return first


def switch(db):
    name = db.execute("SELECT pg_walfile_name(pg_current_wal_insert_lsn())").fetchone()[0]
    db.execute("SELECT pg_switch_wal()")
    return name


def change_items(db, name):
    changed = db.execute("""
        UPDATE items SET name = %s, version = version + 1
        WHERE created_by IN (SELECT id FROM rehearsal_control)
    """, (name,))
    require(changed.rowcount == 3, "missing shopping fixture")
    return db.execute("SELECT pg_current_wal_insert_lsn()::text").fetchone()[0]


def capture(cluster, db, root, repo, system, size, *, versioned=False, expected_cursor=0):
    start = time.monotonic()
    first = physical(cluster, root, repo, str(system), versioned)
    record = dict(state(db), first=first, backup_s=time.monotonic() - start, major=18, segment_size=size)
    require(record["last"] == record["floor"] == expected_cursor, "unexpected initial cursor")
    record["early_lsn"] = change_items(db, "Pan")
    record["target"] = db.execute("SELECT clock_timestamp()").fetchone()[0].isoformat()
    samples = None
    previous = switch(db)
    if os.environ.get("SL_WAL_CAPACITY") == "1":
        from wal_capacity import measure
        samples = measure(db, previous)
    witness.wait_until(db, sql.SQL("SELECT clock_timestamp() > {}::timestamptz").format(
        sql.Literal(record["target"])))
    record["late_lsn"] = change_items(db, "Arroz")
    record["latest"] = db.execute("SELECT clock_timestamp()").fetchone()[0].timestamp()
    record["end"] = switch(db)
    names = recovery_segments(record)
    require(len(names) >= 3, "missing intermediate WAL")
    deadline = time.monotonic() + 45
    while not all((root / d / record["end"]).is_file() for d in vault.VAULTS):
        require(time.monotonic() < deadline, "archive timeout")
        time.sleep(0.1)
    for name in names:
        require(repo.segment(name) == repo.read("vault_a", name), "different WAL copies")
    if samples is not None:
        from wal_capacity import inventory
        record["capacity"] = inventory(db, repo, names, samples)
    return record


def prepare_archive(root, *, baseline=12, versioned=False):
    check_root(root)
    cluster = Cluster()
    require(cluster.socket == (root / "source").resolve(), "unexpected publisher")
    vault.seal(root)
    with cluster.connect(os.environ["SL_SOURCE"]) as db:
        witness.check_instance(db, root / "source")
        db.execute("SET TIME ZONE 'UTC'")
        system, size, mode = db.execute("""
            SELECT system_identifier, pg_size_bytes(current_setting('wal_segment_size')),
                   current_setting('archive_mode') FROM pg_control_system()
        """).fetchone()
        require(mode == "on" and size == SIZE, "unexpected archive configuration")
        publish(root / "control/system", str(system).encode())
        repo = Repository(root)
        command = shlex.join([sys.executable, str(HERE / "pitr_archive.py")]).replace("%", "%%") + " %f"
        db.execute(sql.SQL("ALTER SYSTEM SET archive_command = {}").format(sql.Literal(command)))
        db.execute("SELECT pg_reload_conf()")
        witness.wait_until(db, "SELECT current_setting('archive_command') <> ''")
        ledger(db, baseline, 12)
        if os.environ.get("SL_ROTATION") == "1":
            from wal_rotation import catalog
            records = [capture(cluster, db, root, repo, system, size, versioned=True) for _ in range(3)]
            record = catalog(repo, records)
        else:
            record = capture(cluster, db, root, repo, system, size, versioned=versioned)
    return repo, record


def prepare(root):
    repo, record = prepare_archive(root)
    cluster = Cluster()
    witness.subscribe(root)
    if os.environ.get("SL_WAL_COVERAGE") == "1":
        from rehearse_wal import exercise
        exercise(root, cluster, repo, record)
    repo.save("receipt", json.dumps(record).encode(), ("control",))
    # No final switch or export after this point. Only the witness will see the new deletion.
    with cluster.connect(os.environ["SL_SOURCE"]) as db:
        # Deliberately leave one ordinary acknowledged change in the open WAL segment.
        change_items(db, "Sal")


def recovery_segments(record):
    if os.environ.get("SL_WAL_CAPACITY") == "1":
        from wal_capacity import span
        return list(span(record["first"], record["end"]))
    return chain(record["first"], record["end"])


def validate(record):
    require(record["major"] == 18 and record["segment_size"] == SIZE, "incompatible recovery set")
    require(0 <= time.time() - record["time"] < LIFETIME, "expired recovery set")
    return recovery_segments(record)


def stage(root, repo, record):
    names = validate(record)
    target = private(root / "target", directory=True)
    require(not (target / "wal").exists(), "WAL already staged")
    with tempfile.TemporaryDirectory(dir=target) as scratch:
        for name in names:
            publish(Path(scratch) / name, repo.segment(name))
        Path(scratch).rename(target / "wal")


def boot(root, repo, cluster, record, earlier):
    target = root / "target"
    directory = target / "db"
    require(not directory.exists() and not (root / "source").exists(), "unsafe destination")
    with tarfile.open(fileobj=io.BytesIO(repo.read("vault_b", record.get("base", "base"))), mode="r:gz") as backup:
        backup.extractall(target, filter="data")
    verify_backup(directory, target / "wal")
    timeline = 2 if "fork" in record and (not earlier or record.get("base_timeline") == 2) else 1
    settings = f"""archive_mode = off
listen_addresses = ''
hot_standby = off
wal_level = logical
restore_command = 'cp ../wal/%f %p'
recovery_target_timeline = '{timeline}'
recovery_target_action = 'promote'
"""
    if earlier:
        settings += f"recovery_target_time = '{record['target']}'\n"
    publish(directory / "postgresql.auto.conf", settings.encode(), replace=True)
    publish(directory / "recovery.signal", b"")
    name = f"slrestore_{uuid.uuid4().hex}_testing"
    subprocess.run(["pg_ctl", "-D", directory, "-l", target / "server.log", "-w", "-t", "45",
                    "-o", f"-p {cluster.port} -k {target}", "start"], capture_output=True, check=True, timeout=55)
    # pg_ctl can return while the server is still replaying WAL and refusing connections.
    deadline = time.monotonic() + 45
    while subprocess.run(["pg_isready", "-q", "-d", "postgres"], env=cluster.env, timeout=5).returncode:
        require(time.monotonic() < deadline and (directory / "postmaster.pid").exists(), "replay failed")
        time.sleep(0.1)
    with cluster.connect("postgres") as db:
        isolated(db, target)
        require(db.execute("SELECT NOT pg_is_in_recovery(), system_identifier FROM pg_control_system()")
                .fetchone() == (True, int(private(root / "control/system").read_text())), "unexpected cluster")
        reached = db.execute("""
            SELECT pg_last_wal_replay_lsn() >= %s::pg_lsn, pg_last_wal_replay_lsn() >= %s::pg_lsn
        """, (record["early_lsn"], record["late_lsn"])).fetchone()
        require(reached == (True, not earlier), "unexpected WAL position")
        db.execute(sql.SQL("ALTER DATABASE sl54a_local_testing RENAME TO {}").format(sql.Identifier(name)))
    return name


def check_promotion_replay(db, earlier):
    if earlier:
        require(db.execute("SELECT to_regclass('promotion_probe')").fetchone() == (None,), "late transaction")
    else:
        require(db.execute("SELECT id FROM promotion_probe ORDER BY id").fetchall() == [(1,), (2,)],
                "missing or duplicated transaction")


def restore(root, repo, cluster, record, accounts, earlier, *, marker=None, baseline=12, expected_cursor=0):
    from rehearsal import verify_survivor

    start = time.monotonic()
    name = boot(root, repo, cluster, record, earlier)
    with cluster.connect(name) as db:
        target = root / "target"
        isolated(db, target)
        ledger(db, baseline, 12)
        expected = "Pan" if earlier else "Arroz"
        if "fork" in record:
            check_promotion_replay(db, earlier and record.get("base_timeline") != 2)
            if not earlier:
                expected = "Avena"
        if not earlier and "probe" in record:
            require(db.execute("SELECT max(at_second) FROM wal_lab.probes").fetchone() == (record["probe"],),
                    "missing WAL coverage marker")
            # No business traffic in quarantine. Remove the source-only guard before local purge.
            db.execute("DROP SCHEMA wal_lab CASCADE")
            expected = "Avena"
        items = db.execute("SELECT name FROM items WHERE created_by IN (SELECT id FROM rehearsal_control)")
        require(items.fetchall() == [(expected,)] * 3, "wrong replay point")
        cursor = state(db)
        require(cursor["source"] == record["source"] and cursor["last"] == cursor["floor"] == expected_cursor,
                "unexpected replay cursor")
        if expected_cursor:
            require(db.execute("""
                SELECT NOT EXISTS (SELECT FROM local_history.acceptances)
                   AND NOT EXISTS (SELECT FROM local_history.receipts)
                   AND NOT EXISTS (SELECT FROM local_history.confirmed_jobs)
                   AND NOT EXISTS (SELECT FROM local_history.purged_positions)
                   AND NOT EXISTS (SELECT FROM account_deletion_jobs WHERE accepted_at IS NOT NULL)
            """).fetchone() == (True,), "expired deletion evidence restored")
        require(accounts and db.execute("SELECT count(*) FROM users WHERE id = ANY(%s) AND deleting_at IS NULL",
                                        (accounts,)).fetchone() == (len(accounts),), "missing post-cut deletion fixture")
        db.execute("DROP SCHEMA local_history CASCADE")
        cluster.apply_deletions(db, name, accounts)
    verify_survivor(cluster, name, marker=marker or ("earlier" if earlier else "latest"))
    verified = time.monotonic()
    stop_restore(target)
    return verified - start, verified


def stop_restore(target):
    directory = target / "db"
    subprocess.run(["pg_ctl", "-D", directory, "-m", "fast", "-w", "stop"],
                   check=True, capture_output=True, timeout=60)
    shutil.rmtree(directory)


def recover(root):
    check_root(root)
    require(not (root / "source").exists() and not (root / "vault_a").exists()
            and not (root / "keys/recovery.key").exists(), "incomplete loss")
    start = time.monotonic()
    history = witness.history(root)
    vault.unseal(root)
    repo = Repository(root)
    record = json.loads(repo.read("control", "receipt"))
    names = validate(record)
    require(history["last"] == 1, "missing deletion")
    cutoff = f'{history["source"]}:{history["last"]}'
    with Archives() as store:
        store.write(store.journal, dict(history, rows=[]))
        refused(lambda: store.coverage(record, cutoff), "journal gap")
        store.write(store.journal, history)
        accounts = store.coverage(record, cutoff)
    require(len(accounts) == 1, "unexpected deletion count")
    require(not any(SEGMENT.fullmatch(p.name) and p.name > record["end"]
                    for p in (root / "vault_b").iterdir()), "unexpected archived tail")
    if os.environ.get("SL_WAL_CAPACITY") == "1":
        from wal_capacity import report
        data = record["capacity"]
        require((data["first"], data["last"]) == (names[0], names[-1]), "different capacity sample")
        print("WAL_CAPACITY", json.dumps(report(data)))
        print("PASS WAL capacity, PostgreSQL verified segment names across all fourteen projected days", flush=True)
    # Exercise a gap beyond the original 16-segment limit in the extended sample.
    missing = root / "vault_b" / names[16 if "capacity" in record else 1]
    original = private(missing).read_bytes()
    missing.unlink()
    refused(lambda: stage(root, repo, record), "missing archive object")
    publish(missing, original[:-1] + bytes([original[-1] ^ 1]))
    refused(lambda: stage(root, repo, record), "archive authentication failed")
    publish(missing, original, replace=True)
    refused(lambda: stage(root, repo, dict(record, major=17)), "incompatible recovery set")
    stage(root, repo, record)
    print("PASS pitr, missing and corrupt WAL and incomplete deletion history rejected", flush=True)
    cluster = Cluster()
    require(cluster.socket == (root / "target").resolve(), "unexpected target")
    staged = time.monotonic() - start
    latest, verified = restore(root, repo, cluster, record, accounts, False)
    print("PASS pitr, last archived commit recovered and both deletions applied", flush=True)
    earlier, _ = restore(root, repo, cluster, record, accounts, True)
    print("PASS pitr, timestamp excludes later commit and preserves both deletions", flush=True)
    print("PITR", json.dumps(dict(segments=len(names), wal_bytes=len(names) * SIZE,
          base_bytes=(root / "vault_b/base").stat().st_size, backup_s=record["backup_s"],
          archive_age_s=float(os.environ["SL_LOSS_TIME"]) - record["latest"],
          loss_to_verified_s=verified - float(os.environ["SL_LOSS_START"]),
          stage_s=staged, latest_s=latest, earlier_s=earlier)))


if __name__ == "__main__":
    recover(Path(os.environ["SL_LAB"]))
