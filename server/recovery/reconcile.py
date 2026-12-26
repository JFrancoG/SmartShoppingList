"""Reconcile one quiescent synthetic cutoff. Never start the restored service or contact Apple."""
import hashlib
import json
import re
import time

from cryptography.exceptions import InvalidTag
from psycopg import sql

from archive import Archives, Blocked, DAY, private, publish, require
from local import state
from witness import check_instance


# Only these transitions are replayable. Any other difference must block the drill.
PROJECTIONS = {
    "app_sessions": "id, user_id, apple_grant_id, revoked_at",
    "group_administration_transfers": "*",
    "mutation_receipts": "*",
    "auth_challenges": "*",
    "account_deletion_jobs": "*",
    "account_deletion_challenges": "*",
    "account_deletion_tokens": "*",
    "deleted_session_receipts": "*",
}


def inventory(db, upgraded=False):
    """Compare every public table, including memberships, shared content and commercial ledgers."""
    tables = db.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
    result = {}
    for (table,) in tables:
        if upgraded and table == "_fluent_migrations":
            # Batch 2 is independently applied on both servers. Its IDs and timestamps are local.
            result[table] = db.execute("""
                SELECT jsonb_agg(CASE WHEN batch = 2 THEN to_jsonb(m) - 'id' - 'created_at' - 'updated_at'
                    ELSE to_jsonb(m) END ORDER BY batch, name) FROM _fluent_migrations m
            """).fetchone()[0]
            continue
        query = sql.SQL("""
            SELECT encode(sha256(convert_to(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t))::text,
                '[]'), 'UTF8')), 'hex') FROM public.{} t
        """).format(sql.Identifier(table))
        result[table] = db.execute(query).fetchone()[0]
    return result


def fingerprint(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).digest()


def capture(db, root, filename, cutoff, *, baseline=None):
    check_instance(db, root / "source")
    with Archives() as store, db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        cursor = state(db)
        require(cutoff == f'{cursor["source"]}:{cursor["last"]}', "different cutoff")
        store.coverage(store.snapshot(filename)[0], cutoff)
        changes = {}
        for table, columns in PROJECTIONS.items():
            # Only fixed identifiers and projections above, never input from the evidence.
            changes[table] = db.execute(f"""
                SELECT coalesce(jsonb_agg(t), '[]')::text FROM (SELECT {columns} FROM {table}) t
            """).fetchone()[0]
        record = dict(snapshot=filename, cutoff=cutoff, time=cursor["time"],
                      inventory=inventory(db, baseline is not None), changes=changes, baseline=baseline)
        path = store.history / "cut.enc"
        store.write(path, record)
        # A deletion cursor alone cannot distinguish two cuts with different session state.
        publish(root / "escrow" / "cut.pin", fingerprint(record))


def evidence(root, filename, cutoff):
    with Archives() as store:
        header, _ = store.snapshot(filename)
        store.coverage(header, cutoff)
        path = store.history / "cut.enc"
        require(path.exists(), "missing evidence")
        pin = private(root / "escrow" / "cut.pin").read_bytes()
        try:
            record, payload = store.read(path)
        except InvalidTag:
            raise Blocked("damaged evidence") from None
        require(fingerprint(record) == pin, "different evidence")
        require(not payload and record["snapshot"] == filename and record["cutoff"] == cutoff,
                "different cutoff")
        require(header["time"] <= record["time"] and 0 <= time.time() - record["time"] < DAY,
                "stale evidence")
        require(set(record["changes"]) == PROJECTIONS.keys(), "incomplete evidence")
        return record


