"""Small two-timeline archives. Exercise both vaults and the one-vault disaster path."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from archive import Blocked, DAY, LIFETIME, publish
from live_promotion import decision, verify
from pitr_archive import append_live
from promotion_archive import HISTORY, PromotionRepository, archive_child, attestation
from test_promotion_archive import segment
from test_wal_rotation import generation
from vault import VAULTS
from wal_rotation import CUT, classify, remove_prefix, rotation_intent


class LivePromotionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in (*VAULTS, "control", "keys", "target/db/pg_wal"):
            (self.root / folder).mkdir(mode=0o700, parents=True)
        publish(self.root / "control/system", b"42")
        publish(self.root / "keys/recovery.key", os.urandom(32))
        self.repo = PromotionRepository(self.root)
        for module in ("pitr_archive", "promotion_archive", "wal_rotation", "live_promotion"):
            self.enterContext(patch(module + ".SIZE", 16))
        rows = [generation(2, LIFETIME), generation(5, DAY), generation(8, 1)]
        for row in rows:
            row.update(segment_size=16, early_lsn="0/91")
        index = dict(start=segment(1, 1), records=rows, pins={})
        self.plan = classify(index, CUT)
        for name in self.plan.keep | self.plan.retire:
            data = hashlib.sha256(name.encode()).digest()[:16]
            self.repo.save(name, data)
            index["pins"][name] = hashlib.sha256(data).hexdigest()
        self.receipt = json.dumps(index).encode()
        self.control("receipt", self.receipt)
        self.control("successor", hashlib.sha256(self.receipt).digest())
        self.control("rotation", rotation_intent(self.receipt, self.plan))
        remove_prefix(self.repo, "vault_a", self.plan)
        for i in (11, 12):
            append_live(self.repo, segment(1, i), bytes([i]) * 16)
        self.record = dict(rows[-1], end=segment(1, 12), ack="0/D2", fork="0/D8",
                           child_end=segment(2, 15), late_lsn="0/F2")
        self.control("promotion", attestation(self.record))
        self.archive(HISTORY, b"1\t0/D8\tpromotion\n")
        for i in (13, 14, 15):
            self.archive(segment(2, i), bytes([i]) * 16)

    def archive(self, name, data):
        publish(self.root / "target/db/pg_wal" / name, data)
        archive_child(self.root, name, live=True)

    def control(self, name, data):
        self.repo.save(name, data, ("control",))

    def check(self, **options):
        return verify(self.repo, self.receipt, self.plan, self.record, **options)

    def test_exact_replay_excludes_expired_prefix_and_partial(self):
        self.archive(segment(1, 13) + ".partial", bytes(16))
        self.assertEqual(self.check(retiring=True), [*(segment(1, i) for i in range(8, 13)),
                                                     HISTORY, *(segment(2, i) for i in range(13, 16))])

    def test_unfinished_vault_blocks_evidence_release(self):
        with self.assertRaisesRegex(Blocked, "inventory"):
            self.check()

    def test_partial_never_substitutes_for_first_child(self):
        self.archive(segment(1, 13) + ".partial", bytes(16))
        self.repo.path("vault_b", segment(2, 13)).unlink()
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            self.check(retiring=True)

    def test_missing_shared_parent_in_first_vault(self):
        self.repo.path("vault_a", segment(1, 6)).unlink()
        with self.assertRaisesRegex(Blocked, "inventory"):
            self.check(retiring=True)

    def test_different_branch_point(self):
        self.record["fork"] = "0/D7"
        with self.assertRaisesRegex(Blocked, "unconfirmed branch"):
            self.check(retiring=True)

    def test_foreign_successor(self):
        self.record["base"] = self.plan.bases[0]
        with self.assertRaisesRegex(Blocked, "different successor"):
            self.check(retiring=True)

    def test_missing_parent_tail_proof(self):
        self.repo.path("control", "tail.2").unlink()
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            self.check(retiring=True)

    def test_same_replacement_in_both_vaults_disagrees_with_publisher(self):
        name = segment(2, 14)
        for folder in VAULTS:
            self.repo.path(folder, name).unlink()
        self.repo.save(name, bytes(16))
        with self.assertRaisesRegex(Blocked, "wrong promoted proof"):
            self.check(retiring=True)

    def test_unsealed_rotation_cannot_publish_new_segments(self):
        self.repo.path("control", "rotation").unlink()
        name = segment(2, 16)
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            self.archive(name, bytes(16))
        self.assertFalse(any(self.repo.path(folder, name).exists() for folder in VAULTS))

    def test_different_retry_cannot_repopulate_either_vault(self):
        name = segment(2, 14)
        for folder in VAULTS:
            self.repo.path(folder, name).unlink()
        (self.root / "target/db/pg_wal" / name).unlink()
        with self.assertRaisesRegex(Blocked, "different promoted retry"):
            self.archive(name, bytes(16))
        self.assertFalse(any(self.repo.path(folder, name).exists() for folder in VAULTS))

    def test_new_unaccounted_segment(self):
        self.archive(segment(2, 16), bytes(16))
        with self.assertRaisesRegex(Blocked, "inventory"):
            self.check(retiring=True)

    def test_old_publisher_cannot_coexist(self):
        (self.root / "source").mkdir(mode=0o700)
        with self.assertRaisesRegex(Blocked, "old publisher present"):
            archive_child(self.root, HISTORY, live=True)

    def test_parent_decision_cannot_release_promoted_evidence(self):
        remove_prefix(self.repo, "vault_b", self.plan)
        self.control("release", rotation_intent(self.receipt, self.plan))
        with self.assertRaisesRegex(Blocked, "different release"):
            self.check()

    def test_release_tied_to_final_child_position(self):
        remove_prefix(self.repo, "vault_b", self.plan)
        self.control("release", decision(self.receipt, self.plan, self.record))
        self.record["late_lsn"] = "0/F1"
        with self.assertRaisesRegex(Blocked, "different release"):
            self.check()

    def test_one_vault_requires_completed_release(self):
        remove_prefix(self.repo, "vault_b", self.plan)
        shutil.rmtree(self.root / "vault_a")
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            self.check(recovery=True)
        self.control("release", decision(self.receipt, self.plan, self.record))
        self.assertIn(HISTORY, self.check(recovery=True))

    def test_proof_missing_after_loss(self):
        remove_prefix(self.repo, "vault_b", self.plan)
        self.control("release", decision(self.receipt, self.plan, self.record))
        shutil.rmtree(self.root / "vault_a")
        self.repo.path("control", "proof." + HISTORY).unlink()
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            self.check(recovery=True)
