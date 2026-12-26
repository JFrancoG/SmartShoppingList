"""Measure HTTP availability while a real commit waits for the private physical standby."""
from contextlib import closing
import http.client
import json
import os
import select
import socket
import sys
import time
from uuid import UUID, uuid4

from alerts import tick
from archive import Blocked, private, publish, require
from network_partition import confirm_read_only, events
from origin_loss import applied, connect, control, laboratory, receipt
from reconcile import inventory, verify
from redundancy import SYNC, validate_pair, validate_stream
from witness import identity, wait_until

WAITING = """
    SELECT count(*) = 1 FROM pg_stat_activity WHERE datname = current_database()
        AND backend_type = 'client backend' AND wait_event = 'SyncRep'
"""
INCIDENT = "synchronous_replica_unavailable"


class LocalHTTP(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=5)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.path))


class Client:
    def __init__(self, root, group, token):
        self.path = root / "api.sock"
        self.endpoint = f"/v1/groups/{UUID(group)}/item-batches"
        self.headers = {"Authorization": f"Bearer {token}", "X-SmartList-Contract": "0.6",
                        "Content-Type": "application/json"}

    def send(self, connection, batch=None):
        if batch is None:
            connection.request("GET", "/v1/me", headers=self.headers)
        else:
            connection.request("POST", self.endpoint, json.dumps(batch), self.headers)

    def request(self, status, batch=None):
        with closing(LocalHTTP(self.path)) as conn:
            self.send(conn, batch)
            return response(conn, status)

    def alive(self):
        with closing(LocalHTTP(self.path)) as conn:
            conn.request("GET", "/hello")
            require(response(conn, 200) == b"Hello, world!", "liveness failed")


def response(conn, status):
    with conn.getresponse() as result:
        require(result.status == status, f"unexpected HTTP {result.status} instead of {status}")
        if status == 503:
            require(result.getheader("Retry-After") == "1", "missing backoff")
        return result.read()


def batch(name):
    return {"operationId": str(uuid4()), "items": [{"name": name, "quantity": None, "store": {"newName": "Mercado"}}]}


def observe(root, writer, *, expected_ready):
    """Sample only after verifying the topology. A failed sample must not leave the old permit live."""
    permit = root / "admit-api"
    permit.unlink(missing_ok=True)
    ready = writer.execute(SYNC).fetchone() == (True,) and writer.execute("""
        SELECT NOT EXISTS (SELECT FROM pg_stat_activity WHERE datname = current_database()
            AND wait_event = 'SyncRep')
    """).fetchone() == (True,)
    active = tick(root, int(time.time()), {INCIDENT: not ready})
    require(active == ([] if ready else [INCIDENT]), "incorrect availability alert")
    require(ready == expected_ready, "unexpected write readiness")
    if ready:
        publish(permit, b"ready")


def pending(*connections):
    # A client deadline is not a transaction rollback. Keep the original requests for later comparison.
    readable, _, _ = select.select([c.sock for c in connections], [], [], 0.25)
    require(not readable, "early HTTP response or disconnect")


def check_inventory(writer, standby, root, results):
    events(writer)
    applied(standby)
    verify(writer, 3, extra_items=2 + len(results))
    receipt(writer, private(root / "client-receipt").read_text())
    receipt(writer, private(root / "protected-receipt").read_text(), "Avena")
    for request, body in results:
        receipt(writer, body.decode(), request["items"][0]["name"])
        require(writer.execute("""
            SELECT body FROM mutation_receipts WHERE operation_type = 'addItems' AND operation_id = %s
        """, (request["operationId"],)).fetchall() == [(body.decode(),)], "wrong operation receipt")
    count = writer.execute("SELECT count(*) FROM mutation_receipts WHERE operation_type = 'addItems'").fetchone()
    require(count == (2 + len(results),), "unexpected receipt count")
    state = inventory(writer)
    require(state == inventory(standby), "replacement drift")
    return state


