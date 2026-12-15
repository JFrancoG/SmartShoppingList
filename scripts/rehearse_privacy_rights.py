"""Local synthetic exercise only. No account, mailbox, network or filesystem access."""
import calendar
import json
import unittest
from datetime import date, datetime, timedelta, timezone


def anniversary(day, months):
    """Internal calendar checkpoint, before manual holiday and time-zone review."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


NOW = datetime(2026, 12, 15, 10, tzinfo=timezone.utc)
ACK = "Solicitud recibida. Revisaremos el alcance y la verificación necesaria."


class Exercise:
    """One synthetic case. Strings stand in for trusted server-side session facts."""
    def __init__(self):
        self.sessions = {"first": ("test", "A"), "second": ("test", "B"),
                         "other-environment": ("live", "A")}
        self.profile = {"display_name": "Alicia de prueba", "grant": "SECRET"}
        self.items = [
            {"name": ("A", "Pan"), "quantity": ("B", "PRIVATE_QTY")},
            {"name": ("B", "PRIVATE_NAME"), "quantity": ("A", "2")},
            {"name": (None, "UNKNOWN"), "quantity": (None, "UNKNOWN")},
        ]
        self.audit = []
        self.pending = None
        self.restricted = False
        self.verified = False
        self.version = 0

    def receive(self, sender, text):
        self.audit.append(("D-01", NOW.date(), "received", anniversary(NOW.date(), 1)))
        return ACK

    def check(self, session):
        if self.sessions.get(session) != ("test", "A"):
            raise PermissionError

    def confirm_in_session(self, session, case, explicit):
        self.check(session)
        if case != "D-01" or not explicit:
            raise PermissionError
        self.verified = True

    def prepare(self, session, right):
        self.check(session)
        if not self.verified or right not in ("access", "portability"):
            raise PermissionError
        # Narrow sample. Unknown authorship and data about A supplied by B require review.
        items = [{k: value for k, (author, value) in row.items()
                  if k in ("name", "quantity") and author == "A"} for row in self.items]
        result = {"display_name": self.profile["display_name"], "items": list(filter(bool, items))}
        if right == "access":
            result["membership"] = "member"
            result["review"] = "partial sample"
        self.version += 1
        self.pending = (self.version, NOW + timedelta(hours=24), json.dumps(result))
        return self.version

    def collect(self, session, version, now=NOW):
        self.check(session)
        if not self.pending or version != self.pending[0]:
            raise PermissionError
        _, expiry, data = self.pending
        self.pending = None
        if now >= expiry:
            raise PermissionError
        self.audit.append(("D-01", now.date(), "collected"))
        return data

    def change(self, session, name):
        self.check(session)
        if not self.verified or self.restricted:
            raise PermissionError
        self.profile["display_name"] = name
        self.pending = None
        self.audit.append(("D-01", NOW.date(), "corrected"))


class PrivacyRights(unittest.TestCase):
    def setUp(self):
        self.case = Exercise()

    def prepare(self, right="access"):
        self.case.confirm_in_session("first", "D-01", True)
        return self.case.prepare("first", right)

    def test_neutral_receipt_minimal_register(self):
        a = self.case.receive("fake@example.invalid", "PRIVATE")
        b = self.case.receive("absent@example.invalid", "unknown")
        self.assertEqual(a, b)
        self.assertEqual(self.case.audit, [("D-01", NOW.date(), "received", date(2027, 1, 15))] * 2)

    def test_mail_and_case_alone_cannot_authorise(self):
        self.case.receive("fake@example.invalid", "D-01")
        for session, case, consent in [("second", "D-01", True), ("first", "D-02", True),
                                       ("first", "D-01", False), (None, "D-01", True)]:
            with self.assertRaises(PermissionError):
                self.case.confirm_in_session(session, case, consent)
        with self.assertRaises(PermissionError):
            self.case.prepare("first", "access")
        with self.assertRaises(PermissionError):
            self.case.change("second", "Impostor")
        self.assertIsNone(self.case.pending)

    def test_access_filtered_by_field_and_one_use(self):
        version = self.prepare()
        for session in ("second", "other-environment", None):
            with self.assertRaises(PermissionError):
                self.case.collect(session, version)
        data = json.loads(self.case.collect("first", version))
        self.assertEqual(data, {"display_name": "Alicia de prueba", "membership": "member",
                                "review": "partial sample", "items": [{"name": "Pan"}, {"quantity": "2"}]})
        with self.assertRaises(PermissionError):
            self.case.collect("first", version)

    def test_portability_separate_scope(self):
        version = self.prepare("portability")
        self.assertEqual(json.loads(self.case.collect("first", version)),
                         {"display_name": "Alicia de prueba", "items": [{"name": "Pan"}, {"quantity": "2"}]})

    def test_expiry_and_revocation(self):
        version = self.prepare()
        with self.assertRaises(PermissionError):
            self.case.collect("first", version, NOW + timedelta(hours=24))
        self.assertIsNone(self.case.pending)
        version = self.prepare()
        del self.case.sessions["first"]
        with self.assertRaises(PermissionError):
            self.case.collect("first", version)

    def test_restriction_correction_and_obsolete_copy(self):
        version = self.prepare()
        self.case.restricted = True
        with self.assertRaises(PermissionError):
            self.case.change("first", "Cambio")
        self.assertEqual(self.case.profile["display_name"], "Alicia de prueba")
        self.case.restricted = False  # Simulated review completed and prior notice given.
        self.case.change("first", "Alicia corregida")
        with self.assertRaises(PermissionError):
            self.case.collect("first", version)
        data = self.case.collect("first", self.prepare())
        self.assertEqual(json.loads(data)["display_name"], "Alicia corregida")
        self.assertNotIn("Alicia", repr(self.case.audit))

    def test_deadlines_from_receipt(self):
        receipt = date(2028, 1, 31)
        self.assertEqual(anniversary(receipt, 1), date(2028, 2, 29))
        self.assertEqual(anniversary(receipt, 3), date(2028, 4, 30))
        self.assertEqual(anniversary(date(2027, 1, 31), 1), date(2027, 2, 28))

    def test_support_cleanup_preserves_control_and_unknown_provider_window(self):
        closed = date(2026, 12, 18)
        limit = anniversary(closed, 12)
        self.assertEqual(limit, date(2027, 12, 18))
        locations = {key: {"D-01", "CONTROL"} for key in
                     ("inbox", "sent", "attachment", "trash", "client", "export")}
        for records in locations.values():
            records.discard("D-01")
        self.assertTrue(all(records == {"CONTROL"} for records in locations.values()))
        def within_limit(removed, recovery_days):
            return recovery_days is not None and removed + timedelta(days=recovery_days) <= limit
        self.assertFalse(within_limit(closed, None))
        self.assertFalse(within_limit(limit, 30))
        self.assertTrue(within_limit(limit - timedelta(days=30), 30))


if __name__ == "__main__":
    unittest.main(verbosity=2)
