"""Move one live PostgreSQL subscription between disposable publishers without copying rows."""
import os
from pathlib import Path
import secrets
import shutil
import sys

from psycopg import sql
from psycopg.conninfo import make_conninfo

from archive import Archives, private, publish, require
from integrated import isolated, ledger
from local import Cluster, HERE, state
from origin_loss import NAME, connect, control, eligible, promote, seed_standby, source_instance
from pitr_archive import check_root
from reconcile import fingerprint, refused
from rehearse_wal import denied
import vault
import witness

PAIR = "FIRST 2 (handoff_replica, loss_witness)"
READY = """
    SELECT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name = 'loss_witness'
        AND slot_type = 'logical' AND database = current_database() AND plugin = 'pgoutput'
        AND failover AND synced AND NOT temporary AND invalidation_reason IS NULL
        AND restart_lsn IS NOT NULL AND confirmed_flush_lsn <= pg_last_wal_replay_lsn())
"""


def pin(root, name):
    return private(root / "control" / name).read_bytes()


def check_rows(source, last, floor, rows, expected, *, expected_floor=0):
    require(0 <= floor == expected_floor <= expected and last == expected
            and [p for p, _ in rows] == list(range(floor + 1, expected + 1)),
            "incomplete deletion history")
    require(len({account for _, account in rows}) == expected - floor, "repeated deletion")
    record = [str(source), [[p, str(account)] for p, account in rows]]
    return fingerprint([floor, *record] if floor else record)


def snapshot(db, expected):
    header = db.execute("SELECT source, last_id, floor_id FROM local_history.cursor_state").fetchall()
    require(len(header) == 1, "invalid deletion cursor")
    rows = db.execute("SELECT position, account FROM local_history.acceptances ORDER BY position").fetchall()
    return check_rows(*header[0], rows, expected)


def digest(db, expected):
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        return snapshot(db, expected)


def check_subscription(rows, enabled):
    expected = (enabled, True, "on", "loss_witness", ["loss_events"], ["acceptances", "cursor_state"])
    require(len(rows) == 1 and rows[0][1:] == expected, "unexpected subscription")
    return str(rows[0][0]).encode()


def subscription(db, enabled):
    rows = db.execute("""
        SELECT oid, subenabled, subfailover, subsynccommit, subslotname, subpublications,
            ARRAY(SELECT CASE WHEN srsubstate = 'r' AND relnamespace = 'local_history'::regnamespace
                              THEN relname::text END
                  FROM pg_subscription_rel JOIN pg_class ON pg_class.oid = srrelid
                  WHERE srsubid = s.oid ORDER BY relname)
        FROM pg_subscription s WHERE subname = 'loss_witness' AND subdbid =
            (SELECT oid FROM pg_database WHERE datname = current_database())
    """).fetchall()
    return check_subscription(rows, enabled)


def trusted(root, subscriber, enabled):
    witness.check_instance(subscriber, root / "witness")
    require(witness.identity(subscriber) == pin(root, "witness"), "untrusted witness")
    require(subscription(subscriber, enabled) == pin(root, "subscription"), "replaced subscription")


def validate_slot(standby, sub):
    require(standby.execute(READY).fetchone() == (True,), "failover slot unavailable")
    # The subscriber can be ahead of the synchronized slot. The physical replay
    # must cover the subscriber's durable origin before switching timelines.
    progress, = sub.execute("""
        SELECT pg_replication_origin_progress('pg_' || oid::text, true)
        FROM pg_subscription WHERE subname = 'loss_witness'
    """).fetchone()
    require(standby.execute("SELECT %s::pg_lsn BETWEEN '0/1' AND pg_last_wal_replay_lsn()",
                            (progress,)).fetchone() == (True,), "subscriber ahead of standby")


def grant(db, policy):
    require(db.execute("""
        INSERT INTO local_history.admission(boot, sender, connected, policy)
        SELECT pg_postmaster_start_time(), pid, backend_start, current_setting('synchronous_standby_names')
        FROM local_history.witness_sender WHERE current_setting('synchronous_standby_names') = %s
        ON CONFLICT (singleton) DO UPDATE SET boot = EXCLUDED.boot, sender = EXCLUDED.sender,
            connected = EXCLUDED.connected, policy = EXCLUDED.policy
    """, (policy,)).rowcount == 1, "no synchronous sender")


def prepare_backup(root, primary):
    from rehearsal import cli

    ledger(primary, 3, 12)
    require(not primary.execute("SELECT FROM account_deletion_jobs WHERE accepted_at IS NOT NULL").fetchone(),
            "capture started too late")
    cli("install")
    filename = cli("daily")
    vault.seal(root)
    with Archives() as store:
        vault.replicate(root, store, filename)
        require(vault.alert(root, store) is None, "invalid initial backup")
    primary.execute((HERE / "witness_guard.sql").read_text())


