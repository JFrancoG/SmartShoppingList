"""Measure short PostgreSQL bursts, then model every interval of a 14-day archive."""
import argparse
from decimal import Decimal
import json
import re
import sys

from archive import DAY, LIFETIME, require
from hosting_costs import DEPOSITS, GB_PER_DEPOSIT, OBJECT_GB_MONTH, money
from pitr_archive import SIZE
from wal_coverage import INTERVAL

GB = 10**9
DAYS = LIFETIME // DAY
SLOTS = LIFETIME // INTERVAL
PER_DAY = DAY // INTERVAL
# MiB of synthetic logical messages per accelerated probe, not user traffic.
PROFILES = {"low": (0,) * 6, "mixed": (4,) * 5 + (20,), "high": (20,) * 6}
MAX_SAMPLE = 64
MAX_WINDOW = SLOTS * 4
PER_LOG = 2**32 // SIZE
NAME = re.compile(r"00000001([0-9A-F]{8})([0-9A-F]{8})")


def number(name):
    match = NAME.fullmatch(name)
    require(match and int(match[2], 16) < PER_LOG, "invalid capacity segment")
    return int(match[1], 16) * PER_LOG + int(match[2], 16)


def filename(n):
    require(0 < n < 2**32 * PER_LOG, "segment outside timeline")
    log, segment = divmod(n, PER_LOG)
    return f"00000001{log:08X}{segment:08X}"


def span(first, last, limit=MAX_SAMPLE):
    start, end = number(first), number(last)
    require(0 < start <= end and end - start < limit <= MAX_WINDOW, "invalid capacity range")
    return (filename(n) for n in range(start, end + 1))


def measure(db, previous):
    """Use actual segment boundaries. The last, partly filled file also costs a full upload."""
    from pitr import switch

    samples = {}
    for profile, loads in PROFILES.items():
        rows = []
        for mib in loads:
            start = db.execute("SELECT pg_current_wal_insert_lsn()").fetchone()[0]
            with db.transaction():
                db.execute("SELECT pg_logical_emit_message(true, 'capacity', 'tick')")
                if mib:
                    db.execute("""
                        SELECT pg_logical_emit_message(true, 'capacity', repeat('w', 1048576))
                        FROM generate_series(1, %s)
                    """, (mib,)).fetchall()
            size = db.execute("SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), %s)::bigint",
                              (start,)).fetchone()[0]
            end = switch(db)
            rows.append([size, number(end) - number(previous)])
            previous = end
        samples[profile] = rows
    return samples


def inventory(db, repo, names, samples):
    """Only count measured sealed files. A .backup is distinct from a WAL segment."""
    first = names[0]
    sizes = []
    histories = []
    for vault in ("vault_a", "vault_b"):
        folder = repo.root / vault
        history, = folder.glob(first + ".*.backup")
        histories.append(history.name)
        sizes.append(dict(base_bytes=(folder / "base").stat().st_size,
                          history_bytes=history.stat().st_size,
                          segment_bytes=(folder / first).stat().st_size))
        require(all((folder / name).stat().st_size == SIZE + 28 for name in names),
                "unexpected sealed segment size")
    require(sizes[0] == sizes[1], "different vault sizes")
    require(histories[0] == histories[1], "different backup histories")
    for name in ("base", histories[0]):
        require(repo.read("vault_a", name) == repo.read("vault_b", name), "different physical backups")
    data = dict(**sizes[0], first=first, last=names[-1], samples=samples)
    # PostgreSQL supplies an independent ordered inventory even beyond the first 4 GiB.
    # Ask for the byte just inside each file: the exact boundary names the previous file.
    for row in report(data)["projected"].values():
        actual = db.execute("""
            SELECT pg_walfile_name('0/0'::pg_lsn + (n::numeric * %s + 1))
            FROM generate_series(%s::bigint, %s::bigint) AS n ORDER BY n
        """, (SIZE, number(first), number(row["last"])))
        verify_window(first, row["last"], (entry[0] for entry in actual))
    return data


