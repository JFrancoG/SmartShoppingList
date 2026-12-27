"""Continue the original archive after a real standby promotion, then lose the new writer."""
import json
import os
from pathlib import Path
import shutil
import sys
import time

from archive import Archives, private, publish, require
from local import Cluster, HERE
from origin_loss import connect, control, eligible, promote, seed_standby, source_instance
import pitr
from pitr_archive import SIZE, check_root
from promotion_archive import HISTORY, PromotionRepository, attestation, stage, verify
from reconcile import refused
import vault
import witness


def wait_for_archive(root, name):
    deadline = time.monotonic() + 30
    while not all((root / d / name).is_file() for d in vault.VAULTS):
        require(time.monotonic() < deadline, "archive timeout")
        time.sleep(0.1)


def prepare(root):
    source, target = root / "source", root / "target"
    with connect(source) as primary, primary.transaction():
        primary.execute((HERE / "install.sql").read_text())
    _, record = pitr.prepare_archive(root, baseline=3)
    repo = PromotionRepository(root)
    with connect(source) as primary:
        seed_standby(primary, source, target, role="origin_stream", name="sl54ab", archive_after_promotion=True)
        primary.execute("ALTER SYSTEM SET synchronous_standby_names = 'sl54ab'")
        primary.execute("SELECT pg_reload_conf()")
        witness.wait_until(primary, """
            SELECT current_setting('synchronous_commit') = 'remote_apply' AND EXISTS (
                SELECT FROM pg_stat_replication WHERE application_name = 'sl54ab' AND state = 'streaming'
                AND sync_state = 'sync' AND usename = 'origin_stream')
        """)
        primary.execute("CREATE TABLE promotion_probe(id int PRIMARY KEY)")
        record["end"] = pitr.switch(primary)
        wait_for_archive(root, record["end"])
        with connect(target) as standby:
            pin = witness.identity(standby)
            refused(lambda: eligible(standby, root, pin), "primary not destroyed")
            primary.execute("INSERT INTO promotion_probe VALUES (1)")
            record["ack"] = primary.execute("SELECT pg_current_wal_insert_lsn()::text").fetchone()[0]
            require(standby.execute("SELECT id FROM promotion_probe").fetchall() == [(1,)], "standby behind")
        origin = source_instance(source)
    require(source_instance(source) == origin, "primary changed")
    control(source, "stop")
    require(not (source / "db/postmaster.pid").exists(), "primary still running")
    shutil.rmtree(source)
    started = time.monotonic()
    with connect(target) as standby:
        witness.wait_until(standby, """
            SELECT NOT EXISTS (SELECT FROM pg_stat_wal_receiver)
                AND pg_last_wal_replay_lsn() >= pg_last_wal_receive_lsn()
        """)
        eligible(standby, root, pin)
        record["fork"] = standby.execute("SELECT pg_last_wal_replay_lsn()::text").fetchone()[0]
        repo.save("promotion", attestation(record), ("control",))
        print("PASS promotion, verified synchronous receipt and destroyed original writer", flush=True)
        promote(standby, target)
        standby.execute("CHECKPOINT")
        require(standby.execute("SELECT timeline_id FROM pg_control_checkpoint()").fetchone() == (2,),
                "unexpected promoted timeline")
        standby.execute("INSERT INTO promotion_probe VALUES (2)")
        pitr.switch(standby)
    os.environ["SL_SOCKET_DIR"] = str(target)
    witness.subscribe(root, promoted=True)
    with connect(target) as writer:
        record["late_lsn"] = pitr.change_items(writer, "Avena")
        record["child_end"] = pitr.switch(writer)
        pitr.check_promotion_replay(writer, False)
    wait_for_archive(root, HISTORY)
    wait_for_archive(root, record["child_end"])
    verify(repo, record)
    record["promotion_s"] = time.monotonic() - started
    if os.environ.get("SL_TIMELINE_ROTATION") == "1":
        from rehearse_timeline_rotation import capture
        record = capture(root, repo, record)
    repo.save("receipt", json.dumps(record).encode(), ("control",))
    publish(root / "writer.pin", source_instance(target))
    print("PASS promotion, both vaults verified across the timeline switch", flush=True)


