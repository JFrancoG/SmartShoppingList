"""Both synchronized slots and both durable application positions must fit on the standby."""
from decimal import Decimal
import unittest

from archive import Blocked
from joint_handoff import RECEIPTS, WITNESS, require_coverage


class JointCoverageTests(unittest.TestCase):
    def setUp(self):
        # pg_lsn subtraction returns numeric. A slot can legitimately trail its subscriber.
        self.slots = {WITNESS: Decimal(100), RECEIPTS: Decimal(92)}
        self.origins = {WITNESS: Decimal(110), RECEIPTS: Decimal(115)}

    def test_equal_or_later_physical_replay_covers_distinct_positions(self):
        for replay in (115, 150):
            require_coverage(self.slots, self.origins, Decimal(replay))

    def test_each_failover_slot_is_required(self):
        for name in self.slots:
            with self.subTest(name=name), self.assertRaisesRegex(Blocked, "missing failover slot"):
                require_coverage({name: self.slots[name]}, self.origins, 150)

    def test_each_durable_origin_is_required(self):
        for name in self.origins:
            with self.subTest(name=name), self.assertRaisesRegex(Blocked, "missing failover slot"):
                require_coverage(self.slots, {name: self.origins[name]}, 150)

    def test_same_number_of_unrelated_slots_cannot_replace_receipts(self):
        unrelated = {WITNESS: 110, "other": 115}
        with self.assertRaisesRegex(Blocked, "missing failover slot"):
            require_coverage(unrelated, unrelated, 150)

    def test_replay_covering_slots_only_is_insufficient(self):
        with self.assertRaisesRegex(Blocked, "incomplete physical replay"):
            require_coverage(self.slots, self.origins, 114)

    def test_either_subscriber_ahead_blocks_promotion(self):
        for name in self.origins:
            with self.subTest(name=name), self.assertRaisesRegex(Blocked, "incomplete physical replay"):
                require_coverage(self.slots, {**self.origins, name: 151}, 150)

    def test_either_slot_ahead_blocks_promotion(self):
        for name in self.slots:
            with self.subTest(name=name), self.assertRaisesRegex(Blocked, "incomplete physical replay"):
                require_coverage({**self.slots, name: 151}, self.origins, 150)

    def test_unknown_or_uninitialized_positions_fail_closed(self):
        for position in (None, 0, -1):
            for name in self.slots:
                with self.subTest(name=name, position=position):
                    with self.assertRaisesRegex(Blocked, "incomplete physical replay"):
                        require_coverage({**self.slots, name: position}, self.origins, 150)
                    with self.assertRaisesRegex(Blocked, "incomplete physical replay"):
                        require_coverage(self.slots, {**self.origins, name: position}, 150)
            with self.assertRaisesRegex(Blocked, "incomplete physical replay"):
                require_coverage(self.slots, self.origins, position)
