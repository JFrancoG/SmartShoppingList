"""Negative controls for the lab's handover, backend identity and client measurements."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from archive import Blocked
from ci_rehearsals import EVIDENCE, run, traffic_report
from traffic import backend, pause, stage


class TrafficTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = MagicMock()
        self.generation = uuid4()

    def test_inflight_request_prevents_changing_the_generation(self):
        self.db.execute.return_value.fetchone.return_value = (False,)
        with self.assertRaisesRegex(Blocked, "requests in flight"):
            stage(self.db, self.generation, "green")
        self.db.execute.assert_called_once()

    def test_rejected_transition_never_returns_a_new_permit(self):
        self.db.execute.return_value.fetchone.side_effect = [(True,), None]
        with self.assertRaisesRegex(Blocked, "unsafe route change"):
            stage(self.db, self.generation, "blue")

    def test_stale_pause_is_not_success(self):
        self.db.execute.return_value.rowcount = 0
        with self.assertRaisesRegex(Blocked, "stale pause"):
            pause(self.db, self.generation)

    def test_unknown_node_is_rejected_before_connection(self):
        with patch("traffic.LocalHTTP") as client, self.assertRaisesRegex(Blocked, "unknown upstream"):
            backend(self.root, "unknown", self.generation, {})
        client.assert_not_called()

    def test_successful_response_from_the_wrong_server_is_rejected(self):
        with patch("traffic.LocalHTTP") as client:
            response = client.return_value.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.getheader.return_value = "blue"
            with self.assertRaisesRegex(Blocked, "unexpected upstream"):
                backend(self.root, "green", self.generation, {})

    def test_ci_requires_timings_even_after_all_markers(self):
        directory = self.root / "recovery"
        directory.mkdir()
        (directory / "rehearse.sh").write_text("".join(f"echo '{line}'\n" for line in EVIDENCE["traffic"]))
        with self.assertRaisesRegex(RuntimeError, "one traffic report"):
            run(self.root, "traffic")

    def test_client_timings_must_be_complete_finite_and_ordered(self):
        record = 'TRAFFIC {"read_ms": 1.1, "receipt_ms": 2}'
        self.assertEqual(traffic_report(record), record)
        with self.assertRaisesRegex(RuntimeError, "one traffic report"):
            traffic_report(record + "\n" + record)
        for values in ({}, {"read_ms": 1}, {"read_ms": True, "receipt_ms": 2},
                       {"read_ms": 0, "receipt_ms": 2}, {"read_ms": 2, "receipt_ms": 1},
                       {"read_ms": 1, "receipt_ms": float("inf")}):
            with self.subTest(values=values), self.assertRaisesRegex(RuntimeError, "invalid traffic timings"):
                traffic_report("TRAFFIC " + json.dumps(values))
