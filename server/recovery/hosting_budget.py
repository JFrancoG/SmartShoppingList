"""Offline #54-BK hosting comparison in EUR. See docs/validation/issue-54-hosting-budget.md."""
import argparse
import csv
from dataclasses import dataclass
from decimal import Decimal as D
import json
from pathlib import Path
import sys

from archive import Blocked
from hosting_costs import (BLOCK_GB_HOUR, COORDINATION, DEV1_M, DOMAIN_YEAR, HOURS, LABOUR_HOUR,
                           MONITOR, OBJECT_GB_MONTH, OVH_FROM, VAT, WITNESS, money, price)
from wal_capacity import DAYS, GB, PROFILES, report

SAMPLE = Path(__file__).with_name("hosting_sample.json")


# OVHcloud Spain, VPS-1 in France, written reply 2026-12-29. Net EUR per month.
NODE_RATES = {1: D("4.49"), 6: D("4.26"), 12: OVH_FROM}


@dataclass(frozen=True)
class Prices:
    # Net monthly amounts unless noted. Independent suppliers can quote different rates.
    node: D | None = None
    renewal: D | None = None
    witness: D = WITNESS
    receipts: D = WITNESS
    vault_a: D = OBJECT_GB_MONTH
    vault_b: D = OBJECT_GB_MONTH
    monthly_extra: D = D(0)
    setup: D = D(0)
    hourly: D = LABOUR_HOUR
    egress: D = D("0.01")
    free_gb: D = D(75)
    temporary_node: D = NODE_RATES[1]
    term_months: int = 1

    def __post_init__(self):
        if type(self.term_months) is not int or self.term_months not in NODE_RATES:
            raise ValueError("invalid commitment in months")
        if self.node is None:
            object.__setattr__(self, "node", NODE_RATES[self.term_months])
        for name, value in vars(self).items():
            if name == "term_months" or (name == "renewal" and value is None):
                continue
            if not isinstance(value, D) or not value.is_finite() or value < 0:
                raise ValueError(f"invalid {name}")
            if name in ("node", "renewal", "temporary_node", "witness", "receipts", "vault_a", "vault_b") and not value:
                raise ValueError(f"missing price for {name}")


