"""Completion is a wakeup, never a proof that a deletion can be served."""
from concurrent.futures import ThreadPoolExecutor
from csv import DictReader
from io import StringIO
from threading import Event
from time import monotonic, sleep
from unittest import TestCase
from uuid import uuid4

from fast_rearm import Rearm
from readiness_proxy import router
from rearm_comparison import compare_csv, summary
from selective_admission import SelectiveRoute
from service_objectives import reports
from test_service_diagnostics import sample
from test_service_load import examples, render, sustained_examples
from test_traffic_readiness import upstream


def armed(path=None, *, fast=True):
    gate = SelectiveRoute(path)
    now = monotonic()
    gate.observe("original", now, now)
    gate.observe("original", now, now)
    gate.start_window()
    gate.rearm = Rearm(fast)
    return gate


def withdraw(gate, cause="mutation", start=None):
    with gate.lock:
        gate.probe_reason = cause
        now = monotonic()
        gate.observe(None, start if start is not None else now, now)


class SupervisorTests(TestCase):
    def test_completion_and_one_fresh_observation_both_keep_traffic_closed(self):
        with upstream(str(uuid4()).upper()) as (host, _):
            gate = armed(host.path)
            timer = gate.rearm
            withdraw(gate)
            self.assertFalse(timer.wake.is_set())
            timer.completed(monotonic())
            self.assertFalse(gate.admit("cancel"))
            timer.step(gate)
            self.assertFalse(gate.admit("submit"))
            self.assertTrue(timer.wake.is_set())
            timer.step(gate)
            self.assertTrue(gate.admit("status"))
            self.assertFalse(timer.wake.is_set())
            self.assertEqual((gate.successes, timer.accelerated), (2, 2))

    def test_real_completion_wakes_sleeping_supervisor_without_replaying(self):
        started, release = Event(), Event()

        def respond(host):
            started.set()
            release.wait(2)
            host.send_response(200)
            host.send_header("Content-Type", "application/json")
            host.end_headers()
            host.wfile.write(b"{}")

        server = upstream(str(uuid4()).upper(), reply=respond)
        with server as (host, posts), router(host, armed(host.path)) as (edge, gate):
            stop = Event()
            with ThreadPoolExecutor(1) as pool, edge.send("deletions/cancel", body={}) as client:
                self.assertTrue(started.wait(1))
                withdraw(gate)
                # No scheduled check can run during this test. Only completion can wake it.
                worker = pool.submit(gate.rearm.supervise, gate, stop, 10)
                try:
                    release.set()
                    with client.getresponse() as response:
                        self.assertEqual(response.status, 200)
                        response.read()
                    deadline = monotonic() + 1
                    while not gate.open and monotonic() < deadline:
                        sleep(0.005)
                    self.assertTrue(gate.admit("session"))
                    self.assertEqual(gate.rearm.accelerated, 2)
                    self.assertEqual(posts, [b"{}"])
                finally:
                    stop.set()
                    gate.rearm.wake.set()
                    worker.result(timeout=1)

    def test_lost_response_never_requests_an_early_retry(self):
        with upstream(str(uuid4()).upper()) as (host, posts), router(host, armed(host.path)) as (edge, gate):
            edge.request("deletions/cancel", body={}, expected=503)
            self.assertTrue(gate.lost_reply)
            self.assertFalse(gate.rearm.wake.is_set())
            self.assertFalse(gate.open)
            self.assertEqual(posts, [b"{}"])

    def test_periodic_mode_measures_without_accelerating(self):
        gate = armed(fast=False)
        gate.probe_reason = "mutation"
        gate.observe(None, 1, 1.125)
        gate.rearm.completed(1.25)
        self.assertFalse(gate.rearm.wake.is_set())
        self.assertFalse(gate.observe("a", 1.325, 1.375))
        self.assertTrue(gate.observe("a", 1.45, 1.5))
        self.assertEqual(gate.rearm.closed_ms, [375])
        self.assertEqual(gate.rearm.after_ms, [250])

    def test_overlap_before_failed_probe_returns_preserves_completion_time(self):
        gate = armed()
        gate.rearm.completed(1.125)
        gate.probe_reason = "overlap"
        gate.observe(None, 1, 1.25)
        self.assertTrue(gate.rearm.wake.is_set())
        gate.observe("a", 1.3, 1.375)
        gate.observe("a", 1.4, 1.5)
        self.assertEqual(gate.rearm.closed_ms, [250])
        self.assertEqual(gate.rearm.after_ms, [375])

    def test_old_completion_does_not_trigger_a_later_withdrawal(self):
        gate = armed()
        gate.rearm.completed(1)
        withdraw(gate, "overlap", start=2)
        self.assertFalse(gate.rearm.wake.is_set())

    def test_other_failures_and_late_hints_cannot_accelerate(self):
        for reason in ("pending", "coverage", "transport", "changed", "unknown"):
            gate = armed()
            withdraw(gate, reason)
            gate.rearm.completed(monotonic())
            with self.subTest(reason=reason):
                self.assertFalse(gate.rearm.wake.is_set())
                self.assertFalse(gate.admit("session"))

    def test_long_mutation_survives_repeated_busy_samples_but_not_coverage_loss(self):
        for reason, wakes in (("mutation", True), ("coverage", False)):
            gate = armed()
            withdraw(gate)
            withdraw(gate, reason)
            gate.rearm.completed(monotonic())
            with self.subTest(reason=reason):
                self.assertEqual(gate.rearm.wake.is_set(), wakes)
                self.assertFalse(gate.open)

    def test_failed_first_probe_stops_acceleration(self):
        with upstream(None, status=503) as (host, _):
            gate = armed(host.path)
            withdraw(gate)
            gate.rearm.completed(monotonic())
            gate.rearm.step(gate)
            gate.rearm.completed(monotonic())
            self.assertFalse(gate.rearm.wake.is_set())
            self.assertEqual(gate.rearm.accelerated, 1)
            self.assertFalse(gate.admit("submit"))

    def test_epoch_replacement_between_probes_requires_another_success(self):
        with upstream(str(uuid4()).upper()) as (host, _), upstream(str(uuid4()).upper()) as (new, _):
            gate = armed(host.path)
            withdraw(gate)
            gate.rearm.completed(monotonic())
            gate.rearm.step(gate)
            gate.path = new.path
            gate.rearm.step(gate)
            self.assertFalse(gate.open)
            self.assertFalse(gate.rearm.wake.is_set())
            self.assertTrue(gate.poll())

    def test_explicit_withdrawal_discards_a_probe_in_flight(self):
        entered, release = Event(), Event()

        class Paused(SelectiveRoute):
            def sample(self):
                epoch = super().sample()
                entered.set()
                release.wait(2)
                return epoch

        with upstream(str(uuid4()).upper()) as (host, _), ThreadPoolExecutor(1) as pool:
            gate = Paused(host.path)
            gate.observe("a", 1, 1)
            gate.observe("a", 1, 1)
            gate.rearm = Rearm(True)
            gate.probe_reason = "mutation"
            gate.observe(None, 1, 1.1)
            gate.rearm.completed(1.2)
            pending = pool.submit(gate.rearm.step, gate)
            try:
                self.assertTrue(entered.wait(1))
                gate.withdraw()
            finally:
                release.set()
            pending.result(timeout=1)
            self.assertIsNone(gate.epoch)
            self.assertFalse(gate.rearm.wake.is_set())
            self.assertFalse(gate.poll())
            self.assertTrue(gate.poll())


