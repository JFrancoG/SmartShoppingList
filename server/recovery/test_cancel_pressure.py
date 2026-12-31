"""Both crossed profiles and separate cancellation proofs must be complete before export."""
from csv import DictReader
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import patch

from cancel_pressure import export, sustained
from ci_rehearsals import EVIDENCE, run
from service_objectives import prepared_controls
from test_fair_admission import fair_row
from test_host_latency import block, windows
from test_mixed_load import row


def probes(ms):
    rows = []
    for registry, modes in (("witness", ("selective", "fair")), ("receipts", ("fair", "selective"))):
        for mode in modes:
            fifo = mode == "fair"
            for pressure in ("occupied", "queued"):
                rows.append(dict(registry=registry, mode=mode, pressure=pressure, rtt_ms=ms,
                                 first_http=200 if fifo else 503, first_ms=40 if fifo else 6,
                                 retry_after_ms=None if fifo else 1010, cancelled_ms=40 if fifo else 1040,
                                 replay="cancelled", stale_http=409, sessions=2))
    return rows


def render(rows):
    return "\n".join("PREPARED_CANCEL " + json.dumps(item) for item in rows)


def run_log(ms, leg=None):
    lines = []
    for name in ("witness", "receipts"):
        sample = row(name, "selective") | dict(clients_ok=[6, 5, 5, 4], local_503=10, queue_ms=1010,
                                               proxy_503=50, vapor_503=10)
        sample["diagnostics"] = dict(
            proxy={"session.probe_mutation": 14, "status.probe_mutation": 30, "cancel.probe_mutation": 6},
            server={"cancel.queue.local": 10}, decisions={"local": 10}, probes={"mutation": 2},
            withdrawals={"probe_mutation": 1}, closed_end=False, closed_ms=110, longest_ms=110)
        lines.append("SELECTIVE_ADMISSION " + json.dumps(sample))
    lines.extend("FAIR_ADMISSION " + json.dumps(fair_row(name)) for name in ("witness", "receipts"))
    if leg is None:
        lines.extend((block(windows(ms)), block(windows(ms), True), render(probes(ms))))
    else:
        lines.append(block(windows(ms, leg=leg), leg in (2, 3)))
    lines.extend(EVIDENCE["selective-admission"])
    return "\n".join(lines) + "\n"


