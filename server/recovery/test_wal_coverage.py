"""WAL coverage policy boundaries and evidence controls. No running cluster required."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from alerts import tick
from archive import Blocked
from ci_rehearsals import wal_report
from pitr_archive import SIZE
from wal_coverage import Observer, Point, Policy, RESERVE, Space, verified


HEALTHY = Space(0, SIZE, 2 * RESERVE)
FIRST = "000000010000000000000001"
SECOND = "000000010000000000000002"
THIRD = "000000010000000000000003"
BASE = Point(0, FIRST)


class WalCoverageTests(unittest.TestCase):
    def setUp(self):
        self.policy = Policy()

    def sample(self, at, point=BASE, disk=HEALTHY, witness=True, failed=False):
        return self.policy.decide(at, point, disk, witness, failed)

    def test_deadlines_and_grant_never_outlive_coverage(self):
        for at in (*range(0, 840, 60), 839, 840):
            ttl, alerts, urgent = self.sample(at)
            self.assertEqual(ttl, min(120, 840 - at))
            self.assertEqual(alerts["wal_late"], at >= 300)
            self.assertEqual("wal_late" in urgent, at >= 600)
            self.assertEqual(alerts["wal_writes_blocked"], at >= 840)

    def test_first_poll_must_have_a_fresh_verified_point(self):
        for point in (None, BASE, Point(501, FIRST)):
            with self.subTest(point=point):
                self.assertEqual(Policy().decide(500, point, HEALTHY, True, False)[0], 0)
        self.assertEqual(self.sample(0, failed=True)[0], 0)

    def test_witness_loss_and_monitor_silence_require_new_evidence(self):
        self.assertEqual(self.sample(0)[0], 120)
        self.assertEqual(self.sample(60, witness=False)[0], 0)
        self.assertEqual(self.sample(61)[0], 0)
        self.assertEqual(self.sample(62, Point(62, SECOND))[0], 120)
        self.assertEqual(self.sample(182, Point(62, SECOND))[0], 0)
        self.assertEqual(self.sample(183, Point(183, THIRD))[0], 120)

    def test_missing_coverage_and_time_regression(self):
        self.sample(0)
        self.assertEqual(self.sample(60, None)[0], 0)
        self.assertEqual(self.sample(61, Point(61, FIRST))[0], 0)
        self.assertEqual(self.sample(62, Point(62, SECOND))[0], 120)
        self.assertEqual(self.sample(63, Point(63, FIRST))[0], 0)
        with self.assertRaisesRegex(Blocked, "observation time"):
            self.sample(62)

    def test_late_retry_cannot_close_a_blocked_incident(self):
        for at in range(0, 841, 60):
            self.sample(at)
        ttl, flags, _ = self.sample(900, Point(840, SECOND))
        self.assertEqual(ttl, 0)
        self.assertTrue(flags["wal_late"])
        fresh = Point(920, THIRD)
        self.assertEqual(self.sample(920, fresh, failed=True)[0], 0)
        self.assertEqual(self.sample(921, fresh, Space(1, SIZE, RESERVE))[0], 0)
        ttl, flags, _ = self.sample(922, fresh)
        self.assertEqual(ttl, 120)
        self.assertFalse(any(flags.values()))

    def test_disk_unknown_low_free_or_large_queue_blocks(self):
        for disk in (None, Space(0, SIZE, RESERVE - 1), Space(32, 32 * SIZE, RESERVE)):
            with self.subTest(disk=disk):
                self.sample(0)
                ttl, flags, _ = self.sample(1, disk=disk)
                self.assertEqual(ttl, 0)
                self.assertTrue(flags["wal_disk_unsafe"])
                self.policy = Policy()

    def test_backlog_warning_under_valid_grant(self):
        self.sample(0)
        for disk in (Space(2, 2 * SIZE, RESERVE), Space(0, 32 * SIZE, RESERVE)):
            ttl, flags, _ = self.sample(60, disk=disk)
            self.assertGreater(ttl, 0)
            self.assertTrue(flags["wal_backlog"])

    def test_idle_probe_schedule(self):
        observer = Mock(points=[BASE])
        self.assertIsNone(Observer.pulse(observer, 239))
        observer.probe.assert_not_called()
        Observer.pulse(observer, 240)
        observer.probe.assert_called_once_with(240)

    def test_partial_tail_and_missing_middle_segment(self):
        repo = Mock()
        repo.path.side_effect = lambda vault, name: Mock(is_file=lambda: (vault, name) != ("vault_b", SECOND))
        repo.read.return_value = repo.segment.return_value = b"same"
        points = [BASE, Point(240, SECOND)]
        self.assertEqual(verified(repo, FIRST, points), BASE)
        with self.assertRaisesRegex(Blocked, "archive gap"):
            verified(repo, FIRST, points + [Point(480, THIRD)])

    def test_both_bases_and_intermediate_wal_must_match(self):
        repo = Mock()
        repo.read.side_effect = [b"a", b"b"]
        with self.assertRaisesRegex(Blocked, "different bases"):
            verified(repo, FIRST, [BASE])
        repo.read.side_effect = None
        repo.read.return_value = b"same"
        repo.segment.side_effect = [b"same", b"mismatch"]
        with self.assertRaisesRegex(Blocked, "different WAL copies"):
            verified(repo, FIRST, [Point(240, THIRD)])

    def test_escalation_when_first_sample_is_already_overdue(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in ("supervisor", "primary", "secondary"):
            (root / folder).mkdir(mode=0o700)
        for at in (601, 602):
            tick(root, at, {"wal_late": True, "other": True}, escalate_now={"wal_late"})
        tick(root, 603, {"wal_late": False})
        delivered = [json.loads(p.read_bytes()) for p in (root / "secondary").glob("*.json")]
        self.assertEqual(sorted((r["code"], r["event"]) for r in delivered),
                         [("wal_late", "closed"), ("wal_late", "escalated")])

    def test_ci_requires_outage_block_and_drain_evidence(self):
        data = dict(queued=5, wal_bytes=10 * SIZE, failures=1, blocked_s=840, remaining=0)
        line = "WAL " + json.dumps(data)
        self.assertEqual(wal_report(line), line)
        for malformed in ("", line + "\n" + line, "WAL {}"):
            with self.assertRaises(RuntimeError):
                wal_report(malformed)
        for key, value in (("queued", 1), ("failures", 0), ("remaining", 1), ("wal_bytes", SIZE),
                           ("blocked_s", 900), ("failures", True)):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                wal_report("WAL " + json.dumps({**data, key: value}))
