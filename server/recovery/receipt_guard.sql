-- Only installed after the synthetic backup. The second publication contains
-- neither the account identifier nor the client's operation secret.
CREATE TABLE local_history.receipts (
    position bigint PRIMARY KEY,
    source uuid NOT NULL,
    fingerprint bytea NOT NULL CHECK (octet_length(fingerprint) = 32)
);

CREATE FUNCTION local_history.receipt_value(origin uuid, n bigint, account uuid, instant timestamptz)
RETURNS bytea LANGUAGE sql STABLE STRICT AS $$
    SELECT sha256(convert_to(origin::text || '/' || n::text || '/' || account::text || '/' ||
        to_char(instant AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'), 'UTF8'))
$$;

CREATE FUNCTION local_history.issue_receipt() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    origin uuid;
BEGIN
    SELECT source INTO STRICT origin FROM local_history.cursor_state WHERE last_id = NEW.position;
    INSERT INTO local_history.receipts(position, source, fingerprint)
    VALUES (NEW.position, origin, local_history.receipt_value(origin, NEW.position, NEW.account, NEW.recorded_at));
    RETURN NEW;
END $$;

CREATE TRIGGER issue_receipt AFTER INSERT ON local_history.acceptances
FOR EACH ROW EXECUTE FUNCTION local_history.issue_receipt();

CREATE VIEW local_history.receipt_sender AS
SELECT r.pid, r.backend_start
FROM pg_stat_replication r JOIN pg_replication_slots s ON s.active_pid = r.pid
WHERE s.slot_name = 'loss_receipts' AND s.slot_type = 'logical' AND s.plugin = 'pgoutput'
  AND s.database = current_database() AND NOT s.temporary AND s.invalidation_reason IS NULL
  AND r.application_name = 'loss_receipts' AND r.usename = 'receipt_reader'
  AND r.state = 'streaming' AND r.sync_state = 'sync';

ALTER TABLE local_history.admission ADD COLUMN receipt_pid integer NOT NULL,
                                  ADD COLUMN receipt_start timestamptz NOT NULL;

CREATE FUNCTION local_history.bind_receipts() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    SELECT pid, backend_start INTO STRICT NEW.receipt_pid, NEW.receipt_start
    FROM local_history.receipt_sender;
    RETURN NEW;
END $$;
CREATE TRIGGER bind_receipts BEFORE INSERT OR UPDATE ON local_history.admission
FOR EACH ROW EXECUTE FUNCTION local_history.bind_receipts();

-- Supplement the witness checks at both admission points. A new receipt
-- connection has to be verified before an existing grant can be renewed.
CREATE FUNCTION local_history.require_receipts() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM pg_stat_clear_snapshot();
    IF NOT EXISTS (
        SELECT FROM local_history.admission a JOIN local_history.receipt_sender s
          ON a.receipt_pid = s.pid AND a.receipt_start = s.backend_start
        WHERE a.policy = current_setting('synchronous_standby_names')
          AND a.policy IN ('FIRST 2 (loss_witness, loss_receipts)',
                           'FIRST 3 (handoff_replica, loss_witness, loss_receipts)')
    ) THEN
        RAISE EXCEPTION 'receipt subscriber not admitted' USING ERRCODE = 'P5401';
    END IF;
    IF TG_TABLE_NAME = 'account_deletion_jobs' THEN
        IF NOT EXISTS (
            SELECT FROM local_history.acceptances e JOIN local_history.receipts r USING (position)
            JOIN local_history.cursor_state c ON c.source = r.source
            WHERE e.account = NEW.user_id AND r.fingerprint =
                local_history.receipt_value(c.source, e.position, e.account, e.recorded_at)
        ) THEN
            RAISE EXCEPTION 'missing or incorrect transaction receipt' USING ERRCODE = 'P5402';
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER receipt_claim BEFORE UPDATE OF claimed_at ON public.account_deletion_challenges
FOR EACH ROW WHEN (OLD.claimed_at IS NULL AND NEW.claimed_at IS NOT NULL)
EXECUTE FUNCTION local_history.require_receipts();
CREATE CONSTRAINT TRIGGER receipt_accept AFTER UPDATE ON public.account_deletion_jobs
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (OLD.accepted_at IS NULL AND NEW.accepted_at IS NOT NULL)
EXECUTE FUNCTION local_history.require_receipts();
