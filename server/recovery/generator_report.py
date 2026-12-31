"""Reconcile paired shared and reserved load generators before publishing aggregates."""
import csv
import json

from cancel_pressure import read_run
from rearm_comparison import check_calibrations, summary
from service_objectives import CROSS_ORDER, PHASES, PROFILES, TARGETS, reports

# Balance which generator goes first, including within each rearm schedule.
PAIRS = (("reserved", "shared"), ("shared", "reserved"), ("shared", "reserved"), ("reserved", "shared"))


def operation_rows(data):
    for phase in PHASES:
        for op in TARGETS:
            row = data["phases"][phase][op]
            proxy = sum(n for k, n in row["reasons"].items() if k.startswith("proxy."))
            sent = row["offered"] - row["missed"]
            first = row["first_ms"]
            result = dict(phase=phase, operation=op, offered=row["offered"], missed=row["missed"],
                          sent=sent, ok=row["ok"], refused=row["refused"], proxy_503=proxy,
                          vapor_503=row["refused"] - proxy,
                          reasons="|".join(f"{k}={n}" for k, n in sorted(row["reasons"].items())),
                          target=row["target"], first_ms=first,
                          within_2s=int(first is not None and first <= 2000) if phase == "recovery" else None)
            for p in ("p50", "p95", "p99"):
                result[f"validated_{p}_ms"] = row[p]
            client = row["client"]
            for p in ("p95", "max"):
                result[f"expired_{p}_ms"] = client["expired"][p] if client["expired"] else None
            for kind in ("ok", "refused"):
                for interval in ("queue", "wait", "http", "total"):
                    for p in ("p50", "p95", "p99", "max"):
                        result[f"{kind}_{interval}_{p}_ms"] = client[kind][interval][p] if client[kind] else None
            yield result


def window_row(data, rows):
    result = summary(data)
    for k in ("offered", "sent", "missed", "ok", "proxy_503", "vapor_503"):
        result[k] = sum(row[k] for row in rows)
    for row in rows:
        op = row["operation"]
        if row["phase"] == "stress":
            result[f"stress_{op}_missed"] = row["missed"]
            if op == "cancel":
                for k in ("sent", "proxy_503", "vapor_503", "ok_wait_p95_ms", "ok_http_p95_ms"):
                    result["stress_cancel_" + k] = row[k]
        if row["phase"] == "recovery" and op in ("session", "cancel"):
            for k in ("first_ms", "within_2s"):
                result[f"recovery_{op}_{k}"] = row[k]
    result["recovery_late"] = "|".join(sorted(row["operation"] for row in rows
                                              if row["phase"] == "recovery" and row["first_ms"] is not None
                                              and not row["within_2s"]))
    return result


def export(source, destination, *, link_ms, operations=False):
    stream = iter(source)
    result = []
    for leg, pair in enumerate(PAIRS, 1):
        for position, generator in enumerate(pair, 1):
            output = read_run(stream, prepared=False)
            windows = []
            for line in reports(output, sustained=True, fast=CROSS_ORDER[leg - 1], leg=leg,
                                link_ms=link_ms, generator=generator):
                data = json.loads(line.split(" ", 1)[1])
                keys = dict(leg=leg, position=position, generator=generator)
                rows = list(operation_rows(data))
                window = keys | window_row(data, rows)
                windows.append(window)
                if operations:
                    keys.update({k: window[k] for k in ("registry", "mode", "schedule", "rtt_ms")})
                    result.extend(keys | row for row in rows)
                else:
                    result.append(window)
            check_calibrations(windows)
    if any(line.strip() for line in stream):
        raise RuntimeError("extra evidence after final generator pair")
    writer = csv.DictWriter(destination, fieldnames=result[0], lineterminator="\n")
    writer.writeheader()
    for row in result:
        writer.writerow({k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--link-ms", type=int, required=True, choices=PROFILES)
    parser.add_argument("--operations", action="store_true", help="one row per operation and phase")
    args = parser.parse_args()
    export(sys.stdin, sys.stdout, link_ms=args.link_ms, operations=args.operations)
