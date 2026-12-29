"""Aggregate-only service objectives for the synthetic promoted-host comparison."""
from collections import Counter
import json
import math

from admission_diagnostics import CLOSURES, PROBES
from mixed_reports import check_withdrawals, count, counters, server_labels

# One cycle per second at baseline. The last four requests coincide only under stress.
MIX = ("read", "add", "read", "session", "read", "read", "status", "read", "read", "read",
       "replay", "read", "read", "cancel", "read", "read", "read", "read", "status", "read")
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


def valid_row(phase, op, row, expected):
    counts = {"offered", "ok", "refused", "missed"}
    if not isinstance(row, dict) or set(row) != counts | {"p50", "p95", "p99", "first_ms", "target", "reasons"}:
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


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise RuntimeError("duplicate service field")
    return fields


def reports(output, sustained=False):
    seconds = 15 if sustained else 1
    lines = [line for line in output.splitlines() if line.startswith("SERVICE_LOAD ")]
    expected = [(registry, mode) for registry, modes in ORDER.items() for mode in modes]
    if len(lines) != len(expected):
        raise RuntimeError("missing or duplicate service report")
    for line, (registry, mode) in zip(lines, expected):
        data = json.loads(line.split(" ", 1)[1], object_pairs_hook=unique_fields)
        if (not isinstance(data, dict) or set(data) != {"registry", "mode", "seconds", "phases", "diagnostics"}
                or (data["registry"], data["mode"]) != (registry, mode)
                or type(data["seconds"]) is not int or data["seconds"] != seconds
                or not isinstance(data["phases"], dict) or set(data["phases"]) != set(PHASES)):
            raise RuntimeError("unexpected service window")
        for phase, rate in PHASES.items():
            rows = data["phases"][phase]
            if (not isinstance(rows, dict) or set(rows) != set(TARGETS)
                    or not all(valid_row(phase, op, rows[op], seconds * rate * MIX.count(op)) for op in TARGETS)):
                raise RuntimeError(f"invalid service measurements for {registry} {mode} {phase}")
        check_diagnostics(data)
        if any(not sum(rows[op]["ok"] for rows in data["phases"].values()) for op in TARGETS):
            raise RuntimeError("operation never completed during service comparison")
    return lines


def export_csv(output, destination):
    """Export a complete sustained run, never the shorter CI sample."""
    import csv

    lines = reports(output, sustained=True)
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
    import sys

    export_csv(sys.stdin.read(), sys.stdout)
