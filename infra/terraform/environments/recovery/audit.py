"""Boot-time read-only SQL audit. Passwords stay in process environment, never stdout."""

import json
import os
from pathlib import Path
import subprocess

SQL = r"""
\getenv marker_event RECOVERY_EVENT_ID
\getenv cohort RECOVERY_DATASET_PREFIX
BEGIN READ ONLY;
SELECT json_build_object(
  'tls', (SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()),
  'users_total', (SELECT count(*) FROM users),
  'cohort_users', (SELECT count(*) FROM users WHERE left(login_id,length(:'cohort')+1)=:'cohort'||'_'),
  'events_total', (SELECT count(*) FROM events),
  'registrations_total', (SELECT count(*) FROM registrations),
  'counter_total', (SELECT sum(registered_count) FROM events),
  'counter_mismatches', (SELECT count(*) FROM events e WHERE registered_count<>(SELECT count(*) FROM registrations r WHERE r.event_id=e.id)),
  'capacity_exceeded', (SELECT count(*) FROM events WHERE registered_count>capacity),
  'duplicate_pairs', (SELECT count(*) FROM (SELECT event_id,user_id FROM registrations GROUP BY event_id,user_id HAVING count(*)>1) d),
  'orphan_rows', (SELECT count(*) FROM registrations r LEFT JOIN users u ON u.id=r.user_id LEFT JOIN events e ON e.id=r.event_id WHERE u.id IS NULL OR e.id IS NULL),
  'marker_rows', (SELECT COALESCE(json_agg(json_build_object('id',id,'registered_at',created_at)), '[]'::json) FROM registrations WHERE event_id=:'marker_event'::uuid)
);
ROLLBACK;
"""


def main():
    try:
        config = json.loads(Path('/etc/event-platform/runtime.json').read_text())
        values = dict(line.rstrip('\r\n').split('=', 1) for line in Path('/run/event-platform/backend.env').read_text().splitlines() if '=' in line)
        env = {**os.environ, 'PGHOST': config['db_host'], 'PGPORT': '5432', 'PGDATABASE': 'event_platform',
               'PGUSER': 'event_app', 'PGPASSWORD': values['DB_PASSWORD'], 'PGSSLMODE': 'verify-full',
               'PGSSLROOTCERT': '/etc/event-platform/rds-ca.pem', 'PGCONNECT_TIMEOUT': '10', 'PGCLIENTENCODING': 'UTF8'}
        result = subprocess.run(['psql', '--no-psqlrc', '--no-password', '--quiet', '--tuples-only', '--no-align',
                                 '--set=ON_ERROR_STOP=1'], input=SQL, text=True, capture_output=True, env=env, timeout=30)
        if result.returncode:
            raise ValueError('audit_failed')
        data = json.loads(result.stdout)
        print('RECOVERY_AUDIT=' + json.dumps(data, separators=(',', ':')), flush=True)
        return 0
    except Exception:
        print('RECOVERY_AUDIT_FAILED: private diagnostics suppressed.', flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
