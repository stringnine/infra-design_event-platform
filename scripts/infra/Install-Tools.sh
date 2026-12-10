#!/bin/bash
# Linux x86_64 CI 정적 검사 도구만 설치. AWS 호출·자원 작업 없음.
set -Eeuo pipefail
install_root=${1:?Usage: Install-Tools.sh absolute-output-directory}
case "$install_root" in /*) ;; *) printf '%s\n' 'An absolute installation directory is required.' >&2; exit 1 ;; esac
mkdir -p "$install_root" "$HOME/.docker/cli-plugins"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 \
  https://github.com/koalaman/shellcheck/releases/download/v0.12.0/shellcheck-v0.12.0.linux.x86_64.tar.gz \
  -o "$install_root/shellcheck.tar.gz"
printf '%s  %s\n' 11b3672390576d2dc9d7172d52d51a90f917100b07e0f840a1a96bcc6bc9294e "$install_root/shellcheck.tar.gz" | sha256sum --check --status
tar -xzf "$install_root/shellcheck.tar.gz" -C "$install_root"
install -m 0755 "$install_root/shellcheck-v0.12.0/shellcheck" "$install_root/shellcheck"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 \
  https://github.com/docker/compose/releases/download/v2.40.3/docker-compose-linux-x86_64 \
  -o "$HOME/.docker/cli-plugins/docker-compose"
printf '%s  %s\n' dba9d98e1ba5bfe11d88c99b9bd32fc4a0624a30fafe68eea34d61a3e42fd372 "$HOME/.docker/cli-plugins/docker-compose" | sha256sum --check --status
chmod 0755 "$HOME/.docker/cli-plugins/docker-compose"
