"""One external observer for a short-lived PostgreSQL 18 archive. No hosted endpoints."""
from dataclasses import dataclass
from datetime import timedelta
import json
from pathlib import Path
import shutil
import sys

import psycopg

from alerts import tick
from archive import Blocked, private, require
from local import state
from monitor import witness_checks
from pitr import switch, validate
from pitr_archive import SIZE, chain, check_root
from witness import check_instance

POLL = 60
SILENCE = 2 * POLL
INTERVAL = 4 * POLL
WARNING = 5 * POLL
ESCALATION = 10 * POLL
STOP = 14 * POLL
RESERVE = 1024**3


@dataclass(frozen=True)
class Point:
    at: int
    segment: str


@dataclass(frozen=True)
class Space:
    queued: int
    wal_bytes: int
    free: int

    @property
    def pressure(self):
        return self.queued >= 2 or self.wal_bytes >= 32 * SIZE

    @property
    def critical(self):
        return self.free < RESERVE or self.queued >= 32


def space(db, root):
    queued, size = db.execute("""
        SELECT (SELECT count(*) FROM pg_ls_archive_statusdir() WHERE name LIKE '%.ready'),
               (SELECT coalesce(sum(size), 0)::bigint FROM pg_ls_waldir())
    """).fetchone()
    return Space(queued, size, shutil.disk_usage(root / "source/db/pg_wal").free)


class Policy:
    """Use the generation time of a verified marker, never the retry or file mtime."""
    def __init__(self):
        self.last = None
        self.point = None
        self.blocked_at = -1
        self.late = False

    def decide(self, now, point, disk, witness_ok, failed):
        require(type(now) is int and now >= 0 and (self.last is None or now >= self.last), "invalid observation time")
        if self.last is not None and now - self.last >= SILENCE:
            self.blocked_at = self.last + SILENCE
        self.last = now
        if point and (not 0 <= point.at <= now or (self.point and point != self.point and
                      (point.at <= self.point.at or point.segment <= self.point.segment))):
            point = None
        if point:
            self.point = point
        age = now - self.point.at if self.point else None
        unsafe = (point is None or not witness_ok or disk is None or disk.critical or age >= STOP)
        if unsafe:
            self.blocked_at = now
        elif (self.blocked_at is not None and point.at > self.blocked_at and age < WARNING
              and not failed and disk.queued == 0):
            self.blocked_at = None
        closed = self.blocked_at is not None
        # A queued marker can be recent at delivery. Keep the incident open until admission is safe.
        self.late = (age is not None and age >= WARNING) or (closed and self.late)
        flags = {
            "wal_coverage_unknown": point is None,
            "wal_archive_failed": failed,
            "wal_late": self.late,
            "wal_backlog": disk is not None and disk.pressure,
            "wal_disk_unsafe": disk is None or disk.critical,
            "wal_witness_unavailable": not witness_ok,
            "wal_writes_blocked": closed,
        }
        urgent = {"wal_late"} if age is not None and age >= ESCALATION else set()
        return (0 if closed else min(SILENCE, STOP - age)), flags, urgent


def verified(repo, first, points):
    """Missing tail means pending delivery. A hole before an acknowledged point is fatal."""
    require(repo.read("vault_a", "base") == repo.read("vault_b", "base"), "different bases")
    last = None
    for index, point in enumerate(points):
        names = chain(first, point.segment)
        missing = [v for v in ("vault_a", "vault_b") if not repo.path(v, point.segment).is_file()]
        if missing:
            require(not any(repo.path(v, later.segment).is_file()
                            for v in missing for later in points[index + 1:]), "archive gap")
            break
        for name in names:
            if last is None or name > last.segment:
                require(repo.segment(name) == repo.read("vault_a", name), "different WAL copies")
        last = point
    return last


class Observer:
    def __init__(self, root, db, repo, record):
        self.root, self.db, self.repo, self.record = root, db, repo, record
        check_instance(db, root / "source")
        self.policy = Policy()
        self.points = []
        self.initial_failures = self.failures()
        self.seen_failures = self.initial_failures
        self.retry_pending = False

    def failures(self):
        return self.db.execute("SELECT failed_count FROM pg_stat_archiver").fetchone()[0]

    def pulse(self, now):
        if not self.points or now - self.points[-1].at >= INTERVAL:
            return self.probe(now)

    def probe(self, now):
        # Generate WAL even without client traffic. The database supplies the segment name.
        self.db.execute("INSERT INTO wal_lab.probes VALUES (%s)", (now,))
        point = Point(now, switch(self.db))
        chain(self.record["first"], point.segment)
        require(not self.points or (now > self.points[-1].at and point.segment > self.points[-1].segment),
                "probe did not advance")
        self.points.append(point)
        return point

    def poll(self, now):
        started = self.db.execute("SELECT clock_timestamp()").fetchone()[0]
        disk = point = None
        witness_ok = False
        failed = True
        try:
            system, connected = self.db.execute(
                "SELECT system_identifier, wal_lab.connected() FROM pg_control_system()").fetchone()
            require(str(system) == private(self.root / "control/system").read_text(), "different cluster")
            disk = space(self.db, self.root)
            witness_ok = connected and not any(witness_checks(self.root, state(self.db)).values())
            validate(self.record)
            point = verified(self.repo, self.record["first"], self.points)
            failures = self.failures()
            require(failures >= self.seen_failures, "archiver counters reset")
            self.retry_pending |= failures > self.seen_failures
            self.seen_failures = failures
            if point and point == self.points[-1] and disk.queued == 0:
                self.retry_pending = False
            failed = self.retry_pending
        except (Blocked, OSError, psycopg.Error):
            point = None
        ttl, flags, urgent = self.policy.decide(now, point, disk, witness_ok, failed)
        # Revoke before notification. A stopped observer cannot renew the database deadline.
        grant = self.db.execute("""
            UPDATE wal_lab.admission SET until_time = %s WHERE boot = pg_postmaster_start_time()
        """, (started + timedelta(seconds=ttl),))
        require(grant.rowcount == 1, "invalid admission generation")
        issues = tick(self.root, now, flags, escalate_now=urgent)
        return ttl, issues, disk


if __name__ == "__main__":
    # Separate watchdog with access to local notification receipts, no database configuration.
    root = Path(sys.argv[1])
    check_root(root)
    print(json.dumps(tick(root, int(sys.argv[2]), silence=SILENCE)))
