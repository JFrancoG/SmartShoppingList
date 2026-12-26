"""Offline checks for #54-X. No provider, price feed or Docker required."""
from decimal import Decimal as D
import json
import unittest
from unittest.mock import Mock, patch

from archive import Blocked
from ci_rehearsals import hosting_report
from hosting import MIB, PROFILES, quotas, stats, summarize
from hosting_costs import DEV1_M, OVH_FROM, WITNESS, railway, scenarios


class HostingTests(unittest.TestCase):
    def test_reserved_memory_and_enforced_quotas(self):
        for cpu, gib in PROFILES:
            limits = quotas(cpu, gib)
            self.assertEqual(sum(v["cpus"] for v in limits.values()), cpu)
            self.assertEqual(sum(v["mem_limit"] for v in limits.values()), gib * 768 * MIB)
            self.assertTrue(all(v["mem_limit"] == v["memswap_limit"] for v in limits.values()))
        with self.assertRaises(Blocked):
            quotas(16, 1)

    def test_invalid_runtime_limits_or_oom_rejected(self):
        valid = b"50000 100000\n268435456\n3000\nusage_usec 10\noom 0\n"
        for bad in (valid.replace(b"50000", b"100000"), valid.replace(b"268435456", b"1"),
                    valid.replace(b"oom 0", b"oom 1")):
            with patch("hosting.docker", side_effect=[b"0 true", bad]), self.assertRaises(Blocked):
                stats(Mock(), quotas(1, 1))

    def test_restart_rejected(self):
        with patch("hosting.docker", return_value=b"1 true"), self.assertRaises(Blocked):
            stats(Mock(), quotas(1, 1))

    def test_samples_and_elapsed_time(self):
        client = {kind: [1000000] * 10 for kind in ("read", "write", "replay")}
        run = dict(elapsed=1000000000, clients=[client] * 4)
        self.assertEqual(summarize(run)["requests_s"], 120)
        self.assertEqual(summarize(run)["p95_ms"]["write"], 1)
        for bad in (dict(run, elapsed=20), dict(run, clients=[client] * 3)):
            with self.assertRaises(Blocked):
                summarize(bad)
        client["read"].pop()
        with self.assertRaises(Blocked):
            summarize(run)

    def test_ci_needs_both_loads_and_recovery(self):
        peaks = dict(app=12, db=32)
        load = dict(cpu_ms=1, window_s=2, requests_s=3, peak_mib=peaks,
                    p95_ms=dict(read=1, write=2, replay=3))
        row = dict(homes=10, items=1380, wal_bytes=2, db_bytes=8, separate=load, shared=load)
        report = dict(vcpu=1, gib=1, snapshot_bytes=2, backup_s=1, rebuild_s=2,
                      rebuild_peak_mib=peaks, rounds=[row])
        line = "HOSTING " + json.dumps(report)
        self.assertEqual(hosting_report(line), line)
        for bad in ("", line + "\n" + line, "HOSTING " + json.dumps(dict(report, gib=4)),
                    "HOSTING " + json.dumps(dict(report, rebuild_s=0))):
            with self.assertRaises(RuntimeError):
                hosting_report(bad)
        row["shared"] = dict(load, cpu_ms=float("nan"))
        with self.assertRaises(RuntimeError):
            hosting_report("HOSTING " + json.dumps(report))

    def test_hourly_nodes_include_storage_and_ip(self):
        self.assertEqual(DEV1_M, D("22.192"))
        self.assertEqual(WITNESS, D("12.1034"))

    def test_month_and_year_use_unrounded_amounts(self):
        a, b, c = scenarios(OVH_FROM)
        self.assertEqual(a[2:4], (D("20.37"), D("244.40")))
        self.assertEqual(b[2:4], (D("35.01"), D("420.14")))
        self.assertEqual(c[2:4], (D("51.72"), D("620.66")))

    def test_setup_one_time_and_renewal_per_node(self):
        a, _, c = scenarios(OVH_FROM, setup=D(10), renewal=OVH_FROM + 1)
        self.assertEqual(a[3], D("256.50"))
        self.assertEqual(a[4], D("273.44"))
        self.assertEqual(c[4], D("664.22"))
        with self.assertRaises(ValueError):
            list(scenarios(OVH_FROM, gb=0))

    def test_hobby_is_a_floor(self):
        self.assertEqual(railway(0, 0, 0, 0), 5)
        self.assertEqual(railway(1, D("0.1"), 5, 10), D("13.461296"))
