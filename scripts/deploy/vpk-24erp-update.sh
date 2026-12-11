#!/usr/bin/env bash
# Pull git + install/upgrade Odoo modules on vpk.24erp.com
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1090
source "${ROOT}/vpk-24erp.env"

chmod +x "${ROOT}/vpk-24erp-ssh.sh"

"${ROOT}/vpk-24erp-ssh.sh" <<EOS
set -e
SUDO() { printf '%s\n' '${SSH_PASS}' | sudo -S -p '' "\$@"; }
LOG=/tmp/vpk-24erp-update-\$(date +%Y%m%d-%H%M%S).log
exec > >(tee -a "\$LOG") 2>&1
echo "LOG=\$LOG"
cd ${ODOO_ROOT}
echo "=== \$(date -Is) git pull ==="
git fetch origin main
git pull --ff-only origin main
git log -1 --oneline
PY=${ODOO_ROOT}/odoo18vpk-venv/bin/python
BIN=${ODOO_ROOT}/odoo18/odoo-bin
MODULES='vpk_access_role,vpk_login_page,vpk_procurement_web_publish'
echo "=== \$(date -Is) stop odoo18vpk (avoid DB lock during -u) ==="
SUDO systemctl stop odoo18vpk
echo "=== \$(date -Is) upgrade modules: \$MODULES ==="
echo "(this often takes 3–15 minutes; log streams below)"
\$PY \$BIN -c ${ODOO_CONF} -d ${ODOO_DB} -u \$MODULES --stop-after-init --no-http || {
  echo "UPGRADE_FAILED rc=\$?"
  SUDO systemctl start odoo18vpk || true
  exit 1
}
echo "=== \$(date -Is) verify module state ==="
\$PY \$BIN shell -c ${ODOO_CONF} -d ${ODOO_DB} --no-http <<'PYIN'
for name in ("vpk_access_role", "vpk_login_page", "vpk_procurement_web_publish"):
    m = env["ir.module.module"].search([("name", "=", name)], limit=1)
    print(name, "state:", m.state, "version:", m.latest_version)
PYIN
echo "=== \$(date -Is) start odoo18vpk ==="
SUDO systemctl start odoo18vpk
sleep 2
systemctl is-active odoo18vpk
echo "=== \$(date -Is) done ==="
EOS