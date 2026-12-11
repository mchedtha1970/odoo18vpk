#!/usr/bin/env bash
# Pull git + install/upgrade Odoo modules on vpk.24erp.com
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1090
source "${ROOT}/vpk-24erp.env"

chmod +x "${ROOT}/vpk-24erp-ssh.sh"

"${ROOT}/vpk-24erp-ssh.sh" <<EOS
set -e
cd ${ODOO_ROOT}
echo '=== git pull ==='
git fetch origin main
git pull origin main
git log -1 --oneline
PY=${ODOO_ROOT}/odoo18vpk-venv/bin/python
BIN=${ODOO_ROOT}/odoo18/odoo-bin
MODULES='vpk_access_role vpk_login_page vpk_procurement_web_publish'
for mod in \$MODULES; do
  echo "=== install/upgrade \$mod ==="
  \$PY \$BIN -c ${ODOO_CONF} -d ${ODOO_DB} -u \$mod --stop-after-init 2>/dev/null || \\
    \$PY \$BIN -c ${ODOO_CONF} -d ${ODOO_DB} -i \$mod --stop-after-init
done
echo '=== verify ==='
\$PY \$BIN shell -c ${ODOO_CONF} -d ${ODOO_DB} --no-http <<'PYIN'
for name in ("vpk_access_role", "vpk_login_page", "vpk_procurement_web_publish"):
    m = env["ir.module.module"].search([("name", "=", name)], limit=1)
    print(name, "state:", m.state, "version:", m.latest_version)
PYIN
echo '=== restart ==='
sudo -n systemctl restart odoo18vpk 2>/dev/null || systemctl --user restart odoo18vpk 2>/dev/null || sudo systemctl restart odoo18vpk
systemctl is-active odoo18vpk || true
EOS
