-- Read-only audit of the one selected synthetic event; no cleanup or counter reset.
\getenv w2_event LAB_W2_EVENT
\getenv w2_prefix LAB_W2_PREFIX
\getenv w2_users LAB_W2_USERS
BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
WITH entries AS (
    SELECT r.user_id, u.login_id
    FROM registrations r JOIN users u ON u.id = r.user_id
    WHERE r.event_id = :'w2_event'::uuid
)
SELECT json_build_object(
    'capacity', e.capacity,
    'registered_count', e.registered_count,
    'rows', (SELECT count(*) FROM entries),
    'distinct_users', (SELECT count(DISTINCT user_id) FROM entries),
    'duplicate_pairs', (SELECT count(*) - count(DISTINCT user_id) FROM entries),
    'unexpected_users', (SELECT count(*) FROM entries WHERE NOT CASE
        WHEN login_id ~ ('^' || :'w2_prefix' || '_u[0-9]{5}$')
        THEN right(login_id, 5)::integer BETWEEN 1 AND :'w2_users'::integer
        ELSE false END),
    'tls', (SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid())
)
FROM events e WHERE e.id = :'w2_event'::uuid;
COMMIT;
