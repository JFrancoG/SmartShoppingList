"""One disposable upgrade and recovery. The Swift test retains the original client tokens in memory."""
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

from psycopg import sql

import capacity
import cutover
from archive import Archives, Blocked, private, publish, require
from local import Cluster, HERE, checkpoint, state
from reconcile import capture, evidence, fingerprint, inventory, reconcile, refused, verify
from witness import check_instance

MIGRATIONS = (
    "CreateTodo", "CreateSharedShopping", "CreateAppleAuthentication", "AddGroupAdministration",
    "AddGroupMemberships", "AddStoreArchiving", "AddAccountPremiumAccess", "AddAppStoreSubscriptions",
    "AddContentProvenance", "AddAccountDeletion", "AddAccountDeletionJobs", "AddSubscriptionRecovery",
)
PREPARATIONS = ("account_deletion_jobs", "account_deletion_challenges", "group_administration_transfers")


def ledger(db, baseline, count):
    expected = [(f"SmartShoppingListServer.{name}", 1 if index < baseline else 2)
                for index, name in enumerate(MIGRATIONS[:count])]
    actual = db.execute("SELECT name, batch FROM _fluent_migrations ORDER BY batch, created_at, name").fetchall()
    require(actual == expected, "unexpected migration history")


def isolated(db, path):
    check_instance(db, path)
    require(db.execute("SELECT inet_server_addr() IS NULL AND current_setting('listen_addresses') = ''")
            .fetchone() == (True,), "unexpected listener")
    db.execute("SET TIME ZONE 'UTC'")


def snapshot(db, cluster, root, baseline):
    ledger(db, baseline, baseline)
    require(db.execute("SELECT to_regclass('account_deletion_jobs') IS NULL").fetchone() == (True,),
            "unexpected deletion support")
    with Archives() as store, db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        snap = db.execute("SELECT pg_export_snapshot()").fetchone()[0]
        dump = cluster.postgres(db.info.dbname, ["pg_dump", "-Fc", "--snapshot", snap])
        filename = store.save_snapshot(dict(source=str(uuid.uuid4()), last=0, floor=0, time=int(time.time()),
                                            baseline=baseline, original=inventory(db)), dump)
        store.snapshot(filename)
        publish(root / "name", filename.encode())


def install(db, filename, baseline):
    # This fixture has no writers or deletion routes before this point. Never assume that for a live DB.
    with Archives() as store, db.transaction():
        header, _ = store.snapshot(filename)
        require(header["baseline"] == baseline, "wrong baseline")
        require(db.execute("SELECT count(*) FROM account_deletion_jobs").fetchone() == (0,),
                "deletion coverage starts too late")
        db.execute((HERE / "install.sql").read_text())
        db.execute("UPDATE local_history.cursor_state SET source = %s", (header["source"],))
        reference = dict(snapshot=filename, inventory=inventory(db, True))
        if baseline == 3:
            reference["memberships"] = db.execute("""
                SELECT group_id::text,user_id::text,joined_at::text FROM group_memberships
                ORDER BY group_id,user_id
            """).fetchall()
        store.write(store.history / "upgraded.enc", reference)


def preparations(db, root, filename):
    # These three tables were empty or absent in the old copy. Bind the new operations to their users
    # before deletion clears the references. Never infer a new job from a missing account.
    with Archives() as store, db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        require(state(db)["last"] == 0, "late preparations")
        rows = {table: db.execute(f"SELECT jsonb_agg(t)::text FROM {table} t").fetchone()[0]
                for table in PREPARATIONS}
        record = dict(snapshot=filename, rows=rows)
        store.write(store.history / "prepared.enc", record)
        publish(root / "escrow" / "prepared.pin", fingerprint(record))


def cut(db, root, filename, baseline):
    with Archives() as store:
        cutoff = checkpoint(db, store)
        require(cutoff.endswith(":2"), "missing deletion")
    capture(db, root, filename, cutoff, baseline=baseline)
    publish(root / "cut", cutoff.encode())


