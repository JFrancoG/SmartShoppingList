"""Bound the synthetic HTTP clients and measure each dispatch with a monotonic clock."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
from math import isclose
from time import monotonic

from host_latency import percentiles

# Retain the old maximum for ordinary reads. Other operations no longer
# compete for those same workers or queue behind reads during a burst.
RESERVED = {"read": 8, "add": 3, "replay": 3, "session": 3, "status": 4, "cancel": 3}
GENERATORS = ("shared", "reserved")


@contextmanager
def executors(profile):
    with ExitStack() as stack:
        if profile == "reserved":
            pools = {op: stack.enter_context(ThreadPoolExecutor(n)) for op, n in RESERVED.items()}
        elif profile is None or profile == "shared":
            shared = stack.enter_context(ThreadPoolExecutor(8))
            pools = dict.fromkeys(RESERVED, shared)
        else:
            raise ValueError("unknown load generator")
        yield pools


class Expired(Exception):
    """The scheduled request reached the one-second limit before dispatch."""


class Attempt:
    def __init__(self, due):
        self.due = due
        self.enqueued = monotonic()
        self.started = self.sent = self.received = self.expired = None

    def begin(self):
        self.started = monotonic()
        if self.started - self.due >= 1:
            self.expired = self.started
            raise Expired

    def dispatch(self):
        now = monotonic()
        if now - self.due >= 1:
            self.expired = now
            raise Expired
        self.sent = now

    def finish(self, response=None):
        self.received = monotonic()

    def sample(self, outcome):
        if outcome == "missed":
            if self.expired is None or self.sent is not None or self.received is not None:
                raise RuntimeError("sent request counted as missed")
            return (self.expired - self.due) * 1000
        if (outcome not in ("ok", "refused") or None in (self.started, self.sent, self.received)
                or not self.due <= self.enqueued <= self.started <= self.sent < self.received):
            raise RuntimeError("invalid client clock")
        return ((self.started - self.enqueued) * 1000, (self.sent - self.due) * 1000,
                (self.received - self.sent) * 1000)


def distribution(samples):
    if not samples:
        return None
    return {**percentiles(samples), "sum": sum(samples)}


def timings(attempts):
    result = {"expired": distribution([sample for outcome, sample in attempts if outcome == "missed"])}
    for kind in ("ok", "refused"):
        values = [sample for outcome, sample in attempts if outcome == kind]
        if values:
            queue, wait, http = zip(*values)
            total = [w + h for w, h in zip(wait, http)]
            result[kind] = dict(queue=distribution(queue), wait=distribution(wait),
                                http=distribution(http), total=distribution(total))
        else:
            result[kind] = None
    return result


def check_distribution(data, expected, *, allow_zero=False):
    if expected == 0:
        if data is not None:
            raise RuntimeError("latency without attempts")
        return
    keys = ("min", "p50", "p95", "p99", "max")
    if (not isinstance(data, dict) or set(data) != {"n", *keys, "sum"}
            or type(data["n"]) is not int or data["n"] != expected
            or not all(type(data[k]) in (int, float) and 0 <= data[k] < float("inf") for k in (*keys, "sum"))):
        raise RuntimeError("invalid client samples")
    values = [data[k] for k in keys]
    if values != sorted(values) or (not allow_zero and not values[0]):
        raise RuntimeError("invalid client percentiles")
    # Bound the sum using the actual nearest ranks, including repeated ranks.
    ranks = (1, (expected + 1) // 2, (95 * expected + 99) // 100,
             (99 * expected + 99) // 100, expected)
    lower = upper = values[0]
    for i in range(1, len(ranks)):
        gap = ranks[i] - ranks[i - 1]
        if not gap and values[i] != values[i - 1]:
            raise RuntimeError("different values for one rank")
        if gap:
            lower += (gap - 1) * values[i - 1] + values[i]
            upper += gap * values[i]
    if not lower - 1e-6 <= data["sum"] <= upper + 1e-6:
        raise RuntimeError("inconsistent latency sum")


def check_timings(row):
    data = row.get("client")
    if not isinstance(data, dict) or set(data) != {"ok", "refused", "expired"}:
        raise RuntimeError("missing client breakdown")
    check_distribution(data["expired"], row["missed"])
    if row["missed"] and data["expired"]["min"] < 1000:
        raise RuntimeError("early expiration")
    for kind in ("ok", "refused"):
        n, times = row[kind], data[kind]
        if not n and times is None:
            continue
        if not n or not isinstance(times, dict) or set(times) != {"queue", "wait", "http", "total"}:
            raise RuntimeError("unexpected client timing group")
        for key in times:
            check_distribution(times[key], n, allow_zero=key in ("queue", "wait"))
        queue, wait, http, total = (times[k] for k in ("queue", "wait", "http", "total"))
        if wait["max"] >= 1000 or not isclose(wait["sum"] + http["sum"], total["sum"], abs_tol=1e-6):
            raise RuntimeError("inconsistent client and HTTP durations")
        for k in ("min", "p50", "p95", "p99", "max", "sum"):
            if not queue[k] <= wait[k] <= total[k] or http[k] > total[k]:
                raise RuntimeError("inconsistent client time bounds")
        if (total["min"] + 1e-6 < wait["min"] + http["min"]
                or total["max"] > wait["max"] + http["max"] + 1e-6):
            raise RuntimeError("impossible total latency range")
        if kind == "ok" and any(total[k] > row[k] + 1e-6 for k in ("p50", "p95", "p99")):
            raise RuntimeError("HTTP completion later than validated result")
