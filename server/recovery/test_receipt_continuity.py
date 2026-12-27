"""The witness and the independent receipt subscriber must agree at the same cut."""
from datetime import datetime, timedelta, timezone
import hashlib
import unittest
from uuid import UUID, uuid4

from archive import Blocked
from receipt_continuity import verify


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.origin = UUID(int=1)
        self.header = (self.origin, 2, 0)
        self.when = datetime(2026, 12, 27, 11, 0, 0, 7, tzinfo=timezone.utc)
        self.events = [(1, UUID(int=2), self.when), (2, UUID(int=3), self.when)]
        # Literal wire values. Do not derive the reference strings with the verifier.
        self.proofs = [
            (1, self.origin, hashlib.sha256(
                b"00000000-0000-0000-0000-000000000001/1/00000000-0000-0000-0000-000000000002/"
                b"2026-12-27T11:00:00.000007").digest()),
            (2, self.origin, hashlib.sha256(
                b"00000000-0000-0000-0000-000000000001/2/00000000-0000-0000-0000-000000000003/"
                b"2026-12-27T11:00:00.000007").digest()),
        ]

    def check(self, *, events=None, proofs=None, header=None):
        return verify(str(self.origin).encode(), self.header if header is None else header,
                      self.events if events is None else events, self.proofs if proofs is None else proofs)

    def test_equal_timestamps_are_ordered_by_position(self):
        self.assertEqual(len(self.check()), 32)
        with self.assertRaisesRegex(Blocked, "misplaced"):
            self.check(proofs=self.proofs[::-1])

    def test_two_time_zones_represent_same_event(self):
        local = self.when.astimezone(timezone(timedelta(hours=1)))
        self.assertEqual(self.check(), self.check(events=[(1, UUID(int=2), local), self.events[1]]))

    def test_an_unconfirmed_suffix_or_a_gap_cannot_restore(self):
        for proofs in [[], self.proofs[:-1], self.proofs[1:]]:
            with self.assertRaisesRegex(Blocked, "receipt gap"):
                self.check(proofs=proofs)

    def test_receipt_ahead_of_witness(self):
        with self.assertRaisesRegex(Blocked, "receipt gap"):
            self.check(events=self.events[:1], header=(self.origin, 1, 0))

    def test_truncated_pair_with_later_cursor_is_refused(self):
        with self.assertRaisesRegex(Blocked, "incomplete"):
            self.check(events=self.events[:1], proofs=self.proofs[:1])

    def test_no_pruned_prefix_or_stale_cursor(self):
        for header in [(self.origin, 2, 1), (self.origin, 1, 0)]:
            with self.assertRaisesRegex(Blocked, "incomplete"):
                self.check(header=header)

    def test_other_cluster_cannot_supply_history_or_receipts(self):
        with self.assertRaisesRegex(Blocked, "wrong origin"):
            self.check(header=(uuid4(), 2, 0))
        with self.assertRaisesRegex(Blocked, "misplaced"):
            self.check(proofs=[(1, uuid4(), self.proofs[0][2]), self.proofs[1]])

    def test_duplicate_position_or_account(self):
        with self.assertRaisesRegex(Blocked, "misplaced"):
            self.check(proofs=[self.proofs[0]] * 2)
        with self.assertRaisesRegex(Blocked, "repeated deletion"):
            self.check(events=[self.events[0], (2, UUID(int=2), self.when)])

    def test_account_cannot_be_substituted_at_a_valid_position(self):
        with self.assertRaisesRegex(Blocked, "divergent"):
            self.check(events=[(1, uuid4(), self.when), self.events[1]])

    def test_retention_time_cannot_be_reset_or_ambiguous(self):
        for value, reason in [(self.when + timedelta(microseconds=1), "divergent"),
                              (self.when.replace(tzinfo=None), "ambiguous")]:
            with self.assertRaisesRegex(Blocked, reason):
                self.check(events=[(1, UUID(int=2), value), self.events[1]])

    def test_fingerprint_cannot_be_reused_at_another_position(self):
        with self.assertRaisesRegex(Blocked, "divergent"):
            self.check(proofs=[self.proofs[0], (2, self.origin, self.proofs[0][2])])
