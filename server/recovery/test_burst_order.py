"""Stress-only read permutations and measured server entries for #54-BU."""
from collections import Counter
import csv
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import MagicMock, patch

import burst_order as burst
from burst_report import profiles
from ci_rehearsals import run
import group_load
from read_wait_report import export
from service_objectives import schedule
from test_group_load import OPTIONS, group_log

BASE = OPTIONS | dict(group_profile="writer-12", burst="original")


def events(profile, order, count=1):
    mapped = burst.permutation(profile, order)
    for cycle in range(count):
        positions = iter(mapped)
        for t, op in enumerate(["read", "add"] + ["read"] * 6 + ["replay"] + ["read"] * 7, 1):
            index = group_load.destination(profile, cycle, next(positions)) if op == "read" else cycle % 5
            yield cycle, op, index, "ok", t


def burst_log(leg, profile, order):
    lines = group_log(f"{leg}-4-{profile}").splitlines()
    info = burst.summarize(order, events(profile, order, 120))
    for i in range(4, 8):
        prefix, payload = lines[i].split(" ", 1)
        lines[i] = prefix + " " + json.dumps(json.loads(payload) | dict(arrivals=info))
    return "\n".join(lines) + "\n"


class BurstTests(TestCase):
    def test_schedule_keeps_add_retry_and_account_bursts(self):
        cycles = [(off, op) for off, phase, cycle, op in schedule(20) if phase == "stress" and cycle == 80]
        self.assertEqual(len(set(off for off, op in cycles)), 5)
        self.assertEqual([op for off, op in cycles[:16]], [x[1] for x in events("writer-11", "first")])
        self.assertEqual([op for off, op in cycles[16:]], ["session", "status", "status", "cancel"])
        reads = [off for off, op in cycles if op == "read"]
        self.assertEqual([tuple(i for i, t in enumerate(reads, 1) if t == due)
                          for due in sorted(set(reads))], list(burst.BURSTS))

    def test_distinct_orders_preserve_each_group_within_each_cycle(self):
        for n in (11, 12, 13):
            profile = f"writer-{n}"
            for cycle in range(5):
                patterns = set()
                for order in burst.ORDERS:
                    mapping = burst.permutation(profile, order)
                    self.assertEqual(sorted(mapping), list(range(1, 15)))
                    pattern = tuple(group_load.destination(profile, cycle, i) for i in mapping)
                    if order == "original":
                        original = pattern
                        self.assertEqual(mapping, tuple(range(1, 15)))
                    self.assertEqual(Counter(pattern), Counter(original))
                    self.assertEqual(pattern.count(cycle), n)
                    patterns.add(pattern)
                    if order == "reverse":
                        for block in burst.BURSTS:
                            self.assertEqual([pattern[i-1] for i in block], [original[i-1] for i in reversed(block)])
                    elif order != "original":
                        block = burst.BURSTS[burst.ORDERS.index(order) - 2]
                        self.assertTrue(all(i in block for i, v in enumerate(pattern, 1) if v != cycle))
                self.assertEqual(len(patterns), len(burst.ORDERS))

    def test_misrouted_cycle_cannot_pass_as_a_different_order(self):
        assigned = [(c, i, r) for c, op, i, r, _ in events("writer-13", "reverse") if op == "read"]
        with self.assertRaises(RuntimeError):
            group_load.summarize("writer-13", assigned)
        summary = group_load.summarize("writer-13", assigned, ordinals=burst.permutation("writer-13", "reverse"))
        self.assertEqual(summary["same"], 13)

    def test_only_supported_levels_delay_pool_and_legs(self):
        with patch("ci_rehearsals.subprocess.run") as launch:
            for delta in (dict(burst="other"), dict(leg=3), dict(pool_size=2), dict(pool_size=None), dict(link_ms=0),
                          dict(group_profile="spread"), dict(group_profile="writer-10"), dict(group_profile="writer-14")):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", **(BASE | delta))
            launch.assert_not_called()

    def test_no_inheritance_and_no_unrequested_burst_label(self):
        with patch.dict("os.environ", SL_BURST_ORDER="second"), patch("ci_rehearsals.subprocess.run") as launch:
            launch.return_value.stdout = group_log("1-4-writer-12")
            with patch("builtins.print"):
                run(".", "selective-admission", **(BASE | dict(burst=None)))
            self.assertNotIn("SL_BURST_ORDER", launch.call_args.kwargs["env"])
            launch.return_value.stdout = burst_log(1, "writer-12", "original")
            with patch("builtins.print"):
                run(".", "selective-admission", **BASE)
            self.assertEqual(launch.call_args.kwargs["env"]["SL_BURST_ORDER"], "original")
            with patch("builtins.print"), self.assertRaises(RuntimeError):
                run(".", "selective-admission", **(BASE | dict(burst=None)))

    def test_missing_ambiguous_or_malformed_arrival(self):
        response = MagicMock()
        for value in ("", "0", "1.5", "-1", "3,4", "８", str(2**64)):
            response.getheader.return_value = value
            with self.assertRaises(RuntimeError):
                burst.arrival(response)
        response.getheader.return_value = str(2**63)
        self.assertEqual(burst.arrival(response), 2**63)

    def test_actual_entry_order_and_drops_do_not_follow_submission_order(self):
        samples = list(events("writer-13", "first"))
        samples[0] = (*samples[0][:4], 20)
        samples[3] = (*samples[3][:3], "missed", None)
        data = burst.summarize("first", samples)
        self.assertEqual(data["bursts"][0], dict(offered=3, other=1, ok=2, other_ok=1, seen=1, first_other=0,
                                                comparable=1, reordered=1, before_add=0, before_replay=1))
        self.assertNotIn("arrival", json.dumps(data))

    def test_reject_partial_or_tied_server_times(self):
        samples = list(events("writer-12", "reverse"))
        for index, result, stamp in ((0, "ok", 2), (0, "ok", None), (0, "missed", 1), (1, "missed", None)):
            changed = samples.copy()
            changed[index] = (*samples[index][:3], result, stamp)
            with self.assertRaises(RuntimeError):
                burst.summarize("reverse", changed)
        with self.assertRaises(RuntimeError):
            burst.summarize("reverse", samples[1:])

    def test_impossible_read_or_arrival_counts_rejected(self):
        payload = json.loads(burst_log(1, "writer-12", "original").splitlines()[4].split(" ", 1)[1])
        ops = payload["phases"]["stress"]
        for key, bad in (("other", 1), ("before_add", 361), ("comparable", 119), ("seen", 121), ("ok", 358),
                         ("first_other", 1), ("reordered", True), ("reordered", 121), ("raw_ns", 1)):
            data = burst.summarize("original", events("writer-12", "original", 120))
            data["bursts"][0][key] = bad
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                burst.validate(data, "writer-12", "original", ops)


class BurstReportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logs = [burst_log(leg, profile, order) for leg in (1, 2) for _, _, profile, order in profiles(leg)]

    def render(self, kind):
        output = StringIO()
        export(StringIO("".join(self.logs)), output, bursts=kind)
        return list(csv.DictReader(StringIO(output.getvalue())))

    def reject(self, logs):
        out = StringIO()
        with self.assertRaises(RuntimeError):
            export(StringIO("".join(logs)), out, bursts="arrivals")
        self.assertEqual(out.getvalue(), "")

    def test_two_reversed_rounds_cover_all_cases(self):
        self.assertEqual(profiles(1), profiles(2)[::-1])
        self.assertEqual(Counter(profiles(1)), Counter(
            (10, 4, f"writer-{n}", order) for n in (11, 12, 13) for order in burst.ORDERS))

    def test_complete_phases_and_bursts(self):
        rows = self.render("phases")
        self.assertEqual(len(rows), 576)
        self.assertEqual(sum(int(r["all_offered"]) for r in rows), 633600)
        arrivals = self.render("arrivals")
        self.assertEqual(len(arrivals), 576)
        self.assertEqual(sum(int(r["offered"]) for r in arrivals), 144 * 1680)
        self.assertTrue(all(int(r["reordered"]) == 0 for r in arrivals))
        self.assertEqual(sum(int(r["before_add"]) for r in arrivals), 144 * 120)
        self.assertEqual(sum(int(r["before_replay"]) for r in arrivals), 144 * 120 * 7)

    def test_summary_separates_levels_orders_and_policies(self):
        rows = self.render("summary")
        self.assertEqual(len(rows), 54)
        for r in rows:
            self.assertEqual(int(r["windows"]), 8 if r["mode"] == "all" else 4)
            self.assertEqual(int(r["stress_writer_offered"]), int(r["writer_reads"]) * int(r["windows"]) * 120)
            self.assertEqual(r["stress_writer_ok"], r["stress_writer_offered"])
            self.assertEqual(int(r["cancel_offered"]), int(r["windows"]) * 120)

    def test_never_mix_missing_duplicate_wrong_order_or_legacy_runs(self):
        self.reject(self.logs[:-1])
        self.reject(self.logs[:2][::-1] + self.logs[2:])
        self.reject([self.logs[0]] + self.logs)
        self.reject([group_log("1-4-writer-12")] + self.logs[1:])
        self.reject(self.logs[:-1] + [self.logs[-1].replace('"order": "original"', '"order": "reverse"', 1)])
        self.reject(self.logs[:-1] + [self.logs[-1].rstrip().rsplit("\n", 1)[0]])

    def test_modes_are_exclusive(self):
        for opts in (dict(compare_groups=True), dict(compare_pools=True), dict(concentration="phases")):
            with self.assertRaises(ValueError):
                export(StringIO(), StringIO(), bursts="phases", **opts)
