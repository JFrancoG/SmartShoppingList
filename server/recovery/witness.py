"""One disposable, synchronous subscriber for the two deletion tables only."""
import os
from pathlib import Path
import secrets
import time
from threading import Event, Thread

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from archive import private, publish, require
from local import Cluster


def connect(root):
    directory = private(root / "witness", directory=True)
    return psycopg.connect(host=str(directory), port=int(os.environ["SL_WITNESS_PORT"]),
                           user="vapor_test", dbname="postgres", connect_timeout=5, autocommit=True,
                           password=private(directory / "password").read_text().strip())


def check_instance(db, path):
    actual = Path(db.execute("SHOW data_directory").fetchone()[0])
    require(actual.samefile(path / "db"), "unexpected local cluster")


def identity(db):
    # Reject even a restart of the trusted witness during this short, single-writer drill.
    system, boot = db.execute("""
        SELECT system_identifier, pg_postmaster_start_time() FROM pg_control_system()
    """).fetchone()
    return f"{system}/{boot.timestamp()}".encode()


def wait_until(db, query):
    deadline = time.monotonic() + 30
    while db.execute(query).fetchone() != (True,):
        require(time.monotonic() < deadline, "witness unavailable")
        time.sleep(0.1)


def check_synchronous_wait(cluster, source, witness):
    # Exercise an actual commit on the replicated table without recording a deletion.
    done = Event()

    def commit():
        with cluster.connect(os.environ["SL_SOURCE"]) as writer:
            writer.execute("UPDATE local_history.cursor_state SET last_id = last_id")
        done.set()

    witness.execute("ALTER SUBSCRIPTION loss_witness DISABLE")
    try:
        # A physical standby can remain connected during the handoff rehearsal.
        wait_until(source, """
            SELECT NOT EXISTS (SELECT FROM pg_stat_replication WHERE application_name = 'loss_witness')
        """)
        Thread(target=commit, daemon=True).start()
        wait_until(source, """
            SELECT EXISTS (SELECT FROM pg_stat_activity WHERE wait_event = 'SyncRep'
                AND query = 'UPDATE local_history.cursor_state SET last_id = last_id')
        """)
        require(not done.is_set(), "unconfirmed commit returned")
    finally:
        witness.execute("ALTER SUBSCRIPTION loss_witness ENABLE")
    require(done.wait(30), "commit did not resume")


def initialize(witness, conninfo, *, failover, create_slot=True):
    witness.execute("""
        CREATE SCHEMA local_history;
        CREATE TABLE local_history.cursor_state (
            singleton boolean PRIMARY KEY CHECK (singleton), source uuid NOT NULL,
            last_id bigint NOT NULL, floor_id bigint NOT NULL
        );
        CREATE TABLE local_history.acceptances (
            position bigint PRIMARY KEY, account uuid NOT NULL, recorded_at timestamptz NOT NULL
        )
    """)
    witness.execute(sql.SQL("""
        CREATE SUBSCRIPTION loss_witness CONNECTION {} PUBLICATION loss_events
        WITH (synchronous_commit = 'on', failover = {}, create_slot = {}, copy_data = true)
    """).format(sql.Literal(conninfo), sql.Literal(failover), sql.Literal(create_slot)))
    wait_until(witness, "SELECT count(*) = 2 AND bool_and(srsubstate = 'r') FROM pg_subscription_rel")


def subscribe(root, *, promoted=False, failover=False):
    publisher = root / ("target" if promoted else "source")
    require(not promoted or not (root / "source").exists(), "old publisher present")
    cluster = Cluster()
    require(cluster.socket == publisher.resolve(), "unexpected publisher")
    password = secrets.token_hex(24)
    passfile = publisher / "replication.pass"
    publish(passfile, f"*:*:*:loss_reader:{password}\n".encode())
    conninfo = make_conninfo(host=str(cluster.socket), port=cluster.port, user="loss_reader",
                             passfile=str(passfile), dbname=os.environ["SL_SOURCE"], connect_timeout=3,
                             application_name="loss_witness")
    with cluster.connect(os.environ["SL_SOURCE"]) as source, connect(root) as witness:
        check_instance(source, publisher)
        check_instance(witness, root / "witness")
        source.execute(sql.SQL("CREATE ROLE loss_reader LOGIN REPLICATION PASSWORD {}").format(
            sql.Literal(password)))
        source.execute("""
            GRANT USAGE ON SCHEMA local_history TO loss_reader;
            GRANT SELECT ON local_history.cursor_state, local_history.acceptances TO loss_reader;
            CREATE PUBLICATION loss_events FOR TABLE local_history.cursor_state, local_history.acceptances
        """)
        initialize(witness, conninfo, failover=failover)
        source.execute("ALTER SYSTEM SET synchronous_standby_names = 'loss_witness'")
        source.execute("SELECT pg_reload_conf()")
        wait_until(source, """
            SELECT current_setting('synchronous_commit') = 'remote_apply' AND EXISTS (
                SELECT FROM pg_stat_replication WHERE application_name = 'loss_witness'
                AND state = 'streaming' AND sync_state = 'sync')
        """)
        # Failover drills probe the final policy before issuing a grant.
        if not failover:
            check_synchronous_wait(cluster, source, witness)
        publish(root / "control" / "witness", identity(witness))


def history(root):
    require(not (root / "source").exists(), "source still present")
    with connect(root) as witness:
        require(private(root / "control" / "witness").read_bytes() == identity(witness), "untrusted witness")
        witness.execute("ALTER SUBSCRIPTION loss_witness DISABLE")
        wait_until(witness, "SELECT NOT EXISTS (SELECT FROM pg_stat_subscription WHERE pid IS NOT NULL)")
        with witness.transaction():
            witness.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            source, last, floor = witness.execute("""
                SELECT source, last_id, floor_id FROM local_history.cursor_state
            """).fetchone()
            rows = witness.execute("SELECT position, account FROM local_history.acceptances ORDER BY position")
            return dict(source=str(source), last=last, floor=floor, time=int(time.time()),
                        rows=[[pos, str(account)] for pos, account in rows])
