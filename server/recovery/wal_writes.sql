-- Extension to wal_guard.sql for the disposable #54-AC cluster, after all migrations.
-- Keep wal_accept and its independent synchronous witness requirement.
DROP TRIGGER wal_items ON public.items;
ALTER TABLE wal_lab.admission ADD COLUMN opened timestamptz NOT NULL DEFAULT 'infinity';

CREATE FUNCTION wal_lab.track_window() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.until_time <= clock_timestamp() THEN
        NEW.opened := clock_timestamp();
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER track_window BEFORE UPDATE ON wal_lab.admission
FOR EACH ROW EXECUTE FUNCTION wal_lab.track_window();

CREATE FUNCTION wal_lab.admit() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- A transaction with an old snapshot must never rely on a cached grant.
    IF TG_OP = 'TRUNCATE' OR current_setting('transaction_isolation') <> 'read committed'
        OR NOT EXISTS (
            SELECT FROM wal_lab.admission
            WHERE boot = pg_postmaster_start_time() AND opened <= transaction_timestamp()
                AND until_time > clock_timestamp()
        ) THEN
        RAISE EXCEPTION 'archive coverage unavailable' USING ERRCODE = 'P5402';
    END IF;
    RETURN NULL;
END $$;

-- Freeze the migrated schema for this experiment. Include maintenance and empty tables.
DO $$
DECLARE target regclass;
BEGIN
    FOR target IN SELECT oid::regclass FROM pg_class
        WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p')
    LOOP
        EXECUTE format('CREATE TRIGGER wal_entry BEFORE INSERT OR UPDATE OR DELETE OR TRUNCATE ON %s
            FOR EACH STATEMENT EXECUTE FUNCTION wal_lab.admit()', target);
        EXECUTE format('CREATE CONSTRAINT TRIGGER wal_finish AFTER INSERT OR UPDATE OR DELETE ON %s
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION wal_lab.admit()', target);
    END LOOP;
END $$;
