"""Negative controls for queue deadlines, reserved probes and CI evidence."""
from contextlib import closing
from http.client import HTTPConnection
import json
import socket
from time import monotonic_ns
import unittest
from uuid import uuid4

from archive import Blocked
from bounded_admission import refused
from ci_rehearsals import registry_reports


def example(name):
    samples = dict(n=20, min=2, p50=3, p95=5, max=7)
    return dict(registry=name, transaction=samples.copy(), healthy_200=samples.copy(),
                free_200=samples.copy(), offline_503=samples.copy(), overflow_503=samples.copy(),
                readmission=390, resumed_200=150, queued_503=1020, reused_503=1050, submit_503=2350)


def evidence(*rows):
    return "\n".join("BOUNDED_ADMISSION " + json.dumps(row) for row in rows)


class BoundedAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.first = example("witness")
        self.second = example("receipts")

    def reject(self, *rows):
        with self.assertRaises(RuntimeError):
            registry_reports(evidence(*(rows or (self.first, self.second))), bounded=True)

    def test_require_both_registries(self):
        self.reject(self.first)
        self.reject(self.first, self.first)
        self.reject(self.second, self.first)

    def test_unprotected_run_is_not_evidence(self):
        output = evidence(self.first, self.second).replace("BOUNDED_ADMISSION", "REGISTRY_LOAD")
        with self.assertRaises(RuntimeError):
            registry_reports(output, bounded=True)

    def test_both_queued_requests_must_actually_wait(self):
        for key in ("queued_503", "reused_503"):
            with self.subTest(key=key):
                self.first = example("witness")
                self.first[key] = 999
                self.reject()

    def test_overdue_queue(self):
        self.second.update(queued_503=2000, submit_503=3600)
        self.reject()

    def test_queue_must_reopen_before_timeout(self):
        self.first["resumed_200"] = 1000
        self.reject()

    def test_overflow_must_not_wait_a_full_turn(self):
        self.first["overflow_503"]["max"] = 750
        self.reject()

    def test_reserve_and_overflow_have_distinct_counts(self):
        for key in ("free_200", "overflow_503"):
            with self.subTest(key=key):
                self.second = example("receipts")
                self.second[key]["n"] = 19
                self.reject()

    def test_reserve_must_respond_during_the_wait(self):
        self.second["free_200"]["max"] = 1100
        self.reject()

    def test_commit_must_cover_both_waits(self):
        self.first["submit_503"] = 2000
        self.reject()

    def test_submit_cannot_exceed_http_deadline(self):
        self.second["submit_503"] = 5000
        self.reject()

    def test_reject_unexpected_private_details(self):
        self.second["token"] = "private"
        self.reject()

    def response(self, retry="1"):
        client = self.enterContext(closing(HTTPConnection("localhost")))
        client.sock, peer = socket.socketpair()
        self.enterContext(closing(peer))
        body = json.dumps(dict(code="service_unavailable", requestId=str(uuid4()),
                               message="El servicio no está disponible temporalmente.")).encode()
        headers = (f"HTTP/1.1 503 Service Unavailable\r\nRetry-After: {retry}\r\n"
                   f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n")
        client.request("POST", "/")
        peer.sendall(headers.encode() + body)
        return client

    def test_immediate_refusal_is_not_a_queued_timeout(self):
        with self.assertRaisesRegex(Blocked, "admission deadline"):
            refused(self.response(), monotonic_ns(), queued=True)

    def test_overflow_response_cannot_miss_its_budget(self):
        with self.assertRaisesRegex(Blocked, "overflow waited"):
            refused(self.response(), monotonic_ns() - 800_000_000)

    def test_late_queued_reply_cannot_pass_as_bounded(self):
        with self.assertRaisesRegex(Blocked, "admission deadline"):
            refused(self.response(), monotonic_ns() - 2_100_000_000, queued=True)

    def test_503_requires_retry_after_one(self):
        with self.assertRaisesRegex(Blocked, "unexpected unavailable"):
            refused(self.response(retry="0"), monotonic_ns())