def check_measurements(data):
    require(set(data) == {"first", "last", "base_bytes", "history_bytes", "segment_bytes", "samples"}
            and all(type(data[k]) is int and data[k] > 28 for k in ("base_bytes", "history_bytes", "segment_bytes"))
            and data["segment_bytes"] == SIZE + 28 and set(data["samples"]) == set(PROFILES),
            "invalid capacity measurements")
    count = 0
    for profile, loads in PROFILES.items():
        rows = data["samples"][profile]
        require(len(rows) == len(loads), "incomplete profile")
        for (size, files), mib in zip(rows, loads):
            require(type(size) is int and type(files) is int and size > mib * 1024**2
                    and 1 <= files <= 3 and (files - 1) * SIZE < size <= files * SIZE,
                    "invalid measured burst")
            count += files
    # Extra segments cover the physical backup, early timestamp and final transaction.
    require(number(data["first"]) > 0, "missing initial segment")
    length = number(data["last"]) - number(data["first"]) + 1
    require(16 < length <= MAX_SAMPLE and 3 <= length - count <= 6, "inconsistent sample length")


def project(data, profile, quota, rate, base_bytes):
    rows = data["samples"][profile]
    used = segments = 0
    warning = full = None
    for slot in range(SLOTS):
        # Budget a daily base, its history and one extra WAL file for the backup switch.
        daily = slot % PER_DAY == 0
        if daily:
            used += base_bytes + data["history_bytes"]
        files = rows[slot % len(rows)][1] + int(daily)
        segments += files
        used += files * data["segment_bytes"]
        if warning is None and 5 * used >= 4 * quota:
            warning = slot + 1
        if full is None and used >= quota:
            full = slot + 1
    # Allow the next backup to arrive before the oldest generation is retired.
    peak = used + base_bytes + data["history_bytes"] + data["segment_bytes"]
    wal = segments * data["segment_bytes"]
    return dict(segments=segments, sealed_wal_bytes=wal, bytes_per_vault=used, margin_bytes=quota - used,
                wal_monthly_eur_net=str(money(rate * wal * DEPOSITS / GB)),
                rollover_bytes=peak, gb_with_reserve=(5 * peak + 4 * GB - 1) // (4 * GB),
                warning_slot=warning, full_slot=full,
                monthly_eur_net=str(money(rate * used * DEPOSITS / GB)))


def verify_window(first, last, entries):
    """Reject a gap, duplicate or wrong log boundary without building an expected list."""
    actual = iter(entries)
    for expected in span(first, last, MAX_WINDOW):
        require(next(actual, None) == expected, "incomplete window")
    require(next(actual, None) is None, "unexpected tail")


def report(data, quota_gb=GB_PER_DEPOSIT, rate=OBJECT_GB_MONTH, base_bytes=None):
    check_measurements(data)
    require(type(quota_gb) is int and quota_gb > 0 and rate.is_finite() and rate >= 0, "invalid budget")
    require(LIFETIME == 14 * DAY and INTERVAL == 240 and DEPOSITS == 2, "unexpected retention settings")
    if base_bytes is None:
        base_bytes = data["base_bytes"]
    require(type(base_bytes) is int and base_bytes > 28, "invalid base size")
    profiles = {}
    for profile in PROFILES:
        row = project(data, profile, quota_gb * GB, rate, base_bytes)
        last = filename(number(data["first"]) + row["segments"] - 1)
        profiles[profile] = dict(row, last=last)
    return dict(measured=data, days=DAYS, slots=SLOTS, vaults=DEPOSITS, quota_gb=quota_gb,
                eur_gb_month=str(rate), daily_base_bytes=base_bytes, projected=profiles)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reprice one WAL_CAPACITY report from standard input")
    parser.add_argument("--gb", type=int, default=GB_PER_DEPOSIT)
    parser.add_argument("--eur-gb-month", type=Decimal, default=OBJECT_GB_MONTH)
    parser.add_argument("--base-bytes", type=int, help="override the daily encrypted base size")
    args = parser.parse_args()
    line, = [line for line in sys.stdin if line.startswith("WAL_CAPACITY ")]
    measured = json.loads(line.removeprefix("WAL_CAPACITY "))["measured"]
    print("WAL_CAPACITY", json.dumps(report(measured, args.gb, args.eur_gb_month, args.base_bytes)))
