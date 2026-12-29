"""Whitelist aggregate measurements. Keep this gate usable without the lab dependencies."""
import json
import math


CASES = tuple((registry, mode) for registry in ("witness", "receipts") for mode in ("request", "periodic"))


def positive(value):
    return type(value) in (float, int) and 0 < value < math.inf


def count(value):
    return type(value) is int and value >= 0


def samples(row):
    if (not isinstance(row, dict) or set(row) != {"n", "min", "p50", "p95", "max"}
            or not count(row["n"]) or not row["n"]
            or not all(positive(row[k]) for k in ("min", "p50", "p95", "max"))
            or not row["min"] <= row["p50"] <= row["p95"] <= row["max"]):
        raise RuntimeError("invalid mixed distribution")
    return row["n"]


def mixed_reports(output):
    prefix = "MIXED_LOAD "
    reports = [json.loads(line[len(prefix):]) for line in output.splitlines() if line.startswith(prefix)]
    if len(reports) != len(CASES):
        raise RuntimeError("expected four mixed load reports")
    times = {"offline_ms", "busy_ms", "reopen_ms"}
    totals = {"proxy_503", "vapor_503", "ready", "active_peak", "observations"}
    rates = {"http_per_s", "ok_per_s", "window_ms"}
    fields = times | totals | rates | {"registry", "mode", "ok", "refused", "writes", "probes"}
    for row, case in zip(reports, CASES):
        if (not isinstance(row, dict) or set(row) != fields or (row["registry"], row["mode"]) != case
                or not all(count(row[k]) for k in totals)
                or not all(positive(row[k]) for k in rates | times)):
            raise RuntimeError("invalid mixed load report")
        ok = samples(row["ok"])
        rejected = samples(row["refused"]) if row["refused"] is not None else 0
        if (ok + rejected != 80 or row["proxy_503"] + row["vapor_503"] != rejected
                or samples(row["writes"]) != 20 or not 1 <= row["ready"] <= samples(row["probes"])
                or row["observations"] < 20 or row["active_peak"] > 2
                or (row["mode"] == "request" and row["ready"] < 80 - row["proxy_503"])):
            raise RuntimeError("inconsistent mixed load counts")
        window = row["window_ms"]
        if (max(row[k] for k in times) >= 1000 or window < 1600
                or row["ok"]["max"] >= 5000 or (rejected and row["refused"]["max"] >= 5000)
                or not math.isclose(row["http_per_s"], 80000 / window)
                or not math.isclose(row["ok_per_s"], ok * 1000 / window)):
            raise RuntimeError("inconsistent mixed load timing")
    return [prefix + json.dumps(row, sort_keys=True) for row in reports]
