"""One versus five shopping groups per cycle, at the same per-phase demand."""
from collections import Counter, defaultdict
from csv import DictReader
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import MagicMock, patch

from ci_rehearsals import run
from group_load import PROFILES, destination, summarize, validate
from read_wait import LOCKS, activity, aggregate
from read_wait_report import export, group_profiles
from service_objectives import PHASES, reports, schedule
from test_pool_size import pool_log
from test_read_wait import READ

ORDER = """1-4-clustered 1-4-spread 1-2-spread 1-2-clustered
2-2-spread 2-2-clustered 2-4-clustered 2-4-spread
3-4-spread 3-4-clustered 3-2-clustered 3-2-spread
4-2-clustered 4-2-spread 4-4-spread 4-4-clustered""".split()
OPTIONS = dict(leg=1, link_ms=10, generator="reserved", read_wait=True, pool_size=4, group_profile="clustered")


def group_log(entry):
    leg, size, profile = entry.split("-", 2)
    writer_reads = int(profile[7:]) if profile.startswith("writer-") else (14 if profile == "clustered" else 2)
    lines = pool_log(f"{leg}-10-{size}").splitlines()
    for i in range(4, 8):
        prefix, payload = lines[i].split(" ", 1)
        data = json.loads(payload)
        for phase, ops in data["phases"].items():
            info = ops["read"]["read_wait"]
            n = 20 * PHASES[phase]
            same = n * writer_reads
            per_group = [14 * n // 5] * 5
            info["groups"] = dict(profile=profile, cycles=n, offered=per_group, ok=per_group, same=same, same_ok=same)
            info["locks"] = dict(lock_transactionid=123, lock_tuple=27, lock_other=0)
        lines[i] = prefix + " " + json.dumps(data)
    return "\n".join(lines) + "\n"


class RoutingTests(TestCase):
    def test_equal_per_phase_group_demand_and_burst_fanout(self):
        for profile in PROFILES:
            reads, bursts, writers = defaultdict(list), defaultdict(list), Counter()
            for offset, phase, cycle, op in schedule(20):
                if op == "read":
                    group = destination(profile, cycle, len(reads[phase, cycle]) + 1)
                    reads[phase, cycle].append(group)
                    if phase == "stress":
                        bursts[offset].append(group)
                if op in ("add", "replay"):
                    writers[op, cycle % 5] += 1
            self.assertEqual(list(writers.values()), [44] * 10)
            self.assertEqual(len(reads), 220)
            for (phase, cycle), groups in reads.items():
                self.assertEqual(len(groups), 14)
                self.assertEqual(len(set(groups)), 1 if profile == "clustered" else 5)
                self.assertEqual(groups.count(cycle % 5), 14 if profile == "clustered" else 2)
            for phase, rate in PHASES.items():
                counts = Counter(i for (p, _), groups in reads.items() if p == phase for i in groups)
                self.assertEqual(list(counts.values()), [56 * rate] * 5)
            self.assertEqual(len(bursts), 480)
            for groups in bursts.values():
                self.assertEqual(len(set(groups)), 1 if profile == "clustered" else len(groups))

    def test_missing_duplicate_or_misrouted_reads(self):
        attempts = [(0, i % 5, "ok") for i in range(1, 15)]
        for wrong in (attempts[1:], attempts + attempts[:1], attempts[::-1]):
            with self.assertRaises(RuntimeError):
                summarize("spread", wrong)
        for n in (0, 15):
            with self.assertRaises(ValueError):
                destination("spread", 2, n)

    def test_expirations_preserve_offered_distribution(self):
        attempts = [(c, (c + i) % 5, "missed" if i in (5, 6) else "ok")
                    for c in range(5) for i in range(1, 15)]
        metrics = summarize("spread", attempts)
        self.assertEqual(metrics["same_ok"], 5)
        self.assertEqual(metrics["offered"], [14] * 5)
        self.assertEqual(metrics["ok"], [12] * 5)
        row = dict(offered=70, ok=60, missed=10)
        validate(metrics, "spread", row)
        for change in (dict(profile="clustered"), dict(same=70), dict(same_ok=11), dict(cycles=5.0),
                       dict(offered=[13, 15, 14, 14, 14]), dict(ok=[15, 9, 12, 12, 12]),
                       dict(ok=[12] * 4), dict(ok=[True] * 5), dict(ok=[11] * 5), dict(group_id="unexpected")):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                validate(metrics | change, "spread", row)

    def test_clustered_expirations_must_all_hit_writer_group(self):
        data = dict(profile="clustered", cycles=5, same=70, same_ok=69, offered=[14] * 5, ok=[14] * 4 + [13])
        validate(data, "clustered", dict(offered=70, ok=69, missed=1))
        with self.assertRaises(RuntimeError):
            validate(data | dict(same_ok=68), "clustered", dict(offered=70, ok=69, missed=1))

    def test_writer_totals_must_be_feasible_for_each_group(self):
        # The first group serves no reads, the rest serve all of theirs.
        data = dict(profile="spread", cycles=5, same=10, same_ok=8, offered=[14] * 5, ok=[0] + [14] * 4)
        row = dict(offered=70, ok=56, missed=14)
        validate(data, "spread", row)
        for n in (7, 9):
            with self.assertRaises(RuntimeError):
                validate(data | dict(same_ok=n), "spread", row)

    def test_lock_categories_preserve_legacy_totals(self):
        db = MagicMock()
        db.execute.return_value = [(k,) for k in LOCKS] + [("sync",)]
        self.assertEqual(activity(db, 4), ["lock"] * 3 + ["sync"])
        sample = activity(db, 4, detail=True)
        stats = aggregate([READ], [sample], [1], 4, groups={})
        self.assertEqual(stats["locks"], dict.fromkeys(LOCKS, 1))
        self.assertEqual(stats["activity"]["lock"], 3)
        self.assertEqual(stats["activity"]["sync"], 1)
        self.assertEqual(stats["activity"]["all_busy"], 1)
        self.assertEqual(stats["activity"]["all_sync"], 0)

    def test_only_numbered_instrumented_delayed_pool_runs(self):
        with patch("ci_rehearsals.subprocess.run") as launch:
            for delta in (dict(group_profile="hot"), dict(leg=None), dict(link_ms=0),
                          dict(read_wait=False), dict(pool_size=None), dict(generator="shared")):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", **(OPTIONS | delta))
            launch.assert_not_called()

    def test_profile_requires_explicit_opt_in(self):
        with patch.dict("os.environ", SL_GROUP_PROFILE="spread"), patch("ci_rehearsals.subprocess.run") as launch:
            launch.return_value.stdout = pool_log("1-10-4")
            with patch("builtins.print"):
                run(".", "selective-admission", **(OPTIONS | dict(group_profile=None)))
            self.assertNotIn("SL_GROUP_PROFILE", launch.call_args.kwargs["env"])
            launch.return_value.stdout = group_log(ORDER[0])
            with patch("builtins.print"):
                run(".", "selective-admission", **OPTIONS)
            self.assertEqual(launch.call_args.kwargs["env"]["SL_GROUP_PROFILE"], "clustered")
            self.assertIn("--clean", launch.call_args.args[0])


class GroupReportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logs = [group_log(label) for label in ORDER]

    def reject(self, logs):
        out = StringIO()
        with self.assertRaises(RuntimeError):
            export(StringIO("".join(logs)), out, compare_groups=True)
        self.assertEqual(out.getvalue(), "")

    def test_counterbalanced_pairs(self):
        legs = [group_profiles(i) for i in range(1, 5)]
        self.assertEqual([f"{i}-{n}-{p}" for i, leg in enumerate(legs, 1) for _, n, p in leg], ORDER)
        for column in zip(*legs):
            self.assertEqual(len(set(column)), 4)
        for i, j in ((0, 3), (1, 2)):
            self.assertEqual(legs[i], legs[j][::-1])

    def test_complete_comparison(self):
        output = StringIO()
        export(StringIO("".join(self.logs)), output, compare_groups=True)
        rows = list(DictReader(StringIO(output.getvalue())))
        self.assertEqual(Counter((r["pool_size"], r["group_profile"]) for r in rows),
                         {(size, p): 64 for size in ("2", "4") for p in PROFILES})
        self.assertEqual(sum(int(r["all_offered"]) for r in rows), 281600)
        for r in rows:
            self.assertEqual(r["rtt_ms"], "10")
            self.assertEqual(int(r["offered_per_group"]) * 5, int(r["offered"]))
            self.assertEqual(sum(int(r["pg_" + k]) for k in LOCKS), int(r["pg_lock"]))
            self.assertEqual(int(r["writer_group_offered"]),
                             int(r["cycles"]) * (14 if r["group_profile"] == "clustered" else 2))

    def test_missing_duplicate_swapped_or_extra_profiles(self):
        self.reject(self.logs[:-1])
        self.reject(self.logs[:1] + self.logs)
        self.reject(self.logs[:2][::-1] + self.logs[2:])
        self.reject(self.logs + self.logs[-1:])

    def test_legacy_and_group_runs_are_distinct(self):
        self.reject([pool_log("1-10-4")] + self.logs[1:])
        with self.assertRaises(RuntimeError):
            reports(self.logs[0], True, **(OPTIONS | dict(group_profile=None)))
        with self.assertRaises(ValueError):
            export(StringIO(), StringIO(), compare_pools=True, compare_groups=True)

    def test_bad_lock_evidence_or_group_counts_reject_whole_export(self):
        for key, value in (("lock_tuple", "28"), ("lock_tuple", "true"), ("lock_other", "-1"), ("same_ok", "0")):
            lines = self.logs[-1].splitlines()
            prefix, payload = lines[7].split(" ", 1)
            data = json.loads(payload)
            info = data["phases"]["recovery"]["read"]["read_wait"]
            info["locks" if key.startswith("lock") else "groups"][key] = json.loads(value)
            lines[7] = prefix + " " + json.dumps(data)
            self.reject(self.logs[:-1] + ["\n".join(lines) + "\n"])
