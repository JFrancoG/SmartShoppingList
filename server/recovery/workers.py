"""Coordinate the real deletion workers with the private traffic switch on a disposable writer."""
import json
import os
import sys
from uuid import UUID

from archive import Blocked, private, publish, require
from availability import Client
from origin_loss import connect, laboratory
from reconcile import fingerprint, inventory, refused
from redundancy import validate_pair, validate_stream
from traffic import activate, backend, install, pause, stage
from witness import identity


def install_workers(db):
    # The permission check and first green no-return decision commit with the claim.
    # This guard is deliberately limited to the lab. Renewal isn't a new claim.
    db.execute("""
        ALTER TABLE lab_traffic ADD COLUMN worker text;
        CREATE TABLE lab_claims (
            seq bigint GENERATED ALWAYS AS IDENTITY, job uuid, worker text, lease uuid UNIQUE, account uuid
        );
        CREATE TABLE lab_purges (account uuid PRIMARY KEY, worker text NOT NULL);
        CREATE FUNCTION record_purge() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO lab_purges VALUES (OLD.id, current_setting('application_name'));
            RETURN OLD;
        END $$;
        CREATE TRIGGER record_purge AFTER DELETE ON users FOR EACH ROW EXECUTE FUNCTION record_purge();
        CREATE FUNCTION admit_worker() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE caller text := current_setting('application_name');
        BEGIN
            UPDATE lab_traffic SET sealed = sealed OR node = 'green'
            WHERE phase = 'live' AND expires_at > clock_timestamp()
                AND worker = caller AND node = split_part(caller, ':', 1);
            IF NOT FOUND THEN
                RAISE EXCEPTION 'inactive worker' USING ERRCODE = 'P5401';
            END IF;
            INSERT INTO lab_claims(job, worker, lease, account)
            VALUES (NEW.id, caller, NEW.lease_id, NEW.user_id);
            RETURN NEW;
        END $$;
        CREATE TRIGGER admit_worker BEFORE UPDATE OF lease_id ON account_deletion_jobs
        FOR EACH ROW WHEN (NEW.lease_id IS NOT NULL AND NEW.lease_id IS DISTINCT FROM OLD.lease_id)
        EXECUTE FUNCTION admit_worker();
    """)
    require(db.execute("""
        UPDATE account_deletion_jobs SET next_attempt_at = clock_timestamp()
        WHERE state = 'data_deleted' AND lease_id IS NULL
    """).rowcount == 1, "expected one inherited revocation")


def notify(root, node, generation, expected):
    status, _ = backend(root, node, generation, {"Content-Type": "application/json"},
                        "/v1/app-store/notifications", b'{"signedPayload":"handoff-renewal"}')
    require(status == expected, "unexpected notification response")


def check_claims(claims, blue, green, count):
    require(len(claims) == count, "unexpected claim count")
    inherited = claims[0][0]
    require(claims[0] == (inherited, blue, False), "unexpected source claim")
    if count > 1:
        require(claims[1][0] != inherited and claims[1][1:] == (green, True), "fresh deletion not transferred")
        require(all(row == (inherited, green, False) for row in claims[2:]), "wrong retry owner or repeated purge")


def check_purge(db, green):
    require(db.execute("""
        SELECT p.worker, p.account = c.account
        FROM lab_purges p FULL JOIN lab_claims c ON p.account = c.account
        WHERE p.account IS NOT NULL OR c.account IS NOT NULL
    """).fetchall() == [(green, True)], "expected one purge by destination")


def check_pending(db, leased):
    require(db.execute("""
        SELECT j.lease_id IS NOT NULL, j.lease_until IS NOT NULL,
               j.lease_until IS NULL OR j.lease_until > clock_timestamp(),
               j.next_attempt_at > clock_timestamp(), j.apple_outcome IS NULL AND j.completed_at IS NULL,
               (SELECT count(*) FROM account_deletion_tokens t WHERE t.job_id = j.id)
        FROM account_deletion_jobs j WHERE j.state = 'data_deleted'
            AND j.id = (SELECT job FROM lab_claims ORDER BY seq LIMIT 1)
    """).fetchall() == [(leased, leased, True, not leased, True, 1)], "unexpected revocation state")


def check_notification(db):
    require(db.execute("""
        SELECT (SELECT count(*) FROM app_store_notifications), (SELECT count(*) FROM app_store_subscriptions),
               (SELECT count(*) FROM account_premium_access), a.premium_until > clock_timestamp()
        FROM account_premium_access a JOIN rehearsal_control c ON c.id = a.user_id
        JOIN app_store_subscriptions s ON s.user_id = c.id AND s.original_transaction_id = '700000'
        WHERE a.verification_environment = 'Production' AND s.environment = 'Production'
    """).fetchall() == [(1, 1, 1, True)], "unexpected notification or entitlement")


def check_late_reply(root, db):
    require(fingerprint(inventory(db)) == private(root / "pending.pin").read_bytes(), "late worker changed data")
    require(db.execute("""
        UPDATE account_deletion_jobs SET next_attempt_at = clock_timestamp()
        WHERE state = 'data_deleted' AND lease_id IS NULL
    """).rowcount == 1, "expected retry")


