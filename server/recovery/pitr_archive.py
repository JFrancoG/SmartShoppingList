"""Private archive_command for the disposable PostgreSQL 18 PITR lab only."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from archive import Blocked, private, publish, require
from vault import VAULTS

SEGMENT = re.compile(r"0000000100000000[0-9A-F]{8}")
BASE = re.compile(r"base\." + SEGMENT.pattern)
ARCHIVE = re.compile(SEGMENT.pattern + r"(?:\.[0-9A-F]{8}\.backup)?")
SIZE = 16 * 1024 * 1024
LIVE_SEGMENTS = 4
CONTROL = ("receipt", "rotation", "successor", "initial", "generations", "hold", "release", "live-end")
CONTROL += ("deletions.3", "deletions.4")
CONTROL += tuple(f"tail.{i}" for i in range(1, LIVE_SEGMENTS + 1))


def check_root(root):
    path = private(root, directory=True)
    require(path.parent == Path("/tmp").resolve() and re.fullmatch(r"sl54a\.[a-zA-Z0-9]+", path.name),
            "unexpected PITR lab")


def chain(first, last):
    # Fresh cluster, timeline one, 16 MiB segments, bounded to this tiny exercise.
    require(SEGMENT.fullmatch(first) and SEGMENT.fullmatch(last), "wrong timeline")
    start, end = int(first[-8:], 16), int(last[-8:], 16)
    require(1 <= start <= end < 256 and end - start < 16, "invalid WAL range")
    return [f"0000000100000000{i:08X}" for i in range(start, end + 1)]


class Repository:
    def __init__(self, root):
        self.root = root
        self.cipher = AESGCM(private(root / "keys/recovery.key").read_bytes())
        self.context = b"smart-list/pitr/v1/" + private(root / "control/system").read_bytes() + b"/"

    def path(self, directory, name):
        require((directory == "control" and name in CONTROL) or
                (directory in VAULTS and (name == "base" or BASE.fullmatch(name) or ARCHIVE.fullmatch(name))),
                "unexpected archive path")
        return private(self.root / directory, directory=True) / name

    def read(self, directory, name):
        path = self.path(directory, name)
        require(path.exists(), "missing archive object")
        sealed = private(path).read_bytes()
        require(len(sealed) >= 28, "truncated archive object")
        try:
            return self.cipher.decrypt(sealed[:12], sealed[12:], self.context + name.encode())
        except InvalidTag:
            raise Blocked("archive authentication failed") from None

    def save(self, name, data, destinations=VAULTS):
        for directory in destinations:
            path = self.path(directory, name)
            if not path.exists():
                nonce = os.urandom(12)
                publish(path, nonce + self.cipher.encrypt(nonce, data, self.context + name.encode()))
            # PostgreSQL can retry after one destination succeeded. Never replace different bytes.
            require(self.read(directory, name) == data, "archive object conflict")

    def segment(self, name):
        require(SEGMENT.fullmatch(name), "wrong timeline")
        data = self.read("vault_b", name)
        require(len(data) == SIZE, "invalid WAL size")
        return data


def tail_proof(receipt, name, payload):
    return json.dumps([hashlib.sha256(receipt).hexdigest(), name, hashlib.sha256(payload).hexdigest()]).encode()


def append_live(repo, name, payload):
    """The live drill can only append after the sealed cut. Never recreate expired files on retry."""
    with private(repo.root / "control/system").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        receipt = repo.read("control", "receipt")
        end = json.loads(receipt)["records"][-1]["end"]
        require(SEGMENT.fullmatch(name) and name > end and len(payload) == SIZE, "outside live suffix")
        position = len(chain(end, name)) - 1
        require(position <= LIVE_SEGMENTS, "live suffix limit")
        if repo.path("control", f"tail.{position}").exists():
            require(repo.read("control", f"tail.{position}") == tail_proof(receipt, name, payload),
                    "different live retry")
        if position > 1:
            repo.read("control", f"tail.{position - 1}")
        repo.save(name, payload, ("vault_a",))
        # The lab can pause the real archive_command at the two-vault boundary.
        deadline = time.monotonic() + 30
        while (repo.root / "control/pause").exists():
            require(time.monotonic() < deadline, "archive pause timeout")
            time.sleep(0.05)
        repo.save(name, payload, ("vault_b",))
        repo.save(f"tail.{position}", tail_proof(receipt, name, payload), ("control",))


def archive(name):
    data = Path.cwd()
    root = data.parents[1]
    check_root(root)
    if data == root / "target/db":
        from promotion_archive import archive_child
        archive_child(root, name)
        return
    require(data == root / "source/db" and ARCHIVE.fullmatch(name), "unexpected archive source")
    payload = private(data / "pg_wal" / name).read_bytes()
    if SEGMENT.fullmatch(name):
        require(len(payload) == SIZE, "invalid WAL size")
    repo = Repository(root)
    if os.environ.get("SL_LIVE_ROTATION") == "1" and any(
            repo.path("control", key).exists() for key in ("receipt", "successor", "rotation", "release")):
        append_live(repo, name, payload)
    else:
        repo.save(name, payload)


if __name__ == "__main__":
    os.umask(0o077)
    archive(sys.argv[1])
