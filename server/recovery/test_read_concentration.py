"""Concentration profiles, matched windows and threshold reporting for #54-BT."""
from collections import Counter
from csv import DictReader
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from ci_rehearsals import run
from group_load import CONCENTRATIONS, destination, summarize, validate
from read_concentration import LEGS, level, mark_onsets, profiles
from read_wait_report import export
from test_group_load import OPTIONS, group_log


class ConcentrationTests(TestCase):
    def test_nested_levels_change_one_read_and_balance_other_groups(self):
        for cycle in range(5):
            previous = None
            for n in range(15):
                homes = [destination(f"writer-{n}", cycle, k) for k in range(1, 15)]
                self.assertEqual(homes.count(cycle), n)
                rest = [homes.count(i) for i in range(5) if i != cycle]
                self.assertLessEqual(max(rest) - min(rest), 1)
                if previous:
                    self.assertEqual(sum(a != b for a, b in zip(previous, homes)), 1)
                previous = homes

    def test_anchor_profiles_match_previous_schedules(self):
        for n, profile in ((2, "spread"), (14, "clustered")):
            for c in range(5):
                for i in range(1, 15):
                    self.assertEqual(destination(f"writer-{n}", c, i), destination(profile, c, i))

    def test_each_phase_has_fixed_per_group_demand_including_misses(self):
        for n in range(15):
            profile = f"writer-{n}"
            for cycles in (20, 60, 120):
                attempts = [(c, destination(profile, c, i), "missed" if i == 5 else "ok")
                            for c in range(cycles) for i in range(1, 15)]
                data = summarize(profile, attempts)
                self.assertEqual(data["same"], cycles * n)
                self.assertEqual(data["offered"], [14 * cycles // 5] * 5)
                validate(data, profile, dict(offered=cycles * 14, ok=cycles * 13, missed=cycles))

    def test_wrong_concentration_fails_even_with_balanced_volumes(self):
        data = summarize("writer-6", [(c, destination("writer-6", c, i), "ok")
                                      for c in range(5) for i in range(1, 15)])
        with self.assertRaises(RuntimeError):
            validate(data | dict(profile="writer-7"), "writer-7", dict(offered=70, ok=70, missed=0))

    def test_only_canonical_counts_and_existing_pool_guards(self):
        with patch("ci_rehearsals.subprocess.run") as launch:
            for profile in ("writer-15", "writer--1", "writer-2.0", "writer-02", "writer-", 2):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", **(OPTIONS | dict(group_profile=profile)))
            for change in (dict(pool_size=None), dict(link_ms=0), dict(read_wait=False)):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", **(OPTIONS | dict(group_profile="writer-0") | change))
            launch.assert_not_called()

    def test_periodic_and_fast_reverse_the_same_grid(self):
        self.assertEqual(LEGS, (1, 2))
        self.assertEqual(profiles(1), profiles(2)[::-1])
        self.assertEqual(Counter(profiles(1)), Counter(
            (10, size, f"writer-{n}") for size, levels in ((4, range(15)), (2, [0, 1, 2, 7, 14])) for n in levels))
        with self.assertRaises(ValueError):
            profiles(3)

    def test_compare_p99_before_rounding_and_require_strict_majority(self):
        rows = [dict(phase="recovery", pool_size=4, group_profile="writer-7", mode="fair", target="miss",
                     validated_p99_ms=ms) for ms in (120, 500, 500.0001, 880)]
        out = level(rows, 4, "fair", 7)
        self.assertEqual(out["p99_breaches"], 2)
        self.assertEqual(out["majority"], 0)
        self.assertEqual(out["recovery_target_met"], 0)
        self.assertEqual(out["writer_pct"], 50)
        self.assertEqual(level(rows[1:], 4, "fair", 7)["majority"], 1)

    def test_isolated_and_reversed_breaches_are_not_a_sustained_onset(self):
        rows = [dict(p99_breaches=k, majority=int(k > 4)) for k in (0, 1, 5, 4, 7, 8)]
        mark_onsets(rows)
        for key, expected in (("first_breach", 1), ("first_majority", 2), ("sustained_majority_start", 4)):
            self.assertEqual([i for i, row in enumerate(rows) if row[key]], [expected])

    def test_failure_at_zero_and_no_persistent_majority(self):
        rows = [dict(p99_breaches=k, majority=int(k > 4)) for k in (8, 3)]
        mark_onsets(rows)
        self.assertEqual(rows[0]["first_majority"], 1)
        self.assertFalse(any(row["sustained_majority_start"] for row in rows))


class ConcentrationReportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logs = [group_log(f"{leg}-{size}-{profile}") for leg in LEGS for _, size, profile in profiles(leg)]

    def render(self, kind):
        output = StringIO()
        export(StringIO("".join(self.logs)), output, concentration=kind)
        return list(DictReader(StringIO(output.getvalue())))

    def reject(self, logs):
        output = StringIO()
        with self.assertRaises(RuntimeError):
            export(StringIO("".join(logs)), output, concentration="summary")
        self.assertEqual(output.getvalue(), "")

    def test_phases_reconcile_offered_counts_and_group_concentration(self):
        rows = self.render("phases")
        self.assertEqual(len(rows), 640)
        self.assertEqual(sum(int(r["all_offered"]) for r in rows), 704000)
        for r in rows:
            self.assertEqual(int(r["writer_group_offered"]), int(r["cycles"]) * CONCENTRATIONS[r["group_profile"]])

    def test_summary_separates_policies_and_does_not_invent_breaches(self):
        rows = self.render("summary")
        self.assertEqual(len(rows), 60)
        for row in rows:
            n = 8 if row["mode"] == "all" else 4
            self.assertEqual(int(row["windows"]), n)
            self.assertEqual(int(row["stress_offered"]), n * 1680)
            self.assertEqual(int(row["cancel_offered"]), n * 120)
            self.assertEqual(int(row["p99_breaches"]), 0)
            self.assertEqual(int(row["first_breach"]), 0)
            self.assertEqual(int(row["first_majority"]), 0)
            self.assertEqual(int(row["sustained_majority_start"]), 0)

    def test_missing_extra_permuted_or_legacy_series_produce_no_output(self):
        self.reject(self.logs[:-1])
        self.reject(self.logs + self.logs[:1])
        self.reject(self.logs[:2][::-1] + self.logs[2:])
        self.reject([group_log("1-4-spread")] + self.logs[1:])

    def test_reject_bad_counts_or_marker_in_final_series(self):
        for bad in (self.logs[-1].replace('"same": 40,', '"same": 41,', 1),
                    self.logs[-1].rstrip().rsplit("\n", 1)[0]):
            self.assertNotEqual(bad, self.logs[-1])
            self.reject(self.logs[:-1] + [bad])

    def test_no_mixed_or_unknown_export_options(self):
        for opts in (dict(compare_pools=True), dict(compare_groups=True)):
            with self.assertRaises(ValueError):
                export(StringIO(), StringIO(), concentration="phases", **opts)
        with self.assertRaises(ValueError):
            export(StringIO(), StringIO(), concentration="invalid")
