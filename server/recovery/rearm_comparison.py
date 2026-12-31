"""Publish paired, sustained rearm evidence without request data or clock timestamps."""
import csv
import json

from service_objectives import CROSS_ORDER, HINTS, ORDER, PHASES, reports


def summary(data):
    timing, stats = data["rearm"], data["diagnostics"]
    # readyGeneration performs two coverage queries around the pending-job query.
    # An overlap is detected only after all three. Unknown failures get no credit.
    failed = stats["probes"]
    sql_min = (3 * (stats["ready"] + failed.get("overlap", 0) + failed.get("changed", 0))
               + 2 * failed.get("pending", 0) + failed.get("coverage", 0))
    result = dict(registry=data["registry"], mode=data["mode"],
                  schedule="fast" if timing["fast"] else "periodic", seconds_per_phase=data["seconds"],
                  checks=stats["checks"], accelerated=timing["accelerated"], ready=stats["ready"],
                  sql_min=sql_min, probe_ms=round(timing["probe_ms"], 3),
                  mutation=failed.get("mutation", 0), overlap=failed.get("overlap", 0),
                  withdrawals=sum(stats["withdrawals"].values()), closed_end=int(timing["closed_end"]))
    for metric in ("closure", "after"):
        times = timing[metric]
        result[metric + "_n"] = times["n"] if times else 0
        for quantile in ("p50", "p95", "max"):
            result[f"{metric}_{quantile}_ms"] = round(times[quantile], 3) if times else ""
    for phase in PHASES:
        rows = data["phases"][phase]
        result[phase + "_503"] = sum(row["refused"] for row in rows.values())
        result[phase + "_missed"] = sum(row["missed"] for row in rows.values())
    peak = data["phases"]["peak"]["status"]
    stress = data["phases"]["stress"]
    result.update(peak_status_ok=peak["ok"], peak_status_target=peak["target"],
                  stress_status_ok=stress["status"]["ok"], stress_cancel_ok=stress["cancel"]["ok"])
    if "leg" in data or "latency" in data:
        result.update(peak_status_offered=peak["offered"], peak_status_refused=peak["refused"],
                      peak_status_missed=peak["missed"], stress_cancel_offered=stress["cancel"]["offered"])
        for quantile in ("p95", "p99"):
            value = peak[quantile]
            result["peak_status_" + quantile + "_ms"] = round(value, 3) if value is not None else ""
    if "leg" in data:
        for kind in HINTS:
            result["hint_" + kind] = timing["hints"].get(kind, 0)
    for phase, ops in data["phases"].items():
        result[phase + "_misses"] = sum(row["target"] == "miss" for row in ops.values())
    first = [row["first_ms"] for row in data["phases"]["recovery"].values()]
    result["recovery_all_ms"] = round(max(first), 3) if None not in first else ""
    if "latency" in data:
        latency = data["latency"]
        result["recovery_missing"] = "|".join(sorted(
            op for op, row in data["phases"]["recovery"].items() if row["first_ms"] is None))
        cancel = stress["cancel"]
        result.update(profile="local", rtt_ms=latency["rtt_ms"], stress_cancel_refused=cancel["refused"],
                      stress_cancel_missed=cancel["missed"])
        for name, operation in (("stress_cancel", cancel), ("peak_status", peak)):
            reasons = sorted(operation["reasons"].items())
            result[name + "_reasons"] = "|".join(f"{key}={n}" for key, n in reasons)
        for name in ("direct", "link", "baseline", "paired", "writes"):
            row = latency[name]
            result[name + "_n"] = row["n"]
            for key in ("min", "p50", "p95", "p99", "max"):
                result[f"{name}_{key}_ms"] = row[key]
    return result


def crossover(output, link_ms=None):
    """Require the actual run order, including both middle fast runs and their leg numbers."""
    lines = [line for line in output.splitlines() if line.startswith(("SERVICE_LOAD ", "FAST_LOAD "))]
    size = sum(map(len, ORDER.values()))
    if len(lines) != size * len(CROSS_ORDER):
        raise RuntimeError("incomplete or duplicate crossover")
    rows = []
    for leg, fast in enumerate(CROSS_ORDER, 1):
        block = "\n".join(lines[(leg - 1) * size:leg * size])
        for line in reports(block, sustained=True, fast=fast, leg=leg, link_ms=link_ms):
            data = json.loads(line.split(" ", 1)[1])
            rows.append(dict(leg=leg, order="periodic-fast" if leg <= 2 else "fast-periodic",
                             **summary(data)))
    return rows


def check_calibrations(rows):
    # Each lab calibrates once before running all its windows.
    calibrations = {}
    for row in rows:
        key = row.get("leg"), row["registry"]
        values = {k: v for k, v in row.items() if k.startswith(("direct_", "link_", "baseline_", "paired_"))}
        if calibrations.setdefault(key, values) != values:
            raise RuntimeError("conflicting link calibrations")


def compare_csv(output, destination, *, crossed=False, link_ms=None):
    # Both series must be complete before publishing even the header.
    if crossed:
        rows = crossover(output, link_ms)
    else:
        periodic = reports(output, sustained=link_ms is None, link_ms=link_ms)
        fast = reports(output, sustained=link_ms is None, fast=True, link_ms=link_ms)
        rows = [summary(json.loads(line.split(" ", 1)[1])) for pair in zip(periodic, fast) for line in pair]
    if link_ms is not None:
        check_calibrations(rows)
    writer = csv.DictWriter(destination, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--crossed", action="store_true", help="require all four 20-second legs in order")
    parser.add_argument("--link-ms", type=int, choices=(0, 10), help="short link run or four --crossed legs")
    args = parser.parse_args()
    compare_csv(sys.stdin.read(), sys.stdout, crossed=args.crossed, link_ms=args.link_ms)
