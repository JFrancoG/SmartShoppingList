"""Publish paired per-phase read and pool observations only after validating all eight runs."""
import csv
import json

from cancel_pressure import read_run
from read_wait import METRICS
from rearm_comparison import check_calibrations, summary
from service_objectives import CROSS_ORDER, PHASES, reports

# Within each rearm schedule, each delay goes first once.
DELAYS = ((10, 0), (0, 10), (10, 0), (0, 10))


def phase_row(window, phase):
    ops = window["phases"][phase]
    read = ops["read"]
    observed = read["read_wait"]
    client = read["client"]["ok"]
    first = read["first_ms"]
    result = dict(phase=phase, offered=read["offered"], missed=read["missed"], ok=read["ok"],
                  target=read["target"], first_ms=first, validated_p95_ms=read["p95"],
                  validated_p99_ms=read["p99"],
                  other_missed=sum(row["missed"] for op, row in ops.items() if op != "read"),
                  refused=sum(row["refused"] for row in ops.values()), cancel_ok=ops["cancel"]["ok"],
                  session_ok=ops["session"]["ok"], status_ok=ops["status"]["ok"])
    for name in ("wait", "http", *METRICS, "checkout"):
        if name == "checkout":
            metric = observed[name]
            result["checkout_n"] = metric["n"]
        elif name in METRICS:
            metric = observed["times"][name]
        else:
            metric = client[name]
        for k in ("p50", "p95", "p99", "sum"):
            result[f"{name}_{k}_ms"] = metric[k]
    result.update({"pg_" + key: value for key, value in sorted(observed["activity"].items())})
    return result


def export(source, destination):
    stream = iter(source)
    rows = []
    for leg, pair in enumerate(DELAYS, 1):
        for position, delay in enumerate(pair, 1):
            output = read_run(stream, prepared=False)
            windows = []
            for line in reports(output, sustained=True, fast=CROSS_ORDER[leg - 1], leg=leg, link_ms=delay,
                                generator="reserved", read_wait=True):
                window = json.loads(line.split(" ", 1)[1])
                info = summary(window)
                windows.append(info)
                keys = dict(leg=leg, position=position, generator="reserved")
                for name in ("registry", "mode", "schedule", "rtt_ms", "seconds_per_phase", "link_p95_ms",
                             "writes_n", "writes_p95_ms", "checks", "closed_end", "recovery_all_ms"):
                    keys[name] = info[name]
                rows.extend(keys | phase_row(window, phase) for phase in PHASES)
            check_calibrations(windows)
    if any(line.strip() for line in stream):
        raise RuntimeError("unexpected evidence after last read profile")
    writer = csv.DictWriter(destination, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    import sys

    export(sys.stdin, sys.stdout)
