"""Client capacity, HTTP timing boundaries and paired evidence for #54-BP."""
from csv import DictReader
from io import StringIO
import json
from threading import Barrier, Event
from unittest import TestCase
from unittest.mock import MagicMock, patch

from ci_rehearsals import run
from generator_report import export, operation_rows
from http_deletions import SocketHTTP, read_response
from load_generator import Attempt, Expired, RESERVED, check_timings, executors, timings
from service_load import request
from service_objectives import TARGETS
from test_cancel_pressure import run_log
from test_host_latency import windows


class DispatchTests(TestCase):
    def test_control_and_default_share_eight_workers(self):
        for profile in (None, "shared"):
            with executors(profile) as pools:
                self.assertEqual(len(set(pools.values())), 1)
                self.assertEqual(set(pools), set(TARGETS))
                self.assertEqual(pools["read"]._max_workers, 8)

    def test_stalled_reads_cannot_fill_other_queues(self):
        ready, release = Barrier(9), Event()

        def hold():
            ready.wait(timeout=3)
            release.wait(timeout=5)

        with executors("reserved") as pools:
            self.assertEqual(set(pools), set(TARGETS))
            self.assertEqual(len(set(pools.values())), 6)
            self.assertEqual(sum(RESERVED.values()), 24)
            busy = [pools["read"].submit(hold) for _ in range(8)]
            try:
                ready.wait(timeout=3)
                waiting = pools["read"].submit(int, 1)
                for op in set(TARGETS) - {"read"}:
                    self.assertEqual(pools[op].submit(str, op).result(timeout=2), op)
                self.assertFalse(waiting.done())
            finally:
                release.set()
            for future in busy:
                future.result()

    def test_only_numbered_link_runs_allow_a_generator(self):
        with patch("ci_rehearsals.subprocess.run") as launch:
            for opts in (dict(leg=1), dict(link_ms=10), dict(leg=1, link_ms=10, prepared_cancel=True)):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", generator="reserved", **opts)
            with self.assertRaises(ValueError):
                run(".", "selective-admission", leg=2, link_ms=10, generator="unlimited")
            launch.assert_not_called()

    def test_expired_on_dequeue_never_calls_shopping_client(self):
        home = MagicMock()
        with patch("load_generator.monotonic", side_effect=[10.125, 11]):
            attempt = Attempt(10)
            self.assertEqual(request(10, "add", 0, home, None, None, timing=attempt), ("missed", None))
        home.call.assert_not_called()
        self.assertEqual(attempt.sample("missed"), 1000)

    def test_expired_during_preparation_never_sends_http(self):
        with patch("load_generator.monotonic", side_effect=[1, 1.5, 2]), patch("http_deletions.LocalHTTP") as client:
            attempt = Attempt(1)
            attempt.begin()
            with self.assertRaises(Expired), SocketHTTP("private").send("session", timing=attempt):
                self.fail("expired request dispatched")
            client.return_value.request.assert_not_called()
            self.assertEqual(attempt.sample("missed"), 1000)

    def test_wait_includes_scheduler_queue_and_preparation_but_http_stops_before_decoding(self):
        with patch("load_generator.monotonic", side_effect=[2.125, 2.375, 2.5, 2.75]), \
                patch("http_deletions.LocalHTTP") as client:
            attempt = Attempt(2)
            attempt.begin()
            response = client.return_value.getresponse.return_value.__enter__.return_value
            response.getheader.return_value = "application/json"

            def body():
                self.assertIsNone(attempt.received)
                return b"{}"

            response.read.side_effect = body
            with SocketHTTP("private").send("session", timing=attempt) as connection:
                self.assertEqual(attempt.sent, 2.5)
                with patch("http_deletions.json.loads", side_effect=lambda _: self.assertEqual(attempt.received, 2.75)):
                    read_response(connection, timing=attempt)
            self.assertEqual(attempt.sample("ok"), (250, 500, 250))
            with self.assertRaises(RuntimeError):
                attempt.sample("missed")


def mixed():
    data = timings([("ok", (1, 2, 3)), ("refused", (3, 5, 7)), ("missed", 1001)])
    return dict(ok=1, refused=1, missed=1, client=data, p50=6, p95=6, p99=6)


class TimingTests(TestCase):
    def test_distributions_exclude_other_outcomes(self):
        row = mixed()
        check_timings(row)
        self.assertEqual(row["client"]["ok"]["total"]["p95"], 5)
        self.assertEqual(row["client"]["refused"]["http"]["p95"], 7)
        self.assertEqual(row["client"]["expired"]["p95"], 1001)

    def test_total_uses_paired_samples_instead_of_adding_percentiles(self):
        data = timings([("ok", (0, i, 101 - i)) for i in range(1, 101)])
        self.assertEqual(data["ok"]["total"]["p95"], 101)
        self.assertEqual(data["ok"]["wait"]["p95"], 95)
        self.assertEqual(data["ok"]["http"]["p95"], 95)
        self.assertIsNone(data["expired"])
        self.assertIsNone(data["refused"])

    def test_reject_unsafe_fields_impossible_ranks_counts_and_durations(self):
        for change in (dict(n=True), dict(n=2), dict(token="extra"), dict(p95=float("nan")), dict(max=6),
                       dict(sum=float("inf")), dict(sum=10), dict(min=-1)):
            row = mixed()
            row["client"]["ok"]["http"].update(change)
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                check_timings(row)

    def test_reject_early_discard_late_send_queue_overflow_and_inconsistent_totals(self):
        for sample in ((0, 1000, 1), (10, 5, 2), (0, 5, 0), (0, 5, 5)):
            row = mixed()
            row["client"]["ok"] = timings([("ok", sample)])["ok"]
            with self.subTest(sample=sample), self.assertRaises(RuntimeError):
                check_timings(row)
        row = mixed()
        row["client"]["expired"] = timings([("missed", 999)])["expired"]
        with self.assertRaises(RuntimeError):
            check_timings(row)
        row = mixed()
        row["client"]["ok"]["total"] = timings([("ok", (0, 2, 4))])["ok"]["total"]
        with self.assertRaises(RuntimeError):
            check_timings(row)

    def test_reject_impossible_extremes_even_if_the_sums_match(self):
        samples = timings([("ok", (0, 3, 5)), ("ok", (0, 4, 6))])
        samples["ok"]["total"] = timings([("ok", (0, 2, 5)), ("ok", (0, 5, 6))])["ok"]["total"]
        with self.assertRaises(RuntimeError):
            check_timings(dict(ok=2, missed=0, refused=0, client=samples, p50=9, p95=12, p99=12))

    def test_no_http_when_every_arrival_expired(self):
        row = dict(ok=0, refused=0, missed=1, client=timings([("missed", 1100)]))
        check_timings(row)
        row["client"]["refused"] = mixed()["client"]["refused"]
        with self.assertRaises(RuntimeError):
            check_timings(row)


