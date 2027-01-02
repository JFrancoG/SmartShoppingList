"""Reorder only stress reads and compare their actual entry times on one Vapor host."""
from collections import defaultdict

from group_load import CONCENTRATIONS, GROUPS, READS, destination
from load_generator import Attempt
from read_wait import ReadAttempt

# One-based read ordinals. The add shares burst 1 and its idempotent retry shares burst 3.
BURSTS = ((1, 2, 3), (4, 5, 6, 7), (8, 9, 10), (11, 12, 13, 14))
ORDERS = ("original", "reverse", "first", "second", "third", "fourth")
LEVELS = (11, 12, 13)
EDGE_ORDERS = ("reference", "early", "late")
EDGE_LEVELS = range(1, 12)


def supported(profile, order):
    n = CONCENTRATIONS.get(profile)
    if order in EDGE_ORDERS:
        # Without writer reads both placements are identical to the reference.
        return n in EDGE_LEVELS or (n == 0 and order == "reference")
    return order in ORDERS and n in LEVELS


def check_options(order, profile, pool_size, leg):
    if (not supported(profile, order)
            or pool_size != 4 or leg not in (1, 2)):
        raise ValueError("burst order requires a compatible writer profile, four connections and leg 1 or 2")


def permutation(profile, order):
    """Map each scheduled read to a previous ordinal. Never permute the writes."""
    if not supported(profile, order):
        raise ValueError("unsupported burst profile")
    if order == "reverse":
        return tuple(i for burst in BURSTS for i in reversed(burst))
    original = tuple(range(1, READS + 1))
    if order in ("original", "reference"):
        return original
    others = [i for i in original if destination(profile, 0, i)]
    writer = [i for i in original if i not in others]
    # Stable partition across burst boundaries. Writes keep their scheduled slots.
    if order == "early":
        return tuple(others + writer)
    if order == "late":
        return tuple(writer + others)
    writer = iter(writer)
    target = BURSTS[ORDERS.index(order) - 2]
    # Use the last positions in burst 4 so writer-13 differs from the original.
    slots = target[-len(others):] if order == "fourth" else target[:len(others)]
    moved = dict(zip(slots, others))
    return tuple(moved[i] if i in moved else next(writer) for i in original)


def arrival(response):
    value = response.getheader("X-Lab-Arrival-Ns", "")
    if (not value or not value.isascii() or not value.isdecimal()
            or len(value) > 20 or not 0 < int(value) < 2**64):
        raise RuntimeError("missing or invalid Vapor arrival")
    return int(value)


class TimedRead(ReadAttempt):
    def finish(self, response):
        super().finish(response)
        self.arrival = arrival(response)


class TimedWrite(Attempt):
    def finish(self, response):
        super().finish(response)
        self.arrival = arrival(response)


def summarize(order, attempts):
    """Compare only timestamps on the same host and cycle. Never export raw clocks."""
    cycles = defaultdict(list)
    for cycle, op, index, result, stamp in attempts:
        if result == "ok" and type(stamp) is int and stamp > 0:
            pass
        elif op != "read" or result != "missed" or stamp is not None:
            raise RuntimeError("missing shopping arrival")
        cycles[cycle].append((op, index != cycle % GROUPS, stamp))
    counts = [dict(offered=0, other=0, ok=0, other_ok=0, seen=0, first_other=0, comparable=0,
                   reordered=0, before_add=0, before_replay=0) for _ in BURSTS]
    for events in cycles.values():
        if ([op for op, _, _ in events] != ["read", "add"] + ["read"] * 6 + ["replay"] + ["read"] * 7
                or events[1][1] or events[8][1]):
            raise RuntimeError("unexpected stress shopping schedule")
        stamps = [stamp for _, _, stamp in events if stamp is not None]
        if len(set(stamps)) != len(stamps):
            raise RuntimeError("ambiguous arrival order")
        reads = [(stamp, other) for op, other, stamp in events if op == "read"]
        for burst, row in zip(BURSTS, counts):
            scheduled = [reads[i - 1] for i in burst]
            sent = [(stamp, other) for stamp, other in scheduled if stamp is not None]
            row["offered"] += len(scheduled)
            row["other"] += sum(other for _, other in scheduled)
            row["ok"] += len(sent)
            row["other_ok"] += sum(other for _, other in sent)
            if sent:
                row["seen"] += 1
                row["first_other"] += min(sent)[1]
                row["comparable"] += len(sent) >= 2
                row["reordered"] += sent != sorted(sent)
                row["before_add"] += sum(stamp < events[1][2] for stamp, _ in sent)
                row["before_replay"] += sum(stamp < events[8][2] for stamp, _ in sent)
    return dict(order=order, bursts=counts)


def validate(data, profile, order, ops):
    read = ops["read"]
    groups = read["read_wait"]["groups"]
    cycles = groups["cycles"]
    if (not isinstance(data, dict) or set(data) != {"order", "bursts"} or data["order"] != order
            or not isinstance(data["bursts"], list) or len(data["bursts"]) != len(BURSTS)
            or any(ops[op]["ok"] != cycles for op in ("add", "replay"))):
        raise RuntimeError("invalid burst window")
    mapping = permutation(profile, order)
    fields = {"offered", "other", "ok", "other_ok", "seen", "first_other", "comparable", "reordered",
              "before_add", "before_replay"}
    for burst, row in zip(BURSTS, data["bursts"]):
        if (not isinstance(row, dict) or set(row) != fields
                or any(type(v) is not int or v < 0 for v in row.values())):
            raise RuntimeError("unexpected arrival measurements")
        other = sum(destination(profile, 0, mapping[i - 1]) != 0 for i in burst)
        ok, seen, comparable = row["ok"], row["seen"], row["comparable"]
        if (row["offered"] != cycles * len(burst) or row["other"] != cycles * other
                or row["other_ok"] > min(ok, other * seen)
                or ok - row["other_ok"] > (len(burst) - other) * seen
                or not row["reordered"] <= comparable <= seen <= cycles
                or not seen + comparable <= ok <= seen + comparable * (len(burst) - 1)
                or row["first_other"] > min(seen, row["other_ok"])
                or seen - row["first_other"] > ok - row["other_ok"]
                or max(row["before_add"], row["before_replay"]) > ok):
            raise RuntimeError("inconsistent burst counts")
    for key, expected in (("offered", read["offered"]), ("ok", read["ok"]),
                          ("other", read["offered"] - groups["same"]), ("other_ok", read["ok"] - groups["same_ok"])):
        if sum(row[key] for row in data["bursts"]) != expected:
            raise RuntimeError("burst totals disagree with read evidence")
