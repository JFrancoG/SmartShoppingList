"""Reconcile synthetic lost responses and external confirmations on a protected writer."""
import os
import sys

from archive import Blocked, private, publish, require
from network_partition import confirm_read_only, events
from origin_loss import connect, control, laboratory, receipt
from reconcile import fingerprint, inventory
from redundancy import SYNC, validate_stream
from witness import identity, wait_until


def check_state(db, root, settled):
    events(db)
    receipt(db, private(root / "client-receipt").read_text())
    receipt(db, private(root / "protected-receipt").read_text(), "Avena")
    names = ["Arroz", "Avena", "Sal"] + (["Pimienta"] if settled else [])
    rows = db.execute("""
        SELECT i.name FROM mutation_receipts r JOIN rehearsal_control c ON c.id = r.user_id
        JOIN items i ON i.id = (r.body::jsonb->'items'->0->>'id')::uuid AND i.group_id = r.group_id
        WHERE r.operation_type = 'addItems' AND r.status = 201 AND i.status = 'pending'
    """).fetchall()
    require(sorted(name for name, in rows) == sorted(names) and db.execute("""
        SELECT (SELECT count(*) FROM items), (SELECT count(*) FROM mutation_receipts WHERE operation_type = 'addItems')
    """).fetchone() == (3 + len(names), len(names)), "unexpected shopping results")

    require(db.execute("""
        SELECT count(*), count(*) FILTER (WHERE state = 'completed' AND apple_outcome = 'confirmed'
                    AND completed_at IS NOT NULL),
               count(*) FILTER (WHERE state = 'data_deleted' AND apple_outcome IS NULL
                    AND completed_at IS NULL AND next_attempt_at > clock_timestamp()),
               bool_and(user_id IS NULL AND data_deleted_at IS NOT NULL AND lease_id IS NULL
                    AND lease_until IS NULL AND NOT apple_requires_manual),
               (SELECT count(*) FROM account_deletion_tokens),
               (SELECT count(*) FROM account_deletion_tokens t JOIN account_deletion_jobs j ON j.id = t.job_id
                    WHERE j.state = 'data_deleted')
        FROM account_deletion_jobs
    """).fetchone() == ((2, 2, 0, True, 0, 0) if settled else (2, 1, 1, True, 1, 1)),
            "unexpected revocation checkpoint")

    check_subscription(db, settled)


def check_subscription(db, settled):
    # The uncertainty flag records history. Only completion can release the entitlement.
    jobs = db.execute("""
        SELECT j.state, j.completed_at IS NOT NULL, s.user_id IS NOT DISTINCT FROM c.id,
               s.user_id IS NULL, s.detached_at IS NULL
        FROM subscription_recovery_jobs j JOIN app_store_subscriptions s USING (environment,original_transaction_id)
        CROSS JOIN rehearsal_control c WHERE j.environment = 'Production' AND j.original_transaction_id = '700000'
            AND j.user_id = c.id AND j.has_uncertain_update AND NOT j.request_in_flight
    """).fetchall()
    require(jobs == [("completed" if settled else "reserved", settled, settled, not settled, settled)],
            "unexpected subscription checkpoint")
    totals = db.execute("""
        SELECT (SELECT count(*) FROM subscription_recovery_jobs), (SELECT count(*) FROM app_store_subscriptions),
               (SELECT count(*) FROM app_store_transactions), (SELECT count(*) FROM account_premium_access),
               (SELECT count(*) FROM app_store_notifications)
    """).fetchone()
    require(totals == (1, 1, 2, int(settled), int(settled)), "unexpected commercial records")
    transactions = db.execute("""
        SELECT transaction_id, t.user_id IS NOT DISTINCT FROM c.id, t.user_id IS NULL
        FROM app_store_transactions t CROSS JOIN rehearsal_control c
        WHERE environment = 'Production' AND original_transaction_id = '700000' ORDER BY transaction_id
    """).fetchall()
    require(transactions == [(item, settled, not settled) for item in ("700001", "700002")],
            "unexpected transaction owner")
    if settled:
        require(db.execute("""
            SELECT premium_until > now() AND verification_environment = 'Production'
                AND EXISTS (SELECT FROM app_store_notifications WHERE environment = 'Production')
            FROM account_premium_access a JOIN rehearsal_control c ON c.id = a.user_id
        """).fetchall() == [(True,)], "missing premium or notification")


def checkpoint(root, boot, settled):
    replica = private(root / "replacement.pin").read_bytes()
    with connect(root / "target") as writer, connect(root / "replacement") as standby:
        wait_until(writer, SYNC)
        require(identity(writer) == boot and identity(standby) == replica, "unexpected instance")
        validate_stream(root, writer, standby, replica)
        confirm_read_only(standby)
        check_state(writer, root, settled)
        actual = inventory(writer)
        require(inventory(standby) == actual, "standby drift")
        return fingerprint(actual)


def restart(root):
    target = root / "target"
    boot = private(root / "resumed.pin").read_bytes()
    pending = checkpoint(root, boot, False)
    control(target, "restart")
    with connect(target) as writer:
        new = identity(writer)
    require(new != boot and new.split(b"/")[0] == boot.split(b"/")[0], "wrong writer restart")
    require(checkpoint(root, new, False) == pending, "pending results changed")
    publish(root / "outcomes-boot", new)
    print("PASS outcomes, committed and rolled-back operations with pending Apple effects after restart", flush=True)


def settled(root):
    state = checkpoint(root, private(root / "outcomes-boot").read_bytes(), True)
    publish(root / "settled.pin", state)
    print("PASS outcomes, receipts reconciled, revocations confirmed and single subscription owner", flush=True)


def verify(root):
    state = checkpoint(root, private(root / "outcomes-boot").read_bytes(), True)
    require(state == private(root / "settled.pin").read_bytes(), "reconciliation drift")
    publish(root / "outcomes-verified", b"ok")


if __name__ == "__main__":
    phases = {"outcomes-pending": restart, "outcomes-settled": settled, "outcomes-verify": verify}
    if len(sys.argv) != 2 or sys.argv[1] not in phases:
        sys.exit("Unknown reconciliation phase")
    try:
        root = laboratory("SL_OUTCOMES")
        require(os.environ.get("SL_REDUNDANCY") == "1", "missing redundancy")
        for directory in ("source", "replacement"):
            private(root / directory, directory=True)
        for marker in ("redundancy", "redundancy-verified"):
            private(root / marker)
        phases[sys.argv[1]](root)
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Reconciliation blocked at {sys.argv[1]} ({label})")
