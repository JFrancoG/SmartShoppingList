"""One private FIFO with a waiting place for each operation and a separate session path."""
from collections import Counter
from contextlib import contextmanager, ExitStack
import json
import os
from threading import Condition
from time import monotonic, monotonic_ns, sleep
from uuid import UUID

from archive import require
from bounded_admission import STATUS, refused as timed_refusal
from fast_rearm import Rearm
from http_deletions import Account, check_signal, check_status, receive
from inflight_coverage import Inflight, quiet
import joint_handoff as handoff
from mixed_load import pressure, reconcile, restore_sender
from readiness_proxy import router
from registry_load import SESSION, elapsed, token
from selective_admission import SelectiveRoute, reference
from service_load import compare
from traffic_readiness import refused, reopen


WAIT = 1.0
CANCEL = "deletions/cancel"
SUBMIT = "deletions"


class FairRoute(SelectiveRoute):
    """Protect one upstream operation. Never hold a database connection while waiting here."""

    def __init__(self, path):
        super().__init__(path)
        self.changed = Condition(self.lock)
        self.active = None
        self.queue = []
        self.withdrawn = {}
        self.reset_counts()

    def reset_counts(self):
        self.peak = 0
        self.waited = Counter()
        self.resumed = Counter()
        self.max_wait_ms = 0

    def start_window(self):
        require(not self.queue and not self.active, "previous requests still present")
        super().start_window()
        self.reset_counts()

    def observe(self, epoch, start, now):
        was_open = self.open
        ready = super().observe(epoch, start, now)
        if was_open and not ready:
            # A waiter keeps its first cause even across immediate reopening and another outage.
            for operation in self.queue:
                self.withdrawn.setdefault(operation, self.diagnostics.cause or "unarmed")
            self.changed.notify_all()
        return ready

    def available(self, now):
        if self.open and now >= self.until:
            self.diagnostics.close("expired", self.until)
            self.observe(None, 0, 0)
        return self.open

    def deny(self, operation, phase, reason=None):
        cause = reason or self.diagnostics.cause or "unarmed"
        withdrawal = self.withdrawn.get(operation) if reason == "withdrawn" else None
        self.diagnostics.refuse_proxy(operation, cause, phase, withdrawal=withdrawal)
        return False

    def wait_turn(self, operation, start, phase):
        # A waiter from a withdrawn route cannot resume even after two new good probes.
        self.queue.append(operation)
        self.peak = max(self.peak, len(self.queue))
        self.waited[operation] += 1
        self.changed.notify_all()
        try:
            while True:
                now = monotonic()
                if not self.available(now) or operation in self.withdrawn:
                    return self.deny(operation, phase, "withdrawn")
                if now >= start + WAIT:
                    return self.deny(operation, phase, "timeout")
                if not self.active and self.queue[0] == operation:
                    self.resumed[operation] += 1
                    self.max_wait_ms = max(self.max_wait_ms, (now - start) * 1000)
                    return True
                self.changed.wait(min(start + WAIT, self.until) - now)
        finally:
            self.withdrawn.pop(operation, None)
            self.queue.remove(operation)
            self.changed.notify_all()

    def acquire(self, operation, phase=None):
        with self.changed:
            start = monotonic()
            if not self.available(start):
                return self.deny(operation, phase)
            if operation != "session":
                if operation in self.queue:
                    return self.deny(operation, phase, "full")
                if (self.active or self.queue) and not self.wait_turn(operation, start, phase):
                    return False
                self.active = operation
            self.forwarded += 1
            return True

    @contextmanager
    def slot(self, operation, *, phase=None):
        admitted = self.acquire(operation, phase)
        try:
            yield admitted
        finally:
            if admitted and operation != "session":
                with self.changed:
                    self.active = None
                    self.changed.notify_all()


def wait_queue(route, *expected):
    with route.changed:
        require(route.changed.wait_for(lambda: route.queue == list(expected), timeout=0.7),
                "waiting places not assigned in arrival order")


def cancel(edge, account):
    return edge.send(CANCEL, body=account.receipt)


def submit(edge, account):
    return edge.send(SUBMIT, account.credentials["token"], account.payload)


