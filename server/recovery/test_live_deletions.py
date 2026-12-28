"""Authenticated checkpoints must survive rotation without accepting gaps or rewriting history."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from archive import Blocked, DAY, LIFETIME, publish
from coordinated_retention import rotation
from live_deletions import check_history, commitment
from pitr_archive import Repository
from test_wal_rotation import generation, segment
from wal_rotation import CUT, classify
from witness_recovery import proof


class LiveDeletionTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in ("control", "keys"):
            (root / folder).mkdir(mode=0o700)
        publish(root / "control/system", b"42")
        publish(root / "keys/recovery.key", os.urandom(32))
        self.repo = Repository(root)
        origin = str(uuid4())
        start = datetime(2026, 12, 1, tzinfo=timezone.utc)
        self.old = (1, uuid4(), start)
        self.rows = [(n, uuid4(), start + timedelta(seconds=n + 2)) for n in (2, 3, 4)]
        bases = [generation(2, LIFETIME), generation(5, DAY), generation(8, 1)]
        for base, cursor in zip(bases, (0, 1, 1), strict=True):
            base.update(source=origin, last=cursor, floor=cursor)
        self.index = dict(start=segment(1), records=bases, coordinated=True,
                          active=proof(origin, self.rows[:1], 2, floor=1).hex())
        self.index["pins"] = dict.fromkeys(classify(self.index, CUT - 1).keep, "digest")
        for last in (3, 4):
            self.repo.save(f"deletions.{last}", commitment(self.index, self.rows[:last - 1], last), ("control",))

    def test_only_the_original_generation_expires(self):
        plan = rotation(self.index, CUT + 2, self.old, *self.rows)
        self.assertEqual(plan.retire, {"base." + segment(2), segment(2) + ".00000028.backup",
                                       *(segment(n) for n in range(1, 5))})

    def test_cleanup_rejects_an_incomplete_suffix(self):
        with self.assertRaisesRegex(Blocked, "incomplete retention inventory"):
            rotation(self.index, CUT, self.old, self.rows[0], self.rows[2])

    def test_matching_shorter_histories_cannot_authorize_recovery(self):
        with self.assertRaisesRegex(Blocked, "incomplete deletion history"):
            check_history(self.repo, self.index, self.rows[:2], 4)

    def test_repeated_account_cannot_replace_a_new_request(self):
        _, user, when = self.rows[1]
        with self.assertRaisesRegex(Blocked, "repeated deletion"):
            check_history(self.repo, self.index, [*self.rows[:2], (4, user, when)], 4)

    def test_cannot_rewrite_the_original_pending_account(self):
        self.rows[0] = (2, uuid4(), self.rows[0][2])
        with self.assertRaisesRegex(Blocked, "changed original deletion"):
            check_history(self.repo, self.index, self.rows, 4, accepting=True)

    def test_a_later_confirmation_cannot_renew_earlier_retention(self):
        n, user, when = self.rows[1]
        self.rows[1] = (n, user, when + timedelta(microseconds=1))
        with self.assertRaisesRegex(Blocked, "changed earlier confirmation"):
            check_history(self.repo, self.index, self.rows, 4, accepting=True)

    def test_same_cursor_different_final_account(self):
        self.rows[2] = (4, uuid4(), self.rows[2][2])
        with self.assertRaisesRegex(Blocked, "changed deletion confirmation"):
            check_history(self.repo, self.index, self.rows, 4)

    def test_valid_history_for_another_catalog_is_refused(self):
        self.index["pins"][segment(6)] = "other"
        with self.assertRaisesRegex(Blocked, "changed earlier confirmation"):
            check_history(self.repo, self.index, self.rows, 4)

    def test_later_receipt_cannot_replace_missing_previous_confirmation(self):
        self.repo.path("control", "deletions.3").unlink()
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            check_history(self.repo, self.index, self.rows, 4)

    def test_swapped_checkpoint_files_do_not_authorize_recovery(self):
        self.repo.path("control", "deletions.4").replace(self.repo.path("control", "deletions.3"))
        with self.assertRaisesRegex(Blocked, "archive authentication failed"):
            check_history(self.repo, self.index, self.rows, 4)
