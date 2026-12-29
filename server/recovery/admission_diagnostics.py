"""Bounded counters for the private deletion proxy. Never retain request data or epochs."""
from collections import Counter


OPERATIONS = {
    "/v1/account/deletion-session-status": "session",
    "/v1/account/deletions/status": "status",
    "/v1/account/deletions/cancel": "cancel",
    "/v1/account/deletions": "submit",
}
CAPACITY = {"session", "queue", "occupied", "timeout"}
SERVER = CAPACITY | {"coverage", "changed", "pending", "evidence", "unknown"}
PROBES = {"coverage", "changed", "pending", "checking", "mutation", "overlap", "unknown", "transport"}
DECISIONS = {"local", "closed", "expired", "mismatch", "unmarked", "invalid"}
CLOSURES = {"expired", "changed", "slow"} | {
    "probe_" + name for name in PROBES
} | {"server_" + name for name in SERVER}


class Diagnostics:
    """One writer at a time under the route lock. A second failure cannot restart an outage."""

    def __init__(self):
        self.proxy = Counter()
        self.server = Counter()
        self.decisions = Counter()
        self.probes = Counter()
        self.withdrawals = Counter()
        self.since = None
        self.cause = None
        self.closed = self.longest = 0

    def close(self, cause, now):
        if self.since is None:
            self.withdrawals[cause] += 1
            self.cause = cause
            self.since = now

    def reopen(self, now):
        if self.since is not None:
            duration = now - self.since
            self.closed += duration
            self.longest = max(self.longest, duration)
            self.since = self.cause = None

    def report(self, now):
        # Clip an unfinished withdrawal to the measurement window without reopening the route.
        tail = 0 if self.since is None else now - self.since
        return dict(proxy=dict(self.proxy), server=dict(self.server), decisions=dict(self.decisions),
                    probes=dict(self.probes), withdrawals=dict(self.withdrawals), closed_end=self.since is not None,
                    closed_ms=1000 * (self.closed + tail), longest_ms=1000 * max(self.longest, tail))
