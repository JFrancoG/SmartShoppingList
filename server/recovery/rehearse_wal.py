"""Inject real archive outages in the PITR lab. Only the policy clock is accelerated."""
from contextlib import contextmanager
import json
import os
import subprocess
import sys
import time

import psycopg

from archive import private, publish, require
from local import HERE, state
from pitr import change_items
from pitr_archive import SIZE
from wal_coverage import Observer, POLL, SILENCE, STOP
import witness


@contextmanager
def unavailable(directory):
    # Existing objects remain readable. The non-root PostgreSQL archiver cannot publish.
    path = private(directory, directory=True)
    path.chmod(0o500)
    try:
        try:
            publish(path / "unavailable-probe", b"")
        except PermissionError:
            pass
        else:
            raise AssertionError("vault still writable")
        yield
    finally:
        path.chmod(0o700)


@contextmanager
def denied(code):
    try:
        yield
    except psycopg.Error as error:
        require(error.sqlstate == code, "unexpected refusal")
    else:
        raise AssertionError("unprotected commit")


def unchanged(db):
    rows = db.execute("SELECT name FROM items WHERE created_by IN (SELECT id FROM rehearsal_control)")
    require(rows.fetchall() == [("Arroz",)] * 3, "blocked change persisted")


def delivered(root, inbox, code):
    events = [json.loads(private(p).read_bytes()) for p in (root / inbox).glob("*.json")]
    return [(e["event"], e["at"]) for e in sorted(events, key=lambda e: e["at"]) if e["code"] == code]


def wait_for(predicate):
    deadline = time.monotonic() + 80
    while not predicate():
        require(time.monotonic() < deadline, "archive did not converge")
        time.sleep(0.1)


def await_both(observer, point):
    wait_for(lambda: observer.db.execute("""
        SELECT EXISTS (SELECT FROM pg_ls_archive_statusdir() WHERE name = %s)
    """, (point.segment + ".done",)).fetchone()[0])


def witness_outage(root, observer, now):
    db = observer.db
    with witness.connect(root) as subscriber:
        subscriber.execute("ALTER SUBSCRIPTION loss_witness DISABLE")
        try:
            witness.wait_until(db, "SELECT NOT wal_lab.connected()")
            with denied("P5401"):
                db.execute("UPDATE account_deletion_jobs SET accepted_at = now() WHERE state = 'prepared'")
            require(state(db)["last"] == 0, "unwitnessed acceptance survived")
            ttl, issues, _ = observer.poll(now)
            require(ttl == 0 and "wal_witness_unavailable" in issues, "witness outage missed")
        finally:
            subscriber.execute("ALTER SUBSCRIPTION loss_witness ENABLE")
    witness.wait_until(db, "SELECT wal_lab.connected()")


def watchdog(root, now):
    result = subprocess.run([sys.executable, HERE / "wal_coverage.py", root, str(now)], env={},
                            capture_output=True, check=True, timeout=10)
    return json.loads(result.stdout)


def silence(root, observer, writer, now):
    # Use a short real lease for this fault. Commit after it expires, without another poll.
    observer.db.execute("UPDATE wal_lab.admission SET until_time = clock_timestamp() + interval '500 ms'")
    with denied("P5402"):
        with writer.transaction():
            change_items(writer, "Sin permiso")
            writer.execute("SELECT pg_sleep(0.6)")
    unchanged(writer)
    require("monitor_silent" in watchdog(root, now + SILENCE), "missing watchdog alert")


