"""Measure recovery onset for contiguous blocks of non-writer reads at either edge."""
from burst_order import EDGE_LEVELS, EDGE_ORDERS
from burst_report import order_stats
from group_load import CONCENTRATIONS
from read_concentration import LEGS, mark_onsets

# Interleave high and low concentrations. Rotate the first order within each
# triplet. Reverse the full sequence with fast rearm to balance run position.
SWEEP = (10, 2, 8, 4, 6, 11, 1, 9, 3, 7, 5)


def profiles(leg):
    if leg not in LEGS:
        raise ValueError("unexpected adverse leg")
    cells = [(10, 4, "writer-0", "reference")]
    for index, n in enumerate(SWEEP):
        start = index % len(EDGE_ORDERS)
        for order in EDGE_ORDERS[start:] + EDGE_ORDERS[:start]:
            cells.append((10, 4, f"writer-{n}", order))
    return cells if leg == 1 else cells[::-1]


def summarize(rows):
    result = []
    for order in EDGE_ORDERS:
        grid = range(EDGE_LEVELS.stop) if order == "reference" else EDGE_LEVELS
        for mode in ("all", "selective", "fair"):
            levels = [order_stats(rows, n, mode, order) for n in grid]
            mark_onsets(levels)
            result.extend(levels)
    return result


if __name__ == "__main__":
    for leg in LEGS:
        for _, _, profile, order in profiles(leg):
            print(f"{leg}-{CONCENTRATIONS[profile]}-{order}")
