"""Client-side rejection cases for the private HTTP promotion drill."""
import unittest
from uuid import uuid4

from archive import Blocked
from http_deletions import check_response, check_signal, check_status


class HTTPDeletionTests(unittest.TestCase):
    def setUp(self):
        self.error = dict(code="service_unavailable", message="El servicio no está disponible temporalmente.",
                          requestId=str(uuid4()))
        self.receipt = dict(operationId=str(uuid4()), statusSecret="fixture-only")
        self.accepted = dict(operationId=self.receipt["operationId"], status="accepted", appleRevocationOutcome=None)

    def test_local_acceptance_must_not_escape(self):
        with self.assertRaisesRegex(Blocked, "expected HTTP 503"):
            check_response(202, 503, "1", self.accepted)

    def test_generic_database_failure_is_not_admission_evidence(self):
        with self.assertRaisesRegex(Blocked, "unexpected unavailable response"):
            check_response(503, 503, None, self.error)

    def test_unauthorized_session_is_not_a_retry_instruction(self):
        with self.assertRaisesRegex(Blocked, "expected HTTP 503"):
            check_response(401, 503, "1", dict(code="invalid_session"))

    def test_unknown_error_cannot_replace_the_retry_contract(self):
        with self.assertRaisesRegex(Blocked, "unexpected unavailable response"):
            check_response(503, 503, "1", dict(self.error, code="invalid_request"))

    def test_error_must_not_expose_status_secret(self):
        with self.assertRaisesRegex(Blocked, "unexpected unavailable response"):
            check_response(503, 503, "1", dict(self.error, **self.receipt))

    def test_different_operation_even_with_expected_state(self):
        with self.assertRaisesRegex(Blocked, "different private status"):
            check_status(dict(self.accepted, operationId=str(uuid4())), self.receipt, "accepted")

    def test_cancellation_cannot_undo_acceptance(self):
        with self.assertRaisesRegex(Blocked, "different private status"):
            check_status(dict(self.accepted, status="cancelled"), self.receipt, "accepted")

    def test_private_status_must_not_include_account(self):
        with self.assertRaisesRegex(Blocked, "different private status"):
            check_status(dict(self.accepted, userId=str(uuid4())), self.receipt, "accepted")

    def test_prepared_session_cannot_clear_local_data(self):
        with self.assertRaisesRegex(Blocked, "wrong session signal"):
            check_signal(dict(deletionAccepted=True), False)

    def test_session_requires_literal_boolean(self):
        with self.assertRaisesRegex(Blocked, "wrong session signal"):
            check_signal(dict(deletionAccepted=1), True)

    def test_unrelated_error_is_not_proof_of_revocation(self):
        with self.assertRaisesRegex(Blocked, "unexpected retry rejection"):
            check_response(401, 401, None, dict(code="invalid_request"))

    def test_crossed_secret_must_return_not_found(self):
        with self.assertRaisesRegex(Blocked, "wrong receipt rejection"):
            check_response(404, 404, None, dict(code="unknown_endpoint"))
