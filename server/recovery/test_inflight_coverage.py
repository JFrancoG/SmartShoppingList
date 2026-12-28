"""Independent refusals for the admission, sender and wire observations in #54-AY."""
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
import socket
import tempfile
import unittest
from uuid import uuid4

from archive import Blocked
from inflight_coverage import check_prepared, check_rotation, release
from joint_handoff import RECEIPTS, WITNESS


class InflightCoverageTests(unittest.TestCase):
    def setUp(self):
        self.previous = (11, "boot-a", 12, "boot-b")
        self.job = uuid4()
        self.challenge = uuid4()
        self.prepared = (self.job, "prepared", None, self.challenge, None, True)

    def test_return_of_same_sender_cannot_prove_a_disconnect(self):
        for lost in (WITNESS, RECEIPTS):
            with self.subTest(lost=lost), self.assertRaises(Blocked):
                check_rotation(self.previous, self.previous, lost)

    def test_wrong_subscriber_reconnected(self):
        with self.assertRaises(Blocked):
            check_rotation(self.previous, (11, "boot-a", 13, "boot-c"), WITNESS)

    def test_loss_of_both_cannot_pass_as_a_single_loss(self):
        with self.assertRaises(Blocked):
            check_rotation(self.previous, (13, "boot-c", 14, "boot-d"), RECEIPTS)

    def test_missing_backend_start_is_not_a_new_connection(self):
        with self.assertRaises(Blocked):
            check_rotation(self.previous, (11, "boot-a", 13, None), RECEIPTS)

    def test_reused_pid_still_requires_a_new_grant(self):
        check_rotation(self.previous, (11, "boot-c", 12, "boot-b"), WITNESS)

    def test_missing_or_duplicate_preparation(self):
        for rows in ([], [self.prepared, self.prepared]):
            with self.subTest(count=len(rows)), self.assertRaises(Blocked):
                check_prepared(rows, self.job, self.challenge)

    def test_different_operation_for_same_challenge(self):
        with self.assertRaises(Blocked):
            check_prepared([self.prepared], uuid4(), self.challenge)

    def test_replaced_challenge_for_same_operation(self):
        with self.assertRaises(Blocked):
            check_prepared([self.prepared], self.job, uuid4())

    def test_claimed_or_cleared_nonce_is_not_a_safe_retry(self):
        for claimed, present in (("t", True), (None, False)):
            with self.subTest(claimed=claimed), self.assertRaises(Blocked):
                check_prepared([(*self.prepared[:4], claimed, present)], self.job, self.challenge)

    def test_accepted_job_cannot_be_retried_as_prepared(self):
        with self.assertRaises(Blocked):
            check_prepared([(self.job, "accepted", "t", self.challenge, None, True)], self.job, self.challenge)

    def peer(self):
        control = Path(self.enterContext(tempfile.TemporaryDirectory()))
        pair = socket.socketpair()
        client = self.enterContext(closing(HTTPConnection("localhost")))
        client.sock = pair[0]
        self.enterContext(closing(pair[1]))
        return control, client, pair[1]

    def test_even_a_partial_response_before_release_is_a_failure(self):
        control, client, peer = self.peer()
        peer.sendall(b"H")
        with self.assertRaisesRegex(Blocked, "premature"):
            release(control, "session", client)
        self.assertFalse((control / "resume-session").exists())

    def test_disconnect_cannot_substitute_for_retryable_response(self):
        control, client, peer = self.peer()
        peer.shutdown(socket.SHUT_WR)
        with self.assertRaisesRegex(Blocked, "premature"):
            release(control, "status", client)