class PressureTests(TestCase):
    def reject(self, logs, *, prepared=False):
        result = StringIO()
        with self.assertRaises(RuntimeError):
            export(StringIO("".join(logs)), result, prepared=prepared)
        self.assertEqual(result.getvalue(), "")

    def test_only_short_link_comparison_can_request_controls(self):
        with patch("ci_rehearsals.subprocess.run") as launch:
            for opts in ({}, {"leg": 2, "link_ms": 10}, {"sustained": True}, {"link_ms": True}):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", prepared_cancel=True, **opts)
            launch.assert_not_called()

    def test_full_cross_preserves_pressure_denominators_and_order(self):
        result = StringIO()
        logs = [run_log(ms, leg) for ms in (0, 10) for leg in range(1, 5)]
        export(StringIO("".join(logs)), result)
        rows = list(DictReader(StringIO(result.getvalue())))
        self.assertEqual([r["rtt_ms"] for r in rows], ["0"] * 16 + ["10"] * 16)
        self.assertEqual([r["schedule"] for r in rows[::4]], ["periodic", "fast", "fast", "periodic"] * 2)
        self.assertEqual(sum(int(r["stress_cancel_offered"]) for r in rows), 3840)
        self.assertEqual(sum(int(r["peak_status_offered"]) for r in rows), 3840)
        self.assertTrue(all(r["recovery_cancel_within_2s"] == "1" for r in rows))

    def test_missing_duplicate_or_reversed_profile_is_not_a_comparison(self):
        logs = [run_log(ms, leg) for ms in (0, 10) for leg in range(1, 5)]
        for bad in (logs[:-1], logs + logs[:1], logs[:4] * 2, logs[4:] + logs[:4],
                    [logs[0], logs[2], logs[1]] + logs[3:]):
            self.reject(bad)

    def test_both_marker_sequences_are_required(self):
        first, last = run_log(0), run_log(10)
        marker = EVIDENCE["selective-admission"][-1]
        self.assertEqual(last.count(marker), 2)
        self.reject([first, last.replace(marker + "\n", "", 1)], prepared=True)
        self.reject([first, last + "unexpected\n"], prepared=True)

    def test_pressure_refusals_do_not_produce_success_latencies(self):
        rows = windows(10, leg=1)
        first = rows[0]
        first["phases"]["stress"]["cancel"].update(ok=0, refused=120, reasons={"server.queue.local": 120},
                                                  p50=None, p95=None, p99=None, first_ms=None)
        first["diagnostics"]["server"] = {"cancel.queue.local": 120}
        data = sustained(block(rows), 10, 1)[0]
        self.assertEqual((data["stress_cancel_proxy"], data["stress_cancel_vapor"]), (0, 120))
        self.assertIsNone(data["stress_cancel_p95_ms"])
        self.assertIsNone(data["stress_cancel_p99_ms"])

    def test_non_arrivals_are_separate_from_refusals(self):
        rows = windows(0, leg=1)
        rows[0]["phases"]["stress"]["cancel"].update(ok=119, missed=1)
        rows[0]["diagnostics"]["forwarded"] -= 1
        data = sustained(block(rows), 0, 1)[0]
        self.assertEqual(data["stress_cancel_missed"], 1)
        self.assertEqual(data["stress_cancel_sent"], 119)
        self.assertEqual(data["stress_cancel_forwarded"], 119)
        self.assertEqual(data["stress_cancel_proxy"] + data["stress_cancel_vapor"], 0)

    def test_recovery_boundary_uses_unrounded_first_success(self):
        for ms, expected in ((2000, 1), (2000.0001, 0)):
            rows = windows(10, leg=1)
            rows[1]["phases"]["recovery"]["cancel"].update(first_ms=ms, target="small" if expected else "miss")
            data = sustained(block(rows), 10, 1)[1]
            self.assertEqual(data["recovery_cancel_within_2s"], expected)
            self.assertEqual(data["recovery_late"], "" if expected else "cancel")

    def test_no_recovery_sample_is_not_immediate_recovery(self):
        rows = windows(0, leg=1)
        first = rows[0]
        first["phases"]["recovery"]["cancel"].update(ok=0, missed=20, target="miss", p50=None,
                                                    p95=None, p99=None, first_ms=None)
        first["diagnostics"]["forwarded"] -= 20
        data = sustained(block(rows), 0, 1)[0]
        self.assertEqual(data["recovery_missing"], "cancel")
        self.assertEqual(data["recovery_cancel_within_2s"], 0)
        self.assertIsNone(data["recovery_cancel_first_ms"])

    def test_mixed_pressure_reconciles_every_stage(self):
        rows = windows(10, leg=1)
        fifo = rows[1]
        fifo["phases"]["stress"]["cancel"].update(ok=19, missed=68, refused=33,
                                                  reasons={"proxy.full": 31, "server.queue.local": 2})
        fifo["diagnostics"].update(proxy={"cancel.full": 31}, server={"cancel.queue.local": 2}, forwarded=781)
        data = sustained(block(rows), 10, 1)[1]
        self.assertEqual(data["stress_cancel_sent"], 52)
        self.assertEqual(data["stress_cancel_forwarded"], 21)
        self.assertEqual((data["stress_cancel_proxy"], data["stress_cancel_vapor"]), (31, 2))

    def test_all_missed_has_no_http_samples(self):
        rows = windows(10, leg=1)
        rows[1]["phases"]["stress"]["cancel"].update(ok=0, missed=120, p50=None, p95=None, p99=None, first_ms=None)
        rows[1]["diagnostics"]["forwarded"] -= 120
        data = sustained(block(rows), 10, 1)[1]
        self.assertEqual((data["stress_cancel_sent"], data["stress_cancel_forwarded"]), (0, 0))
        self.assertIsNone(data["stress_cancel_p99_ms"])

    def test_controls_are_exported_separately_and_in_full(self):
        result = StringIO()
        export(StringIO(run_log(0) + run_log(10)), result, prepared=True)
        rows = list(DictReader(StringIO(result.getvalue())))
        self.assertEqual(len(rows), 16)
        self.assertEqual([r["first_http"] for r in rows].count("503"), 8)
        self.assertEqual([r["retry_after_ms"] for r in rows].count(""), 8)
        self.assertTrue(all(r["stale_http"] == "409" for r in rows))

    def test_cannot_substitute_controls_for_sustained_load(self):
        self.reject([run_log(0), run_log(10)])
        self.reject([run_log(0, 1), run_log(10, 1)], prepared=True)

    def test_controls_reject_wrong_registry_order_and_profile(self):
        items = probes(0)
        for bad in (items[:7], items * 2, items[::-1], items[:4] * 2, probes(10)):
            with self.assertRaises(RuntimeError):
                prepared_controls(render(bad), 0)

    def test_refused_attempt_requires_backoff_and_final_confirmation(self):
        for change in (dict(retry_after_ms=999), dict(first_ms=750), dict(cancelled_ms=1015),
                       dict(first_http=200), dict(retry_after_ms=True), dict(cancelled_ms=float("inf"))):
            items = probes(10)
            items[0].update(change)
            with self.assertRaises(RuntimeError):
                prepared_controls(render(items), 10)

    def test_fifo_never_claims_a_retry_as_its_first_success(self):
        for change in (dict(retry_after_ms=1000), dict(first_http=503), dict(first_ms=41), dict(first_ms=False)):
            items = probes(0)
            items[2].update(change)
            with self.assertRaises(RuntimeError):
                prepared_controls(render(items), 0)

    def test_private_or_duplicate_fields_are_never_exported(self):
        for bad in ('"sessions": 2, "operationId": "private"', '"sessions": 2, "sessions": 2'):
            self.reject([run_log(0), run_log(10).replace('"sessions": 2', bad)], prepared=True)

    def test_replay_stale_acceptance_and_sessions_are_mandatory(self):
        for change in (dict(replay="accepted"), dict(stale_http=202), dict(sessions=1), dict(rtt_ms=False)):
            items = probes(0)
            items[-1].update(change)
            with self.assertRaises(RuntimeError):
                prepared_controls(render(items), 0)
