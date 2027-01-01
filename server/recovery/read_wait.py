"""Private read timings and independent probes of the promoted test host."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from math import isclose
from time import monotonic, sleep

import group_load
from load_generator import Attempt, check_distribution, distribution

PARTS = ("before", "auth", "page", "after")
METRICS = (*PARTS, "server", "outside")
STATES = ("idle", "transaction", "sync", "lock", "other")
LOCKS = ("lock_transactionid", "lock_tuple", "lock_other")
PG_PERIOD = 0.019
POOL_PERIOD = 0.237

# No query text, bind values, session identifiers or other clients.
ACTIVITY = """
    SELECT CASE WHEN state = 'idle' THEN 'idle'
                WHEN state = 'idle in transaction' THEN 'transaction'
                WHEN state = 'active' AND wait_event = 'SyncRep' THEN 'sync'
                WHEN state = 'active' AND wait_event_type = 'Lock' THEN
                     CASE wait_event WHEN 'transactionid' THEN 'lock_transactionid'
                                     WHEN 'tuple' THEN 'lock_tuple'
                                     ELSE 'lock_other' END
                WHEN state = 'active' THEN 'other' END
    FROM pg_stat_activity
    WHERE datname = current_database() AND backend_type = 'client backend'
      AND application_name = 'deletion_lab'
