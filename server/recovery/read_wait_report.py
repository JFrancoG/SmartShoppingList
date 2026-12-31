"""Publish paired per-phase read and pool observations only after validating the full comparison."""
import csv
import json

from cancel_pressure import read_run
from read_wait import METRICS
from rearm_comparison import check_calibrations, summary
from service_objectives import CROSS_ORDER, PHASES, reports

# Within each rearm schedule, each delay goes first once.
DELAYS = ((10, 0), (0, 10), (10, 0), (0, 10))


def profiles(leg, compare_pools):
    # Reverse the adjacent size pairs for the second half of the crossover.
    # Each delay/size combination occupies each position exactly once.
    delays = DELAYS[leg - 1]
    if not compare_pools:
        return [(ms, None) for ms in delays]
    result = []
    for ms in delays:
        sizes = (4, 2) if (ms == 10) == (leg <= 2) else (2, 4)
        result.extend((ms, size) for size in sizes)
    return result


def account_metrics(ops):
    result = {}
    for op in ("session", "status", "cancel"):
        row = ops[op]
        proxy = sum(n for k, n in row["reasons"].items() if k.startswith("proxy."))
        for key in ("offered", "missed", "target", "first_ms"):
            result[f"{op}_{key}"] = row[key]
        result[f"{op}_proxy_503"] = proxy
        result[f"{op}_vapor_503"] = row["refused"] - proxy
        result[f"{op}_validated_p99_ms"] = row["p99"]
    return result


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
    if "pool" in window:
        result.update(account_metrics(ops))
        result["all_offered"] = sum(row["offered"] for row in ops.values())
        result["all_ok"] = sum(row["ok"] for row in ops.values())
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


def export(source, destination, *, compare_pools=False):
    stream = iter(source)
    rows = []
    for leg in range(1, len(CROSS_ORDER) + 1):
        for position, (delay, size) in enumerate(profiles(leg, compare_pools), 1):
            output = read_run(stream, prepared=False, pool_size=size)
            windows = []
            for line in reports(output, sustained=True, fast=CROSS_ORDER[leg - 1], leg=leg, link_ms=delay,
                                generator="reserved", read_wait=True, pool_size=size):
                window = json.loads(line.split(" ", 1)[1])
                info = summary(window)
                windows.append(info)
                keys = dict(leg=leg, position=position, generator="reserved")
                for name in ("registry", "mode", "schedule", "rtt_ms", "seconds_per_phase", "link_p95_ms",
                             "writes_n", "writes_p95_ms", "checks", "closed_end", "recovery_all_ms"):
                    keys[name] = info[name]
                if compare_pools:
                    keys.update({"pool_" + k: window["pool"][k] for k in
                                 ("size", "spare_ms", "full_ms", "page_min_ms", "released_ms")})
                    first = [row["first_ms"] for row in window["phases"]["recovery"].values()]
                    keys["recovered_2s"] = int(all(ms is not None and ms <= 2000 for ms in first))
                rows.extend(keys | phase_row(window, phase) for phase in PHASES)
            check_calibrations(windows)
    if any(line.strip() for line in stream):
        raise RuntimeError("unexpected evidence after last read profile")
    writer = csv.DictWriter(destination, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare-pools", action="store_true", help="require the 16 paired pool-size runs")
    export(sys.stdin, sys.stdout, compare_pools=parser.parse_args().compare_pools)
