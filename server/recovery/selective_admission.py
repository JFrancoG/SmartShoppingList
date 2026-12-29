"""Private, epoch-bound capacity refusals on the promoted deletion host."""
from contextlib import contextmanager
import json
from threading import Event
from time import monotonic, monotonic_ns

from admission_diagnostics import Diagnostics, SERVER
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
        self.pause_session = None
        self.local_refusals = 0
        self.diagnostics = Diagnostics()

    def start_window(self):
        require(self.open and monotonic() < self.until, "measurement must start with live coverage")
        self.diagnostics = Diagnostics()

    def admit(self, operation):
        with self.lock:
            now = monotonic()
            if self.open and now >= self.until:
                self.diagnostics.close("expired", self.until)
            if self.cached_request(now):
                return True
            cause = self.diagnostics.cause or "unarmed"
            self.diagnostics.proxy[operation + "." + cause] += 1
            return False

    def sample(self):
        epoch = super().sample()
        if epoch is None:
            with self.lock:
                self.diagnostics.probes[self.probe_reason] += 1
        return epoch

    def observe(self, epoch, start, now):
        previous, deadline, was_open = self.epoch, self.until, self.open
        ready = super().observe(epoch, start, now)
        if ready:
            self.diagnostics.reopen(now)
        elif was_open and now:
            if now >= deadline:
                self.diagnostics.close("expired", deadline)
            elif not epoch:
                self.diagnostics.close("probe_" + (self.probe_reason or "unknown"), now)
            elif epoch != previous:
                self.diagnostics.close("changed", now)
            else:
                self.diagnostics.close("slow", now)
        return ready

    def server_failure(self, status, retry, content, body, busy_epoch, *, operation="submit", reason=None):
        # Delay one real response before taking the routing lock. Probes must still proceed.
        pause = self.pause_session
        if pause and operation == "session":
            arrived, resume = pause
            arrived.set()
            require(resume.wait(5), "late refusal not released")
        # The reason is diagnostic only. It never authorizes or renews a grant.
        valid = capacity_reply(status, retry, content, body)
        reason = reason if valid and reason in SERVER else "unknown"
        with self.lock:
            now = monotonic()
            stats = self.diagnostics
            if not valid:
                decision = "invalid"
            elif not busy_epoch:
                decision = "unmarked"
            elif not self.open:
                decision = "closed"
            elif now >= self.until:
                decision = "expired"
            elif busy_epoch != self.epoch:
                decision = "mismatch"
            else:
                decision = "local"
            stats.server[f"{operation}.{reason}.{decision}"] += 1
            stats.decisions[decision] += 1
            if decision == "local":
                self.local_refusals += 1
                return
            if self.open:
                if now >= self.until:
                    stats.close("expired", self.until)
                else:
                    stats.close("changed" if decision == "mismatch" else "server_" + reason, now)
            # Invalidate any concurrent sample atomically with the decision.
            self.revision += 1
            self.observe(None, 0, 0)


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
        arrived, resume = Event(), Event()
        route.pause_session = (arrived, resume)
        with edge.send(SESSION, token(http, 1), {}) as late:
            try:
                require(arrived.wait(2), "missing in-flight capacity refusal")
                quiet(late)
                pair.disconnect(lost)
                live_but_unready(http)
                require(not route.poll() and route.epoch is None, "lost coverage masked by local saturation")
                since = route.diagnostics.since
                quiet(late)
            finally:
                route.pause_session = None
                resume.set()
            receive(late, 503)
        require(not route.open and since is not None and route.diagnostics.since == since,
                "late reply changed the first withdrawal")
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
        require(route.diagnostics.server == {"submit.queue.local": 1, "cancel.queue.local": 1, "status.queue.local": 1,
                                             "status.timeout.local": 1}, "wrong queue diagnostics")
        occupied_session(edge, route, pair, registry)
        require(route.diagnostics.server["session.session.local"] == 1
                and route.diagnostics.server["session.session.closed"] == 1
                and route.diagnostics.decisions == {"local": 5, "closed": 1},
                "late capacity reply counted as local or lost")
        require(route.diagnostics.withdrawals["probe_coverage"] == 1, "sender loss attributed to saturation")
        print(f"{label} reserved slot isolated until real sender loss", flush=True)
        print(f"{label} late refusal preserved the original withdrawal", flush=True)
        before = route.local_refusals
        report = pressure(edge, route, pair, breakdown=True)
        report.update(registry=registry, mode="selective", queue_ms=expired,
                      local_503=route.local_refusals - before)
        print(f"{label} mixed HTTP and synchronous writes reconciled", flush=True)
        route.withdraw()
        reopen(edge, route, http)
        route.start_window()
        with reconcile(edge, route, pair, registry, report, label):
            yield
        stats = route.diagnostics
        require(stats.withdrawals["probe_coverage"] == 1 and stats.withdrawals["server_coverage"] == 1,
                "wrong withdrawal for lost sender or stale submission")
        require(stats.withdrawals["probe_mutation"] == 1 and stats.probes["pending"] >= 1,
                "synchronous stall or independent confirmation not distinguished")
        print(f"{label} refusal and withdrawal causes verified", flush=True)
        print("SELECTIVE_ADMISSION " + json.dumps(report, sort_keys=True), flush=True)
