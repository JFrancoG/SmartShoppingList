"""Private read timings and independent probes of the promoted test host."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from math import isclose
from time import monotonic, sleep

from load_generator import Attempt, check_distribution, distribution

PARTS = ("before", "auth", "page", "after")
METRICS = (*PARTS, "server", "outside")
STATES = ("idle", "transaction", "sync", "lock", "other")
PG_PERIOD = 0.019
POOL_PERIOD = 0.237

# No query text, bind values, session identifiers or other clients.
ACTIVITY = """
    SELECT CASE WHEN state = 'idle' THEN 'idle'
                WHEN state = 'idle in transaction' THEN 'transaction'
                WHEN state = 'active' AND wait_event = 'SyncRep' THEN 'sync'
                WHEN state = 'active' AND wait_event_type = 'Lock' THEN 'lock'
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


def activity(db):
    pair = [state for state, in db.execute(ACTIVITY)]
    if len(pair) != 2 or not all(state in STATES for state in pair):
        raise RuntimeError("expected two identifiable promoted application sessions")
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
def observers(pair, phases, seconds, enabled):
    if not enabled:
        yield None
        return
    from joint_handoff import promoted

    # A separate, verified local socket keeps the sampler out of the measured pool.
    with promoted(pair.root) as db, ThreadPoolExecutor(2) as workers:
        db.execute("SET default_transaction_read_only = on")
        db.execute("SET statement_timeout = '2s'")
        activity(db)
        checkout(pair.http.path)

        def launch(start):
            return (workers.submit(observe, start, phases, seconds, PG_PERIOD, lambda: activity(db)),
                    workers.submit(observe, start, phases, seconds, POOL_PERIOD, lambda: checkout(pair.http.path)))

        yield launch


def aggregate(samples, states, probes):
    if not samples or not states or not probes:
        raise RuntimeError("incomplete read window")
    counts = {name: sum(pair.count(name) for pair in states) for name in STATES}
    counts.update(n=len(states), both_busy=sum("idle" not in pair for pair in states),
                  both_sync=states.count(["sync", "sync"]))
    return dict(times={name: distribution([row[name] for row in samples]) for name in METRICS},
                activity=counts, checkout=distribution(probes))


def validate(row, seconds):
    info = row["read_wait"]
    if not isinstance(info, dict) or set(info) != {"times", "activity", "checkout"}:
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
    if (not isinstance(pg, dict) or set(pg) != {*STATES, "n", "both_busy", "both_sync"}
            or not all(type(v) is int and v >= 0 for v in pg.values())):
        raise RuntimeError("invalid connection sample")
    for sample, period in ((pool, POOL_PERIOD), (pg, PG_PERIOD)):
        if (not isinstance(sample, dict) or type(sample.get("n")) is not int
                or not 0.7 * seconds / period <= sample["n"] <= seconds / period + 1):
            raise RuntimeError("unexpected sampling coverage")
    check_distribution(pool, pool["n"])
    n, busy, sync = pg["n"], pg["both_busy"], pg["both_sync"]
    if (sum(pg[k] for k in STATES) != 2 * n or not 0 <= sync <= busy <= n
            or not n - busy <= pg["idle"] <= 2 * (n - busy)
            or not 2 * sync <= pg["sync"] <= n + sync):
        raise RuntimeError("inconsistent pool occupancy")