def budget(measured, *, prices=Prices(), profile="mixed", base_bytes=GB, extra_gb=5,
           quota_gb=None, drills=3):
    """Price a full reserved capacity, with one full download per drill in separate months."""
    if profile not in PROFILES or type(base_bytes) is not int or base_bytes <= 28:
        raise ValueError("invalid load or backup size")
    if type(extra_gb) is not int or extra_gb < 0 or type(drills) is not int or not 0 <= drills <= 12:
        raise ValueError("invalid additional capacity or annual drill count")
    if quota_gb is not None and (type(quota_gb) is not int or quota_gb <= 0):
        raise ValueError("invalid vault quota")
    projected = report(measured, base_bytes=base_bytes)["projected"][profile]
    renewal = prices.node if prices.renewal is None else prices.renewal
    rows = []
    for plan, nodes, initial_hours, monthly_hours in (("A", 2, 4, 1), ("B", 2, 8, 2), ("C", 3, 16, 4)):
        # A is a synthetic baseline with two logical dumps per day and one overlapping generation.
        peak = (2 * DAYS + 1) * base_bytes if plan == "A" else projected["rollover_bytes"]
        peak += extra_gb * GB
        # Reserve at least 20% at rollover, rounding up to the next whole GB.
        minimum = (5 * peak + 4 * GB - 1) // (4 * GB)
        quota = quota_gb if quota_gb is not None else ((minimum + 9) // 10) * 10
        if quota < minimum:
            raise ValueError(f"{plan} needs at least {minimum} GB per vault")
        stores = (prices.vault_a + prices.vault_b) * quota
        registries = prices.witness + prices.receipts if plan != "A" else D(0)
        operations = MONITOR + DOMAIN_YEAR / 12 + prices.monthly_extra
        if plan == "C":
            operations += COORDINATION
        fixed = stores + registries + operations
        monthly = fixed + nodes * prices.node
        renewed = fixed + nodes * renewal
        # Budget a temporary node for a month. If the egress allowance is exhausted use --free-gb 0.
        download = max(D(0), D(peak) / GB - prices.free_gb) * prices.egress
        # The full archive cannot fit on a 40 GB replacement. Stage it in isolation for one day.
        staging = 24 * (DEV1_M / HOURS + quota * BLOCK_GB_HOUR)
        recovery = prices.temporary_node + download + staging
        first = (monthly * 12 + prices.setup + drills * recovery) * (1 + VAT)
        second = (renewed * 12 + drills * recovery) * (1 + VAT)
        annual_hours = 12 * monthly_hours + drills * 4
        rows.append(dict(
            plan=plan, term_months=prices.term_months, nodes=nodes, registries=0 if plan == "A" else 2,
            peak_bytes=peak, minimum_gb=minimum, gb_per_vault=quota,
            node_net=money(prices.node),
            nodes_due_gross=money(nodes * prices.node * prices.term_months * (1 + VAT)),
            temporary_node_net=money(prices.temporary_node),
            nodes_net=money(nodes * prices.node), registries_net=money(registries),
            vaults_net=money(stores), operations_net=money(operations),
            monthly_net=money(monthly), monthly_gross=money(monthly * (1 + VAT)),
            renewal_gross=money(renewed * (1 + VAT)), download_net=money(download),
            staging_net=money(staging), recovery_gross=money(recovery * (1 + VAT)),
            year1_gross=money(first), year2_gross=money(second),
            year1_with_time=money(first + (initial_hours + annual_hours) * prices.hourly),
            year2_with_time=money(second + annual_hours * prices.hourly)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=SAMPLE, help="measured object from WAL_CAPACITY")
    parser.add_argument("--profile", choices=PROFILES, default="mixed")
    parser.add_argument("--base-bytes", type=int, default=GB, help="sealed daily base or individual logical dump")
    parser.add_argument("--extra-gb", type=int, default=5, help="other bytes in decimal GB per vault before reserve")
    parser.add_argument("--quota-gb", type=int, help="fixed GB per vault, otherwise round each plan up to 10 GB")
    parser.add_argument("--drills", type=int, default=3, help="full recoveries per year in distinct months")
    terms = parser.add_mutually_exclusive_group()
    terms.add_argument("--term-months", type=int, choices=NODE_RATES, default=1,
                       help="commitment for permanent nodes only (default 1)")
    terms.add_argument("--compare-terms", action="store_true", help="compare all quoted commitments")
    units = {
        "node": "per main node/month with IP and disk (default by term)",
        "temporary_node": "one month of a replacement node per drill",
        "renewal": "per main node/month from year two",
        "witness": "per witness host/month",
        "receipts": "per receipt host/month",
        "vault_a": "per GB/month in the first vault",
        "vault_b": "per GB/month in the second vault",
        "monthly_extra": "other recurring expenses per month",
        "setup": "one-off cost per scenario",
        "hourly": "value of one operator hour",
        "egress": "per GB downloaded above the allowance",
        "free_gb": "remaining free GB per drill",
    }
    for field, unit in units.items():
        default = getattr(Prices, field)
        parser.add_argument("--" + field.replace("_", "-"), type=price, default=default,
                            help=unit if default is None else f"{unit} (default {default})")
    args = vars(parser.parse_args())
    try:
        measured = json.loads(args.pop("sample").read_text(encoding="utf-8"))
        rates = {name: args.pop(name) for name in units}
        months = args.pop("term_months")
        compare = args.pop("compare_terms")
        if compare and (rates["node"] is not None or rates["renewal"] is not None):
            raise ValueError("use --term-months with custom --node or --renewal")
        rows = []
        for term in NODE_RATES if compare else (months,):
            rows.extend(budget(measured, prices=Prices(term_months=term, **rates), **args))
    except (OSError, Blocked, ValueError, TypeError, KeyError, ArithmeticError) as error:
        parser.error(str(error))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
