"""Run docker compose config with synthetic files only; no container, image pull or AWS call."""

from pathlib import Path
import os
import subprocess
import tempfile


root = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix="event-platform-static-") as work:
    temporary = Path(work)
    secret = temporary / "synthetic.env"
    secret.write_text("SPRING_PROFILES_ACTIVE=prod\n", encoding="utf-8")
    cert = temporary / "synthetic-ca.pem"
    cert.write_text("static-path-validation-only\n", encoding="utf-8")
    env_file = temporary / "compose.env"
    settings = {
        "BACKEND_IMAGE": "ghcr.io/example/backend@sha256:" + "a" * 64,
        "FRONTEND_IMAGE": "ghcr.io/example/frontend@sha256:" + "b" * 64,
        "BACKEND_ENV_FILE": secret.as_posix(), "RDS_CA_FILE": cert.as_posix(),
        "AWS_REGION": "ap-northeast-2", "APP_LOG_GROUP": "/event-platform/static/app",
        "APP_INSTANCE_ID": "i-0123456789abcdef0", "NGINX_CONFIG": (root / "config/nginx/aws.conf").as_posix(),
    }
    env_file.write_text("".join(f"{key}={value}\n" for key, value in settings.items()), encoding="utf-8")
    env = {**os.environ, **settings, "COMPOSE_DISABLE_ENV_FILE": "1"}
    result = subprocess.run(["docker", "compose", "--env-file", str(env_file),
                             "--file", str(root / "config/compose/aws.yml"), "config", "--quiet"],
                            env=env, capture_output=True, text=True, check=False)
    if result.returncode:
        raise SystemExit("Compose static validation failed; check Docker CLI/Compose >=2.30 installation")
print("PASS: AWS Compose configuration with synthetic values; no containers started")
