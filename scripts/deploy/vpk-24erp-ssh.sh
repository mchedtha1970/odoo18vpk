#!/usr/bin/env bash
# SSH to vpk.24erp.com using password from vpk-24erp.env (gitignored).
# Usage:
#   ./vpk-24erp-ssh.sh 'remote command'
#   ./vpk-24erp-ssh.sh <<'EOF'
#   remote multiline script
#   EOF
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

SSHPASS_BIN=""
if command -v sshpass >/dev/null 2>&1; then
  SSHPASS_BIN="$(command -v sshpass)"
elif [ -x /opt/homebrew/bin/sshpass ]; then
  SSHPASS_BIN=/opt/homebrew/bin/sshpass
elif [ -x /usr/local/bin/sshpass ]; then
  SSHPASS_BIN=/usr/local/bin/sshpass
fi

REMOTE_CMD=""
if [ "$#" -gt 0 ]; then
  REMOTE_CMD="$*"
elif [ ! -t 0 ]; then
  REMOTE_CMD="$(cat)"
else
  echo "usage: $0 'remote command'  OR  $0 <<'EOF' ... EOF" >&2
  exit 1
fi

B64="$(printf '%s' "${REMOTE_CMD}" | base64 | tr -d '\n')"
# Decode on Linux server (base64 -d). Mac hosts use base64 -D for local tests.
REMOTE_WRAP="echo '${B64}' | base64 -d | bash -s"

if [ -n "${SSHPASS_BIN}" ]; then
  SSHPASS="${SSH_PASS}" "${SSHPASS_BIN}" -e \
    ssh -o StrictHostKeyChecking=accept-new \
        -o PreferredAuthentications=password \
        -o PubkeyAuthentication=no \
        "${SSH_HOST}" "${REMOTE_WRAP}"
  exit $?
fi

EXPECT_PASS="${SSH_PASS}" EXPECT_HOST="${SSH_HOST}" EXPECT_WRAP="${REMOTE_WRAP}" expect <<'EOF'
set timeout 1800
log_user 1
set pass $env(EXPECT_PASS)
set host $env(EXPECT_HOST)
set wrap $env(EXPECT_WRAP)
spawn ssh -o StrictHostKeyChecking=accept-new -o PreferredAuthentications=password -o PubkeyAuthentication=no $host "$wrap"
expect {
  -re {(?i)password:} {
    send -- "$pass\r"
    exp_continue
  }
  eof
}
catch wait result
set code [lindex $result 3]
if {$code == ""} { set code 1 }
exit $code
EOF
