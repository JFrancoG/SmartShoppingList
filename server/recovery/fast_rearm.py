"""One supervisor for both schedules. A completed write can only request a fresh probe."""
from collections import Counter
from threading import Event
from time import monotonic

from registry_load import distribution


class Rearm:
    """Except for waiting on the event, mutable state is protected by the route lock."""

    def __init__(self, fast, *, trace=False):
        self.fast = fast
        self.wake = Event()
        self.last_completion = None
        self.waiting = False
        self.completed_at = None
        self.confirming = False
        self.accelerated = 0
        self.closed_ms = []
        self.after_ms = []
        self.trace = trace
        self.responses = []
        self.eligible = []

    def response(self, started, now, status):
        """Observe only forwarded writes. Refusals never wake the supervisor."""
        ok = 200 <= status < 300
        if self.trace:
            self.responses.append((started, now, ok))
        if ok:
            self.completed(now)

    def hints(self):
        # Resolve after draining the clients, so a response after reopening is visible.
        # Overlap gives a candidate, not an internal transaction identifier.
        matches = [[index for index, (sent, received, _) in enumerate(self.responses)
                    if sent <= end and received >= start] for start, end, _ in self.eligible]
        multiplicity = Counter(index for group in matches for index in group)
        counts = Counter()
        for (_, _, used), candidates in zip(self.eligible, matches):
            if used:
                counts["used"] += 1
            elif not candidates:
                counts["absent"] += 1
            elif len(candidates) > 1 or multiplicity[candidates[0]] > 1:
                counts["ambiguous"] += 1
            else:
                ok = self.responses[candidates[0]][2]
                counts["late" if ok else "rejected"] += 1
        return dict(counts)

    def completed(self, now):
        self.last_completion = now
        if self.waiting:
            if self.trace:
                start, end, _ = self.eligible[-1]
                self.eligible[-1] = (start, end, True)
            self.waiting = False
            self.completed_at = now
            if self.fast:
                self.wake.set()

    def observed(self, was_open, ready, since, cause, start, now, reason):
        # A long mutation may span several periodic samples. Keep its one pending hint,
        # but clear it on any different failure, including a manual withdrawal.
        if not was_open and reason in ("mutation", "overlap") and not self.confirming:
            return
        if ready:
            if since is not None:
                self.closed_ms.append(1000 * (now - since))
                if self.completed_at is not None:
                    self.after_ms.append(1000 * (now - self.completed_at))
            self.completed_at = None
        # A fresh observation or an explicit withdrawal supersedes a queued hint.
        self.wake.clear()
        self.confirming = False
        self.waiting = False
        if was_open and not ready and cause in ("probe_mutation", "probe_overlap"):
            self.waiting = True
            if self.trace:
                self.eligible.append((start, now, False))
            # The mutation can finish before the failed probe reaches the proxy.
            if self.last_completion is not None and self.last_completion >= start:
                self.completed(self.last_completion)

    def step(self, route):
        with route.lock:
            early = self.wake.is_set()
            first = early and not self.confirming
            self.wake.clear()
            if early:
                self.accelerated += 1
        route.poll()
        if first:
            # At most one more immediate check, only after a valid first sample.
            with route.lock:
                if not route.open and route.epoch is not None and monotonic() < route.until:
                    self.confirming = True
                    self.wake.set()

    def supervise(self, route, stop, interval):
        while not stop.is_set():
            self.wake.wait(interval)
            if not stop.is_set():
                self.step(route)

    def report(self, stats, probe_times):
        return dict(fast=self.fast, accelerated=self.accelerated, probe_ms=sum(probe_times),
                    closed_end=stats.since is not None,
                    closure=distribution(self.closed_ms) if self.closed_ms else None,
                    after=distribution(self.after_ms) if self.after_ms else None)
