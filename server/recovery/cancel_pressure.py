"""Reconcile both latency profiles for accepted calls or separate, actionable cancellations."""
import csv
import json

from ci_rehearsals import EVIDENCE
from mixed_reports import mixed_reports
from rearm_comparison import check_calibrations, summary
from service_objectives import CONTROL_PREFIX, CROSS_ORDER, PROFILES, prepared_controls, reports


def sustained(output, link_ms, leg):
    if any(line.startswith(CONTROL_PREFIX) for line in output.splitlines()):
        raise RuntimeError("unexpected prepared control in sustained window")
    if type(leg) is not int or not 1 <= leg <= len(CROSS_ORDER):
        raise RuntimeError("unexpected sustained leg")
    fast = CROSS_ORDER[leg - 1]
    result = []
    for line in reports(output, sustained=True, fast=fast, leg=leg, link_ms=link_ms):
        data = json.loads(line.split(" ", 1)[1])
        row = dict(leg=leg, order="periodic-fast" if leg <= 2 else "fast-periodic", **summary(data))
        stress = data["phases"]["stress"]["cancel"]
        recovery = data["phases"]["recovery"]["cancel"]
        proxy = sum(n for k, n in stress["reasons"].items() if k.startswith("proxy."))
        # A missed arrival did not reach the proxy. Use unrounded values to
        # classify the two-second recovery boundary, including missing successes.
        sent = stress["offered"] - stress["missed"]
        late = sorted(op for op, stats in data["phases"]["recovery"].items()
                      if stats["first_ms"] is not None and stats["first_ms"] > 2000)
        row.update(stress_cancel_sent=sent, stress_cancel_forwarded=sent - proxy,
                   stress_cancel_proxy=proxy, stress_cancel_vapor=stress["refused"] - proxy,
                   stress_cancel_p95_ms=stress["p95"], stress_cancel_p99_ms=stress["p99"],
                   recovery_cancel_ok=recovery["ok"], recovery_cancel_offered=recovery["offered"],
                   recovery_cancel_missed=recovery["missed"], recovery_cancel_refused=recovery["refused"],
                   recovery_late="|".join(late), recovery_cancel_first_ms=recovery["first_ms"],
                   recovery_cancel_within_2s=int(recovery["first_ms"] is not None and recovery["first_ms"] <= 2000))
        result.append(row)
    check_calibrations(result)
    return result


def read_run(stream, *, prepared, pool_size=None):
    # The last marker occurs once per registry. Verify both sequences in full.
    headers = ["SELECTIVE_ADMISSION"] * 2 + ["FAIR_ADMISSION"] * 2
    if prepared:
        headers += ["SERVICE_LOAD"] * 4 + ["FAST_LOAD"] * 4 + [CONTROL_PREFIX.strip()] * 8
    block = []
    for expected in headers:
        line = next(stream, "")
        if not line.startswith(expected + " "):
            raise RuntimeError("missing admission report or unexpected run order")
        block.append(line)
    if not prepared:
        block.extend(next(stream, "") for _ in range(4))
    for marker in EVIDENCE["selective-admission"]:
        if next(stream, "").rstrip("\r\n") != marker:
            raise RuntimeError("missing or reordered admission checks")
    output = "".join(block)
    mixed_reports(output, selective=True, pool_size=pool_size)
    mixed_reports(output, fair=True, pool_size=pool_size)
    return output


def export(source, destination, *, prepared=False):
    """Validate all runs before emitting even the header."""
    stream = iter(source)
    rows = []
    for delay in PROFILES:
        if prepared:
            output = read_run(stream, prepared=True)
            samples = []
            for fast in (False, True):
                for line in reports(output, fast=fast, link_ms=delay):
                    samples.append(summary(json.loads(line.split(" ", 1)[1])))
            check_calibrations(samples)
            rows.extend(prepared_controls(output, delay))
        else:
            for leg in range(1, len(CROSS_ORDER) + 1):
                rows.extend(sustained(read_run(stream, prepared=False), delay, leg))
    if any(line.strip() for line in stream):
        raise RuntimeError("extra evidence after final profile")
    writer = csv.DictWriter(destination, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", action="store_true", help="read two short runs with --prepared-cancel")
    export(sys.stdin, sys.stdout, prepared=parser.parse_args().prepared)
