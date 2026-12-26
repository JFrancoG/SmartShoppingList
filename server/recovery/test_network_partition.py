"""A broken probe, stale identity or missing controller cannot establish isolation."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import psycopg

from archive import Blocked
from network_partition import fenced, rejected


class PartitionGuardTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.connect = self.enterContext(patch("network_partition.connect"))

    def test_loss_of_connectivity_is_not_a_fence(self):
        for error in ("timeout expired", "No such file or directory", "password authentication failed"):
            with self.subTest(error=error):
                self.connect.side_effect = psycopg.OperationalError(error)
                with self.assertRaisesRegex(Blocked, "unconfirmed rejection"):
                    rejected(self.root)

    def test_old_writer_still_reachable(self):
        with self.assertRaisesRegex(Blocked, "old writer admitted"):
            rejected(self.root)

    @patch("network_partition.source_instance", return_value=b"later")
    def test_old_fence_cannot_authorize_a_new_boot(self, _):
        with self.assertRaisesRegex(Blocked, "primary changed"):
            fenced(self.root, b"earlier")
        self.connect.assert_not_called()

    @patch("network_partition.source_instance", return_value=b"same")
    def test_control_path_unavailable(self, _):
        self.connect.side_effect = psycopg.OperationalError("controller offline")
        with self.assertRaisesRegex(Blocked, "control unavailable"):
            fenced(self.root, b"same")
        self.connect.assert_called_once_with(self.root / "source", "postgres", via=self.root / "control")