def restore(cluster, name, filename, baseline, collision):
    with Archives() as store:
        header, dump = store.snapshot(filename)
        require(header["baseline"] == baseline, "wrong snapshot")
    with cluster.connect("postgres") as admin:
        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    cluster.postgres(name, ["pg_restore", "--single-transaction", "--exit-on-error",
                            "--no-owner", "--no-privileges"], dump)
    with cluster.connect(name) as db:
        isolated(db, cluster.socket)
        ledger(db, baseline, baseline)
        require(inventory(db) == header["original"], "legacy copy differs")
        if collision:
            table = "account_premium_access" if baseline == 3 else "account_deletion_tokens"
            db.execute(f"CREATE TABLE {table} (collision integer)")


def apply_preparations(db, root, filename, accounts):
    with Archives() as store:
        record, _ = store.read(store.history / "prepared.enc")
        require(record["snapshot"] == filename and
                fingerprint(record) == private(root / "escrow" / "prepared.pin").read_bytes(),
                "unexpected preparations")
    with db.transaction():
        for table in PREPARATIONS:
            db.execute(f"INSERT INTO {table} SELECT * FROM jsonb_populate_recordset(NULL::{table}, %s)",
                       (record["rows"][table],))
        users = db.execute("SELECT user_id FROM account_deletion_jobs WHERE state = 'prepared'").fetchall()
        require(len(users) == len(set(accounts)) == 2 and {user for user, in users} == set(accounts),
                "job and deletion mismatch")
        require(db.execute("SELECT count(*) FROM group_administration_transfers WHERE status = 'pending'")
                .fetchone() == (1,), "missing transfer")


def replay(cluster, db, root, filename, cutoff, baseline):
    with Archives() as store:
        header, _ = store.snapshot(filename)
        accounts = store.coverage(header, cutoff)
        upgraded, _ = store.read(store.history / "upgraded.enc")
        require(upgraded["snapshot"] == filename, "wrong upgrade reference")
    expected = upgraded["inventory"]
    with db.transaction():
        # Migration 5 timestamps the backfill locally. Restore only those dates, after matching every key.
        if baseline == 3:
            rows = upgraded["memberships"]
            actual = db.execute("""
                SELECT group_id::text,user_id::text FROM group_memberships ORDER BY group_id,user_id
            """).fetchall()
            require(actual == [(g, u) for g, u, _ in rows], "membership mismatch")
            db.cursor().executemany("""
                UPDATE group_memberships SET joined_at = %s WHERE group_id = %s AND user_id = %s
            """, [(at, g, u) for g, u, at in rows])
        require(inventory(db, True) == expected, "different upgrade")
    refused(lambda: apply_preparations(db, root, filename, accounts[:1]), "job and deletion mismatch")
    require(inventory(db, True) == expected, "partial preparations")
    apply_preparations(db, root, filename, accounts)
    cluster.apply_deletions(db, db.info.dbname, accounts)


