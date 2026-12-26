"""The fault injector must fail closed even if the primary changes under it."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archive import Blocked, publish
from origin_loss import lose, source_instance


class LossGuardTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "source"
        self.data = self.source / "db"
        self.data.mkdir(parents=True, mode=0o700)
        self.pid = self.data / "postmaster.pid"
        self.enterContext(patch.dict(os.environ, SL_PORT="5432"))
        self.stop = self.enterContext(patch("origin_loss.control"))
        publish(self.pid, f"123\n{self.data}\n100\n5432\n".encode())
        publish(self.root / "source.pin", source_instance(self.source))
        publish(self.root / "standby.pin", b"standby")
        publish(self.root / "client-receipt", b"receipt")

    def test_reused_pid_after_restart(self):
        publish(self.pid, f"123\n{self.data}\n101\n5432\n".encode(), replace=True)
        with self.assertRaisesRegex(Blocked, "primary changed"):
            lose(self.root)
        self.stop.assert_not_called()

    def test_missing_receipt(self):
        (self.root / "client-receipt").unlink()
        with self.assertRaises(FileNotFoundError):
            lose(self.root)
        self.stop.assert_not_called()

    def test_stop_without_exit_cannot_remove_data(self):
        with self.assertRaisesRegex(Blocked, "still running"):
            lose(self.root)
        self.stop.assert_called_once_with(self.source, "stop")
        self.assertTrue(self.pid.is_file())
