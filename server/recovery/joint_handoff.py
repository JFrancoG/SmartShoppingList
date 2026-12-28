"""Promote a private physical replica while preserving both original logical subscriptions."""
import os
from pathlib import Path
import secrets
import sys

from psycopg import sql
from psycopg.conninfo import make_conninfo

from archive import publish, require
from integrated import isolated
from local import HERE
from origin_loss import NAME, connect, eligible, promote, source_instance
from pitr_archive import check_root
from receipt_continuity import PAIR, READY, check_store, compare, initialize, receipts, recovery_cut
from receipt_recovery import bind_grant, check_history, probe
from reconcile import refused
import witness
from witness_handoff import (destroy_source, grant, lose, pin, prepare_backup, reject_commit, restore_confirmed,
                             seed_handoff, subscription, trusted)
from witness_recovery import checkpoint, evidence, progress

TRIO = "FIRST 3 (handoff_replica, loss_witness, loss_receipts)"
WITNESS = "loss_witness"
RECEIPTS = "loss_receipts"
SLOTS = """
    SELECT slot_name, confirmed_flush_lsn - '0/0'::pg_lsn FROM pg_replication_slots
    WHERE slot_name IN ('loss_witness', 'loss_receipts') AND slot_type = 'logical'
      AND database = current_database() AND plugin = 'pgoutput' AND failover AND synced AND NOT temporary
      AND invalidation_reason IS NULL AND restart_lsn IS NOT NULL AND confirmed_flush_lsn IS NOT NULL
"""


def require_coverage(slots, origins, replay):
    require(set(slots) == set(origins) == {WITNESS, RECEIPTS}, "missing failover slot")
    for name in origins:
        require(replay and slots[name] and origins[name] and 0 < slots[name] <= replay
                and 0 < origins[name] <= replay, "incomplete physical replay")


def coverage(standby, sub, store):
    replay, = standby.execute("SELECT pg_last_wal_replay_lsn() - '0/0'::pg_lsn").fetchone()
    origins = {WITNESS: progress(sub), RECEIPTS: progress(store, RECEIPTS)}
    require_coverage(dict(standby.execute(SLOTS).fetchall()), origins, replay)


def set_policy(db, policy):
    db.execute(sql.SQL("ALTER SYSTEM SET synchronous_standby_names = {}").format(sql.Literal(policy)))
    db.execute("SELECT pg_reload_conf()")
    witness.wait_until(db, sql.SQL("SELECT current_setting('synchronous_standby_names') = {} "
                                   "AND current_setting('synchronous_commit') = 'remote_apply'").format(
                                       sql.Literal(policy)))


def subscribers(root, sub, store, enabled):
    trusted(root, sub, WITNESS in enabled)
    check_store(root, store, enabled=RECEIPTS in enabled, failover=True)


def stores(root, sub, store, enabled):
    subscribers(root, sub, store, enabled)
    require(not (root / "control/quarantined").exists(), "recovery quarantined")


def history(root, db, sub, store, count):
    check_history(pin(root, f"confirmed-{count}"), evidence(db, count), evidence(sub, count))
    external = compare(root, sub, store)
    require(external[0] == count and external == compare(root, sub, db), "different receipt history")
    return external[1]


def install_lease_guards(db):
    for check in ("guard_acceptance", "require_receipts"):
        db.execute(sql.SQL("""
            CREATE TRIGGER {} BEFORE UPDATE OF lease_id ON account_deletion_jobs
            FOR EACH ROW WHEN (OLD.state = 'accepted' AND NEW.lease_id IS DISTINCT FROM OLD.lease_id
                               AND NEW.lease_id IS NOT NULL)
            EXECUTE FUNCTION local_history.{}()
        """).format(sql.Identifier("lease_" + check), sql.Identifier(check)))