def exercise(root, writer, client, write, read):
    replacement = root / "replacement"
    boot = private(root / "replacement.pin").read_bytes()
    require(identity(writer) == private(root / "resumed.pin").read_bytes(), "writer changed")
    with connect(replacement) as standby:
        validate_pair(root, writer, standby, boot, protected=True)
    for name in ("supervisor", "primary", "secondary"):
        (root / name).mkdir(mode=0o700)
    client.alive()
    client.request(503)
    observe(root, writer, expected_ready=True)
    account = json.loads(client.request(200))
    first, second = batch("Lentejas"), batch("Garbanzos")

    start = time.monotonic_ns()
    control(replacement, "stop")
    try:
        wait_until(writer, "SELECT NOT EXISTS (SELECT FROM pg_stat_replication)")
        # One request slips past the last positive observation. Do not weaken remote_apply.
        client.send(write, first)
        wait_until(writer, WAITING)
        detected = time.monotonic_ns()
        require(writer.execute(SYNC).fetchone() == (False,), "unexpected write readiness")
        client.send(read)
        wait_until(writer, """
            SELECT EXISTS (SELECT FROM pg_stat_activity r JOIN pg_stat_activity w
                ON w.pid = ANY(pg_blocking_pids(r.pid))
                WHERE r.datname = current_database() AND w.wait_event = 'SyncRep'
                    AND r.wait_event_type = 'Lock')
        """)
        client.alive()
        client.request(503, second)
        client.request(503)
        pending(write, read)
        observe(root, writer, expected_ready=False)
        observe(root, writer, expected_ready=False)
        require(writer.execute(WAITING).fetchone() == (True,), "lost blocked commit")
        require(writer.execute("SELECT count(*) FROM rehearsal_control").fetchone() == (1,), "SQL probe failed")
        pending(write, read)
        print("PASS availability, live HTTP and SQL with blocked API requests and bounded admission", flush=True)
    finally:
        control(replacement, "start")

    wait_until(writer, SYNC)
    original = response(write, 201)
    require(json.loads(response(read, 200)) == account, "unexpected account")
    resumed = time.monotonic_ns()
    with connect(replacement) as standby:
        new = identity(standby)
        require(new != boot, "replacement did not restart")
        validate_stream(root, writer, standby, new)
        confirm_read_only(standby)
        check_inventory(writer, standby, root, [(first, original)])
        # Even with free slots, reject traffic until the monitor explicitly verifies replay.
        client.request(503, second)
        observe(root, writer, expected_ready=True)
        inbox = [json.loads(private(path).read_text()) for path in sorted((root / "primary").glob("*.json"))]
        require([(m["event"], m["code"]) for m in inbox] == [("open", INCIDENT), ("resolved", INCIDENT)],
                "missing or duplicated alert")
        require(json.loads(client.request(200)) == account, "account unavailable")
        accepted = client.request(201, second)
        ready = time.monotonic_ns()
        results = [(first, original), (second, accepted)]
        before = check_inventory(writer, standby, root, results)
        for request, body in results:
            require(client.request(201, request) == body, "changed retry")
        validate_stream(root, writer, standby, new)
        require(check_inventory(writer, standby, root, results) == before, "retry drift")
    print("AVAILABILITY " + json.dumps({key: round((end - start) / 1e6, 3) for key, end in (
        ("detected_ms", detected), ("resumed_ms", resumed), ("verified_write_ms", ready))}), flush=True)
    print("PASS availability, synchronous replay, alert recovery and idempotent retries", flush=True)
    publish(root / "availability-verified", b"ok")


if __name__ == "__main__":
    try:
        root = laboratory("SL_AVAILABILITY")
        require(os.environ.get("SL_REDUNDANCY") == "1", "missing redundancy")
        for directory in ("source", "replacement"):
            private(root / directory, directory=True)
        for marker in ("redundancy", "redundancy-verified"):
            private(root / marker)
        client = Client(root, **json.load(sys.stdin))
        with (connect(root / "target") as writer, closing(LocalHTTP(client.path)) as write,
              closing(LocalHTTP(client.path)) as read):
            exercise(root, writer, client, write, read)
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Availability blocked ({label})")
