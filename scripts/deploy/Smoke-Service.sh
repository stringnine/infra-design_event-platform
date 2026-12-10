#!/bin/bash
set -Eeuo pipefail
base=${1:?Usage: Smoke-Service.sh https://hostname}
case "$base" in
  https://*) ;;
  http://*) test "${ALLOW_HTTP_DEMO:-false}" = true || { printf '%s\n' 'HTTP demo requires explicit opt-in.' >&2; exit 1; } ;;
  *) printf '%s\n' 'An HTTP(S) base URL is required.' >&2; exit 1 ;;
esac
curl --fail --silent --show-error --max-time 15 "$base/healthz/alb" >/dev/null
curl --fail --silent --show-error --max-time 15 "$base/api/events?page=0&size=1" >/dev/null
printf '%s\n' 'Backend liveness and public database-backed event API passed.'
