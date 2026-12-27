"""Local-only PostgreSQL rehearsal. Never uses the server's environment or a network database."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

import psycopg
from psycopg import sql

from archive import Archives, Blocked, LIFETIME, keygen, private, require

HERE = Path(__file__).resolve().parent


class Cluster:
    def __init__(self):
        self.socket = private(Path(os.environ["SL_SOCKET_DIR"]), directory=True)
        self.port = int(os.environ["SL_PORT"])
        self.password = os.environ["SL_PASSWORD"]
        require("," not in str(self.socket) and 1024 <= self.port <= 65535 and self.password,
                "invalid local configuration")
        self.env = dict(PATH=os.environ["PATH"], PGHOST=str(self.socket), PGPORT=str(self.port),
                        PGUSER="vapor_test", PGPASSWORD=self.password, PGCONNECT_TIMEOUT="5")

    def connect(self, name):
        return psycopg.connect(host=str(self.socket), port=self.port, user="vapor_test",
                               password=self.password, dbname=name, connect_timeout=5, autocommit=True)

    def postgres(self, name, command, data=None):
        return subprocess.run([*command, "--no-password", "--dbname", name], env=self.env, input=data,
                              capture_output=True, timeout=120, check=True).stdout

    def replay(self, name, token):
        executable = HERE.parent / ".build/debug/SmartShoppingListServer"
        env = dict(SL_SOCKET=str(self.socket / f".s.PGSQL.{self.port}"), SL_PASSWORD=self.password,
                   SL_TARGET=name, SL_TOKEN=str(token))
        subprocess.run([executable, "local-recovery-replay"], env=env, check=True, capture_output=True, timeout=120)

    def restore(self, dump, accounts):
        # Never accept a destination name, overwrite a database or start the application.
        name = f"slrestore_{uuid.uuid4().hex}_testing"
        with self.connect("postgres") as admin:
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
            try:
                self.postgres(name, ["pg_restore", "--single-transaction", "--exit-on-error",
                                     "--no-owner", "--no-privileges"], dump)
                with self.connect(name) as target:
                    with target.transaction():
                        # pg_dump keeps the trigger on public.account_deletion_jobs. Keep its function
                        # until pg_restore completes, then discard the empty capture schema and trigger.
                        require(not target.execute("""
                            SELECT 1 FROM local_history.cursor_state
                            UNION ALL SELECT 1 FROM local_history.acceptances LIMIT 1
                        """).fetchone(), "unexpected journal data")
                        target.execute("DROP SCHEMA local_history CASCADE")
                    self.apply_deletions(target, name, accounts)
            except BaseException:
                admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
                raise
        return name

    def apply_deletions(self, target, name, accounts):
        token = uuid.uuid4()
        with target.transaction():
            target.execute("CREATE SCHEMA local_restore")
            target.execute("CREATE TABLE local_restore.guard_token(token uuid, applied boolean DEFAULT false)")
            target.execute("INSERT INTO local_restore.guard_token(token) VALUES (%s)", (token,))
            target.execute("CREATE TABLE local_restore.pending(id uuid PRIMARY KEY)")
            target.cursor().executemany("INSERT INTO local_restore.pending VALUES (%s)",
                                        [(account,) for account in set(accounts)])
        self.replay(name, token)
        require(target.execute("SELECT applied FROM local_restore.guard_token WHERE token = %s",
                               (token,)).fetchone() == (True,), "missing replay")
        require(not target.execute("""
            SELECT 1 FROM users WHERE deleting_at IS NOT NULL OR id IN
            (SELECT id FROM local_restore.pending) LIMIT 1
        """).fetchone(), "incomplete replay")
        target.execute("DROP SCHEMA local_restore CASCADE")


def state(db):
    require(db.execute("""
        SELECT 1 FROM pg_trigger WHERE tgrelid = 'public.account_deletion_jobs'::regclass
        AND tgname = 'local_acceptance' AND tgenabled IN ('O', 'A')
        AND tgfoid = 'local_history.record()'::regprocedure
    """).fetchone(), "missing journal trigger")
    source, last, floor = db.execute("SELECT source, last_id, floor_id FROM local_history.cursor_state").fetchone()
    return dict(source=str(source), last=last, floor=floor, time=int(time.time()))


def backup(db, cluster, name, store, *, publications=True):
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        header = state(db)
        snapshot = db.execute("SELECT pg_export_snapshot()").fetchone()[0]
        options = ["pg_dump", "-Fc", "--exclude-table-data=local_history.*", "--snapshot", snapshot]
        if not publications:
            options.append("--no-publications")
        dump = cluster.postgres(name, options)
        require(dump.startswith(b"PGDMP"), "missing dump")
    return store.save_snapshot(header, dump)


def checkpoint(db, store):
    with db.transaction():
        # Serialize expiry with acceptance. Only retire a contiguous prefix.
        db.execute("SELECT 1 FROM local_history.cursor_state FOR UPDATE")
        header = state(db)
        if store.journal.exists():
            previous, _ = store.read(store.journal)
            require(previous["source"] == header["source"] and previous["last"] <= header["last"],
                    "source mismatch or rewind")
        rows = db.execute("""
            SELECT position, account, recorded_at <= clock_timestamp() - %s * interval '1 second'
            FROM local_history.acceptances ORDER BY position
        """, (LIFETIME,)).fetchall()
        header["rows"] = []
        original_floor = cursor = header["floor"]
        for position, account, expired in rows:
            require(position == cursor + 1, "journal gap")
            cursor = position
            if expired and not header["rows"]:
                header["floor"] = position
            else:
                header["rows"].append([position, str(account)])
        require(cursor == header["last"], "journal truncated")
        if header["floor"] > original_floor:
            require(db.execute("SELECT to_regclass('local_history.receipts') IS NULL").fetchone() == (True,),
                    "joint retention required")
        db.execute("DELETE FROM local_history.acceptances WHERE position <= %s", (header["floor"],))
        db.execute("UPDATE local_history.cursor_state SET floor_id = %s", (header["floor"],))
    store.write(store.journal, header)
    require(store.read(store.journal) == (header, b""), "history verification failed")
    return f'{header["source"]}:{header["last"]}'


def run(args):
    if args.command == "keygen":
        keygen()
        return
    cluster = Cluster()
    if args.command == "restore":
        with Archives() as store:
            header, dump = store.snapshot(args.snapshot)
            accounts = store.coverage(header, args.cutoff)
            print(cluster.restore(dump, accounts))
        return
    name = os.environ["SL_SOURCE"]
    require(re.fullmatch(r"sl54a_[a-z0-9]{1,24}_testing", name), "unsafe source")
    with cluster.connect(name) as db:
        if args.command == "install":
            with db.transaction():
                db.execute((HERE / "install.sql").read_text())
            return
        if args.command in ("cutoff", "monitor"):
            header = state(db)
            cutoff = f'{header["source"]}:{header["last"]}'
            if args.command == "cutoff":
                print(cutoff)
            else:
                with Archives() as store:
                    store.monitor(cutoff)
            return
        with Archives() as store:
            checkpoint(db, store)
            store.prune()
            if args.command == "daily":
                filename = backup(db, cluster, name, store)
                cutoff = checkpoint(db, store)
                store.coverage(store.snapshot(filename)[0], cutoff)
                print(filename)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("keygen", "install", "daily", "checkpoint", "cutoff", "monitor"):
        commands.add_parser(command)
    restore = commands.add_parser("restore")
    restore.add_argument("snapshot")
    restore.add_argument("cutoff")
    args = parser.parse_args()
    # Do not let libpq inherit a service, hostaddr, startup options or a password file.
    for variable in list(os.environ):
        if variable.startswith("PG"):
            del os.environ[variable]
    try:
        run(args)
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"ALERT local-recovery {args.command} blocked ({label})")
