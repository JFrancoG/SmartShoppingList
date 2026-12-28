"""A private HTTP peer observes requests and the client store at each network boundary."""
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
from socketserver import UnixStreamServer
import tempfile
import threading
import unittest
from uuid import uuid4

from cryptography.exceptions import InvalidTag

from archive import Blocked
from client_restart import RestartingAccount
from http_deletions import SocketHTTP
from deletion_client import Pending, recover, submit


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self):
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.calls.append((self.command, self.path, self.headers.get("Authorization"),
                                  json.loads(data) if data else None))
        status, body, retry = self.server.reply(self.path)
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if retry:
            self.send_header("Retry-After", retry)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    do_GET = do_POST = respond


class RestartTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        self.client = SocketHTTP(root / "promoted.sock")
        self.client.control = root / "control"
        self.subject = str(uuid4())
        self.device = RestartingAccount(self.client, dict(subject=self.subject, token="one", other="two"), 3)
        self.pending = Pending(self.device.home, self.subject)
        self.receipt = dict(operationId=str(uuid4()), statusSecret="fixture-only")
        self.record = dict(self.receipt, revision="v1")
        self.accepted = dict(operationId=self.receipt["operationId"], status="accepted", appleRevocationOutcome=None)
        self.unavailable = dict(code="service_unavailable", message="El servicio no está disponible temporalmente.",
                                requestId=str(uuid4()))

    def serve(self, reply):
        server = self.enterContext(UnixStreamServer(str(self.client.path), Peer))
        server.calls = []
        server.reply = reply
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server.calls

    def save(self):
        self.pending.save(self.record, submitted=False)
        self.pending.save(self.record, submitted=True)

    def rejected(self, error):
        with self.assertRaises(error):
            recover(self.client, self.pending)
        self.assertEqual(self.device.cache.read_bytes(), b"synthetic local data")

    def test_receipt_precedes_challenge_and_submitted_flag_precedes_delete(self):
        observed = []

        def reply(path):
            if path.endswith("/deletion-preview"):
                return 200, dict(revision="revision"), None
            if path.endswith("/deletion-challenges"):
                observed.append(self.pending.load(submitted=False))
                return 201, dict(id=str(uuid4()), nonce="nonce"), None
            if path.endswith("/deletions/status"):
                return 200, dict(self.accepted, operationId=observed[0]["operationId"], status="prepared"), None
            if path.endswith("/deletion-session-status"):
                return 200, dict(deletionAccepted=False), None
            observed.append(self.pending.load())
            return 503, self.unavailable, "1"

        calls = self.serve(reply)
        with self.device.accept() as child:
            self.device.stopped(child)
        self.assertEqual(observed, [calls[1][3], calls[1][3]])
        self.assertEqual(set(observed[0]), {"operationId", "statusSecret", "revision"})
        self.assertEqual(calls[-1][1], "/v1/account/deletions")
        self.assertEqual(sum(call[1] == "/v1/account/deletions" for call in calls), 1)
        self.assertEqual(str(self.device.operation), calls[-1][3]["operationId"])
        self.assertNotIn(observed[0]["statusSecret"].encode(), self.pending.path.read_bytes())

    def test_fresh_processes_query_only_and_clear_once(self):
        self.save()
        self.device.original = self.device.fingerprint()
        replies = iter([(503, self.unavailable, "1"), (200, self.accepted, None), (200, self.accepted, None)])
        calls = self.serve(lambda _: next(replies))
        for expected in ("pending", "cleared", "already cleared"):
            self.device.reopen(expected)
        self.assertEqual(calls, [("POST", "/v1/account/deletions/status", None, self.receipt)] * 3)
        self.assertFalse(self.device.cache.exists())

    def test_storage_failure_prevents_even_preparation(self):
        self.pending.key.mkdir()
        calls = self.serve(lambda _: (200, dict(revision="revision"), None))
        with self.assertRaises(FileExistsError):
            submit(self.client, self.pending, self.device.credentials, True)
        self.assertEqual([call[1] for call in calls], ["/v1/account/deletion-preview"])

    def test_missing_receipt_never_contacts_the_server(self):
        self.save()
        self.pending.path.unlink()
        calls = self.serve(lambda _: (200, self.accepted, None))
        self.rejected(FileNotFoundError)
        self.assertEqual(calls, [])

    def test_missing_device_key_cannot_regenerate_a_receipt(self):
        self.save()
        self.pending.key.unlink()
        calls = self.serve(lambda _: (200, self.accepted, None))
        self.rejected(FileNotFoundError)
        self.assertFalse(self.pending.key.exists())
        self.assertEqual(calls, [])

    def test_prepared_operation_is_not_an_uncertain_submission(self):
        self.pending.save(self.record, submitted=False)
        self.rejected(Blocked)

    def test_preparation_cannot_be_overwritten(self):
        self.save()
        with self.assertRaises(FileExistsError):
            self.pending.save(dict(self.record, operationId=str(uuid4())), submitted=False)
        self.assertEqual(self.pending.load(), self.record)

    def test_different_operation_before_submission_is_rejected(self):
        self.pending.save(self.record, submitted=False)
        with self.assertRaises(Blocked):
            self.pending.save(dict(self.record, operationId=str(uuid4())), submitted=True)

    def test_other_account_cannot_resume(self):
        self.save()
        self.pending = Pending(self.device.home, str(uuid4()))
        self.rejected(InvalidTag)

    def test_truncated_receipt_preserves_local_data(self):
        self.save()
        self.pending.path.write_bytes(self.pending.path.read_bytes()[:-1])
        self.rejected(InvalidTag)

    def test_publicly_readable_receipt_is_rejected(self):
        self.save()
        self.pending.path.chmod(0o644)
        self.rejected(Blocked)

    def test_ambiguous_status_does_not_authorize_cleanup(self):
        self.save()
        original = self.pending.path.read_bytes()
        responses = [(200, dict(self.accepted, operationId=str(uuid4())), None),
                     (200, dict(self.accepted, status="prepared"), None),
                     (200, dict(self.accepted, status="cancelled"), None),
                     (202, self.accepted, None), (401, {}, None), (404, {}, None),
                     (503, self.unavailable, None), (503, dict(self.unavailable, code="wrong"), "1")]
        replies = iter(responses)
        calls = self.serve(lambda _: next(replies))
        for status, body, retry in responses:
            with self.subTest(status=status, state=body.get("status"), retry=retry):
                self.rejected(Blocked)
                self.assertEqual(self.pending.path.read_bytes(), original)
        self.assertEqual(len(calls), len(responses))
