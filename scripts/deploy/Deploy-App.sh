#!/bin/bash
set -Eeuo pipefail
umask 077
export AWS_PAGER=''
release=$(cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$release"
python3 scripts/deploy/render_runtime.py --release-dir "$release"
compose=(docker compose --project-name event-platform-aws --env-file /run/event-platform/compose.env -f config/compose/aws.yml)
"${compose[@]}" pull --quiet >/dev/null
"${compose[@]}" up --detach --wait --wait-timeout 240 >/dev/null
curl --fail --silent --show-error --max-time 5 http://127.0.0.1:8080/healthz/alb >/dev/null
printf '%s\n' 'Application deployment and backend liveness check completed.'
