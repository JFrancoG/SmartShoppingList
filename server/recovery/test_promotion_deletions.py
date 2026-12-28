"""A promotion must carry the same unconfirmed job and already confirmed prefix."""
from datetime import datetime, timedelta, timezone
import unittest
from uuid import uuid4

from archive import Blocked
from promotion_deletions import pending_digest
from witness_recovery import proof


class PromotionDeletionTests(unittest.TestCase):
    def setUp(self):
        origin = str(uuid4())
        start = datetime(2026, 12, 28, tzinfo=timezone.utc)
        self.rows = [(n, uuid4(), start + timedelta(seconds=n)) for n in (2, 3)]
        self.index = dict(records=[dict(source=origin)], active=proof(origin, self.rows[:1], 2, floor=1).hex())
        self.jobs = [(self.rows[1][1], uuid4())]
        self.confirmed = [self.rows[0][:2]]
        self.original = self.digest()

    def digest(self):
        return pending_digest(self.index, self.rows, self.jobs, self.confirmed)

    def test_same_account_different_operation_changes_proof(self):
        self.jobs[0] = (self.jobs[0][0], uuid4())
        self.assertNotEqual(self.digest(), self.original)

    def test_retimestamping_changes_proof(self):
        n, user, when = self.rows[1]
        self.rows[1] = (n, user, when + timedelta(microseconds=1))
        self.assertNotEqual(self.digest(), self.original)

    def test_different_catalog_changes_proof(self):
        self.index["records"][0]["base"] = "different"
        self.assertNotEqual(self.digest(), self.original)

    def test_missing_job(self):
        self.jobs.clear()
        with self.assertRaisesRegex(Blocked, "different pending account"):
            self.digest()

    def test_duplicate_job(self):
        self.jobs.append(self.jobs[0])
        with self.assertRaisesRegex(Blocked, "different pending account"):
            self.digest()

    def test_wrong_job_owner(self):
        self.jobs[0] = (uuid4(), self.jobs[0][1])
        with self.assertRaisesRegex(Blocked, "different pending account"):
            self.digest()

    def test_early_confirmation(self):
        self.confirmed.append(self.rows[1][:2])
        with self.assertRaisesRegex(Blocked, "wrong confirmation boundary"):
            self.digest()

    def test_lost_prior_confirmation(self):
        self.confirmed.clear()
        with self.assertRaisesRegex(Blocked, "wrong confirmation boundary"):
            self.digest()

    def test_missing_tail(self):
        self.rows.pop()
        with self.assertRaisesRegex(Blocked, "incomplete deletion history"):
            self.digest()

    def test_changed_prior_acceptance_even_with_matching_confirmation(self):
        n, _, when = self.rows[0]
        self.rows[0] = (n, uuid4(), when)
        self.confirmed = [self.rows[0][:2]]
        with self.assertRaisesRegex(Blocked, "changed original deletion"):
            self.digest()
