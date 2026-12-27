"""WAL admission for the migrated application and its worker, on private sockets only."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys

from psycopg import sql

from archive import private, publish, require
from integrated import isolated
from local import Cluster, HERE, state
from pitr import prepare_archive
from pitr_archive import Repository, check_root
from reconcile import fingerprint, inventory
from rehearse_wal import await_both, denied, witness_outage
from wal_coverage import Observer, POLL, Point
import witness

GAP = 3 * POLL


def check_tables(db):
    # Exercise even empty tables. A statement that touches no rows still needs permission.
    tables = db.execute("""
        SELECT tablename, (SELECT attname FROM pg_attribute
            WHERE attrelid = format('public.%I', tablename)::regclass AND attnum > 0
                AND NOT attisdropped AND attgenerated = '' ORDER BY attnum LIMIT 1)
        FROM pg_tables WHERE schemaname = 'public'
    """).fetchall()
    require({'items', 'app_sessions', 'mutation_receipts', 'group_memberships', 'account_deletion_jobs',
             'account_deletion_tokens', 'app_store_notifications'} <= {t for t, _ in tables}, "missing tables")
    guarded = db.execute("""
        SELECT c.relname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
        WHERE c.relnamespace = 'public'::regnamespace AND t.tgenabled IN ('O', 'A')
          AND t.tgfoid = 'wal_lab.admit()'::regprocedure
        GROUP BY c.oid HAVING bool_or(t.tgname = 'wal_entry')
            AND bool_or(t.tgname = 'wal_finish' AND t.tgdeferrable AND t.tginitdeferred)
    """).fetchall()
    require({t for t, _ in tables} == {name for name, in guarded}, "incomplete admission triggers")
    for table, column in tables:
        for query in ("INSERT INTO {0} SELECT * FROM {0} WHERE false",
                      "UPDATE {0} SET {1} = {1} WHERE false", "DELETE FROM {0} WHERE false",
                      "TRUNCATE {0} CASCADE"):
            with denied("P5402"), db.transaction():
                db.execute(sql.SQL(query).format(sql.Identifier("public", table), sql.Identifier(column)))
    return len(tables)


def start(root, db, cluster):
    with db.transaction():
        require(db.execute("SELECT count(*) FROM account_deletion_jobs WHERE accepted_at IS NOT NULL")
                .fetchone() == (0,), "missed acceptance")
        db.execute((HERE / "install.sql").read_text())
    repo, record = prepare_archive(root, baseline=3)
    witness.subscribe(root)
    with db.transaction():
        for name in ("wal_guard.sql", "wal_writes.sql"):
            db.execute((HERE / name).read_text())
    observer = Observer(root, db, repo, record)
    with denied("P5402"):
        db.execute("UPDATE items SET name = 'Sin permiso'")
    point = observer.probe(0)
    await_both(observer, point)
    require(observer.poll(0)[0] > 0, "missing initial grant")
    with denied("P5402"), db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        db.execute("DELETE FROM items")
    # Check the real deadline independently of the observer's accelerated clock.
    with cluster.connect(os.environ["SL_SOURCE"]) as writer, denied("P5402"), writer.transaction():
        require(writer.execute("UPDATE items SET name = 'Caducado'").rowcount == 3, "missing items")
        db.execute("UPDATE wal_lab.admission SET until_time = clock_timestamp() + interval '100 ms'")
        writer.execute("SELECT pg_sleep(0.15)")
    require(db.execute("SELECT until_time <= clock_timestamp() FROM wal_lab.admission").fetchone()
            == (True,), "deadline not reached")
    await_both(observer, observer.probe(1))
    require(observer.poll(1)[0] > 0, "missing fresh grant")
    # Even reopening before COMMIT cannot authorize a transaction from the previous window.
    with cluster.connect(os.environ["SL_SOURCE"]) as writer, denied("P5402"), writer.transaction():
        require(writer.execute("UPDATE items SET name = 'Otra ventana'").rowcount == 3, "missing items")
        witness_outage(root, observer, POLL)
        require(not observer.poll(POLL + 1)[0], "witness reconnect alone reopened writes")
        await_both(observer, observer.probe(2 * POLL))
        require(observer.poll(2 * POLL)[0] > 0, "grant renewal failed")
    require(len(observer.points) == 3, "transaction failed before renewal")
    record["markers"] = [asdict(marker) for marker in observer.points]
    repo.save("receipt", json.dumps(record).encode(), ("control",))
    print("PASS writes, initial denial and stale transaction rejected across admission windows", flush=True)


def check_pending(db):
    require(db.execute("""
        SELECT count(*) FROM account_deletion_jobs j JOIN users u ON u.id = j.user_id
        WHERE j.state = 'accepted' AND j.lease_id IS NULL AND j.next_attempt_at <= clock_timestamp()
    """).fetchone() == (1,), "missing queued deletion")
    require(db.execute("""
        SELECT state, lease_id IS NOT NULL, apple_outcome IS NULL,
               (SELECT count(*) FROM account_deletion_tokens t WHERE t.job_id = j.id)
        FROM account_deletion_jobs j WHERE state = 'data_deleted'
    """).fetchall() == [("data_deleted", True, True, 1)], "lost pending revocation")


def exercise(root, db, cluster, phase):
    repo = Repository(root)
    record = json.loads(repo.read("control", "receipt"))
    observer = Observer(root, db, repo, record)
    observer.points.extend(Point(**marker) for marker in record["markers"])
    original = repo.path("vault_b", record["first"])
    held = root / "control/held"
    pin = root / "control/blocked"
    if phase == "writes-block":
        check_pending(db)
        require(observer.poll(2 * POLL)[0] > 0, "no initial coverage")
        with cluster.connect(os.environ["SL_SOURCE"]) as writer, denied("P5402"), writer.transaction():
            require(writer.execute("UPDATE items SET name = 'En curso'").rowcount == 3, "missing fixture")
            original.rename(held)
            ttl, issues, _ = observer.poll(GAP)
            require(not ttl and "wal_coverage_unknown" in issues, "historical gap missed")
        require(db.execute("SELECT name FROM items").fetchall() == [("Arroz",)] * 3, "partial commit")
        count = check_tables(db)
        print(f"Guarded {count} public tables", flush=True)
        publish(pin, fingerprint(inventory(db)))
        print("PASS writes, missing WAL rolled back concurrent work and closed all public tables", flush=True)
    elif phase == "writes-resume":
        require(not observer.poll(GAP)[0], "unexpected grant during gap")
        check_pending(db)
        require(private(pin).read_bytes() == fingerprint(inventory(db)), "blocked work persisted")
        require(state(db)["last"] == 2, "unexpected deletion")
        held.rename(original)
        require(not observer.poll(GAP + 1)[0], "stale proof reopened writes")
        with denied("P5402"):
            db.execute("DELETE FROM account_deletion_tokens")
        await_both(observer, observer.probe(GAP + POLL))
        ttl, issues, disk = observer.poll(GAP + POLL)
        require(ttl > 0 and not issues and not disk.queued, "missing fresh dual coverage")
        repo.save("successor", json.dumps(asdict(observer.points[-1])).encode(), ("control",))
        # Advance only the synthetic lease clock after the worker's late reply.
        require(db.execute("""
            UPDATE account_deletion_jobs SET lease_until = clock_timestamp() - interval '1 second'
            WHERE state = 'data_deleted' AND lease_until > clock_timestamp()
        """).rowcount == 1, "expected one outstanding lease")
        print("PASS writes, unchanged inventory and pending effect held until fresh dual proof", flush=True)
    else:
        require(db.execute("""
            SELECT (SELECT count(*) FROM items), (SELECT count(*) FROM items WHERE status = 'purchased'),
                (SELECT count(*) FROM invitations), (SELECT count(*) FROM app_sessions WHERE revoked_at IS NULL),
                (SELECT count(*) FROM account_deletion_tokens),
                (SELECT count(*) FROM account_deletion_jobs WHERE state = 'completed'
                    AND apple_outcome = 'confirmed' AND lease_id IS NULL)
        """).fetchone() == (4, 1, 1, 0, 0, 3), "unexpected final state")
        with witness.connect(root) as subscriber:
            accepted = "SELECT position, account FROM local_history.acceptances ORDER BY position"
            rows = db.execute(accepted).fetchall()
            require([pos for pos, _ in rows] == [1, 2, 3] and len({account for _, account in rows}) == 3
                    and rows == subscriber.execute(accepted).fetchall(), "missing or repeated acceptance")
        observer.points.append(Point(**json.loads(repo.read("control", "successor"))))
        final = observer.probe(GAP + 2 * POLL)
        await_both(observer, final)
        ttl, issues, disk = observer.poll(final.at)
        require(ttl > 0 and not issues and not disk.queued, "final WAL not covered")
        publish(root / "control/writes-verified", b"ok")
        print("PASS writes, three distinct deletions witnessed and no pending tokens", flush=True)


def main(phase):
    require(os.geteuid() and os.environ.get("SL_WAL_WRITES") == "1"
            and phase in ("writes-start", "writes-block", "writes-resume", "writes-check"), "wrong drill")
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    cluster = Cluster()
    require(cluster.socket == (root / "source").resolve(), "wrong socket")
    with cluster.connect(os.environ["SL_SOURCE"]) as db:
        isolated(db, root / "source")
        if phase == "writes-start":
            start(root, db, cluster)
        else:
            exercise(root, db, cluster, phase)


if __name__ == "__main__":
    main(sys.argv[1])
