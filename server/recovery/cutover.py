"""One-way admission on disposable Unix-socket clusters. No production switch or automatic failback."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from threading import Barrier
import time

import psycopg
from psycopg import sql

from archive import Blocked, private, publish, require
from local import Cluster
from reconcile import evidence, fingerprint, inventory, lock_inventory, refused, verify
from witness import check_instance

SOURCE = "sl54a_local_testing"


def identity(admin, name):
    row = admin.execute("""
        SELECT system_identifier::text, oid FROM pg_database CROSS JOIN pg_control_system()
        WHERE datname = %s
    """, (name,)).fetchone()
    require(row is not None, "missing database")
    return fingerprint([*row, name])


def drained(admin, name, exempt=None):
    require(admin.execute("""
        SELECT NOT EXISTS (SELECT FROM pg_stat_activity WHERE datname = %s
                           AND pid <> %s)
    """, (name, exempt or -1)).fetchone() == (True,), "live writer")
    require(admin.execute("SELECT count(*) FROM pg_prepared_xacts WHERE database = %s",
                          (name,)).fetchone() == (0,), "prepared transaction")


def idle_worker(db):
    require(db.execute("""
        SELECT count(*) FROM account_deletion_jobs
        WHERE lease_id IS NOT NULL OR lease_until IS NOT NULL OR state IN ('accepted','purging')
    """).fetchone() == (0,), "unfinished work")


def fence(root, cluster, db):
    # The Swift source has shut down. Keep only the cut coordinator, never kill another session.
    require(db.info.dbname == SOURCE and cluster.socket == (root / "source").resolve(), "wrong source")
    with cluster.connect("postgres") as admin, cluster.connect(SOURCE) as old:
        check_instance(admin, root / "source")
        old.execute("BEGIN")
        old.execute("UPDATE items SET version = version + 1")
        old.execute("PREPARE TRANSACTION 'cutover_pending'")
        with old.transaction(force_rollback=True):
            old.execute("UPDATE groups SET name = 'Uncommitted'")
            admin.execute("ALTER DATABASE sl54a_local_testing ALLOW_CONNECTIONS false")
            refused(lambda: drained(admin, SOURCE, db.info.backend_pid), "live writer")
        # libpq closing its socket does not synchronise with the backend leaving pg_stat_activity.
        pid = old.info.backend_pid
        old.close()
        deadline = time.monotonic() + 5
        while admin.execute("SELECT 1 FROM pg_stat_activity WHERE pid = %s", (pid,)).fetchone():
            require(time.monotonic() < deadline, "old session still running")
            time.sleep(0.05)
        refused(lambda: drained(admin, SOURCE, db.info.backend_pid), "prepared transaction")
        db.execute("ROLLBACK PREPARED 'cutover_pending'")
        drained(admin, SOURCE, db.info.backend_pid)
        with db.transaction(force_rollback=True):
            db.execute("""
                UPDATE account_deletion_jobs SET lease_id = gen_random_uuid(), lease_until = now() + interval '1 minute'
                WHERE state = 'data_deleted'
            """)
            refused(lambda: idle_worker(db), "unfinished work")
        idle_worker(db)
        publish(root / "source.pin", identity(admin, SOURCE))


def source_closed(root):
    directory = private(root / "source", directory=True)
    settings = dict(host=str(directory), port=int(os.environ["SL_SOURCE_PORT"]), user="vapor_test",
                    password=private(directory / "password").read_text().strip(), autocommit=True, connect_timeout=5)
    with psycopg.connect(**settings, dbname="postgres") as admin:
        check_instance(admin, directory)
        require(identity(admin, SOURCE) == private(root / "source.pin").read_bytes(), "source identity changed")
        require(admin.execute("""
            SELECT NOT datallowconn AND current_setting('listen_addresses') = ''
            FROM pg_database WHERE datname = %s
        """, (SOURCE,)).fetchone() == (True,), "source not fenced")
        drained(admin, SOURCE)
        try:
            with psycopg.connect(**settings, dbname=SOURCE):
                raise Blocked("source reconnected")
        except psycopg.OperationalError as error:
            require("not currently accepting connections" in str(error), "unexpected source failure")


def target_pin(db, record):
    # Also pin the target's own migration IDs and timestamps across both boots.
    ledger = db.execute("SELECT jsonb_agg(m ORDER BY name)::text FROM _fluent_migrations m").fetchone()[0]
    return fingerprint([identity(db, db.info.dbname).hex(), fingerprint(record).hex(), ledger])


def bind_target(root, db, record):
    pin = target_pin(db, record)
    first = root / "first.pin"
    if not first.exists():
        publish(first, pin)
    else:
        require(private(first).read_bytes() == pin, "different restart")
        publish(root / "second.pin", pin)


def validate(root, db):
    db.execute("SET TIME ZONE 'UTC'")
    require(db.execute("SHOW listen_addresses").fetchone() == ("",), "unexpected listener")
    require((root / "integrated-3").is_file(), "missing client checks")
    private(root / "integrated-3")
    filename = private(root / "name").read_text()
    record = evidence(root, filename, private(root / "cut").read_text())
    require(record["baseline"] == 3 and target_pin(db, record) == private(root / "first.pin").read_bytes()
            == private(root / "second.pin").read_bytes(), "wrong target or cutoff")
    require(inventory(db, True) == record["inventory"], "changed target")
    idle_worker(db)
    verify(db, 3)


def admitted(db):
    return db.execute("SELECT EXISTS (SELECT FROM pg_roles WHERE rolname = 'cutover_writer')").fetchone()[0]


def claim(root, cluster, name, barrier=None, crash=False):
    # Serialise contenders at this one target. The role itself is the durable, non-reusable decision.
    with cluster.connect("postgres") as control, control.transaction():
        check_instance(control, root / "target")
        if barrier:
            barrier.wait(timeout=15)
        won = control.execute("SELECT pg_try_advisory_xact_lock(54013)").fetchone()[0]
        if barrier:
            barrier.wait(timeout=15)
        if not won:
            return None
        require(not admitted(control), "already admitted")
        return grant_writer(root, cluster, name, crash)


def grant_writer(root, cluster, name, crash):
    with cluster.connect(name) as db, db.transaction():
        check_instance(db, root / "target")
        db.execute("SET LOCAL lock_timeout = '3s'")
        drained(db, name, db.info.backend_pid)
        lock_inventory(db)
        validate(root, db)
        source_closed(root)
        secret = secrets.token_hex(32)
        expiry = db.execute("SELECT (now() + interval '3 minutes')::text").fetchone()[0]
        db.execute(sql.SQL("CREATE ROLE cutover_writer LOGIN PASSWORD {} VALID UNTIL {}").format(
            sql.Literal(secret), sql.Literal(expiry)))
        db.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO cutover_writer")
        # Fluent issues CREATE TABLE IF NOT EXISTS even with the complete ledger.
        db.execute("GRANT CREATE ON SCHEMA public TO cutover_writer")
        db.execute("REVOKE INSERT, UPDATE, DELETE ON _fluent_migrations, rehearsal_control FROM cutover_writer")
        db.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO cutover_writer")
        if crash:
            os._exit(73)  # Simulate coordinator death with uncommitted permissions.
        return secret


def restart_source(root):
    # Bring the old cluster back before the first attempt at migrating the destination.
    source = private(root / "source", directory=True)
    port = int(os.environ["SL_SOURCE_PORT"])
    subprocess.run(["pg_ctl", "-D", source / "db", "-l", source / "server.log", "-w", "-o",
                    f"-h '' -p {port} -k {source} -c max_prepared_transactions=2", "start"],
                   check=True, timeout=60, capture_output=True)


def rehearse_failures(root, cluster, name):
    source_closed(root)
    with cluster.connect(name) as db:
        check_instance(db, root / "target")
        validate(root, db)
        drained(db, name, db.info.backend_pid)
        require(not admitted(db), "writer before recovery")
        refused(lambda: claim(root, cluster, name), "live writer")
        db.execute("UPDATE items SET version = version + 1")
    refused(lambda: claim(root, cluster, name), "changed target")
    with cluster.connect(name) as db:
        db.execute("UPDATE items SET version = version - 1")

    marker = root / "integrated-3"
    marker.rename(root / "held")
    refused(lambda: claim(root, cluster, name), "missing client checks")
    (root / "held").rename(marker)
    for pin_name, reason in (("second.pin", "wrong target or cutoff"), ("source.pin", "source identity changed")):
        pin = root / pin_name
        actual = private(pin).read_bytes()
        publish(pin, b"other cluster", replace=True)
        refused(lambda: claim(root, cluster, name), reason)
        publish(pin, actual, replace=True)

    interrupted = subprocess.run([sys.executable, __file__, "interrupt"], timeout=45)
    with cluster.connect(name) as db:
        require(interrupted.returncode == 73 and not admitted(db), "partial admission")
        validate(root, db)


def candidate(root, cluster, name, barrier):
    secret = claim(root, cluster, name, barrier)
    if secret is None:
        return False
    try:
        refused(lambda: claim(root, cluster, name), "already admitted")
        env = dict(PATH=os.environ["PATH"], HOME=os.environ["HOME"], SL_LAB=os.environ["SL_LAB"], SL_BASELINE="3",
                   SL_CUTOVER="1", SL_TARGET=name, SL_WRITER_DB=name, SL_WRITER_SECRET=secret,
                   SL_PORT=str(cluster.port))
        subprocess.run(["swift", "test", "--skip-build", "--filter", "admittedCutoverWriter"],
                       env=env, timeout=120, check=True)
        private(root / "writer-finished")
    finally:
        with cluster.connect(name) as db:
            db.execute("ALTER ROLE cutover_writer NOLOGIN PASSWORD NULL")
    return True


def reopen(root, cluster, name):
    rehearse_failures(root, cluster, name)
    print("PASS cutover checks, drained source, rejected reconnect and rolled back interrupted admission", flush=True)
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        candidates = [pool.submit(candidate, root, cluster, name, barrier) for _ in range(2)]
        require(sum(task.result() for task in candidates) == 1, "wrong writer count")
    source_closed(root)
    refused(lambda: claim(root, cluster, name), "already admitted")
    with cluster.connect(name) as db:
        drained(db, name, db.info.backend_pid)
        require(db.execute("""
            SELECT (SELECT count(*) FROM items) = 4 AND (SELECT count(*) FROM groups) = 2
                AND (SELECT count(*) FROM items i JOIN stores s ON s.id = i.store_id WHERE s.name = 'Destino') = 1
                AND (SELECT count(*) FROM account_deletion_jobs WHERE state = 'completed'
                     AND apple_outcome = 'confirmed') = 2 AND NOT EXISTS (SELECT FROM account_deletion_tokens)
                AND NOT (SELECT rolcanlogin FROM pg_roles WHERE rolname = 'cutover_writer')
        """).fetchone() == (True,), "writer result mismatch")
    publish(root / "cutover-verified", b"ok")


if __name__ == "__main__":
    try:
        root = private(Path(os.environ["SL_LAB"]), directory=True)
        cluster = Cluster()
        name = os.environ["SL_TARGET"]
        require(re.fullmatch(r"/(?:private/)?tmp/sl54a\.[a-zA-Z0-9]{8}", str(root)) and
                re.fullmatch(r"slrestore_[0-9a-f]{32}_testing", name) and cluster.socket == root / "target"
                and os.environ["SL_CUTOVER"] == "1" and name != os.environ["SL_INTERRUPTED"], "wrong lab")
        if sys.argv[1:] == ["interrupt"]:
            claim(root, cluster, name, crash=True)
        else:
            require(not sys.argv[1:], "unknown action")
            reopen(root, cluster, name)
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Cutover blocked ({label})")
