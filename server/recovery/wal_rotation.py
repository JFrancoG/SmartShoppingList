"""One offline rotation of an authenticated, frozen PostgreSQL lab archive."""
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os

from archive import DAY, LIFETIME, private, require
from pitr_archive import ARCHIVE, SEGMENT, SIZE, chain, check_root
from vault import VAULTS

# Synthetic seconds, independent of file dates and PostgreSQL's actual replay clock.
CUT = 31 * DAY
MAX_AGE = 30 * DAY


def catalog(repo, records):
    """Prepare three sample generations including PostgreSQL's backup history files."""
    names = {p.name for p in (repo.root / "vault_b").iterdir()}
    # Leave a simulated minute between ordinary rotation and the oldest event's hard deadline.
    ages = ((LIFETIME, MAX_AGE - 60), (DAY, 29 * DAY), (1, DAY))
    for record, (age, oldest) in zip(records, ages, strict=True):
        first = record["first"]
        history = [n for n in names if n.startswith(first + ".") and n.endswith(".backup")]
        require(len(history) == 1, "missing or ambiguous backup history")
        record.update(base="base." + first, history=history[0], created=CUT - age, original=CUT - oldest)
    # A fresh cluster can archive a segment before the first backup starts.
    start = min(n for n in names if SEGMENT.fullmatch(n))
    result = dict(start=start, records=records)
    plan = classify(result, CUT - 1)
    inspect(repo, plan.keep)
    return result


@dataclass(frozen=True)
class Plan:
    keep: frozenset[str]
    retire: frozenset[str]
    bases: tuple[str, ...]


def classify(index, now):
    """Only retire an expired prefix. The oldest survivor still needs the entire suffix."""
    require("fork" not in index, "multi-timeline archive protected")
    records = index["records"]
    require(type(now) is int and records, "invalid retention clock")
    end = records[-1]["end"]
    segments = set(chain(index["start"], end))
    all_names = segments.copy()
    keep = set()
    bases = []
    previous_end = ""
    created = 0
    for row in records:
        first, base, history = row["first"], row["base"], row["history"]
        require(first in segments and previous_end < first <= row["end"] <= end
                and row["end"] in segments and base == "base." + first
                and ARCHIVE.fullmatch(history) and history.startswith(first + ".")
                and row["major"] == 18 and row["segment_size"] == SIZE, "invalid generation")
        require(type(row["created"]) is int and type(row["original"]) is int
                and 0 < row["original"] <= row["created"] <= now
                and created < row["created"], "invalid retention clock")
        created, previous_end = row["created"], row["end"]
        all_names.update((base, history))
        if now >= min(created + LIFETIME, row["original"] + MAX_AGE):
            require(not bases, "expired data in a live chain")
            continue
        bases.append(base)
        keep.update((base, history))
        keep.update(chain(first, end))
    require(bases, "no live recovery chain")
    if len(bases) == len(records):
        keep.update(all_names)  # Keep the pre-backup prefix until the first generation expires.
    return Plan(frozenset(keep), frozenset(all_names - keep), tuple(bases))


def inspect(repo, required, optional=frozenset(), *, pins=None, destinations=VAULTS):
    """Authenticate every present file. Only a sealed in-progress deletion allows absences."""
    sizes = {}
    seen = {}
    require(destinations in (VAULTS, ("vault_b",)), "unexpected inventory scope")
    for vault in destinations:
        folder = private(repo.root / vault, directory=True)
        names = {p.name for p in folder.iterdir()}
        require(required <= names <= required | optional, "incomplete or unknown inventory")
        sizes[vault] = 0
        for name in sorted(names):
            path = private(repo.path(vault, name))
            require(path.stat().st_nlink == 1, "aliased archive object")
            data = repo.read(vault, name)
            require(data and (not SEGMENT.fullmatch(name) or len(data) == SIZE), "invalid object length")
            digest = hashlib.sha256(data).digest()
            if pins is not None:
                require(digest.hex() == pins[name], "object changed since catalog")
            require(seen.setdefault(name, digest) == digest, "different archive contents")
            sizes[vault] += path.stat().st_size
    return sizes


def replacement_proof(receipt, base, end):
    return json.dumps([hashlib.sha256(receipt).hexdigest(), base, end]).encode()


def rotation_intent(receipt, plan):
    return json.dumps([hashlib.sha256(receipt).hexdigest(), sorted(plan.retire)]).encode()


def remove_prefix(repo, vault, plan, *, after_unlink=None):
    require(vault in VAULTS and plan.retire.isdisjoint(plan.keep), "unsafe retirement set")
    folder = private(repo.root / vault, directory=True)
    for name in sorted(plan.retire):
        path = repo.path(vault, name)
        if path.exists():
            private(path).unlink()
            if after_unlink:
                after_unlink()
                after_unlink = None
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return folder


def retire(repo, now, *, after_vault=None, promoted=False):
    """Resume the same sealed decision after interruption. Never accept deletion paths as input."""
    root = repo.root
    check_root(root)
    require(not (root / "source").exists(), "publisher still present")
    with private(repo.path("control", "receipt")).open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt = repo.read("control", "receipt")
        index = json.loads(receipt)
        pins = None
        if "coordinated" in index:
            from coordinated_retention import authorize
            plan = authorize(repo, receipt, index, now)
            pins = index["pins"]
        elif promoted:
            from timeline_rotation import authorize
            plan = authorize(repo, receipt, index, now)
            pins = index["pins"]
        else:
            plan = classify(index, now)
            require(plan.retire, "nothing to rotate")
            # No cleanup until a real replacement restore and both deletion checks succeeded.
            expected = replacement_proof(receipt, plan.bases[0], index["records"][-1]["end"])
            require(repo.read("control", "successor") == expected, "unverified replacement")
        intent = rotation_intent(receipt, plan)
        if repo.path("control", "rotation").exists():
            require(repo.read("control", "rotation") == intent, "different rotation")
            inspect(repo, plan.keep, plan.retire, pins=pins)
        else:
            inspect(repo, plan.keep | plan.retire, pins=pins)
            repo.save("rotation", intent, ("control",))
        for vault in VAULTS:
            folder = remove_prefix(repo, vault, plan)
            require({p.name for p in folder.iterdir()} == plan.keep, "incomplete removal")
            if after_vault:
                after_vault(vault)
        sizes = inspect(repo, plan.keep, pins=pins)
        # Finish removing overdue artifacts, but never report late cleanup as compliant.
        require(all(now <= row["original"] + MAX_AGE for row in index["records"]
                    if row["base"] in plan.retire), "late archive removal")
        return sizes
