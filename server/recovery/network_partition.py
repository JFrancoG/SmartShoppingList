"""Partition the private replication route, keeping the primary and a separate control route alive."""
import os
import socket
import sys

import psycopg
from psycopg import sql

from archive import Blocked, private, publish, require
from cutover import drained, identity as database_id
from origin_loss import (NAME, check_restart, connect, control, inspect, laboratory, promote, replicate,
                         source_instance)
from reconcile import refused
from witness import identity, wait_until

REJECT = f"local {NAME} all reject\n".encode()
SYNC = """SELECT count(*) = 1 AND bool_and(application_name = 'sl54n' AND usename = 'origin_stream'
          AND state = 'streaming' AND sync_state = 'sync') FROM pg_stat_replication"""
DETACHED = """SELECT NOT EXISTS (SELECT FROM pg_stat_wal_receiver)
              AND pg_last_wal_replay_lsn() >= pg_last_wal_receive_lsn()"""


def prepare(root):
    route = root / "link"
    route.symlink_to(root / "source", target_is_directory=True)
    replicate(root, stream_host=route)
    with connect(root / "source") as writer:
        writer.execute("CREATE TABLE partition_probe (event text PRIMARY KEY)")
        publish(root / "database.pin", database_id(writer, NAME))


def disconnect(root, admin, standby):
    # Drop only the link used by the standby and its existing WAL stream. No machine network changes.
    route = root / "link"
    require(route.is_symlink() and route.samefile(root / "source"), "wrong route")
    require(admin.execute(SYNC).fetchone() == (True,), "unexpected replication")
    route.unlink()
    require(admin.execute("""
        SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_replication
        WHERE usename = 'origin_stream' AND application_name = 'sl54n'
    """).fetchall() == [(True,)], "stream still active")
    wait_until(standby, DETACHED)
    with socket.socket(socket.AF_UNIX) as probe:
        try:
            probe.connect(str(route / (".s.PGSQL." + os.environ["SL_PORT"])))
        except FileNotFoundError:
            return
    raise Blocked("route still open")


def controller(root):
    # A previous observation, even on an established session, is insufficient for promotion.
    try:
        return connect(root / "source", "postgres", via=root / "control")
    except psycopg.OperationalError as error:
        raise Blocked("control unavailable") from error


def same_primary(admin, root):
    require(database_id(admin, NAME) == private(root / "database.pin").read_bytes()
            and admin.execute("SELECT NOT pg_is_in_recovery()").fetchone() == (True,), "different primary")


def deny_new_sessions(root, admin):
    # This file is local to the primary. A replicated SQL permission change would also lock out the standby.
    source = root / "source"
    rules = private(source / "db/pg_hba.conf")
    require(rules.samefile(admin.execute("SHOW hba_file").fetchone()[0]), "wrong access file")
    before = admin.execute("SELECT pg_conf_load_time()").fetchone()[0]
    publish(rules, REJECT + rules.read_bytes(), replace=True)
    require(admin.execute("SELECT pg_reload_conf()").fetchone() == (True,), "reload failed")
    wait_until(admin, sql.SQL("SELECT pg_conf_load_time() > {}").format(sql.Literal(before)))


def rejected(directory):
    try:
        with connect(directory):
            raise Blocked("old writer admitted")
    except psycopg.OperationalError as error:
        # A dead socket, timeout or wrong password is never proof of a fence.
        require("pg_hba.conf rejects connection" in str(error), "unconfirmed rejection")


def fenced(root, boot):
    source = root / "source"
    require(source_instance(source) == boot, "primary changed")
    with controller(root) as admin:
        same_primary(admin, root)
        require(private(source / "db/pg_hba.conf").read_bytes().startswith(REJECT), "unfenced primary")
        rejected(source)
        drained(admin, NAME)


def eligible(root, standby, boot, cutoff):
    require(identity(standby) == private(root / "standby.pin").read_bytes(), "different standby")
    require(standby.execute("SELECT pg_is_in_recovery() AND NOT pg_is_wal_replay_paused()")
            .fetchone() == (True,), "standby unavailable")
    fenced(root, boot)
    require(cutoff is not None and standby.execute(
        "SELECT pg_last_wal_replay_lsn() >= %s::pg_lsn", (cutoff,)).fetchone() == (True,), "behind fence")
    require(not os.path.lexists(root / "link") and standby.execute(DETACHED).fetchone() == (True,),
            "stream still active")
    require(standby.execute("SELECT event FROM partition_probe").fetchall() == [("isolated",)],
            "missing isolated change")


