#!/usr/bin/env bash
# SSH to vpk.24erp.com using password from vpk-24erp.env (gitignored).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="${ROOT}/vpk-24erp.env"
if [ ! -f "${ENV_FILE}" ]; then
  echo "missing ${ENV_FILE} — cp vpk-24erp.env.example and set SSH_PASS" >&2
  exit 1
fi
# shellcheck disable=SC1090
source "${ENV_FILE}"

: "${SSH_HOST:?}"
: "${SSH_PASS:?}"

_sshpass_bin() {
  command -v sshpass 2>/dev/null || true
  [ -x /opt/homebrew/bin/sshpass ] && echo /opt/homebrew/bin/sshpass
  [ -x /usr/local/bin/sshpass ] && echo /usr/local/bin/sshpass
}

run_ssh() {
  local sshpass_bin
  sshpass_bin="$(_sshpass_bin | head -1)"
  if [ -n "${sshpass_bin}" ]; then
    SSHPASS="${SSH_PASS}" "${sshpass_bin}" -e \
      ssh -o StrictHostKeyChecking=accept-new "${SSH_HOST}" "$@"
    return
  fi
  local remote_cmd
  remote_cmd=$(printf '%q ' "$@")
  expect <<EOF
set timeout 900
log_user 1
spawn ssh -o StrictHostKeyChecking=accept-new ${SSH_HOST} ${remote_cmd}
expect {
  -re {(?i)password:} {
    send "${SSH_PASS}\r"
    exp_continue
  }
  eof
}
EOF
}

if [ "$#" -eq 0 ]; then
  run_ssh -t bash -l
else
  run_ssh "$@"
fi