def run(root, db, standby, client, phase, blue, green):
    boot = private(root / "replacement.pin").read_bytes()
    require(identity(db) == private(root / "resumed.pin").read_bytes() and identity(standby) == boot,
            "unexpected database restart")
    validate_stream(root, db, standby, boot)
    account = db.execute("SELECT id::text FROM rehearsal_control").fetchone()[0]

    def bind_worker(node, generation, worker):
        require(db.execute("""
            UPDATE lab_traffic SET worker = %s WHERE node = %s AND generation = %s AND phase = 'probe'
        """, (worker, node, generation)).rowcount == 1, "invalid worker admission")

    def start_blue(previous):
        generation = stage(db, previous, "blue")
        bind_worker("blue", generation, blue)
        activate(root, db, standby, client, "blue", generation, account)

    if phase == "expired":
        validate_pair(root, db, standby, boot, protected=True)
        initial = install(db)
        install_workers(db)
        start_blue(initial)
        db.execute("UPDATE lab_traffic SET expires_at = clock_timestamp() - interval '1 second'")
        return

    generation = db.execute("SELECT generation FROM lab_traffic").fetchone()[0]
    claims = db.execute("SELECT job, worker, account IS NOT NULL FROM lab_claims ORDER BY seq").fetchall()
    if phase == "start":
        pause(db, generation)
        start_blue(generation)
    elif phase == "pause":
        check_claims(claims, blue, green, 1)
        check_pending(db, True)
        publish(root / "token.pin", inventory(db)["account_deletion_tokens"].encode())
        pause(db, generation)
        notify(root, "blue", generation, 503)
    elif phase == "probe":
        trial = stage(db, generation, "green")
        bind_worker("green", trial, green)
        notify(root, "green", trial, 503)
    elif phase == "open":
        require(not db.execute("SELECT FROM app_store_notifications").fetchall(), "event processed during pause")
        activate(root, db, standby, client, "green", generation, account)
        notify(root, "blue", generation, 503)
        require(db.execute("SELECT sealed FROM lab_traffic").fetchone() == (False,), "premature rollback barrier")
        print("PASS workers, expired, paused and probing workers refused with work due", flush=True)
    elif phase == "expire-job":
        check_claims(claims, blue, green, 2)
        check_purge(db, green)
        check_pending(db, True)
        require(db.execute("SELECT sealed FROM lab_traffic").fetchone() == (True,), "claim did not seal rollback")
        notify(root, "green", generation, 204)
        check_notification(db)
        require(db.execute("""
            UPDATE account_deletion_jobs SET lease_until = clock_timestamp() - interval '1 second'
            WHERE state = 'data_deleted' AND lease_id IS NOT NULL
        """).rowcount == 1, "expected one interrupted job")
        print("PASS workers, new deletion purged by destination while existing lease protected", flush=True)
    elif phase == "lost":
        check_claims(claims, blue, green, 3)
        check_pending(db, False)
        data = inventory(db)
        require(data["account_deletion_tokens"].encode() == private(root / "token.pin").read_bytes(),
                "pending revocation changed")
        publish(root / "pending.pin", fingerprint(data))
    elif phase == "late":
        check_late_reply(root, db)
        print("PASS workers, expired job reclaimed and delayed source reply ignored", flush=True)
    elif phase == "verify":
        check_claims(claims, blue, green, 4)
        check_purge(db, green)
        require(db.execute("""
            SELECT count(*), bool_and(state = 'completed' AND apple_outcome IS NOT DISTINCT FROM 'confirmed'
                   AND data_deleted_at IS NOT NULL AND completed_at IS NOT NULL AND user_id IS NULL
                   AND lease_id IS NULL AND lease_until IS NULL AND NOT apple_requires_manual),
                   (SELECT count(*) FROM account_deletion_tokens) FROM account_deletion_jobs
        """).fetchone() == (3, True, 0), "unfinished deletion")
        before = inventory(db)
        notify(root, "green", generation, 204)
        check_notification(db)
        require(inventory(db) == before == inventory(standby), "duplicate effect or replica drift")
        pause(db, generation)
        refused(lambda: stage(db, generation, "blue"), "unsafe route change")
        publish(root / "workers-verified", b"ok")
        print("PASS workers, restarted source refused, single notification and matching replica", flush=True)
    else:
        raise Blocked("unknown worker phase")


if __name__ == "__main__":
    try:
        root = laboratory("SL_WORKERS")
        require(os.environ.get("SL_REDUNDANCY") == "1", "missing redundancy")
        for marker in ("redundancy", "redundancy-verified"):
            private(root / marker)
        phase, blue, green = sys.argv[1:]
        for name, node in ((blue, "blue"), (green, "green")):
            require(name == node + ":" + str(UUID(name.split(":")[1])).upper(), "invalid node")
        private(root / "replacement", directory=True)
        client = Client(root, **json.load(sys.stdin))
        with connect(root / "target") as db, connect(root / "replacement") as standby:
            run(root, db, standby, client, phase, blue, green)
    except Exception as error:
        label = str(error) if isinstance(error, Blocked) else type(error).__name__
        sys.exit(f"Worker handoff blocked at {sys.argv[1:2]} ({label})")
