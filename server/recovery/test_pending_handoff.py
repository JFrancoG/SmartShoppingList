"""A post-promotion operation must match the request made before the writer disappeared."""
import unittest
from uuid import uuid4

from archive import Blocked
from pending_handoff import job_proof


class PendingHandoffTests(unittest.TestCase):
    def setUp(self):
        self.job, self.account = uuid4(), uuid4()
        self.prepared = [self.job, self.account, "hash", ["a", "b"], 0, None]
        self.accepted = [self.job, self.account, "hash", ["b", "a"], 2, self.account]
        self.original = job_proof([self.prepared], False)

    def test_exact_operation_survives_unordered_sessions(self):
        self.assertEqual(self.original, job_proof([self.accepted], True))

    def test_missing_or_ambiguous_candidate(self):
        for rows in ([], [self.accepted, self.accepted]):
            with self.assertRaisesRegex(Blocked, "ambiguous operation"):
                job_proof(rows, True)

    def test_different_operation_secret_or_session_changes_proof(self):
        for index, value in [(0, uuid4()), (2, "other"), (3, ["a", "c"])]:
            row = self.accepted.copy()
            row[index] = value
            self.assertNotEqual(self.original, job_proof([row], True))

    def test_different_account_with_consistent_event_changes_proof(self):
        self.accepted[1] = self.accepted[5] = uuid4()
        self.assertNotEqual(self.original, job_proof([self.accepted], True))

    def test_missing_or_wrong_witness_account(self):
        for value in (None, uuid4()):
            self.accepted[5] = value
            with self.assertRaisesRegex(Blocked, "different acceptance"):
                job_proof([self.accepted], True)

    def test_sessions_must_be_distinct_present_and_complete(self):
        for values in (["a"], ["a", "a"], ["a", ""], ["a", "b", "c"]):
            self.accepted[3] = values
            with self.assertRaisesRegex(Blocked, "invalid operation"):
                job_proof([self.accepted], True)

    def test_incomplete_revocation(self):
        for value in (0, 1):
            self.accepted[4] = value
            with self.assertRaisesRegex(Blocked, "different acceptance"):
                job_proof([self.accepted], True)

    def test_already_accepted_operation_cannot_be_pinned_as_prepared(self):
        with self.assertRaisesRegex(Blocked, "different acceptance"):
            job_proof([self.accepted], False)
