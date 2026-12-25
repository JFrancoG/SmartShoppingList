#!/usr/bin/env python3
"""Crash and restart a test-only Vapor host against a disposable PostgreSQL cluster."""

import http.client
import json
import os
import secrets
import subprocess
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

SERVER = Path(__file__).resolve().parent
ENV = {key: os.environ[key] for key in ("PATH", "HOME")}
DB = "sl54e_deletion_testing"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def until(description, check, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.05)
    raise RuntimeError(f"Timed out waiting for {description}")


@contextmanager
def cluster(root):
    data = root / "data"
    socket = ["-h", root, "-p", "55433", "-U", "vapor_test"]
    control = ["pg_ctl", "-D", data, "-w", "-t", "20"]

    def run(*args, sql=None):
        return subprocess.run(args, input=sql, text=True, check=True, env=ENV,
                              stdout=subprocess.PIPE, timeout=30).stdout.strip()

    def query(statement):
        return run("psql", "-XwqAt", "-v", "ON_ERROR_STOP=1", *socket, "-d", DB, sql=statement)

    run("initdb", "-D", data, "--locale=C", "--encoding=UTF8", "--auth-local=trust",
        "--auth-host=reject", "-U", "vapor_test")
    try:
        run(*control, "-l", root / "postgres.log", "-o", f"-h '' -p 55433 -k {root}", "start")
        run("createdb", *socket, DB)
        yield query
    finally:
        if (data / "postmaster.pid").exists():
            run(*control, "-m", "fast", "stop")


