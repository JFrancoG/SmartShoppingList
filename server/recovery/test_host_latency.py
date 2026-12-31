"""Private-link timing, observer isolation and complete evidence for #54-BN."""
from csv import DictReader
from io import StringIO
import json
from pathlib import Path
from socket import socketpair
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from unittest import TestCase
from unittest.mock import MagicMock, patch

from archive import Blocked
from ci_rehearsals import run
from host_latency import combine, main, observe, percentiles, queries
from link_delay import relay
from rearm_comparison import compare_csv, summary
from service_objectives import reports
from test_crossed_rearm import series
from test_service_load import examples, render


def windows(ms=10, *, leg=None):
    rows = series(leg) if leg else examples()
    for row in rows:
        row["latency"] = dict(rtt_ms=ms, direct=percentiles([1] * 100), link=percentiles([1 + ms] * 100),
                              baseline=percentiles([2] * 100), paired=percentiles([ms + 2] * 100),
                              writes=percentiles([ms + 3] * (row["seconds"] * 11)))
    return rows


def block(rows, fast=False):
    for row in rows:
        row["rearm"]["fast"] = fast
    data = render(rows)
    return data.replace("SERVICE_LOAD", "FAST_LOAD") if fast else data


class LinkTests(TestCase):
    def test_round_trip_delays_both_directions_and_preserves_order(self):
        client, left = socketpair()
        right, server = socketpair()
        with client, server, left, right:
            client.settimeout(2)
            server.settimeout(2)
            worker = Thread(target=relay, args=(left, right, 0.01), daemon=True)
            worker.start()
            try:
                start = monotonic()
                client.sendall(b"ab")
                client.sendall(b"cd")
                self.assertEqual(b"".join(server.recv(1) for _ in range(4)), b"abcd")
                arrived = monotonic()
                server.sendall(b"x")
                self.assertEqual(client.recv(1), b"x")
                self.assertGreaterEqual(arrived - start, 0.01)
                self.assertGreaterEqual(monotonic() - arrived, 0.01)
            finally:
                client.close()
                worker.join(2)
            self.assertFalse(worker.is_alive())

    def test_calibration_reverses_order_and_excludes_warmup(self):
        order = []

        def timed(action, db):
            order.append(db)
            return None, 1000 if len(order) <= 20 else db

        with patch("host_latency.measure", side_effect=timed):
            direct, delayed = queries(1, 2)
        self.assertEqual(order, [1, 2, 2, 1] * 55)
        self.assertEqual((direct["n"], delayed["n"], direct["max"], delayed["max"]), (100, 100, 1, 2))

    def test_percentiles_are_nearest_ranks(self):
        self.assertEqual(percentiles(range(100, 0, -1)), dict(n=100, min=1, p50=50, p95=95, p99=99, max=100))

    def test_reject_invalid_profile_before_start(self):
        with patch("ci_rehearsals.subprocess.run") as start:
            for ms in (True, 1, -1, 10.0):
                with self.assertRaises(ValueError):
                    run(".", "selective-admission", link_ms=ms)
            with self.assertRaises(ValueError):
                run(".", "selective-admission", sustained=True, link_ms=10)
            with self.assertRaises(ValueError):
                run(".", "registry-load", link_ms=0)
            start.assert_not_called()

    def test_reject_unlabelled_or_mixed_runs(self):
        with self.assertRaises(RuntimeError):
            reports(block(windows()))
        with self.assertRaises(RuntimeError):
            reports(block(examples()), link_ms=0)
        with self.assertRaises(RuntimeError):
            reports(block(windows(0)), link_ms=10)

    def test_reject_missing_round_trip_on_any_delayed_measurement(self):
        for key in ("link", "paired", "writes"):
            rows = windows()
            rows[0]["latency"][key]["min"] = 9.99
            with self.assertRaises(RuntimeError):
                reports(block(rows), link_ms=10)

    def test_require_complete_finite_samples_and_no_private_fields(self):
        for change in ({"p99": True}, {"p99": float("inf")}, {"p99": 3}, {"n": 99}, {"endpoint": "secret"}):
            rows = windows()
            rows[-1]["latency"]["link"].update(change)
            with self.assertRaises(RuntimeError):
                reports(block(rows), link_ms=10)

    def test_no_csv_for_conflicting_calibrations(self):
        rows = windows()
        rows[-1]["latency"]["baseline"]["max"] = 4
        sink = StringIO()
        with self.assertRaises(RuntimeError):
            compare_csv(block(windows()) + "\n" + block(rows, True), sink, link_ms=10)
        self.assertEqual(sink.getvalue(), "")

    def test_short_p99_must_be_the_maximum(self):
        rows = windows()
        rows[0]["latency"]["writes"]["max"] += 1
        with self.assertRaises(RuntimeError):
            reports(block(rows), link_ms=10)

    def test_control_has_zero_injected_delay_and_real_measurements(self):
        sink = StringIO()
        compare_csv(block(windows(0)) + "\n" + block(windows(0), True), sink, link_ms=0)
        rows = list(DictReader(StringIO(sink.getvalue())))
        self.assertEqual(len(rows), 8)
        self.assertEqual({row["rtt_ms"] for row in rows}, {"0"})
        self.assertEqual({row["writes_n"] for row in rows}, {"11"})

    def test_unobserved_recovery_and_cancel_reasons_remain_visible(self):
        row = windows()[0]
        row["phases"]["recovery"]["status"].update(first_ms=None, ok=0, refused=2)
        row["phases"]["stress"]["cancel"].update(ok=0, refused=6, reasons={"server.queue.local": 6})
        result = summary(row)
        self.assertEqual(result["recovery_all_ms"], "")
        self.assertEqual(result["recovery_missing"], "status")
        self.assertEqual(result["stress_cancel_reasons"], "server.queue.local=6")

    def test_sustained_requires_all_legs_and_writes(self):
        parts = [block(windows(leg=i), i in (2, 3)) for i in range(1, 5)]
        sink = StringIO()
        compare_csv("\n".join(parts), sink, crossed=True, link_ms=10)
        rows = list(DictReader(StringIO(sink.getvalue())))
        self.assertEqual(len(rows), 16)
        self.assertEqual({row["writes_n"] for row in rows}, {"220"})
        with self.assertRaises(RuntimeError):
            compare_csv("\n".join(parts).replace('"n": 220', '"n": 219', 1), StringIO(), crossed=True, link_ms=10)


