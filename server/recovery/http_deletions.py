"""Contract 0.6 client for two private Vapor sockets. Synthetic sessions arrive only via stdin."""
from contextlib import closing, contextmanager
import json
import secrets
import select
import sys
import time
from uuid import UUID, uuid4

from archive import publish, require
from availability import LocalHTTP
from interrupted_deletion import interrupt_commit, wait_signal
import witness


def check_response(status, expected, retry, body):
    require(status == expected, f"expected HTTP {expected}, received {status}")
    if expected == 503:
        require(retry == "1" and set(body) == {"code", "message", "requestId"}
                and body["code"] == "service_unavailable"
                and body["message"] == "El servicio no está disponible temporalmente.",
                "unexpected unavailable response")
        require(str(UUID(body["requestId"])) == body["requestId"], "invalid error identifier")
    elif expected == 404:
        require(body.get("code") == "not_found", "wrong receipt rejection")
    elif expected == 401:
        require(body.get("code") == "invalid_session", "unexpected retry rejection")


def read_response(client, *, timing=None):
    with client.getresponse() as response:
        require(response.getheader("Content-Type", "").startswith("application/json"), "unexpected content type")
        data = response.read()
        if timing is not None:
            timing.finish(response)
        return response.status, response.getheader("Retry-After"), json.loads(data)


def receive(client, expected):
    status, retry, body = read_response(client)
    check_response(status, expected, retry, body)
    return body


def check_status(body, receipt, state):
    require(body == dict(operationId=receipt["operationId"], status=state, appleRevocationOutcome=None),
            "different private status")


def check_signal(body, expected):
    require(set(body) == {"deletionAccepted"} and body["deletionAccepted"] is expected, "wrong session signal")


def wait_for_receipt_lock(store):
    witness.wait_until(store, """
        SELECT EXISTS (SELECT FROM pg_stat_subscription s JOIN pg_locks l ON s.pid = l.pid
            WHERE s.subname = 'loss_receipts' AND NOT l.granted
              AND l.relation = 'local_history.receipts'::regclass)
    """)


class SessionProbe:
    def __init__(self, client, credentials):
        self.client = client
        self.credentials = credentials

    def sessions(self, accepted):
        for key in ("token", "other"):
            token = self.credentials[key]
            if accepted is None:
                self.client.request("deletion-session-status", token, {}, 503)
            else:
                check_signal(self.client.request("deletion-session-status", token, {}), accepted)


class Account(SessionProbe):
    def __init__(self, client, credentials):
        super().__init__(client, credentials)
        self.receipt = dict(operationId=str(uuid4()), statusSecret=secrets.token_urlsafe(32))

    def preview(self):
        impact = self.client.request("deletion-preview", self.credentials["token"])
        self.preparation = dict(self.receipt, revision=impact["revision"])

    def prepare(self):
        challenge = self.client.request("deletion-challenges", self.credentials["token"], self.preparation, 201)
        proof = self.credentials["subject"] + "|" + challenge["nonce"]
        self.payload = dict(self.preparation, challengeId=challenge["id"], identityToken=proof, authorizationCode=proof)
        check_status(self.client.request("deletions/status", body=self.receipt), self.receipt, "prepared")
        self.sessions(False)

    def withheld(self):
        for path in ("deletions/status", "deletions/cancel"):
            self.client.request(path, body=self.receipt, expected=503)
        self.sessions(None)

    def confirmed(self):
        for path in ("deletions/status", "deletions/cancel"):
            check_status(self.client.request(path, body=self.receipt), self.receipt, "accepted")
        self.sessions(True)
        self.client.request("deletions", self.credentials["token"], self.payload, 401)

    def accept(self):
        return self.client.send("deletions", self.credentials["token"], self.payload)


class SocketHTTP:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def send(self, path, token=None, body=None, *, hold=None, phase=None, timing=None):
        headers = {"Content-Type": "application/json", "X-SmartList-Contract": "0.6"}
        if phase is not None:
            headers["X-Lab-Phase"] = phase
        if hold:
            headers["X-Lab-Hold"] = hold
        if token:
            headers["Authorization"] = "Bearer " + token
        with closing(LocalHTTP(self.path)) as conn:
            data = None if body is None else json.dumps(body)
            if timing is not None:
                timing.dispatch()
            conn.request("GET" if body is None else "POST", "/v1/account/" + path, data, headers)
            yield conn

    def request(self, path, token=None, body=None, expected=200):
        start = time.monotonic()
        with self.send(path, token, body) as client:
            response = receive(client, expected)
        require(time.monotonic() - start < 5, "HTTP response deadline exceeded")
        return response


class DeletionHTTP(SocketHTTP):
    def __init__(self, root):
        self.control = root / "control"
        super().__init__(self.control / "original.sock")
        self.first, self.second = (Account(self, row) for row in json.load(sys.stdin))

    def lose_response(self, *, acceptance=None):
        wait_signal(self.control / "original-ready")
        self.first.preview()
        self.second.preview()
        self.first.prepare()
        with acceptance if acceptance is not None else self.first.accept() as client:
            wait_signal(self.control / "raw-3")
            require(not select.select([client.sock], [], [], 0)[0], "acceptance already delivered")
        publish(self.control / "dropped-3", b"closed")
        self.first.withheld()
        publish(self.control / "original-stop", b"stop")
        self.path = self.control / "promoted.sock"
        print("PASS HTTP deletions, original connection closed after acceptance before response", flush=True)

    def blocked(self, db):
        wait_signal(self.control / "promoted-ready")
        self.first.withheld()
        token = self.second.credentials["token"]
        self.request("deletion-preview", token, expected=503)
        self.request("deletion-challenges", token, self.second.preparation, 503)
        self.request("deletions", self.first.credentials["token"], self.first.payload, 503)
        require(not db.execute("SELECT FROM account_deletion_jobs WHERE id = %s",
                               (self.second.receipt["operationId"],)).fetchone(), "premature challenge")

    def prepare_promoted(self):
        self.first.confirmed()
        self.second.prepare()
        print("PASS HTTP deletions, original operation reconciled and fresh challenge issued on promoted host",
              flush=True)

    def interrupt(self, db, store, client, *, covered=True):
        wait_for_receipt_lock(store)
        require(not select.select([client.sock], [], [], 0)[0], "early HTTP response")
        interrupt_commit(db)
        receive(client, 503)
        require((self.control / "raw-4").is_file(), "missing local acceptance")
        self.second.withheld()
        self.first.sessions(True if covered else None)
        print("PASS HTTP deletions, interrupted synchronous commit withheld acceptance and both session signals",
              flush=True)

    def finish(self):
        self.second.confirmed()
        self.first.confirmed()
        for account, other in ((self.first, self.second), (self.second, self.first)):
            wrong = dict(account.receipt, statusSecret=other.receipt["statusSecret"])
            self.request("deletions/status", body=wrong, expected=404)
        publish(self.control / "promoted-stop", b"stop")
