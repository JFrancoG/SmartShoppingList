"""Independent workload, measurement and publication checks for the private comparison."""
from collections import Counter
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import patch

from service_load import request
from service_objectives import export_csv, reports, schedule, summarize


class ServiceTests(TestCase):
    def test_arrivals_and_pressure_are_fixed_per_phase(self):
        plan = list(schedule(15))
        self.assertEqual(len(plan), 3300)
        self.assertEqual(Counter(int(due) for due, *_ in plan),
                         {i: rate for i, rate in enumerate([20] * 15 + [60] * 15 + [120] * 15 + [20] * 15)})
        self.assertEqual(Counter(op for *_, op in plan),
                         dict(read=2310, add=165, replay=165, session=165, status=330, cancel=165))
        self.assertEqual(max(Counter(due for due, *_ in plan).values()), 4)
        self.assertTrue(all(x[0] <= y[0] for x, y in zip(plan, plan[1:])))

    def test_missed_arrival_never_becomes_a_late_write(self):
        with patch("service_load.monotonic", return_value=11):
            self.assertEqual(request(10, "add", 0, None, None, None), ("missed", None))

    def test_nearest_ranks_use_only_successes_and_include_a_slow_tail(self):
        samples = [("ok", i, 0) for i in range(100, 0, -1)]
        samples.extend([("refused", 1, 0), ("missed", None, 0)])
        self.assertEqual(summarize("normal", "read", samples),
                         dict(offered=102, ok=100, refused=1, missed=1, p50=50, p95=95, p99=99,
                              first_ms=1, target="miss"))

    def test_exact_budget_and_one_more_failure(self):
        ok = [("ok", 250, 0)] * 198
        refused = ("refused", 3, 0)
        self.assertEqual(summarize("peak", "session", ok + [refused] * 2)["target"], "met")
        self.assertEqual(summarize("peak", "session", ok + [refused] * 3)["target"], "miss")

    def test_latency_budget_depends_on_operation_and_tail(self):
        ok = [("ok", 300, 0)] * 100
        self.assertEqual(summarize("normal", "read", ok)["target"], "miss")
        self.assertEqual(summarize("normal", "add", ok)["target"], "met")
        ok[-2:] = [("ok", 1001, 0)] * 2
        self.assertEqual(summarize("normal", "add", ok)["target"], "miss")

    def test_recovery_measures_first_completion_from_load_drop(self):
        rows = [("ok", 40, 1980), ("ok", 2, 2000)]
        result = summarize("recovery", "cancel", rows)
        self.assertEqual((result["first_ms"], result["target"]), (2002, "miss"))
        self.assertEqual(summarize("normal", "cancel", rows)["target"], "small")

    def test_all_refusals_do_not_generate_latency_or_a_pass(self):
        rows = [("refused", 10, 0)] * 3
        self.assertIsNone(summarize("peak", "status", rows)["p99"])
        self.assertEqual(summarize("peak", "status", rows)["target"], "miss")
        self.assertEqual(summarize("stress", "status", rows)["target"], "observe")


def examples():
    # Literal one-second arrival counts and outcomes, independent of the scheduler.
    records = []
    for registry, mode in (("witness", "selective"), ("witness", "fair"),
                           ("receipts", "fair"), ("receipts", "selective")):
        phases = {}
        for phase, rate in (("normal", 1), ("peak", 3), ("stress", 6), ("recovery", 1)):
            phases[phase] = {}
            for op, count in dict(read=14, add=1, replay=1, session=1, status=2, cancel=1).items():
                phases[phase][op] = dict(offered=count * rate, ok=count * rate, refused=0, missed=0,
                                         first_ms=5, p50=5, p95=5, p99=5, reasons={},
                                         target="observe" if phase == "stress" else "small")
        stats = dict(proxy={}, server={}, withdrawals={}, probes={}, checks=20, ready=20, forwarded=44)
        timing = dict(fast=False, accelerated=0, probe_ms=85, closed_end=False, closure=None, after=None)
        records.append(dict(registry=registry, mode=mode, seconds=1, phases=phases, diagnostics=stats, rearm=timing))
    return records


def sustained_examples():
    rows = examples()
    for row in rows:
        row["seconds"] = 15
        row["diagnostics"]["forwarded"] *= 15
        for phase, ops in row["phases"].items():
            for metrics in ops.values():
                metrics["ok"] *= 15
                metrics["offered"] *= 15
                if phase != "stress" and metrics["ok"] >= 100:
                    metrics["target"] = "met"
    return rows


def render(records):
    return "\n".join("SERVICE_LOAD " + json.dumps(row) for row in records)


class ReportTests(TestCase):
    def test_short_comparison_cannot_replace_sustained_evidence(self):
        output = render(examples())
        self.assertEqual(len(reports(output)), 4)
        with self.assertRaises(RuntimeError):
            reports(output, sustained=True)

    def test_reject_partial_duplicate_or_reordered_windows(self):
        rows = examples()
        for bad in (rows[:-1], rows + rows[:1], rows[:2] + rows[:2], rows[::-1]):
            with self.assertRaises(RuntimeError):
                reports(render(bad))

    def test_export_only_complete_sustained_windows(self):
        rows = examples()
        destination = StringIO()
        with self.assertRaises(RuntimeError):
            export_csv(render(rows), destination)
        self.assertEqual(destination.getvalue(), "")
        rows = sustained_examples()
        metrics = rows[1]["phases"]["stress"]["status"]
        metrics.update(ok=177, refused=3, reasons={"server.timeout.local": 2, "proxy.full": 1})
        rows[1]["diagnostics"].update(forwarded=659, proxy={"status.full": 1}, server={"status.timeout.local": 2})
        export_csv(render(rows), destination)
        lines = destination.getvalue().splitlines()
        self.assertEqual(len(lines), 97)
        self.assertIn("witness,selective,normal,read,15,210,210,0,0,5,5,5,5,met,0,0,", lines)
        self.assertIn("witness,fair,stress,status,15,180,177,3,0,5,5,5,5,observe,1,2,"
                      "proxy.full=1|server.timeout.local=2", lines)
        self.assertIn("receipts,fair,stress,cancel,15,90,90,0,0,5,5,5,5,observe,0,0,", lines)

    def test_reject_ambiguous_measurements(self):
        bad = render(examples()).replace('"ok": 14', '"ok": 0, "ok": 14', 1)
        with self.assertRaises(RuntimeError):
            reports(bad)

    def test_reject_extra_fields_and_missing_operations(self):
        rows = examples()
        del rows[-1]["phases"]["recovery"]["add"]
        with self.assertRaises(RuntimeError):
            reports(render(rows))
        rows = examples()
        rows[0]["phases"]["peak"]["session"]["token"] = "forbidden"
        with self.assertRaises(RuntimeError):
            reports(render(rows))

    def test_reject_inconsistent_totals_latency_and_claimed_compliance(self):
        for changes in (dict(ok=True), dict(refused=1), dict(offered=2), dict(p50=9),
                        dict(p95=float("nan")), dict(first_ms=0), dict(target="met")):
            rows = examples()
            rows[1]["phases"]["normal"]["add"].update(changes)
            with self.assertRaises(RuntimeError):
                reports(render(rows))

    def test_reject_an_operation_without_any_success(self):
        rows = examples()
        rows[0]["diagnostics"]["forwarded"] = 22
        for phase, ops in rows[0]["phases"].items():
            record = ops["status"]
            record.update(ok=0, missed=record["offered"], p50=None, p95=None, p99=None, first_ms=None,
                          target="observe" if phase == "stress" else "miss")
        with self.assertRaises(RuntimeError):
            reports(render(rows))
