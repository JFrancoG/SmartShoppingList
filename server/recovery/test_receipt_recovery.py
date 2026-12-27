"""The surviving writer and witness cannot bless their own new checkpoint."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import UUID

from archive import Blocked
from receipt_recovery import check_history, replacement, survivors
from witness_recovery import proof


class ReceiptRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.origin = UUID(int=1)
        instant = datetime(2026, 12, 27, 8, 0, 0, 5, tzinfo=timezone.utc)
        self.rows = [(1, UUID(int=2), instant), (2, UUID(int=3), instant)]
        self.sealed = proof(self.origin, self.rows, 2)

    def test_existing_checkpoint_survives_time_zone_conversion(self):
        local = [(n, user, time.astimezone(timezone(timedelta(hours=2)))) for n, user, time in self.rows]
        check_history(self.sealed, proof(self.origin, local, 2), self.sealed)

    def test_old_checkpoint_or_matching_rollback_is_insufficient(self):
        stale = proof(self.origin, self.rows[:1], 1)
        for arguments in [(stale, self.sealed, self.sealed), (self.sealed, stale, stale)]:
            with self.assertRaisesRegex(Blocked, "unconfirmed deletion history"):
                check_history(*arguments)

    def test_writer_and_witness_are_both_required(self):
        other = proof(UUID(int=4), self.rows, 2)
        for pair in [(other, self.sealed), (self.sealed, other), (other, other)]:
            with self.assertRaisesRegex(Blocked, "unconfirmed deletion history"):
                check_history(self.sealed, *pair)

    def test_reseed_cannot_reset_retention(self):
        later = [(n, user, when + timedelta(microseconds=1)) for n, user, when in self.rows]
        changed = proof(self.origin, later, 2)
        with self.assertRaisesRegex(Blocked, "unconfirmed deletion history"):
            check_history(self.sealed, changed, changed)

    def test_empty_or_truncated_confirmation_fails_closed(self):
        for value in [b"", self.sealed[:-1]]:
            with self.assertRaisesRegex(Blocked, "unconfirmed deletion history"):
                check_history(value, value, value)

    def test_matching_substitution_of_an_account_is_refused(self):
        altered = [self.rows[0], (2, UUID(int=5), self.rows[1][2])]
        other = proof(self.origin, altered, 2)
        with self.assertRaisesRegex(Blocked, "unconfirmed deletion history"):
            check_history(self.sealed, other, other)

    def test_restart_is_not_a_replacement(self):
        replacement(b"101/123", b"202/123")
        for identity in [b"101/123", b"101/456"]:
            with self.assertRaisesRegex(Blocked, "original receipt store returned"):
                replacement(b"101/123", identity)

    def test_incomplete_cluster_identities_are_refused(self):
        for identity in [b"", b"202", b"/123", b"202/", b"bad/123"]:
            with self.assertRaisesRegex(Blocked, "invalid receipt identity"):
                replacement(b"101/123", identity)

    def test_quarantine_prevents_automatic_rebuild(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            (root / "control").mkdir()
            (root / "control/quarantined").touch()
            with self.assertRaisesRegex(Blocked, "recovery quarantined"):
                survivors(root, None, None, self.sealed)
