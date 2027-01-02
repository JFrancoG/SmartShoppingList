"""Placement, evidence integrity and independent p99 onset grids for #54-BV."""
from collections import Counter
import csv
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import patch

from adverse_report import profiles, summarize
from burst_order import check_options, permutation, validate
from ci_rehearsals import run
from group_load import destination
from read_wait_report import export
from test_burst_order import BASE, burst_log


class EdgePlacementTests(TestCase):
    def test_partition_preserves_each_cycle_and_order_within_each_block(self):
        for n in range(1, 12):
            profile = f"writer-{n}"
            slots = tuple(range(1, 15))
            self.assertEqual(permutation(profile, "reference"), slots)
            for cycle in range(5):
                writer = tuple(i for i in slots if destination(profile, cycle, i) == cycle)
                other = tuple(i for i in slots if i not in writer)
                self.assertEqual(len(writer), n)
                self.assertEqual(permutation(profile, "early"), other + writer)
                self.assertEqual(permutation(profile, "late"), writer + other)

    def test_four_others_cross_only_the_first_boundary_when_early(self):
        for order, expected in (("early", [1, 2, 3, 4]), ("late", [11, 12, 13, 14])):
            outside = [i for i, orig in enumerate(permutation("writer-10", order), 1)
                       if destination("writer-10", 0, orig)]
            self.assertEqual(outside, expected)

    def test_anchor_matches_previous_drill(self):
        for old, new in (("original", "reference"), ("first", "early"), ("fourth", "late")):
            self.assertEqual(permutation("writer-11", new), permutation("writer-11", old))

    def test_no_duplicate_zero_or_out_of_range_placements(self):
        self.assertEqual(permutation("writer-0", "reference"), tuple(range(1, 15)))
        for profile, order in (("writer-0", "early"), ("writer-0", "late"), ("writer-12", "reference"),
                               ("writer-12", "early"), ("spread", "late"), ("writer-10", "first")):
            with self.assertRaises(ValueError):
                permutation(profile, order)
            with self.assertRaises(ValueError):
                check_options(order, profile, 4, 1)

    def test_incompatible_runtime_options_are_rejected_before_launch(self):
        options = BASE | dict(group_profile="writer-9", burst="early")
        with patch("ci_rehearsals.subprocess.run") as launch:
            for change in (dict(pool_size=2), dict(leg=3), dict(link_ms=0), dict(read_wait=False),
                           dict(generator="shared"), dict(group_profile="writer-0")):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", **(options | change))
            launch.assert_not_called()

    def test_exchanged_burst_totals_cannot_be_relabelled(self):
        window = json.loads(burst_log(1, "writer-10", "early").splitlines()[4].split(" ", 1)[1])
        window["arrivals"]["order"] = "late"
        with self.assertRaises(RuntimeError):
            validate(window["arrivals"], "writer-10", "late", window["phases"]["stress"])


class EdgeReportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logs = [burst_log(leg, profile, order) for leg in (1, 2) for _, _, profile, order in profiles(leg)]

    def render(self, kind):
        output = StringIO()
        export(StringIO("".join(self.logs)), output, adverse=kind)
        return list(csv.DictReader(StringIO(output.getvalue())))

    def reject(self, logs):
        output = StringIO()
        with self.assertRaises(RuntimeError):
            export(StringIO("".join(logs)), output, adverse="summary")
        self.assertEqual(output.getvalue(), "")

    def test_full_grid_and_reverse_order(self):
        expected = [(10, 4, f"writer-{n}", order) for n in range(1, 12) for order in ("reference", "early", "late")]
        self.assertEqual(Counter(profiles(1)), Counter(expected + [(10, 4, "writer-0", "reference")]))
        self.assertEqual(profiles(2), profiles(1)[::-1])
        with self.assertRaises(ValueError):
            profiles(3)

    def test_phase_and_arrival_denominators(self):
        phases = self.render("phases")
        arrivals = self.render("arrivals")
        self.assertEqual(len(phases), 1088)
        self.assertEqual(len(arrivals), 1088)
        self.assertEqual(sum(int(r["all_offered"]) for r in phases), 1196800)
        self.assertEqual(sum(int(r["offered"]) for r in arrivals), 272 * 1680)
        for row in arrivals:
            positions = row["other_ordinals"].split("|") if row["other_ordinals"] else []
            self.assertEqual(int(row["other"]), 120 * len(positions))

    def test_no_false_onset_or_repeated_zero(self):
        rows = self.render("summary")
        self.assertEqual(len(rows), 102)
        self.assertEqual(sum(r["writer_reads"] == "0" for r in rows), 3)
        for row in rows:
            self.assertEqual(int(row["windows"]), 8 if row["mode"] == "all" else 4)
            self.assertEqual(int(row["stress_writer_offered"]), int(row["writer_reads"]) * int(row["windows"]) * 120)
            for k in ("first_breach", "first_majority", "sustained_majority_start"):
                self.assertEqual(row[k], "0")

    def test_nonmonotonic_and_policy_specific_onsets_before_rounding(self):
        rows = []
        for _, _, profile, order in profiles(1):
            n = int(profile.split("-")[1])
            for i in range(8):
                mode = "fair" if i < 4 else "selective"
                base = dict(burst_order=order, pool_size=4, group_profile=profile, mode=mode)
                misses = {6: 1, 7: 4, 8: 5, 10: 6, 11: 8}.get(n, 0) if order == "early" else 0
                rows.append(dict(base, phase="recovery", target="miss" if i < misses else "met",
                                 validated_p99_ms=500.0001 if i < misses else 500))
                rows.append(dict(base, phase="stress", offered=1680, ok=1680, missed=0, refused=0, wait_sum_ms=1,
                                 http_sum_ms=1, pg_n=1, pg_lock=0, writer_group_offered=120*n, writer_group_ok=120*n,
                                 cancel_offered=120, cancel_ok=120, cancel_missed=0, cancel_proxy_503=0, cancel_vapor_503=0))
        result = summarize(rows)
        for mode, expected in (("all", [6, 8, 10]), ("fair", [6, 7, 10]), ("selective", [8, 11, 11])):
            for key, n in zip(("first_breach", "first_majority", "sustained_majority_start"), expected):
                self.assertEqual([(r["burst_order"], r["writer_reads"]) for r in result if r["mode"] == mode and r[key]],
                                 [("early", n)])

    def test_missing_duplicate_interchanged_or_legacy_series(self):
        self.reject(self.logs[:-1])
        self.reject(self.logs + self.logs[:1])
        self.reject(self.logs[:2][::-1] + self.logs[2:])
        self.reject([burst_log(1, "writer-11", "original")] + self.logs[1:])
        self.reject(self.logs[:-1] + [self.logs[-1].rstrip().rsplit("\n", 1)[0]])

    def test_exclusive_export(self):
        for other in (dict(bursts="phases"), dict(concentration="summary"), dict(compare_groups=True),
                      dict(compare_pools=True)):
            with self.assertRaises(ValueError):
                export(StringIO(), StringIO(), adverse="summary", **other)
        with self.assertRaises(ValueError):
            export(StringIO(), StringIO(), adverse="invalid")