def run(phase):
    root = private(Path(os.environ["SL_LAB"]), directory=True)
    require(re.fullmatch(r"/(?:private/)?tmp/sl54a\.[a-zA-Z0-9]{8}", str(root)), "unexpected lab")
    baseline = int(os.environ["SL_BASELINE"])
    require(baseline in (3, 8), "unknown baseline")
    switching = os.environ.get("SL_CUTOVER") == "1"
    profile = os.environ.get("SL_CAPACITY")
    require(not switching or (baseline == 3 and not profile), "invalid cutover")
    groups = capacity.PROFILES[profile] if profile else 0
    require(not groups or baseline == 3, "unexpected capacity baseline")

    def mark(event, **sizes):
        if groups:
            capacity.mark(root, event, **sizes)

    source = root / "source"
    filename = private(root / "name").read_text() if phase != "snapshot" else None
    if phase in ("snapshot", "install", "preparations", "cut"):
        os.environ.update(SL_PORT=os.environ["SL_SOURCE_PORT"], SL_SOCKET_DIR=str(source),
                          SL_PASSWORD=private(source / "password").read_text().strip())
        cluster = Cluster()
        with cluster.connect("sl54a_local_testing") as db:
            isolated(db, source)
            if phase == "snapshot":
                if groups:
                    capacity.seed(db, groups)
                    mark("snapshot", legacy=capacity.database_bytes(db))
                snapshot(db, cluster, root, baseline)
                if groups:
                    backup = root / "backups" / private(root / "name").read_text()
                    mark("backed_up", encrypted=private(backup).stat().st_size)
                return
            ledger(db, baseline, 12)
            if phase == "install":
                return install(db, filename, baseline)
            if phase == "preparations":
                return preparations(db, root, filename)
            if switching:
                cutover.fence(root, cluster, db)
            mark("cut")
            cut(db, root, filename, baseline)
        mark("stop")
        subprocess.run(["pg_ctl", "-D", source / "db", "-m", "fast", "-w", "stop"], check=True, timeout=60)
        (root / "keys" / "recovery.key").unlink()
        return

    if not switching or phase == "interrupt":
        require(not (source / "db" / "postmaster.pid").exists(), "source not stopped")
    if switching:
        if phase == "interrupt":
            cutover.restart_source(root)
        cutover.source_closed(root)
    target, failed = os.environ["SL_TARGET"], os.environ["SL_INTERRUPTED"]
    require(target != failed and all(re.fullmatch(r"slrestore_[0-9a-f]{32}_testing", n)
                                     for n in (target, failed)), "unexpected destination")
    cluster = Cluster()
    require(cluster.socket == root / "target", "unexpected socket")
    with cluster.connect("postgres") as admin:
        isolated(admin, root / "target")
    cutoff = private(root / "cut").read_text()
    if phase == "interrupt":
        require(not (root / "keys" / "recovery.key").exists(), "active key retained")
        (root / "escrow" / "recovery.key").rename(root / "keys" / "recovery.key")
        refused(lambda: evidence(root, filename, cutoff.split(":")[0] + ":1"), "unconfirmed cutoff")
    record = evidence(root, filename, cutoff)
    require(record["baseline"] == baseline, "wrong cutoff baseline")
    if phase == "interrupt":
        return restore(cluster, failed, filename, baseline, True)
    with cluster.connect(failed) as broken:
        ledger(broken, baseline, 6 if baseline == 3 else 10)
        table, column = ("users", "free_group_id") if baseline == 3 else ("apple_grants", "validation_id")
        require(not broken.execute("""
            SELECT 1 FROM information_schema.columns WHERE table_schema = 'public'
                AND table_name = %s AND column_name = %s
        """, (table, column)).fetchone(), "partial migration persisted")
    if phase == "restore":
        mark("restore")
        restore(cluster, target, filename, baseline, False)
        mark("restored")
        return

    with cluster.connect(target) as db:
        isolated(db, root / "target")
        ledger(db, baseline, 12)
        if phase == "reconcile":
            mark("migrated")
            replay(cluster, db, root, filename, cutoff, baseline)
            mark("replayed")
            with db.transaction(force_rollback=True):
                db.execute("DELETE FROM items")
                before = inventory(db)
                refused(lambda: reconcile(db, record, extra_groups=groups), "unexplained differences")
                require(inventory(db) == before, "partial reconciliation")
            mark("rollback")
            reconcile(db, record, extra_groups=groups)
            mark("reconciled")
            reconcile(db, record, extra_groups=groups)
            mark("repeated")
        else:
            require(phase == "verify" or (groups and phase in ("clone", "check-original")), "unknown phase")
            require(inventory(db, True) == record["inventory"], "restart drift")
            verify(db, baseline, extra_groups=groups)
            if phase == "verify":
                if switching:
                    cutover.bind_target(root, db, record)
                mark("verified")
            elif phase == "check-original":
                start = private(root / "load.lsn").read_text()
                wal = db.execute("SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), %s)::bigint",
                                 (start,)).fetchone()[0]
                capacity.finish(root, capacity.database_bytes(db), wal)
    if phase == "clone":
        name = os.environ["SL_LOAD"]
        require(name not in (target, failed) and re.fullmatch(r"slrestore_[0-9a-f]{32}_testing", name),
                "unexpected clone")
        with cluster.connect("postgres") as admin:
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(name), sql.Identifier(target)))
            lsn = admin.execute("SELECT pg_current_wal_insert_lsn()::text").fetchone()[0]
            publish(root / "load.lsn", lsn.encode())


if __name__ == "__main__":
    try:
        run(sys.argv[1])
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Integrated recovery blocked at {sys.argv[1]} ({label})")
