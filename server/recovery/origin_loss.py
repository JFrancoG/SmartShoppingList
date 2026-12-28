"""Simulate abrupt loss of the only primary. The private physical standby stays isolated."""
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from threading import Event, Thread

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from archive import Blocked, private, publish, require
from integrated import isolated, ledger
from reconcile import fingerprint, inventory, refused, verify
from witness import identity, wait_until

NAME = "sl54a_local_testing"


def connect(directory, database=NAME, *, via=None):
    db = psycopg.connect(host=str(via or directory), port=int(os.environ["SL_PORT"]), user="vapor_test",
                         password=private(directory / "password").read_text().strip(),
                         dbname=database, connect_timeout=5, autocommit=True)
    isolated(db, directory)
    return db


def control(directory, action, *, extra_socket=None):
    command = ["pg_ctl", "-D", directory / "db", "-w", "-t", "45"]
    if action in ("start", "restart"):
        port = int(os.environ["SL_PORT"])
        sockets = f"{directory},{extra_socket}" if extra_socket else str(directory)
        command.extend(["-l", directory / "server.log", "-o", f"-h '' -p {port} -k {sockets}"])
    if action == "stop":
        command.extend(["-m", "immediate"])
    subprocess.run([*command, action], check=True, capture_output=True, timeout=55)


def source_instance(source):
    # Bind the destructive fault to the temporary postmaster we configured, without a final SQL probe.
    data = private(source / "db", directory=True)
    lines = private(data / "postmaster.pid").read_text().splitlines()
    require(len(lines) >= 4 and Path(lines[1]).samefile(data) and lines[3] == os.environ["SL_PORT"],
            "unexpected primary")
    return fingerprint(lines[:4])


def applied(db):
    require(db.execute("SELECT ready FROM origin_probe").fetchall() == [(True,)], "behind acknowledged writes")


def synchronous_probe(writer_directory, primary, replica):
    # A primary-local commit and a receipt of WAL bytes are both insufficient until replay.
    done = Event()

    def commit():
        with connect(writer_directory) as writer:
            writer.execute("UPDATE origin_probe SET ready = true")
        done.set()

    replica.execute("SELECT pg_wal_replay_pause()")
    try:
        Thread(target=commit, daemon=True).start()
        wait_until(primary, """
            SELECT EXISTS (SELECT FROM pg_stat_activity WHERE wait_event = 'SyncRep'
                           AND query = 'UPDATE origin_probe SET ready = true')
        """)
        wait_until(replica, """
            SELECT pg_get_wal_replay_pause_state() = 'paused'
                   AND pg_last_wal_receive_lsn() > pg_last_wal_replay_lsn()
        """)
        refused(lambda: applied(replica), "behind acknowledged writes")
        require(not done.is_set(), "early acknowledgement")
    finally:
        replica.execute("SELECT pg_wal_replay_resume()")
    require(done.wait(30), "replication did not resume")
    applied(replica)


def seed_standby(primary, source, target, *, role, name, stream_host=None, archive_after_promotion=False,
                 witness_failover=False, seed=None):
    isolated(primary, source)
    require(private(source, directory=True) != private(target, directory=True)
            and not any(target.iterdir()), "standby must be empty")
    port = int(os.environ["SL_PORT"])
    password = secrets.token_hex(32)
    primary.execute(sql.SQL("CREATE ROLE {} LOGIN REPLICATION PASSWORD {}").format(
        sql.Identifier(role), sql.Literal(password)))
    if seed is not None:
        seed(target)
    else:
        env = dict(PATH=os.environ["PATH"], PGHOST=str(source), PGPORT=str(port),
                   PGUSER=role, PGPASSWORD=password, PGCONNECT_TIMEOUT="5")
        subprocess.run(["pg_basebackup", "-D", target / "db", "--no-password", "--checkpoint=fast",
                        "--wal-method=stream"], env=env, capture_output=True, check=True, timeout=90)
        subprocess.run(["pg_verifybackup", target / "db"], check=True, capture_output=True, timeout=60)
    # Configure only this replica. The initial backup predates the synchronous standby setting.
    publish(target / "password", private(source / "password").read_bytes())
    publish(target / "stream.pass", f"*:*:*:{role}:{password}\n".encode())
    info = make_conninfo(host=str(stream_host or source), port=port, user=role, application_name=name,
                         passfile=str(target / "stream.pass"), connect_timeout=3)
    if witness_failover:
        info = make_conninfo(info, dbname=NAME)
        primary.execute("SELECT pg_create_physical_replication_slot('handoff_physical', true)")
    with (target / "db/postgresql.auto.conf").open("a") as config:
        config.write(f"\nprimary_conninfo = '{info}'\n")
        if witness_failover:
            config.write("wal_level = logical\nsynchronous_commit = remote_apply\n"
                         "primary_slot_name = 'handoff_physical'\nhot_standby_feedback = on\n"
                         "sync_replication_slots = on\nwal_receiver_status_interval = '1s'\n")
        if archive_after_promotion:
            # Inherit the lab archive_command from the primary, but archive only once promoted.
            config.write("archive_mode = on\nwal_level = logical\nsynchronous_commit = remote_apply\n")
    publish(target / "db/standby.signal", b"")
    control(target, "start")


