"""Rehearse Apple grant validation across independent, socket-only Vapor test processes."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from uuid import UUID, uuid4

from archive import Blocked, private, publish, require
from availability import LocalHTTP
from origin_loss import NAME, connect


def until(ready, label, timeout=10):
    deadline = time.monotonic() + timeout
    while not ready():
        require(time.monotonic() < deadline, label)
        time.sleep(0.02)


def receive(connection, expected):
    with connection.getresponse() as response:
        require(response.status == expected, f"expected HTTP {expected}, received {response.status}")
        body = response.read()
        return json.loads(body) if body else None


class Host:
    def __init__(self, directory, process):
        self.directory = directory
        self.process = process

    def wait(self, ready, label, timeout=10):
        def running():
            require(self.process.poll() is None, "test host stopped during " + label)
            return ready()
        until(running, "timeout during " + label, timeout)

    @property
    def pid(self):
        return int(private(self.directory / "ready").read_text())

    def events(self):
        path = self.directory / "events"
        return json.loads(private(path).read_text()) if path.exists() else []

    @contextmanager
    def send(self, path, session=None, body=None, method=None):
        headers = {"Content-Type": "application/json", "X-SmartList-Contract": "0.6"}
        if session:
            headers["Authorization"] = "Bearer " + session.token
        with closing(LocalHTTP(self.directory / "api.sock")) as client:
            client.timeout = 35
            payload = None if body is None else json.dumps(body)
            client.request(method or ("GET" if body is None else "POST"), "/v1/" + path, payload, headers)
            yield client

    def request(self, path, session=None, body=None, expected=200, method=None):
        with self.send(path, session, body, method) as conn:
            return receive(conn, expected)

    def me(self, session, expected=200):
        result = self.request("me", session, expected=expected)
        if expected == 200:
            require(result["id"] == session.user, "wrong account")

    @contextmanager
    def hold(self, session):
        barrier = self.directory / "hold"
        before = self.events()
        barrier.touch(exist_ok=False)
        try:
            with self.send("me", session) as conn:
                self.wait(lambda: self.events() != before, "waiting for validation")
                require(self.events() == before + ["validate:original"], "wrong initial provider call")
                yield conn
        finally:
            barrier.unlink(missing_ok=True)

    def release(self, connection, expected):
        (self.directory / "hold").unlink()
        return receive(connection, expected)

    def work(self, round_number):
        (self.directory / f"work-{round_number}").touch(exist_ok=False)
        self.wait(lambda: (self.directory / f"done-{round_number}").exists(), "deletion worker")

    def crash(self, conn):
        (self.directory / "crash").touch(exist_ok=False)
        require(self.process.wait(timeout=15) != 0 and (self.directory / "crashing").exists(),
                "source did not acknowledge the crash")
        try:
            conn.getresponse()
        except (http.client.RemoteDisconnected, ConnectionResetError):
            return
        raise Blocked("client received a response from the interrupted validation")


@contextmanager
def host(root, name):
    directory = root / name
    directory.mkdir(mode=0o700)
    env = {key: os.environ[key] for key in ("HOME", "PATH", "SL_LAB", "SL_PORT", "SL_SOURCE")}
    env["SL_IDENTITY_NODE"] = name
    # The first host holds the package lock. Only its peers share the already-built test bundle.
    command = ["swift", "test", "--skip-build", "--force-resolved-versions", "--filter", "identityHandoffServer"]
    if name != "green":
        command.append("--ignore-lock")
    with (directory / "host.log").open("w") as log:
        process = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT)
        node = Host(directory, process)
        try:
            node.wait(lambda: (directory / "ready").exists(), name + " startup", 45)
            yield node
            if not (directory / "crashing").exists():
                require(process.poll() is None, "host exited early")
                (directory / "stop").touch()
                require(process.wait(timeout=15) == 0, "test host failed on shutdown")
        finally:
            if process.poll() is None:
                (directory / "hold").unlink(missing_ok=True)
                (directory / "stop").touch()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


@dataclass(frozen=True, repr=False)
class Session:
    user: str
    token: str
    grant: UUID
    expiry: datetime


def login(db, node, subject):
    previous = {row[0] for row in db.execute("SELECT id FROM apple_grants")}
    challenge = node.request("auth/challenges", body={}, expected=201)
    proof = subject + "|" + challenge["nonce"]
    result = node.request("auth/apple", body=dict(challengeId=challenge["id"], identityToken=proof,
                                                  authorizationCode="login:" + proof))
    user = result["user"]["id"]
    rows = db.execute("""
        SELECT g.id, s.expires_at FROM apple_grants g JOIN app_sessions s ON s.apple_grant_id = g.id
        WHERE g.user_id = %s AND s.user_id = g.user_id
    """, (user,)).fetchall()
    [(grant, expiry)] = [row for row in rows if row[0] not in previous]
    return Session(user, result["accessToken"], grant, expiry)


def due(db, session):
    require(db.execute("""
        UPDATE apple_grants SET last_validated_at = clock_timestamp() - interval '25 hours'
        WHERE id = %s AND revoked_at IS NULL AND validation_id IS NULL
    """, (session.grant,)).rowcount == 1, "cannot age validation")


def lease(db, session):
    row = db.execute("""
        SELECT validation_id FROM apple_grants WHERE id = %s AND validation_deadline > clock_timestamp()
    """, (session.grant,)).fetchone()
    require(row and row[0], "no active validation")
    return row[0]


def expire(db, session, reservation):
    require(db.execute("""
        UPDATE apple_grants SET validation_deadline = clock_timestamp() - interval '1 second'
        WHERE id = %s AND validation_id = %s AND validation_deadline > clock_timestamp()
    """, (session.grant, reservation)).rowcount == 1, "validation changed before expiry")


def check_grant(db, session, key, *, uncertain=False, revoked=False, logged_out=False):
    rows = db.execute("""
        SELECT g.key_version, g.validation_uncertain, g.revoked_at IS NOT NULL, s.revoked_at IS NOT NULL,
               s.expires_at, g.validation_id IS NULL AND g.validation_deadline IS NULL
        FROM apple_grants g JOIN app_sessions s ON s.apple_grant_id = g.id WHERE g.id = %s
    """, (session.grant,)).fetchall()
    require(rows == [(key, uncertain, revoked, revoked or logged_out, session.expiry, True)],
            "unexpected grant, session expiry or validation state")


def rotation(db, blue, green):
    account = login(db, blue, "rotation")
    due(db, account)
    with blue.hold(account) as conn:
        reservation = lease(db, account)
        green.me(account, 503)
        require(lease(db, account) == reservation and not green.events(), "duplicate provider call")
        require(blue.release(conn, 200)["id"] == account.user, "wrong account after rotation")
    green.me(account)
    require(not green.events(), "fresh grant validated twice")
    due(db, account)
    green.me(account)
    require(green.events() == ["validate:source"], "rotation not carried to destination")
    check_grant(db, account, "v2")
    print("PASS identity, one validation while leased and rotated grant reused across processes", flush=True)
    return account


def late_reply(db, blue, green):
    account = login(db, blue, "delayed")
    other = login(db, green, "delayed")
    require(other.user == account.user, "independent grant missing")
    due(db, account)
    before = len(green.events())
    with blue.hold(account) as conn:
        expire(db, account, lease(db, account))
        green.me(account)
        check_grant(db, account, "v2", uncertain=True)
        require(green.events()[before:] == ["validate:original"], "unexpected takeover")
        blue.release(conn, 401)
    require(blue.events()[-1] == "revoke:source", "late result not discarded")
    check_grant(db, account, "v2", uncertain=True, revoked=True)
    for node in blue, green:
        node.me(account, 401)
        node.me(other)
    print("PASS identity, late rotation revoked only the affected grant after takeover", flush=True)
    return account, other


def logout(db, blue, green):
    account = login(db, blue, "logout")
    due(db, account)
    with blue.hold(account) as conn:
        green.request("session", account, method="DELETE", expected=204)
        blue.release(conn, 401)
    check_grant(db, account, "v1", logged_out=True)
    green.me(account, 401)
    print("PASS identity, logout during validation preserved session revocation", flush=True)
    return account


def provider_outage(db, blue, green):
    account = login(db, blue, "outage")
    due(db, account)
    before = len(green.events())
    marker = green.directory / "unavailable"
    marker.touch(exist_ok=False)
    try:
        green.me(account, 503)
    finally:
        marker.unlink()
    check_grant(db, account, "v1", uncertain=True)
    green.me(account)
    check_grant(db, account, "v2", uncertain=True)
    require(green.events()[before:] == ["validate:original", "validate:original"], "transient retry lost")
    print("PASS identity, provider outage denied access and retry preserved uncertainty", flush=True)


def invalid_grant(db, blue, green):
    account = login(db, blue, "invalid")
    other = login(db, green, "invalid")
    require(other.user == account.user, "control grant missing")
    due(db, account)
    marker = green.directory / "invalid"
    marker.touch(exist_ok=False)
    try:
        green.me(account, 401)
    finally:
        marker.unlink()
    check_grant(db, account, "v1", revoked=True)
    blue.me(account, 401)
    blue.me(other)
    print("PASS identity, provider rejection isolated from the other grant", flush=True)
    return account, other


def check_deletion(node, receipt):
    result = node.request("account/deletions/status", body=receipt)
    require(result["status"] == "completed" and result["appleRevocationOutcome"] == "confirmed",
            "deletion receipt incomplete")


def deletion(db, blue, green):
    subject = "deletion"
    account = login(db, blue, subject)
    other = login(db, green, subject)
    require(account.user == other.user, "expected two sessions for deletion")
    receipt = dict(operationId=str(uuid4()), statusSecret=secrets.token_urlsafe(32))
    preview = green.request("account/deletion-preview", other)
    preparation = dict(receipt, revision=preview["revision"])
    challenge = green.request("account/deletion-challenges", other, preparation, 201)
    proof = subject + "|" + challenge["nonce"]
    payload = dict(preparation, challengeId=challenge["id"], identityToken=proof, authorizationCode=proof)
    due(db, account)
    before = len(green.events())
    with blue.hold(account) as conn:
        reservation = lease(db, account)
        green.request("account/deletions", other, payload, 202)
        green.work(1)
        require(lease(db, account) == reservation and len(green.events()) == before, "purge outran rotation")
        require(green.request("account/deletions/status", body=receipt)["status"] == "accepted",
                "deletion did not wait")
        blue.release(conn, 401)
    green.work(2)
    check_deletion(green, receipt)
    expected = ["revoke:original", "revoke:proof", "revoke:secondary", "revoke:source"]
    require(sorted(green.events()[before:]) == expected, "missing or duplicate revocation")
    require(db.execute("""
        SELECT (SELECT count(*) FROM users WHERE id = %s), (SELECT count(*) FROM apple_grants WHERE user_id = %s),
               (SELECT count(*) FROM app_sessions WHERE user_id = %s), (SELECT count(*) FROM account_deletion_tokens)
    """, (account.user, account.user, account.user)).fetchone() == (0, 0, 0, 0), "incomplete purge")
    blue.me(other, 401)
    green.me(account, 401)
    print("PASS identity, deletion waited for rotation and revoked all pending credentials", flush=True)
    return account, other, receipt


def interruption(db, blue, green):
    account = login(db, blue, "interrupted")
    due(db, account)
    before = len(green.events())
    with blue.hold(account) as conn:
        reservation = lease(db, account)
        blue.crash(conn)
    green.me(account, 503)
    require(len(green.events()) == before, "early retry after crash")
    expire(db, account, reservation)
    green.me(account)
    check_grant(db, account, "v2", uncertain=True)
    require(green.events()[before:] == ["validate:original"], "unexpected retry after crash")
    print("PASS identity, process loss respected lease expiry and preserved uncertainty", flush=True)
    return account


def check_processes(*pids):
    require(all(pid > 0 for pid in pids) and len(set(pids)) == len(pids), "expected independent processes")


def rehearse(root):
    with connect(root / "source") as db, host(root, "green") as green:
        with host(root, "blue") as blue:
            check_processes(blue.pid, green.pid)
            rotated = rotation(db, blue, green)
            late, active = late_reply(db, blue, green)
            logged_out = logout(db, blue, green)
            provider_outage(db, blue, green)
            invalid, valid = invalid_grant(db, blue, green)
            deleted, second, receipt = deletion(db, blue, green)
            recovered = interruption(db, blue, green)
        with host(root, "restarted") as restarted:
            check_processes(blue.pid, green.pid, restarted.pid)
            for session in late, logged_out, invalid, deleted, second:
                restarted.me(session, 401)
            for session in rotated, active, valid, recovered:
                restarted.me(session)
            check_deletion(restarted, receipt)
            require(not restarted.events(), "restart revalidated a fresh or revoked grant")
            due(db, recovered)
            restarted.me(recovered)
            require(restarted.events() == ["validate:destination"], "replacement rotation missing on restart")
            check_grant(db, recovered, "v2", uncertain=True)
            due(db, recovered)
            before = len(green.events())
            green.me(recovered)
            require(green.events()[before:] == ["validate:restarted"], "restarted rotation not shared")
            check_grant(db, recovered, "v2", uncertain=True)


if __name__ == "__main__":
    try:
        root = private(Path(os.environ["SL_LAB"]), directory=True)
        require(re.fullmatch(r"/(?:private/)?tmp/sl54a\.[a-zA-Z0-9]{8}", str(root))
                and os.environ["SL_SOURCE"] == NAME and os.environ["SL_IDENTITY"] == "1"
                and 1024 <= int(os.environ["SL_PORT"]) <= 65535, "unexpected identity lab")
        private(root / "source", directory=True)
        rehearse(root)
        publish(root / "identity-verified", b"ok")
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Identity handoff blocked ({label})")
