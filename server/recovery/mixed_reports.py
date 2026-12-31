"""Whitelist aggregate measurements. Keep this gate usable without the lab dependencies."""
import json
import math

from admission_diagnostics import CAPACITY, CLOSURES, DECISIONS, PROBES, SERVER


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


def counters(values, allowed):
    if (not isinstance(values, dict) or not values.keys() <= allowed
            or not all(type(n) is int and n > 0 for n in values.values())):
        raise RuntimeError("invalid diagnostic counters")
    return sum(values.values())


def server_labels():
    operations = ("session", "status", "cancel")
    server_keys = {f"{op}.{cause}.unmarked" for op in operations for cause in SERVER - CAPACITY}
    server_keys.update(f"{op}.unknown.invalid" for op in operations)
    for op, reasons in (("session", ("session",)), ("status", ("queue", "timeout")), ("cancel", ("queue", "occupied"))):
        for decision in ("local", "closed", "expired", "mismatch"):
            server_keys.update(f"{op}.{reason}.{decision}" for reason in reasons)
    return server_keys


def check_withdrawals(data):
    withdrawals = data["withdrawals"]
    for reason in PROBES:
        if withdrawals.get("probe_" + reason, 0) > data["probes"].get(reason, 0):
            raise RuntimeError("missing failed probe for withdrawal")
    for reason in SERVER:
        emitted = sum(n for key, n in data["server"].items()
                      if key.split(".")[1] == reason and key.split(".")[2] in {"invalid", "unmarked"})
        if withdrawals.get("server_" + reason, 0) > emitted:
            raise RuntimeError("missing server refusal for withdrawal")


def diagnostics(row):
    data = row["diagnostics"]
    fields = {"proxy", "server", "decisions", "probes", "withdrawals", "closed_end", "closed_ms", "longest_ms"}
    if not isinstance(data, dict) or set(data) != fields:
        raise RuntimeError("missing or unexpected admission diagnostics")
    session, first, second, cancel = row["clients_ok"]
    missing = {"session": 20 - session, "status": 40 - first - second, "cancel": 20 - cancel}
    withdrawals = data["withdrawals"]
    episodes = counters(withdrawals, CLOSURES)
    closed, longest = data["closed_ms"], data["longest_ms"]
    if episodes:
        valid = (positive(closed) and positive(longest) and longest <= closed <= row["window_ms"]
                 and closed <= episodes * longest + 1e-6)
    else:
        valid = count(closed) and count(longest) and closed == longest == 0 and not data["closed_end"]
    if type(data["closed_end"]) is not bool or not valid:
        raise RuntimeError("invalid withdrawal duration")
    if (counters(data["probes"], PROBES) != row["probes"]["n"] - row["ready"]
            or counters(data["decisions"], DECISIONS) != row["vapor_503"]
            or data["decisions"].get("local", 0) != row["local_503"]):
        raise RuntimeError("inconsistent diagnostic decisions")
    proxy_keys = {f"{op}.{cause}" for op in missing for cause in withdrawals}
    if row["mode"] == "fair":
        proxy_keys.update({"status.full", "status.timeout", "cancel.timeout"})
        if episodes:
            proxy_keys.update({"status.withdrawn", "cancel.withdrawn"})
    server_keys = server_labels()
    if (counters(data["proxy"], proxy_keys) != row["proxy_503"]
            or counters(data["server"], server_keys) != row["vapor_503"]):
        raise RuntimeError("inconsistent diagnostic refusals")
    if episodes > row["probes"]["n"] + row["vapor_503"] - row["local_503"] + 1:
        raise RuntimeError("impossible number of withdrawals")
    for decision in DECISIONS:
        total = sum(n for key, n in data["server"].items() if key.endswith("." + decision))
        if total != data["decisions"].get(decision, 0) or (decision == "closed" and total and not episodes):
            raise RuntimeError("wrong disposition for server refusal")
    for op, expected in missing.items():
        total = sum(n for layer in ("proxy", "server") for key, n in data[layer].items() if key.startswith(op + "."))
        if total != expected:
            raise RuntimeError("wrong refusal count for operation")
    check_withdrawals(data)


def selective_counts(row, ok):
    clients = row["clients_ok"]
    if (not isinstance(clients, list) or len(clients) != 4
            or not all(count(n) and n <= 20 for n in clients) or sum(clients) != ok
            or not count(row["local_503"]) or row["local_503"] > row["vapor_503"]):
        raise RuntimeError("invalid selective admission evidence")


