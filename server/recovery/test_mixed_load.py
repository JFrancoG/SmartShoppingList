"""Policy races on a private HTTP socket and negative controls for mixed-load evidence."""
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event
from time import monotonic
import unittest
from uuid import uuid4

from mixed_load import MeteredRoute
from mixed_reports import mixed_reports
from test_traffic_readiness import upstream


class MixedRouteTests(unittest.TestCase):
    def setUp(self):
        host, _ = self.enterContext(upstream(str(uuid4()).upper()))
        self.path = host.path

    def prime(self, mode):
        route = MeteredRoute(self.path, mode)
        self.assertFalse(route.poll())
        self.assertTrue(route.poll())
        return route

    def test_request_mode_checks_each_forward(self):
        route = self.prime("request")
        self.assertTrue(route.poll(request=True))
        self.assertTrue(route.poll(request=True))
        self.assertEqual((route.successes, route.forwarded), (4, 2))

    def test_cached_reads_neither_probe_nor_extend_the_grant(self):
        route = self.prime("periodic")
        until = route.until
        self.assertTrue(route.poll(request=True))
        self.assertTrue(route.poll(request=True))
        self.assertEqual((route.successes, route.forwarded), (2, 2))
        self.assertEqual(route.until, until)

    def test_expired_cache_requires_two_new_observations(self):
        route = self.prime("periodic")
        route.until = monotonic()
        self.assertFalse(route.poll(request=True))
        self.assertFalse(route.poll())
        self.assertFalse(route.poll(request=True))
        self.assertTrue(route.poll())
        self.assertTrue(route.poll(request=True))
        self.assertEqual(route.forwarded, 1)

    def test_withdrawal_invalidates_a_probe_already_in_flight(self):
        route = self.prime("periodic")
        arrived, release = Event(), Event()
        sample = route.sample

        def held():
            result = sample()
            arrived.set()
            release.wait(2)
            return result

        route.sample = held
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(route.poll)
            try:
                self.assertTrue(arrived.wait(1))
                route.withdraw()
                self.assertFalse(route.poll(request=True))
            finally:
                release.set()
            self.assertFalse(pending.result(timeout=1))
        self.assertFalse(route.poll())
        self.assertTrue(route.poll())

    def test_lost_socket_withdraws_both_policies(self):
        for mode in ("periodic", "request"):
            with self.subTest(mode=mode):
                route = self.prime(mode)
                route.path = self.path.with_name("absent.sock")
                self.assertFalse(route.poll(request=mode == "request"))
                self.assertFalse(route.poll(request=True))
                self.assertEqual(route.forwarded, 0)


def series(n):
    return dict(n=n, min=1, p50=2, p95=4, max=6)


def row(registry, mode):
    return dict(registry=registry, mode=mode, ok=series(20), refused=series(60), writes=series(20),
                proxy_503=60, vapor_503=0, probes=series(22), ready=20, active_peak=2,
                observations=100, window_ms=2000, http_per_s=40, ok_per_s=10,
                offline_ms=62, busy_ms=56, reopen_ms=30)


def reports(rows):
    return mixed_reports("\n".join("MIXED_LOAD " + json.dumps(item) for item in rows))


class MixedReportTests(unittest.TestCase):
    def setUp(self):
        self.rows = [row("witness", "request"), row("witness", "periodic"),
                     row("receipts", "request"), row("receipts", "periodic")]

    def reject(self, **changes):
        with self.assertRaises(RuntimeError):
            reports([self.rows[0] | changes, *self.rows[1:]])

    def test_preserve_both_sources_of_rejections(self):
        self.rows[1].update(proxy_503=45, vapor_503=15)
        result = reports(self.rows)
        self.assertEqual(len(result), 4)
        self.assertEqual(json.loads(result[1].removeprefix("MIXED_LOAD ")), self.rows[1])

    def test_reject_missing_duplicate_or_reordered_cases(self):
        for rows in (self.rows[:3], self.rows + self.rows[:1], self.rows[::-1], self.rows[:2] * 2):
            with self.assertRaises(RuntimeError):
                reports(rows)

    def test_reject_private_fields_including_in_distributions(self):
        self.reject(token="unexpected")
        self.reject(ok=series(20) | dict(account=1))

    def test_reject_lost_or_misattributed_requests(self):
        self.reject(ok=series(19))
        self.reject(refused=None)
        self.reject(vapor_503=1)
        self.reject(proxy_503=59, vapor_503=1)

    def test_reject_incomplete_writes_or_sampling(self):
        self.reject(writes=series(19))
        self.reject(observations=19)
        self.reject(active_peak=3)

    def test_reject_missing_probe_coverage(self):
        self.reject(ready=0)
        self.reject(ready=23)
        self.reject(probes=series(19))

    def test_reject_misleading_rates(self):
        self.reject(window_ms=1500)
        self.reject(ok_per_s=40)
        self.reject(http_per_s=10)

    def test_reject_inverted_distributions(self):
        self.reject(writes=series(20) | dict(p95=1))
        self.reject(probes=series(22) | dict(max=3))

    def test_reject_invalid_numbers(self):
        for value in (True, -1, 0, "4", None, float("inf"), float("nan")):
            with self.subTest(value=value):
                self.reject(offline_ms=value)
                self.reject(ok=series(20) | dict(min=value))

    def test_reject_missed_deadlines(self):
        self.reject(offline_ms=1000)
        self.reject(busy_ms=1000)
        self.reject(reopen_ms=1000)
        self.reject(refused=series(60) | dict(max=5000))
