"""Rebuild synchronous protection from the promoted database in the private partition lab."""
import os
import sys
from threading import Event, Thread

from archive import Blocked, private, publish, require
from network_partition import DETACHED, confirm_read_only, events, fenced, rejected
from origin_loss import (connect, control, inspect, laboratory, seed_standby, source_instance,
                         synchronous_probe)
from reconcile import refused
from witness import identity, wait_until

SYNC = """
    SELECT NOT pg_is_in_recovery() AND current_setting('primary_conninfo') = ''
        AND current_setting('synchronous_commit') = 'remote_apply'
        AND current_setting('synchronous_standby_names') = 'sl54p'
        AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'origin_stream' AND (rolcanlogin OR rolreplication))
        AND (SELECT count(*) = 1 AND bool_and(application_name = 'sl54p' AND usename = 'replacement_stream'
             AND state = 'streaming' AND sync_state = 'sync') FROM pg_stat_replication)
"""


def old_source_closed(root):
    fenced(root, private(root / "returned.pin").read_bytes())
    rejected(root / "link")


def synchronized(writer):
    require(writer.execute(SYNC).fetchone() == (True,), "no synchronous replacement")


def standby_state(standby, root, boot, *, protected):
    require(identity(standby) == boot, "replacement changed")
    require(standby.execute("SELECT pg_is_in_recovery() AND NOT pg_is_wal_replay_paused()")
            .fetchone() == (True,), "replacement not replaying")
    confirm_read_only(standby)
    events(standby)
    return inspect(standby, root, protected=protected)


def validate_stream(root, writer, standby, boot):
    old_source_closed(root)
    synchronized(writer)
    timeline = writer.execute("SELECT timeline_id FROM pg_control_checkpoint()").fetchone()[0]
    require(identity(writer).split(b"/")[0] == boot.split(b"/")[0], "different cluster")
    upstream = standby.execute("""
        SELECT sender_host, sender_port, received_tli FROM pg_stat_wal_receiver WHERE status = 'streaming'
    """).fetchall()
    require(upstream == [(str(root / "target"), int(os.environ["SL_PORT"]), timeline)], "unexpected upstream")


def validate_pair(root, writer, standby, boot, *, protected):
    validate_stream(root, writer, standby, boot)
    expected = private(root / ("protected.pin" if protected else "recovered.pin")).read_bytes()
    require(inspect(writer, root, protected=protected) == expected
            and standby_state(standby, root, boot, protected=protected) == expected, "replica drift")


def reconnect(root, writer):
    # A missing replacement must prevent acknowledgement even if the primary has flushed locally.
    done = Event()

    def commit():
        with connect(root / "target") as client:
            client.execute("UPDATE origin_probe SET ready = false")
            done.set()

    Thread(target=commit, daemon=True).start()
    try:
        wait_until(writer, """
            SELECT EXISTS (SELECT FROM pg_stat_activity WHERE wait_event = 'SyncRep'
                           AND query = 'UPDATE origin_probe SET ready = false')
        """)
        require(not done.is_set(), "commit acknowledged without replacement")
    finally:
        control(root / "replacement", "start")
    wait_until(writer, SYNC)
    require(done.wait(30), "commit did not resume")


def prove_replay(root, writer, standby, boot, *, protected):
    require(standby.execute("SELECT ready FROM origin_probe").fetchall() == [(False,)], "missing probe")
    # The paused-replay probe restores the original value and proves receipt alone is insufficient.
    synchronous_probe(root / "target", writer, standby)
    validate_pair(root, writer, standby, boot, protected=protected)