def fair_counts(row):
    # Mixed bursts have two status reads and only one cancellation. The session bypasses the queue.
    lanes = {"status", "cancel"}
    waited = counters(row["waited"], lanes)
    resumed = counters(row["resumed"], lanes)
    peak, delay = row["peak"], row["max_wait_ms"]
    if (row["local_503"] or not count(peak) or peak > len(row["waited"]) or bool(peak) != bool(waited)
            or (resumed and not (positive(delay) and delay < 1000))
            or (not resumed and not (count(delay) and delay == 0))
            or not positive(row["expiry_ms"]) or not 1000 <= row["expiry_ms"] < 2000
            or not positive(row["cycle_ms"]) or row["cycle_ms"] >= 5000
            or not positive(row["submission_wait_ms"]) or row["submission_wait_ms"] >= 1000):
        raise RuntimeError("invalid bounded queue measurements")
    proxy = row["diagnostics"]["proxy"]
    for lane, size in (("status", 40), ("cancel", 20)):
        abandoned = sum(proxy.get(f"{lane}.{cause}", 0) for cause in ("timeout", "withdrawn"))
        queued = row["waited"].get(lane, 0)
        if (queued != row["resumed"].get(lane, 0) + abandoned
                or queued + sum(n for k, n in proxy.items() if k.startswith(lane + ".")) - abandoned > size):
            raise RuntimeError("unaccounted waiting operation")


def mixed_reports(output, *, selective=False, fair=False, pool_size=None):
    if selective and fair:
        raise ValueError("choose a single admission policy")
    prefix, cases = "MIXED_LOAD ", CASES
    if selective or fair:
        prefix, mode = ("FAIR_ADMISSION ", "fair") if fair else ("SELECTIVE_ADMISSION ", "selective")
        cases = (("witness", mode), ("receipts", mode))
    reports = [json.loads(line[len(prefix):]) for line in output.splitlines() if line.startswith(prefix)]
    if len(reports) != len(cases):
        raise RuntimeError("unexpected number of load reports")
    times = set() if fair else {"offline_ms", "busy_ms", "reopen_ms"}
    totals = {"proxy_503", "vapor_503", "ready", "active_peak", "observations"}
    rates = {"http_per_s", "ok_per_s", "window_ms"}
    fields = times | totals | rates | {"registry", "mode", "ok", "refused", "writes", "probes"}
    if selective or fair:
        fields |= {"clients_ok", "local_503", "diagnostics"}
        fields |= {"peak", "waited", "resumed", "max_wait_ms", "expiry_ms", "cycle_ms",
                   "submission_wait_ms"} if fair else {"queue_ms"}
    if pool_size is not None:
        if not (selective or fair) or type(pool_size) is not int or pool_size not in (2, 4):
            raise ValueError("invalid admission pool size")
        fields.add("pool_size")
    for row, case in zip(reports, cases):
        if (not isinstance(row, dict) or set(row) != fields or (row["registry"], row["mode"]) != case
                or (pool_size is not None and (type(row["pool_size"]) is not int or row["pool_size"] != pool_size))
                or not all(count(row[k]) for k in totals)
                or not all(positive(row[k]) for k in rates | times)):
            raise RuntimeError("invalid mixed load report")
        ok = samples(row["ok"])
        rejected = samples(row["refused"]) if row["refused"] is not None else 0
        if (ok + rejected != 80 or row["proxy_503"] + row["vapor_503"] != rejected
                or samples(row["writes"]) != 20 or not 1 <= row["ready"] <= samples(row["probes"])
                or row["observations"] < 20 or row["active_peak"] > (pool_size or 2)
                or (row["mode"] == "request" and row["ready"] < 80 - row["proxy_503"])):
            raise RuntimeError("inconsistent mixed load counts")
        if selective or fair:
            selective_counts(row, ok)
            diagnostics(row)
            if fair:
                fair_counts(row)
            elif not positive(row["queue_ms"]) or not 1000 <= row["queue_ms"] < 2000:
                raise RuntimeError("invalid selective admission expiry")
        window = row["window_ms"]
        if (any(row[k] >= 1000 for k in times) or window < 1600
                or row["ok"]["max"] >= 5000 or (rejected and row["refused"]["max"] >= 5000)
                or not math.isclose(row["http_per_s"], 80000 / window)
                or not math.isclose(row["ok_per_s"], ok * 1000 / window)):
            raise RuntimeError("inconsistent mixed load timing")
    return [prefix + json.dumps(row, sort_keys=True) for row in reports]
