"""Exercise fail-closed routing at the promoted lab host, including an in-flight deletion."""
from contextlib import closing, contextmanager, ExitStack
import json
from time import monotonic, monotonic_ns, sleep

from archive import require
from availability import LocalHTTP, response
from bounded_admission import only_commit, refused_submission
from coordinated_retention import live
from http_deletions import check_signal, check_status, receive
from inflight_coverage import Inflight, quiet
import joint_handoff as handoff
from readiness_proxy import router
from registry_load import SESSION, delayed, elapsed, token
from rehearse_wal import denied


def live_but_unready(http):
    with closing(LocalHTTP(http.path)) as client:
        client.request("GET", "/hello")
        require(response(client, 200) == b"Hello, world!", "process stopped")
    with closing(LocalHTTP(http.path)) as client:
        client.request("GET", "/ready")
        receive(client, 503)


def refused(edge, route, http):
    before = route.forwarded
    start = monotonic_ns()
    edge.request(SESSION, token(http, 0), {}, 503)
    edge.request("deletions/status", body=http.first.receipt, expected=503)
    edge.request("deletions/cancel", body=http.first.receipt, expected=503)
    edge.request("deletions", http.second.credentials["token"], http.second.payload, 503)
    duration = elapsed(start)
    require(before == route.forwarded, "withdrawn request reached Vapor")
    require(duration < 1000, "withdrawn traffic waited for a connection")
    return duration


def reopen(edge, route, http):
    start = monotonic_ns()
    require(not route.poll() and route.epoch is not None, "first observation must keep traffic closed")
    refused(edge, route, http)
    require(route.poll(), "two healthy probes did not restore traffic")
    check_signal(edge.request(SESSION, token(http, 0), {}), True)
    check_status(edge.request("deletions/status", body=http.first.receipt), http.first.receipt, "accepted")
    return elapsed(start)


def outage(edge, route, pair, registry):
    http = pair.http
    lost = {"witness": handoff.WITNESS, "receipts": handoff.RECEIPTS}[registry]
    previous = route.epoch
    pair.disconnect(lost)
    live_but_unready(http)
    refused(edge, route, http)
    require(not route.poll(), "missing registry admitted")
    pair.reconnect(lost)
    live_but_unready(http)
    require(not route.poll(), "unverified replacement admitted")
    refused(edge, route, http)
    with denied("P5401"):
        pair.probe_lease()
    pair.verify(lost, 2)
    pair.probe_lease()
    pair.prepared()
    reopen(edge, route, http)
    require(route.epoch != previous, "replaced sender retained the previous epoch")
    print(f"PASS readiness, {registry} loss withdrew traffic through verified sender replacement", flush=True)


def drain(edge, route, pair, registry, report):
    http, db = pair.http, pair.db
    second = http.second
    before = route.forwarded
    with ExitStack() as stack:
        with delayed(pair.sub, pair.store, registry, 4) as verify:
            start = monotonic_ns()
            pending = stack.enter_context(edge.send("deletions", second.credentials["token"], second.payload))
            verify(db)
            require(route.forwarded == before + 1, "submission did not pass through the proxy once")
            live_but_unready(http)
            check_signal(http.request(SESSION, token(http, 1), {}), True)
            # A recently open route must recheck the host before forwarding.
            require(route.open and monotonic() < route.until, "route expired before the busy probe")
            report["withdraw_ms"] = refused(edge, route, http)
            require(not route.open, "busy route stayed open")
            only_commit(db)
            quiet(pending)
            print(f"PASS readiness, {registry} busy host stayed alive without taking new traffic", flush=True)
        report["submit_ms"] = refused_submission(pending, start)
    require((http.control / "raw-4").is_file(), "missing local acceptance")
    live(pair.root, db, pair.sub, pair.store, 1, count=3)
    live_but_unready(http)
    require(not route.poll(), "unconfirmed job reopened traffic")
    refused(edge, route, http)
    http.second.withheld()
    require(route.forwarded == before + 1, "interrupted operation replayed by proxy")
    print(f"PASS readiness, {registry} recovered replication alone could not reopen traffic", flush=True)


@contextmanager
def exercise(http, db, sub, store, registry):
    pair = Inflight(http, db, sub, store)
    report = dict(registry=registry)
    with router(http) as (edge, route):
        refused(edge, route, http)
        reopen(edge, route, http)
        # Stop sampling long enough for an otherwise healthy host's grant to expire.
        sleep(1.05)
        refused(edge, route, http)
        reopen(edge, route, http)
        print(f"PASS readiness, {registry} cold and expired routes required two fresh probes", flush=True)
        outage(edge, route, pair, registry)
        drain(edge, route, pair, registry, report)
        # The shared promotion coordinator verifies the lease guard and confirms job 4 here.
        yield
        report["reopen_ms"] = reopen(edge, route, http)
        second = http.second
        check_status(edge.request("deletions/status", body=second.receipt), second.receipt, "accepted")
        for key in ("token", "other"):
            check_signal(edge.request(SESSION, second.credentials[key], {}), True)
        print(f"PASS readiness, {registry} confirmed both operations before restoring traffic", flush=True)
        print("TRAFFIC_READINESS " + json.dumps(report, sort_keys=True), flush=True)
