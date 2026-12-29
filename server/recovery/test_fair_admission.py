"""Fair waiting, withdrawal races and bounded aggregate evidence on the private proxy."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic
import json
import unittest
from uuid import uuid4

from fair_admission import FairRoute, wait_queue
from http_deletions import receive
from mixed_reports import mixed_reports
from readiness_proxy import router
from test_mixed_load import row, series
from test_traffic_readiness import upstream


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.epoch = str(uuid4()).upper()
        self.route = FairRoute(None)
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=3))
        self.order = []
        self.open()

    def open(self):
        with self.route.changed:
            now = monotonic()
            self.assertFalse(self.route.observe(self.epoch, now, now))
            self.assertTrue(self.route.observe(self.epoch, now, now))

    def use(self, op):
        with self.route.slot(op) as admitted:
            if admitted:
                self.order.append(op)
            return admitted

    def enqueue(self, *ops):
        futures = []
        for i, op in enumerate(ops):
            futures.append(self.pool.submit(self.use, op))
            wait_queue(self.route, *ops[:i + 1])
        return futures

    def test_reads_cannot_borrow_the_mutation_slots_or_cut_in_line(self):
        with self.route.slot("status") as held:
            self.assertTrue(held)
            futures = self.enqueue("status", "cancel", "submit")
            for op in ("status", "cancel", "submit"):
                self.assertFalse(self.use(op))
            self.assertTrue(self.use("session"))
            self.assertEqual(self.route.forwarded, 2)
        self.assertTrue(all(f.result(timeout=2) for f in futures))
        self.assertEqual(self.order, ["session", "status", "cancel", "submit"])
        self.assertEqual(self.route.forwarded, 5)

    def test_mutations_do_not_starve_older_reads(self):
        with self.route.slot("submit"):
            futures = self.enqueue("submit", "status", "cancel")
        self.assertTrue(all(f.result(timeout=2) for f in futures))
        self.assertEqual(self.order, ["submit", "status", "cancel"])

    def test_reopening_immediately_does_not_revive_waiters(self):
        with self.route.slot("status"):
            futures = self.enqueue("cancel", "submit")
            with self.route.changed:
                self.route.observe(None, 0, 0)
                now = monotonic()
                self.route.observe(self.epoch, now, now)
                self.assertTrue(self.route.observe(self.epoch, now, now))
            self.assertEqual([f.result(timeout=1) for f in futures], [False, False])
        self.assertEqual(self.order, [])
        self.assertEqual(self.route.forwarded, 1)
        self.assertTrue(self.use("cancel"))

    def test_epoch_replacement_discards_every_waiter(self):
        with self.route.slot("cancel"):
            futures = self.enqueue("status", "submit")
            with self.route.changed:
                now = monotonic()
                self.assertFalse(self.route.observe("replacement", now, now))
            self.assertEqual([f.result(timeout=1) for f in futures], [False, False])
        self.assertFalse(self.use("submit"))
        self.assertFalse(self.route.queue)

    def test_expired_grant_stops_waiters_before_dispatch(self):
        with self.route.slot("status"):
            pending, = self.enqueue("submit")
            with self.route.changed:
                self.route.until = monotonic()
                self.route.changed.notify_all()
            self.assertFalse(pending.result(timeout=1))
        self.assertFalse(self.route.open)
        self.assertEqual(self.route.diagnostics.withdrawals, {"expired": 1})
        self.assertEqual(self.route.forwarded, 1)

    def test_timeout_removes_waiters_and_keeps_fresh_route(self):
        with self.route.slot("status"):
            start = monotonic()
            futures = self.enqueue("submit", "cancel")
            with self.route.changed:
                self.route.until = start + 3
            self.assertEqual([f.result(timeout=2) for f in futures], [False, False])
            self.assertGreaterEqual(monotonic() - start, 1)
        self.assertEqual(self.route.diagnostics.proxy, {"submit.timeout": 1, "cancel.timeout": 1})
        self.assertEqual(self.order, [])
        self.assertTrue(self.use("submit"))

    def test_exception_releases_permit(self):
        with self.assertRaisesRegex(RuntimeError, "aborted"):
            with self.route.slot("cancel"):
                raise RuntimeError("aborted")
        self.assertIsNone(self.route.active)
        self.assertTrue(self.use("status"))

    def test_connection_loss_does_not_retry_or_admit_a_waiting_write(self):
        entered, close = Event(), Event()

        def drop(host):
            entered.set()
            close.wait(2)

        with upstream(self.epoch, reply=drop) as (host, posts), router(host, FairRoute(host.path)) as (edge, gate):
            self.assertFalse(gate.poll())
            self.assertTrue(gate.poll())
            with edge.send("deletions", body={}) as client:
                self.assertTrue(entered.wait(1))
                with edge.send("deletions/cancel", body={}) as waiter:
                    try:
                        wait_queue(gate, "cancel")
                    finally:
                        close.set()
                    receive(client, 503)
                    receive(waiter, 503)
            self.assertEqual(gate.diagnostics.proxy, {"cancel.withdrawn": 1})
            self.assertEqual(posts, [b"{}"])
            self.assertTrue(gate.lost_reply)
            self.assertFalse(gate.open)
            self.assertIsNone(gate.active)


def reports(*rows):
    output = "\n".join("FAIR_ADMISSION " + json.dumps(item) for item in rows)
    return mixed_reports(output, fair=True)


def fair_row(registry):
    data = row(registry, "fair")
    for key in ("offline_ms", "busy_ms", "reopen_ms"):
        del data[key]
    return data | dict(
        ok=series(62), refused=series(18), proxy_503=18, ok_per_s=31, local_503=0,
        clients_ok=[18, 12, 14, 18], peak=2, waited={"status": 12, "cancel": 7},
        resumed={"status": 11, "cancel": 7}, max_wait_ms=20, submission_wait_ms=4,
        expiry_ms=1005, cycle_ms=72, diagnostics=dict(
            closed_ms=113, longest_ms=113, closed_end=False, probes={"mutation": 2},
            withdrawals={"probe_mutation": 1}, server={}, decisions={},
            proxy={"session.probe_mutation": 2, "status.probe_mutation": 4,
                   "cancel.probe_mutation": 2, "status.full": 9, "status.withdrawn": 1}))


class FairEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.first, self.second = fair_row("witness"), fair_row("receipts")
        self.assertEqual(len(reports(self.first, self.second)), 2)

    def reject(self, **changes):
        with self.assertRaises(RuntimeError):
            reports(self.first | changes, self.second)

    def test_both_registries_required_in_order(self):
        for rows in ((self.first,), (self.second, self.first), (self.first, self.first), ()):
            with self.assertRaises(RuntimeError):
                reports(*rows)
        self.reject(mode="selective")

    def test_waiters_must_resume_or_have_a_measured_refusal(self):
        self.reject(resumed={"status": 12, "cancel": 7})
        self.reject(waited={"status": 13, "cancel": 7})
        self.reject(waited={"status": 12, "cancel": 21}, resumed={"status": 11, "cancel": 21})

    def test_session_and_submit_do_not_wait_in_the_mixed_bursts(self):
        for key in ("session", "submit", "unexpected"):
            self.reject(waited={"status": 12, "cancel": 7, key: 1})

    def test_reject_impossible_peak_or_wait(self):
        for peak in (0, 3, -1, True, 1.5):
            self.reject(peak=peak)
        for key in ("submission_wait_ms", "max_wait_ms"):
            for value in (0, True, 1000, float("nan")):
                self.reject(**{key: value})

    def test_controls_cannot_be_omitted_or_replaced_by_fast_refusals(self):
        for value in (999.99, 2000, float("inf")):
            self.reject(expiry_ms=value)
        self.reject(cycle_ms=0)
        self.reject(cycle_ms=5000)
        self.reject(submission_wait_ms=None)

    def test_private_status_overflow_cannot_be_charged_to_vapor(self):
        diag = self.first["diagnostics"].copy()
        diag.update(server={"status.queue.local": 1}, decisions={"local": 1},
                    proxy=diag["proxy"] | {"status.full": 8})
        self.reject(proxy_503=17, vapor_503=1, local_503=1, diagnostics=diag)

    def test_only_aggregate_evidence_is_accepted(self):
        self.reject(receipt="private")
        self.reject(diagnostics=self.first["diagnostics"] | {"operationId": "private"})
        self.reject(waited={"status": True, "cancel": 7})
