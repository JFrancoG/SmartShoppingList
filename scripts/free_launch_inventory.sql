-- Run in a fresh psql session against one deployment at a time.
-- Only fixed environment labels and counts may leave the database.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '30s';
SET LOCAL lock_timeout = '2s';
-- Fail if row-level security would silently hide records.
SET LOCAL row_security = off;

WITH environments(environment) AS (
    VALUES ('Production'), ('Sandbox')
), access_counts AS (
    SELECT verification_environment AS environment, count(*) AS access_rows,
           count(*) FILTER (WHERE premium_until > CURRENT_TIMESTAMP) AS active_access
    FROM public.account_premium_access
    GROUP BY verification_environment
), chains AS (
    SELECT environment, count(*) AS subscriptions,
           count(*) FILTER (WHERE user_id IS NULL OR detached_at IS NOT NULL) AS detached
    FROM public.app_store_subscriptions
    GROUP BY environment
), transactions AS (
    SELECT environment, count(*) AS transactions
    FROM public.app_store_transactions
    GROUP BY environment
), notifications AS (
    SELECT environment, count(*) AS notifications
    FROM public.app_store_notifications
    GROUP BY environment
), challenges AS (
    SELECT environment, count(*) AS challenges
    FROM public.subscription_recovery_challenges
    GROUP BY environment
), jobs AS (
    -- Unlike the other tables, recovery jobs allow arbitrary environment text.
    SELECT CASE WHEN environment IN ('Production','Sandbox') THEN environment
                ELSE 'Unexpected' END AS environment,
           count(*) AS recovery_jobs,
           count(*) FILTER (WHERE state <> 'completed' OR request_in_flight
                            OR has_uncertain_update) AS unresolved_jobs
    FROM public.subscription_recovery_jobs
    GROUP BY 1
)
SELECT environment,
       coalesce(access_rows, 0) AS access_rows,
       coalesce(active_access, 0) AS active_access,
       coalesce(subscriptions, 0) AS subscriptions,
       coalesce(detached, 0) AS detached,
       coalesce(transactions, 0) AS transactions,
       coalesce(notifications, 0) AS notifications,
       coalesce(challenges, 0) AS challenges,
       coalesce(recovery_jobs, 0) AS recovery_jobs,
       coalesce(unresolved_jobs, 0) AS unresolved_jobs
FROM environments
LEFT JOIN access_counts USING (environment)
LEFT JOIN chains USING (environment)
LEFT JOIN transactions USING (environment)
LEFT JOIN notifications USING (environment)
LEFT JOIN challenges USING (environment)
FULL JOIN jobs USING (environment)
ORDER BY environment;
ROLLBACK;
