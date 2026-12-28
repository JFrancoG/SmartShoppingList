"""Independent invoice, capacity and CLI checks for the #54-AZ estimates."""
import csv
from decimal import Decimal as D
import json
from pathlib import Path
import subprocess
import sys
import unittest

from archive import Blocked
from hosting_budget import Prices, SAMPLE, budget


class HostingBudgetTests(unittest.TestCase):
    def setUp(self):
        self.measured = json.loads(SAMPLE.read_text())

    def test_logical_baseline_has_no_registers_or_continuous_archive(self):
        a, _, _ = budget(self.measured, profile="high")
        self.assertEqual((a["nodes"], a["registries"], a["registries_net"]), (2, 0, 0))
        # Two daily 1 GB dumps over 14 days, one overlapping dump and 5 GB extra.
        self.assertEqual((a["peak_bytes"], a["minimum_gb"], a["gb_per_vault"]), (34_000_000_000, 43, 50))

    def test_reproduces_the_small_base_and_one_gb_estimates_before_extra_allowance(self):
        for size, quota, monthly in ((4_763_388, 124, "50.59"), (10**9, 143, "51.33")):
            with self.subTest(size=size):
                _, b, _ = budget(self.measured, base_bytes=size, extra_gb=0, quota_gb=quota)
                self.assertEqual(b["minimum_gb"], quota)
                self.assertEqual(b["monthly_gross"], D(monthly))

    def test_rollover_includes_all_fifteen_bases_and_the_next_wal_segment(self):
        _, b, c = budget(self.measured)
        # 840 groups of seven files plus fifteen backup switches in the #112 sample.
        peak = 5895 * 16_777_244 + 15 * (10**9 + 366) + 5_000_000_000
        for plan in (b, c):
            self.assertEqual(plan["peak_bytes"], peak)
            self.assertEqual((plan["minimum_gb"], plan["gb_per_vault"]), (149, 150))
            self.assertEqual(plan["registries"], 2)

    def test_exact_capacity_limit_and_insufficient_reserve(self):
        self.assertEqual(budget(self.measured, quota_gb=149)[1]["gb_per_vault"], 149)
        for quota in (100, 148):
            with self.subTest(quota=quota), self.assertRaisesRegex(ValueError, "149 GB"):
                budget(self.measured, quota_gb=quota)

    def test_busy_window_cannot_reuse_pilot_quota(self):
        with self.assertRaisesRegex(ValueError, "237 GB"):
            budget(self.measured, profile="high", quota_gb=150)
        self.assertEqual(budget(self.measured, profile="high")[1]["gb_per_vault"], 240)
        self.assertEqual(budget(self.measured, profile="low")[1]["gb_per_vault"], 140)

    def test_invalid_archive_cannot_generate_an_estimate(self):
        self.measured["samples"]["mixed"].pop()
        with self.assertRaises(Blocked):
            budget(self.measured)

    def test_two_distinct_registers_vaults_and_one_extra_node_for_replication(self):
        prices = Prices(node=D(4), witness=D(9), receipts=D(10), vault_a=D(".01"),
                        vault_b=D(".02"), monthly_extra=D(2))
        _, b, c = budget(self.measured, prices=prices)
        # B = 2*4 + 9 + 10 + 150*(.01+.02) + 5 + 1 + 2. C adds a node and coordination.
        self.assertEqual((b["monthly_net"], c["monthly_net"]), (D("39.50"), D("53.50")))
        self.assertEqual((c["nodes"], c["registries_net"], c["vaults_net"]), (3, 19, D("4.50")))

    def test_renewal_includes_recovery_machine_but_not_setup_and_initial_hours(self):
        prices = Prices(node=D(4), renewal=D(6), witness=D(9), receipts=D(10), vault_a=D(".01"),
                        vault_b=D(".02"), monthly_extra=D(2), setup=D(20), hourly=D(30), egress=D(0))
        _, b, c = budget(self.measured, prices=prices, drills=1)
        # Each drill needs 24 h at .0499/h plus one month of the replacement node.
        # B year one = (12*39.50 + 20 + 4 + 1.1976)*1.21. Next = (12*43.50 + 6 + 1.1976)*1.21.
        self.assertEqual((b["year1_gross"], b["year2_gross"]), (D("604.03"), D("640.33")))
        self.assertEqual((b["year1_with_time"], b["year2_with_time"]), (D("1684.03"), D("1480.33")))
        self.assertEqual(c["year2_gross"], D("872.65"))

    def test_one_vault_download_and_unused_or_exhausted_allowance(self):
        for free, total in ((0, "7.50"), (75, "6.59"), (120, "6.06")):
            with self.subTest(free=free):
                _, b, _ = budget(self.measured, prices=Prices(free_gb=D(free)))
                self.assertEqual(b["recovery_gross"], D(total))

    def test_drill_frequency_and_no_rounding_before_annual_total(self):
        # 42.6448 net/month and 5.4466185887 net/restore. Round after summing all charges.
        self.assertEqual(budget(self.measured, drills=0)[1]["year1_gross"], D("619.20"))
        self.assertEqual(budget(self.measured, drills=3)[1]["year1_gross"], D("638.97"))

    def test_quarantine_disk_grows_with_the_full_archive(self):
        # One day of a 40 GB DEV1-M with IPv4 plus 240 GB staging space in the busy case.
        baseline, mixed, _ = budget(self.measured)
        busy = budget(self.measured, profile="high")[1]
        self.assertEqual((baseline["staging_net"], mixed["staging_net"], busy["staging_net"]),
                         (D("0.89"), D("1.20"), D("1.48")))

    def test_invalid_prices_and_workload_are_rejected(self):
        for key, value in (("node", "NaN"), ("receipts", "0"), ("renewal", "-1"),
                           ("vault_b", "Infinity"), ("witness", "0"), ("setup", "-1")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Prices(**{key: D(value)})
        for args in (dict(drills=13), dict(extra_gb=-1), dict(base_bytes=0), dict(profile="unknown"),
                     dict(drills=-1), dict(quota_gb=0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                budget(self.measured, **args)

    def test_cli_emits_all_three_plans_or_no_partial_budget(self):
        command = [sys.executable, "-B", str(Path(__file__).with_name("hosting_budget.py"))]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        rows = list(csv.DictReader(result.stdout.splitlines()))
        self.assertEqual([(r["plan"], r["monthly_gross"]) for r in rows],
                         [("A", "18.42"), ("B", "51.60"), ("C", "68.31")])
        invalid = subprocess.run([*command, "--quota-gb", "100"], capture_output=True, text=True)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(invalid.stdout, "")
        self.assertIn("149 GB", invalid.stderr)