def rebuild(root):
    target, replacement = root / "target", root / "replacement"
    old_source_closed(root)
    with connect(target) as writer:
        require(identity(writer) == private(root / "verified-restart").read_bytes()
                and inspect(writer, root) == private(root / "recovered.pin").read_bytes(), "unverified writer")
        require(writer.execute("""
            SELECT NOT pg_is_in_recovery() AND current_setting('primary_conninfo') = ''
                AND current_setting('synchronous_standby_names') = '' AND NOT EXISTS (SELECT FROM pg_stat_replication)
        """).fetchone() == (True,), "unexpected topology")
        refused(lambda: synchronized(writer), "no synchronous replacement")
        replacement.mkdir(mode=0o700)
        seed_standby(writer, target, replacement, role="replacement_stream", name="sl54p")
        writer.execute("ALTER SYSTEM SET synchronous_commit = 'remote_apply'")
        writer.execute("ALTER SYSTEM SET synchronous_standby_names = 'sl54p'")
        writer.execute("SELECT pg_reload_conf()")
        wait_until(writer, SYNC)
        # A session override can weaken a healthy synchronous configuration.
        writer.execute("SET synchronous_commit = local")
        refused(lambda: synchronized(writer), "no synchronous replacement")
        writer.execute("RESET synchronous_commit")
        with connect(replacement) as standby:
            first = identity(standby)
            validate_pair(root, writer, standby, first, protected=False)
        # A previously valid base backup and a stale readiness check cannot authorize this writer.
        control(replacement, "stop")
        wait_until(writer, "SELECT NOT EXISTS (SELECT FROM pg_stat_replication)")
        refused(lambda: synchronized(writer), "no synchronous replacement")
        reconnect(root, writer)
        with connect(replacement) as standby:
            boot = identity(standby)
            refused(lambda: standby_state(standby, root, first, protected=False), "replacement changed")
            prove_replay(root, writer, standby, boot, protected=False)
            publish(root / "replacement.pin", boot)
            publish(root / "writer.pin", source_instance(target))
    print("PASS redundancy, verified rebuild from promoted writer and synchronous replay", flush=True)


def interrupt(root):
    target = root / "target"
    # No final query or export from the writer after the new HTTP 201.
    private(root / "protected-receipt")
    boot = private(root / "replacement.pin").read_bytes()
    require(source_instance(target) == private(root / "writer.pin").read_bytes(), "writer changed")
    control(target, "stop")
    require(not (target / "db/postmaster.pid").exists(), "writer still running")
    old_source_closed(root)
    with connect(root / "replacement") as standby:
        wait_until(standby, DETACHED)
        recovered = standby_state(standby, root, boot, protected=True)
        publish(root / "protected.pin", recovered)
    print("PASS redundancy, both receipts on read-only replacement after writer outage", flush=True)


def resume(root):
    target = root / "target"
    old_source_closed(root)
    boot = private(root / "replacement.pin").read_bytes()
    with connect(root / "replacement") as standby:
        require(standby_state(standby, root, boot, protected=True) == private(root / "protected.pin").read_bytes(),
                "unexpected standby data")
        require(not (target / "db/postmaster.pid").exists(), "writer already running")
        control(target, "start")
        with connect(target) as writer:
            require(source_instance(target) != private(root / "writer.pin").read_bytes(), "writer did not restart")
            wait_until(writer, SYNC)
            validate_pair(root, writer, standby, boot, protected=True)
            writer.execute("UPDATE origin_probe SET ready = false")
            prove_replay(root, writer, standby, boot, protected=True)
            publish(root / "resumed.pin", identity(writer))


def verify(root):
    with connect(root / "target") as writer, connect(root / "replacement") as standby:
        require(identity(writer) == private(root / "resumed.pin").read_bytes(), "writer changed")
        validate_pair(root, writer, standby, private(root / "replacement.pin").read_bytes(), protected=True)
        publish(root / "redundancy-verified", b"ok")


if __name__ == "__main__":
    phases = {"rebuild": rebuild, "interrupt": interrupt, "resume": resume, "verify": verify}
    if len(sys.argv) != 2 or sys.argv[1] not in phases:
        sys.exit("Unknown redundancy phase")
    try:
        root = laboratory("SL_REDUNDANCY")
        require(os.environ.get("SL_PARTITION") == "1", "missing partition")
        private(root / "source", directory=True)
        private(root / "partition")
        private(root / "fence-verified")
        if sys.argv[1] != "rebuild":
            private(root / "replacement", directory=True)
        phases[sys.argv[1]](root)
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Redundancy blocked at {sys.argv[1]} ({label})")
