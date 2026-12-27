"""A recovery point cannot outlive the deletion evidence needed to make it safe."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archive import Blocked, DAY, LIFETIME
from coordinated_retention import check_restores, rotation
from test_wal_rotation import generation, segment
from wal_rotation import CUT, classify, rotation_intent


class CoordinatedRetentionTests(unittest.TestCase):
    def setUp(self):
        rows = [generation(2, LIFETIME), generation(5, DAY), generation(8, 1)]
        for row, cursor in zip(rows, (0, 1, 1), strict=True):
            row.update(source="origin", last=cursor, floor=cursor)
        self.index = dict(start=segment(1), records=rows, coordinated=True)
        self.index["pins"] = dict.fromkeys(classify(self.index, CUT - 1).keep, "digest")
        self.first = (1, "old", datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.second = (2, "pending", self.first[2] + timedelta(seconds=10))

    def plan(self, now=CUT):
        return rotation(self.index, now, self.first, self.second)

    def test_exact_cut_preserves_shared_wal(self):
        with self.assertRaisesRegex(Blocked, "two live replacements"):
            self.plan(CUT - 1)
        plan = self.plan()
        self.assertEqual(plan, self.plan(CUT + 1))
        self.assertTrue({segment(i) for i in range(5, 11)} <= plan.keep)
        self.assertTrue({segment(i) for i in range(1, 5)} <= plan.retire)

    def test_backup_age_alone_cannot_advance_deletion_expiry(self):
        self.index["records"][0].update(created=1, original=1)
        with self.assertRaisesRegex(Blocked, "wrong expiry boundary"):
            self.plan(CUT - 1)

    def test_pending_event_at_its_deadline_blocks_rotation(self):
        with self.assertRaisesRegex(Blocked, "unresolved deletion"):
            self.plan(CUT + 10)

    def test_one_live_copy_is_insufficient(self):
        self.index["records"][1]["original"] = 1
        with self.assertRaisesRegex(Blocked, "two live replacements"):
            self.plan()

    def test_unrelated_or_dependent_generation(self):
        for row in self.index["records"][1:]:
            for changes in (dict(source="other"), dict(last=0, floor=0), dict(floor=0), dict(last=2)):
                with patch.dict(row, changes), self.assertRaisesRegex(Blocked, "wrong recovery boundary"):
                    self.plan()

    def test_missing_position_cannot_prove_the_cut(self):
        self.second = (3, "pending", self.second[2])
        with self.assertRaisesRegex(Blocked, "incomplete retention inventory"):
            self.plan()

    def test_unknown_or_missing_dependencies(self):
        for name in (segment(1), segment(8), "base." + segment(5)):
            with patch.dict(self.index["pins"]), self.assertRaisesRegex(Blocked, "untracked"):
                del self.index["pins"][name]
                self.plan()
        self.index["pins"]["extra"] = "digest"
        with self.assertRaisesRegex(Blocked, "untracked"):
            self.plan()

    def test_new_catalog_cannot_resume_previous_decision(self):
        self.assertNotEqual(rotation_intent(b"first", self.plan()), rotation_intent(b"second", self.plan()))

    def test_promotion_requires_separate_authorization(self):
        self.index["fork"] = "unexpected"
        with self.assertRaisesRegex(Blocked, "multi-timeline"):
            self.plan()

    def test_restore_in_progress_or_wrong_proof_blocks_release(self):
        with tempfile.TemporaryDirectory() as root:
            class Fixture:
                def read(self, folder, name):
                    return b"unrelated"

            repo = Fixture()
            repo.root = Path(root)
            target = repo.root / "target"
            target.mkdir(mode=0o700)
            with self.assertRaisesRegex(Blocked, "unverified replacement"):
                check_restores(repo, b"catalog")
            for name in ("db", "wal"):
                (target / name).mkdir()
                with self.assertRaisesRegex(Blocked, "restore in progress"):
                    check_restores(repo, b"catalog")
                (target / name).rmdir()
