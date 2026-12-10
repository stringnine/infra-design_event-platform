"""Render protected runtime files. Never print secret data or invoke AWS on import."""

import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request


IMAGE = re.compile(r"^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$")


def fetch_secret(arn, region):
    result = subprocess.run(
        ["aws", "secretsmanager", "get-secret-value", "--secret-id", arn,
         "--region", region, "--query", "SecretString", "--output", "text"],
        capture_output=True, text=True, check=False, env={**os.environ, "AWS_PAGER": ""},
    )
    if result.returncode:
        raise ValueError("App secret lookup failed")
    return json.loads(result.stdout)


def instance_id():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        "http://169.254.169.254/latest/api/token", method="PUT",
        headers={"X-aws-ec2-metadata-token-ttl-seconds": "60"},
    )
    with opener.open(request, timeout=3) as response:
        token = response.read().decode()
    request = urllib.request.Request(
        "http://169.254.169.254/latest/meta-data/instance-id",
        headers={"X-aws-ec2-metadata-token": token},
    )
    with opener.open(request, timeout=3) as response:
        return response.read().decode()


def env_value(value):
    if not isinstance(value, str) or any(c in value for c in "\r\n\0"):
        raise ValueError("Runtime values must be single-line strings")
    return value


def render(config, secret, release, node_id, release_dir):
    for field in ("backend_image", "frontend_image"):
        if not IMAGE.fullmatch(release.get(field, "")):
            raise ValueError("GHCR image digest required")
    if not re.fullmatch(r"[0-9a-f]{40}", release.get("revision", "")):
        raise ValueError("Git revision required")
    if not re.fullmatch(r"i-[0-9a-f]{8,17}", node_id):
        raise ValueError("Invalid instance identity")
    if not re.fullmatch(r"[a-z0-9.-]+\.rds\.amazonaws\.com", config["db_host"]):
        raise ValueError("Invalid RDS hostname")
    if config["db_name"] != "event_platform" or secret.get("DB_USERNAME") != "event_app":
        raise ValueError("Dedicated event_app database role required")
    password = env_value(secret["DB_PASSWORD"])
    if len(password) < 16:
        raise ValueError("DB password must have at least 16 characters")
    jwt = env_value(secret["JWT_SECRET_BASE64"])
    if len(base64.b64decode(jwt, validate=True)) < 32:
        raise ValueError("JWT signing key must have at least 32 bytes")
    cache_enabled = config["cache_enabled"]
    if not isinstance(cache_enabled, bool) or not isinstance(config["cookie_secure"], bool):
        raise ValueError("Boolean runtime flags required")
    if cache_enabled and not re.fullmatch(r"[a-z0-9.-]+\.cache\.amazonaws\.com", config["redis_host"]):
        raise ValueError("Invalid cache hostname")
    redis_password = env_value(secret["REDIS_PASSWORD"]) if cache_enabled else ""
    if cache_enabled and not re.fullmatch(r"[A-Za-z0-9!&#$^<>-]{16,128}", redis_password):
        raise ValueError("Invalid cache AUTH token")
    backend = {
        "SPRING_PROFILES_ACTIVE": "prod", "SEED_ENABLED": "false",
        "DB_URL": f"jdbc:postgresql://{config['db_host']}:5432/event_platform?sslmode=verify-full&sslrootcert=/etc/ssl/certs/aws-rds.pem",
        "DB_USERNAME": "event_app", "DB_PASSWORD": password, "DB_POOL_SIZE": str(config["db_pool_size"]),
        "JWT_SECRET_BASE64": jwt, "COOKIE_SECURE": str(config["cookie_secure"]).lower(),
        "CACHE_ENABLED": str(cache_enabled).lower(), "REDIS_HOST": config["redis_host"],
        "REDIS_PORT": "6379", "REDIS_SSL_ENABLED": "true", "REDIS_PASSWORD": redis_password,
        "APP_INSTANCE_ID": node_id, "APP_VERSION": release["revision"],
        "SERVER_FORWARD_HEADERS_STRATEGY": "native",
    }
    compose = {
        "BACKEND_IMAGE": release["backend_image"], "FRONTEND_IMAGE": release["frontend_image"],
        "AWS_REGION": config["region"], "APP_LOG_GROUP": config["log_groups"]["app"],
        "APP_INSTANCE_ID": node_id, "NGINX_CONFIG": str(Path(release_dir) / "config/nginx/aws.conf"),
    }
    return (
        "".join(f"{key}={env_value(value)}\n" for key, value in backend.items()),
        "".join(f"{key}={env_value(value)}\n" for key, value in compose.items()),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="/etc/event-platform/runtime.json")
    parser.add_argument("--release-dir", required=True)
    args = parser.parse_args()
    try:
        config = json.loads(Path(args.config).read_text())
        release = json.loads((Path(args.release_dir) / "release.json").read_text())
        secret = fetch_secret(config["app_secret_arn"], config["region"])
        backend, compose = render(config, secret, release, instance_id(), args.release_dir)
        target = Path("/run/event-platform")
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(target, 0o700)
        for name, content in (("backend.env", backend), ("compose.env", compose)):
            fd = os.open(target / name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w") as file:
                file.write(content)
            os.chmod(target / name, 0o600)
    except Exception:
        print("Runtime preparation failed; check configuration, IAM and secret schema privately.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
