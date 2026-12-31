"""Independent checks for longer windows, reversed schedules and completion evidence."""
from csv import DictReader
from io import StringIO
from threading import Event
from time import monotonic
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from ci_rehearsals import run
from fast_rearm import Rearm
from readiness_proxy import router
from rearm_comparison import compare_csv
from service_objectives import export_csv, reports, schedule
from test_fast_rearm import armed, withdraw
from test_service_load import examples, render
from test_traffic_readiness import upstream


class HintTests(TestCase):
    def setUp(self):
        self.timer = Rearm(True, trace=True)

    def close(self):
        self.timer.observed(True, False, None, "probe_overlap", 10, 11, "overlap")

    def test_completion_during_probe_is_usable_only_once(self):
        self.timer.response(9, 10.5, 200)
        self.close()
        self.timer.response(10, 11.5, 200)
        self.assertEqual(self.timer.hints(), {"used": 1})
        self.assertEqual(self.timer.completed_at, 10.5)
        self.assertTrue(self.timer.wake.is_set())

    def test_unrelated_intervals_give_no_evidence(self):
        self.timer.response(8, 9.5, 200)
        self.close()
        self.timer.response(11.5, 12, 503)
        self.assertEqual(self.timer.hints(), {"absent": 1})
        self.assertFalse(self.timer.wake.is_set())

    def test_rejection_does_not_accelerate_or_guess_between_candidates(self):
        self.close()
        self.timer.response(9, 12, 503)
        self.assertEqual(self.timer.hints(), {"rejected": 1})
        self.timer.response(10, 12.5, 503)
        self.assertEqual(self.timer.hints(), {"ambiguous": 1})
        self.assertFalse(self.timer.wake.is_set())

    def test_one_response_spanning_two_closures_cannot_explain_both(self):
        self.close()
        self.timer.observed(False, False, 11, "probe_overlap", 12, 12.5, None)
        self.timer.observed(False, True, 11, None, 13, 13.5, None)
        self.timer.observed(True, False, None, "probe_mutation", 14, 15, "mutation")
        self.timer.response(9, 16, 503)
        self.assertEqual(self.timer.hints(), {"ambiguous": 2})

    def test_delayed_http_reply_after_first_good_probe_does_not_wake_or_replay(self):
        entered, release = Event(), Event()

        def respond(host):
            entered.set()
            release.wait(2)
            host.send_response(200)
            host.end_headers()
            host.wfile.write(b"{}")

        with upstream(str(uuid4()).upper(), reply=respond) as (host, posts):
            gate = armed(host.path)
            gate.rearm = self.timer
            with router(host, gate) as (edge, _), edge.send("deletions/cancel", body={}) as client:
                try:
                    self.assertTrue(entered.wait(1))
                    withdraw(gate)
                    now = monotonic()
                    self.assertFalse(gate.observe("a", now, now))
                finally:
                    release.set()
                with client.getresponse() as result:
                    self.assertEqual(result.status, 200)
                    result.read()
                self.assertEqual(posts, [b"{}"])
                self.assertEqual(self.timer.hints(), {"late": 1})
                self.assertFalse(self.timer.wake.is_set())
                self.assertFalse(gate.open)
                now = monotonic()
                self.assertTrue(gate.observe("a", now, now))
                self.assertEqual(self.timer.after_ms, [])

    def test_coverage_loss_invalidates_a_pending_hint(self):
        self.close()
        self.timer.observed(False, False, 11, "probe_overlap", 12, 12.5, "coverage")
        self.timer.response(10, 13, 200)
        self.assertEqual(self.timer.hints(), {"late": 1})
        self.assertFalse(self.timer.wake.is_set())

    def test_disabled_tracing_retains_no_intervals(self):
        timer = Rearm(True)
        timer.observed(True, False, None, "probe_mutation", 1, 2, "mutation")
        timer.response(1, 3, 200)
        self.assertTrue(timer.wake.is_set())
        self.assertEqual((timer.responses, timer.eligible), ([], []))


def series(leg):
    rows = examples()
    for row in rows:
        row.update(leg=leg, seconds=20)
        row["diagnostics"]["forwarded"] = 880
        row["rearm"].update(fast=leg in (2, 3), hints={})
        for phase, ops in row["phases"].items():
            for metrics in ops.values():
                metrics["ok"] *= 20
                metrics["offered"] *= 20
                if phase != "stress" and metrics["ok"] >= 100:
                    metrics["target"] = "met"
    return rows