def start(root):
    source, target = root / "source", root / "target"
    with connect(source) as db, receipts(root) as store:
        isolated(store, root / "receipts")
        prepare_backup(root, db)
        db.execute((HERE / "receipt_guard.sql").read_text())
        install_lease_guards(db)
        origin, = db.execute("SELECT source FROM local_history.cursor_state").fetchone()
        publish(root / "control/origin", str(origin).encode())
        seed_handoff(db, source, target)
        witness.subscribe(root, failover=True)
        initialize(root, db, store, failover=True)
        set_policy(db, TRIO)
        with connect(target) as standby, witness.connect(root) as sub:
            witness.wait_until(db, """
                SELECT EXISTS (SELECT FROM local_history.witness_sender)
                   AND EXISTS (SELECT FROM local_history.receipt_sender)
                   AND EXISTS (SELECT FROM pg_stat_replication WHERE application_name = 'handoff_replica'
                               AND state = 'streaming' AND sync_state = 'sync')
            """)
            witness.wait_until(standby, "SELECT count(*) = 2 FROM (" + SLOTS + ") AS ready")
            publish(root / "control/source", source_instance(source))
            publish(root / "control/standby", witness.identity(standby))
            publish(root / "control/subscription", subscription(sub, True))
            stores(root, sub, store, {WITNESS, RECEIPTS})
            require(compare(root, sub, store)[0] == 0, "dirty history")
            grant(db, TRIO)
    print("PASS joint, physical replica and two failover slots ready", flush=True)


def disable(subscriber, name):
    subscriber.execute(sql.SQL("ALTER SUBSCRIPTION {} DISABLE").format(sql.Identifier(name)))
    witness.wait_until(subscriber, "SELECT NOT EXISTS (SELECT FROM pg_stat_subscription WHERE pid IS NOT NULL)")


def cutover(root):
    target = root / "target"
    with (connect(root / "source") as db, connect(target) as standby,
          witness.connect(root) as sub, receipts(root) as store):
        refused(lambda: eligible(standby, root, pin(root, "standby")), "primary not destroyed")
        stores(root, sub, store, {WITNESS, RECEIPTS})
        checkpoint(root, db, sub, 1)
        history(root, db, sub, store, 1)
        history(root, standby, sub, store, 1)
        coverage(standby, sub, store)
    destroy_source(root)
    with connect(target) as standby, witness.connect(root) as sub, receipts(root) as store:
        stores(root, sub, store, {WITNESS, RECEIPTS})
        disable(sub, WITNESS)
        disable(store, RECEIPTS)
        witness.wait_until(standby, """
            SELECT NOT EXISTS (SELECT FROM pg_stat_wal_receiver)
                AND pg_last_wal_replay_lsn() >= pg_last_wal_receive_lsn()
        """)
        eligible(standby, root, pin(root, "standby"))
        stores(root, sub, store, set())
        coverage(standby, sub, store)
        history(root, standby, sub, store, 1)
        promote(standby, target)
        publish(root / "control/promoted", source_instance(target))
    print("PASS joint, both durable origins covered before promotion", flush=True)


def promoted(root):
    require(not (root / "source").exists() and source_instance(root / "target") == pin(root, "promoted"),
            "unexpected promoted writer")
    return connect(root / "target")


def rotate_reader(root, db, role):
    password = secrets.token_hex(24)
    path = root / "target" / (role + ".pass")
    publish(path, f"*:*:*:{role}:{password}\n".encode())
    db.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))


def promoted_reader(root, name, role):
    path = root / "target" / (role + ".pass")
    return make_conninfo(host=str(root / "target"), port=int(os.environ["SL_PORT"]), user=role, dbname=NAME,
                         passfile=str(path), connect_timeout=3, application_name=name)


def redirect(root, db, subscriber, name, role):
    rotate_reader(root, db, role)
    info = promoted_reader(root, name, role)
    subscriber.execute(sql.SQL("ALTER SUBSCRIPTION {} CONNECTION {}").format(sql.Identifier(name), sql.Literal(info)))


def enable(subscriber, name):
    subscriber.execute(sql.SQL("ALTER SUBSCRIPTION {} ENABLE").format(sql.Identifier(name)))


