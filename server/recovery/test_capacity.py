"""Reject partial runs and check calculations independently of host speed."""
from pathlib import Path
import tempfile
import unittest

from archive import Blocked
from capacity import EVENTS, OPERATIONS, latency, summarize
from ci_rehearsals import run


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.trace = {
            "bytes": dict(legacy=100, encrypted=20, restored=200, load_wal=30),
            "events": [(event, n * 1_000_000) for n, event in enumerate(EVENTS, 1)],
        }
        self.rounds = [
            dict(elapsed=1_000_000_000, cpuMicroseconds=4500, peakRSSBytes=4096,
                 clients=[{op: [1_000_000] * 25 for op in OPERATIONS} for _ in range(count)])
            for count in (1, 4)
        ]

    def summary(self):
        return summarize("small", self.trace, self.rounds)

    def test_includes_failed_attempt_and_both_verifications(self):
        times = self.summary()["times_ms"]
        self.assertEqual(times["stop_to_verified"], 9)
        self.assertEqual(times["stop_to_first"], 8)
        self.assertEqual(times["clean_to_verified"], 8)
        self.assertEqual(times["snapshot_age_at_stop"], 3)

    def test_concurrent_throughput_uses_wall_time_and_nearest_rank(self):
        load = self.summary()["load"][1]
        self.assertEqual(load["requests_per_second"], 300)
        self.assertEqual(load["swift_cpu_ms"], 4.5)
        self.assertEqual(latency([n * 1_000_000 for n in range(25, 0, -1)]),
                         {"p50": 13, "p95": 24, "p100": 25})

    def test_missing_restart(self):
        self.trace["events"].pop()
        with self.assertRaisesRegex(Blocked, "timeline"):
            self.summary()

    def test_backwards_clock(self):
        self.trace["events"][-1] = ("verified", 1)
        with self.assertRaisesRegex(Blocked, "timeline"):
            self.summary()

    def test_missing_disk_usage(self):
        del self.trace["bytes"]["load_wal"]
        with self.assertRaisesRegex(Blocked, "sizes"):
            self.summary()

    def test_missing_sample_in_one_client(self):
        self.rounds[1]["clients"][3]["replay"].pop()
        with self.assertRaisesRegex(Blocked, "samples"):
            self.summary()

    def test_impossible_sequential_duration(self):
        self.rounds[0]["elapsed"] = 74_999_999
        with self.assertRaisesRegex(Blocked, "elapsed"):
            self.summary()

    def test_invalid_resource_measurement(self):
        self.rounds[1]["cpuMicroseconds"] = 0
        with self.assertRaisesRegex(Blocked, "resource"):
            self.summary()

    def test_marker_alone_cannot_satisfy_ci(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "recovery"
            directory.mkdir()
            (directory / "rehearse.sh").write_text(
                "echo 'PASS capacity small, verified recovery and concurrent requests'\n"
            )
            with self.assertRaisesRegex(RuntimeError, "one capacity report"):
                run(Path(root), "capacity")