def seed_handoff(primary, source, target, *, archive_seed=None):
    seed_standby(primary, source, target, role="origin_stream", name="handoff_replica", witness_failover=True,
                 archive_after_promotion=archive_seed is not None, seed=archive_seed)
    witness.wait_until(primary, """
        SELECT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name = 'handoff_physical' AND active)
    """)
    primary.execute("ALTER SYSTEM SET synchronized_standby_slots = 'handoff_physical'")
    primary.execute("SELECT pg_reload_conf()")
    witness.wait_until(primary, "SELECT current_setting('synchronized_standby_slots') = 'handoff_physical'")


def start(root):
    source, target = root / "source", root / "target"
    with connect(source) as primary:
        prepare_backup(root, primary)
        seed_handoff(primary, source, target)
        witness.subscribe(root, failover=True)
        primary.execute(sql.SQL("ALTER SYSTEM SET synchronous_standby_names = {}").format(sql.Literal(PAIR)))
        primary.execute("SELECT pg_reload_conf()")
        both = """
            SELECT count(*) = 2 AND bool_and(state = 'streaming' AND sync_state = 'sync')
            FROM pg_stat_replication WHERE application_name IN ('handoff_replica', 'loss_witness')
        """
        with connect(target) as standby, witness.connect(root) as sub:
            witness.wait_until(primary, both)
            witness.check_synchronous_wait(Cluster(), primary, sub)
            witness.wait_until(primary, both)
            witness.wait_until(standby, READY)
            require(digest(primary, 0) == digest(standby, 0) == digest(sub, 0), "different origins")
            publish(root / "control/subscription", subscription(sub, True))
            trusted(root, sub, True)
            publish(root / "control/standby", witness.identity(standby))
            publish(root / "control/source", source_instance(source))
            grant(primary, PAIR)
    print("PASS witness, initial backup and synchronized failover slot verified", flush=True)


def destroy_source(root):
    source = root / "source"
    require(pin(root, "source") == source_instance(source), "primary changed")
    control(source, "stop")
    require(not (source / "db/postmaster.pid").exists(), "old publisher present")
    shutil.rmtree(source)


def cutover(root):
    source, target = root / "source", root / "target"
    with connect(source) as primary, connect(target) as standby, witness.connect(root) as sub:
        trusted(root, sub, True)
        refused(lambda: eligible(standby, root, pin(root, "standby")), "primary not destroyed")
        require(digest(primary, 1) == digest(standby, 1) == digest(sub, 1), "first acceptance not replicated")
        publish(root / "control/first", digest(sub, 1))
        validate_slot(standby, sub)
    destroy_source(root)
    with witness.connect(root) as sub, connect(target) as standby:
        trusted(root, sub, True)
        sub.execute("ALTER SUBSCRIPTION loss_witness DISABLE")
        witness.wait_until(sub, "SELECT NOT EXISTS (SELECT FROM pg_stat_subscription WHERE pid IS NOT NULL)")
        witness.wait_until(standby, """
            SELECT NOT EXISTS (SELECT FROM pg_stat_wal_receiver)
                AND pg_last_wal_replay_lsn() >= pg_last_wal_receive_lsn()
        """)
        eligible(standby, root, pin(root, "standby"))
        trusted(root, sub, False)
        validate_slot(standby, sub)
        require(digest(standby, 1) == digest(sub, 1) == pin(root, "first"), "forked history")
        promote(standby, target)
        publish(root / "control/promoted", source_instance(target))
    print("PASS witness, first acceptance preserved after loss and promotion", flush=True)


def require_first(root, db, sub, *, inject_fault=False):
    with sub.transaction(force_rollback=inject_fault):
        sub.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        if inject_fault:
            sub.execute("UPDATE local_history.acceptances SET account = gen_random_uuid() WHERE position = 1")
        require(digest(db, 1) == snapshot(sub, 1) == pin(root, "first"), "different recovery history")


def reject_commit(db, *, local=False):
    with denied("P5401"), db.transaction():
        if local:
            db.execute("SET LOCAL synchronous_commit = 'local'")
        result = db.execute("UPDATE account_deletion_jobs SET accepted_at = now() WHERE state = 'prepared'")
        require(result.rowcount == 1, "missing prepared deletion")


