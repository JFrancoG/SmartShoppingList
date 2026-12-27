"""One frozen 1 -> 2 fork. Retire only the prefix exclusive to the original physical backup."""
import hashlib

from archive import Archives, LIFETIME, private, require
from pitr_archive import ARCHIVE, SIZE, chain
from promotion_archive import CHILD_BACKUP, HISTORY, attestation, dependencies, position
from wal_rotation import MAX_AGE, Plan


def classify(index, history, now):
    require(type(now) is int and len(index["records"]) == 3, "unexpected rotation window")
    original, middle, latest = index["records"]
    parent, child = dependencies(index, history)
    require(index["major"] == 18 and index["segment_size"] == SIZE and index["last"] == 0,
            "unexpected backup format")
    require(original["base"] == "base" and original["first"] == parent[0], "wrong parent base")
    parent_files = set(chain(index["start"], parent[-1])) | {"base"}
    seed = index["seed"]
    require(ARCHIVE.fullmatch(seed) and seed.endswith(".backup") and seed[:24] in parent[1:]
            and ARCHIVE.fullmatch(original["history"]) and original["history"].startswith(parent[0] + "."),
            "invalid parent histories")
    parent_files.update((seed, original["history"]))
    require(type(index["partial"]) is bool, "unexpected partial flag")
    if index["partial"]:
        parent_files.add("00000001" + child[0][8:] + ".partial")

    # Each successor must start after the previous backup's last confirmed change.
    previous = child[0]
    child_files = {HISTORY, *child}
    for row in (middle, latest):
        first, end = row["first"], row["end"]
        require(first in child and end in child and previous < first < end
                and row["base"] == "base." + first and CHILD_BACKUP.fullmatch(row["history"])
                and row["history"].startswith(first + "."), "invalid promoted generation")
        require(int(first[-8:], 16) * SIZE < position(row["early_lsn"]) < int(end[-8:], 16) * SIZE
                < position(row["late_lsn"]) <= (int(end[-8:], 16) + 1) * SIZE, "invalid promoted bounds")
        previous = end
        child_files.update((row["base"], row["history"]))
    require(previous == child[-1] and latest["late_lsn"] == index["late_lsn"], "untracked WAL tail")
    require(set(index["pins"]) == parent_files | child_files, "unexpected sealed inventory")

    previous = 0
    bases = []
    for row in index["records"]:
        created, oldest = row["created"], row["original"]
        require(type(created) is int and type(oldest) is int and 0 < oldest <= created <= now
                and previous < created, "invalid retention clock")
        previous = created
        if now < min(created + LIFETIME, oldest + MAX_AGE):
            bases.append(row["base"])
        else:
            require(not bases, "expired data in a live chain")
    require(len(bases) >= 2, "two live replacements required")
    if len(bases) == 3:
        return Plan(frozenset(parent_files | child_files), frozenset(), tuple(bases))
    # Keep .history even when neither remaining base needs the old timeline's segments.
    keep = child_files - {name for name in child if name < middle["first"]}
    return Plan(frozenset(keep), frozenset((parent_files | child_files) - keep), tuple(bases))


def witnessed_accounts(index):
    with Archives() as store:
        accounts = store.coverage(index, f'{index["source"]}:1')
    require(len(accounts) == 1, "unexpected deletion count")
    return accounts


def proof(receipt, index):
    # The receipt binds all object digests and both replacement bases. Recheck the journal on resume.
    return hashlib.sha256(receipt + witnessed_accounts(index)[0].bytes).digest()


def authorize(repo, receipt, index, now):
    target = private(repo.root / "target", directory=True)
    require(not any(p.name in ("db", "wal") for p in target.iterdir()),
            "promoted publisher or restore present")
    require(repo.read("control", "promotion") == attestation(index), "unconfirmed branch point")
    plan = classify(index, repo.read("vault_b", HISTORY), now)
    require(plan.retire, "nothing to rotate")
    require(repo.read("control", "successor") == proof(receipt, index), "unverified replacement")
    return plan