@contextmanager
def blocked_private(edge, pair, path=STATUS):
    # Hold the real private FOR UPDATE query on a coordinator connection.
    db, receipt = pair.db, pair.http.first.receipt
    with ExitStack() as stack:
        with db.transaction(force_rollback=True):
            require(db.execute("SELECT state FROM account_deletion_jobs WHERE id = %s FOR UPDATE",
                               (receipt["operationId"],)).fetchone() == ("accepted",), "missing blocker")
            active = stack.enter_context(edge.send(path, body=receipt))
            until = monotonic() + 2
            while not db.execute("""
                SELECT EXISTS (SELECT FROM pg_stat_activity WHERE application_name = 'deletion_lab'
                    AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))
            """).fetchone()[0]:
                require(monotonic() < until, "private request not waiting on coordinator")
                sleep(0.005)
            quiet(active)
            yield
        check_status(receive(active, 200), receipt, "accepted")


def rearm_loss(pair, registry):
    # Drive the same supervisor one step at a time to cut coverage between its two probes.
    lost = {"witness": handoff.WITNESS, "receipts": handoff.RECEIPTS}[registry]
    with router(pair.http, FairRoute(pair.http.path)) as (edge, route):
        reopen(edge, route, pair.http)
        previous = route.epoch
        route.start_window()
        route.rearm = timer = Rearm(True)
        with blocked_private(edge, pair, CANCEL):
            require(not route.poll() and route.probe_reason == "mutation", "mutation did not close the gate")
            require(not route.poll() and route.probe_reason == "mutation", "long mutation lost its guard")
            require(not timer.wake.is_set(), "early probe before the operation finished")
        require(timer.wake.is_set() and not route.open, "completion must only wake the supervisor")
        timer.step(route)
        require(not route.open and route.epoch == previous and timer.wake.is_set(), "first sample admitted traffic")
        refused(edge, route, pair.http)
        pair.disconnect(lost)
        timer.step(route)
        require(not route.open and route.epoch is None and route.probe_reason == "coverage"
                and not timer.wake.is_set() and timer.accelerated == 2, "lost sender escaped rearm")
        refused(edge, route, pair.http)
        restore_sender(edge, route, pair, lost, previous)
        require(len(timer.after_ms) == 1 and not route.lost_reply, "missing verified recovery")
    print(f"PASS fast rearm, {registry} loss between probes kept traffic closed", flush=True)


def assert_cancelled(db, account):
    rows = db.execute("""
        SELECT state, user_id, accepted_at, lease_id, completed_at IS NOT NULL,
               EXISTS (SELECT FROM account_deletion_challenges c WHERE c.job_id = j.id)
        FROM account_deletion_jobs j WHERE j.id = %s
    """, (UUID(account.receipt["operationId"]),)).fetchall()
    require(rows == [("cancelled", None, None, None, True, False)], "cancelled operation still actionable")


def prepared_pressure(edge, route, pair, registry, mode, pressure, link_ms):
    """Cancel an actionable preparation separately from the fixed-rate accepted-job calls."""
    http, old = pair.http, pair.http.second
    fifo = mode == "fair"
    queued = pressure == "queued"
    reopen(edge, route, http)
    route.start_window()
    with ExitStack() as stack:
        with blocked_private(edge, pair):
            if queued:
                # The server creates a fresh signal for each waiting read. Earlier
                # load windows may already have used any number of these places.
                signals = set(http.control.glob("queued-*"))
                read = stack.enter_context(edge.send(STATUS, body=http.first.receipt))
                if fifo:
                    wait_queue(route, "status")
                else:
                    until = monotonic() + 0.7
                    while not set(http.control.glob("queued-*")) - signals:
                        require(monotonic() < until, "private status did not enter the server queue")
                        sleep(0.005)
                quiet(read)
            start = monotonic_ns()
            pending = stack.enter_context(cancel(edge, old))
            if fifo:
                expected = ("status", "cancel") if queued else ("cancel",)
                wait_queue(route, *expected)
                quiet(pending)
            else:
                first_ms = timed_refusal(pending, start)
                retry_start = monotonic_ns()
                cause = "queue" if queued else "occupied"
                require(route.diagnostics.server == {f"cancel.{cause}.local": 1},
                        "cancellation refused by unexpected layer")
            pair.prepared()
            check_signal(edge.request(SESSION, token(http, 0), {}), True)
        if queued:
            check_status(receive(read, 200), http.first.receipt, "accepted")
        retry_ms = None
        if fifo:
            check_status(receive(pending, 200), old.receipt, "cancelled")
            first_ms = elapsed(start)
            require(route.resumed["cancel"] == 1 and not route.queue and not route.diagnostics.server,
                    "FIFO cancellation did not resume exactly once")
        else:
            # Honor Retry-After and require a fresh grant after the one-second wait.
            pair.prepared()
            sleep(1)
            route.withdraw()
            reopen(edge, route, http)
            pair.prepared()
            retry_ms = elapsed(retry_start)
            check_status(edge.request(CANCEL, body=old.receipt), old.receipt, "cancelled")
        total_ms = elapsed(start)
    assert_cancelled(pair.db, old)
    check_status(edge.request(CANCEL, body=old.receipt), old.receipt, "cancelled")
    with submit(edge, old) as stale:
        require(receive(stale, 409).get("code") == "deletion_in_progress", "late acceptance escaped cancellation")
    check_status(edge.request(STATUS, body=old.receipt), old.receipt, "cancelled")
    require(not route.lost_reply, "lost cancellation reply")
    old.sessions(False)
    http.second = Account(http, old.credentials)
    http.second.preview()
    http.second.prepare()
    pair.prepared()
    assert_cancelled(pair.db, old)
    return dict(registry=registry, mode=mode, pressure=pressure, rtt_ms=link_ms,
                first_http=200 if fifo else 503, first_ms=first_ms, retry_after_ms=retry_ms,
                cancelled_ms=total_ms, replay="cancelled", stale_http=409, sessions=2)


