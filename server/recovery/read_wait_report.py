"""Publish paired per-phase read and pool observations only after validating the full comparison."""
import csv
import json

import adverse_report
import burst_report
from cancel_pressure import read_run
from group_load import PROFILES as GROUP_PROFILES
import read_concentration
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


def group_profiles(leg):
    # Compare adjacent patterns at a fixed delay. Reverse each pair and pool
    # order on the second pass of each rearm schedule.
    result = []
    for size in ((4, 2) if leg % 2 else (2, 4)):
        order = GROUP_PROFILES if (size == 4) == (leg <= 2) else GROUP_PROFILES[::-1]
        result.extend((10, size, profile) for profile in order)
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
    if "groups" in observed:
        groups = observed["groups"]
        result.update(group_profile=groups["profile"], cycles=groups["cycles"],
                      offered_per_group=groups["offered"][0], min_group_ok=min(groups["ok"]),
                      max_group_ok=max(groups["ok"]), writer_group_offered=groups["same"],
                      writer_group_ok=groups["same_ok"])
        result.update({"pg_" + key: value for key, value in sorted(observed["locks"].items())})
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


def export(source, destination, *, compare_pools=False, compare_groups=False, concentration=None, bursts=None, adverse=None):
    if concentration not in (None, "phases", "summary"):
        raise ValueError("unknown concentration output")
    if any(kind not in (None, "phases", "arrivals", "summary") for kind in (bursts, adverse)):
        raise ValueError("unknown burst output")
    if sum(map(bool, (compare_pools, compare_groups, concentration, bursts, adverse))) > 1:
        raise ValueError("choose one paired experiment")
    experiment = adverse_report if adverse else burst_report
    burst_output = adverse or bursts
    stream = iter(source)
    rows = []
    legs = read_concentration.LEGS if concentration or burst_output else range(1, len(CROSS_ORDER) + 1)
    for leg in legs:
        if burst_output:
            cases = experiment.profiles(leg)
        elif concentration:
            cases = [(*run, None) for run in read_concentration.profiles(leg)]
        elif compare_groups:
            cases = [(*run, None) for run in group_profiles(leg)]
        else:
            cases = [(ms, n, None, None) for ms, n in profiles(leg, compare_pools)]
        for position, (delay, size, profile, order) in enumerate(cases, 1):
            output = read_run(stream, prepared=False, pool_size=size)
            windows = []
            for line in reports(output, sustained=True, fast=CROSS_ORDER[leg - 1], leg=leg, link_ms=delay,
                                generator="reserved", read_wait=True, pool_size=size, group_profile=profile, burst=order):
                window = json.loads(line.split(" ", 1)[1])
                info = summary(window)
                windows.append(info)
                keys = dict(leg=leg, position=position, generator="reserved")
                for name in ("registry", "mode", "schedule", "rtt_ms", "seconds_per_phase", "link_p95_ms",
                             "writes_n", "writes_p95_ms", "checks", "closed_end", "recovery_all_ms"):
                    keys[name] = info[name]
                if size is not None:
                    keys.update({"pool_" + k: window["pool"][k] for k in
                                 ("size", "spare_ms", "full_ms", "page_min_ms", "released_ms")})
                    first = [row["first_ms"] for row in window["phases"]["recovery"].values()]
                    keys["recovered_2s"] = int(all(ms is not None and ms <= 2000 for ms in first))
                if burst_output:
                    keys["burst_order"] = order
                if burst_output == "arrivals":
                    rows.extend(keys | r for r in burst_report.arrival_rows(window))
                else:
                    rows.extend(keys | phase_row(window, phase) for phase in PHASES)
            check_calibrations(windows)
    if any(line.strip() for line in stream):
        raise RuntimeError("unexpected evidence after last read profile")
    if concentration == "summary":
        rows = read_concentration.summarize(rows)
    if burst_output == "summary":
        rows = experiment.summarize(rows)
    writer = csv.DictWriter(destination, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--adverse", choices=("phases", "arrivals", "summary"),
                         help="validate 68 edge-placement runs and report phase, arrival or onset data")
    options.add_argument("--bursts", choices=("phases", "arrivals", "summary"),
                         help="validate 36 ordered burst runs and report phase, arrival or recovery data")
    options.add_argument("--concentration", choices=("phases", "summary"),
                         help="validate all 40 concentration runs and report phase or threshold data")
    options.add_argument("--compare-groups", action="store_true", help="require the 16 paired group runs at 10 ms")
    options.add_argument("--compare-pools", action="store_true", help="require the 16 paired pool-size runs")
    export(sys.stdin, sys.stdout, **vars(parser.parse_args()))
