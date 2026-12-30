"""Check both environments using aggregate evidence. Only --railway calls the read-only CLI."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from retention import DAY, distinct, timestamp

ENVIRONMENTS = ("production", "sandbox")
DAILY_LIMIT = 25 * 3600
RETENTION_LIMIT = 30 * DAY
PROOF_FIELDS = ("observed", "copy", "vault_a_until", "vault_b_until", "history", "restore", "keys", "replay")


def fields(row, expected):
    if not isinstance(row, dict) or set(row) != set(expected):
        raise ValueError


def positive(value):
    if type(value) is not int or value <= 0:
        raise ValueError
    return value


def utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def freshness(row, now, issues):
    observed = timestamp(row["observed"], now)
    if now - observed >= DAY:
        issues.add("stale_inventory")
    return observed


def provider(row, now):
    """Report nominal coverage. Never infer successful recovery from a provider listing."""
    fields(row, ("observed", "schedules", "backups"))
    issues = set()
    observed = freshness(row, now, issues)
    schedules, backups = row["schedules"], row["backups"]
    if not isinstance(schedules, list) or not isinstance(backups, list):
        raise ValueError
    daily = 0
    for schedule in schedules:
        fields(schedule, ("kind", "retention"))
        if schedule["kind"] not in ("DAILY", "WEEKLY", "MONTHLY"):
            raise ValueError
        daily += schedule["kind"] == "DAILY"
        if schedule["retention"] is None:
            issues.add("unknown_retention")
        elif positive(schedule["retention"]) > RETENTION_LIMIT:
            issues.add("retention_exceeded")
    if not daily:
        issues.add("no_daily_schedule" if schedules else "no_schedule")

    active = []
    for backup in backups:
        fields(backup, ("created", "expires", "daily"))
        created = timestamp(backup["created"], observed)
        expires = backup["expires"]
        if type(backup["daily"]) is not bool or (backup["daily"] and not daily):
            raise ValueError
        if expires is None:
            issues.add("unknown_expiry")
            continue
        if positive(expires) <= created:
            raise ValueError
        if expires - created > RETENTION_LIMIT:
            issues.add("retention_exceeded")
        if expires <= now:
            issues.add("expired")
            continue
        active.append(backup)

    latest = max((b["created"] for b in active), default=None)
    last = max((b["expires"] for b in active), default=None)
    recent_daily = any(b["daily"] and now - b["created"] < DAILY_LIMIT for b in active)
    if daily and not recent_daily:
        issues.add("no_recent_daily_copy")
    if not active:
        issues.add("no_live_copy")
    else:
        if now - latest >= DAILY_LIMIT:
            issues.add("old_copy")
        # A routine rotation of one old copy must not look like losing the last one.
        if last - now <= (2 if recent_daily else 14) * DAY:
            issues.add("last_copy_expiring")
    return dict(observed=utc(observed), schedules=len(schedules), daily=daily,
                visible=len(backups), live=len(active), latest=utc(latest) if latest else None,
                age_seconds=now - latest if latest else None,
                next_expiry=utc(min(b["expires"] for b in active)) if active else None,
                last_expiry=utc(last) if last else None, remaining_seconds=last - now if last else None,
                issues=sorted(issues))


def independent(row, now):
    """One reviewed receipt for a common copy and two verified vaults, plus drill dates."""
    fields(row, PROOF_FIELDS)
    if all(value is None for value in row.values()):
        return {"issues": ["unverified"]}
    issues = set()
    observed = freshness(row, now, issues)
    copy = row["copy"]
    if copy is None:
        issues.add("missing_copy")
    elif now - timestamp(copy, observed) >= DAILY_LIMIT:
        issues.add("old_copy")
    for vault in ("vault_a", "vault_b"):
        until = row[vault + "_until"]
        if until is None:
            issues.add("unverified_" + vault)
        elif copy is None or positive(until) <= copy:
            raise ValueError
        elif until - copy > RETENTION_LIMIT:
            issues.add("retention_exceeded")
        elif until <= now:
            issues.add("expired_" + vault)
        elif until - now <= DAILY_LIMIT:
            issues.add("expiring_" + vault)
    for check in ("history", "keys", "restore", "replay"):
        if row[check] is None:
            issues.add("unverified_" + check)
        elif now - timestamp(row[check], observed) >= (7200 if check == "history" else 30 * DAY):
            issues.add("stale_" + check)
        elif check == "history" and copy is not None and row[check] < copy:
            issues.add("history_before_copy")
    return dict(observed=utc(observed), issues=sorted(issues))


def inspect(data, environment, check, now):
    if data is None:
        return {"issues": ["unverified"]}
    try:
        fields(data, ENVIRONMENTS)
        row = data[environment]
        if row is None:
            return {"issues": ["unavailable"]}
        return check(row, now)
    except (ValueError, TypeError, KeyError, OverflowError, OSError):
        return {"issues": ["invalid"]}


def report(inventory, evidence, now):
    environments = {}
    for env in ENVIRONMENTS:
        hosted = inspect(inventory, env, provider, now)
        external = inspect(evidence, env, independent, now)
        environments[env] = dict(provider=hosted, independent=external,
                                 ok=not (hosted["issues"] or external["issues"]))
    return dict(checked=utc(now), environments=environments,
                ok=all(row["ok"] for row in environments.values()))


def read(path):
    if path is None:
        return None
    try:
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) <= 65536:
            data = json.loads(raw, object_pairs_hook=distinct)
            fields(data, ENVIRONMENTS)
            return data
    except (OSError, ValueError, RecursionError):
        pass
    return {}  # Invalid input. Never echo file contents, paths or exceptions.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--inventory", type=Path, help="offline provider snapshot")
    source.add_argument("--railway", action="store_true", help="read SmartShoppingList volume metadata")
    source.add_argument("--template", action="store_true", help="print a blank independent evidence file")
    parser.add_argument("--evidence", type=Path, help="private verified recovery dates for both environments")
    args = parser.parse_args()
    if args.template:
        if args.evidence:
            parser.error("--template does not read evidence")
        print(json.dumps({env: dict.fromkeys(PROOF_FIELDS) for env in ENVIRONMENTS}, indent=2))
        return 0
    if args.railway:
        from railway_inventory import collect
        inventory = collect(ENVIRONMENTS)
    else:
        inventory = read(args.inventory)
    result = report(inventory, read(args.evidence), int(time.time()))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