@contextmanager
def host(root):
    port = root / "port"
    for name in ("crash", "crashing", "port"):
        (root / name).unlink(missing_ok=True)
    with (root / "host.log").open("w") as log:
        process = subprocess.Popen(
            ["swift", "test", "--skip-build", "--filter", "deletionResilienceServer"],
            cwd=SERVER, env=dict(ENV, SL_DELETION_LAB=str(root)),
            stdout=log, stderr=subprocess.STDOUT,
        )

        def ready():
            require(process.poll() is None, "Test host exited before listening. Check the Swift test build.")
            return port.exists()

        def crash():
            require(process.poll() is None, "Test host stopped before fault injection")
            (root / "crash").touch()
            code = process.wait(timeout=15)
            require(code != 0 and (root / "crashing").exists(), "Host did not acknowledge the crash")

        try:
            until("loopback server", ready, timeout=60)
            yield int(port.read_text()), crash
            if not (root / "crashing").exists():
                require(process.poll() is None, "Test host exited early")
                (root / "stop").touch()
                require(process.wait(timeout=20) == 0, "Test host failed on shutdown")
        finally:
            if process.poll() is None:
                (root / "crash").touch()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def request(port, path, token=None, body=None, expected=200):
    headers = {"X-SmartList-Contract": "0.6", "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=25)
    try:
        if body is None:
            connection.request("GET", "/v1/" + path, headers=headers)
        else:
            connection.request("POST", "/v1/" + path, json.dumps(body), headers)
        response = connection.getresponse()
        require(response.status == expected, f"{path} expected HTTP {expected}, got {response.status}")
        return json.load(response)
    finally:
        connection.close()


def check_receipt(port, receipt, state, outcome=None):
    status = request(port, "account/deletions/status", body=receipt)
    require(status == {"operationId": receipt["operationId"], "status": state,
                       "appleRevocationOutcome": outcome}, f"Unexpected receipt at {state}")


def check_session(port, fixture):
    for role in ("owner", "member"):
        result = request(port, "account/deletion-session-status", fixture[role], {})
        require(result["deletionAccepted"] is (role == "member"), f"Wrong session result for {role}")
    request(port, "account/deletion-preview", fixture["member"], expected=401)


def check_job(query, receipt, state):
    require(query("SELECT id, state FROM account_deletion_jobs") == f"{receipt['operationId']}|{state}",
            f"Expected exactly one original job in {state}")


def lose_response(root, query, receipt):
    with host(root) as (port, crash), ThreadPoolExecutor(max_workers=1) as clients:
        fixture = json.loads((root / "fixture").read_text())
        member = fixture["member"]
        preview = request(port, "account/deletion-preview", member)
        preparation = dict(receipt, revision=preview["revision"])
        challenge = request(port, "account/deletion-challenges", member, preparation, 201)
        proof = fixture["subject"] + "|" + challenge["nonce"]
        payload = dict(preparation, challengeId=challenge["id"], identityToken=proof, authorizationCode=proof)
        path = "account/deletions"
        pending = clients.submit(request, port, path, member, payload, 202)
        try:
            until("first challenge claim", lambda: any(root.glob("exchange-*")) or pending.done())
            if pending.done():
                pending.result()
                raise RuntimeError("Acceptance bypassed the exchange barrier")
            duplicate = request(port, path, member, payload, 401)
            require(duplicate["code"] == "invalid_deletion_proof", "Concurrent proof was not rejected")
            (root / "allow-exchange").touch()
            until("committed acceptance", lambda: (root / "committed").exists() or pending.done())
            if pending.done():
                pending.result()
                raise RuntimeError("Acceptance reached the client before the crash")
            check_job(query, receipt, "accepted")
            check_session(port, fixture)
            request(port, path, member, payload, 401)
            require(len(list(root.glob("exchange-*"))) == 1, "Duplicate exchange")
        finally:
            crash()
        try:
            pending.result(timeout=5)
        except (http.client.RemoteDisconnected, ConnectionResetError):
            pass
        else:
            raise RuntimeError("The client received the acceptance response")
    print("PASS concurrent submission, replay and lost HTTP response after commit", flush=True)
    return fixture


def interrupt_purge(root, query, receipt):
    # The last DELETE is inside the transaction that copies grants and removes shopping data.
    snapshot = "SELECT to_jsonb(i) FROM items i ORDER BY id"
    before = query(snapshot)
    require(query("SELECT name FROM items ORDER BY name") == "Café\nPan", "Missing shared products")
    query("""
        CREATE FUNCTION pause_purge() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_sleep(90);
            RETURN OLD;
        END $$;
        CREATE TRIGGER pause_purge BEFORE DELETE ON users FOR EACH ROW EXECUTE FUNCTION pause_purge();
    """)
    paused = """FROM pg_stat_activity WHERE datname=current_database() AND wait_event='PgSleep'
                AND query LIKE 'DELETE FROM users%'"""
    with host(root) as (_, crash):
        until("worker inside purge", lambda: query("SELECT count(*) " + paused) == "1")
        crash()
    # PostgreSQL may continue sleeping after the client disconnects. Cancel only the test trigger's statement.
    query("SELECT pg_cancel_backend(pid) " + paused)
    query("SET lock_timeout='5s'; DROP TRIGGER pause_purge ON users; DROP FUNCTION pause_purge();")
    check_job(query, receipt, "accepted")
    require(query(snapshot) == before, "Partial purge after crash")
    require(query("SELECT count(*) FROM users") == "2", "User lost before purge commit")
    require(query("SELECT count(*) FROM account_deletion_tokens") == "0", "Partial revocation checkpoint")
    require(query("""SELECT count(*) FROM account_deletion_jobs
                     WHERE lease_id IS NOT NULL AND lease_until > clock_timestamp()""") == "1", "Missing lease")
    require(not any(root.glob("revoke-*")), "Revocation preceded purge commit")
    print("PASS crash during purge, rollback and durable lease", flush=True)


def check_survivor(port, query, fixture, original):
    require(query("SELECT to_jsonb(i) FROM items i") == original, "Surviving product changed")
    require(query("""SELECT count(*) FROM users u JOIN group_memberships m ON m.user_id=u.id
                     JOIN items i ON i.group_id=m.group_id AND i.created_by=u.id
                     JOIN app_sessions s ON s.user_id=u.id WHERE s.revoked_at IS NULL""") == "1",
            "Surviving product, membership or session missing")
    require(query("SELECT count(*) FROM users") == query("SELECT count(*) FROM app_sessions") == "1",
            "Departing user or session retained")
    stores = f"groups/{fixture['group']}/stores"
    store, = request(port, stores, fixture["owner"])["stores"]
    require(store["name"] == "Mercado", "Store name changed")
    page = request(port, f"{stores}/{store['id']}/items", fixture["owner"])
    require([item["name"] for item in page["items"]] == ["Pan"], "Unexpected shared list")
    check_session(port, fixture)


def check_revocations(root, outcomes):
    actual = sorted(path.name.split("-")[1:3] for path in root.glob("revoke-*"))
    expected = sorted([outcome, grant] for outcome in outcomes for grant in ("original", "new"))
    require(actual == expected, "Missing or duplicate revocation attempt")


def recover(root, query, receipt, fixture):
    original = query("SELECT to_jsonb(i) FROM items i WHERE name='Pan'")
    with host(root) as (port, _):
        check_receipt(port, receipt, "accepted")
        wrong = dict(receipt, statusSecret=secrets.token_urlsafe(32))
        request(port, "account/deletions/status", body=wrong, expected=404)
        # Advance only the two deadlines. The lifecycle worker must select and finish the work unaided.
        require(query("""UPDATE account_deletion_jobs SET lease_until=clock_timestamp()-interval '1 second'
                         WHERE state='accepted' AND lease_until>clock_timestamp() RETURNING 1""") == "1",
                "Worker did not respect the existing lease")
        until("durable revocation retry", lambda: query("""
            SELECT count(*) FROM account_deletion_jobs WHERE state='data_deleted' AND lease_id IS NULL
            AND next_attempt_at > clock_timestamp()+interval '4 minutes'
        """) == "1")
        check_job(query, receipt, "data_deleted")
        check_receipt(port, receipt, "data_deleted")
        check_revocations(root, ["failed"])
        require(query("""SELECT count(DISTINCT grant_id) FROM account_deletion_tokens
                         WHERE octet_length(ciphertext)>0""") == "2", "Missing retry material")
        check_survivor(port, query, fixture, original)
        print("PASS automatic lease recovery, provider outage, deferred retries and shared data", flush=True)

        (root / "online").touch()
        require(query("""UPDATE account_deletion_jobs SET next_attempt_at=clock_timestamp()
                         WHERE state='data_deleted' AND lease_id IS NULL RETURNING 1""") == "1",
                "Missing deferred job")
        until("completion", lambda: query("SELECT state FROM account_deletion_jobs") == "completed")
        check_job(query, receipt, "completed")
        check_receipt(port, receipt, "completed", "confirmed")
        request(port, "account/deletions/status", body=wrong, expected=404)
        check_revocations(root, ["failed", "ok"])
        require(query("SELECT count(*) FROM account_deletion_tokens") == "0", "Retained revocation material")
        check_survivor(port, query, fixture, original)
    print("PASS original receipt, one completed job, both synthetic revocations and cleanup", flush=True)


def main():
    os.umask(0o077)
    for name in (".env", ".env.testing", ".env.development"):
        require(not (SERVER / name).exists(), "Use a clean worktree without Vapor dotenv files")
    with tempfile.TemporaryDirectory(prefix="sl54e-", dir="/tmp") as directory:
        root = Path(directory)
        receipt = {"operationId": str(uuid.uuid4()), "statusSecret": secrets.token_urlsafe(32)}
        with cluster(root) as query:
            fixture = lose_response(root, query, receipt)
            interrupt_purge(root, query, receipt)
            recover(root, query, receipt, fixture)


if __name__ == "__main__":
    main()
