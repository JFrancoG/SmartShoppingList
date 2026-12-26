"""Private HTTP handover between two Vapor servers using one protected PostgreSQL writer."""
from contextlib import closing, contextmanager
import http.client
from http.server import BaseHTTPRequestHandler
import json
import os
from socketserver import ThreadingUnixStreamServer
import sys
from threading import Thread
import time

from archive import Blocked, private, publish, require
from availability import Client, LocalHTTP, batch, check_inventory, response
from network_partition import confirm_read_only
from origin_loss import connect, laboratory
from reconcile import refused
from redundancy import validate_pair, validate_stream
from witness import identity, wait_until


def install(db):
    db.execute("""
        CREATE TABLE lab_traffic (
            singleton boolean PRIMARY KEY CHECK (singleton),
            node text NOT NULL CHECK (node IN ('blue', 'green')),
            generation uuid NOT NULL DEFAULT gen_random_uuid(),
            phase text NOT NULL CHECK (phase IN ('paused', 'probe', 'live')),
            expires_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            sealed boolean NOT NULL DEFAULT false CHECK (NOT sealed OR node = 'green')
        )
    """)
    return db.execute("""
        INSERT INTO lab_traffic(singleton, node, phase) VALUES (true, 'blue', 'paused') RETURNING generation
    """).fetchone()[0]


def pause(db, generation):
    require(db.execute("""
        UPDATE lab_traffic SET phase = 'paused' WHERE generation = %s AND phase <> 'paused'
    """, (generation,)).rowcount == 1, "stale pause")


def stage(db, previous, node):
    with db.transaction():
        # TrafficAdmission holds the shared side until the downstream operation has finished.
        require(db.execute("SELECT pg_try_advisory_xact_lock(54019)").fetchone() == (True,), "requests in flight")
        row = db.execute("""
            UPDATE lab_traffic SET node = %s, generation = gen_random_uuid(), phase = 'probe',
                expires_at = clock_timestamp() + interval '30 seconds'
            WHERE generation = %s AND phase = 'paused' AND (NOT sealed OR %s = 'green')
            RETURNING generation
        """, (node, previous, node)).fetchone()
        require(row is not None, "unsafe route change")
        return row[0]


def route(db, write):
    if write:
        # Commit the no-return decision BEFORE forwarding, including when the client loses the reply.
        return db.execute("""
            UPDATE lab_traffic SET sealed = sealed OR node = 'green'
            WHERE phase = 'live' AND expires_at > clock_timestamp() RETURNING node, generation
        """).fetchone()
    return db.execute("""
        SELECT node, generation FROM lab_traffic WHERE phase = 'live' AND expires_at > clock_timestamp()
    """).fetchone()


def backend(root, node, generation, headers, path="/v1/me", body=None):
    require(node in ("blue", "green"), "unknown upstream")
    with closing(LocalHTTP(root / f"{node}.sock")) as conn:
        conn.request("GET" if body is None else "POST", path, body,
                     {**headers, "X-Lab-Generation": str(generation)})
        with conn.getresponse() as result:
            if result.status != 503:
                require(result.getheader("X-Lab-Node") == node, "unexpected upstream")
            return result.status, result.read()


class Forwarder(BaseHTTPRequestHandler):
    """Only the synthetic account and batch routes on one fixed, private socket."""
    timeout = 5

    def log_message(self, *args):
        pass

    def do_GET(self):
        require(self.path == "/v1/me", "unexpected read")
        self.forward(None)

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        require(self.path == self.server.endpoint and 0 < length <= 4096, "unexpected write")
        self.forward(self.rfile.read(length))

    def forward(self, body):
        with connect(self.server.root / "target") as db:
            selected = route(db, body is not None)
        status, data = 503, b""
        if selected:
            headers = {key: self.headers[key] for key in ("Authorization", "X-SmartList-Contract", "Content-Type")}
            status, data = backend(self.server.root, *selected, headers, self.path, body)
            if status == 201 and self.server.drop_reply:
                self.server.drop_reply = False
                return
        self.send_response(status)
        if status == 503:
            self.send_header("Retry-After", "1")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@contextmanager
def proxy(root, client):
    with ThreadingUnixStreamServer(str(client.path), Forwarder) as server:
        server.root = root
        server.endpoint = client.endpoint
        server.drop_reply = False
        worker = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()
    client.path.unlink(missing_ok=True)


def activate(root, db, standby, client, node, generation, account):
    require(identity(db) == private(root / "resumed.pin").read_bytes(), "writer changed")
    boot = private(root / "replacement.pin").read_bytes()
    require(identity(standby) == boot, "replacement changed")
    validate_stream(root, db, standby, boot)
    confirm_read_only(standby)
    require(backend(root, node, generation, {}, "/hello") == (200, b"Hello, world!"), "failed liveness probe")
    status, data = backend(root, node, generation, client.headers)
    require(status == 200 and json.loads(data)["id"] == account, "failed account probe")
    require(db.execute("""
        UPDATE lab_traffic SET phase = 'live'
        WHERE node = %s AND generation = %s AND phase = 'probe' AND expires_at > clock_timestamp()
    """, (node, generation)).rowcount == 1, "invalid admission")


