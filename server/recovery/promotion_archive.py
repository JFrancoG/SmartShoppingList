"""One authenticated PostgreSQL 18 fork, with a bounded segment range per timeline."""
import json
import re
import tempfile
from pathlib import Path

from archive import private, publish, require
from pitr_archive import ARCHIVE, Repository, SEGMENT, SIZE, chain, parse_history, tail_proof
from vault import VAULTS

HISTORY = "00000002.history"
CHILD = re.compile(r"0000000200000000[0-9A-F]{8}")
CHILD_BACKUP = re.compile(CHILD.pattern + r"\.[0-9A-F]{8}\.backup")
CHILD_BASE = re.compile(r"base\." + CHILD.pattern)
PARTIAL = re.compile(r"0000000100000000[0-9A-F]{8}\.partial")


def branch_object(name):
    return name == HISTORY or CHILD.fullmatch(name) or PARTIAL.fullmatch(name)


class PromotionRepository(Repository):
    def path(self, directory, name):
        if directory == "control" and (name in ("promotion", "replacement", "restart", "replacement-history") or
                (name.startswith("proof.") and (branch_object(name[6:]) or CHILD_BACKUP.fullmatch(name[6:])))):
            return private(self.root / directory, directory=True) / name
        if directory in VAULTS and (branch_object(name) or CHILD_BACKUP.fullmatch(name) or CHILD_BASE.fullmatch(name)):
            return private(self.root / directory, directory=True) / name
        return super().path(directory, name)


def position(lsn):
    require(isinstance(lsn, str) and re.fullmatch(r"0/[0-9A-F]{1,8}", lsn), "invalid lab position")
    return int(lsn[2:], 16)


def history_fork(data):
    match = re.fullmatch(rb"1[ \t]+(0/[0-9A-F]{1,8})[ \t]+[^\r\n]+\n", data)
    require(match, "unexpected timeline history")
    return match[1].decode()


def attestation(record):
    return json.dumps({k: record[k] for k in ("first", "end", "ack", "fork")}, sort_keys=True).encode()


def replacement_history(name, data, previous):
    require(CHILD_BACKUP.fullmatch(name) and CHILD.fullmatch(previous), "invalid replacement history")
    return parse_history(name, data, previous, "sl54au-replacement", 2, CHILD)


def archive_child(root, name, *, live=False, replacement=False):
    require(not (root / "source").exists(), "old publisher present")
    repo = PromotionRepository(root)
    permit = json.loads(repo.read("control", "promotion"))
    fork = permit["fork"]
    number = position(fork) // SIZE
    if SEGMENT.fullmatch(name):
        # pg_basebackup can leave a completed parent segment queued on the standby.
        # A retry may only acknowledge bytes already sealed by the old writer in both vaults.
        require(name in chain(permit["first"], permit["end"]), "unexpected parent segment")
        data = private(root / "target/db/pg_wal" / name).read_bytes()
        require(len(data) == SIZE and all(repo.read(d, name) == data for d in VAULTS), "parent WAL conflict")
        return
    backup = CHILD_BACKUP.fullmatch(name)
    require(name == HISTORY or ((CHILD.fullmatch(name) or backup) and number <= int(name[16:24], 16) < number + 16)
            or name == f"0000000100000000{number:08X}.partial", "unexpected promoted archive name")
    payload = private(root / "target/db/pg_wal" / name).read_bytes()
    if name == HISTORY:
        require(history_fork(payload) == fork, "wrong branch point")
    elif backup:
        require(payload.startswith(b"START WAL LOCATION: ") and b"(file " + name[:24].encode() + b")" in
                payload.splitlines()[0], "invalid promoted backup history")
    else:
        require(len(payload) == SIZE, "invalid WAL size")
    if live:
        cut = repo.read("control", "rotation") + attestation(permit)
        if backup and replacement:
            intent, previous = json.loads(repo.read("control", "restart"))
            require(intent == cut.hex(), "wrong replacement request")
            replacement_history(name, payload, previous)
            # One request may retry its own history, never introduce another candidate.
            repo.save("replacement-history", name.encode(), ("control",))
        else:
            require(branch_object(name), "unexpected live backup")
        proof = tail_proof(cut, name, payload)
        if repo.path("control", "proof." + name).exists():
            require(repo.read("control", "proof." + name) == proof, "different promoted retry")
    repo.save(name, payload)
    if live:
        repo.save("proof." + name, proof, ("control",))


def dependencies(record, history):
    fork = history_fork(history)
    require(fork == record["fork"], "wrong branch point")
    split = position(fork)
    first_child = split // SIZE
    parent = chain(record["first"], record["end"])
    require(int(parent[-1][-8:], 16) + 1 == first_child, "parent WAL gap")
    end = record["child_end"]
    require(CHILD.fullmatch(end), "unexpected child timeline")
    last = int(end[-8:], 16)
    require(first_child < last < min(256, first_child + 16), "invalid child range")
    require(int(parent[0][-8:], 16) * SIZE < position(record["early_lsn"]) < first_child * SIZE
            < position(record["ack"]) <= split < last * SIZE < position(record["late_lsn"])
            <= (last + 1) * SIZE, "inconsistent replay bounds")
    child = [f"0000000200000000{i:08X}" for i in range(first_child, last + 1)]
    return parent, child


def verify(repo, record, destinations=VAULTS):
    require(repo.read("control", "promotion") == attestation(record), "unconfirmed branch point")
    history = repo.read(destinations[0], HISTORY)
    parent, child = dependencies(record, history)
    required = ["base", HISTORY, *parent, *child]
    # The standby seed produces a second .backup file. The incomplete parent segment
    # is never a substitute for the complete first child segment.
    partial = "00000001" + child[0][8:] + ".partial"
    for vault in destinations:
        for path in private(repo.root / vault, directory=True).iterdir():
            if path.name in required:
                continue
            require(path.name == partial or (ARCHIVE.fullmatch(path.name) and path.name[:24] <= parent[-1]),
                    "unexpected archive branch or tail")
            private(path)
    for name in required:
        data = repo.read(destinations[0], name)
        if name not in ("base", HISTORY):
            require(len(data) == SIZE, "invalid WAL size")
        for vault in destinations[1:]:
            require(repo.read(vault, name) == data, "different archive contents")
    return parent, child


def stage(root, repo, record):
    parent, child = verify(repo, record, ("vault_b",))
    target = private(root / "target", directory=True)
    require(not (target / "wal").exists(), "WAL already staged")
    with tempfile.TemporaryDirectory(dir=target) as scratch:
        for name in [*parent, HISTORY, *child]:
            publish(Path(scratch) / name, repo.read("vault_b", name))
        Path(scratch).rename(target / "wal")
    return parent, child
