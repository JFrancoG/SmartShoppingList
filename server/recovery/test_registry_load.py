"""Reject false evidence of a two-connection stall or an available deletion service."""
from contextlib import closing
from http.client import HTTPConnection
import json
import socket
import unittest

from archive import Blocked
from ci_rehearsals import registry_reports
from registry_load import distribution, hold


def example(name):
    samples = dict(n=20, min=2, p50=3, p95=5, max=7)
    return dict(registry=name, transaction=samples.copy(), healthy_200=samples.copy(),
                free_200=samples.copy(), offline_503=samples.copy(),
                queued_200=dict(n=20, min=260, p50=290, p95=310, max=330), pause=250, sync_wait=470,
                status_200=350, submit_503=600, drain=80, readmission=380)


def output(*reports):
    return "\n".join("REGISTRY_LOAD " + json.dumps(report) for report in reports)


class RegistryLoadTests(unittest.TestCase):
    def setUp(self):
        self.first = example("witness")
        self.second = example("receipts")

    def reject(self, *reports):
        with self.assertRaises(RuntimeError):
            registry_reports(output(*(reports or (self.first, self.second))))

    def test_nearest_rank_on_unsorted_samples(self):
        self.assertEqual(distribution(range(20, 0, -1)), dict(n=20, min=1, p50=10, p95=19, max=20))

    def test_only_both_summaries_are_printed(self):
        lines = registry_reports("private\n" + output(self.first, self.second))
        self.assertEqual(len(lines), 2)
        self.assertNotIn("private", "".join(lines))

    def test_incomplete_or_repeated_run(self):
        self.reject(self.first)
        self.reject(self.first, self.first)
        self.reject(self.first, self.second, self.second)

    def test_inverted_order(self):
        self.reject(self.second, self.first)

    def test_unexpected_details_cannot_enter_ci_output(self):
        self.second["request"] = "private"
        self.reject()

    def test_missing_failure_window(self):
        del self.first["offline_503"]
        self.reject()

    def test_incomplete_burst(self):
        self.second["queued_200"]["n"] = 19
        self.reject()

    def test_impossible_percentile(self):
        self.first["transaction"]["p95"] = 9
        self.reject()

    def test_invalid_times(self):
        for value in (True, "1", -1, 0, float("inf"), float("nan")):
            with self.subTest(value=value):
                self.first["readmission"] = value
                self.reject()

    def test_deadlines_include_waiting_time(self):
        for key in ("free_200", "healthy_200", "queued_200", "offline_503"):
            with self.subTest(key=key):
                self.first = example("witness")
                self.first[key]["max"] = 5000
                self.reject()

    def test_pause_must_be_observed_by_commit_status_and_queue(self):
        for key in ("sync_wait", "status_200", "queued_200"):
            with self.subTest(key=key):
                self.first = example("witness")
                if key == "queued_200":
                    self.first[key]["min"] = 249
                else:
                    self.first[key] = 249
                self.reject()

    def test_short_pause(self):
        self.first["pause"] = 249
        self.reject()

    def test_early_reply_on_any_connection(self):
        with closing(HTTPConnection("localhost")) as first, closing(HTTPConnection("localhost")) as second:
            first.sock, second.sock = socket.socketpair()
            first.sock.sendall(b"HTTP/1.1 503")
            with self.assertRaises(Blocked):
                hold([first, second])

    def test_disconnected_socket_is_not_queued(self):
        with closing(HTTPConnection("localhost")) as client:
            client.sock, peer = socket.socketpair()
            peer.close()
            with self.assertRaises(Blocked):
                hold([client])
