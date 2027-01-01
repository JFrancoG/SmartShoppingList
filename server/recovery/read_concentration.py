"""Fixed read concentration sweep and per-policy recovery outcomes for the private lab."""
from statistics import median

from group_load import CONCENTRATIONS, READS
from service_objectives import TARGETS

# Interleave low and high levels. Run the same cells in reverse with fast rearm.
# The two-connection reference already missed at 2/14 in the previous drill.
CELLS = (
    (4, 2), (2, 0), (4, 14), (4, 8), (4, 5), (2, 7), (4, 11), (4, 0), (4, 13), (2, 2),
    (4, 6), (4, 10), (4, 3), (2, 14), (4, 12), (4, 7), (4, 1), (2, 1), (4, 9), (4, 4),
)
LEGS = (1, 2)


def profiles(leg):
    if leg not in LEGS:
        raise ValueError("unexpected concentration leg")
    order = CELLS if leg == 1 else CELLS[::-1]
    return [(10, size, f"writer-{n}") for size, n in order]


def level(rows, size, mode, n):
    selected = [r for r in rows if r["pool_size"] == size and CONCENTRATIONS[r["group_profile"]] == n
                and (mode == "all" or r["mode"] == mode)]
    stress = [r for r in selected if r["phase"] == "stress"]
    recovery = [r for r in selected if r["phase"] == "recovery"]
    p99 = [r["validated_p99_ms"] for r in recovery]
    target = TARGETS["read"][2]
    # Use full precision. Missing readings are rejected by the read diagnostics.
    misses = sum(ms > target for ms in p99)
    return dict(pool_size=size, mode=mode, writer_reads=n, writer_pct=100 * n / READS,
                windows=len(recovery), recovery_target_met=sum(r["target"] == "met" for r in recovery),
                p99_limit_ms=target, p99_breaches=misses, majority=int(2 * misses > len(recovery)),
                p99_min_ms=min(p99), p99_median_ms=median(p99), p99_max_ms=max(p99),
                stress_offered=sum(r["offered"] for r in stress), stress_missed=sum(r["missed"] for r in stress),
                stress_503=sum(r["refused"] for r in stress),
                cancel_offered=sum(r["cancel_offered"] for r in stress),
                cancel_ok=sum(r["cancel_ok"] for r in stress),
                cancel_missed=sum(r["cancel_missed"] for r in stress),
                cancel_proxy_503=sum(r["cancel_proxy_503"] for r in stress),
                cancel_vapor_503=sum(r["cancel_vapor_503"] for r in stress))


def mark_onsets(levels):
    """Mark observations on an ascending grid, without assuming monotonicity."""
    first = next((r for r in levels if r["p99_breaches"]), None)
    majority = next((r for r in levels if r["majority"]), None)
    sustained = None
    for row in reversed(levels):
        if not row["majority"]:
            break
        sustained = row
    for row in levels:
        row.update(first_breach=int(row is first), first_majority=int(row is majority),
                   sustained_majority_start=int(row is sustained))


def summarize(rows):
    # The caller validates every leg, registry, policy and phase before aggregation.
    result = []
    for size in (2, 4):
        for mode in ("all", "selective", "fair"):
            levels = [level(rows, size, mode, n) for pool, n in sorted(CELLS) if pool == size]
            mark_onsets(levels)
            result.extend(levels)
    return result


if __name__ == "__main__":
    for leg in LEGS:
        for _, size, profile in profiles(leg):
            print(f"{leg}-{size}-{CONCENTRATIONS[profile]}")