def expire(edge, route, pair):
    second = pair.http.second
    with route.monitoring(), blocked_private(edge, pair), ExitStack() as stack:
        start = monotonic_ns()
        pending = stack.enter_context(submit(edge, second))
        wait_queue(route, "submit")
        cancel_start = monotonic_ns()
        cancelling = stack.enter_context(cancel(edge, second))
        wait_queue(route, "submit", "cancel")
        times = [timed_refusal(pending, start, queued=True), timed_refusal(cancelling, cancel_start, queued=True)]
        require(route.open and route.diagnostics.proxy["submit.timeout"] == 1
                and route.diagnostics.proxy["cancel.timeout"] == 1, "wrong expiry cause")
    pair.prepared()
    require(not route.queue and not route.active, "expired operations still queued")
    return max(times)


def cancel_prepared(edge, route, pair):
    http, old = pair.http, pair.http.second
    with ExitStack() as stack:
        with blocked_private(edge, pair):
            start = monotonic_ns()
            read = stack.enter_context(edge.send(STATUS, body=old.receipt))
            wait_queue(route, "status")
            cancelling = stack.enter_context(cancel(edge, old))
            wait_queue(route, "status", "cancel")
            pending = stack.enter_context(submit(edge, old))
            wait_queue(route, "status", "cancel", "submit")
            for send in (lambda: edge.send(STATUS, body=old.receipt), lambda: cancel(edge, old),
                         lambda: submit(edge, old)):
                tick = monotonic_ns()
                with send() as extra:
                    timed_refusal(extra, tick)
            check_signal(edge.request(SESSION, token(http, 0), {}), True)
            pair.prepared()
            for client in (read, cancelling, pending):
                quiet(client)
        # Each response depends on the state left by its predecessor.
        check_status(receive(read, 200), old.receipt, "prepared")
        check_status(receive(cancelling, 200), old.receipt, "cancelled")
        require(receive(pending, 409).get("code") == "deletion_in_progress", "late submission escaped cancellation")
        duration = elapsed(start)
    require(route.peak == 3 and route.resumed == {"status": 1, "cancel": 1, "submit": 1},
            "waiting operation bypassed or lost")
    require(route.diagnostics.proxy == {"status.full": 1, "cancel.full": 1, "submit.full": 1},
            "overflow reached the server")
    check_status(edge.request(CANCEL, body=old.receipt), old.receipt, "cancelled")
    assert_cancelled(pair.db, old)
    check_status(edge.request(STATUS, body=old.receipt), old.receipt, "cancelled")
    old.sessions(False)
    http.second = Account(http, old.credentials)
    http.second.preview()
    http.second.prepare()
    pair.prepared()
    assert_cancelled(pair.db, old)
    return old, duration


