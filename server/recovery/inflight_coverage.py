"""Withdraw one verified sender while the promoted Vapor host is handling real requests."""
from contextlib import ExitStack
import select
import time
from uuid import UUID

from archive import publish, require
from coordinated_retention import live
from http_deletions import check_status, receive, wait_for_receipt_lock
from interrupted_deletion import WAITER, wait_signal
import joint_handoff as handoff
from receipt_continuity import READY
from receipt_recovery import bind_grant
from rehearse_wal import denied
import witness


def check_rotation(previous, current, lost):
    require(lost in (handoff.WITNESS, handoff.RECEIPTS), "unknown subscriber")
    require(len(previous) == len(current) == 4 and None not in previous + current, "incomplete sender pair")
    witness_changed = previous[:2] != current[:2]
    receipts_changed = previous[2:] != current[2:]
    require((witness_changed, receipts_changed) == (lost == handoff.WITNESS, lost == handoff.RECEIPTS),
            "unexpected sender change")


def check_prepared(rows, operation, challenge):
    require(rows == [(operation, "prepared", None, challenge, None, True)], "challenge consumed or replaced")


def quiet(client):
    require(not select.select([client.sock], [], [], 0)[0], "premature HTTP reply")


def release(control, phase, client):
    quiet(client)
    start = time.monotonic()
    publish(control / ("resume-" + phase), b"resume")
    receive(client, 503)
    require(time.monotonic() - start < 5, "late coverage refusal")


class Inflight:
    def __init__(self, http, db, sub, store):
        self.http = http
        self.control = http.control
        self.root = self.control.parent
        self.db = db
        self.sub = sub
        self.store = store

    def disconnect(self, lost):
        self.previous, = self.db.execute("""
            SELECT sender, connected, receipt_pid, receipt_start FROM local_history.admission
        """).fetchall()
        subscriber = self.sub if lost == handoff.WITNESS else self.store
        handoff.disable(subscriber, lost)
        witness.wait_until(self.db, """
            SELECT NOT EXISTS (SELECT FROM local_history.witness_sender)
               AND EXISTS (SELECT FROM local_history.receipt_sender)
        """ if lost == handoff.WITNESS else """
            SELECT EXISTS (SELECT FROM local_history.witness_sender)
               AND NOT EXISTS (SELECT FROM local_history.receipt_sender)
        """)
        handoff.stores(self.root, self.sub, self.store, {handoff.WITNESS, handoff.RECEIPTS} - {lost})
        self.http.first.withheld()
        # Even the already confirmed job cannot be leased while the pair is broken.
        with denied("P5401"):
            self.probe_lease()

    def probe_lease(self):
        # Exercise the worker admission triggers without taking the job from the recovery drill.
        with self.db.transaction(force_rollback=True):
            claimed = self.db.execute("""
                UPDATE account_deletion_jobs SET lease_id = gen_random_uuid(),
                       lease_until = clock_timestamp() + interval '2 minutes'
                WHERE id = (SELECT job FROM local_history.confirmed_jobs WHERE position = 3)
                  AND state = 'accepted' AND lease_id IS NULL
            """)
            require(claimed.rowcount == 1, "confirmed job unavailable")

    def reconnect(self, lost):
        handoff.enable(self.sub if lost == handoff.WITNESS else self.store, lost)
        witness.wait_until(self.db, READY)
        self.http.first.withheld()

    def verify(self, lost, count):
        current = handoff.probe_senders(self.root, self.db, self.sub, self.store)
        check_rotation(self.previous, current, lost)
        live(self.root, self.db, self.sub, self.store, 1, count=count)
        bind_grant(self.db, current)
        self.http.first.sessions(True)

    def prepared(self):
        second = self.http.second
        rows = self.db.execute("""
            SELECT j.id, j.state, j.accepted_at, c.id, c.claimed_at, c.nonce IS NOT NULL
            FROM account_deletion_jobs j JOIN rehearsal_future f ON f.id = j.user_id
            LEFT JOIN account_deletion_challenges c ON c.job_id = j.id
            WHERE f.position = 4
        """).fetchall()
        check_prepared(rows, UUID(second.receipt["operationId"]), UUID(second.payload["challengeId"]))

    def before_claim(self):
        second = self.http.second
        self.prepared()
        with self.http.send("deletions", second.credentials["token"], second.payload, hold="claim") as client:
            wait_signal(self.control / "paused-claim")
            self.disconnect(handoff.RECEIPTS)
            release(self.control, "claim", client)
        self.prepared()
        self.reconnect(handoff.RECEIPTS)
        self.verify(handoff.RECEIPTS, 2)
        check_status(self.http.request("deletions/status", body=second.receipt), second.receipt, "prepared")
        second.sessions(False)
        print("PASS inflight, receipt loss before dispatch preserved the original challenge", flush=True)

    def before_reply(self):
        first = self.http.first
        with ExitStack() as stack:
            held = {}
            for phase, path, token, body in (
                ("status", "deletions/status", None, first.receipt),
                ("cancel", "deletions/cancel", None, first.receipt),
                ("session", "deletion-session-status", first.credentials["token"], {}),
                ("renewed", "deletion-session-status", first.credentials["other"], {}),
            ):
                held[phase] = stack.enter_context(self.http.send(path, token, body, hold=phase))
                wait_signal(self.control / ("paused-" + phase))
            self.disconnect(handoff.WITNESS)
            for phase in ("status", "session"):
                release(self.control, phase, held[phase])
            print("PASS inflight, witness loss withheld private status and session replies", flush=True)
            self.reconnect(handoff.WITNESS)
            release(self.control, "cancel", held["cancel"])
            self.verify(handoff.WITNESS, 2)
            # A fresh request succeeds while an older reply for the same session is still held.
            release(self.control, "renewed", held["renewed"])
        check_status(self.http.request("deletions/status", body=first.receipt), first.receipt, "accepted")
        self.prepared()
        print("PASS inflight, reconnection and readmission could not release stale replies", flush=True)

    def interrupt(self, client):
        wait_for_receipt_lock(self.store)
        self.disconnect(handoff.WITNESS)
        require(self.db.execute("SELECT count(*) " + WAITER).fetchone() == (1,), "commit no longer waiting")
        self.http.interrupt(self.db, self.store, client, covered=False)
        print("PASS inflight, witness lost during synchronous commit without early acceptance", flush=True)

    def reconcile(self):
        self.reconnect(handoff.WITNESS)
        self.verify(handoff.WITNESS, 3)
        self.http.second.withheld()
        print("PASS inflight, verified replacement still required independent job confirmation", flush=True)
