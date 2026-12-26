"""Refuse incomplete process, lease, rotation and deletion evidence."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock
from uuid import uuid4

from archive import Blocked
from identity import Host, Session, check_deletion, check_grant, check_processes, expire


class IdentityEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.process = MagicMock()
        self.node = Host(self.directory, self.process)
        self.db = MagicMock()
        self.session = Session("account", "fixture", uuid4(), datetime.now(timezone.utc))

    def test_in_process_pair_or_reused_pid_cannot_prove_restart(self):
        for pids in ((11, 11), (11, 12, 11), (11, 12, 12), (11, 12, 0)):
            with self.subTest(pids=pids), self.assertRaisesRegex(Blocked, "independent processes"):
                check_processes(*pids)

    def test_unrelated_exit_or_missing_crash_acknowledgement_is_not_a_crash(self):
        for code, confirmed in ((1, False), (0, True)):
            with self.subTest(code=code):
                self.process.wait.return_value = code
                if confirmed:
                    (self.directory / "crashing").touch()
                with self.assertRaisesRegex(Blocked, "acknowledge"):
                    self.node.crash(MagicMock())
                (self.directory / "crash").unlink()

    def test_crash_requires_disconnect_without_http_response(self):
        self.process.wait.return_value = 1
        (self.directory / "crashing").touch()
        with self.assertRaisesRegex(Blocked, "received a response"):
            self.node.crash(MagicMock())

    def test_lost_reservation_cannot_be_aged_by_the_coordinator(self):
        self.db.execute.return_value.rowcount = 0
        with self.assertRaisesRegex(Blocked, "validation changed"):
            expire(self.db, self.session, uuid4())

    def test_recovery_rejects_extended_expiry_lost_uncertainty_or_wrong_key(self):
        expiry = self.session.expiry
        for row in (("v1", True, False, False, expiry, True), ("v2", False, False, False, expiry, True),
                    ("v2", True, False, False, expiry + timedelta(seconds=1), True),
                    ("v2", True, False, False, expiry, False)):
            self.db.execute.return_value.fetchall.return_value = [row]
            with self.subTest(row=row), self.assertRaisesRegex(Blocked, "unexpected grant"):
                check_grant(self.db, self.session, "v2", uncertain=True)

    def test_revoked_grant_does_not_prove_its_session_was_closed(self):
        self.db.execute.return_value.fetchall.return_value = [("v1", False, True, False, self.session.expiry, True)]
        with self.assertRaisesRegex(Blocked, "unexpected grant"):
            check_grant(self.db, self.session, "v1", revoked=True)

    def test_purge_or_manual_review_cannot_confirm_provider_revocation(self):
        node = MagicMock()
        for state, outcome in (("data_deleted", None), ("completed", "manual_action_required")):
            node.request.return_value = {"status": state, "appleRevocationOutcome": outcome}
            with self.subTest(state=state), self.assertRaisesRegex(Blocked, "receipt incomplete"):
                check_deletion(node, {})
