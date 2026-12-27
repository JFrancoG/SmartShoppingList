"""Rehearse the transition from three generations to two after losing the publisher."""
import json
import multiprocessing
import os
from pathlib import Path
import shutil

from archive import Archives, private, publish, require
from local import Cluster
from pitr import restore, stage
from pitr_archive import Repository, SEGMENT, SIZE, check_root
from reconcile import refused
import vault
from wal_rotation import CUT, classify, inspect, replacement_proof, retire
import witness


def interrupt(root, promoted):
    def after_vault(name):
        if name == "vault_a":
            os._exit(75)  # Abrupt loss of the cleaner, after the first directory was synced.

    from promotion_archive import PromotionRepository
    repo = PromotionRepository(root) if promoted else Repository(root)
    retire(repo, CUT, after_vault=after_vault, promoted=promoted)


def interrupt_between_vaults(root, before, after, *, promoted=False):
    process = multiprocessing.get_context("spawn").Process(target=interrupt, args=(root, promoted))
    process.start()
    process.join(60)
    if process.is_alive():
        process.kill()
        process.join()
    require(process.exitcode == 75, "unexpected cleaner exit")
    for folder, expected in zip(vault.VAULTS, (after.keep, before.keep), strict=True):
        require({p.name for p in (root / folder).iterdir()} == expected, "wrong interruption point")


def replay(repo, index, now, record, marker, earlier):
    require(record["base"] in classify(index, now).bases, "expired generation")
    root = repo.root
    cluster = Cluster()
    require(cluster.socket == (root / "target").resolve(), "unexpected target")
    history = witness.history(root)
    require(history["last"] == 1, "missing deletion")
    cutoff = f'{history["source"]}:{history["last"]}'
    with Archives() as store:
        store.write(store.journal, history)
        accounts = store.coverage(record, cutoff)
    require(len(accounts) == 1, "unexpected deletion count")
    stage(root, repo, record)
    restore(root, repo, cluster, record, accounts, earlier, marker=marker)
    shutil.rmtree(root / "target/wal")


def exercise(root):
    check_root(root)
    require(not (root / "source").exists() and not (root / "keys/recovery.key").exists(), "incomplete loss")
    vault.unseal(root)
    repo = Repository(root)
    receipt = repo.read("control", "receipt")
    index = json.loads(receipt)
    old, middle, latest = index["records"]
    before = classify(index, CUT - 1)
    after = classify(index, CUT)
    require(len(before.bases) == 3 and after.bases == (middle["base"], latest["base"])
            and before.keep == after.keep | after.retire, "wrong rotation boundary")
    sizes = inspect(repo, before.keep)
    print("PASS rotation, three physical generations verified in both vaults", flush=True)

    replay(repo, index, CUT - 1, old, "before", True)
    # Replay across the next backup, right up to the last archived change.
    successor = dict(middle, end=latest["end"], late_lsn=latest["late_lsn"])
    replay(repo, index, CUT - 1, successor, "successor", False)
    repo.save("successor", replacement_proof(receipt, successor["base"], successor["end"]), ("control",))
    print("PASS rotation, oldest timestamp and replacement through latest WAL restored", flush=True)

    refused(lambda: replay(repo, index, CUT, old, "expired", True), "expired generation")
    shared = repo.path("vault_b", latest["first"])
    data = private(shared).read_bytes()
    shared.unlink()
    refused(lambda: retire(repo, CUT), "incomplete or unknown inventory")
    require(not repo.path("control", "rotation").exists(), "unexpected rotation intent")
    publish(shared, data)
    require(inspect(repo, before.keep) == sizes, "premature cleanup")
    print("PASS rotation, expired restore and cleanup with missing shared WAL refused", flush=True)

    interrupt_between_vaults(root, before, after)
    final = retire(repo, CUT + 1)
    require(retire(repo, CUT + 2) == final and all(final[v] < sizes[v] for v in vault.VAULTS),
            "rotation not idempotent")
    print("PASS rotation, interrupted removal resumed and verified in both vaults", flush=True)

    shutil.rmtree(root / "vault_a")
    replay(repo, index, CUT + 2, middle, "earlier", True)
    replay(repo, index, CUT + 2, latest, "latest", False)
    print("PASS rotation, both remaining bases restored with both deletions", flush=True)
    retired = sum(bool(SEGMENT.fullmatch(n)) for n in after.retire)
    kept = sum(bool(SEGMENT.fullmatch(n)) for n in after.keep)
    print("ROTATION", json.dumps(dict(before=sizes, after=final, removed_wal=retired, retained_wal=kept,
                                      released_wal_bytes=retired * SIZE, remaining_bases=len(after.bases))))


if __name__ == "__main__":
    exercise(Path(os.environ["SL_LAB"]))
