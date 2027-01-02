"""Route the same read arrivals across the five synthetic shopping groups."""
from collections import defaultdict

PROFILES = ("clustered", "spread")
GROUPS = 5
READS = 14
# Moving one more ordinal to the writer leaves other groups within one
# offered read of each other. The first two restore the original spread.
WRITER_ORDER = (5, 10, 2, 11, 4, 8, 3, 12, 6, 9, 1, 14, 7, 13)
OFFSETS = (1, 2, 3, 4, 3, 1, 2, 3, 4, 2, 1, 2, 3, 4)
CONCENTRATIONS = {f"writer-{n}": n for n in range(READS + 1)}
WRITER_COUNTS = {"clustered": READS, "spread": READS // GROUPS, **CONCENTRATIONS}
ALL_PROFILES = tuple(WRITER_COUNTS)


def destination(profile, cycle, ordinal):
    """Ordinal starts at one. Writes and idempotent retries stay on cycle % 5."""
    if profile not in ALL_PROFILES or not 1 <= ordinal <= READS:
        raise ValueError("invalid group assignment")
    if profile in CONCENTRATIONS:
        if ordinal in WRITER_ORDER[:CONCENTRATIONS[profile]]:
            return cycle % GROUPS
        return (cycle + OFFSETS[ordinal - 1]) % GROUPS
    return (cycle + (ordinal if profile == "spread" else 0)) % GROUPS


def summarize(profile, attempts, *, ordinals=None):
    # Reconstruct the offered pattern from the homes actually assigned to the futures.
    offered, ok = [0] * GROUPS, [0] * GROUPS
    same = same_ok = 0
    cycles = defaultdict(list)
    for cycle, index, result in attempts:
        cycles[cycle].append(index)
        offered[index] += 1
        ok[index] += result == "ok"
        if index == cycle % GROUPS:
            same += 1
            same_ok += result == "ok"
    if ordinals is None:
        ordinals = range(1, READS + 1)
    for cycle, indices in cycles.items():
        if indices != [destination(profile, cycle, n) for n in ordinals]:
            raise RuntimeError("incomplete or misrouted shopping cycle")
    return dict(profile=profile, cycles=len(cycles), offered=offered, ok=ok, same=same, same_ok=same_ok)


def validate(data, profile, row):
    if (profile not in ALL_PROFILES or not isinstance(data, dict)
            or set(data) != {"profile", "cycles", "offered", "ok", "same", "same_ok"}
            or data["profile"] != profile):
        raise RuntimeError("unexpected shopping group profile")
    for field in ("offered", "ok"):
        values = data[field]
        if not isinstance(values, list) or len(values) != GROUPS or any(type(n) is not int or n < 0 for n in values):
            raise RuntimeError("invalid shopping group counts")
    cycles, same, same_ok = data["cycles"], data["same"], data["same_ok"]
    if (any(type(n) is not int for n in (cycles, same, same_ok))
            or cycles <= 0 or cycles % GROUPS or cycles * READS != row["offered"]
            or data["offered"] != [row["offered"] // GROUPS] * GROUPS
            or sum(data["ok"]) != row["ok"] or max(data["ok"]) > row["offered"] // GROUPS
            or same != cycles * WRITER_COUNTS[profile]
            or not 0 <= same_ok <= same):
        raise RuntimeError("inconsistent shopping group counts")
    # Each group is the writer equally often. Even if all its reads expire,
    # its writer-group successes cannot be reassigned to another group.
    per_writer = same // GROUPS
    max_ok = sum(min(n, per_writer) for n in data["ok"])
    max_missed = sum(min(demand - n, per_writer) for demand, n in zip(data["offered"], data["ok"]))
    if same_ok > max_ok or same - same_ok > max_missed:
        raise RuntimeError("inconsistent writer group counts")