def lock_inventory(db):
    # No other writer may change the state being verified, even in a table we only compare.
    tables = db.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")
    names = sql.SQL(", ").join(sql.Identifier("public", name) for (name,) in tables)
    db.execute(sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE").format(names))


def reconcile(db, record, *, extra_groups=0):
    with db.transaction():
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        db.execute("SET LOCAL lock_timeout = '2s'")
        lock_inventory(db)
        rows = record["changes"]
        db.execute("""
            UPDATE app_sessions s SET revoked_at = r.revoked_at
            FROM jsonb_populate_recordset(NULL::app_sessions, %s) r
            WHERE (s.id,s.user_id,s.apple_grant_id) = (r.id,r.user_id,r.apple_grant_id)
                AND s.revoked_at IS NULL AND r.revoked_at IS NOT NULL
        """, (rows["app_sessions"],))
        db.execute("""
            WITH accepted AS (
                UPDATE group_administration_transfers t
                SET status = 'accepted', resolved_at = r.resolved_at
                FROM jsonb_populate_recordset(NULL::group_administration_transfers, %s) r
                WHERE t.id = r.id AND t.status = 'pending' AND r.status = 'accepted'
                    AND t.resolved_at IS NULL AND r.resolved_at BETWEEN t.created_at AND t.expires_at
                RETURNING t.group_id, t.proposer_user_id, t.recipient_user_id
            )
            UPDATE groups g SET administrator_user_id = a.recipient_user_id FROM accepted a
            JOIN group_memberships m ON (m.group_id,m.user_id) = (a.group_id,a.recipient_user_id)
            WHERE g.id = a.group_id AND g.administrator_user_id = a.proposer_user_id
        """, (rows["group_administration_transfers"],))
        db.execute("""
            INSERT INTO mutation_receipts SELECT * FROM jsonb_populate_recordset(NULL::mutation_receipts, %s)
            ON CONFLICT DO NOTHING
        """, (rows["mutation_receipts"],))
        # Completed reauthentication creates a technical ledger row. Never insert an actionable challenge.
        db.execute("""
            INSERT INTO auth_challenges SELECT * FROM jsonb_populate_recordset(NULL::auth_challenges, %s)
            WHERE nonce IS NULL AND claimed_at IS NOT NULL AND consumed_at IS NOT NULL
                AND login_subject IS NULL AND NOT login_exchange_pending
                AND login_exchange_deadline IS NULL AND login_deletion_job_id IS NULL
            ON CONFLICT DO NOTHING
        """, (rows["auth_challenges"],))
        reconcile_jobs(db, rows)
        db.execute("SET CONSTRAINTS ALL IMMEDIATE")
        baseline = record["baseline"]
        require(inventory(db, baseline is not None) == record["inventory"], "unexplained differences")
        verify(db, baseline, extra_groups=extra_groups)


def reconcile_jobs(db, rows):
    # The purger has already removed both users. Never create another job or repeat a revocation.
    db.execute("""
        UPDATE account_deletion_jobs j SET subject = r.subject, state = r.state,
            accepted_at = r.accepted_at, data_deleted_at = r.data_deleted_at, completed_at = r.completed_at,
            expires_at = r.expires_at, next_attempt_at = r.next_attempt_at, apple_outcome = r.apple_outcome,
            apple_requires_manual = r.apple_requires_manual
        FROM jsonb_populate_recordset(NULL::account_deletion_jobs, %s) r
        WHERE (j.id,j.secret_hash,j.revision) = (r.id,r.secret_hash,r.revision)
            AND j.user_id IS NULL AND j.lease_id IS NULL AND j.lease_until IS NULL
            AND j.state IN ('prepared','accepted') AND r.state IN ('completed','data_deleted')
    """, (rows["account_deletion_jobs"],))
    for table in ("account_deletion_tokens", "account_deletion_challenges"):
        db.execute(f"""DELETE FROM {table} t USING account_deletion_jobs j
            WHERE t.job_id = j.id AND j.state = 'completed'""")
    db.execute("""
        UPDATE account_deletion_challenges c SET nonce = NULL, claimed_at = r.claimed_at
        FROM jsonb_populate_recordset(NULL::account_deletion_challenges, %s) r
        WHERE (c.job_id,c.id) = (r.job_id,r.id) AND c.claimed_at IS NULL AND r.claimed_at IS NOT NULL
    """, (rows["account_deletion_challenges"],))
    db.execute("""
        INSERT INTO account_deletion_tokens
        SELECT r.* FROM jsonb_populate_recordset(NULL::account_deletion_tokens, %s) r
        JOIN account_deletion_jobs j ON j.id = r.job_id WHERE j.state = 'data_deleted'
        ON CONFLICT DO NOTHING
    """, (rows["account_deletion_tokens"],))
    db.execute("""
        INSERT INTO deleted_session_receipts
        SELECT * FROM jsonb_populate_recordset(NULL::deleted_session_receipts, %s)
        ON CONFLICT(token_hash) DO UPDATE SET expires_at = excluded.expires_at
        WHERE deleted_session_receipts.expires_at < excluded.expires_at
    """, (rows["deleted_session_receipts"],))


def verify(db, baseline=None, *, extra_groups=0, extra_items=0):
    # Independent assertions for this specific fixture, beyond equality with the source.
    require(db.execute("""
        SELECT (SELECT count(*) FROM users) = %s AND (SELECT count(*) FROM group_memberships) = %s
            AND (SELECT count(*) FROM items) = %s AND (SELECT count(*) FROM groups) = %s
            AND (SELECT count(*) FROM app_sessions) = %s AND NOT EXISTS (
                SELECT FROM users WHERE deleting_at IS NOT NULL)
            AND EXISTS (
                SELECT FROM rehearsal_control c
                JOIN groups g ON g.creator_user_id = c.id
                JOIN group_administration_transfers t ON t.group_id = g.id AND t.status = 'accepted'
                    AND t.proposer_user_id = c.id AND t.recipient_user_id = g.administrator_user_id
                JOIN app_sessions s ON s.user_id = c.id AND s.revoked_at IS NULL AND s.expires_at > now()
                JOIN apple_grants a ON a.id = s.apple_grant_id AND a.revoked_at IS NULL
                JOIN app_sessions r ON r.user_id = t.recipient_user_id AND r.revoked_at IS NOT NULL
                WHERE CASE WHEN %s THEN NOT EXISTS (SELECT FROM account_premium_access)
                    ELSE EXISTS (SELECT FROM account_premium_access p WHERE p.user_id = c.id
                        AND p.verification_environment = 'Sandbox' AND p.premium_until > now()) END)
    """, (2 + extra_groups, 2 + extra_groups, 3 + 150 * extra_groups + extra_items,
          1 + extra_groups, 2 + extra_groups, baseline == 3)).fetchone() == (True,), "invalid access")
    require(db.execute("""
        SELECT count(*) = 2 AND bool_and(user_id IS NULL AND lease_id IS NULL AND lease_until IS NULL
                AND accepted_at IS NOT NULL AND data_deleted_at IS NOT NULL)
            AND count(*) FILTER (WHERE state = 'completed' AND apple_outcome = 'confirmed'
                AND completed_at IS NOT NULL) = 1
            AND count(*) FILTER (WHERE state = 'data_deleted' AND apple_outcome IS NULL
                AND completed_at IS NULL AND NOT apple_requires_manual) = 1
            AND (SELECT count(*) FROM deleted_session_receipts WHERE expires_at > now()) = 2
            AND (SELECT count(*) FROM account_deletion_tokens) = 2
            AND (SELECT count(*) FROM account_deletion_tokens t JOIN account_deletion_jobs j
                ON j.id = t.job_id WHERE j.state = 'data_deleted') = 2
        FROM account_deletion_jobs
    """).fetchone() == (True,), "invalid deletion work")


def refused(operation, label):
    try:
        operation()
    except Blocked as error:
        require(str(error) == label, "unexpected refusal")
    else:
        raise AssertionError(f"expected refusal: {label}")


def rehearse(cluster, root, name, filename, cutoff):
    require(re.fullmatch(r"slrestore_[0-9a-f]{32}_testing", name), "unexpected database")
    require(cluster.socket == (root / "target").resolve(), "unexpected socket")
    path = root / "history" / "cut.enc"
    record = evidence(root, filename, cutoff)
    data = private(path).read_bytes()
    path.unlink()
    refused(lambda: evidence(root, filename, cutoff), "missing evidence")
    # This file is authentic and at the same deletion position, but omits the logout.
    with Archives() as store:
        store.write(path, dict(record, changes=dict(record["changes"], app_sessions="[]")))
    refused(lambda: evidence(root, filename, cutoff), "different evidence")
    publish(path, data[:-1] + bytes([data[-1] ^ 1]), replace=True)
    refused(lambda: evidence(root, filename, cutoff), "damaged evidence")
    publish(path, data, replace=True)
    record = evidence(root, filename, cutoff)
    with cluster.connect(name) as db:
        check_instance(db, root / "target")
        require(db.execute("""
            SELECT inet_server_addr() IS NULL AND current_setting('listen_addresses') = ''
                AND (SELECT count(*) FROM app_sessions WHERE revoked_at IS NULL) = 2
                AND EXISTS (SELECT FROM group_administration_transfers WHERE status = 'pending')
                AND (SELECT count(*) FROM users) = 2
        """).fetchone() == (True,), "unexpected restored state")
        # A late failure must roll back even the session revocation and transfer.
        for change in (
            "UPDATE app_sessions SET revoked_at = now() WHERE user_id IN (SELECT id FROM rehearsal_control)",
            "UPDATE account_premium_access SET premium_until = NULL",
            "DELETE FROM group_memberships WHERE user_id NOT IN (SELECT id FROM rehearsal_control)",
            "DELETE FROM items",
        ):
            with db.transaction(force_rollback=True):
                require(db.execute(change).rowcount > 0, "missing negative control")
                before = inventory(db)
                refused(lambda: reconcile(db, record), "unexplained differences")
                require(inventory(db) == before, "partial reconciliation")
        before = inventory(db)
        for table in ("account_deletion_tokens", "app_sessions", "group_administration_transfers"):
            incomplete = dict(record, changes={**record["changes"], table: "[]"})
            refused(lambda: reconcile(db, incomplete), "unexplained differences")
            require(inventory(db) == before, "partial reconciliation")
        reconcile(db, record)
        reconcile(db, record)
    (root / "reconciled").touch(exist_ok=False)