def observation(registry):
    return dict(profile="observer", registry=registry, setup_ms=percentiles([4] * 5), query_ms=percentiles([2] * 500))


class ObserverTests(TestCase):
    def setUp(self):
        home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {"HOME": str(home)}, clear=True))
        self.config = home / ".sl54bn"
        self.config.mkdir(mode=0o700)
        for file in ("ca.crt", "pgpass"):
            (self.config / file).touch(mode=0o600)
        self.connect = self.enterContext(patch("psycopg.connect"))
        self.db = self.connect.return_value
        self.db.pgconn.ssl_in_use = True
        self.identity = ("sl54bn_witness", "sl54bn_testing", "sl54bn_writer", "on", True)
        self.cursor = MagicMock()
        self.db.execute.side_effect = self.execute
        self.calls = 0

    def execute(self, sql, **options):
        if sql == "SELECT 1":
            self.assertEqual(options, {"prepare": False})
            self.calls += 1
            self.cursor.fetchall.return_value = [(1,)]
        else:
            self.assertIn("transaction_read_only", sql)
            self.cursor.fetchall.return_value = [self.identity]
        return self.cursor

    def test_only_fixed_observer_and_read_only_verified_connections(self):
        result = observe("witness")
        self.assertEqual(self.connect.call_count, 5)
        self.assertEqual(self.calls, 550)
        self.assertEqual((result["setup_ms"]["n"], result["query_ms"]["n"]), (5, 500))
        options = self.connect.call_args.kwargs
        self.assertEqual(options["host"], "writer.sl54bn.test")
        self.assertEqual(options["user"], "sl54bn_witness")
        self.assertEqual(options["sslmode"], "verify-full")
        self.assertEqual(options["channel_binding"], "require")
        self.assertIn("default_transaction_read_only=on", options["options"])
        self.assertNotIn("writer", json.dumps(result))

    def test_no_inherited_target_or_arbitrary_roles(self):
        with patch.dict("os.environ", {"PGHOSTADDR": "127.0.0.1"}), self.assertRaises(RuntimeError):
            observe("witness")
        with self.assertRaises(RuntimeError):
            observe("writer")
        self.connect.assert_not_called()

    def test_no_shared_or_linked_password_file(self):
        path = self.config / "pgpass"
        path.chmod(0o644)
        with self.assertRaises(Blocked):
            observe("receipts")
        path.unlink()
        path.symlink_to(self.config / "ca.crt")
        with self.assertRaises(Blocked):
            observe("receipts")
        self.connect.assert_not_called()

    def test_tls_same_address_wrong_role_database_or_cluster_rejected(self):
        self.db.pgconn.ssl_in_use = False
        with self.assertRaises(RuntimeError):
            observe("witness")
        self.db.pgconn.ssl_in_use = True
        good = self.identity
        for i, bad in enumerate(("sl54bn_receipts", "other", "other", "off", False)):
            self.identity = good[:i] + (bad,) + good[i + 1:]
            with self.assertRaises(RuntimeError):
                observe("witness")
        self.assertEqual(self.calls, 0)

    def test_failure_after_warmup_exports_neither_details_nor_samples(self):
        self.connect.side_effect = [self.db, RuntimeError("private destination")]
        sink = StringIO()
        with patch("sys.argv", ["probe", "--from-test-host", "witness"]), patch("sys.stdout", sink):
            with self.assertRaises(SystemExit) as failure:
                main()
        self.assertEqual(self.calls, 110)
        self.assertNotIn("private", str(failure.exception))
        self.assertEqual(sink.getvalue(), "")

    def test_pair_keeps_both_paths_and_setup_separate(self):
        sink = StringIO()
        combine("\n".join(json.dumps(observation(r)) for r in ("witness", "receipts")), sink)
        rows = list(DictReader(StringIO(sink.getvalue())))
        self.assertEqual([row["n"] for row in rows], ["5", "500", "5", "500"])
        self.assertEqual([row["registry"] for row in rows], ["witness"] * 2 + ["receipts"] * 2)

    def test_no_export_for_missing_duplicated_or_local_observation(self):
        first = json.dumps(observation("witness"))
        other = observation("receipts")
        for second in ("", first, json.dumps(dict(other, profile="local")), json.dumps(dict(other, host="private")),
                       json.dumps(other).replace('"n": 500', '"n": 499'),
                       json.dumps(other).replace('"n": 5,', '"n": 5, "n": 5,')):
            sink = StringIO()
            with self.assertRaises(RuntimeError):
                combine(first + "\n" + second, sink)
            self.assertEqual(sink.getvalue(), "")