def interrupt(root, observer, writer, start):
    db = observer.db
    before = observer.failures()
    with unavailable(root / "vault_b"):
        first = observer.probe(start + POLL)
        wait_for(lambda: observer.failures() > before)
        require(observer.repo.path("vault_a", first.segment).exists()
                and not observer.repo.path("vault_b", first.segment).exists(), "partial transfer not exercised")
        ttl, issues, _ = observer.poll(start + POLL)
        require(ttl > 0 and "wal_archive_failed" in issues, "failure not detected")
        with unavailable(root / "vault_a"):
            last = observer.probe(start + 2 * POLL)
            for age in range(2 * POLL, STOP + 1, POLL):
                observer.pulse(start + age)
                ttl, issues, disk = observer.poll(start + age)
                require((ttl > 0) == (age < STOP) and ("wal_late" in issues) == (age >= 300),
                        "incorrect coverage decision")
            require("wal_writes_blocked" in issues and "wal_backlog" in issues and disk.queued >= 2
                    and disk.wal_bytes >= 2 * SIZE, "missing WAL pressure")
            with denied("P5402"):
                change_items(writer, "Fuera de plazo")
            unchanged(writer)
            require(not observer.repo.path("vault_a", last.segment).exists(), "second outage not exercised")
    require(delivered(root, "primary", "wal_late") == [("open", start + 300)] and
            delivered(root, "secondary", "wal_late") == [("escalated", start + 600)], "wrong alert times")
    # Wake the archiver, without attributing a fresh observation time to queued segments.
    db.execute("SELECT pg_create_restore_point('wal_lab_retry')")
    db.execute("SELECT pg_switch_wal()")
    require(observer.points[-1].at == start + STOP, "missing low-traffic probes")
    await_both(observer, observer.points[-1])
    wait_for(lambda: observer.db.execute("""
        SELECT NOT EXISTS (SELECT FROM pg_ls_archive_statusdir() WHERE name LIKE '%.ready')
    """).fetchone()[0])
    require(observer.poll(start + STOP + POLL)[0] == 0, "late delivery reopened writes")
    with denied("P5402"):
        change_items(writer, "Reintento")
    unchanged(writer)
    return disk


def break_chain(observer, writer, now):
    # The latest receipt is intact. Removing a dependency must revoke the current grant.
    original = observer.repo.path("vault_b", observer.points[0].segment)
    hidden = original.rename(observer.root / "control/held-segment")
    try:
        ttl, issues, _ = observer.poll(now)
        require(not ttl and "wal_coverage_unknown" in issues, "historical gap missed")
        with denied("P5402"):
            change_items(writer, "Sin cadena")
        unchanged(writer)
    finally:
        hidden.rename(original)
    require(not observer.poll(now + 1)[0], "old proof renewed admission")
    await_both(observer, observer.probe(now + POLL))
    ttl, issues, _ = observer.poll(now + POLL)
    require(ttl > 0 and not issues, "chain repair unverified")


def exercise(root, cluster, repo, record):
    require(os.geteuid() != 0, "non-root archive lab required")
    with cluster.connect(os.environ["SL_SOURCE"]) as db, cluster.connect(os.environ["SL_SOURCE"]) as writer:
        witness.check_instance(db, root / "source")
        db.execute((HERE / "wal_guard.sql").read_text())
        observer = Observer(root, db, repo, record)
        with denied("P5402"):
            change_items(writer, "Antes de cubrir")
        await_both(observer, observer.pulse(0))
        require(observer.poll(0)[:2] == (SILENCE, []), "initial probe failed")
        witness_outage(root, observer, POLL)
        await_both(observer, observer.probe(2 * POLL))
        require(observer.poll(2 * POLL)[0] > 0, "witness did not resume")
        silence(root, observer, writer, 2 * POLL)
        start = 5 * POLL
        await_both(observer, observer.probe(start))
        observer.poll(start)
        require(not watchdog(root, start), "watchdog did not recover")
        disk = interrupt(root, observer, writer, start)
        fresh = start + STOP + 2 * POLL
        await_both(observer, observer.probe(fresh))
        ttl, issues, _ = observer.poll(fresh)
        require(ttl > 0 and not issues, "coverage not restored")
        require(delivered(root, "primary", "wal_late")[-1] == ("resolved", fresh)
                and delivered(root, "secondary", "wal_late")[-1] == ("closed", fresh), "missing closure")
        break_chain(observer, writer, fresh + POLL)
        record["late_lsn"] = change_items(writer, "Avena")
        record["latest"] = time.time()
        record["probe"] = fresh + 3 * POLL
        last = observer.probe(record["probe"])
        await_both(observer, last)
        ttl, issues, recovered = observer.poll(last.at)
        require(ttl > 0 and not issues and recovered.queued == 0, "retry queue not drained")
        record["end"] = last.segment
        report = dict(queued=disk.queued, wal_bytes=disk.wal_bytes, failures=observer.failures()
                      - observer.initial_failures, blocked_s=STOP, remaining=recovered.queued)
        lines = [
            "PASS wal, idle marker verified and missing witness blocked deletion",
            "PASS wal, expired grant denied in-flight commit and watchdog alerted",
            "PASS wal, partial and double outage, warning, escalation and write protection",
            "PASS wal, late retries stayed blocked until fresh dual coverage and drain",
            "PASS wal, historical gap revoked admission and fresh proof restored writes",
            "WAL " + json.dumps(report),
        ]
        publish(root / "control/wal-report", ("\n".join(lines) + "\n").encode())
