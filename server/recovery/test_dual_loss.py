"""The survivor cannot stand in for the lost subscriber's last durable position or identity."""
from decimal import Decimal
import unittest

from archive import Blocked
from dual_loss import check_identity, check_positions
from joint_handoff import RECEIPTS, WITNESS


class DualLossTests(unittest.TestCase):
    def setUp(self):
        self.sealed = {WITNESS: 120, RECEIPTS: 130}
        self.slots = {WITNESS: Decimal(100), RECEIPTS: Decimal(110)}

    def test_replica_covers_survivor_and_lost_position(self):
        for survivor in self.sealed:
            check_positions(self.sealed, survivor, Decimal(135), self.slots, Decimal(135))
        self.assertEqual(self.sealed, {WITNESS: 120, RECEIPTS: 130})

    def test_missing_lost_position(self):
        for survivor in self.sealed:
            with self.assertRaisesRegex(Blocked, "missing pre-loss position"):
                check_positions({survivor: 120}, survivor, 135, self.slots, 140)

    def test_replay_must_cover_destroyed_store_even_if_both_slots_fit(self):
        with self.assertRaisesRegex(Blocked, "incomplete physical replay"):
            check_positions(self.sealed, WITNESS, 125, self.slots, 129)

    def test_survivor_cannot_regress_or_lose_its_origin(self):
        for survivor, sealed in self.sealed.items():
            for current in (None, 0, sealed - 1):
                with self.assertRaisesRegex(Blocked, "subscriber rolled back"):
                    check_positions(self.sealed, survivor, current, self.slots, 150)

    def test_replay_must_cover_new_survivor_progress(self):
        for survivor in self.sealed:
            with self.assertRaisesRegex(Blocked, "incomplete physical replay"):
                check_positions(self.sealed, survivor, 145, self.slots, 140)

    def test_rebuild_still_needs_both_slots(self):
        for survivor in self.sealed:
            with self.assertRaisesRegex(Blocked, "missing failover slot"):
                check_positions(self.sealed, survivor, 135, {survivor: 120}, 150)

    def test_new_cluster_can_share_a_start_time(self):
        check_identity(b"10/1.0", b"20/1.0", b"30/1.0")

    def test_restart_or_survivor_cannot_replace_the_lost_cluster(self):
        for system in (b"10", b"30"):
            with self.assertRaisesRegex(Blocked, "reused subscriber"):
                check_identity(b"10/1", system + b"/2", b"30/1")

    def test_missing_cluster_identity(self):
        for identity in (b"", b"10", b"10/", b"x/1", b"0/1"):
            with self.assertRaisesRegex(Blocked, "invalid cluster identity"):
                check_identity(b"11/1", identity, b"12/2")
