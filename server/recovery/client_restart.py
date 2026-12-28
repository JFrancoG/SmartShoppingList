"""Coordinate independent clients with the same promotion and receipt barriers as #54-AW."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from uuid import UUID

from archive import private, publish, require
from http_deletions import SessionProbe, SocketHTTP, wait_for_receipt_lock
from interrupted_deletion import interrupt_commit, wait_signal


class RestartingAccount(SessionProbe):
    def __init__(self, client, credentials, position):
        super().__init__(client, credentials)
        self.position = position
        self.home = client.control.parent / f"device-{position}"
        self.home.mkdir(mode=0o700)
        self.cache = self.home / "cache"
        publish(self.cache, b"synthetic local data")
        self.retry_at = 0

    def command(self, action):
        return [sys.executable, "-B", Path(__file__).with_name("deletion_client.py"),
                action, self.home, self.client.path]

    @contextmanager
    def accept(self):
        with subprocess.Popen(self.command("submit"), env={}, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
            try:
                child.stdin.write(json.dumps(self.credentials).encode())
                child.stdin.close()
                yield child
            finally:
                if child.poll() is None:
                    child.kill()

    def stopped(self, child):
        require(child.wait(timeout=15) == 73, "missing abrupt client exit")
        self.operation = UUID(child.stdout.read().decode().strip())
        self.original = self.fingerprint()
        require(self.cache.is_file(), "early local cleanup")

    def check_job(self, db):
        rows = db.execute("""
            SELECT j.id, j.user_id, j.state FROM account_deletion_jobs j
            JOIN rehearsal_future f ON f.id = j.user_id WHERE f.position = %s
        """, (self.position,)).fetchall()
        require(rows == [(self.operation, UUID(self.credentials["subject"]), "accepted")],
                "expected the original accepted job exactly once")

    def fingerprint(self):
        return hashlib.sha256(private(self.home / "pending").read_bytes()).digest()

    def reopen(self, expected):
        time.sleep(max(0, self.retry_at - time.monotonic()))
        result = subprocess.run(self.command("recover"), env={}, timeout=10, check=True,
                                input=json.dumps({"subject": self.credentials["subject"]}),
                                stdout=subprocess.PIPE, text=True)
        require(result.stdout == expected + "\n", "unexpected client recovery")
        require(self.fingerprint() == self.original, "changed submitted receipt")
        if expected == "pending":
            self.retry_at = time.monotonic() + 1
            require(private(self.cache).read_bytes() == b"synthetic local data", "premature local deletion")
        else:
            require(not self.cache.exists(), "local deletion incomplete")

    def withheld(self):
        self.reopen("pending")
        self.sessions(None)

    def confirmed(self):
        self.reopen("cleared")
        self.reopen("already cleared")
        self.sessions(True)


class RestartHTTP(SocketHTTP):
    def __init__(self, root):
        self.control = root / "control"
        super().__init__(self.control / "original.sock")
        first, second = json.load(sys.stdin)
        self.first = RestartingAccount(self, first, 3)
        self.second = RestartingAccount(self, second, 4)

    def lose_response(self):
        wait_signal(self.control / "original-ready")
        with self.first.accept() as child:
            self.first.stopped(child)
        require((self.control / "raw-3").is_file(), "missing source acceptance")
        publish(self.control / "dropped-3", b"closed")
        self.first.sessions(None)
        publish(self.control / "original-stop", b"stop")
        self.path = self.control / "promoted.sock"
        print("PASS client restart, submitted receipt survived exit before source reply", flush=True)

    def blocked(self, db):
        wait_signal(self.control / "promoted-ready")
        self.first.withheld()
        self.first.check_job(db)

    def prepare_promoted(self):
        self.first.confirmed()
        print("PASS client restart, original receipt reconciled after promotion and cleanup ran once", flush=True)

    def interrupt(self, db, store, client):
        wait_for_receipt_lock(store)
        require(client.poll() is None, "client stopped before interrupted commit")
        interrupt_commit(db)
        self.second.stopped(client)
        require((self.control / "raw-4").is_file(), "missing promoted acceptance")
        self.second.check_job(db)
        self.second.retry_at = time.monotonic() + 1
        self.second.withheld()
        self.first.sessions(True)
        print("PASS client restart, retryable reply survived exit with local data intact", flush=True)

    def finish(self):
        self.second.confirmed()
        self.first.reopen("already cleared")
        self.first.sessions(True)
        publish(self.control / "promoted-stop", b"stop")
        print("PASS client restart, both receipts reopened without resubmission or repeated cleanup", flush=True)