"""


def duration(value):
    if not value or not value.isascii() or not value.isdecimal() or not 0 < int(value) <= 5_000_000_000:
        raise RuntimeError("invalid lab timing")
    return int(value) / 1_000_000


class ReadAttempt(Attempt):
    def finish(self, response):
        super().finish(response)
        fields = response.getheader("X-Lab-Read-Ns", "").split(",")
        if len(fields) != len(PARTS):
            raise RuntimeError("missing server read measurements")
        parts = [duration(value) for value in fields]
        server = sum(parts)
        outside = (self.received - self.sent) * 1000 - server
        if outside < 0:
            raise RuntimeError("server time exceeds HTTP duration")
        self.read = dict(zip(METRICS, [*parts, server, outside]))


def checkout(path, sent=None):
    from availability import LocalHTTP

    with closing(LocalHTTP(path)) as client:
        client.request("GET", "/lab-checkout", headers={"X-SmartList-Contract": "0.6"})
        if sent is not None:
            sent.set()
        with client.getresponse() as response:
            if response.status != 204 or response.read():
                raise RuntimeError("invalid checkout probe")
            return duration(response.getheader("X-Lab-Checkout-Ns"))


def activity(db, size=2, *, detail=False):
    pair = [state for state, in db.execute(ACTIVITY)]
    if not detail:
        pair = ["lock" if state in LOCKS else state for state in pair]
    allowed = (*STATES, *LOCKS) if detail else STATES
    if len(pair) != size or not all(state in allowed for state in pair):
        raise RuntimeError("unexpected number or state of promoted application sessions")
    return pair


def observe(start, phases, seconds, period, probe):
    # Skip late ticks instead of catching up. Keep only observations completed in the same phase.
    result = {phase: [] for phase in phases}
    tick = 0
    while tick * period < seconds * len(phases):
        sleep(max(0, start + tick * period - monotonic()))
        elapsed = monotonic() - start
        index = int(elapsed // seconds)
        if index >= len(phases):
            break
        sample = probe()
        end = monotonic() - start
        if end < (index + 1) * seconds:
            result[phases[index]].append(sample)
        tick = max(tick + 1, int(end / period) + 1)
    return result


@contextmanager
def observers(pair, phases, seconds, enabled, size=2, *, detail=False):
    if not enabled:
        yield None
        return
    from joint_handoff import promoted

    # A separate, verified local socket keeps the sampler out of the measured pool.
    with promoted(pair.root) as db, ThreadPoolExecutor(2) as workers:
        db.execute("SET default_transaction_read_only = on")
        db.execute("SET statement_timeout = '2s'")
        activity(db, size, detail=detail)
        checkout(pair.http.path)

        def launch(start):
            return (workers.submit(observe, start, phases, seconds, PG_PERIOD,
                                   lambda: activity(db, size, detail=detail)),
                    workers.submit(observe, start, phases, seconds, POOL_PERIOD, lambda: checkout(pair.http.path)))

        yield launch


def aggregate(samples, states, probes, pool_size=None, *, groups=None):
    if not samples or not states or not probes:
        raise RuntimeError("incomplete read window")
    counts = {name: sum(pair.count(name) for pair in states) for name in STATES}
    prefix = "all" if pool_size is not None else "both"
    counts["n"] = len(states)
    counts[prefix + "_busy"] = sum("idle" not in group for group in states)
    counts[prefix + "_sync"] = states.count(["sync"] * (pool_size or 2))
    result = dict(times={name: distribution([row[name] for row in samples]) for name in METRICS},
                  activity=counts, checkout=distribution(probes))
    if groups is not None:
        result["groups"] = groups
        result["locks"] = {name: sum(pair.count(name) for pair in states) for name in LOCKS}
        counts["lock"] += sum(result["locks"].values())
    return result


def validate(row, seconds, pool_size=None, group_profile=None):
    info = row["read_wait"]
    fields = {"times", "activity", "checkout"}
    if group_profile is not None:
        fields.update(("groups", "locks"))
    if not isinstance(info, dict) or set(info) != fields:
        raise RuntimeError("invalid read diagnostics")
    data, pool, pg = info["times"], info["checkout"], info["activity"]
    if not row["ok"] or not isinstance(data, dict) or set(data) != set(METRICS):
        raise RuntimeError("incomplete read timings")
    for key, value in data.items():
        check_distribution(value, row["ok"], allow_zero=key == "outside")
    http = row["client"]["ok"]["http"]
    if (not isclose(sum(data[k]["sum"] for k in PARTS), data["server"]["sum"], abs_tol=1e-6)
            or not isclose(data["server"]["sum"] + data["outside"]["sum"], http["sum"], abs_tol=1e-6)):
        raise RuntimeError("inconsistent read durations")
    for k in ("min", "p50", "p95", "p99", "max"):
        if (max(data[p][k] for p in PARTS) > data["server"][k]
                or max(data["server"][k], data["outside"][k]) > http[k] + 1e-6):
            raise RuntimeError("inconsistent read time bounds")
    size = pool_size or 2
    prefix = "all" if pool_size is not None else "both"
    if (not isinstance(pg, dict) or set(pg) != {*STATES, "n", prefix + "_busy", prefix + "_sync"}
            or not all(type(v) is int and v >= 0 for v in pg.values())):
        raise RuntimeError("invalid connection sample")
    if group_profile is not None:
        group_load.validate(info["groups"], group_profile, row)
        locks = info["locks"]
        if (not isinstance(locks, dict) or set(locks) != set(LOCKS)
                or any(type(n) is not int or n < 0 for n in locks.values()) or sum(locks.values()) != pg["lock"]):
            raise RuntimeError("unreconciled lock samples")
    for sample, period in ((pool, POOL_PERIOD), (pg, PG_PERIOD)):
        if (not isinstance(sample, dict) or type(sample.get("n")) is not int
                or not 0.7 * seconds / period <= sample["n"] <= seconds / period + 1):
            raise RuntimeError("unexpected sampling coverage")
    check_distribution(pool, pool["n"])
    n, busy, sync = pg["n"], pg[prefix + "_busy"], pg[prefix + "_sync"]
    # Every non-full snapshot has at least one idle session. Each snapshot
    # outside all-sync has at most size - 1 synchronous waiters.
    if (sum(pg[k] for k in STATES) != size * n or not 0 <= sync <= busy <= n
            or not n - busy <= pg["idle"] <= size * (n - busy)
            or not size * sync <= pg["sync"] <= (size - 1) * n + sync):
        raise RuntimeError("inconsistent pool occupancy")


def validate_pool(data, registry, size):
    times = ("spare_ms", "full_ms", "page_min_ms", "released_ms")
    if (not isinstance(data, dict) or set(data) != {"registry", "size", *times}
            or type(data["size"]) is not int or data["size"] != size or data["registry"] != registry
            or not all(type(data[k]) in (int, float) and 0 < data[k] < 5000 for k in times)
            or min(data["page_min_ms"], data["full_ms"]) < 200
            or max(data["spare_ms"], data["released_ms"]) >= 200):
        raise RuntimeError("invalid connection limit control")
