"""Refuse incomplete deletion histories and changes to the subscriber contract."""
import unittest
from uuid import uuid4

from archive import Blocked
from witness_handoff import check_rows, check_subscription


class WitnessHistoryTests(unittest.TestCase):
    def setUp(self):
        self.origin, self.first, self.second = uuid4(), uuid4(), uuid4()
        self.rows = [(1, self.first), (2, self.second)]
        self.digest = check_rows(self.origin, 2, 0, self.rows, 2)

    def test_history_export_preserves_original_digest(self):
        exported = [[n, str(account)] for n, account in self.rows]
        self.assertEqual(self.digest, check_rows(str(self.origin), 2, 0, exported, 2))

    def test_same_cursor_does_not_prove_same_accounts_or_origin(self):
        for origin, rows in [(uuid4(), self.rows), (self.origin, [(1, self.second), (2, self.first)]),
                             (self.origin, [(1, uuid4()), (2, self.second)])]:
            self.assertNotEqual(self.digest, check_rows(origin, 2, 0, rows, 2))

    def test_refuse_gap_reordering_duplicate_or_extra_position(self):
        for rows in [self.rows[1:], self.rows[::-1], [(1, self.first), (1, self.second)],
                     self.rows + [(3, uuid4())]]:
            with self.assertRaisesRegex(Blocked, "incomplete"):
                check_rows(self.origin, 2, 0, rows, 2)

    def test_refuse_pruned_or_stale_cursor(self):
        for last, floor in [(1, 0), (2, 1), (3, 0)]:
            with self.assertRaisesRegex(Blocked, "incomplete"):
                check_rows(self.origin, last, floor, self.rows, 2)

    def test_two_positions_must_describe_different_deletions(self):
        with self.assertRaisesRegex(Blocked, "repeated"):
            check_rows(self.origin, 2, 0, [(1, self.first), (2, self.first)], 2)


class SubscriptionTests(unittest.TestCase):
    row = (100, True, True, "on", "loss_witness", ["loss_events"], ["acceptances", "cursor_state"])

    def test_identity_survives_disable_but_not_recreation(self):
        identity = check_subscription([self.row], True)
        self.assertEqual(identity, check_subscription([(100, False, *self.row[2:])], False))
        self.assertNotEqual(identity, check_subscription([(101, *self.row[1:])], True))

    def test_only_one_subscription_in_the_expected_state(self):
        for rows, enabled in [([], True), ([self.row] * 2, True), ([self.row], False)]:
            with self.assertRaisesRegex(Blocked, "unexpected subscription"):
                check_subscription(rows, enabled)

    def reject_change(self, index, value):
        row = (*self.row[:index], value, *self.row[index + 1:])
        with self.assertRaisesRegex(Blocked, "unexpected subscription"):
            check_subscription([row], True)

    def test_require_failover_and_durable_apply(self):
        self.reject_change(2, False)
        self.reject_change(3, "off")

    def test_reject_replacement_slot_and_unexpected_publications(self):
        self.reject_change(4, "replacement")
        self.reject_change(5, ["loss_events", "extra"])

    def test_both_original_tables_must_be_ready(self):
        for relations in [["acceptances"], ["acceptances", None], ["other", "cursor_state"],
                          ["acceptances", "cursor_state", "extra"]]:
            self.reject_change(6, relations)
