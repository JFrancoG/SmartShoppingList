"""Historical #54-X comparisons. Use hosting_budget.py for the two-registry pilot (#54-BK)."""
import argparse
from decimal import Decimal as D, InvalidOperation, ROUND_HALF_UP

HOURS = 730
VAT = D("0.21")
OVH_FROM = D("3.81")
PRIMARY_V4 = D("0.50")
BLOCK_GB_HOUR = D("0.000130")
IP_HOUR = D("0.005")
OBJECT_GB_MONTH = D("0.01606")
DEPOSITS = 2
GB_PER_DEPOSIT = 100
MONITOR = D("5")
DOMAIN_YEAR = D("12")
COORDINATION = D("10")
LABOUR_HOUR = D("25")


def scaleway(compute, disk):
    return HOURS * (D(compute) + IP_HOUR + BLOCK_GB_HOUR * disk)


WITNESS = scaleway("0.00898", 20)
DEV1_M = scaleway("0.0202", 40)


def money(amount):
    return amount.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def scenarios(node, *, setup=D(0), renewal=None, gb=GB_PER_DEPOSIT):
    if renewal is None:
        renewal = node
    if not (node > 0 and renewal > 0 and setup >= 0 and gb > 0):
        raise ValueError("invalid cost or volume")
    common = DEPOSITS * gb * OBJECT_GB_MONTH + MONITOR + DOMAIN_YEAR / 12
    for name, nodes, extras, hours, initial in (
        ("A", 2, D(0), 1, 4),
        ("B", 2, WITNESS, 2, 8),
        ("C", 3, WITNESS + COORDINATION, 4, 16),
    ):
        net = nodes * node + common + extras
        gross = net * (1 + VAT)
        first = 12 * gross + setup * (1 + VAT)
        following = (nodes * renewal + common + extras) * (1 + VAT) * 12
        yield (name, money(net), money(gross), money(first), money(following),
               money(first + (hours * 12 + initial) * LABOUR_HOUR))


def railway(ram_gb, cpu, volume_gb, egress_gb):
    """Average aggregate billable resources for containers. USD, one Hobby workspace."""
    usage = HOURS * 3600 * (D("0.00000386") * ram_gb + D("0.00000772") * cpu +
                             D("0.00000006") * volume_gb) + D("0.05") * egress_gb
    return max(usage, D(5))


def price(value):
    try:
        amount = D(value)
    except InvalidOperation as error:
        raise argparse.ArgumentTypeError("expected number") from error
    if not amount.is_finite() or amount < 0:
        raise argparse.ArgumentTypeError("expected finite nonnegative value")
    return amount


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ovh", type=price, default=OVH_FROM, help="monthly node including IPv4")
    parser.add_argument("--ovh-renewal", type=price, help="monthly per node from year two")
    parser.add_argument("--cx23", type=price, help="monthly server without IPv4")
    parser.add_argument("--setup", type=price, default=D(0), help="one-off total per scenario")
    parser.add_argument("--gb", type=price, default=GB_PER_DEPOSIT, help="capacity in each deposit")
    args = parser.parse_args()
    offers = [("OVH*", args.ovh, args.ovh_renewal), ("DEV1-M", DEV1_M, None)]
    if args.cx23 is not None:
        offers.append(("CX23", args.cx23 + PRIMARY_V4, None))
    print("EUR   plan   net/month   gross/month   gross/year1   gross/year2   year1+time")
    for label, monthly, renewal in offers:
        for row in scenarios(monthly, setup=args.setup, renewal=renewal, gb=args.gb):
            print(label, *row, sep="   ")
    for ram, cpu in ((1, D("0.1")), (2, D("0.25"))):
        monthly = railway(ram, cpu, 5, 10)
        print(f"Hobby USD before tax, {ram} GB RAM / {cpu} CPU, 5 GB volume, 10 GB out",
              money(monthly), money(12 * monthly))