class ReportTests(TestCase):
    def test_missing_schedule_or_short_samples_cannot_publish(self):
        short = render(examples())
        for data in ("", short, short + "\n" + short.replace("SERVICE_LOAD", "FAST_LOAD")):
            destination = StringIO()
            with self.assertRaises(RuntimeError):
                compare_csv(data, destination)
            self.assertEqual(destination.getvalue(), "")

    def test_export_pairs_schedules_and_rejects_an_incomplete_second_series(self):
        periodic = render(sustained_examples())
        rows = sustained_examples()
        for row in rows:
            row["rearm"]["fast"] = True
        rows[1]["diagnostics"].update(ready=19, probes={"overlap": 1}, withdrawals={"probe_overlap": 1})
        rows[1]["rearm"].update(accelerated=2, closure=dict(n=1, min=7, p50=7, p95=7, max=7),
                                after=dict(n=1, min=9, p50=9, p95=9, max=9))
        fast = render(rows).replace("SERVICE_LOAD", "FAST_LOAD")
        destination = StringIO()
        with self.assertRaises(RuntimeError):
            compare_csv(periodic + "\n" + fast.rsplit("\n", 1)[0], destination)
        self.assertEqual(destination.getvalue(), "")
        compare_csv(periodic + "\n" + fast, destination)
        exported = list(DictReader(StringIO(destination.getvalue())))
        self.assertEqual(len(exported), 8)
        pair = [r for r in exported if r["registry"] == "witness" and r["mode"] == "fair"]
        self.assertEqual([(r["schedule"], r["accelerated"], r["closure_p95_ms"], r["after_p95_ms"]) for r in pair],
                         [("periodic", "0", "", ""), ("fast", "2", "7", "9")])

    def test_reject_relabelled_schedule_and_fabricated_measurements(self):
        with self.assertRaises(RuntimeError):
            reports(render(sample()).replace("SERVICE_LOAD", "FAST_LOAD"), fast=True)
        for change in (dict(closure=None), dict(accelerated=1), dict(accelerated=True), dict(closed_end=True),
                       dict(probe_ms=0), dict(probe_ms=float("inf")), dict(epoch="secret"), dict(after={})):
            records = sample()
            records[1]["rearm"].update(change)
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                reports(render(records))

    def test_empty_and_unfinished_closures_have_no_fake_percentiles(self):
        records = sample()
        records[1]["rearm"].update(closure=None, closed_end=True)
        reports(render(records))
        for record in records:
            row = summary(record)
            self.assertEqual((row["after_n"], row["closure_n"], row["closure_p95_ms"]), (0, 0, ""))
        self.assertEqual(summary(records[1])["sql_min"], 57)

    def test_cost_counts_completed_sql_paths_without_charging_busy_or_unknown_probes(self):
        record = examples()[0]
        record["diagnostics"].update(ready=2, checks=9, probes={
            "mutation": 2, "overlap": 1, "changed": 1, "coverage": 1, "pending": 1, "transport": 1})
        self.assertEqual(summary(record)["sql_min"], 15)

    def test_at_most_two_early_probes_per_eligible_episode(self):
        records = sample()
        for row in records:
            row["rearm"]["fast"] = True
        stats = records[1]["rearm"]
        stats.update(after=stats["closure"], accelerated=2)
        self.assertEqual(len(reports(render(records).replace("SERVICE_LOAD", "FAST_LOAD"), fast=True)), 4)
        stats["accelerated"] = 3
        with self.assertRaises(RuntimeError):
            reports(render(records).replace("SERVICE_LOAD", "FAST_LOAD"), fast=True)