def confirm_read_only(standby):
    try:
        with standby.transaction(force_rollback=True):
            standby.execute("INSERT INTO partition_probe VALUES ('premature')")
    except psycopg.errors.ReadOnlySqlTransaction:
        return
    raise Blocked("standby writable")


def isolate(root, admin, standby, boot):
    with connect(root / "source") as writer:
        disconnect(root, admin, standby)
        # Model a writer with weaker durability than the normal remote_apply setting.
        writer.execute("SET synchronous_commit = local")
        writer.execute("INSERT INTO partition_probe VALUES ('isolated')")
        require(standby.execute("SELECT * FROM partition_probe").fetchall() == [], "partition ineffective")
        refused(lambda: eligible(root, standby, boot, None), "unfenced primary")
        confirm_read_only(standby)
        deny_new_sessions(root, admin)
        refused(lambda: eligible(root, standby, boot, None), "live writer")
        # Reloading access rules does not stop an existing session from writing.
        with writer.transaction(force_rollback=True):
            writer.execute("INSERT INTO partition_probe VALUES ('still connected')")
    wait_until(admin, sql.SQL("SELECT NOT EXISTS (SELECT FROM pg_stat_activity WHERE datname = {})")
               .format(sql.Literal(NAME)))
    fenced(root, boot)
    # Force a durable WAL boundary in the maintenance database after all application writers have left.
    admin.execute("SET synchronous_commit = local")
    admin.execute("CREATE TABLE partition_cutoff (id int)")
    cutoff = admin.execute("SELECT pg_current_wal_flush_lsn()").fetchone()[0]
    refused(lambda: eligible(root, standby, boot, cutoff), "behind fence")
    confirm_read_only(standby)
    print("PASS partition, live primary, lingering session and stale standby blocked", flush=True)
    return cutoff


def recover(root):
    source, target = root / "source", root / "target"
    boot = private(root / "source.pin").read_bytes()
    require(source_instance(source) == boot, "primary changed")
    with controller(root) as admin, connect(target) as standby:
        same_primary(admin, root)
        inspect(standby, root)
        cutoff = isolate(root, admin, standby, boot)
        # Reconnect only to catch up. A permanently unavailable control or WAL path must stop here.
        (root / "link").symlink_to(source, target_is_directory=True)
        wait_until(admin, SYNC)
        wait_until(standby, sql.SQL("SELECT pg_last_wal_replay_lsn() >= {}::pg_lsn").format(sql.Literal(cutoff)))
        refused(lambda: eligible(root, standby, boot, cutoff), "stream still active")
        disconnect(root, admin, standby)
        # Simulate another partition after catching up. Do not rely on the still-open admin connection.
        (root / "control").rename(root / "offline")
        try:
            refused(lambda: eligible(root, standby, boot, cutoff), "control unavailable")
            confirm_read_only(standby)
        finally:
            (root / "offline").rename(root / "control")
        expected = inspect(standby, root)
        eligible(root, standby, boot, cutoff)
        promote(standby, target)
        require(inspect(standby, root) == expected, "drift on promotion")
        fenced(root, boot)
    control(source, "restart", extra_socket=root / "control")
    new_boot = source_instance(source)
    require(new_boot != boot, "primary did not restart")
    (root / "link").symlink_to(source, target_is_directory=True)
    rejected(root / "link")
    fenced(root, new_boot)
    with connect(target) as writer:
        require(identity(writer) == private(root / "standby.pin").read_bytes()
                and inspect(writer, root) == expected, "target changed")
        writer.execute("INSERT INTO partition_probe VALUES ('promoted')")
        events(writer)
        publish(root / "recovered.pin", inspect(writer, root))
    fenced(root, new_boot)
    publish(root / "returned.pin", new_boot)
    print("PASS partition, replay through fence and old primary rejected after restart", flush=True)


def events(db):
    require(db.execute("SELECT event FROM partition_probe ORDER BY event").fetchall()
            == [("isolated",), ("promoted",)], "unexpected writes")


def verify(root):
    with connect(root / "target") as writer:
        events(writer)
    fenced(root, private(root / "returned.pin").read_bytes())
    rejected(root / "link")
    check_restart(root)
    if (root / "verified-restart").exists():
        publish(root / "fence-verified", b"ok")


if __name__ == "__main__":
    phases = {"replicate": prepare, "recover": recover, "verify": verify}
    if len(sys.argv) != 2 or sys.argv[1] not in phases:
        sys.exit("Unknown partition phase")
    try:
        root = laboratory("SL_PARTITION")
        private(root / "source", directory=True)
        phases[sys.argv[1]](root)
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Partition blocked at {sys.argv[1]} ({label})")
