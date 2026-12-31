"""Private two/four connection crossover and checkout evidence for #54-BR."""
from collections import Counter
import csv
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import MagicMock, patch

from ci_rehearsals import run
from read_control import blocked
from read_wait import activity, aggregate, validate, validate_pool
from read_wait_report import account_metrics, export, profiles
from service_objectives import reports
from test_read_wait import READ, log, row

ORDER = """1-10-4 1-10-2 1-0-2 1-0-4 2-0-2 2-0-4 2-10-4 2-10-2
           3-10-2 3-10-4 3-0-4 3-0-2 4-0-4 4-0-2 4-10-2 4-10-4""".split()


def control(size, registry="witness"):
    return dict(size=size, registry=registry, spare_ms=1, full_ms=251, page_min_ms=273, released_ms=2)


def pool_log(label):
    leg, delay, size = map(int, label.split("-"))
    lines = log(delay, leg).splitlines()
    for i in range(4):
        prefix, payload = lines[i].split(" ", 1)
        lines[i] = prefix + " " + json.dumps(json.loads(payload) | dict(pool_size=size, active_peak=size))
    for i in range(4, 8):
        prefix, payload = lines[i].split(" ", 1)
        data = json.loads(payload)
        data["pool"] = control(size, data["registry"])
        for ops in data["phases"].values():
            sample = ops["read"]["read_wait"]
            sample["activity"] = dict(n=1000, all_busy=250, all_sync=100, idle=size * 750,
                                      transaction=0, sync=size * 100, lock=150, other=150 * (size - 1))
        lines[i] = prefix + " " + json.dumps(data)
    return "\n".join(lines) + "\n"


class SizingTests(TestCase):
    def test_require_instrumented_reserved_numbered_runs(self):
        with patch("ci_rehearsals.subprocess.run") as launch:
            for opts in ({}, dict(leg=1, link_ms=0, generator="reserved"), dict(read_control=True),
                         dict(leg=1, link_ms=10, generator="shared", read_wait=True)):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", pool_size=4, **opts)
            for size in (True, 1, 3, 5, "4", 2.0):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", leg=2, link_ms=10, generator="reserved",
                        read_wait=True, pool_size=size)
            launch.assert_not_called()

    def test_inherited_size_cannot_change_ordinary_runs(self):
        with patch.dict("os.environ", SL_READ_POOL_SIZE="4"), patch("ci_rehearsals.subprocess.run") as launch:
            launch.return_value.stdout = ""
            with self.assertRaises(RuntimeError):
                run(".", "selective-admission")
            self.assertNotIn("SL_READ_POOL_SIZE", launch.call_args.kwargs["env"])

    def test_explicit_limit_reaches_only_clean_lab_command(self):
        with patch("ci_rehearsals.subprocess.run") as launch:
            launch.return_value.stdout = pool_log("1-10-4")
            with patch("builtins.print"):
                run(".", "selective-admission", leg=1, link_ms=10, generator="reserved", read_wait=True, pool_size=4)
            self.assertEqual(launch.call_args.kwargs["env"]["SL_READ_POOL_SIZE"], "4")
            self.assertIn("--clean", launch.call_args.args[0])

    def test_all_sessions_must_actually_be_open(self):
        db = MagicMock()
        db.execute.return_value = [("sync",), ("idle",), ("transaction",), ("lock",)]
        self.assertEqual(activity(db, 4), ["sync", "idle", "transaction", "lock"])
        with self.assertRaises(RuntimeError):
            activity(db, 2)
        db.execute.return_value = [("idle",)] * 3
        with self.assertRaises(RuntimeError):
            activity(db, 4)

    def test_full_control_requires_four_matching_blockers(self):
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = (4,)
        with patch("read_control.activity", return_value=["lock"] * 4) as observe:
            blocked(db, 101, 4, 4)
            observe.assert_called_once_with(db, 4)
        with patch("read_control.activity", return_value=["lock"] * 3 + ["sync"]), \
                patch("read_control.monotonic", side_effect=[0, 0, 3]), self.assertRaises(RuntimeError):
            blocked(db, 101, 4, 4)

    def test_controls_reject_wrong_capacity_and_unobserved_contention(self):
        for changes in (dict(size=2), dict(size=4.0), dict(registry="receipts"), dict(spare_ms=200),
                        dict(released_ms=True), dict(full_ms=199), dict(page_min_ms=199),
                        dict(full_ms=float("inf")), dict(pid=4)):
            with self.subTest(changes=changes), self.assertRaises(RuntimeError):
                validate_pool(control(4) | changes, "witness", 4)

    def test_mixed_states_are_not_full_pool_sync(self):
        states = [["sync", "sync", "sync", "idle"], ["lock", "sync", "transaction", "other"],
                  ["sync"] * 4, ["idle"] * 4] * 250
        data = row()
        data["read_wait"] = aggregate([READ] * 20, states, [1] * 84, 4)
        validate(data, 20, 4)
        self.assertEqual(data["read_wait"]["activity"],
                         dict(n=1000, idle=1250, transaction=250, sync=2000, lock=250, other=250,
                              all_busy=500, all_sync=250))
        with self.assertRaises(RuntimeError):
            validate(data, 20, 2)

    def test_reject_impossible_full_pool_counts(self):
        for changes in (dict(all_busy=499), dict(all_busy=1000), dict(all_sync=501),
                        dict(all_sync=0, sync=3001, idle=999, all_busy=501), dict(idle=True)):
            data = row()
            info = aggregate([READ] * 20, [["idle"] * 4, ["sync"] * 4] * 500, [2] * 84, 4)
            info["activity"].update(changes)
            data["read_wait"] = info
            with self.subTest(changes=changes), self.assertRaises(RuntimeError):
                validate(data, 20, 4)

    def test_deletion_misses_are_not_counted_as_rejections(self):
        metrics = dict(offered=120, ok=91, missed=4, target="observe", first_ms=200, refused=25, p99=300,
                       reasons={"proxy.full": 8, "server.queue.local": 17})
        out = account_metrics(dict.fromkeys(("cancel", "status", "session"), metrics))
        self.assertEqual((out["cancel_missed"], out["cancel_proxy_503"], out["cancel_vapor_503"]), (4, 8, 17))


class PoolReportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logs = [pool_log(label) for label in ORDER]

    def reject(self, logs):
        out = StringIO()
        with self.assertRaises(RuntimeError):
            export(StringIO("".join(logs)), out, compare_pools=True)
        self.assertEqual(out.getvalue(), "")

    def test_balanced_adjacent_pairs(self):
        orders = [profiles(i, True) for i in range(1, 5)]
        self.assertEqual([f"{i}-{ms}-{size}" for i, group in enumerate(orders, 1) for ms, size in group], ORDER)
        for column in zip(*orders):
            self.assertEqual(len(set(column)), 4)
        for i, j in ((0, 3), (1, 2)):
            self.assertEqual(orders[i], orders[j][::-1])

    def test_all_profiles_reconcile(self):
        out = StringIO()
        export(StringIO("".join(self.logs)), out, compare_pools=True)
        rows = list(csv.DictReader(StringIO(out.getvalue())))
        self.assertEqual(len(rows), 256)
        self.assertEqual(Counter((r["pool_size"], r["rtt_ms"]) for r in rows),
                         {(size, ms): 64 for size in ("2", "4") for ms in ("0", "10")})
        self.assertEqual(sum(int(r["all_offered"]) for r in rows), 281600)
        self.assertEqual(sum(int(r["offered"]) for r in rows), 197120)
        self.assertEqual(sum(int(r["cancel_offered"]) for r in rows if r["phase"] == "stress"), 7680)
        self.assertTrue(all(r["recovered_2s"] == "1" for r in rows))

    def test_reject_missing_duplicate_or_reversed_runs(self):
        self.reject(self.logs[:-1])
        self.reject(self.logs + self.logs[:1])
        self.reject(self.logs[:2][::-1] + self.logs[2:])
        self.reject(self.logs[:1] * 2 + self.logs[2:])

    def test_legacy_and_paired_reports_cannot_be_mixed(self):
        self.reject([log(10, 1)] + self.logs[1:])
        with self.assertRaises(RuntimeError):
            reports(self.logs[0], True, leg=1, link_ms=10, generator="reserved", read_wait=True)

    def test_require_the_declared_limit_in_both_mixed_reports(self):
        for i in (0, 3):
            lines = self.logs[0].splitlines()
            lines[i] = lines[i].replace('"pool_size": 4', '"pool_size": 2')
            self.reject(["\n".join(lines) + "\n"] + self.logs[1:])

    def test_peak_cannot_exceed_the_explicit_limit(self):
        for i, size in enumerate((4, 2)):
            changed = self.logs[i].replace(f'"active_peak": {size}', f'"active_peak": {size + 1}', 1)
            self.reject(self.logs[:i] + [changed] + self.logs[i + 1:])

    def test_reject_conflicting_observations_within_one_lab(self):
        self.reject([self.logs[0].replace('"full_ms": 251', '"full_ms": 290', 1)] + self.logs[1:])

    def test_bad_last_control_or_marker_never_emits_partial_results(self):
        self.reject(self.logs[:-1] + [self.logs[-1].replace('"size": 4', '"size": 2', 1)])
        self.reject(self.logs[:-1] + [self.logs[-1].rstrip().rsplit("\n", 1)[0]])
