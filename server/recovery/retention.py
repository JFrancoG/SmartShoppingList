"""Offline gate for aggregate retention evidence. Never contacts a provider."""
import argparse
import calendar
from datetime import datetime, timezone
import json
from pathlib import Path
import time

DAY = 86400
# The scope is fixed by the reviewer, never by the inventory being checked.
SURFACES = (
    "application", "http", "build", "deploy", "dns", "network", "database", "edge",
    "monitoring", "backups", "versions", "replicas", "wal", "deletion_history", "support",
)


def deadline(surface, start, limit):
    if surface != "support":
        return start + limit * DAY
    closed = datetime.fromtimestamp(start, timezone.utc)
    years, month = divmod(closed.month - 1 + limit, 12)
    year = closed.year + years
    day = min(closed.day, calendar.monthrange(year, month + 1)[1])
    return int(closed.replace(year=year, month=month + 1, day=day).timestamp())


def distinct(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def timestamp(value, now):
    if type(value) is not int or not 0 < value <= now:
        raise ValueError
    return value


def inspect(surface, row, now):
    if set(row) != {"observed", "complete", "limit", "count", "oldest", "marker", "removed"}:
        raise ValueError
    if row["observed"] is None and row["complete"] is False:
        return "unknown"
    observed = timestamp(row["observed"], now)
    if type(row["complete"]) is not bool or type(row["count"]) is not int or row["count"] < 0:
        raise ValueError
    if row["count"] == 0 and row["oldest"] is not None:
        raise ValueError
    limit = row["limit"]
    if limit is not None and (type(limit) is not int or limit <= 0):
        raise ValueError
    if now - observed >= DAY:
        return "stale"
    cap = 12 if surface == "support" else 30
    if limit is not None and limit > cap:
        return "policy"
    if row["count"]:
        expiry = deadline(surface, timestamp(row["oldest"], observed), limit or cap)
        if expiry <= observed:
            return "overdue"
        if expiry <= now:
            return "stale"
    if not row["complete"] or limit is None or row["marker"] is None or row["removed"] is None:
        return "unknown"
    marker = timestamp(row["marker"], observed)
    removed = timestamp(row["removed"], observed)
    if removed <= marker:
        raise ValueError
    if removed > deadline(surface, marker, limit):
        return "late"
    return "stale" if observed - removed >= 30 * DAY else "ok"


def evaluate(path, environment, now):
    try:
        # Never echo an input value, file path or exception.
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError
        data = json.loads(raw, object_pairs_hook=distinct)
        if set(data) != {"environment", "surfaces"} or data["environment"] != environment:
            raise ValueError
        rows = data["surfaces"]
        if not isinstance(rows, dict) or set(rows) - set(SURFACES):
            raise ValueError
        return {key: inspect(key, rows[key], now) if key in rows else "unknown" for key in SURFACES}
    except (OSError, TypeError, ValueError, OverflowError, RecursionError):
        return {key: "invalid" for key in SURFACES}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("environment", choices=("lab", "sandbox", "production"))
    parser.add_argument("inventory", type=Path, nargs="?")
    parser.add_argument("--template", action="store_true")
    args = parser.parse_args()
    if args.template and args.inventory is None:
        blank = dict(observed=None, complete=False, limit=None, count=None, oldest=None, marker=None, removed=None)
        print(json.dumps({"environment": args.environment, "surfaces": {s: blank for s in SURFACES}}, indent=2))
        raise SystemExit(0)
    if args.template or args.inventory is None:
        parser.error("choose either an inventory or --template")
    report = evaluate(args.inventory, args.environment, int(time.time()))
    print(json.dumps(report, sort_keys=True))
    raise SystemExit(0 if set(report.values()) == {"ok"} else 1)
