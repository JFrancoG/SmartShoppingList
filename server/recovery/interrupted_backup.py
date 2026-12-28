"""Lose the original writer mid-stream and replace the unfinished backup after promotion."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from unittest.mock import patch

from psycopg import sql

from archive import LIFETIME, private, publish, require
import coordinated_retention as retention
import joint_handoff as handoff
from live_backups import backup_command, digest, in_flight, package, unpack
import live_rotation as live
from local import Cluster
import pitr
from pitr_archive import SIZE, tail_proof
from promotion_archive import HISTORY, attestation, dependencies, replacement_history
from receipt_continuity import receipts
from reconcile import refused
import vault
from wal_rotation import rotation_intent
import witness
from witness_handoff import destroy_source
from witness_recovery import writer


def interrupt(repo, receipt, plan, end, cutover):
    root = repo.root
    with in_flight(root, "sl54au-source") as (process, prefix, transfer, check_sender):
        transfer()
        with writer(root) as db:
            witness.wait_until(db, sql.SQL("SELECT last_archived_wal = {} FROM pg_stat_archiver")
                               .format(sql.Literal(end)))

        def lose_during_stream(lab):
            check_sender()
            require(process.poll() is None, "backup already exited")
            destroy_source(lab)
            rest, _ = process.communicate(timeout=30)
            require(process.returncode > 0 and prefix, "backup did not fail after writer loss")
            # Exercise the same unpacking gate as the successful path. Never publish this tar.
            with tempfile.TemporaryDirectory(dir=root) as scratch:
                refused(lambda: unpack(bytes(prefix) + rest, Path(scratch)), "incomplete physical backup")
            keep = plan.keep | set(live.frontier(receipt, end, 2))
            for folder in vault.VAULTS:
                expected = keep | plan.retire if folder == "vault_b" else keep
                require({p.name for p in (root / folder).iterdir()} == expected,
                        "partial backup entered the archive")
            print("PASS interrupted backup, active sender lost and incomplete transfer rejected", flush=True)

        return cutover(repo, receipt, plan, end, destroy=lose_during_stream)


def capture(repo, receipt, plan, record):
    """Start from scratch on timeline two. The failed stream supplies no input."""
    root = repo.root
    previous = record["child_end"]
    request = json.dumps([(rotation_intent(receipt, plan) + attestation(record)).hex(), previous]).encode()
    with (live.exclusive(repo.path("control", "receipt"), "other cleaner"),
          handoff.promoted(root) as db, patch.dict(os.environ, SL_SOCKET_DIR=str(root / "target"))):
        require(live.archive_tip(db) == previous and not repo.path("control", "release").exists(),
                "unexpected replacement frontier")
        repo.save("restart", request, ("control",))
        payload = subprocess.run(backup_command("sl54au-replacement"), env=Cluster().env, check=True,
                                 capture_output=True, timeout=90).stdout
        # Both final restores must reach a commit made strictly after pg_basebackup returned.
        db.execute("CREATE TABLE after_replacement AS SELECT 1 AS marker")
        lsn, = db.execute("SELECT pg_current_wal_insert_lsn()::text").fetchone()
        end = pitr.switch(db)
        witness.wait_until(db, sql.SQL("SELECT last_archived_wal = {} FROM pg_stat_archiver")
                           .format(sql.Literal(end)))
        require(live.archive_tip(db) == end, "replacement not archived")
        record.update(child_end=end, late_lsn=lsn)
        with live.exclusive(root / "control/system", "archive in flight"):
            _, child = dependencies(record, repo.read("vault_b", HISTORY))
            row, base = package(repo, None, previous, payload, child=child)
            name = row["base"]
            repo.save(name, base)
            repo.save("replacement", tail_proof(request + json.dumps(row, sort_keys=True).encode(), name, base),
                      ("control",))
            record["replacement"] = row
    print("PASS interrupted backup, fresh promoted backup verified against archived WAL", flush=True)


def replacement_pins(repo, cut, record, child):
    request = repo.read("control", "restart")
    expected, previous = json.loads(request)
    require(expected == cut.hex() and previous in child, "wrong replacement request")
    row = record["replacement"]
    require(row["major"] == 18 and row["segment_size"] == SIZE and 0 <= time.time() - row["time"] < LIFETIME,
            "expired or incompatible replacement")
    name = row["history"]
    require(repo.read("control", "replacement-history") == name.encode(), "unconfirmed replacement history")
    data = repo.read("vault_b", name)
    first, end, start, _ = replacement_history(name, data, previous)
    require(first in child and end in child and end < record["child_end"], "incomplete replacement coverage")
    base = "base." + first
    require((row["first"], row["end"], row["early_lsn"], row["base"]) == (first, end, start, base),
            "different replacement range")
    require(repo.read("control", "proof." + name) == tail_proof(cut, name, data), "wrong history proof")
    payload = repo.read("vault_b", base)
    require(row["pins"] == {name: digest(data), base: digest(payload)}, "different replacement contents")
    proof = tail_proof(request + json.dumps(row, sort_keys=True).encode(), base, payload)
    require(repo.read("control", "replacement") == proof, "wrong replacement proof")
    return row["pins"]


def check_faults(repo, receipt, plan, record, resume):
    row = record["replacement"]
    for folder, name in (("vault_a", row["base"]), ("vault_b", row["history"]), ("vault_a", row["first"])):
        path = repo.path(folder, name)
        sealed = private(path).read_bytes()
        path.unlink()
        refused(lambda: resume(repo, receipt, plan, record),
                "missing archive object" if folder == "vault_b" else "incomplete or unknown inventory")
        require(not repo.path("control", "release").exists(), "premature release")
        with witness.connect(repo.root) as sub, receipts(repo.root) as store:
            retention.held(repo, sub, store)
        publish(path, sealed)
    print("PASS interrupted backup, missing replacement, history and WAL blocked release", flush=True)
