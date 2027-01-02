"""Balanced order comparison at fixed concentration, four connections and 10 ms."""
from burst_order import BURSTS, LEVELS, ORDERS, permutation
from group_load import CONCENTRATIONS, destination
from read_concentration import level

# Interleave levels. Each (level, order) visits early and late positions.
CELLS = (
    (12, "original"), (13, "first"), (11, "third"), (12, "reverse"), (13, "second"), (11, "fourth"),
    (13, "original"), (11, "first"), (12, "third"), (13, "reverse"), (11, "second"), (12, "fourth"),
    (11, "original"), (12, "first"), (13, "third"), (11, "reverse"), (12, "second"), (13, "fourth"),
)


def profiles(leg):
    if leg not in (1, 2):
        raise ValueError("unexpected burst leg")
    cells = CELLS if leg == 1 else CELLS[::-1]
    return [(10, 4, f"writer-{n}", order) for n, order in cells]


def arrival_rows(window):
    """Report each of the four scheduled read bursts separately."""
    profile = window["phases"]["stress"]["read"]["read_wait"]["groups"]["profile"]
    data = window["arrivals"]
    mapping = permutation(profile, data["order"])
    for number, (burst, counts) in enumerate(zip(BURSTS, data["bursts"]), 1):
        outside = [i for i in burst if destination(profile, 0, mapping[i - 1])]
        yield dict(group_profile=profile, writer_reads=CONCENTRATIONS[profile], burst=number,
                   other_ordinals="|".join(map(str, outside)), **counts)


def summarize(rows):
    result = []
    for n in LEVELS:
        for mode in ("all", "selective", "fair"):
            for order in ORDERS:
                group = [r for r in rows if r["burst_order"] == order and CONCENTRATIONS[r["group_profile"]] == n
                         and (mode == "all" or r["mode"] == mode)]
                stats = level(group, 4, mode, n)
                stress = [r for r in group if r["phase"] == "stress"]

                def total(key):
                    return sum(r[key] for r in stress)

                if stats["windows"] != (8 if mode == "all" else 4) or len(stress) != stats["windows"]:
                    raise RuntimeError("unbalanced burst comparison")
                stats.update(burst_order=order, stress_wait_mean_ms=total("wait_sum_ms") / total("ok"),
                             stress_http_mean_ms=total("http_sum_ms") / total("ok"),
                             stress_lock_pct=100 * total("pg_lock") / (4 * total("pg_n")),
                             stress_writer_offered=total("writer_group_offered"),
                             stress_writer_ok=total("writer_group_ok"))
                result.append(stats)
    return result


if __name__ == "__main__":
    for leg in (1, 2):
        for _, _, profile, order in profiles(leg):
            print(f"{leg}-{CONCENTRATIONS[profile]}-{order}")