def resume(root):
    target = root / "target"
    require(not (root / "source").exists() and pin(root, "promoted") == source_instance(target),
            "unfenced or unexpected writer")
    os.environ["SL_SOCKET_DIR"] = str(target)
    cluster = Cluster()
    with connect(target) as db, witness.connect(root) as sub:
        trusted(root, sub, False)
        reject_commit(db)
        require_first(root, db, sub)
        refused(lambda: require_first(root, db, sub, inject_fault=True), "different recovery history")
        require_first(root, db, sub)
        print("PASS witness, proof exchange and acceptance blocked during handoff", flush=True)
        password = secrets.token_hex(24)
        passfile = target / "witness.pass"
        publish(passfile, f"*:*:*:loss_reader:{password}\n".encode())
        db.execute(sql.SQL("ALTER ROLE loss_reader PASSWORD {}").format(sql.Literal(password)))
        info = make_conninfo(host=str(cluster.socket), port=cluster.port, user="loss_reader", dbname=NAME,
                             passfile=str(passfile), connect_timeout=3, application_name="loss_witness")
        sub.execute(sql.SQL("ALTER SUBSCRIPTION loss_witness CONNECTION {}").format(sql.Literal(info)))
        sub.execute("ALTER SUBSCRIPTION loss_witness ENABLE")
        witness.wait_until(db, """
            SELECT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name = 'loss_witness' AND active)
        """)
        db.execute("ALTER SYSTEM SET synchronous_standby_names = 'loss_witness'")
        db.execute("SELECT pg_reload_conf()")
        witness.wait_until(db, "SELECT EXISTS (SELECT FROM local_history.witness_sender)")
        trusted(root, sub, True)
        require_first(root, db, sub)
        reject_commit(db)  # The replicated grant belongs to the old writer.
        grant(db, "loss_witness")
        reject_commit(db, local=True)
        witness.check_synchronous_wait(cluster, db, sub)
        witness.wait_until(db, "SELECT EXISTS (SELECT FROM local_history.witness_sender)")
        reject_commit(db)  # Same writer, new sender. The previous grant is stale.
        trusted(root, sub, True)
        require_first(root, db, sub)
        grant(db, "loss_witness")
    print("PASS witness, same subscription resumed and pending commit waited for remote apply", flush=True)


def confirm(root):
    with connect(root / "target") as db, witness.connect(root) as sub:
        trusted(root, sub, True)
        require(state(db)["last"] == 2 and digest(db, 2) == digest(sub, 2), "missing second acceptance")
        jobs = db.execute("""
            SELECT user_id FROM account_deletion_jobs WHERE state = 'accepted' AND accepted_at IS NOT NULL
            ORDER BY accepted_at
        """).fetchall()
        rows = sub.execute("SELECT account FROM local_history.acceptances ORDER BY position").fetchall()
        require(jobs == rows and len(jobs) == 2, "wrong deletion order or accounts")
        source = state(db)["source"]
        require(check_rows(source, 1, 0, [(1, rows[0][0])], 1) == pin(root, "first"), "first deletion changed")
        publish(root / "control/accepted", digest(sub, 2))
    print("PASS witness, two distinct acceptances confirmed on the original witness", flush=True)


def lose(root):
    target = root / "target"
    require(not (root / "source").exists() and pin(root, "promoted") == source_instance(target),
            "unexpected promoted writer")
    pin(root, "accepted")
    control(target, "stop")
    require(not (target / "db/postmaster.pid").exists(), "writer still running")
    shutil.rmtree(target)
    target.mkdir(mode=0o700)
    lose_backup(root)


def lose_backup(root):
    shutil.rmtree(root / "vault_a")
    (root / "keys/recovery.key").unlink()
    for path in (root / "backups" / vault.latest(root), root / "history/history.enc"):
        private(path).unlink()


def restore_backup(root, expected):
    restore_confirmed(root, expected, pin(root, "accepted"))


def restore_confirmed(root, expected, confirmed, *, expected_floor=0):
    from rehearsal import cli, verify_survivor

    require(not (root / "source").exists() and not (root / "vault_a").exists(), "incomplete writer loss")
    with witness.connect(root) as sub:
        trusted(root, sub, True)
    history = witness.history(root)
    require(check_rows(history["source"], history["last"], history["floor"], history["rows"], expected,
                       expected_floor=expected_floor) == confirmed, "changed final history")
    filename = vault.latest(root)
    vault.unseal(root)
    cutoff = f'{history["source"]}:{expected}'
    with Archives() as store:
        directory = private(vault.version(root, "vault_b", filename), directory=True)
        publish(store.backups / filename, private(directory / filename).read_bytes())
        publish(store.journal, private(directory / "history.enc").read_bytes())
    cli("restore", filename, cutoff, refusal="unconfirmed cutoff")
    with Archives() as store:
        store.write(store.journal, dict(history, rows=history["rows"][1:]))
    cli("restore", filename, cutoff, refusal="journal gap")
    with Archives() as store:
        store.write(store.journal, history)
    cluster = Cluster()
    with cluster.connect("postgres") as db:
        isolated(db, root / "target")
    verify_survivor(cluster, cli("restore", filename, cutoff), marker="witness-restored")


def restore(root):
    restore_backup(root, 2)
    print("PASS witness, archived cursor and journal gap refused before recovery", flush=True)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_WITNESS_HANDOFF") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong witness lab")
    actions = {"witness-start": start, "witness-promote": cutover, "witness-resume": resume,
               "witness-check": confirm, "lose": lose, "restore": restore}
    actions[sys.argv[1]](root)
