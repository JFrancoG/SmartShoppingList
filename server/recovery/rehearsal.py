"""Assertions for rehearse.sh. The source and target run in different processes and clusters."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch
import uuid

from local import Cluster, HERE

ROOT = Path(os.environ["SL_LAB"])
BACKUPS = Path(os.environ["SL_BACKUPS"])
HISTORY = Path(os.environ["SL_HISTORY"]) / "history.enc"


def check(ok, label):
    if not ok:
        raise RuntimeError(label)


def cli(*args, fail=False):
    result = subprocess.run([sys.executable, HERE / "local.py", *args], capture_output=True, text=True)
    if fail:
        check(result.returncode != 0 and result.stderr.startswith("ALERT local-recovery"), "expected refusal")
    elif result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout.strip()


def snapshot():
    cli("install")
    # A rejected transaction cannot consume a position or leave an orphan event.
    with Cluster().connect(os.environ["SL_SOURCE"]) as db:
        with db.transaction(force_rollback=True):
            db.execute("UPDATE account_deletion_jobs SET accepted_at = now() WHERE state = 'prepared'")
            check(db.execute("SELECT count(*) FROM local_history.acceptances").fetchone() == (1,), "trigger")
    cli("monitor", fail=True)
    filename = cli("daily")
    cli("monitor")
    check(cli("cutoff").endswith(":0"), "unexpected initial cursor")
    (ROOT / "name").write_text(filename)
    (ROOT / "old").write_bytes(HISTORY.read_bytes())


def cut():
    cli("monitor", fail=True)
    cutoff = cli("cutoff")
    check(cutoff.endswith(":1"), "missing acceptance")
    cli("checkpoint")
    cli("monitor")
    (ROOT / "cut").write_text(cutoff)
    with Cluster().connect(os.environ["SL_SOURCE"]) as db:
        db.execute("ALTER TABLE account_deletion_jobs DISABLE TRIGGER local_acceptance")
        cli("daily", fail=True)
        db.execute("ALTER TABLE account_deletion_jobs ENABLE TRIGGER local_acceptance")
        # Test expiry in a separate store. The retained export above is the disaster recovery input.
        with tempfile.TemporaryDirectory(dir=ROOT) as history, patch.dict(os.environ, SL_HISTORY=history):
            db.execute("UPDATE local_history.acceptances SET recorded_at = now() - interval '15 days'")
            cli("checkpoint")
            check(db.execute("SELECT floor_id, last_id FROM local_history.cursor_state").fetchone() == (1, 1),
                  "wrong retention floor")
            check(not db.execute("SELECT 1 FROM local_history.acceptances").fetchone(), "expired row retained")
            cli("monitor", fail=True)
        db.execute("UPDATE local_history.cursor_state SET last_id = last_id + 1")
        cli("checkpoint", fail=True)


def verify():
    filename = (ROOT / "name").read_text()
    cutoff = (ROOT / "cut").read_text()
    command = ("restore", filename, cutoff)
    cli("restore", filename, f"{uuid.uuid4()}:1", fail=True)
    cli("restore", "../" + filename, cutoff, fail=True)
    key = Path(os.environ["SL_KEYS"]) / "recovery.key"
    cli(*command, fail=True)
    cli("keygen")
    cli(*command, fail=True)
    key.unlink()
    (ROOT / "escrow" / "recovery.key").rename(key)
    for artifact in (BACKUPS / filename, HISTORY):
        original = artifact.read_bytes()
        artifact.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        cli(*command, fail=True)
        if artifact == HISTORY:
            artifact.write_bytes((ROOT / "old").read_bytes())
            cli(*command, fail=True)
        artifact.write_bytes(original)
    cluster = Cluster()
    with cluster.connect("postgres") as db:
        check(not db.execute("SELECT 1 FROM pg_database WHERE datname LIKE 'slrestore_%'").fetchone(),
              "invalid input reached restore")
    name = cli(*command)
    with cluster.connect(name) as db:
        for table, field in [("users", "id"), ("app_sessions", "user_id"),
                             ("apple_grants", "user_id"), ("items", "created_by")]:
            total, retained = db.execute(f"""
                SELECT count(*), count(*) FILTER (WHERE {field} IN (SELECT id FROM rehearsal_control))
                FROM {table}
            """).fetchone()
            check(total == retained and (total == 3 if table == "items" else total > 0), table)
        check(db.execute("SELECT count(*) FROM groups").fetchone() == (1,), "group")
        check(db.execute("SELECT to_regnamespace('local_history') IS NULL").fetchone() == (True,), "history copied")
    print("PASS isolated restore, post-snapshot deletion, survivor, missing/wrong key, tamper, stale history and gaps")


if __name__ == "__main__":
    {"snapshot": snapshot, "cut": cut, "verify": verify}[sys.argv[1]]()
