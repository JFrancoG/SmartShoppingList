"""Identity, independent checkpoints and original event times in the witness recovery lab."""
from datetime import datetime, timedelta, timezone
import unittest
from uuid import uuid4

from archive import Blocked
from witness_recovery import check_candidate, check_prefix, proof, require_confirmation


class RecoveryEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.origin, self.user = uuid4(), uuid4()
        self.event = datetime(2026, 12, 27, 1, 2, 3, 456789, tzinfo=timezone.utc)
        self.rows = [(1, self.user, self.event)]
        self.confirmed = proof(self.origin, self.rows, 1)

    def test_same_instant_across_postgres_session_time_zones(self):
        local = self.event.astimezone(timezone(timedelta(hours=1)))
        self.assertEqual(self.confirmed, proof(self.origin, [(1, self.user, local)], 1))

    def test_reseed_cannot_reset_retention_age(self):
        later = self.event + timedelta(microseconds=1)
        self.assertNotEqual(self.confirmed, proof(self.origin, [(1, self.user, later)], 1))

    def test_same_cursor_different_account_or_origin(self):
        self.assertNotEqual(self.confirmed, proof(uuid4(), self.rows, 1))
        self.assertNotEqual(self.confirmed, proof(self.origin, [(1, uuid4(), self.event)], 1))

    def test_missing_first_or_last_acceptance(self):
        for rows in [self.rows, [(2, uuid4(), self.event)], []]:
            with self.assertRaisesRegex(Blocked, "incomplete deletion history"):
                proof(self.origin, rows, 2)

    def test_no_session_dependent_interpretation_for_naive_time(self):
        with self.assertRaisesRegex(Blocked, "ambiguous event time"):
            proof(self.origin, [(1, self.user, self.event.replace(tzinfo=None))], 1)

    def test_new_history_must_extend_previous_checkpoint(self):
        rows = self.rows + [(2, uuid4(), self.event)]
        check_prefix(self.origin, rows, self.confirmed)
        for previous in [b"", proof(uuid4(), self.rows, 1), proof(self.origin, rows, 2)]:
            with self.assertRaisesRegex(Blocked, "previous confirmation changed"):
                check_prefix(self.origin, rows, previous)

    def test_higher_cursor_cannot_self_certify(self):
        latest = proof(self.origin, self.rows + [(2, uuid4(), self.event)], 2)
        with self.assertRaisesRegex(Blocked, "unconfirmed history"):
            require_confirmation(latest, self.confirmed)

    def test_repeated_account(self):
        with self.assertRaisesRegex(Blocked, "repeated deletion"):
            proof(self.origin, self.rows + [(2, self.user, self.event)], 2)


class CandidateTests(unittest.TestCase):
    def test_same_cluster_needs_new_boot_and_original_subscription(self):
        check_candidate(b"12/10", b"12/20", b"100", b"100", replacement=False)
        with self.assertRaisesRegex(Blocked, "replaced subscription"):
            check_candidate(b"12/10", b"12/20", b"100", b"101", replacement=False)

    def test_wrong_cluster_or_old_boot_cannot_claim_restart(self):
        for candidate in [b"13/20", b"12/10"]:
            with self.assertRaisesRegex(Blocked, "not a restart"):
                check_candidate(b"12/10", candidate, b"100", b"100", replacement=False)

    def test_old_cluster_cannot_return_as_replacement(self):
        with self.assertRaisesRegex(Blocked, "old witness returned"):
            check_candidate(b"12/10", b"12/20", b"100", b"101", replacement=True)

    def test_new_cluster_can_reuse_a_numeric_subscription_oid(self):
        check_candidate(b"12/10", b"13/20", b"100", b"100", replacement=True)
