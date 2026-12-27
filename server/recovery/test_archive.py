import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid

from cryptography.exceptions import InvalidTag

from archive import Archives, Blocked, keygen


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        paths = {name: root / name for name in ("SL_KEYS", "SL_BACKUPS", "SL_HISTORY")}
        for path in paths.values():
            path.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {k: str(v) for k, v in paths.items()}))
        self.now = 1800000000
        self.clock = self.enterContext(patch("archive.time.time", return_value=self.now))
        keygen()
        self.store = self.enterContext(Archives())
        self.header = dict(source="A", last=2, time=self.now)
        self.name = self.store.save_snapshot(self.header, b"PGDMP marker")
        self.account = uuid.uuid4()
        self.history = dict(time=self.now, source="A", floor=1, last=3,
                            rows=[[2, str(uuid.uuid4())], [3, str(self.account)]])
        self.store.write(self.store.journal, self.history)

    def test_rebuild_blocks_restore_even_with_a_retention_override(self):
        marker = self.store.history / ".rebuilding"
        marker.touch(mode=0o600)
        self.store.lock.close()
        for resume in (False, True):
            with self.assertRaisesRegex(Blocked, "subscriber recovery pending"):
                Archives(resume_retention=resume)
        marker.unlink()
        with Archives() as verified:
            self.assertEqual(verified.read(verified.journal), (self.history, b""))

    def test_interrupted_retirement_blocks_regular_archive_access(self):
        marker = self.store.history / ".retiring"
        marker.touch(mode=0o600)
        self.store.lock.close()
        with self.assertRaisesRegex(Blocked, "retention interrupted"):
            Archives()
        with Archives(resume_retention=True) as cleanup:
            self.assertEqual(cleanup.read(cleanup.journal), (self.history, b""))
        self.assertTrue(marker.exists())

    def test_retention_uses_authenticated_time_and_only_managed_files(self):
        other = self.store.backups / "important.snapshot"
        other.write_bytes(b"untouched")
        self.clock.return_value += 14 * 86400 - 1
        self.store.prune()
        self.store.snapshot(self.name)
        new = self.store.save_snapshot(dict(self.header, time=self.clock.return_value), b"PGDMP new")
        self.clock.return_value += 1
        (self.store.backups / self.name).touch()
        with self.assertRaises(Blocked):
            self.store.snapshot(self.name)
        self.store.prune()
        self.assertFalse((self.store.backups / self.name).exists())
        self.assertTrue((self.store.backups / new).exists())
        self.assertEqual(other.read_bytes(), b"untouched")

    def test_monitor_requires_recent_backup_even_with_current_history(self):
        self.clock.return_value += 25 * 3600
        self.store.write(self.store.journal, dict(self.history, time=self.clock.return_value))
        with self.assertRaisesRegex(Blocked, "missing daily"):
            self.store.monitor("A:3")

    def test_checkpoint_age_threshold(self):
        self.clock.return_value += 7199
        self.store.monitor("A:3")
        self.clock.return_value += 1
        with self.assertRaisesRegex(Blocked, "missed checkpoint"):
            self.store.monitor("A:3")

    def test_only_subsequent_acceptances_apply(self):
        self.assertEqual(self.store.coverage(self.header, "A:3"), [self.account])
        for bad in (dict(source="B"), dict(last=0), dict(last=4), dict(time=self.now+1)):
            with self.subTest(bad=bad), self.assertRaises(Blocked):
                self.store.coverage(dict(self.header, **bad), "A:3")

    def test_authenticated_duplicate_or_truncated_history_blocks_restore(self):
        for rows in [self.history["rows"][:1], self.history["rows"][1:] * 2]:
            self.store.write(self.store.journal, dict(self.history, rows=rows))
            with self.assertRaisesRegex(Blocked, "journal gap"):
                self.store.coverage(self.header, "A:3")

    def test_ciphertext_cannot_be_substituted_or_pruned_by_filename(self):
        first = self.store.backups / self.name
        self.assertNotIn(b"PGDMP marker", first.read_bytes())
        self.assertNotIn(str(self.account).encode(), self.store.journal.read_bytes())
        renamed = first.rename(first.with_name("a" * 32 + ".snapshot"))
        self.clock.return_value += 31 * 86400
        with self.assertRaises(InvalidTag):
            self.store.prune()
        self.assertTrue(renamed.exists())

    def test_key_is_private_and_never_overwritten(self):
        key = Path(os.environ["SL_KEYS"]) / "recovery.key"
        original = key.read_bytes()
        with self.assertRaises(FileExistsError):
            keygen()
        self.assertEqual(key.read_bytes(), original)
        key.chmod(0o644)
        with self.assertRaises(Blocked):
            Archives()

    def test_concurrent_writer_is_blocked(self):
        with self.assertRaises(BlockingIOError):
            Archives()

    def test_stores_must_be_separate(self):
        with patch.dict(os.environ, SL_HISTORY=os.environ["SL_KEYS"]), self.assertRaises(Blocked):
            Archives()
