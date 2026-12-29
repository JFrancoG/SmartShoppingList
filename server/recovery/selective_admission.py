"""Private, epoch-bound capacity refusals on the promoted deletion host."""
from contextlib import contextmanager
import json
from time import monotonic, monotonic_ns

from archive import Blocked, publish, require
from bounded_admission import STATUS, refused as timed_refusal
from http_deletions import check_response, check_signal, check_status, receive
from inflight_coverage import Inflight, quiet, release
from interrupted_deletion import wait_signal
import joint_handoff as handoff
from mixed_load import MeteredRoute, pressure, reconcile, restore_sender
from readiness_proxy import router
from registry_load import SESSION, token
from traffic_readiness import live_but_unready, refused, reopen


def capacity_reply(status, retry, content, body):
    if status != 503 or not content or content.partition(";")[0] != "application/json":
        return False
    try:
        fields = json.loads(body)
        if not isinstance(fields, dict) or not isinstance(fields.get("requestId"), str):
            return False
        check_response(status, 503, retry, fields)
        return True
    except (ValueError, Blocked):
        return False


class SelectiveRoute(MeteredRoute):
    def __init__(self, path):
        super().__init__(path, "periodic")
        self.local_refusals = 0

    def server_failure(self, status, retry, content, body, busy_epoch):
        # A refusal is never a successful probe. It cannot extend or restore a grant.
        if busy_epoch and capacity_reply(status, retry, content, body):
            with self.lock:
                if self.open and busy_epoch == self.epoch and monotonic() < self.until:
                    self.local_refusals += 1
                    return
        self.withdraw()


def check_capacity(route, previous, count):
    require(route.open and route.epoch == previous and monotonic() < route.until,
            "capacity refusal withdrew the healthy route")
    require(route.local_refusals == count and not route.lost_reply, "wrong refusal source")


def full_queue(edge, route, pair):
    http = pair.http
    first, second = http.first, http.second
    previous = route.epoch
    with http.send(STATUS, body=first.receipt, hold="status") as active:
        wait_signal(http.control / "paused-status")
        start = monotonic_ns()
        with edge.send(STATUS, body=second.receipt) as queued:
            wait_signal(http.control / "queued-1")
            # Refuse the new mutation, a cancellation and an overflow read, in that order.
            for path, credential, payload in (
                ("deletions", second.credentials["token"], second.payload),
                ("deletions/cancel", None, second.receipt),
                (STATUS, None, first.receipt),
            ):
                tick = monotonic_ns()
                with edge.send(path, credential, payload) as client:
                    timed_refusal(client, tick)
            check_capacity(route, previous, 3)
            pair.prepared()
            quiet(active)
            quiet(queued)
            check_signal(edge.request(SESSION, token(http, 0), {}), True)
            # The waiting read expires while the supervisor keeps seeing healthy coverage.
            successes = route.successes
            with route.monitoring():
                expired = timed_refusal(queued, start, queued=True)
            require(route.successes > successes, "no coverage check during the wait")
            check_capacity(route, previous, 4)
        with edge.send(STATUS, body=second.receipt) as reused:
            wait_signal(http.control / "queued-2")
            quiet(active)
            quiet(reused)
            publish(http.control / "resume-status", b"resume")
            check_status(receive(active, 200), first.receipt, "accepted")
            check_status(receive(reused, 200), second.receipt, "prepared")
    pair.prepared()
    check_capacity(route, previous, 4)
    return expired


def occupied_session(edge, route, pair, registry):
    http = pair.http
    previous = route.epoch
    lost = {"witness": handoff.WITNESS, "receipts": handoff.RECEIPTS}[registry]
    with http.send(SESSION, token(http, 0), {}, hold="session") as active:
        wait_signal(http.control / "paused-session")
        start = monotonic_ns()
        with edge.send(SESSION, token(http, 1), {}) as extra:
            timed_refusal(extra, start)
        check_capacity(route, previous, 5)
        check_status(edge.request(STATUS, body=http.first.receipt), http.first.receipt, "accepted")
        require(route.poll(), "busy session prevented coverage verification")
        # A real outage must still win, even with an otherwise valid reply ready to send.
        pair.disconnect(lost)
        live_but_unready(http)
        require(not route.poll() and route.epoch is None, "lost coverage masked by local saturation")
        refused(edge, route, http)
        release(http.control, "session", active)
    restore_sender(edge, route, pair, lost, previous)


@contextmanager
def exercise(http, db, sub, store, registry):
    pair = Inflight(http, db, sub, store)
    label = f"PASS selective admission, {registry}"
    with router(http, SelectiveRoute(http.path)) as (edge, route):
        reopen(edge, route, http)
        expired = full_queue(edge, route, pair)
        print(f"{label} overflow isolated and expired queue reused", flush=True)
        occupied_session(edge, route, pair, registry)
        print(f"{label} reserved slot isolated until real sender loss", flush=True)
        before = route.local_refusals
        report = pressure(edge, route, pair, breakdown=True)
        report.update(registry=registry, mode="selective", queue_ms=expired,
                      local_503=route.local_refusals - before)
        print(f"{label} mixed HTTP and synchronous writes reconciled", flush=True)
        route.withdraw()
        reopen(edge, route, http)
        with reconcile(edge, route, pair, registry, report, label):
            yield
        print("SELECTIVE_ADMISSION " + json.dumps(report, sort_keys=True), flush=True)
