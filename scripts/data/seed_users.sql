-- Operator-only synthetic data. All inputs are psql-quoted environment values.
\getenv seed_prefix LAB_SEED_PREFIX
\getenv seed_count LAB_SEED_COUNT
\getenv seed_admin_id LAB_SEED_ADMIN_ID
\getenv seed_member_id LAB_SEED_MEMBER_ID
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '60s';
CREATE TEMP TABLE lab_seed_input ON COMMIT DROP AS
SELECT :'seed_prefix'::text AS prefix, :'seed_count'::integer AS user_count,
       :'seed_admin_id'::uuid AS admin_id, :'seed_member_id'::uuid AS member_id;
DO $lock$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended('lab-seed:' || prefix, 0)) FROM lab_seed_input;
END;
$lock$;
DO $guard$
DECLARE
    cfg record;
    member_hash text;
BEGIN
    SELECT * INTO STRICT cfg FROM lab_seed_input;
    IF cfg.prefix !~ '^load[a-z0-9]{1,8}$' OR cfg.user_count NOT BETWEEN 1 AND 10000 THEN
        RAISE EXCEPTION 'LAB_SEED_INVALID_INPUT';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM users WHERE id = cfg.admin_id
        AND login_id = cfg.prefix || '_admin' AND nickname = '가상실험관리자'
        AND role IN ('USER', 'ADMIN')) THEN
        RAISE EXCEPTION 'LAB_SEED_ADMIN_MISMATCH';
    END IF;
    SELECT password_hash INTO member_hash FROM users WHERE id = cfg.member_id
        AND login_id = cfg.prefix || '_u00001' AND nickname = '가상참가자00001' AND role = 'USER';
    IF member_hash IS NULL OR member_hash !~ '^\$2[aby]\$[0-9]{2}\$[./A-Za-z0-9]{53}$' THEN
        RAISE EXCEPTION 'LAB_SEED_MEMBER_MISMATCH';
    END IF;
    IF EXISTS (SELECT 1 FROM users WHERE left(login_id, length(cfg.prefix) + 2) = cfg.prefix || '_u'
        AND (login_id !~ ('^' || cfg.prefix || '_u[0-9]{5}$')
          OR right(login_id, 5)::integer NOT BETWEEN 1 AND cfg.user_count
          OR role <> 'USER' OR password_hash <> member_hash
          OR nickname <> '가상참가자' || right(login_id, 5))) THEN
        RAISE EXCEPTION 'LAB_SEED_EXISTING_USER_MISMATCH';
    END IF;
END;
$guard$;
UPDATE users SET role = 'ADMIN'
WHERE id = (SELECT admin_id FROM lab_seed_input) AND role = 'USER';
INSERT INTO users (id, login_id, password_hash, nickname, role, created_at)
SELECT md5(cfg.prefix || ':user:' || n)::uuid,
       cfg.prefix || '_u' || lpad(n::text, 5, '0'), template.password_hash,
       '가상참가자' || lpad(n::text, 5, '0'), 'USER', now()
FROM lab_seed_input cfg
JOIN users template ON template.id = cfg.member_id
CROSS JOIN LATERAL generate_series(2, cfg.user_count) n
ON CONFLICT (login_id) DO NOTHING;
DO $verify$
DECLARE cfg record;
BEGIN
    SELECT * INTO STRICT cfg FROM lab_seed_input;
    IF (SELECT count(*) FROM users
        WHERE left(login_id, length(cfg.prefix) + 2) = cfg.prefix || '_u') <> cfg.user_count THEN
        RAISE EXCEPTION 'LAB_SEED_COUNT_MISMATCH';
    END IF;
END;
$verify$;
SELECT json_build_object('users', cfg.user_count, 'admins', 1,
    'tls', (SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()))
FROM lab_seed_input cfg;
COMMIT;
