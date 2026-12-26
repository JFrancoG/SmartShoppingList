"""Refuse stale admission, premature acknowledgements and incomplete CI measurements."""
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import Mock, patch

from archive import Blocked, publish
from availability import INCIDENT, observe, pending
from ci_rehearsals import availability_report


class AvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.permit = self.root / "admit-api"
        publish(self.permit, b"ready")
        self.writer = Mock()
        self.tick = self.enterContext(patch("availability.tick", return_value=[]))

    def test_missing_replica_revokes_even_a_previous_success(self):
        self.writer.execute.return_value.fetchone.return_value = (False,)
        self.tick.return_value = [INCIDENT]
        observe(self.root, self.writer, expected_ready=False)
        self.assertFalse(self.permit.exists())
        self.assertEqual(self.tick.call_args.args[-1], {INCIDENT: True})

    def test_streaming_with_a_waiting_commit_is_not_ready(self):
        self.writer.execute.return_value.fetchone.side_effect = [(True,), (False,)]
        self.tick.return_value = [INCIDENT]
        with self.assertRaisesRegex(Blocked, "unexpected write readiness"):
            observe(self.root, self.writer, expected_ready=True)
        self.assertFalse(self.permit.exists())

    def test_failed_probe_does_not_keep_or_renew_permission(self):
        self.writer.execute.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            observe(self.root, self.writer, expected_ready=True)
        self.tick.assert_not_called()
        self.assertFalse(self.permit.exists())

    def test_failed_alert_delivery_prevents_reopening(self):
        self.writer.execute.return_value.fetchone.return_value = (True,)
        self.tick.return_value = ["delivery_failed"]
        with self.assertRaisesRegex(Blocked, "incorrect availability alert"):
            observe(self.root, self.writer, expected_ready=True)
        self.assertFalse(self.permit.exists())

    def test_early_reply_and_connection_loss_are_not_pending(self):
        for reply in (True, False):
            with self.subTest(reply=reply):
                left, right = socket.socketpair()
                with left, right:
                    if reply:
                        right.sendall(b"HTTP/1.1 201 Created\r\n")
                    else:
                        right.close()
                    with self.assertRaisesRegex(Blocked, "early HTTP response"):
                        pending(Mock(sock=left))

    def test_missing_or_repeated_timing_report(self):
        report = 'AVAILABILITY {"detected_ms": 1, "resumed_ms": 2, "verified_write_ms": 3}'
        self.assertEqual(availability_report(report), report)
        for output in ("", report + "\n" + report):
            with self.assertRaisesRegex(RuntimeError, "one availability report"):
                availability_report(output)

    def test_timings_must_be_finite_positive_and_ordered(self):
        for detected, resumed, verified in ((0, 2, 3), (2, 1, 3), (1, 3, 3), (True, 2, 3), (1, 2, float("inf"))):
            values = dict(detected_ms=detected, resumed_ms=resumed, verified_write_ms=verified)
            with self.subTest(values=values), self.assertRaisesRegex(RuntimeError, "invalid availability"):
                availability_report("AVAILABILITY " + json.dumps(values))