def lose_coverage(edge, route, pair, registry):
    http, previous = pair.http, route.epoch
    lost = {"witness": handoff.WITNESS, "receipts": handoff.RECEIPTS}[registry]
    # Reserve the slot in the coordinator while the real registries and HTTP clients run.
    with route.slot("status") as occupied, submit(edge, http.second) as pending:
        require(occupied, "missing reservation")
        wait_queue(route, "submit")
        with cancel(edge, http.second) as cancelling:
            wait_queue(route, "submit", "cancel")
            before = route.forwarded
            pair.disconnect(lost)
            require(not route.poll() and route.probe_reason == "coverage", "sender loss did not close the gate")
            receive(pending, 503)
            receive(cancelling, 503)
            require(route.forwarded == before and not route.queue and route.diagnostics.proxy == {
                "submit.withdrawn": 1, "cancel.withdrawn": 1}, "withdrawn requests escaped")
    pair.prepared()
    restore_sender(edge, route, pair, lost, previous)


def queued_submission(stack, edge, route, pair):
    def check_waiter():
        receive(cancelling, 503)
        require(route.diagnostics.proxy["cancel.withdrawn"] == 1 and not route.resumed["cancel"],
                "queued cancellation ran during blocked acceptance")

    with blocked_private(edge, pair):
        pending = stack.enter_context(submit(edge, pair.http.second))
        wait_queue(route, "submit")
        cancelling = stack.enter_context(cancel(edge, pair.http.second))
        wait_queue(route, "submit", "cancel")
        quiet(pending)
        quiet(cancelling)
        pair.prepared()
    stack.callback(check_waiter)
    return pending


def fair_pressure(edge, route, pair, registry):
    label = f"PASS fair admission, {registry}"
    reopen(edge, route, pair.http)
    report = pressure(edge, route, pair, breakdown=True)
    require(not route.lost_reply and not route.local_refusals, "fair gate leaked pressure to Vapor")
    report.update(registry=registry, mode="fair", local_503=route.local_refusals, peak=route.peak,
                  waited=dict(route.waited), resumed=dict(route.resumed), max_wait_ms=route.max_wait_ms)
    print(f"{label} mixed traffic reconciled with reserved waiting places", flush=True)
    route.withdraw()
    reopen(edge, route, pair.http)
    route.start_window()
    report["expiry_ms"] = expire(edge, route, pair)
    print(f"{label} expired submission and cancellation left the challenge intact", flush=True)
    route.start_window()
    old, report["cycle_ms"] = cancel_prepared(edge, route, pair)
    print(f"{label} FIFO cancellation fenced submission and preserved both sessions", flush=True)
    route.start_window()
    lose_coverage(edge, route, pair, registry)
    print(f"{label} sender loss discarded both waiting mutations", flush=True)
    return old, report


@contextmanager
def exercise(http, db, sub, store, registry):
    pair = Inflight(http, db, sub, store)
    label = f"PASS selective admission, {registry}"
    report = reference(pair, registry, label)
    rearm_loss(pair, registry)
    focused = prepared_pressure if os.environ.get("SL_PREPARED_CANCEL") == "1" else None
    compare(pair, registry, FairRoute, focused=focused)
    with router(http, FairRoute(http.path)) as (edge, route):
        old, fair = fair_pressure(edge, route, pair, registry)
        route.start_window()
        with reconcile(edge, route, pair, registry, report, label, submit=queued_submission):
            yield
        stats = route.diagnostics
        require(stats.withdrawals["probe_coverage"] == 1 and stats.withdrawals["server_coverage"] == 1,
                "wrong withdrawal for lost sender or stale submission")
        require(stats.withdrawals["probe_mutation"] == 1 and stats.probes["pending"] >= 1,
                "synchronous stall or independent confirmation not distinguished")
        print(f"{label} refusal and withdrawal causes verified", flush=True)
        assert_cancelled(db, old)
        require(route.resumed["submit"] == 1, "submission did not resume exactly once")
        print(f"PASS fair admission, {registry} fresh queued submission confirmed exactly once", flush=True)
        fair["submission_wait_ms"] = route.max_wait_ms
        print("FAIR_ADMISSION " + json.dumps(fair, sort_keys=True), flush=True)
        print("SELECTIVE_ADMISSION " + json.dumps(report, sort_keys=True), flush=True)