def replicate(root, *, stream_host=None):
    source, target = root / "source", root / "target"
    with connect(source) as primary:
        ledger(primary, 3, 3)
        primary.execute("CREATE TABLE origin_probe (ready boolean NOT NULL); INSERT INTO origin_probe VALUES (false)")
        seed_standby(primary, source, target, role="origin_stream", name="sl54n", stream_host=stream_host)
        primary.execute("ALTER SYSTEM SET synchronous_standby_names = 'sl54n'")
        primary.execute("SELECT pg_reload_conf()")
        wait_until(primary, """
            SELECT current_setting('synchronous_commit') = 'remote_apply' AND
                current_setting('synchronous_standby_names') = 'sl54n' AND
                (SELECT count(*) = 1 AND bool_and(application_name = 'sl54n' AND state = 'streaming'
                    AND sync_state = 'sync' AND usename = 'origin_stream') FROM pg_stat_replication)
        """)
        with connect(target) as replica:
            require(replica.execute("SELECT pg_is_in_recovery()").fetchone() == (True,), "not a standby")
            ledger(replica, 3, 3)
            synchronous_probe(source, primary, replica)
            publish(root / "source.pin", source_instance(source))
            publish(root / "standby.pin", identity(replica))
            refused(lambda: eligible(replica, root, identity(replica)), "primary not destroyed")


def lose(root):
    source = root / "source"
    private(root / "standby.pin")
    private(root / "client-receipt")
    # Do not connect to the primary here. The Swift client has already received its last 201.
    require(source_instance(source) == private(root / "source.pin").read_bytes(), "primary changed")
    control(source, "stop")
    require(not (source / "db/postmaster.pid").exists(), "primary still running")
    shutil.rmtree(source)


def receipt(db, body, item="Arroz"):
    require(db.execute("""
        SELECT count(*) FROM mutation_receipts r JOIN rehearsal_control c ON c.id = r.user_id
        JOIN groups g ON g.id = r.group_id JOIN items i ON i.group_id = g.id
        WHERE r.operation_type = 'addItems' AND r.status = 201 AND r.body = %s
          AND g.name = 'Casa' AND i.name = %s AND i.status = 'pending'
          AND i.id = (r.body::jsonb->'items'->0->>'id')::uuid
    """, (body, item)).fetchone() == (1,), "missing client operation")


def inspect(db, root, *, protected=False):
    ledger(db, 3, 12)
    applied(db)
    verify(db, 3, extra_items=2 if protected else 1)
    receipt(db, private(root / "client-receipt").read_text())
    if protected:
        receipt(db, private(root / "protected-receipt").read_text(), "Avena")
    return fingerprint(inventory(db))


def eligible(db, root, pin):
    require(not (root / "source").exists(), "primary not destroyed")
    require(identity(db) == pin, "different standby")
    require(db.execute("""
        SELECT pg_is_in_recovery() AND NOT pg_is_wal_replay_paused()
            AND pg_last_wal_replay_lsn() >= pg_last_wal_receive_lsn()
    """).fetchone() == (True,), "incomplete replay")


def recover(root):
    target = root / "target"
    with connect(target) as replica:
        wait_until(replica, """
            SELECT NOT EXISTS (SELECT FROM pg_stat_wal_receiver)
                AND pg_last_wal_replay_lsn() >= pg_last_wal_receive_lsn()
        """)
        refused(lambda: eligible(replica, root, b"wrong"), "different standby")
        eligible(replica, root, private(root / "standby.pin").read_bytes())
        refused(lambda: receipt(replica, "{}"), "missing client operation")
        expected = inspect(replica, root)
        publish(root / "recovered.pin", expected)
        promote(replica, target)
        require(inspect(replica, root) == expected, "drift on promotion")
    print("PASS origin loss, synchronous replay, destroyed primary and verified standby", flush=True)


def promote(replica, target):
    # Call only after the scenario proves destruction or independently verifies isolation.
    require(replica.execute("SELECT pg_promote(true, 30)").fetchone() == (True,), "promotion failed")
    replica.execute("ALTER ROLE origin_stream NOLOGIN NOREPLICATION PASSWORD NULL")
    replica.execute("ALTER SYSTEM RESET primary_conninfo")
    replica.execute("SELECT pg_reload_conf()")
    wait_until(replica, "SELECT current_setting('primary_conninfo') = ''")
    (target / "stream.pass").unlink()


def check_restart(root):
    target = root / "target"
    with connect(target) as db:
        boot = identity(db)
        require(db.execute("""
            SELECT NOT pg_is_in_recovery() AND current_setting('primary_conninfo') = ''
                AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'origin_stream' AND (rolcanlogin OR rolreplication))
        """).fetchone() == (True,), "unexpected replication")
        require(inspect(db, root) == private(root / "recovered.pin").read_bytes(), "restart drift")
    first = root / "first-boot"
    initial = private(root / "standby.pin").read_bytes()
    if not first.exists():
        require(boot == initial, "unexpected restart")
        control(target, "restart")
        publish(first, boot)
    else:
        require(private(first).read_bytes() == initial and initial != boot
                and initial.split(b"/")[0] == boot.split(b"/")[0], "wrong restart")
        publish(root / "verified-restart", boot)


def laboratory(mode):
    root = private(Path(os.environ["SL_LAB"]), directory=True)
    require(re.fullmatch(r"/(?:private/)?tmp/sl54a\.[a-zA-Z0-9]{8}", str(root)) and
            1024 <= int(os.environ["SL_PORT"]) <= 65535 and os.environ[mode] == "1"
            and os.environ["SL_REPLICA"] == os.environ["SL_SOURCE"] == NAME, "unexpected lab")
    private(root / "target", directory=True)
    return root


if __name__ == "__main__":
    phases = {"replicate": replicate, "lose": lose, "recover": recover, "verify": check_restart}
    if len(sys.argv) != 2 or sys.argv[1] not in phases:
        sys.exit("Unknown origin loss phase")
    try:
        root = laboratory("SL_ORIGIN_LOSS")
        if sys.argv[1] in ("replicate", "lose"):
            private(root / "source", directory=True)
        else:
            require(not (root / "source").exists(), "primary not destroyed")
        phases[sys.argv[1]](root)
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Origin loss blocked at {sys.argv[1]} ({label})")
