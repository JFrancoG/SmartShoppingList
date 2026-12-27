-- Only installed on the transient #54-Z publisher. A restart invalidates every grant.
CREATE SCHEMA wal_lab;
CREATE TABLE wal_lab.probes (at_second bigint PRIMARY KEY);
CREATE UNLOGGED TABLE wal_lab.admission (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    boot timestamptz NOT NULL,
    until_time timestamptz NOT NULL
);
INSERT INTO wal_lab.admission(boot, until_time) VALUES (pg_postmaster_start_time(), '-infinity');

CREATE FUNCTION wal_lab.connected() RETURNS boolean LANGUAGE sql VOLATILE AS $$
    SELECT current_setting('synchronous_commit') = 'remote_apply'
       AND current_setting('synchronous_standby_names') = 'loss_witness'
       AND EXISTS (SELECT FROM pg_stat_replication
                   WHERE application_name = 'loss_witness' AND usename = 'loss_reader'
                     AND state = 'streaming' AND sync_state = 'sync')
$$;

CREATE FUNCTION wal_lab.check_commit() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME = 'account_deletion_jobs' THEN
        PERFORM pg_stat_clear_snapshot();
        IF NOT wal_lab.connected() THEN
            RAISE EXCEPTION 'deletion witness unavailable' USING ERRCODE = 'P5401';
        END IF;
    END IF;
    IF NOT EXISTS (SELECT FROM wal_lab.admission
                   WHERE boot = pg_postmaster_start_time() AND until_time > clock_timestamp()) THEN
        RAISE EXCEPTION 'archive coverage expired' USING ERRCODE = 'P5402';
    END IF;
    RETURN NULL;
END $$;

-- Recheck at commit, even for a transaction started under a previous grant.
CREATE CONSTRAINT TRIGGER wal_items AFTER INSERT OR UPDATE OR DELETE ON public.items
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION wal_lab.check_commit();
CREATE CONSTRAINT TRIGGER wal_accept AFTER UPDATE ON public.account_deletion_jobs
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
WHEN (OLD.accepted_at IS NULL AND NEW.accepted_at IS NOT NULL)
EXECUTE FUNCTION wal_lab.check_commit();