def log(leg, generator):
    lines = run_log(10, leg).splitlines()
    for i in range(4, 8):
        prefix, payload = lines[i].split(" ", 1)
        data = json.loads(payload)
        data["generator"] = generator
        for ops in data["phases"].values():
            for row in ops.values():
                row["client"] = timings([("ok", (1, 2, 2))] * row["ok"])
        lines[i] = prefix + " " + json.dumps(data)
    return "\n".join(lines) + "\n"


class GeneratorEvidenceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logs = [log(leg, profile) for leg in range(1, 5)
                    for profile in (("reserved", "shared") if leg in (1, 4) else ("shared", "reserved"))]

    def reject(self, logs, delay=10):
        destination = StringIO()
        with self.assertRaises(RuntimeError):
            export(StringIO("".join(logs)), destination, link_ms=delay)
        self.assertEqual(destination.getvalue(), "")

    def test_complete_comparison(self):
        for detailed, count in ((False, 32), (True, 768)):
            out = StringIO()
            export(StringIO("".join(self.logs)), out, link_ms=10, operations=detailed)
            rows = list(DictReader(StringIO(out.getvalue())))
            self.assertEqual(len(rows), count)
            for generator in ("shared", "reserved"):
                self.assertEqual(sum(int(r["sent"]) for r in rows if r["generator"] == generator), 70400)
            if detailed:
                self.assertEqual(rows[0]["ok_http_p95_ms"], "2")
                self.assertEqual(rows[0]["refused_http_p95_ms"], "")
                self.assertEqual(rows[0]["expired_p95_ms"], "")

    def test_reconcile_expirations_and_both_refusal_layers_without_mixing_times(self):
        lines = self.logs[0].splitlines()
        prefix, payload = lines[5].split(" ", 1)
        fifo = json.loads(payload)
        samples = [("missed", 1110)] * 68 + [("ok", (1, 2, 2))] * 19 + [("refused", (3, 5, 6))] * 33
        fifo["phases"]["stress"]["cancel"].update(ok=19, missed=68, refused=33, client=timings(samples),
                                                  reasons={"proxy.full": 31, "server.queue.local": 2})
        fifo["diagnostics"].update(proxy={"cancel.full": 31}, server={"cancel.queue.local": 2}, forwarded=781)
        lines[5] = prefix + " " + json.dumps(fifo)
        out = StringIO()
        export(StringIO("\n".join(lines) + "\n" + "".join(self.logs[1:])), out, link_ms=10, operations=True)
        row = next(r for r in DictReader(StringIO(out.getvalue())) if r["mode"] == "fair"
                   and r["phase"] == "stress" and r["operation"] == "cancel")
        self.assertEqual([row[k] for k in ("offered", "sent", "missed", "proxy_503", "vapor_503", "ok")],
                         ["120", "52", "68", "31", "2", "19"])
        self.assertEqual([row[k] for k in ("expired_p95_ms", "refused_http_p95_ms", "ok_total_p95_ms")],
                         ["1110", "6", "4"])

    def test_reject_incomplete_runs_extra_runs_and_missing_final_check(self):
        self.reject(self.logs[:-1])
        self.reject(self.logs + self.logs[:1])
        self.reject(self.logs[:-1] + [self.logs[-1].rstrip().rsplit("\n", 1)[0]])

    def test_reject_reversed_repeated_or_mismatched_profiles(self):
        self.reject(self.logs[:2][::-1] + self.logs[2:])
        self.reject(self.logs[:1] + self.logs[:1] + self.logs[2:])
        self.reject(self.logs, delay=0)
        self.reject([run_log(10, 1)] + self.logs[1:])

    def test_no_partial_output_on_invalid_final_timing(self):
        bad = self.logs[-1].replace('"client":', '"extra":', 1)
        self.reject(self.logs[:-1] + [bad])

    def test_recovery_classification_uses_unrounded_clock(self):
        data = windows(10, leg=1)[0]
        for ops in data["phases"].values():
            for row in ops.values():
                row["client"] = timings([])
        for first, expected in ((None, 0), (2000, 1), (2000.0001, 0)):
            data["phases"]["recovery"]["session"]["first_ms"] = first
            row = next(r for r in operation_rows(data) if r["phase"] == "recovery" and r["operation"] == "session")
            self.assertEqual(row["within_2s"], expected)
