"""Aggregate-only service objectives for the synthetic promoted-host comparison."""
from collections import Counter
import json
import math

import burst_order
import group_load

from admission_diagnostics import CLOSURES, PROBES
from host_latency import check_samples
from load_generator import GENERATORS, check_timings
from read_wait import validate as validate_reads, validate_pool
from mixed_reports import check_withdrawals, count, counters, positive, samples, server_labels

# One cycle per second at baseline. The last four requests coincide only under stress.
MIX = ("read", "add", "read", "session", "read", "read", "status", "read", "read", "read",
       "replay", "read", "read", "cancel", "read", "read", "read", "read", "status", "read")
CROSS_SECONDS = 20
CROSS_ORDER = (False, True, True, False)
HINTS = ("used", "late", "rejected", "absent", "ambiguous")
PHASES = {"normal": 1, "peak": 3, "stress": 6, "recovery": 1}
ORDER = {"witness": ("selective", "fair"), "receipts": ("fair", "selective")}
# Provisional success percentage, p95 and p99 (ms). Stress characterizes overload only.
TARGETS = {"read": (99, 250, 500), "add": (99, 500, 1000), "replay": (99, 500, 1000),
           "session": (99, 250, 500), "status": (99, 500, 1000), "cancel": (99, 500, 1000)}


def schedule(seconds):
    """Fixed arrivals, independent of response time. Preserve the same mix in bursts."""
    offset = 0
    cycle = 0
    for phase, rate in PHASES.items():
        order = MIX
        if phase == "stress":
            order = tuple(op for op in MIX if op in ("add", "replay", "read")) + (
                "session", "status", "status", "cancel")
        for i in range(rate * seconds):
            for slot, op in enumerate(order):
                tick = slot // 4 * 4 if phase == "stress" else slot
                yield offset + (i + tick / len(order)) / rate, phase, cycle, op
            cycle += 1
        offset += seconds


def assessment(phase, op, row):
    minimum, p95, p99 = TARGETS[op]
    if phase == "stress":
        return "observe"
    if (row["ok"] * 100 < minimum * row["offered"] or not row["ok"]
            or row["p95"] > p95 or row["p99"] > p99
            or (phase == "recovery" and row["first_ms"] > 2000)):
        return "miss"
    return "small" if row["ok"] < 100 else "met"