def reconnect(root, phase):
    before, after = {
        "offline": (set(), set()),
        "witness": (set(), {WITNESS}),
        "receipts": ({WITNESS}, {RECEIPTS}),
        "both": ({RECEIPTS}, {WITNESS, RECEIPTS}),
    }[phase]
    with promoted(root) as db, witness.connect(root) as sub, receipts(root) as store:
        stores(root, sub, store, before)
        history(root, db, sub, store, 1)
        if phase == "offline":
            reject_commit(db)
            redirect(root, db, sub, WITNESS, "loss_reader")
            redirect(root, db, store, RECEIPTS, "receipt_reader")
            set_policy(db, PAIR)
        if phase == "receipts":
            disable(sub, WITNESS)
            enable(store, RECEIPTS)
        if phase in ("witness", "both"):
            enable(sub, WITNESS)
        witness.wait_until(db, sql.SQL("""
            SELECT EXISTS (SELECT FROM local_history.witness_sender) = {}
               AND EXISTS (SELECT FROM local_history.receipt_sender) = {}
        """).format(sql.Literal(WITNESS in after), sql.Literal(RECEIPTS in after)))
        stores(root, sub, store, after)
        history(root, db, sub, store, 1)
        reject_commit(db)
    if phase == "both":
        print("PASS joint, isolated subscribers and inherited grant refused", flush=True)


def probe_senders(root, db, sub, store):
    senders, = db.execute("""
        SELECT w.pid, w.backend_start, r.pid, r.backend_start
        FROM local_history.witness_sender w CROSS JOIN local_history.receipt_sender r
    """).fetchall()
    probe(db, sub, lambda: promoted(root), name=WITNESS)
    probe(db, store, lambda: promoted(root), name=RECEIPTS)
    return senders


def verified_grant(root, db, sub, store):
    senders = probe_senders(root, db, sub, store)
    stores(root, sub, store, {WITNESS, RECEIPTS})
    history(root, db, sub, store, 1)
    bind_grant(db, senders)
    reject_commit(db, local=True)


def admit(root):
    with promoted(root) as db, witness.connect(root) as sub, receipts(root) as store:
        stores(root, sub, store, {WITNESS, RECEIPTS})
        require(db.execute(READY).fetchone() == (True,), "missing synchronous store")
        for change, reason in [
            ("DELETE FROM local_history.receipts WHERE position = 1", "receipt gap"),
            ("UPDATE local_history.receipts SET fingerprint = sha256('wrong'::bytea)", "divergent receipt"),
        ]:
            with store.transaction(force_rollback=True):
                require(store.execute(change).rowcount == 1, "fault not injected")
                refused(lambda: history(root, db, sub, store, 1), reason)
        refused(lambda: check_history(pin(root, "confirmed-1"), evidence(db, 1), evidence(sub, 1, corrupt=True)),
                "unconfirmed deletion history")
        reject_commit(db)
        print("PASS joint, altered witness and missing or divergent proofs refused", flush=True)
        verified_grant(root, db, sub, store)
        # Replacing just one sender invalidates the grant even on the same writer.
        for name, subscriber in [(WITNESS, sub), (RECEIPTS, store)]:
            disable(subscriber, name)
            enable(subscriber, name)
            witness.wait_until(db, READY)
            stores(root, sub, store, {WITNESS, RECEIPTS})
            reject_commit(db)
            verified_grant(root, db, sub, store)
    print("PASS joint, both subscriptions held commits and stale sender grants failed", flush=True)


def confirm(root):
    with promoted(root) as db, witness.connect(root) as sub, receipts(root) as store:
        stores(root, sub, store, {WITNESS, RECEIPTS})
        checkpoint(root, db, sub, 2)
        publish(root / "control/accepted", history(root, db, sub, store, 2))
    print("PASS joint, original and new acceptances confirmed in order", flush=True)


def final(root):
    with promoted(root) as db, witness.connect(root) as sub, receipts(root) as store:
        stores(root, sub, store, {WITNESS, RECEIPTS})
        require(history(root, db, sub, store, 2) == pin(root, "accepted"), "changed promoted history")
    print("PASS joint, worker resumed with both histories intact", flush=True)


def restore(root):
    with witness.connect(root) as sub, receipts(root) as store:
        confirmed = recovery_cut(root, sub, store, 2, failover=True)
        require(confirmed == pin(root, "accepted") and evidence(sub, 2) == pin(root, "confirmed-2"),
                "unconfirmed final history")
    restore_confirmed(root, 2, confirmed)


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_JOINT_HANDOFF") == "1" and os.environ.get("SL_SOURCE") == NAME,
            "wrong joint handoff lab")
    phase = sys.argv[1].removeprefix("joint-")
    if phase in ("offline", "witness", "receipts", "both"):
        reconnect(root, phase)
    else:
        {"start": start, "promote": cutover, "admit": admit, "confirm": confirm,
         "final": final, "lose": lose, "restore": restore}[phase](root)
