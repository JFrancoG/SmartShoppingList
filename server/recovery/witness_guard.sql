-- Installed only in the handoff lab, after the recovery snapshot. Promotion or
-- reconnection invalidates a grant even if the old publisher's row was replayed.
CREATE TABLE local_history.admission (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    boot timestamptz NOT NULL,
    sender integer NOT NULL,
    connected timestamptz NOT NULL,
    policy text NOT NULL
);

CREATE VIEW local_history.witness_sender AS
SELECT r.pid, r.backend_start
FROM pg_stat_replication r JOIN pg_replication_slots s ON s.active_pid = r.pid
WHERE s.slot_name = 'loss_witness' AND s.slot_type = 'logical' AND s.plugin = 'pgoutput'
  AND s.database = current_database() AND s.failover AND NOT s.temporary AND s.invalidation_reason IS NULL
  AND r.application_name = 'loss_witness' AND r.usename = 'loss_reader'
  AND r.state = 'streaming' AND r.sync_state = 'sync';

CREATE FUNCTION local_history.guard_acceptance() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM pg_stat_clear_snapshot();
    IF current_setting('synchronous_commit') <> 'remote_apply' OR NOT EXISTS (
        SELECT FROM local_history.admission a JOIN local_history.witness_sender s
          ON a.sender = s.pid AND a.connected = s.backend_start
        WHERE a.boot = pg_postmaster_start_time() AND a.policy = current_setting('synchronous_standby_names')
    ) THEN
        RAISE EXCEPTION 'deletion witness not admitted' USING ERRCODE = 'P5401';
    END IF;
    RETURN NEW;
END $$;

-- Stop before consuming the challenge, then check again at the actual acceptance commit.
CREATE TRIGGER handoff_claim BEFORE UPDATE OF claimed_at ON public.account_deletion_challenges
FOR EACH ROW WHEN (OLD.claimed_at IS NULL AND NEW.claimed_at IS NOT NULL)
EXECUTE FUNCTION local_history.guard_acceptance();
CREATE CONSTRAINT TRIGGER handoff_accept AFTER UPDATE ON public.account_deletion_jobs
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (OLD.accepted_at IS NULL AND NEW.accepted_at IS NOT NULL)
EXECUTE FUNCTION local_history.guard_acceptance();
