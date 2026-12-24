-- Opt in only on a fresh synthetic source. Exclude its data from every dump.
LOCK TABLE public.account_deletion_jobs IN SHARE ROW EXCLUSIVE MODE;
CREATE SCHEMA local_history;
CREATE TABLE local_history.cursor_state (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    source uuid NOT NULL DEFAULT gen_random_uuid(),
    last_id bigint NOT NULL DEFAULT 0,
    floor_id bigint NOT NULL DEFAULT 0 CHECK (floor_id BETWEEN 0 AND last_id)
);
INSERT INTO local_history.cursor_state DEFAULT VALUES;
CREATE TABLE local_history.acceptances (
    position bigint PRIMARY KEY,
    account uuid NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- Rollback must undo the increment too. A sequence would leave false gaps.
CREATE FUNCTION local_history.record() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    next_id bigint;
BEGIN
    UPDATE local_history.cursor_state SET last_id = last_id + 1 RETURNING last_id INTO STRICT next_id;
    INSERT INTO local_history.acceptances(position, account) VALUES (next_id, NEW.user_id);
    RETURN NEW;
END $$;
CREATE TRIGGER local_acceptance AFTER UPDATE ON public.account_deletion_jobs
    FOR EACH ROW WHEN (OLD.accepted_at IS NULL AND NEW.accepted_at IS NOT NULL)
    EXECUTE FUNCTION local_history.record();
