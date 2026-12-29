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


def selective_counts(row, ok):
    clients = row["clients_ok"]
    if (not isinstance(clients, list) or len(clients) != 4
            or not all(count(n) and n <= 20 for n in clients) or sum(clients) != ok
            or not count(row["local_503"]) or row["local_503"] > row["vapor_503"]
            or not positive(row["queue_ms"]) or not 1000 <= row["queue_ms"] < 2000):
        raise RuntimeError("invalid selective admission evidence")


def mixed_reports(output, *, selective=False):
    prefix = "SELECTIVE_ADMISSION " if selective else "MIXED_LOAD "
    cases = (("witness", "selective"), ("receipts", "selective")) if selective else CASES
    reports = [json.loads(line[len(prefix):]) for line in output.splitlines() if line.startswith(prefix)]
    if len(reports) != len(cases):
        raise RuntimeError("unexpected number of load reports")
    times = {"offline_ms", "busy_ms", "reopen_ms"}
    totals = {"proxy_503", "vapor_503", "ready", "active_peak", "observations"}
    rates = {"http_per_s", "ok_per_s", "window_ms"}
    fields = times | totals | rates | {"registry", "mode", "ok", "refused", "writes", "probes"}
    if selective:
        fields |= {"clients_ok", "local_503", "queue_ms"}
    for row, case in zip(reports, cases):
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
        if selective:
            selective_counts(row, ok)
        window = row["window_ms"]
        if (max(row[k] for k in times) >= 1000 or window < 1600
                or row["ok"]["max"] >= 5000 or (rejected and row["refused"]["max"] >= 5000)
                or not math.isclose(row["http_per_s"], 80000 / window)
                or not math.isclose(row["ok_per_s"], ok * 1000 / window)):
            raise RuntimeError("inconsistent mixed load timing")
    return [prefix + json.dumps(row, sort_keys=True) for row in reports]
