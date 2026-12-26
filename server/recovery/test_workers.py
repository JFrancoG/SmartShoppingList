"""Refuse handoff evidence with the wrong job, worker, checkpoint or entitlement."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from archive import Blocked, publish
from reconcile import fingerprint
from workers import check_claims, check_late_reply, check_notification, check_pending, check_purge


class WorkerEvidenceTests(unittest.TestCase):
    def test_old_pool_or_wrong_destination_cannot_take_over(self):
        claims = [("old", "blue", False), ("new", "green", True)]
        for caller in ("blue", "other"):
            with self.subTest(caller=caller), self.assertRaisesRegex(Blocked, "wrong retry owner"):
                check_claims(claims + [("old", caller, False)], "blue", "green", 3)

    def test_retry_cannot_purge_again_or_change_jobs(self):
        claims = [("old", "blue", False), ("new", "green", True)]
        for row in (("old", "green", True), ("new", "green", False)):
            with self.subTest(row=row), self.assertRaisesRegex(Blocked, "repeated purge"):
                check_claims(claims + [row], "blue", "green", 3)

    def test_only_one_deletion_by_the_destination_matches_the_claim(self):
        db = MagicMock()
        for rows in ([], [("blue", True)], [("green", None)], [("green", True), ("green", True)]):
            db.execute.return_value.fetchall.return_value = rows
            with self.subTest(rows=rows), self.assertRaisesRegex(Blocked, "one purge by destination"):
                check_purge(db, "green")

    def test_missing_retry_material_or_lingering_lease_blocks_recovery(self):
        db = MagicMock()
        for row in ((False, False, True, True, True, 0), (False, True, True, True, True, 1),
                    (True, True, True, True, True, 1), (False, False, True, False, True, 1)):
            db.execute.return_value.fetchall.return_value = [row]
            with self.subTest(row=row), self.assertRaisesRegex(Blocked, "revocation state"):
                check_pending(db, False)

    def test_late_write_stops_before_advancing_the_retry_clock(self):
        db = MagicMock()
        with tempfile.TemporaryDirectory() as name, patch("workers.inventory", return_value={"jobs": "changed"}):
            root = Path(name)
            publish(root / "pending.pin", fingerprint({"jobs": "pending"}))
            with self.assertRaisesRegex(Blocked, "late worker changed data"):
                check_late_reply(root, db)
        db.execute.assert_not_called()

    def test_duplicate_notification_or_missing_entitlement_cannot_pass(self):
        db = MagicMock()
        for rows in ([], [(2, 1, 1, True)], [(1, 2, 1, True)], [(1, 1, 2, True)], [(1, 1, 1, False)]):
            db.execute.return_value.fetchall.return_value = rows
            with self.subTest(rows=rows), self.assertRaisesRegex(Blocked, "notification or entitlement"):
                check_notification(db)
