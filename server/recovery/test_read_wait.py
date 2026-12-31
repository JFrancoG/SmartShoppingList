"""Private read timing, PostgreSQL occupancy and evidence checks for #54-BQ."""
from csv import DictReader
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import MagicMock, patch

from ci_rehearsals import run
from load_generator import timings
from read_wait import ACTIVITY, ReadAttempt, activity, aggregate, checkout, duration, observe, observers, validate
from read_wait_report import export
from test_cancel_pressure import run_log

READ = dict(before=0.25, auth=0.25, page=0.75, after=0.25, server=1.5, outside=0.5)


def sample(n=20):
    return aggregate([READ] * n, [["sync", "idle"], ["transaction", "lock"], ["sync", "sync"],
                                  ["idle", "idle"], ["other", "other"]] * 200, [0.2] * 84)


def row():
    return dict(ok=20, client=timings([("ok", (1, 2, 2))] * 20), read_wait=sample())


class ReadTests(TestCase):
    def test_only_reserved_numbered_link_runs(self):
        with patch("ci_rehearsals.subprocess.run") as launch:
            for opts in ({}, dict(leg=1, link_ms=0, generator="shared"), dict(generator="reserved", leg=2),
                         dict(link_ms=10, generator="reserved")):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", read_wait=True, **opts)
            launch.assert_not_called()

    def test_disabled_sampler_does_not_need_a_cluster(self):
        with observers(None, (), 20, False) as launch:
            self.assertIsNone(launch)

    def test_measure_http_residual_per_success(self):
        with patch("load_generator.monotonic", side_effect=[1, 1, 1.125, 1.25]):
            attempt = ReadAttempt(1)
            attempt.begin()
            attempt.dispatch()
            response = MagicMock()
            response.getheader.return_value = "10000000,20000000,30000000,40000000"
            attempt.finish(response)
        self.assertEqual(attempt.read, dict(before=10, auth=20, page=30, after=40, server=100, outside=25))
        self.assertEqual(attempt.sample("ok"), (0, 125, 125))

    def test_reject_invalid_header_or_longer_server_time(self):
        for value in ("", "1,2", "1,2,3,4,5", "1,2,3,x", "1,2,3,500000000"):
            with patch("load_generator.monotonic", side_effect=[1, 1, 1, 1.25]):
                response = MagicMock()
                response.getheader.return_value = value
                attempt = ReadAttempt(1)
                attempt.begin()
                attempt.dispatch()
                with self.assertRaises(RuntimeError):
                    attempt.finish(response)

    def test_invalid_probe_durations(self):
        for value in ("", None, " 3", "0", "０", "1.5", "-1", "5000000001", "1,2"):
            with self.assertRaises(RuntimeError):
                duration(value)

    def test_checkout_requires_empty_204_and_timing(self):
        with patch("availability.LocalHTTP") as client:
            response = client.return_value.getresponse.return_value.__enter__.return_value
            response.status = 204
            response.read.return_value = b""
            response.getheader.return_value = "250000"
            self.assertEqual(checkout("private"), 0.25)
            client.return_value.request.assert_called_once_with(
                "GET", "/lab-checkout", headers={"X-SmartList-Contract": "0.6"})
            for code, body, header in ((200, b"", "250000"), (204, b"wrong", "2"), (204, b"", None)):
                response.status = code
                response.read.return_value = body
                response.getheader.return_value = header
                with self.assertRaises(RuntimeError):
                    checkout("private")

    def test_sampler_requires_two_known_application_sessions(self):
        db = MagicMock()
        db.execute.return_value = [("sync",), ("transaction",)]
        self.assertEqual(activity(db), ["sync", "transaction"])
        db.execute.assert_called_once_with(ACTIVITY)
        for pairs in ([], [("idle",)], [("idle",)] * 3, [("other",), (None,)]):
            db.execute.return_value = pairs
            with self.assertRaises(RuntimeError):
                activity(db)

    def test_sampler_skips_missed_ticks_and_discards_phase_straddlers(self):
        # The second observation crosses the boundary and the next tick is at 1.5 s.
        with patch("read_wait.monotonic", side_effect=[0, 0, 0.1, 0.1, 0.5, 1.1, 1.1, 1.5, 1.6]), \
                patch("read_wait.sleep") as wait:
            result = observe(0, ("peak", "stress"), 1, 0.5, iter((1, 2, 3)).__next__)
            self.assertEqual(result, {"peak": [1], "stress": [3]})
            self.assertEqual(wait.call_count, 3)

    def test_occupancy_separates_idle_transaction_waits_and_other(self):
        record = row()
        validate(record, 20)
        self.assertEqual(record["read_wait"]["activity"],
                         dict(n=1000, both_busy=600, both_sync=200, idle=600, transaction=200,
                              sync=600, lock=200, other=400))

    def test_reject_missing_or_impossible_session_samples(self):
        for change in (dict(n=True), dict(n=40), dict(idle=599), dict(both_busy=399),
                       dict(both_sync=301), dict(both_busy=1000), dict(pid=1), dict(transaction=-1)):
            data = row()
            data["read_wait"]["activity"].update(change)
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                validate(data, 20)

    def test_reject_unmatched_http_server_or_phase_totals(self):
        for key in ("page", "server", "outside"):
            data = row()
            data["read_wait"]["times"][key] = data["read_wait"]["times"]["before"]
            with self.assertRaises(RuntimeError):
                validate(data, 20)

    def test_reject_probe_and_read_gaps(self):
        for key in ("times", "checkout", "activity"):
            data = row()
            data["read_wait"][key] = {}
            with self.assertRaises(RuntimeError):
                validate(data, 20)
        for n in (1, 86):
            data = row()
            data["read_wait"]["checkout"]["n"] = n
            with self.assertRaises(RuntimeError):
                validate(data, 20)


