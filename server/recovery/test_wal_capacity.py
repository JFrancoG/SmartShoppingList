"""Bound the real PITR sample and independently check the full retention projection."""
from decimal import Decimal
import json
import unittest

from archive import Blocked
from ci_rehearsals import pitr_report, wal_capacity_report
from pitr_archive import SIZE, chain
from wal_capacity import GB, MAX_WINDOW, filename, number, project, report, span, verify_window


class WalCapacityTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(first=filename(2), last=filename(29), base_bytes=5_000_000,
                         history_bytes=366, segment_bytes=SIZE + 28, samples={
                             "low": [[112, 1]] * 6,
                             "mixed": [[4206984, 1]] * 5 + [[21034536, 2]],
                             "high": [[21034536, 2]] * 6,
                         })
        self.pitr = dict(segments=28, wal_bytes=28 * SIZE, base_bytes=5_000_000, backup_s=1,
                         archive_age_s=1, stage_s=1, latest_s=1, earlier_s=1, loss_to_verified_s=3)

    def test_rollover_uses_new_log_and_resets_segment(self):
        names = ["0000000100000000000000FF", "000000010000000100000000", "000000010000000100000001"]
        self.assertEqual(list(span(names[0], names[-1])), names)
        self.assertEqual(number(names[1]), 256)

    def test_invalid_names_and_foreign_timelines(self):
        for bad in ("../", "000000010000000000000100", "000000020000000000000001", filename(2) + ".backup"):
            with self.assertRaises(Blocked):
                number(bad)

    def test_large_ranges_are_opt_in_and_bounded(self):
        with self.assertRaises(Blocked):
            chain(filename(2), filename(29))
        self.assertEqual(len(list(span(filename(1), filename(64)))), 64)
        for start, end, limit in ((3, 1, 64), (1, 65, 64), (1, MAX_WINDOW + 1, MAX_WINDOW)):
            with self.assertRaises(Blocked):
                span(filename(start), filename(end), limit)

    def test_long_inventory_rejects_gap_duplicate_reordering_and_extra_tail(self):
        names = [filename(n) for n in range(1, 5055)]
        verify_window(names[0], names[-1], names)
        for bad in (names[1:], names[:-1], names[:255] + names[256:], names[:255] + names[254:],
                    names[:255] + names[256:254:-1] + names[257:], names + [filename(5055)]):
            with self.assertRaises(Blocked):
                verify_window(names[0], names[-1], bad)

    def test_daily_base_history_and_extra_switch_counted_once(self):
        result = report(self.data)
        self.assertEqual((result["days"], result["slots"], result["vaults"]), (14, 5040, 2))
        for profile, files in (("low", 5054), ("mixed", 5894), ("high", 10094)):
            row = result["projected"][profile]
            self.assertEqual(row["segments"], files)
            self.assertEqual(row["last"], filename(1 + files))
            used = files * (SIZE + 28) + 14 * 5_000_366
            self.assertEqual(row["bytes_per_vault"], used)
            self.assertEqual(row["margin_bytes"], 100 * GB - used)
            self.assertEqual(row["rollover_bytes"], used + 5_000_366 + SIZE + 28)

    def test_warning_precedes_exhaustion_and_counts_decimal_gb(self):
        rows = report(self.data)["projected"]
        self.assertIsNone(rows["mixed"]["full_slot"])
        self.assertEqual(rows["high"]["full_slot"], 2975)
        self.assertEqual(rows["high"]["warning_slot"], 2380)
        self.assertLess(rows["high"]["margin_bytes"], 0)

    def test_exact_capacity_in_first_interval(self):
        first = 5_000_366 + 2 * (SIZE + 28)
        row = project(self.data, "low", first, Decimal(0), self.data["base_bytes"])
        self.assertEqual((row["warning_slot"], row["full_slot"]), (1, 1))

    def test_reserve_covers_rollover_and_larger_daily_bases(self):
        rows = report(self.data, base_bytes=GB)["projected"]
        self.assertIsNotNone(rows["mixed"]["full_slot"])
        for row in rows.values():
            self.assertLessEqual(5 * row["rollover_bytes"], 4 * GB * row["gb_with_reserve"])
            self.assertGreater(5 * row["rollover_bytes"], 4 * GB * (row["gb_with_reserve"] - 1))

    def test_two_vault_costs_and_quota_override(self):
        row = report(self.data, 250, Decimal("0.02"))["projected"]["high"]
        self.assertIsNone(row["warning_slot"])
        self.assertIsNone(row["full_slot"])
        self.assertEqual(row["monthly_eur_net"], "6.78")
        self.assertEqual(row["wal_monthly_eur_net"], "6.77")

    def test_reject_invalid_budget(self):
        for kwargs in (dict(quota_gb=0), dict(base_bytes=-1), dict(rate=Decimal("-1")),
                       dict(rate=Decimal("NaN")), dict(rate=Decimal("Infinity"))):
            with self.assertRaises(Blocked):
                report(self.data, **kwargs)

    def test_missing_and_incoherent_measurements(self):
        for change in (dict(segment_bytes=SIZE), dict(last=filename(20)), dict(samples={}),
                       dict(base_bytes=True), dict(history_bytes=0)):
            with self.assertRaises(Blocked):
                report(dict(self.data, **change))
        for bad in ([], [[0, 1]] * 6, [[112, 2]] * 6, [[112, True]] * 6):
            with self.assertRaises(Blocked):
                report(dict(self.data, samples=dict(self.data["samples"], low=bad)))

    def test_ci_requires_both_reports_and_recomputes_each_total(self):
        pitr = "PITR " + json.dumps(self.pitr)
        with self.assertRaises(RuntimeError):
            pitr_report(pitr)
        result = report(self.data)
        line = "WAL_CAPACITY " + json.dumps(result)
        output = pitr + "\n" + line
        self.assertEqual(wal_capacity_report(output), line)
        for bad in (pitr, line, output + "\n" + line, output.replace('"slots": 5040', '"slots": 1'),
                    output.replace('"base_bytes": 5000000', '"base_bytes": 42', 1),
                    output.replace('"segments": 5894', '"segments": 5893'),
                    output.replace('"monthly_eur_net": "5.44"', '"monthly_eur_net": "0.00"')):
            with self.assertRaises(RuntimeError):
                wal_capacity_report(bad)
