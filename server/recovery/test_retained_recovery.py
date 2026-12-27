"""Authenticated boundaries and durable progress survive subscriber replacement."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest
from uuid import uuid4

from archive import Blocked
from retained_recovery import binding, check_slot
from witness_recovery import proof


class RetainedRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.origin = uuid4()
        self.user = uuid4()
        self.when = datetime(2026, 12, 27, 8, 30, tzinfo=timezone.utc)
        self.rows = [(2, self.user, self.when)]
        self.retained = proof(self.origin, self.rows, 2, floor=1)

    def test_nonzero_floor_requires_explicit_prior_confirmation(self):
        with self.assertRaisesRegex(Blocked, "incomplete deletion history"):
            proof(self.origin, self.rows, 2)

    def test_expired_event_cannot_reappear(self):
        with self.assertRaisesRegex(Blocked, "incomplete deletion history"):
            proof(self.origin, [(1, uuid4(), self.when), *self.rows], 2, floor=1)

    def test_replacement_cannot_renumber_or_skip_retained_event(self):
        for rows in ([], [(1, self.user, self.when)], [(3, self.user, self.when)]):
            with self.assertRaisesRegex(Blocked, "incomplete deletion history"):
                proof(self.origin, rows, 2, floor=1)

    def test_time_zone_can_change_but_retention_cannot_restart(self):
        local = self.when.astimezone(timezone(timedelta(hours=1)))
        self.assertEqual(self.retained, proof(self.origin, [(2, self.user, local)], 2, floor=1))
        later = local + timedelta(microseconds=1)
        self.assertNotEqual(self.retained, proof(self.origin, [(2, self.user, later)], 2, floor=1))

    def test_origin_and_account_remain_bound(self):
        self.assertNotEqual(self.retained, proof(uuid4(), self.rows, 2, floor=1))
        self.assertNotEqual(self.retained, proof(self.origin, [(2, uuid4(), self.when)], 2, floor=1))

    def test_empty_suffix_still_proves_the_retired_boundary(self):
        self.assertNotEqual(proof(self.origin, [], 2, floor=2), proof(self.origin, [], 1, floor=1))

    def test_slot_must_cover_the_pre_loss_position(self):
        for pos in (100, 101):
            check_slot([(Decimal(pos),)], 100)
        for rows in ([], [(None,)], [(99,)], [(100,), (101,)]):
            with self.assertRaisesRegex(Blocked, "missing or rewound slot"):
                check_slot(rows, 100)

    def test_empty_checkpoint_cannot_authorize_a_slot(self):
        with self.assertRaisesRegex(Blocked, "missing or rewound slot"):
            check_slot([(100,)], 0)

    def test_readmission_is_bound_to_cluster_subscription_and_connections(self):
        values = [b"123/456", b"42", b"active"]
        sealed = binding(*values)
        for i in range(len(values)):
            changed = values.copy()
            changed[i] += b"0"
            self.assertNotEqual(binding(*changed), sealed)
