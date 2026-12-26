"""Block reuse of an old data directory and unsafe interruption of the promoted writer."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from archive import Blocked, publish
from origin_loss import seed_standby
from redundancy import interrupt


class RebuildGuardTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "target"
        self.target.mkdir(mode=0o700)
        self.replacement = self.root / "replacement"
        self.control = self.enterContext(patch("redundancy.control"))
        self.instance = self.enterContext(patch("redundancy.source_instance", return_value=b"writer"))
        publish(self.root / "writer.pin", b"writer")
        publish(self.root / "replacement.pin", b"standby")

    def refuse_seed(self, reason):
        writer = Mock()
        with patch("origin_loss.isolated"), self.assertRaisesRegex(Blocked, reason):
            seed_standby(writer, self.target, self.replacement, role="replacement_stream", name="sl54p")
        writer.execute.assert_not_called()

    def test_existing_directory_is_preserved(self):
        self.replacement.mkdir(mode=0o700)
        data = self.replacement / "db"
        publish(data, b"existing data")
        self.refuse_seed("standby must be empty")
        self.assertEqual(data.read_bytes(), b"existing data")

    def test_replacement_cannot_alias_the_writer(self):
        self.replacement.symlink_to(self.target, target_is_directory=True)
        self.refuse_seed("unsafe permissions")

    def test_missing_receipt_prevents_interruption(self):
        with self.assertRaises(FileNotFoundError):
            interrupt(self.root)
        self.control.assert_not_called()

    def test_changed_writer_is_not_stopped(self):
        publish(self.root / "protected-receipt", b"confirmed")
        self.instance.return_value = b"other"
        with self.assertRaisesRegex(Blocked, "writer changed"):
            interrupt(self.root)
        self.control.assert_not_called()

    def test_live_writer_cannot_prove_recovery(self):
        publish(self.root / "protected-receipt", b"confirmed")
        (self.target / "db").mkdir(mode=0o700)
        publish(self.target / "db/postmaster.pid", b"123")
        with self.assertRaisesRegex(Blocked, "writer still running"):
            interrupt(self.root)
        self.control.assert_called_once_with(self.target, "stop")
