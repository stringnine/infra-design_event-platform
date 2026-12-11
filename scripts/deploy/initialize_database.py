"""Operator-only DB preparation. Run after approved provisioning through a private connection."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


INITIALIZE_SQL = r"""
\getenv app_user EVENT_INIT_USER
\getenv app_password EVENT_INIT_PASSWORD
BEGIN;
SELECT format('CREATE ROLE %I LOGIN', :'app_user')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user') \gexec
DO $guard$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'event_app'
          AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
    ) THEN
        RAISE EXCEPTION 'APP_ROLE_PRIVILEGES_UNSAFE' USING ERRCODE = '42501';
    END IF;
END;
$guard$;
SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', :'app_user', :'app_password') \gexec
GRANT CONNECT, TEMPORARY ON DATABASE event_platform TO event_app;
GRANT USAGE, CREATE ON SCHEMA public TO event_app;
COMMIT;
"""


def classify_psql_error(stderr):
    match = re.search(r"(?:ERROR|FATAL|PANIC):\s+([0-9A-Z]{5}):", stderr)
    sqlstate = match.group(1) if match else "none"
    if "APP_ROLE_PRIVILEGES_UNSAFE" in stderr:
        category = "unsafe_app_role"
    elif sqlstate == "42501":
        category = "insufficient_privilege"
    elif sqlstate == "28P01":
        category = "authentication_failed"
    elif sqlstate == "3D000":
        category = "database_missing"
    elif re.search(r"certificate|SSL error", stderr, re.IGNORECASE):
        category = "tls_verification_failed"
    elif re.search(r"connection refused|actively refused|timeout expired|connection timed out", stderr, re.IGNORECASE):
        category = "connection_failed"
    else:
        category = "psql_failed"
    return category, sqlstate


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
    stage, category, sqlstate = "configuration", "invalid_configuration", "none"
    try:
        if not re.fullmatch(r"[a-z0-9.-]+\.rds\.amazonaws\.com", args.db_host) or not Path(args.ca_file).is_file():
            raise ValueError("Invalid database connection settings")
        stage, category = "master_secret", "secret_lookup_failed"
        master = get_secret(args.master_secret_arn, args.region)
        stage, category = "app_secret", "secret_lookup_failed"
        app = get_secret(args.app_secret_arn, args.region)
        stage, category = "secret_schema", "invalid_secret_schema"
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
        stage, category = "psql", "psql_execution_failed"
        result = subprocess.run(["psql", "--no-psqlrc", "--no-password", "--set=ON_ERROR_STOP=1",
                                 "--set=VERBOSITY=verbose"],
                                input=INITIALIZE_SQL, env=env, capture_output=True, text=True, check=False)
        if result.returncode:
            category, sqlstate = classify_psql_error(result.stderr)
            raise ValueError("Database initialization failed")
        print("Dedicated event_app role prepared; no secret data printed.")
    except Exception:
        print(f"DB_INIT_ERROR stage={stage} category={category} sqlstate={sqlstate}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
