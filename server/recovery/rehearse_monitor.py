"""Exercise the local observer against a disposable migrated server, subscriber and vaults."""
from contextlib import contextmanager
import json
import os
import socket
import subprocess
import sys
import time

from archive import Archives, DAY, publish
from local import Cluster, HERE
from monitor import http_checks, record
from rehearsal import check, cli, ROOT
from retention import SURFACES
import vault
import witness

SOURCE = "sl54a_local_testing"


def wait_for(predicate, label):
    deadline = time.monotonic() + 40
    while not predicate():
        check(time.monotonic() < deadline, label)
        time.sleep(0.25)


@contextmanager
def server():
    env = dict(DATABASE_HOST="127.0.0.1", DATABASE_PORT=os.environ["SL_PORT"], DATABASE_NAME=SOURCE,
               DATABASE_USERNAME="vapor_test", DATABASE_PASSWORD=os.environ["SL_PASSWORD"])
    with (ROOT / "server.log").open("ab") as log:
        process = subprocess.Popen([HERE.parent / ".build/debug/SmartShoppingListServer",
                                    "serve", "--env", "development", "--hostname", "127.0.0.1",
                                    "--port", os.environ["SL_HTTP_PORT"]], cwd=ROOT, env=env,
                                   stdout=log, stderr=subprocess.STDOUT)
        try:
            def ready():
                check(process.poll() is None, "server exited")
                try:
                    http_checks(int(os.environ["SL_HTTP_PORT"]))
                    return True
                except OSError:
                    return False
            wait_for(ready, "server unavailable")
            yield
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def probe(command="check", **changes):
    env = dict(os.environ, **changes) if command == "check" else {"SL_LAB": str(ROOT)}
    result = subprocess.run([sys.executable, HERE / "monitor.py", command],
                            env=env, capture_output=True, timeout=30)
    check(result.returncode in (0, 1) and not result.stderr, "observer error")
    alerts = json.loads(result.stdout)["alerts"]
    check(result.returncode == int(bool(alerts)), "incorrect observer status")
    return set(alerts)


def inventory():
    now = int(time.time())
    rows = {key: dict(observed=now, complete=True, limit=12 if key == "support" else 30,
                      count=0, oldest=None, marker=now-20*DAY, removed=now-DAY) for key in SURFACES}
    publish(ROOT / "supervisor/retention.json", json.dumps(dict(environment="lab", surfaces=rows)).encode())


def seed(db):
    db.execute("""
        INSERT INTO account_deletion_jobs
            (id,secret_hash,revision,state,created_at,accepted_at,completed_at,subject,expires_at,next_attempt_at)
        SELECT gen_random_uuid(),'private-sentinel','r',s, now()-age,
               CASE WHEN s <> 'prepared' THEN now()-age END,
               CASE WHEN s = 'completed' THEN now()-age END,
               CASE WHEN s = 'completed' THEN 'private-sentinel' END,
               now()+ttl, now()-age
        FROM (VALUES
            ('accepted', interval '25 hours', interval '29 days'),
            ('data_deleted', interval '8 days', interval '22 days'),
            ('completed', interval '8 days', interval '-1 day'),
            ('completed', interval '10 minutes', interval '6 days'),
            ('prepared', interval '40 minutes', interval '29 days'),
            ('prepared', interval '1 minute', interval '29 days')
        ) AS fixtures(s,age,ttl);
        INSERT INTO account_deletion_tokens(job_id,grant_id,ciphertext,key_version)
            SELECT id,gen_random_uuid(),'private-sentinel','v1' FROM account_deletion_jobs WHERE state='data_deleted';
        INSERT INTO account_deletion_challenges(id,job_id,expires_at)
            SELECT gen_random_uuid(),id,now()-interval '1 minute' FROM account_deletion_jobs
            WHERE state='prepared' AND created_at < now()-interval '30 minutes';
        INSERT INTO deleted_session_receipts VALUES
            ('private-sentinel',now()-interval '1 minute'),('keep',now()+interval '1 day')
    """)


