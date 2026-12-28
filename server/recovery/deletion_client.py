"""One disposable HTTP client process. Recovery only needs an account and its local store."""
import json
import os
from pathlib import Path
import select
import sys
import time
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from archive import private, publish, require
from http_deletions import Account, SocketHTTP, check_response, check_status, read_response, receive
from interrupted_deletion import wait_signal


class Pending:
    """Synthetic device storage, separate from the server archives and their keys."""
    def __init__(self, directory, subject):
        self.home = private(directory, directory=True)
        self.path = self.home / "pending"
        self.key = self.home / "device.key"
        self.context = b"smart-list/ax/" + UUID(subject).bytes

    def save(self, preparation, *, submitted):
        if not submitted:
            publish(self.key, AESGCM.generate_key(bit_length=256))
        else:
            require(self.load(submitted=False) == preparation, "preparation changed")
        cipher = AESGCM(private(self.key).read_bytes())
        nonce = os.urandom(12)
        # Never serialize the challenge, Apple proof, authorization code or session.
        record = dict(operationId=preparation["operationId"], statusSecret=preparation["statusSecret"],
                      revision=preparation["revision"], submitted=submitted)
        data = cipher.encrypt(nonce, json.dumps(record).encode(), self.context)
        publish(self.path, nonce + data, replace=submitted)
        require(self.load(submitted=submitted) == preparation, "receipt not durable")

    def load(self, *, submitted=True):
        cipher = AESGCM(private(self.key).read_bytes())
        data = private(self.path).read_bytes()
        record = json.loads(cipher.decrypt(data[:12], data[12:], self.context))
        require(record.pop("submitted") is submitted, "wrong submission state")
        require(set(record) == {"operationId", "statusSecret", "revision"}, "unexpected receipt fields")
        return record


def submit(client, pending, credentials, source):
    account = Account(client, credentials)
    account.preview()
    pending.save(account.preparation, submitted=False)
    account.prepare()
    pending.save(account.preparation, submitted=True)
    # The coordinator can correlate the job with PostgreSQL, but never receives the status secret.
    print(account.receipt["operationId"], flush=True)
    with account.accept() as connection:
        if source:
            wait_signal(client.path.parent / "raw-3")
            require(not select.select([connection.sock], [], [], 0)[0], "early client reply")
        else:
            receive(connection, 503)
        # Exit with the socket open and without executing cleanup or saving a result.
        os._exit(73)


def recover(client, pending):
    record = pending.load()
    receipt = {key: record[key] for key in ("operationId", "statusSecret")}
    start = time.monotonic()
    with client.send("deletions/status", body=receipt) as connection:
        status, retry, body = read_response(connection)
    require(time.monotonic() - start < 5, "status deadline exceeded")
    if status == 503:
        check_response(status, 503, retry, body)
        return "pending"
    require(status == 200, "status unavailable")
    check_status(body, receipt, "accepted")
    # Only a matching private confirmation can clear the synthetic local data.
    cache = pending.home / "cache"
    if not cache.exists():
        return "already cleared"
    cache.unlink()
    return "cleared"


if __name__ == "__main__":
    action, directory, socket = sys.argv[1:]
    identity = json.load(sys.stdin)
    device = Pending(Path(directory), identity["subject"])
    api = SocketHTTP(Path(socket))
    if action == "submit":
        submit(api, device, identity, api.path.name == "original.sock")
    else:
        require(action == "recover" and set(identity) == {"subject"}, "unexpected recovery input")
        print(recover(api, device))
