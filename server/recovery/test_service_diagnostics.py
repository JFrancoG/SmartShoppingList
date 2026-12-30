"""Refusals follow the scheduled arrival, including waits across phase boundaries."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic
from unittest import TestCase
from uuid import uuid4

from fair_admission import FairRoute, wait_queue
from readiness_proxy import router
from registry_load import SESSION
from selective_admission import SelectiveRoute
from service_objectives import reports
from test_selective_admission import unavailable
from test_service_load import examples, render
from test_traffic_readiness import upstream


class AttributionTests(TestCase):
    def test_late_reply_keeps_its_phase_and_private_labels_stop_at_proxy(self):
        epoch = str(uuid4()).upper()
        seen = []

        def busy(host):
            seen.append(host.headers.get("X-Lab-Phase"))
            host.send_response(503)
            host.send_header("Content-Type", "application/json")
            host.send_header("Retry-After", "1")
            host.send_header("X-Lab-Busy-Epoch", epoch)
            host.send_header("X-Lab-Reason", "session")
            host.end_headers()
            host.wfile.write(unavailable())

        def refusal(path, phase):
            with edge.send(path, body={}, phase=phase) as client, client.getresponse() as result:
                self.assertEqual(result.status, 503)
                for label in ("Phase", "Reason", "Busy-Epoch"):
                    self.assertIsNone(result.getheader("X-Lab-" + label))
                result.read()

        with upstream(epoch, reply=busy) as (host, posts), router(host, SelectiveRoute(host.path)) as (edge, gate):
            gate.poll()
            self.assertTrue(gate.poll())
            gate.start_window()
            gate.pause_session = entered, release = Event(), Event()
            with ThreadPoolExecutor(1) as pool:
                late = pool.submit(refusal, SESSION, "stress")
                try:
                    self.assertTrue(entered.wait(2))
                    with gate.lock:
                        gate.probe_reason = "coverage"
                        now = monotonic()
                        gate.observe(None, now, now)
                    refusal("deletions/status", "recovery")
                    refusal("deletions/cancel", "untrusted")
                finally:
                    release.set()
                late.result(timeout=2)
            self.assertEqual(seen, [None])
            self.assertEqual(posts, [b"{}"])
            self.assertEqual(gate.diagnostics.by_phase, {
                ("stress", "session"): {"server.session.closed": 1},
                ("recovery", "status"): {"proxy.probe_coverage": 1}})
            self.assertEqual(gate.diagnostics.proxy, {"status.probe_coverage": 1, "cancel.probe_coverage": 1})
            self.assertFalse(gate.open)

    def test_interrupted_waiter_keeps_first_cause_across_two_withdrawals(self):
        route = FairRoute(None)
        now = monotonic()
        route.observe("a", now, now)
        self.assertTrue(route.observe("a", now, now))
        with ThreadPoolExecutor(1) as pool, route.slot("cancel"):
            waiting = pool.submit(route.acquire, "status", "peak")
            wait_queue(route, "status")
            self.assertFalse(route.acquire("status", "stress"))
            with route.changed:
                now = monotonic()
                route.probe_reason = "mutation"
                route.observe(None, now, now)
                route.observe("b", now, now)
                self.assertTrue(route.observe("b", now, now))
                route.probe_reason = "overlap"
                route.observe(None, now, now)
            self.assertFalse(waiting.result(timeout=1))
        self.assertFalse(route.withdrawn)
        self.assertEqual(route.diagnostics.by_phase, {
            ("peak", "status"): {"proxy.withdrawn.probe_mutation": 1},
            ("stress", "status"): {"proxy.full": 1}})


def sample():
    windows = examples()
    data = windows[1]
    row = data["phases"]["stress"]["status"]
    row.update(ok=8, missed=1, refused=3, reasons={
        "proxy.full": 1, "proxy.withdrawn.probe_mutation": 1, "server.queue.local": 1})
    data["rearm"]["closure"] = dict(n=1, min=91, p50=91, p95=91, max=91)
    data["diagnostics"].update(forwarded=41, ready=19, probes={"mutation": 1}, withdrawals={"probe_mutation": 1},
                               proxy={"status.full": 1, "status.withdrawn": 1}, server={"status.queue.local": 1})
    return windows


class EvidenceTests(TestCase):
    def test_one_missed_arrival_two_proxy_refusals_and_one_vapor_refusal(self):
        self.assertEqual(len(reports(render(sample()))), 4)

    def test_refusal_cannot_move_across_phases(self):
        windows = sample()
        rows = windows[1]["phases"]
        rows["normal"]["status"]["reasons"]["proxy.full"] = rows["stress"]["status"]["reasons"].pop("proxy.full")
        with self.assertRaises(RuntimeError):
            reports(render(windows))

    def test_reject_omitted_duplicate_and_unknown_reasons(self):
        for label in (None, "proxy.full", "proxy.other", "server.queue.local"):
            windows = sample()
            reasons = windows[1]["phases"]["stress"]["status"]["reasons"]
            if label is None:
                reasons.clear()
            else:
                reasons[label] = 2
            with self.subTest(label=label), self.assertRaises(RuntimeError):
                reports(render(windows))

    def test_reject_invalid_layer_totals_and_unbacked_withdrawals(self):
        for change in (dict(forwarded=42), dict(ready=20), dict(probes={"coverage": 1}),
                       dict(withdrawals={}), dict(withdrawals={"probe_mutation": 1, "server_pending": 1}),
                       dict(server={"cancel.queue.local": 1}), dict(proxy={"status.full": 2}),
                       dict(server={"status.queue.local": True}), dict(extra=1)):
            windows = sample()
            windows[1]["diagnostics"].update(change)
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                reports(render(windows))

    def test_window_cannot_repeatedly_close_without_rearming(self):
        windows = sample()
        windows[1]["diagnostics"]["withdrawals"]["expired"] = 10
        with self.assertRaises(RuntimeError):
            reports(render(windows))

    def test_diagnostics_required_even_without_refusals(self):
        for key in ("diagnostics", "reasons"):
            windows = examples()
            target = windows[0] if key == "diagnostics" else windows[0]["phases"]["stress"]["add"]
            del target[key]
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                reports(render(windows))

    def test_selective_route_has_no_fifo(self):
        windows = sample()
        windows[0]["phases"], windows[0]["diagnostics"] = windows[1]["phases"], windows[1]["diagnostics"]
        with self.assertRaises(RuntimeError):
            reports(render(windows))

    def test_no_invented_or_inapplicable_server_labels_even_with_matching_totals(self):
        for op, reason in (("read", "queue.local"), ("cancel", "session.local"), ("status", "queue.closed"),
                           ("session", "unknown.local"), ("status", "private.value")):
            windows = examples()
            row = windows[0]["phases"]["stress"][op]
            row.update(ok=row["ok"] - 1, refused=1, reasons={"server." + reason: 1})
            stats = windows[0]["diagnostics"]
            stats["server"] = {op + "." + reason: 1}
            if op == "read":
                stats["forwarded"] += 1
            with self.subTest(op=op, reason=reason), self.assertRaises(RuntimeError):
                reports(render(windows))