def summarize(phase, op, results):
    samples = sorted(ms for outcome, ms, _ in results if outcome == "ok")
    counts = Counter(outcome for outcome, _, _ in results)
    row = dict(offered=len(results), ok=len(samples), refused=counts["refused"], missed=counts["missed"])
    for p in (50, 95, 99):
        row[f"p{p}"] = samples[(len(samples) * p - 1) // 100] if samples else None
    row["first_ms"] = min((offset + ms for outcome, ms, offset in results if outcome == "ok"), default=None)
    row["target"] = assessment(phase, op, row)
    return row


def valid_row(phase, op, row, expected, *, timed=False, read_wait=False, pool_size=None, group_profile=None):
    counts = {"offered", "ok", "refused", "missed"}
    fields = counts | {"p50", "p95", "p99", "first_ms", "target", "reasons"}
    if timed:
        fields.add("client")
    if read_wait:
        fields.add("read_wait")
    if not isinstance(row, dict) or set(row) != fields:
        return False
    if not all(type(row[k]) is int and row[k] >= 0 for k in counts):
        return False
    if row["offered"] != expected or row["ok"] + row["refused"] + row["missed"] != expected:
        return False
    times = [row[k] for k in ("p50", "p95", "p99")]
    if row["ok"]:
        if type(row["first_ms"]) not in (float, int) or not 0 < row["first_ms"] < math.inf:
            return False
        if not all(type(t) in (float, int) and 0 < t < math.inf for t in times) or times != sorted(times):
            return False
    elif row["first_ms"] is not None or times != [None] * 3:
        return False
    if timed:
        check_timings(row)
    if read_wait:
        validate_reads(row, CROSS_SECONDS, pool_size, group_profile)
    return row["target"] == assessment(phase, op, row)


def check_diagnostics(report):
    """Reconcile client outcomes with window-wide proxy and upstream counters."""
    data = report["diagnostics"]
    fields = {"proxy", "server", "withdrawals", "probes", "checks", "ready", "forwarded"}
    if not isinstance(data, dict) or set(data) != fields:
        raise RuntimeError("unexpected service diagnostics")
    episodes = counters(data["withdrawals"], CLOSURES)
    if (not count(data["checks"]) or not count(data["ready"]) or not data["ready"]
            or counters(data["probes"], PROBES) != data["checks"] - data["ready"]):
        raise RuntimeError("inconsistent service probes")
    # The window starts armed. Each subsequent withdrawal requires two new good probes.
    if episodes > 1 + data["ready"] // 2:
        raise RuntimeError("too few successful probes to rearm the route")
    allowed = {op: {"proxy." + cause for cause in data["withdrawals"]} for op in ("session", "status", "cancel")}
    for label in server_labels():
        op, reason = label.split(".", 1)
        allowed[op].add("server." + reason)
    if report["mode"] == "fair":
        for op in ("status", "cancel"):
            allowed[op].update(("proxy.full", "proxy.timeout"))
            allowed[op].update("proxy.withdrawn." + cause for cause in data["withdrawals"])
    layers = {"proxy": Counter(), "server": Counter()}
    successes = 0
    for phase, rows in report["phases"].items():
        for op, row in rows.items():
            if op in allowed:
                successes += row["ok"]
            if counters(row["reasons"], allowed.get(op, set())) != row["refused"]:
                raise RuntimeError(f"unexplained service refusal for {phase} {op}")
            for label, n in row["reasons"].items():
                layer, reason = label.split(".", 1)
                # The older FIFO window counter counts all interrupted waiters together.
                if reason.startswith("withdrawn."):
                    reason = "withdrawn"
                layers[layer][op + "." + reason] += n
    for layer, expected in layers.items():
        counters(data[layer], expected.keys())
        if data[layer] != expected:
            raise RuntimeError(f"inconsistent {layer} service refusals")
    if not count(data["forwarded"]) or data["forwarded"] != successes + sum(layers["server"].values()):
        raise RuntimeError("wrong number of forwarded deletion requests")
    if not episodes and any(not key.endswith(".local") for key in layers["server"]):
        raise RuntimeError("non-local server refusal without withdrawal")
    check_withdrawals(data)


def check_rearm(report, fast, leg=None):
    timing, stats = report["rearm"], report["diagnostics"]
    fields = {"fast", "accelerated", "probe_ms", "closed_end", "closure", "after"}
    if leg is not None:
        fields.add("hints")
    if (not isinstance(timing, dict) or set(timing) != fields or timing["fast"] is not fast
            or type(timing["closed_end"]) is not bool or not positive(timing["probe_ms"])):
        raise RuntimeError("invalid rearm measurements")
    withdrawals = stats["withdrawals"]
    episodes = sum(withdrawals.values())
    eligible = sum(withdrawals.get(k, 0) for k in ("probe_mutation", "probe_overlap"))
    closed = samples(timing["closure"]) if timing["closure"] is not None else 0
    after = samples(timing["after"]) if timing["after"] is not None else 0
    if closed + int(timing["closed_end"]) != episodes or after > min(closed, eligible):
        raise RuntimeError("inconsistent rearm samples")
    if leg is not None:
        hints = timing["hints"]
        if counters(hints, set(HINTS)) != eligible:
            raise RuntimeError("unaccounted mutation withdrawal")
        used = hints.get("used", 0)
        if not after <= used <= after + int(timing["closed_end"]):
            raise RuntimeError("wrong number of associated responses")
        cancels = [phase["cancel"] for phase in report["phases"].values()]
        rejected = sum(n for row in cancels for label, n in row["reasons"].items() if label.startswith("server."))
        if (used + hints.get("late", 0) > sum(row["ok"] for row in cancels)
                or hints.get("rejected", 0) > rejected):
            raise RuntimeError("unexplained mutation response")
        if not count(timing["accelerated"]) or timing["accelerated"] > 2 * used:
            raise RuntimeError("accelerated without a completion")
    early = timing["accelerated"]
    if (not count(early) or early > stats["checks"] or (not fast and early)
            or early > 2 * min(eligible, after + int(timing["closed_end"]))):
        raise RuntimeError("unexpected accelerated probes")


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise RuntimeError("duplicate service field")
    return fields


CONTROL_PREFIX = "PREPARED_CANCEL "
PROFILES = (0, 10)
CONTROL_FIELDS = ("registry", "mode", "pressure", "rtt_ms", "first_http", "first_ms", "retry_after_ms",
                  "cancelled_ms", "replay", "stale_http", "sessions")


def prepared_controls(output, link_ms):
    lines = [line for line in output.splitlines() if line.startswith(CONTROL_PREFIX)]
    expected = [(registry, mode, pressure) for registry, modes in ORDER.items()
                for mode in modes for pressure in ("occupied", "queued")]
    if len(lines) != len(expected) or type(link_ms) is not int or link_ms not in PROFILES:
        raise RuntimeError("expected both pressure levels for each policy and registry")
    rows = []
    for line, case in zip(lines, expected):
        row = json.loads(line[len(CONTROL_PREFIX):], object_pairs_hook=unique_fields)
        if (not isinstance(row, dict) or set(row) != set(CONTROL_FIELDS)
                or (row["registry"], row["mode"], row["pressure"]) != case
                or any(type(row[k]) is not int for k in ("rtt_ms", "first_http", "stale_http", "sessions"))
                or row["rtt_ms"] != link_ms or row["replay"] != "cancelled"
                or row["stale_http"] != 409 or row["sessions"] != 2):
            raise RuntimeError("invalid prepared cancellation evidence")
        first, total, retry = row["first_ms"], row["cancelled_ms"], row["retry_after_ms"]
        if not positive(first) or not positive(total) or total < first:
            raise RuntimeError("invalid cancellation timings")
        if row["mode"] == "fair":
            if row["first_http"] != 200 or retry is not None or first >= 5000:
                raise RuntimeError("unexpected FIFO cancellation outcome")
        elif (row["first_http"] != 503 or first >= 750 or not positive(retry)
              or retry < 1000 or total < first + retry):
            raise RuntimeError("unexpected selective cancellation retry")
        rows.append({k: row[k] for k in CONTROL_FIELDS})
    return rows


def check_latency(latency, link_ms, seconds):
    if (not isinstance(latency, dict) or set(latency) != {"rtt_ms", "direct", "link", "baseline", "paired", "writes"}
            or type(link_ms) is not int or link_ms not in PROFILES
            or type(latency["rtt_ms"]) is not int or latency["rtt_ms"] != link_ms):
        raise RuntimeError("unexpected latency profile")
    for key in ("direct", "link", "baseline", "paired", "writes"):
        n = seconds * sum(PHASES.values()) if key == "writes" else 100
        check_samples(latency[key], n)
    if min(latency[k]["min"] for k in ("link", "paired", "writes")) < link_ms:
        raise RuntimeError("missing round trip on the delayed path")


def reports(output, sustained=False, *, fast=False, leg=None, link_ms=None, generator=None,
            read_wait=False, pool_size=None, group_profile=None, burst=None):
    seconds = 15 if sustained else 1
    fields = {"registry", "mode", "seconds", "phases", "diagnostics", "rearm"}
    controls = {}
    if burst is not None:
        burst_order.check_options(burst, group_profile, pool_size, leg)
        fields.add("arrivals")
    if group_profile is not None and (group_profile not in group_load.ALL_PROFILES or pool_size is None or link_ms != 10):
        raise RuntimeError("group comparison requires a delayed pool run")
    if pool_size is not None:
        if not read_wait or type(pool_size) is not int or pool_size not in (2, 4):
            raise RuntimeError("pool comparison requires instrumented reads and two or four connections")
        fields.add("pool")
    if read_wait and generator != "reserved":
        raise RuntimeError("read timing requires reserved workers")
    if generator is not None:
        if generator not in GENERATORS or leg is None or link_ms is None:
            raise RuntimeError("generator comparison requires a numbered link run")
        fields.add("generator")
    if link_ms is not None:
        fields.add("latency")
    if leg is not None:
        if (not sustained or type(leg) is not int or not 1 <= leg <= len(CROSS_ORDER)
                or CROSS_ORDER[leg - 1] is not fast):
            raise RuntimeError("unexpected crossover schedule")
        seconds = CROSS_SECONDS
        fields.add("leg")
    prefix = "FAST_LOAD " if fast else "SERVICE_LOAD "
    if leg is not None and any(line.startswith("SERVICE_LOAD " if fast else "FAST_LOAD ")
                               for line in output.splitlines()):
        raise RuntimeError("mixed schedules within one leg")
    lines = [line for line in output.splitlines() if line.startswith(prefix)]
    expected = [(registry, mode) for registry, modes in ORDER.items() for mode in modes]
    if len(lines) != len(expected):
        raise RuntimeError("missing or duplicate service report")
    for line, (registry, mode) in zip(lines, expected):
        data = json.loads(line.split(" ", 1)[1], object_pairs_hook=unique_fields)
        if (not isinstance(data, dict) or set(data) != fields
                or data.get("generator") != generator
                or (leg is not None and (type(data["leg"]) is not int or data["leg"] != leg))
                or (data["registry"], data["mode"]) != (registry, mode)
                or type(data["seconds"]) is not int or data["seconds"] != seconds
                or not isinstance(data["phases"], dict) or set(data["phases"]) != set(PHASES)):
            raise RuntimeError("unexpected service window")
        if pool_size is not None:
            validate_pool(data["pool"], registry, pool_size)
            if controls.setdefault(registry, data["pool"]) != data["pool"]:
                raise RuntimeError("conflicting connection limit controls")
        for phase, rate in PHASES.items():
            rows = data["phases"][phase]
            if (not isinstance(rows, dict) or set(rows) != set(TARGETS)
                    or not all(valid_row(phase, op, rows[op], seconds * rate * MIX.count(op),
                                         timed=generator is not None, read_wait=read_wait and op == "read",
                                         pool_size=pool_size, group_profile=group_profile)
                               for op in TARGETS)):
                raise RuntimeError(f"invalid service measurements for {registry} {mode} {phase}")
        if link_ms is not None:
            check_latency(data["latency"], link_ms, seconds)
        if burst is not None:
            burst_order.validate(data["arrivals"], group_profile, burst, data["phases"]["stress"])
        check_diagnostics(data)
        check_rearm(data, fast, leg)
        if any(not sum(rows[op]["ok"] for rows in data["phases"].values()) for op in TARGETS):
            raise RuntimeError("operation never completed during service comparison")
    return lines


def export_csv(output, destination, *, fast=False, leg=None):
    """Export a complete sustained run, never the shorter CI sample."""
    import csv

    lines = reports(output, sustained=True, fast=fast, leg=leg)
    writer = csv.writer(destination, lineterminator="\n")
    writer.writerow(("registry", "mode", "phase", "operation", "seconds", "offered", "ok", "refused",
                     "missed", "p50_ms", "p95_ms", "p99_ms", "first_ms", "target",
                     "proxy_503", "vapor_503", "reasons"))
    for line in lines:
        report = json.loads(line.split(" ", 1)[1])
        for phase in PHASES:
            for op in TARGETS:
                row = report["phases"][phase][op]
                times = [round(row[key], 3) if row[key] is not None else ""
                         for key in ("p50", "p95", "p99", "first_ms")]
                reasons = row["reasons"]
                proxy = sum(n for key, n in reasons.items() if key.startswith("proxy."))
                detail = "|".join(f"{key}={n}" for key, n in sorted(reasons.items()))
                writer.writerow((report["registry"], report["mode"], phase, op, report["seconds"],
                                 row["offered"], row["ok"], row["refused"], row["missed"], *times, row["target"],
                                 proxy, row["refused"] - proxy, detail))


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--fast-rearm", action="store_true", help="export the completion-triggered series")
    options.add_argument("--leg", type=int, choices=range(1, len(CROSS_ORDER) + 1))
    args = parser.parse_args()
    export_csv(sys.stdin.read(), sys.stdout, leg=args.leg,
               fast=CROSS_ORDER[args.leg - 1] if args.leg else args.fast_rearm)
