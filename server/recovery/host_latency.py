"""Time fixed PostgreSQL round trips on warm connections. No SQL or destinations from the command line."""
import json
from time import monotonic_ns

from mixed_reports import positive, samples


def measure(action, *args):
    start = monotonic_ns()
    result = action(*args)
    return result, (monotonic_ns() - start) / 1_000_000


def percentiles(values):
    ordered = sorted(values)
    n = len(ordered)
    return dict(n=n, min=ordered[0], p50=ordered[(n - 1) // 2], p95=ordered[(95 * n - 1) // 100],
                p99=ordered[(99 * n - 1) // 100], max=ordered[-1])


def check_samples(row, n):
    if (not isinstance(row, dict) or not positive(row.get("p99"))
            or samples({k: v for k, v in row.items() if k != "p99"}) != n
            or not row["p95"] <= row["p99"] <= row["max"]
            or (n < 100 and row["p99"] != row["max"])
            or (n < 20 and row["p95"] != row["max"])):
        raise RuntimeError("invalid link samples")


def query(db):
    if db.execute("SELECT 1", prepare=False).fetchall() != [(1,)]:
        raise RuntimeError("unexpected probe result")


def queries(first, second):
    samples = [[], []]
    for i in range(110):
        for j in ((0, 1) if i % 2 == 0 else (1, 0)):
            _, ms = measure(query, (first, second)[j])
            if i >= 10:
                samples[j].append(ms)
    return tuple(map(percentiles, samples))


def observe(registry):
    """Run on a registry machine, in the same direction as a subscription connection."""
    import os
    from pathlib import Path

    import psycopg

    from archive import private

    if registry not in ("witness", "receipts") or any(key.startswith("PG") for key in os.environ):
        raise RuntimeError("unexpected probe configuration")
    root = private(Path.home() / ".sl54bn", directory=True)
    user = "sl54bn_" + registry
    options = dict(host="writer.sl54bn.test", port=5432, dbname="sl54bn_testing", user=user,
                   passfile=str(private(root / "pgpass")), sslrootcert=str(private(root / "ca.crt")),
                   sslmode="verify-full", sslcertmode="disable", gssencmode="disable", channel_binding="require",
                   connect_timeout=5, tcp_user_timeout=5000, autocommit=True,
                   options="-c default_transaction_read_only=on -c statement_timeout=2000")
    setup, warm = [], []
    for _ in range(5):
        db, duration = measure(lambda: psycopg.connect(**options))
        with db:
            if not db.pgconn.ssl_in_use or db.execute("""
                SELECT current_user, current_database(), current_setting('cluster_name'),
                       current_setting('transaction_read_only'), inet_client_addr() <> inet_server_addr()
            """).fetchall() != [(user, "sl54bn_testing", "sl54bn_writer", "on", True)]:
                raise RuntimeError("unexpected probe destination")
            setup.append(duration)
            for i in range(110):
                _, ms = measure(query, db)
                if i >= 10:
                    warm.append(ms)
    setup_ms, query_ms = percentiles(setup), percentiles(warm)
    check_samples(setup_ms, 5)
    check_samples(query_ms, 500)
    return dict(profile="observer", registry=registry, setup_ms=setup_ms, query_ms=query_ms)


def combine(output, destination):
    """Only publish two complete observer reports, never a partial or local run."""
    import csv

    from service_objectives import unique_fields

    lines = output.splitlines()
    if len(lines) != 2:
        raise RuntimeError("expected two registry observations")
    rows = []
    for line, registry in zip(lines, ("witness", "receipts")):
        data = json.loads(line, object_pairs_hook=unique_fields)
        if (not isinstance(data, dict) or set(data) != {"profile", "registry", "setup_ms", "query_ms"}
                or data["profile"] != "observer" or data["registry"] != registry):
            raise RuntimeError("unexpected observer report")
        for metric, n in (("setup_ms", 5), ("query_ms", 500)):
            check_samples(data[metric], n)
            rows.append(dict(profile="observer", registry=registry, metric=metric, **data[metric]))
    writer = csv.DictWriter(destination, fieldnames=("profile", "registry", "metric", "n", "min", "p50",
                                                     "p95", "p99", "max"), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main():
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--from-test-host", choices=("witness", "receipts"))
    options.add_argument("--combine", action="store_true", help="offline, read witness then receipts from stdin")
    args = parser.parse_args()
    try:
        if args.combine:
            return combine(sys.stdin.read(), sys.stdout)
        result = observe(args.from_test_host)
    except Exception:
        # Even connection errors can contain private endpoints and local paths.
        raise SystemExit("Incomplete test-host measurement. No samples exported.") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