def rehearse():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        os.environ["SL_HTTP_PORT"] = str(sock.getsockname()[1])
    inventory()
    with server():
        cli("install")
        name = cli("daily")
        with Archives() as store:
            vault.replicate(ROOT, store, name)
        witness.subscribe(ROOT)
        record(ROOT, "daily", "ok", int(time.time()))
        record(ROOT, "checkpoint", "ok", int(time.time()))
        check(not probe() and not probe("watch"), "unexpected initial alert")
        check(probe(SL_PASSWORD="invalid") == {"database_unavailable"}, "database alarm missing")
        check(not probe(), "database recovery missing")
        record(ROOT, "daily", "failed", int(time.time()))
        check(probe() == {"job_daily"}, "failed job hidden by recent copy")
        record(ROOT, "daily", "ok", int(time.time()))
        with witness.connect(ROOT) as subscriber:
            subscriber.execute("ALTER SUBSCRIPTION loss_witness DISABLE")
            try:
                wait_for(lambda: probe() == {"replication_unconfirmed"}, "missing replication alarm")
            finally:
                subscriber.execute("ALTER SUBSCRIPTION loss_witness ENABLE")
            wait_for(lambda: not probe(), "replication did not resume")
        copy = ROOT / "vault_b" / name / name
        saved = copy.rename(copy.with_suffix(".offline"))
        check(probe() == {"archive_unavailable"}, "lost copy undetected")
        saved.rename(copy)
        check(not probe(), "copy recovery missing")
        with Archives() as store:
            header, dump = store.snapshot(name)
            old = store.save_snapshot(dict(header, time=int(time.time()) - 15*DAY), dump)
            for directory in vault.VAULTS:
                version = vault.version(ROOT, directory, old)
                version.mkdir(mode=0o700)
                publish(version / old, (store.backups / old).read_bytes())
                publish(version / "history.enc", store.journal.read_bytes())
            store.prune()
        check(probe() == {"version_expired"}, "old version hidden by fresh daily copy")
        with Archives() as store:
            vault.expire(ROOT, store)
        check(not probe(), "expired version not retired")

    with Cluster().connect(SOURCE) as db:
        seed(db)
        expected = {"http_unavailable", "purge_overdue", "worker_stalled", "preparation_expired",
                    "challenge_expired", "token_expired", "revocation_overdue", "identity_expired", "tracking_expired", "session_retention"}
        check(probe() == expected, "missed outage or retention breach")
        before = len(list((ROOT / "primary").glob("*.json")))
        check(probe() == expected and len(list((ROOT / "primary").glob("*.json"))) == before, "duplicate alert")
        check(db.execute("SELECT count(*) FROM account_deletion_jobs").fetchone() == (6,), "observer wrote data")
        with server():
            wait_for(lambda: not probe(), "worker did not clear alerts")
            check(db.execute("SELECT token_hash FROM deleted_session_receipts").fetchall() == [("keep",)],
                  "wrong session retained")
            check(db.execute("""
                SELECT count(*), count(*) FILTER (WHERE state='completed' AND apple_outcome='manual_action_required'),
                       count(*) FILTER (WHERE state='prepared'), count(*) FILTER (WHERE subject IS NOT NULL)
                FROM account_deletion_jobs
            """).fetchone() == (5, 2, 1, 0), "worker retention mismatch")
            for table in ("account_deletion_challenges", "account_deletion_tokens"):
                check(not db.execute(f"SELECT FROM {table} LIMIT 1").fetchone(), "expired material retained")
    receipts = [json.loads(p.read_bytes()) for p in (ROOT / "primary").glob("*.json")]
    for event in ("open", "resolved"):
        check({row["code"] for row in receipts if row["event"] == event} ==
              expected | {"database_unavailable", "archive_unavailable", "job_daily",
                          "replication_unconfirmed", "version_expired"}, "delivery incomplete")
    check("private-sentinel" not in json.dumps(receipts), "unexpected alert content")
    (ROOT / "monitored").touch(exist_ok=False)


if __name__ == "__main__":
    rehearse()