def log(ms, leg):
    lines = run_log(ms, leg).splitlines()
    for i in range(4, 8):
        prefix, payload = lines[i].split(" ", 1)
        data = json.loads(payload)
        data["generator"] = "reserved"
        for ops in data["phases"].values():
            for record in ops.values():
                record["client"] = timings([("ok", (1, 2, 2))] * record["ok"])
            ops["read"]["read_wait"] = sample(ops["read"]["ok"])
        lines[i] = prefix + " " + json.dumps(data)
    return "\n".join(lines) + "\n"


class ReadEvidenceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logs = [log(ms, leg) for leg in range(1, 5) for ms in ((10, 0) if leg % 2 else (0, 10))]

    def reject(self, logs):
        out = StringIO()
        with self.assertRaises(RuntimeError):
            export(StringIO("".join(logs)), out)
        self.assertEqual(out.getvalue(), "")

    def test_complete_comparison(self):
        out = StringIO()
        export(StringIO("".join(self.logs)), out)
        rows = list(DictReader(StringIO(out.getvalue())))
        self.assertEqual(len(rows), 128)
        for ms in ("0", "10"):
            self.assertEqual(sum(int(r["ok"]) for r in rows if r["rtt_ms"] == ms), 49280)
        self.assertEqual(rows[0]["server_p95_ms"], "1.5")
        self.assertEqual(rows[0]["checkout_n"], "84")

    def test_reject_missing_reversed_or_duplicate_series(self):
        self.reject(self.logs[:-1])
        self.reject(self.logs[:2][::-1] + self.logs[2:])
        self.reject(self.logs + self.logs[:1])
        self.reject(self.logs[:-1] + self.logs[-2:-1])

    def test_reject_incomplete_last_marker(self):
        self.reject(self.logs[:-1] + [self.logs[-1].rstrip().rsplit("\n", 1)[0]])

    def test_reject_wrong_generator_missing_timings_or_extra_data(self):
        for original, replacement in (('"read_wait":', '"extra":'), ('"reserved"', '"shared"'),
                                      ('"both_busy":', '"pid": 1, "both_busy":')):
            self.reject(self.logs[:-1] + [self.logs[-1].replace(original, replacement, 1)])


class ReadControlTests(TestCase):
    def test_isolate_control_from_sustained_and_link_runs(self):
        with patch("ci_rehearsals.subprocess.run") as launch:
            for opts in (dict(leg=1), dict(sustained=True), dict(link_ms=0), dict(read_wait=True)):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", read_control=True, **opts)
            launch.assert_not_called()

    def test_two_matching_blockers_must_be_visible_in_both_observations(self):
        from read_control import blocked

        db = MagicMock()
        db.execute.return_value.fetchone.return_value = (2,)
        with patch("read_control.activity", return_value=["lock", "lock"]):
            blocked(db, 100, 2)
        self.assertEqual(db.execute.call_args.args[1], (100,))
        with patch("read_control.activity", return_value=["lock", "sync"]), \
                patch("read_control.monotonic", side_effect=[0, 0, 3]), self.assertRaises(RuntimeError):
            blocked(db, 100, 2)

    def test_control_requires_both_labs_in_order(self):
        from read_control import controls

        logs = [self.line(name) for name in ("witness", "receipts")]
        self.assertEqual(controls("\n".join(logs)), logs)
        for bad in (logs[:1], logs[::-1], logs * 2):
            with self.assertRaises(RuntimeError):
                controls("\n".join(bad))

    @staticmethod
    def line(registry, **changes):
        item = dict(registry=registry, one_ms=0.1, two_ms=250, page_min_ms=270, released_ms=0.2)
        return "READ_CONTROL " + json.dumps(item | changes)

    def test_control_rejects_bad_boundaries_and_extra_fields(self):
        from read_control import controls

        for changes in (dict(one_ms=True), dict(two_ms=199), dict(page_min_ms=199), dict(released_ms=200),
                        dict(one_ms=float("nan")), dict(query="extra")):
            with self.assertRaises(RuntimeError):
                controls(self.line("witness", **changes) + "\n" + self.line("receipts"))
