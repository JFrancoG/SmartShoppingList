"""Private, authenticated local artifacts. Only for small synthetic databases."""
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time
import uuid

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DAY = 86400
LIFETIME = 14 * DAY
SNAPSHOT = re.compile(r"[0-9a-f]{32}\.snapshot")
CONTEXT = b"smart-list/local-recovery/v1/"


class Blocked(Exception):
    """Only fixed, non-sensitive failure labels may reach the scheduler."""


def require(condition, label):
    if not condition:
        raise Blocked(label)


def private(path, directory=False):
    mode = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(mode.st_mode) and mode.st_uid == os.getuid() and not mode.st_mode & 0o077,
            "unsafe permissions")
    return path.resolve(strict=True)


def publish(path, data, replace=False):
    # Same filesystem, no half-written archives or accidental key replacement.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            if replace:
                temporary.replace(path)
            else:
                os.link(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def locations():
    paths = [private(Path(os.environ[name]), directory=True)
             for name in ("SL_KEYS", "SL_BACKUPS", "SL_HISTORY")]
    for index, path in enumerate(paths):
        for other in paths[:index]:
            require(path != other and path not in other.parents and other not in path.parents, "overlapping stores")
    return paths


def keygen():
    keys, _, _ = locations()
    publish(keys / "recovery.key", AESGCM.generate_key(bit_length=256))


class Archives:
    def __init__(self, *, resume_retention=False):
        keys, self.backups, self.history = locations()
        key = private(keys / "recovery.key").read_bytes()
        require(len(key) == 32, "invalid key")
        self.cipher = AESGCM(key)
        self.lock = (self.history / ".lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            rebuilding = self.history / ".rebuilding"
            require(not (rebuilding.exists() or rebuilding.is_symlink()), "subscriber recovery pending")
            marker = self.history / ".retiring"
            require(resume_retention or not (marker.exists() or marker.is_symlink()), "retention interrupted")
        except (OSError, Blocked):
            self.lock.close()
            raise
        self.journal = self.history / "history.enc"

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.lock.close()

    def write(self, path, metadata, payload=b""):
        nonce = os.urandom(12)
        body = json.dumps(metadata, separators=(",", ":")).encode() + b"\n" + payload
        sealed = self.cipher.encrypt(nonce, body, CONTEXT + path.name.encode())
        publish(path, nonce + sealed, replace=path == self.journal)

    def read(self, path):
        data = private(path).read_bytes()
        body = self.cipher.decrypt(data[:12], data[12:], CONTEXT + path.name.encode())
        header, payload = body.split(b"\n", 1)
        return json.loads(header), payload

    def snapshot(self, name):
        require(SNAPSHOT.fullmatch(name), "invalid snapshot name")
        header, payload = self.read(self.backups / name)
        require(0 <= time.time() - header["time"] < LIFETIME, "expired or future snapshot")
        require(payload.startswith(b"PGDMP"), "invalid dump")
        return header, payload

    def snapshots(self):
        for file in self.backups.iterdir():
            if SNAPSHOT.fullmatch(file.name):
                yield file

    def prune(self):
        for path in self.snapshots():
            header, _ = self.read(path)
            if time.time() - header["time"] >= LIFETIME:
                path.unlink()

    def save_snapshot(self, header, dump):
        name = uuid.uuid4().hex + ".snapshot"
        self.write(self.backups / name, header, dump)
        return name

    def coverage(self, snapshot, cutoff):
        history, _ = self.read(self.journal)
        require(history["source"] == snapshot["source"], "different source")
        require(cutoff == f'{history["source"]}:{history["last"]}', "unconfirmed cutoff")
        require(snapshot["time"] <= history["time"] <= time.time() and
                time.time() - history["time"] < DAY, "stale history")
        require(history["floor"] <= snapshot["last"] <= history["last"], "missing coverage")
        rows = history["rows"]
        require(len(rows) == history["last"] - history["floor"] and
                all(row[0] == index for index, row in enumerate(rows, history["floor"] + 1)), "journal gap")
        return [uuid.UUID(account) for position, account in rows if position > snapshot["last"]]

    def monitor(self, cutoff):
        timestamps = []
        for path in self.snapshots():
            snapshot, _ = self.snapshot(path.name)
            self.coverage(snapshot, cutoff)
            timestamps.append(snapshot["time"])
        require(timestamps and time.time() - max(timestamps) < DAY + 3600, "missing daily backup")
        history, _ = self.read(self.journal)
        require(time.time() - history["time"] < 2 * 3600, "missed checkpoint")
