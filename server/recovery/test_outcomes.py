"""Refuse to certify reconciliation across an unverified restart or changed inventory."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archive import Blocked, publish
from outcomes import restart, verify


class OutcomeGuardTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.checkpoint = self.enterContext(patch("outcomes.checkpoint", return_value=b"pending"))
        self.control = self.enterContext(patch("outcomes.control"))
        self.enterContext(patch("outcomes.connect"))
        self.identity = self.enterContext(patch("outcomes.identity", return_value=b"123/2"))
        publish(self.root / "resumed.pin", b"123/1")

    def test_incomplete_pending_state_prevents_restart(self):
        self.checkpoint.side_effect = Blocked("pending")
        with self.assertRaisesRegex(Blocked, "pending"):
            restart(self.root)
        self.control.assert_not_called()

    def test_same_process_or_different_cluster_cannot_prove_restart(self):
        for boot in (b"123/1", b"456/2"):
            with self.subTest(boot=boot), self.assertRaisesRegex(Blocked, "wrong writer restart"):
                self.identity.return_value = boot
                restart(self.root)
        self.assertFalse((self.root / "outcomes-boot").exists())

    def test_pending_inventory_must_survive_restart(self):
        self.checkpoint.side_effect = [b"before", b"changed"]
        with self.assertRaisesRegex(Blocked, "pending results changed"):
            restart(self.root)
        self.assertFalse((self.root / "outcomes-boot").exists())

    def test_missing_first_pass_cannot_prove_reconciliation(self):
        publish(self.root / "outcomes-boot", b"123/2")
        with self.assertRaises(FileNotFoundError):
            verify(self.root)
        self.assertFalse((self.root / "outcomes-verified").exists())

    def test_duplicate_effect_on_second_pass_blocks_success(self):
        publish(self.root / "outcomes-boot", b"123/2")
        publish(self.root / "settled.pin", b"settled")
        self.checkpoint.return_value = b"changed"
        with self.assertRaisesRegex(Blocked, "reconciliation drift"):
            verify(self.root)
        self.assertFalse((self.root / "outcomes-verified").exists())