def reject_damage(root, repo, record, parent, child):
    def attempt():
        stage(root, repo, record)

    for name in (HISTORY, parent[-1], child[0], child[-1]):
        path = repo.path("vault_b", name)
        sealed = private(path).read_bytes()
        path.unlink()
        refused(attempt, "missing archive object")
        publish(path, sealed[:-1] + bytes([sealed[-1] ^ 1]))
        refused(attempt, "archive authentication failed")
        publish(path, sealed, replace=True)
    refused(lambda: stage(root, repo, dict(record, fork="0/1")), "unconfirmed branch point")
    require(not (root / "target/wal").exists(), "partial restore exposed")


def lose_writer(root):
    target = root / "target"
    require(not (root / "source").exists() and private(root / "writer.pin").read_bytes() == source_instance(target),
            "unexpected second writer")
    started = time.monotonic()
    control(target, "stop")
    require(not (target / "db/postmaster.pid").exists(), "promoted writer still running")
    shutil.rmtree(target)
    target.mkdir(mode=0o700)
    (root / "keys/recovery.key").unlink()
    history = witness.history(root)
    require(history["last"] == 1, "missing witnessed deletion")
    vault.unseal(root)
    return started, history


def recover(root):
    from wal_rotation import CUT, retire

    started, history = lose_writer(root)
    repo = PromotionRepository(root)
    record = json.loads(repo.read("control", "receipt"))
    pitr.validate(record)
    parent, child = verify(repo, record)
    refused(lambda: retire(repo, CUT), "multi-timeline archive protected")
    verify(repo, record)
    print("PASS promotion, second writer lost and cross-timeline cleanup refused", flush=True)
    shutil.rmtree(root / "vault_a")
    reject_damage(root, repo, record, parent, child)
    cutoff = f'{history["source"]}:{history["last"]}'
    with Archives() as store:
        store.write(store.journal, dict(history, rows=[]))
        refused(lambda: store.coverage(record, cutoff), "journal gap")
        store.write(store.journal, history)
        accounts = store.coverage(record, cutoff)
    require(len(accounts) == 1, "unexpected deletion count")
    print("PASS promotion, incomplete WAL, history and deletion evidence rejected", flush=True)
    restore_start = time.monotonic()
    stage(root, repo, record)
    cluster = Cluster()
    require(cluster.socket == (root / "target").resolve(), "unexpected restore target")
    _, verified = pitr.restore(root, repo, cluster, record, accounts, False, baseline=3)
    print("PASS promotion, new timeline restored with both receipts and both deletions", flush=True)
    earlier, _ = pitr.restore(root, repo, cluster, record, accounts, True, baseline=3)
    print("PASS promotion, original timestamp restored with both deletions", flush=True)
    print("PROMOTION", json.dumps(dict(
        parent_segments=len(parent), child_segments=len(child), wal_bytes=(len(parent) + len(child)) * SIZE,
        base_bytes=repo.path("vault_b", "base").stat().st_size,
        history_bytes=repo.path("vault_b", HISTORY).stat().st_size,
        promotion_s=record["promotion_s"], loss_to_verified_s=verified - started,
        latest_s=verified - restore_start, earlier_s=earlier)))


if __name__ == "__main__":
    root = Path(os.environ["SL_LAB"])
    check_root(root)
    require(os.environ.get("SL_WAL_PROMOTION") == "1", "promotion lab only")
    if sys.argv[1:] == ["promote-wal"]:
        prepare(root)
    elif sys.argv[1:] == ["recover"]:
        recover(root)
    else:
        raise SystemExit(2)
