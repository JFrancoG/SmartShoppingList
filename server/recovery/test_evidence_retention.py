"""Refuse incomplete evidence, unsafe paths and expiry without coverage."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from archive import Blocked
from evidence_retention import AGE, check_files, retirement_floor
from witness_handoff import check_rows


class RetentionTests(unittest.TestCase):
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    expired = now - timedelta(days=14)
    tick = timedelta(microseconds=1)

    def test_exact_boundary_with_newer_backup(self):
        rows = [(1, self.expired, True), (2, self.expired + self.tick, True)]
        self.assertEqual(AGE, timedelta(days=14))
        self.assertEqual(retirement_floor(0, 2, rows, self.now - self.tick, [2]), 0)
        self.assertEqual(retirement_floor(0, 2, rows, self.now, [2]), 1)

    def test_resume_from_verified_floor_keeps_pending_suffix(self):
        rows = [(2, self.expired, True), (3, self.now, False)]
        self.assertEqual(retirement_floor(1, 3, rows, self.now, [3, 2]), 2)

    def test_all_remaining_backups_must_cover_expiring_position(self):
        with self.assertRaisesRegex(Blocked, "backup needs deletion"):
            retirement_floor(0, 1, [(1, self.expired, True)], self.now, [1, 0])

    def test_unknown_or_impossible_backup_inventory(self):
        for cuts in ([], [0], [1, 3]):
            with self.assertRaisesRegex(Blocked, "missing recovery coverage"):
                retirement_floor(1, 2, [(2, self.expired, True)], self.now, cuts)

    def test_unresolved_even_if_old_and_covered(self):
        for status in (False, None):
            with self.assertRaisesRegex(Blocked, "unresolved deletion"):
                retirement_floor(0, 1, [(1, self.expired, status)], self.now, [1])

    def test_clock_reversal_cannot_skip_unexpired_position(self):
        rows = [(1, self.now, True), (2, self.expired, True)]
        with self.assertRaisesRegex(Blocked, "noncontiguous expiry"):
            retirement_floor(0, 2, rows, self.now, [2])

    def test_future_or_ambiguous_time(self):
        for instant in (self.now + self.tick, self.expired.replace(tzinfo=None)):
            with self.assertRaisesRegex(Blocked, "invalid event time"):
                retirement_floor(0, 1, [(1, instant, True)], self.now, [1])

    def test_inventory_must_be_contiguous(self):
        for positions in ([2], [1], [1, 1], [2, 1]):
            with self.assertRaisesRegex(Blocked, "incomplete retention inventory"):
                retirement_floor(0, 2, [(i, self.now, True) for i in positions], self.now, [2])

    def test_nonzero_floor_needs_independent_confirmation(self):
        with self.assertRaisesRegex(Blocked, "incomplete deletion history"):
            check_rows("origin", 2, 1, [(2, "account")], 2)
        with self.assertRaisesRegex(Blocked, "repeated deletion"):
            check_rows("origin", 3, 1, [(2, "a"), (3, "a")], 3, expected_floor=1)
        self.assertNotEqual(check_rows("origin", 1, 1, [], 1, expected_floor=1),
                            check_rows("origin", 0, 0, [], 0))


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / "version"
        self.directory.mkdir(mode=0o700)
        self.path = self.directory / "history.enc"
        self.path.touch(mode=0o600)
        check_files(self.directory, ["history.enc"])

    def test_unexpected_and_missing_files(self):
        for names in ([], ["history.enc", "other"]):
            with self.assertRaisesRegex(Blocked, "unexpected recovery files"):
                check_files(self.directory, names)
        self.assertTrue(self.path.is_file())

    def test_untracked_hard_link(self):
        (self.directory.parent / "other").hardlink_to(self.path)
        with self.assertRaisesRegex(Blocked, "linked recovery file"):
            check_files(self.directory, ["history.enc"])

    def test_symlink_in_place_of_history(self):
        target = self.path.rename(self.directory.parent / "other")
        self.path.symlink_to(target)
        with self.assertRaisesRegex(Blocked, "unsafe permissions"):
            check_files(self.directory, ["history.enc"])
        self.assertTrue(target.is_file())
