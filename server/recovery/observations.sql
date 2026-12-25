-- Only booleans leave PostgreSQL. All deadlines use the same transaction timestamp.
SELECT
    EXISTS (SELECT FROM account_deletion_jobs
            WHERE state IN ('accepted','purging') AND
                (accepted_at IS NULL OR accepted_at <= now() - interval '24 hours')) AS purge_overdue,
    EXISTS (SELECT FROM account_deletion_jobs
            WHERE state IN ('accepted','purging','data_deleted')
                AND next_attempt_at <= now() - interval '10 minutes'
                AND (lease_until IS NULL OR lease_until <= now())) AS worker_stalled,
    EXISTS (SELECT FROM account_deletion_jobs
            WHERE state = 'prepared' AND created_at <= now() - interval '30 minutes') AS preparation_expired,
    EXISTS (SELECT FROM account_deletion_challenges WHERE expires_at <= now()) AS challenge_expired,
    EXISTS (SELECT FROM account_deletion_jobs
            WHERE state = 'data_deleted' AND (accepted_at IS NULL
                OR accepted_at <= now() - interval '7 days')) AS revocation_overdue,
    EXISTS (SELECT FROM account_deletion_tokens t JOIN account_deletion_jobs j ON j.id = t.job_id
            WHERE j.accepted_at IS NULL OR j.accepted_at <= now() - interval '7 days'
                OR j.state IN ('cancelled','completed')) AS token_expired,
    EXISTS (SELECT FROM account_deletion_jobs
            WHERE subject IS NOT NULL AND (
                (state = 'completed' AND completed_at <= now() - interval '5 minutes')
                OR (state IN ('accepted','purging','data_deleted')
                    AND accepted_at <= now() - interval '7 days'))) AS identity_expired,
    EXISTS (SELECT FROM account_deletion_jobs
            WHERE state IN ('completed','cancelled') AND
                (completed_at IS NULL OR expires_at <= now()
                 OR completed_at <= now() - interval '7 days')) AS tracking_expired,
    EXISTS (SELECT FROM deleted_session_receipts
            WHERE expires_at <= now() OR expires_at > now() + interval '30 days') AS session_retention,
    EXISTS (SELECT FROM local_history.acceptances
            WHERE recorded_at <= now() - interval '14 days') AS history_expired,
    EXISTS (SELECT FROM pg_replication_slots WHERE slot_name='loss_witness'
            AND (wal_status = 'lost' OR pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn) >= 536870912))
        AS wal_pressure,
    NOT EXISTS (SELECT FROM pg_stat_replication
                WHERE application_name = 'loss_witness' AND state = 'streaming' AND sync_state = 'sync')
        OR current_setting('synchronous_commit') <> 'remote_apply' AS replication_unconfirmed
