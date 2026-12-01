#!/usr/bin/env bash
# Pull git + install/upgrade vpk_access_role on vpk.24erp.com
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
grep -E '"version"' ${ODOO_ROOT}/odoo18-custom-addons/vpk_access_role/__manifest__.py | head -1
PY=${ODOO_ROOT}/odoo18vpk-venv/bin/python
BIN=${ODOO_ROOT}/odoo18/odoo-bin
echo '=== install/upgrade vpk_access_role ==='
\$PY \$BIN -c ${ODOO_CONF} -d ${ODOO_DB} -i vpk_access_role --stop-after-init || \\
  \$PY \$BIN -c ${ODOO_CONF} -d ${ODOO_DB} -u vpk_access_role --stop-after-init
echo '=== verify ==='
\$PY \$BIN shell -c ${ODOO_CONF} -d ${ODOO_DB} --no-http <<'PYIN'
m = env["ir.module.module"].search([("name", "=", "vpk_access_role")], limit=1)
print("state:", m.state)
print("latest_version:", m.latest_version)
PYIN
echo '=== restart ==='
sudo -n systemctl restart odoo18vpk 2>/dev/null || systemctl --user restart odoo18vpk 2>/dev/null || sudo systemctl restart odoo18vpk
systemctl is-active odoo18vpk || true
EOS
