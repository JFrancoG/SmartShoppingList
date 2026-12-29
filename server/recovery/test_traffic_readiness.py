"""Negative controls for fresh readiness, loss of a forwarded reply and bounded evidence."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
from socketserver import UnixStreamServer
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic
from types import SimpleNamespace
import unittest
from uuid import uuid4

from ci_rehearsals import readiness_reports
from readiness_proxy import Route, router


@contextmanager
def upstream(epoch, *, status=204, stall=False, reply=None):
    release = Event()
    posts = []

    class Host(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if stall:
                release.wait(2)
                return
            self.send_response(status)
            if epoch:
                self.send_header("X-Lab-Epoch", epoch)
            self.end_headers()

        def do_POST(self):
            posts.append(self.rfile.read(int(self.headers["Content-Length"])))
            if reply:
                reply(self)
            # Otherwise the socket closes before the response.

    with TemporaryDirectory(dir="/tmp") as directory:
        host = SimpleNamespace(control=Path(directory), path=Path(directory) / "host.sock")
        with UnixStreamServer(str(host.path), Host) as server:
            worker = Thread(target=server.serve_forever, args=(0.01,))
            worker.start()
            try:
                yield host, posts
            finally:
                release.set()
                server.shutdown()
                worker.join()


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.route = Route(None)
        self.sample = self.route.observe

    def test_change_of_epoch_cannot_inherit_success(self):
        self.assertFalse(self.sample("first", 0, 0))
        self.assertTrue(self.sample("first", 0.1, 0.2))
        self.assertFalse(self.sample("second", 0.3, 0.4))
        self.assertTrue(self.sample("second", 0.5, 0.6))

    def test_stale_first_success_expires_from_start_of_probe(self):
        self.assertFalse(self.sample("a", 0, 0.4))
        self.assertFalse(self.sample("a", 0.9, 1))
        self.assertTrue(self.sample("a", 1, 1.1))

    def test_late_success_resets_history(self):
        self.sample("a", 0, 0)
        self.assertFalse(self.sample("a", 0.25, 0.75))
        self.assertFalse(self.sample("a", 0.8, 0.9))

    def test_failed_probe_requires_two_new_successes(self):
        self.sample("a", 0, 0)
        self.assertTrue(self.sample("a", 0.1, 0.1))
        self.assertFalse(self.sample(None, 0.2, 0.2))
        self.assertFalse(self.sample("a", 0.3, 0.3))

    def test_simultaneous_probe_refuses_without_queuing(self):
        with upstream(str(uuid4()).upper()) as (host, _), ThreadPoolExecutor(max_workers=1) as pool:
            gate = Route(host.path)
            self.assertFalse(gate.poll())
            self.assertTrue(gate.poll())
            with gate.lock:
                self.assertFalse(pool.submit(gate.poll, request=True).result(timeout=0.5))
            self.assertEqual(gate.forwarded, 0)

    def test_unreachable_socket_is_unavailable(self):
        with TemporaryDirectory() as directory:
            self.assertFalse(Route(Path(directory) / "absent").poll())

    def test_healthy_process_response_is_insufficient(self):
        with upstream(str(uuid4()).upper(), status=200) as (host, _):
            gate = Route(host.path)
            self.assertFalse(gate.poll())
            self.assertIsNone(gate.epoch)

    def test_success_without_valid_epoch_is_unavailable(self):
        for epoch in (None, "bad"):
            with self.subTest(epoch=epoch), upstream(epoch) as (host, _):
                gate = Route(host.path)
                self.assertFalse(gate.poll())
                self.assertIsNone(gate.epoch)

    def test_stalled_probe_is_unavailable(self):
        with upstream(str(uuid4()).upper(), stall=True) as (host, _):
            gate = Route(host.path)
            start = monotonic()
            self.assertFalse(gate.poll())
            self.assertLess(monotonic() - start, 1)
            self.assertIsNone(gate.epoch)

    def test_forwarded_reply_loss_closes_route_without_replaying(self):
        with upstream(str(uuid4()).upper()) as (host, posts), router(host) as (edge, gate):
            self.assertFalse(gate.poll())
            self.assertTrue(gate.poll())
            edge.request("deletions", body={}, expected=503)
            self.assertFalse(gate.open)
            edge.request("deletions", body={}, expected=503)
            self.assertTrue(gate.lost_reply)
            self.assertEqual(posts, [b"{}"])
            self.assertEqual(gate.forwarded, 1)
            self.assertFalse(gate.poll())


def report(name, **changes):
    values = dict(registry=name, withdraw_ms=5, submit_ms=150, reopen_ms=20)
    values.update(changes)
    return "TRAFFIC_READINESS " + json.dumps(values)


class ReportTests(unittest.TestCase):
    def test_only_both_sanitized_reports_are_published(self):
        output = "internal\n" + report("witness") + "\n" + report("receipts")
        lines = readiness_reports(output)
        self.assertEqual(len(lines), 2)
        self.assertNotIn("internal", "\n".join(lines))

    def test_both_distinct_registries_required_in_order(self):
        for sequence in (("witness",), ("receipts", "witness"), ("witness", "witness"),
                         ("witness", "receipts", "receipts")):
            with self.subTest(sequence=sequence), self.assertRaises(RuntimeError):
                readiness_reports("\n".join(map(report, sequence)))

    def test_reject_unexpected_fields(self):
        with self.assertRaises(RuntimeError):
            readiness_reports(report("witness", extra="private") + "\n" + report("receipts"))

    def test_reject_invalid_measurements(self):
        for value in (True, "1", None, -1, 0, float("inf"), float("nan")):
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                readiness_reports(report("witness") + "\n" + report("receipts", withdraw_ms=value))

    def test_reject_late_or_inconsistent_intervals(self):
        for changes in (dict(withdraw_ms=1000, submit_ms=2000), dict(submit_ms=5000),
                        dict(reopen_ms=1000), dict(submit_ms=5)):
            with self.subTest(changes=changes), self.assertRaises(RuntimeError):
                readiness_reports(report("witness", **changes) + "\n" + report("receipts"))
