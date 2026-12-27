"""Keep a fork recoverable until two new physical backups independently replace it."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

from archive import Archives, DAY, LIFETIME, private, publish, require
from local import Cluster, state
from origin_loss import connect
import pitr
from pitr_archive import SEGMENT, SIZE, check_root
from promotion_archive import CHILD, HISTORY, PARTIAL, PromotionRepository, dependencies
from reconcile import refused
from rehearse_promotion import lose_writer, wait_for_archive
from rehearse_rotation import interrupt_between_vaults
from timeline_rotation import classify, proof, witnessed_accounts
from vault import VAULTS
from wal_rotation import CUT, MAX_AGE, inspect, retire


def capture(root, repo, record):
    cluster = Cluster()
    system = private(root / "control/system").read_text()
    rows = [dict(first=record["first"], base="base", created=CUT - LIFETIME, original=CUT - MAX_AGE + 60)]
    with connect(root / "target") as db:
        require(state(db)["last"] == 0, "unexpected deletion cursor")
        for age, oldest in ((DAY, 29 * DAY), (1, DAY)):
            first = pitr.physical(cluster, root, repo, system, True, promoted=True)
            early = pitr.change_items(db, "Pan")
            target = db.execute("SELECT clock_timestamp()").fetchone()[0].isoformat()
            pitr.switch(db)
            late = pitr.change_items(db, "Avena")
            end = pitr.switch(db)
            wait_for_archive(root, end)
            rows.append(dict(first=first, base="base." + first, end=end, early_lsn=early, late_lsn=late,
                             target=target, created=CUT - age, original=CUT - oldest))
    names = {path.name for path in (root / "vault_b").iterdir()}
    histories = {name for name in names if name.endswith(".backup")}
    for row in rows:
        matches = [name for name in histories if name.startswith(row["first"] + ".")]
        require(len(matches) == 1, "ambiguous backup history")
        row["history"] = matches[0]
        histories.remove(matches[0])
    require(len(histories) == 1, "missing standby seed history")
    pins = {}
    for name in names:
        data = repo.read("vault_b", name)
        if SEGMENT.fullmatch(name) or CHILD.fullmatch(name) or PARTIAL.fullmatch(name):
            require(len(data) == SIZE, "invalid WAL length")
        pins[name] = hashlib.sha256(data).hexdigest()
    index = dict(record, records=rows, start=min(n for n in names if SEGMENT.fullmatch(n)),
                 seed=histories.pop(), partial=any(PARTIAL.fullmatch(n) for n in names), pins=pins,
                 child_end=end, late_lsn=late)
    before = classify(index, repo.read("vault_b", HISTORY), CUT - 1)
    inspect(repo, before.keep, pins=pins)
    return index


def replay(repo, index, now, number, marker, earlier):
    root = repo.root
    cluster = Cluster()
    require(cluster.socket == (root / "target").resolve(), "unexpected target")
    pitr.validate(index)
    history = repo.read("vault_b", HISTORY)
    plan = classify(index, history, now)
    row = index["records"][number]
    require(row["base"] in plan.bases, "expired generation")
    parent, child = dependencies(index, history)
    record = dict(index, base=row["base"])
    if number:
        child = child[child.index(row["first"]):]
        parent = []
        record.update(base_timeline=2, target=row["target"], early_lsn=row["early_lsn"])
        if earlier:
            record["late_lsn"] = row["late_lsn"]
    accounts = witnessed_accounts(index)
    wal = root / "target/wal"
    with tempfile.TemporaryDirectory(dir=root / "target") as scratch:
        for name in [row["base"], HISTORY, *parent, *child]:
            data = repo.read("vault_b", name)
            require(name in plan.keep and hashlib.sha256(data).hexdigest() == index["pins"][name],
                    "unverified recovery dependency")
            if name != row["base"]:
                publish(Path(scratch) / name, data)
        Path(scratch).rename(wal)
    pitr.restore(root, repo, cluster, record, accounts, earlier, baseline=3, marker=marker)
    shutil.rmtree(wal)


def exercise(root):
    check_root(root)
    require(os.environ.get("SL_TIMELINE_ROTATION") == "1", "wrong lab")
    _, journal = lose_writer(root)
    repo = PromotionRepository(root)
    receipt = repo.read("control", "receipt")
    index = json.loads(receipt)
    history = repo.read("vault_b", HISTORY)
    before, after = (classify(index, history, now) for now in (CUT - 1, CUT))
    sizes = inspect(repo, before.keep, pins=index["pins"])
    require(before.keep == after.keep | after.retire and HISTORY in after.keep, "incorrect rotation")
    refused(lambda: retire(repo, CUT), "multi-timeline archive protected")
    refused(lambda: retire(repo, CUT - 1, promoted=True), "nothing to rotate")
    refused(lambda: retire(repo, CUT, promoted=True), "missing archive object")
    with Archives() as store:
        store.write(store.journal, journal)
    print("PASS timeline rotation, live parent and unverified replacements protected", flush=True)

    replay(repo, index, CUT - 1, 0, "parent", True)
    replay(repo, index, CUT - 1, 0, "across", False)
    replay(repo, index, CUT - 1, 1, "oldest-live", True)
    replay(repo, index, CUT - 1, 1, "successor", False)
    replay(repo, index, CUT - 1, 2, "newest", False)
    repo.save("successor", proof(receipt, index), ("control",))
    print("PASS timeline rotation, both PITR targets and latest state from all three bases verified", flush=True)

    refused(lambda: replay(repo, index, CUT, 0, "expired", True), "expired generation")
    with Archives() as store:
        store.write(store.journal, dict(journal, rows=[]))
    refused(lambda: retire(repo, CUT, promoted=True), "journal gap")
    with Archives() as store:
        store.write(store.journal, journal)
    shared = index["records"][-1]["first"]
    for name in (HISTORY, shared):
        path = repo.path("vault_b", name)
        sealed = private(path).read_bytes()
        publish(path, sealed[:-1] + bytes([sealed[-1] ^ 1]), replace=True)
        refused(lambda: retire(repo, CUT, promoted=True), "archive authentication failed")
        publish(path, sealed, replace=True)
    require(not repo.path("control", "rotation").exists() and inspect(repo, before.keep) == sizes,
            "premature cleanup")
    print("PASS timeline rotation, expired restore, damaged history, shared WAL and journal gap rejected", flush=True)

    interrupt_between_vaults(root, before, after, promoted=True)
    path = repo.path("vault_a", shared)
    held = path.rename(root / "control/held")
    refused(lambda: retire(repo, CUT + 1, promoted=True), "incomplete or unknown inventory")
    require(repo.path("vault_b", "base").is_file(), "unsafe resume")
    held.rename(path)
    final = retire(repo, CUT + 1, promoted=True)
    require(retire(repo, CUT + 2, promoted=True) == final and all(final[v] < sizes[v] for v in VAULTS),
            "rotation not idempotent")
    print("PASS timeline rotation, interrupted removal resumed only with intact live dependencies", flush=True)

    shutil.rmtree(root / "vault_a")
    replay(repo, index, CUT + 2, 1, "earlier", True)
    replay(repo, index, CUT + 2, 2, "latest", False)
    print("PASS timeline rotation, both child bases recovered from one vault with both deletions", flush=True)
    print("TIMELINE", json.dumps(dict(
        before=sizes, after=final, parent_removed=sum(bool(SEGMENT.fullmatch(n)) for n in after.retire),
        child_removed=sum(bool(CHILD.fullmatch(n)) for n in after.retire),
        child_kept=sum(bool(CHILD.fullmatch(n)) for n in after.keep), remaining_bases=len(after.bases))))


if __name__ == "__main__":
    exercise(Path(os.environ["SL_LAB"]))