def block(leg):
    rows = render(series(leg))
    return rows.replace("SERVICE_LOAD", "FAST_LOAD") if leg in (2, 3) else rows


class CrossoverTests(TestCase):
    def test_load_and_peak_sample_size(self):
        arrivals = list(schedule(20))
        self.assertEqual(len(arrivals), 4400)
        self.assertEqual(sum(phase == "peak" and op == "status" for _, phase, _, op in arrivals), 120)
        self.assertEqual(max(sum(op == "add" and cycle % 5 == i for _, _, cycle, op in arrivals)
                             for i in range(5)), 44)

    def test_reversed_pair_and_all_operation_rows(self):
        destination = StringIO()
        compare_csv("\n".join(map(block, (1, 2, 3, 4))), destination, crossed=True)
        rows = list(DictReader(StringIO(destination.getvalue())))
        self.assertEqual(len(rows), 16)
        self.assertEqual([r["schedule"] for r in rows[::4]], ["periodic", "fast", "fast", "periodic"])
        self.assertEqual([r["leg"] for r in rows[::4]], ["1", "2", "3", "4"])
        for row in rows:
            self.assertEqual((row["peak_status_offered"], row["peak_status_target"]), ("120", "met"))
            self.assertEqual((row["hint_late"], row["after_p95_ms"]), ("0", ""))
        by_operation = StringIO()
        export_csv(block(3), by_operation, fast=True, leg=3)
        self.assertEqual(len(list(DictReader(StringIO(by_operation.getvalue())))), 96)

    def test_reject_incomplete_repeated_and_reordered_legs_before_header(self):
        for order in ((1, 2), (1, 2, 3, 4, 4), (1, 3, 2, 4), (1, 2, 2, 4), (4, 3, 2, 1)):
            destination = StringIO()
            with self.subTest(order=order), self.assertRaises(RuntimeError):
                compare_csv("\n".join(map(block, order)), destination, crossed=True)
            self.assertEqual(destination.getvalue(), "")

    def test_legacy_and_crossed_reports_cannot_be_substituted(self):
        for leg in (True, 0, 5, 1.0, None):
            with self.subTest(leg=leg), self.assertRaises(RuntimeError):
                reports(block(1), True, leg=leg)
        for text in (render(examples()), block(1) + "\n" + block(2),
                     block(1).replace('"seconds": 20', '"seconds": 15')):
            with self.assertRaises(RuntimeError):
                reports(text, True, leg=1)

    def test_counters_reconcile_with_withdrawals_samples_and_replies(self):
        rows = series(1)
        row = rows[0]
        row["diagnostics"].update(ready=19, probes={"mutation": 1}, withdrawals={"probe_mutation": 1})
        timing = row["rearm"]
        timing.update(closure=dict(n=1, min=7, p50=7, p95=7, max=7), hints={"absent": 1})
        reports(render(rows), True, leg=1)
        for hints in ({}, {"late": True}, {"used": 1}, {"late": 2}, {"rejected": 1}, {"private": 1}):
            timing["hints"] = hints
            with self.subTest(hints=hints), self.assertRaises(RuntimeError):
                reports(render(rows), True, leg=1)
        timing.update(hints={"used": 1}, after=timing["closure"])
        reports(render(rows), True, leg=1)

    def test_unfinished_closure_does_not_fabricate_an_after_sample_or_allow_early_poll(self):
        rows = series(2)
        row = rows[0]
        row["diagnostics"].update(ready=19, probes={"overlap": 1}, withdrawals={"probe_overlap": 1})
        row["rearm"].update(closed_end=True, hints={"late": 1}, accelerated=1)
        with self.assertRaises(RuntimeError):
            reports(render(rows).replace("SERVICE_LOAD", "FAST_LOAD"), True, fast=True, leg=2)

    def test_invalid_load_options_rejected_before_starting_a_server(self):
        with patch("ci_rehearsals.subprocess.run") as execute:
            for args in (dict(leg=2, sustained=True), dict(leg=1, fast=True), dict(leg=True), dict(leg=5)):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    run(None, "selective-admission", **args)
            with self.assertRaises(ValueError):
                run(None, "migration", leg=2)
            execute.assert_not_called()
