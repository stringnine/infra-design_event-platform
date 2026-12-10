"""Operator-only DB preparation. Run after approved provisioning through a private connection."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def get_secret(arn, region):
    result = subprocess.run(
        ["aws", "secretsmanager", "get-secret-value", "--region", region, "--secret-id", arn,
         "--query", "SecretString", "--output", "text"], capture_output=True, text=True,
        env={**os.environ, "AWS_PAGER": ""}, check=False,
    )
    if result.returncode:
        raise ValueError("Secret lookup failed")
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-host", required=True)
    parser.add_argument("--master-secret-arn", required=True)
    parser.add_argument("--app-secret-arn", required=True)
    parser.add_argument("--ca-file", required=True)
    parser.add_argument("--hostaddr", help="127.0.0.1 for an approved SSM tunnel")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--region", default="ap-northeast-2")
    parser.add_argument("--confirm-initialize", action="store_true", required=True)
    args = parser.parse_args()
    try:
        if not re.fullmatch(r"[a-z0-9.-]+\.rds\.amazonaws\.com", args.db_host) or not Path(args.ca_file).is_file():
            raise ValueError("Invalid database connection settings")
        master = get_secret(args.master_secret_arn, args.region)
        app = get_secret(args.app_secret_arn, args.region)
        if app.get("DB_USERNAME") != "event_app" or len(app.get("DB_PASSWORD", "")) < 16:
            raise ValueError("Dedicated application role and password required")
        if any(c in app["DB_PASSWORD"] for c in "\r\n\0"):
            raise ValueError("Invalid application password")
        env = {**os.environ, "PGHOST": args.db_host, "PGPORT": str(args.port),
               "PGDATABASE": "event_platform", "PGUSER": master["username"], "PGPASSWORD": master["password"],
               "PGSSLMODE": "verify-full", "PGSSLROOTCERT": str(Path(args.ca_file).resolve()),
               "EVENT_INIT_USER": "event_app", "EVENT_INIT_PASSWORD": app["DB_PASSWORD"]}
        if args.hostaddr:
            env["PGHOSTADDR"] = args.hostaddr
        sql = r"""
\getenv app_user EVENT_INIT_USER
\getenv app_password EVENT_INIT_PASSWORD
BEGIN;
SELECT format('CREATE ROLE %I LOGIN', :'app_user')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user') \gexec
SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION', :'app_user', :'app_password') \gexec
GRANT CONNECT, TEMPORARY ON DATABASE event_platform TO event_app;
GRANT USAGE, CREATE ON SCHEMA public TO event_app;
COMMIT;
"""
        result = subprocess.run(["psql", "--no-psqlrc", "--set=ON_ERROR_STOP=1"],
                                input=sql, env=env, capture_output=True, text=True, check=False)
        if result.returncode:
            raise ValueError("Database initialization failed")
        print("Dedicated event_app role prepared; no secret data printed.")
    except Exception:
        print("Database initialization failed; inspect private operator settings.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
