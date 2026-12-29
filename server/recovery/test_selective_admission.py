"""Private capacity signals must never turn a stale or unknown refusal into a grant."""
from contextlib import closing
import json
from time import monotonic
import unittest
from uuid import uuid4

from availability import LocalHTTP
from http_deletions import receive
from mixed_reports import mixed_reports
from readiness_proxy import Route, router
from selective_admission import SelectiveRoute
from test_mixed_load import row
from test_traffic_readiness import upstream


def unavailable():
    return json.dumps(dict(code="service_unavailable", requestId=str(uuid4()),
                           message="El servicio no está disponible temporalmente.")).encode()


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.epoch = str(uuid4()).upper()
        self.body = unavailable()

    def opened(self):
        gate = SelectiveRoute(None)
        now = monotonic()
        gate.observe(self.epoch, now, now)
        self.assertTrue(gate.observe(self.epoch, now, now))
        return gate

    def reject(self, gate, **changes):
        args = dict(status=503, retry="1", content="application/json", body=self.body, busy_epoch=self.epoch)
        gate.server_failure(**(args | changes))
        self.assertFalse(gate.poll(request=True))
        self.assertEqual(gate.local_refusals, 0)
        self.assertIsNone(gate.epoch)

    def test_selective_signal_is_private_and_never_renews_a_grant(self):
        seen = []

        def reply(host):
            seen.append(host.headers.get("X-Lab-Busy-Epoch"))
            host.send_response(503)
            host.send_header("Content-Type", "application/json; charset=utf-8")
            host.send_header("X-Lab-Busy-Epoch", self.epoch)
            host.send_header("Retry-After", "1")
            host.end_headers()
            host.wfile.write(self.body)

        with upstream(self.epoch, reply=reply) as (host, posts), router(host, SelectiveRoute(host.path)) as (edge, gate):
            self.assertFalse(gate.poll())
            self.assertTrue(gate.poll())
            until = gate.until
            with closing(LocalHTTP(edge.path)) as client:
                client.request("POST", "/v1/account/deletions", b"{}", {"X-Lab-Busy-Epoch": "client"})
                with client.getresponse() as result:
                    self.assertEqual(result.status, 503)
                    self.assertIsNone(result.getheader("X-Lab-Busy-Epoch"))
                    self.assertEqual(result.getheader("Retry-After"), "1")
                    self.assertEqual(result.read(), self.body)
            self.assertEqual(seen, [None])
            self.assertEqual(posts, [b"{}"])
            self.assertTrue(gate.open)
            self.assertEqual(gate.local_refusals, 1)
            self.assertEqual(gate.until, until)

    def test_wrong_missing_or_duplicate_epoch_withdraws(self):
        for epoch in (None, "", str(uuid4()).upper(), self.epoch + ", " + self.epoch):
            with self.subTest(epoch=epoch):
                self.reject(self.opened(), busy_epoch=epoch)

    def test_expired_signal_cannot_revive_a_route(self):
        gate = self.opened()
        gate.until = monotonic()
        self.reject(gate)

    def test_capacity_cannot_be_a_second_success(self):
        gate = self.opened()
        gate.withdraw()
        now = monotonic()
        self.assertFalse(gate.observe(self.epoch, now, now))
        self.reject(gate)

    def test_late_capacity_reply_cannot_reopen_after_withdrawal(self):
        gate = self.opened()
        gate.withdraw()
        self.reject(gate)

    def test_other_errors_remain_global(self):
        for status in (500, 502, 504):
            self.reject(self.opened(), status=status)

    def test_malformed_contract_cannot_preserve_a_route(self):
        self.reject(self.opened(), content="text/plain")
        self.reject(self.opened(), retry="2")
        for value in (b"{}", b"invalid", b"[]", b'{"requestId":1}',
                      self.body.replace(b"service_unavailable", b"unclassified")):
            self.reject(self.opened(), body=value)

    def test_old_policy_withdraws_even_with_a_capacity_marker(self):
        gate = Route(None)
        now = monotonic()
        gate.observe(self.epoch, now, now)
        self.assertTrue(gate.observe(self.epoch, now, now))
        gate.server_failure(503, "1", "application/json", self.body, self.epoch)
        self.assertFalse(gate.open)

    def test_lost_reply_is_never_classified_as_capacity(self):
        with upstream(self.epoch) as (host, posts), router(host, SelectiveRoute(host.path)) as (edge, gate):
            gate.poll()
            self.assertTrue(gate.poll())
            with edge.send("deletions", body={}) as client:
                receive(client, 503)
            self.assertTrue(gate.lost_reply)
            self.assertEqual(gate.local_refusals, 0)
            self.assertFalse(gate.open)
            self.assertEqual(posts, [b"{}"])


def evidence(*rows):
    return "\n".join("SELECTIVE_ADMISSION " + json.dumps(item) for item in rows)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = [row(name, "selective") | dict(clients_ok=[6, 5, 5, 4], local_503=10, queue_ms=1010,
                                                   proxy_503=50, vapor_503=10)
                     for name in ("witness", "receipts")]
        for item in self.rows:
            item["diagnostics"] = dict(
                proxy={"session.probe_mutation": 14, "status.probe_mutation": 30, "cancel.probe_mutation": 6},
                server={"cancel.queue.local": 10}, decisions={"local": 10}, probes={"mutation": 2},
                withdrawals={"probe_mutation": 1}, closed_end=False, closed_ms=110, longest_ms=110)

    def reject(self, **changes):
        with self.assertRaises(RuntimeError):
            mixed_reports(evidence(self.rows[0] | changes, self.rows[1]), selective=True)

    def test_both_registries_required_in_order(self):
        self.assertEqual(len(mixed_reports(evidence(*self.rows), selective=True)), 2)
        for rows in (self.rows[:1], self.rows[::-1], self.rows * 2, self.rows[:1] * 2):
            with self.assertRaises(RuntimeError):
                mixed_reports(evidence(*rows), selective=True)

    def test_ordinary_periodic_report_cannot_substitute(self):
        self.reject(mode="periodic")
        with self.assertRaises(RuntimeError):
            mixed_reports(evidence(*self.rows))

    def test_refusals_must_be_accounted_for_by_vapor(self):
        for count in (True, -1, 11, 0.5):
            self.reject(local_503=count)

    def test_queue_must_expire_in_the_admission_window(self):
        for value in (999, 2000, float("nan"), True):
            self.reject(queue_ms=value)

    def test_successes_must_reconcile_by_client(self):
        for values in ([20], [5, 5, 5, 6], [21, 0, 0, -1], [True, 5, 5, 9], None):
            self.reject(clients_ok=values)

    def test_only_aggregate_data_is_accepted(self):
        self.reject(epoch="private")