def trial_switch(root, db, standby, client, account):
    validate_pair(root, db, standby, private(root / "replacement.pin").read_bytes(), protected=True)
    first = batch("Lentejas")
    initial = stage(db, install(db), "blue")
    activate(root, db, standby, client, "blue", initial, account)
    expected = json.loads(client.request(200))
    db.execute("UPDATE lab_traffic SET expires_at = clock_timestamp() - interval '1 second'")
    client.request(503, first)
    require(backend(root, "blue", initial, client.headers)[0] == 503, "expired lease accepted")
    pause(db, initial)
    trial = stage(db, initial, "green")
    refused(lambda: activate(root, db, standby, client, "green", trial, "wrong"), "failed account probe")
    client.request(503)
    activate(root, db, standby, client, "green", trial, account)
    require(json.loads(client.request(200)) == expected, "different account")
    require(backend(root, "green", trial, client.headers, client.endpoint, json.dumps(first))[0] == 503,
            "direct write bypassed the no-return decision")
    pause(db, trial)
    blue = stage(db, trial, "blue")
    activate(root, db, standby, client, "blue", blue, account)
    refused(lambda: pause(db, initial), "stale pause")
    require(backend(root, "blue", initial, client.headers)[0] == 503, "stale generation")
    require(json.loads(client.request(200)) == expected, "rollback failed")
    check_inventory(db, standby, root, [])
    print("PASS traffic, expired and stale leases rejected and pre-write rollback verified", flush=True)

    return blue, expected


def handover(root, db, standby, client, server, account):
    blue, expected = trial_switch(root, db, standby, client, account)
    first, second = batch("Lentejas"), batch("Garbanzos")
    # Hold the account row until the first request has entered its real shopping transaction.
    with closing(LocalHTTP(client.path)) as conn, connect(root / "target") as blocker:
        with blocker.transaction():
            blocker.execute("SELECT id FROM users WHERE id IN (SELECT id FROM rehearsal_control) FOR UPDATE")
            client.send(conn, first)
            wait_until(db, f"""
                SELECT EXISTS (SELECT FROM pg_stat_activity WHERE datname = current_database()
                    AND {blocker.info.backend_pid} = ANY(pg_blocking_pids(pid)))
            """)
            pause(db, blue)
            start = time.monotonic_ns()
            client.request(503, second)
            refused(lambda: stage(db, blue, "green"), "requests in flight")
        source_reply = response(conn, 201)
    check_inventory(db, standby, root, [(first, source_reply)])
    green = stage(db, blue, "green")
    client.request(503, second)
    require(backend(root, "green", green, client.headers, client.endpoint, json.dumps(second))[0] == 503,
            "probe accepted a write")
    activate(root, db, standby, client, "green", green, account)
    require(json.loads(client.request(200)) == expected, "read did not resume")
    read_at = time.monotonic_ns()
    for generation in (blue, green):
        require(backend(root, "blue", generation, client.headers, client.endpoint, json.dumps(second))[0] == 503,
                "previous server still writable")
    print("PASS traffic, pending request drained and verified destination serving the same client", flush=True)

    server.drop_reply = True
    try:
        client.request(201, second)
        raise Blocked("client received injected lost reply")
    except http.client.RemoteDisconnected:
        require(not server.drop_reply, "unconfirmed response loss")
    pause(db, green)
    return green, (first, source_reply), second, start, read_at


def recover(root, db, standby, client, account, green, first_result, second, start, read_at):
    # The proxy and control connection are new. Recover the decision and receipt only from PostgreSQL.
    refused(lambda: stage(db, green, "blue"), "unsafe route change")
    client.request(503)
    rows = db.execute("""
        SELECT body FROM mutation_receipts WHERE operation_id = %s AND operation_type = 'addItems' AND status = 201
    """, (second["operationId"],)).fetchall()
    require(len(rows) == 1, "missing destination receipt before retry")
    results = [first_result, (second, rows[0][0].encode())]
    check_inventory(db, standby, root, results)
    resumed = stage(db, green, "green")
    activate(root, db, standby, client, "green", resumed, account)
    before = check_inventory(db, standby, root, results)
    require(client.request(201, second) == results[1][1], "lost receipt changed")
    written_at = time.monotonic_ns()
    require(client.request(201, first_result[0]) == first_result[1], "source receipt changed")
    validate_stream(root, db, standby, private(root / "replacement.pin").read_bytes())
    require(check_inventory(db, standby, root, results) == before, "retry drift")
    pause(db, resumed)
    refused(lambda: stage(db, resumed, "blue"), "unsafe route change")
    client.request(503)
    print("TRAFFIC " + json.dumps({"read_ms": round((read_at - start) / 1e6, 3),
                                   "receipt_ms": round((written_at - start) / 1e6, 3)}), flush=True)
    print("PASS traffic, rollback refused after lost reply and both retries preserved", flush=True)
    publish(root / "traffic-verified", b"ok")


if __name__ == "__main__":
    try:
        root = laboratory("SL_TRAFFIC")
        require(os.environ.get("SL_REDUNDANCY") == "1", "missing redundancy")
        for directory in ("source", "replacement"):
            private(root / directory, directory=True)
        for marker in ("redundancy", "redundancy-verified"):
            private(root / marker)
        client = Client(root, **json.load(sys.stdin))
        with connect(root / "replacement") as standby:
            with connect(root / "target") as db, proxy(root, client) as server:
                account = db.execute("SELECT id::text FROM rehearsal_control").fetchone()[0]
                handoff = handover(root, db, standby, client, server, account)
            with connect(root / "target") as db, proxy(root, client):
                recover(root, db, standby, client, account, *handoff)
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Traffic blocked ({label})")
