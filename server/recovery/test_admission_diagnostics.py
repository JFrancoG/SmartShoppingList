"""Independent clocks, concurrent replies and adversarial aggregate evidence for #54-BF."""
from contextlib import closing
import json
from time import monotonic
import unittest
from uuid import uuid4

from availability import LocalHTTP
from mixed_reports import mixed_reports
from readiness_proxy import router
from selective_admission import SelectiveRoute
from test_mixed_load import row
from test_selective_admission import evidence, unavailable
from test_traffic_readiness import upstream


class WithdrawalTests(unittest.TestCase):
    def setUp(self):
        self.epoch = str(uuid4()).upper()
        self.route = SelectiveRoute(None)
        self.route.observe(self.epoch, 1, 1)
        self.assertTrue(self.route.observe(self.epoch, 1.1, 1.1))

    def test_repeat_failures_do_not_restart_clock_or_change_first_cause(self):
        self.route.probe_reason = "mutation"
        self.assertFalse(self.route.observe(None, 1.2, 1.25))
        self.route.probe_reason = "coverage"
        self.assertFalse(self.route.observe(None, 1.3, 1.35))
        self.assertFalse(self.route.admit("cancel"))
        self.assertFalse(self.route.observe(self.epoch, 1.4, 1.5))
        stats = self.route.diagnostics.report(1.625)
        self.assertTrue(stats["closed_end"])
        self.assertEqual(stats["proxy"], {"cancel.probe_mutation": 1})
        self.assertEqual(stats["withdrawals"], {"probe_mutation": 1})
        self.assertEqual(stats["closed_ms"], 375)
        self.assertTrue(self.route.observe(self.epoch, 1.7, 1.75))
        self.assertEqual(self.route.diagnostics.report(3)["closed_ms"], 500)

    def test_expiry_counts_from_deadline_even_if_first_new_probe_is_healthy(self):
        self.assertFalse(self.route.observe(self.epoch, 2.2, 2.25))
        self.assertTrue(self.route.observe(self.epoch, 2.3, 2.4))
        report = self.route.diagnostics.report(3)
        self.assertEqual(report["withdrawals"], {"expired": 1})
        self.assertAlmostEqual(report["closed_ms"], 300)

    def test_slow_probe_and_epoch_change_are_distinct_episodes(self):
        self.assertFalse(self.route.observe(self.epoch, 1.25, 1.75))
        self.assertFalse(self.route.observe(self.epoch, 1.8, 1.8))
        self.assertTrue(self.route.observe(self.epoch, 2, 2))
        self.assertFalse(self.route.observe("other", 2.25, 2.25))
        self.assertTrue(self.route.observe("other", 2.75, 2.75))
        stats = self.route.diagnostics.report(3)
        self.assertEqual(stats["withdrawals"], {"slow": 1, "changed": 1})
        self.assertEqual((stats["closed_ms"], stats["longest_ms"]), (750, 500))
        self.assertFalse(stats["closed_end"])

    def test_late_busy_reply_records_both_server_cause_and_closed_route(self):
        self.route.probe_reason = "overlap"
        self.route.observe(None, 1.2, 1.25)
        self.route.server_failure(503, "1", "application/json", unavailable(), self.epoch,
                                  operation="status", reason="queue")
        self.assertFalse(self.route.admit("session"))
        stats = self.route.diagnostics.report(1.5)
        self.assertEqual(stats["server"], {"status.queue.closed": 1})
        self.assertEqual(stats["decisions"], {"closed": 1})
        self.assertEqual(stats["proxy"], {"session.probe_overlap": 1})
        self.assertEqual(stats["closed_ms"], 250)

    def test_busy_reply_from_another_generation_closes_current_route(self):
        now = monotonic()
        self.route.until = now + 1
        self.route.server_failure(503, "1", "application/json", unavailable(), str(uuid4()).upper(),
                                  operation="cancel", reason="occupied")
        self.assertFalse(self.route.admit("cancel"))
        self.assertEqual(self.route.diagnostics.decisions, {"mismatch": 1})
        self.assertEqual(self.route.diagnostics.withdrawals, {"changed": 1})

    def test_request_after_expiry_cannot_be_forwarded(self):
        self.assertFalse(self.route.admit("status"))
        self.assertFalse(self.route.admit("cancel"))
        self.assertEqual(self.route.forwarded, 0)
        self.assertEqual(self.route.diagnostics.proxy, {"status.expired": 1, "cancel.expired": 1})
        self.assertEqual(self.route.diagnostics.withdrawals, {"expired": 1})

    def test_unknown_private_reason_is_not_published_or_trusted(self):
        seen = []

        def reply(host):
            seen.append(host.headers.get("X-Lab-Reason"))
            host.send_response(503)
            host.send_header("Content-Type", "application/json")
            host.send_header("Retry-After", "1")
            host.send_header("X-Lab-Reason", "sensitive-value")
            host.end_headers()
            host.wfile.write(unavailable())

        with upstream(self.epoch, reply=reply) as (host, posts), router(host, SelectiveRoute(host.path)) as (edge, gate):
            gate.poll()
            self.assertTrue(gate.poll())
            with closing(LocalHTTP(edge.path)) as client:
                client.request("POST", "/v1/account/deletions/status", b"{}", {"X-Lab-Reason": "queue"})
                with client.getresponse() as result:
                    self.assertEqual(result.status, 503)
                    self.assertIsNone(result.getheader("X-Lab-Reason"))
                    result.read()
            self.assertEqual(seen, [None])
            self.assertEqual(posts, [b"{}"])
            self.assertFalse(gate.admit("session"))
            stats = gate.diagnostics.report(monotonic())
            self.assertEqual(stats["server"], {"status.unknown.unmarked": 1})
            self.assertEqual(stats["proxy"], {"session.server_unknown": 1})
            self.assertNotIn("sensitive-value", json.dumps(stats))


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.stats = dict(proxy={"session.probe_mutation": 20, "status.probe_mutation": 40},
                          server={}, decisions={}, probes={"mutation": 2}, withdrawals={"probe_mutation": 2},
                          closed_end=False, closed_ms=250, longest_ms=150)
        self.rows = [row(name, "selective") | dict(clients_ok=[0, 0, 0, 20], local_503=0, queue_ms=1010,
                                                   diagnostics=self.stats) for name in ("witness", "receipts")]
        self.assertEqual(len(mixed_reports(evidence(*self.rows), selective=True)), 2)

    def reject(self, **changes):
        with self.assertRaises(RuntimeError):
            mixed_reports(evidence(self.rows[0] | dict(diagnostics=self.stats | changes), self.rows[1]), selective=True)

    def test_old_reports_cannot_replace_diagnostics(self):
        del self.rows[0]["diagnostics"]
        with self.assertRaises(RuntimeError):
            mixed_reports(evidence(*self.rows), selective=True)

    def test_counters_must_use_known_names_and_positive_integers(self):
        self.reject(proxy={"session.secret": 20, "status.probe_mutation": 40})
        self.reject(probes={"mutation": True, "overlap": 1})
        self.reject(probes={"mutation": 3, "overlap": -1})
        self.reject(withdrawals={"probe_mutation": 2, "private": 1})
        self.reject(extra="private")

    def test_operation_totals_cannot_be_swapped(self):
        self.reject(proxy={"cancel.probe_mutation": 20, "status.probe_mutation": 40})
        self.reject(proxy={"session.probe_mutation": 19, "status.probe_mutation": 41})

    def test_proxy_cannot_invent_a_withdrawal(self):
        self.reject(proxy={"session.expired": 20, "status.probe_mutation": 40})
        self.reject(probes={"mutation": 1, "coverage": 1})
        self.reject(withdrawals={"probe_mutation": 2, "server_coverage": 1})

    def test_decisions_must_reconcile_with_vapor(self):
        self.reject(decisions={"closed": 1})
        self.reject(server={"cancel.queue.local": 1})
        self.reject(probes={"mutation": 1})

    def test_unmeasurable_downtime_invalidates_report(self):
        for value in (True, -1, 0, 149, 301, 2100, float("inf"), float("nan")):
            self.reject(closed_ms=value)
        self.reject(longest_ms=0)
        self.reject(closed_end=1)
        self.reject(withdrawals={})

    def test_no_withdrawal_can_still_have_local_refusals(self):
        baseline = dict(proxy={}, server={"cancel.queue.local": 20, "status.queue.local": 40}, decisions={"local": 60},
                        probes={}, withdrawals={}, closed_end=False, closed_ms=0, longest_ms=0)
        rows = [item | dict(diagnostics=baseline, local_503=60, vapor_503=60, proxy_503=0,
                            ready=22, clients_ok=[20, 0, 0, 0]) for item in self.rows]
        self.assertEqual(len(mixed_reports(evidence(*rows), selective=True)), 2)
        for key in ("cancel.coverage.local", "cancel.timeout.local", "cancel.queue.expired"):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                mixed_reports(evidence(rows[0] | dict(diagnostics=baseline | {
                    "server": {key: 20, "status.queue.local": 40}}), rows[1]), selective=True)
        baseline["closed_end"] = True
        with self.assertRaises(RuntimeError):
            mixed_reports(evidence(*rows), selective=True)
