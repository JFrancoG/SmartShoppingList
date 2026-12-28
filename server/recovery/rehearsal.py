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


def cli(*args, refusal=None):
    result = subprocess.run([sys.executable, HERE / "local.py", *args], capture_output=True, text=True)
    if refusal is not None:
        expected = f"ALERT local-recovery {args[0]} blocked ({refusal})"
        check(result.returncode == 1 and result.stderr.strip() == expected, f"expected {expected}")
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
    if os.environ.get("SL_PITR") == "1":
        from pitr import prepare
        prepare(ROOT)
        return
    cli("monitor", refusal="missing daily backup")
    filename = cli("daily")
    cli("monitor")
    check(cli("cutoff").endswith(":0"), "unexpected initial cursor")
    if os.environ.get("SL_LOSS") == "1":
        from loss import prepare
        prepare(filename)
        return
    (ROOT / "name").write_text(filename)
    (ROOT / "old").write_bytes(HISTORY.read_bytes())


def cut():
    cli("monitor", refusal="unconfirmed cutoff")
    cutoff = cli("cutoff")
    check(cutoff.endswith(":1"), "missing acceptance")
    cli("checkpoint")
    cli("monitor")
    (ROOT / "cut").write_text(cutoff)
    with Cluster().connect(os.environ["SL_SOURCE"]) as db:
        if os.environ.get("SL_RECONCILE") == "1":
            from reconcile import capture
            capture(db, ROOT, (ROOT / "name").read_text(), cutoff)
        db.execute("ALTER TABLE account_deletion_jobs DISABLE TRIGGER local_acceptance")
        cli("daily", refusal="missing journal trigger")
        db.execute("ALTER TABLE account_deletion_jobs ENABLE TRIGGER local_acceptance")
        # Test expiry in a separate store. The retained export above is the disaster recovery input.
        with tempfile.TemporaryDirectory(dir=ROOT) as history, patch.dict(os.environ, SL_HISTORY=history):
            db.execute("UPDATE local_history.acceptances SET recorded_at = now() - interval '15 days'")
            cli("checkpoint")
            check(db.execute("SELECT floor_id, last_id FROM local_history.cursor_state").fetchone() == (1, 1),
                  "wrong retention floor")
            check(not db.execute("SELECT 1 FROM local_history.acceptances").fetchone(), "expired row retained")
            cli("monitor", refusal="missing coverage")
        db.execute("UPDATE local_history.cursor_state SET last_id = last_id + 1")
        cli("checkpoint", refusal="journal truncated")


def verify():
    filename = (ROOT / "name").read_text()
    cutoff = (ROOT / "cut").read_text()
    command = ("restore", filename, cutoff)
    key = Path(os.environ["SL_KEYS"]) / "recovery.key"
    cli(*command, refusal="FileNotFoundError")
    cli("keygen")
    cli(*command, refusal="InvalidTag")
    key.unlink()
    (ROOT / "escrow" / "recovery.key").rename(key)
    # Verify the inputs with the original key present, otherwise a missing key masks both checks.
    cli("restore", filename, f"{uuid.uuid4()}:1", refusal="unconfirmed cutoff")
    cli("restore", "../" + filename, cutoff, refusal="invalid snapshot name")
    for artifact in (BACKUPS / filename, HISTORY):
        original = artifact.read_bytes()
        artifact.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        cli(*command, refusal="InvalidTag")
        if artifact == HISTORY:
            artifact.write_bytes((ROOT / "old").read_bytes())
            cli(*command, refusal="unconfirmed cutoff")
        artifact.write_bytes(original)
    cluster = Cluster()
    with cluster.connect("postgres") as db:
        check(not db.execute("SELECT 1 FROM pg_database WHERE datname LIKE 'slrestore_%'").fetchone(),
              "invalid input reached restore")
    name = cli(*command)
    if os.environ.get("SL_RECONCILE") == "1":
        from reconcile import rehearse
        rehearse(cluster, ROOT, name, filename, cutoff)
    else:
        verify_survivor(cluster, name)


def verify_survivor(cluster, name, marker="verified"):
    with cluster.connect(name) as db:
        preview = os.environ.get("SL_LIVE_DELETIONS") == "1" and marker in ("before", "successor", "newest")
        if preview:
            check(db.execute("""
                SELECT position FROM rehearsal_future JOIN users USING (id)
                WHERE deleting_at IS NULL ORDER BY position
            """).fetchall() == [(3,), (4,)], "missing future accounts in preview")
        for table, field, expected in [
            ("users", "id", 1),
            ("app_sessions", "user_id", 1),
            ("apple_grants", "user_id", 1),
            ("group_memberships", "user_id", 1),
            ("groups", "administrator_user_id", 1),
            ("items", "created_by", 3),
        ]:
            total, retained = db.execute(f"""
                SELECT count(*), count(*) FILTER (WHERE {field} IN (SELECT id FROM rehearsal_control))
                FROM {table}
            """).fetchone()
            if preview:
                # The two future requests have not been made at this recovery point.
                per_user = {"app_sessions": 2, "items": 0}.get(table, 1)
                counts = db.execute(f"""
                    SELECT count(t.{field}) FROM rehearsal_future f LEFT JOIN {table} t ON t.{field} = f.id
                    GROUP BY f.position
                """).fetchall()
                check(counts == [(per_user,)] * 2, f"changed future account in {table}")
                total -= 2 * per_user
            check(total == retained == expected, f"unexpected rows in {table} after deletion replay")
        if os.environ.get("SL_LIVE_DELETIONS") == "1":
            db.execute("DROP TABLE rehearsal_future")
        check(db.execute("SELECT to_regnamespace('local_history') IS NULL").fetchone() == (True,), "history copied")
    (ROOT / marker).touch(exist_ok=False)


def loss():
    from loss import recover
    verify_survivor(Cluster(), recover(cli))


if __name__ == "__main__":
    {"snapshot": snapshot, "cut": cut, "verify": verify, "loss": loss}[sys.argv[1]]()
