"""A previous complete receipt prefix cannot authorize the next job."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from archive import Blocked
from interrupted_deletion import match_cut
from receipt_continuity import recovery_cut


class InterruptedDeletionTests(unittest.TestCase):
    def test_only_the_expected_cut_is_released(self):
        match_cut(2, (2, b"matching"), (2, b"matching"))
        for position in [0, 1, 3]:
            with self.subTest(position=position), self.assertRaisesRegex(Blocked, "unexpected receipt position"):
                match_cut(2, (position, b"old"), (position, b"old"))

    def test_empty_stores_cannot_authorize_a_job(self):
        with self.assertRaisesRegex(Blocked, "unexpected receipt position"):
            match_cut(0, (0, b"empty"), (0, b"empty"))

    def test_neither_side_may_lag(self):
        for external, local in [(1, 2), (2, 1)]:
            with self.subTest(external=external), self.assertRaisesRegex(Blocked, "unexpected receipt position"):
                match_cut(2, (external, b"history"), (local, b"history"))

    def test_equal_counts_do_not_imply_the_same_accounts(self):
        with self.assertRaisesRegex(Blocked, "different witness history"):
            match_cut(2, (2, b"witness"), (2, b"writer"))

    def test_live_writer_prevents_recovery_before_reading_any_store(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "source").mkdir()
            with self.assertRaisesRegex(Blocked, "publisher still present"):
                recovery_cut(root, None, None, 3)

    def test_quarantine_survives_a_new_attempt(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "control").mkdir()
            (root / "control/quarantined").touch()
            with self.assertRaisesRegex(Blocked, "recovery quarantined"):
                recovery_cut(root, None, None, 3)
