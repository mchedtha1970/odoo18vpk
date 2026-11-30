#!/usr/bin/env bash
# Build zip package for Infra handoff (code + addons + latest VPK-S1 backup).
# Output: dist/odoo18vpk-docker-infra-YYYYMMDD.zip
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO_ROOT="$(cd "${ROOT}/.." && pwd)"
STAMP="$(date -u +%Y%m%d)"
DIST="${ROOT}/dist"
STAGE="${DIST}/stage-odoo18vpk-docker"
ZIP_NAME="odoo18vpk-docker-infra-${STAMP}.zip"
ZIP_PATH="${DIST}/${ZIP_NAME}"

ADDONS_SRC="${ROOT}/odoo18-custom-addons"
if [ -L "${ADDONS_SRC}" ]; then
  ADDONS_SRC="$(cd "${ROOT}" && cd "$(readlink odoo18-custom-addons)" && pwd)"
fi
if [ ! -d "${ADDONS_SRC}" ]; then
  echo "missing addons at ${ADDONS_SRC}" >&2
  exit 1
fi

BACKUP_SRC=""
if ls "${ROOT}"/VPK_S1/VPK-S1-backup-*.tar.gz >/dev/null 2>&1; then
  BACKUP_SRC="$(ls -1t "${ROOT}"/VPK_S1/VPK-S1-backup-*.tar.gz | head -1)"
fi

echo "addons: ${ADDONS_SRC}"
echo "backup: ${BACKUP_SRC:-"(none — Infra must receive dump separately)"}"

rm -rf "${STAGE}"
mkdir -p "${STAGE}/VPK_S1" "${STAGE}/docker" "${DIST}"

# Core compose / docs / env template
cp "${ROOT}/docker-compose.yml" "${STAGE}/"
cp "${ROOT}/INSTALL.md" "${STAGE}/"
cp "${ROOT}/README.md" "${STAGE}/"
cp "${ROOT}/.env.example" "${STAGE}/"
cp "${ROOT}/.dockerignore" "${STAGE}/" 2>/dev/null || true
if [ -f "${ROOT}/.gitignore" ]; then
  cp "${ROOT}/.gitignore" "${STAGE}/"
fi

# docker/ build + ops scripts (exclude pack staging leftovers)
rsync -a \
  --exclude '.DS_Store' \
  "${ROOT}/docker/" "${STAGE}/docker/"

# VPK_S1 docs only (dump/filestore come from backup archive)
cp "${ROOT}/VPK_S1/README.md" "${STAGE}/VPK_S1/" 2>/dev/null || true
cp "${ROOT}/VPK_S1/MANIFEST.txt" "${STAGE}/VPK_S1/" 2>/dev/null || true

# Resolve custom addons (follow symlink); drop .git to keep zip smaller
echo "copying odoo18-custom-addons..."
rsync -a \
  --exclude '.git/' \
  --exclude '.DS_Store' \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude '_cmp.err' \
  --exclude '_cmp.out' \
  "${ADDONS_SRC}/" "${STAGE}/odoo18-custom-addons/"

# Include latest single-file backup inside package (also keep a copy at top level name)
if [ -n "${BACKUP_SRC}" ]; then
  cp "${BACKUP_SRC}" "${STAGE}/VPK_S1/"
  cp "${BACKUP_SRC}" "${DIST}/$(basename "${BACKUP_SRC}")"
  # Pre-extract dump+filestore so Infra can restore without an extra untar step
  echo "extracting backup into staged VPK_S1/ ..."
  tar -xzf "${BACKUP_SRC}" -C "${STAGE}/VPK_S1"
fi

# Handoff checklist (copy of INSTALL checklist section + package facts)
cat > "${STAGE}/CHECKLIST.txt" <<EOF
Odoo 18 VPK — Infra handoff checklist
=====================================
Package: ${ZIP_NAME}
Built (UTC): $(date -u +%Y-%m-%dT%H:%M:%SZ)
Host source: $(hostname -s 2>/dev/null || hostname)
Backup included: ${BACKUP_SRC:-NONE}

Before install
- [ ] Host has Docker + docker compose
- [ ] Ports 8069 and 8080 free (or change in .env)
- [ ] >= 8 GB RAM, >= 20 GB free disk
- [ ] Received this zip (+ backup if marked NONE)

Install
- [ ] unzip to target path (e.g. /opt/odoo18vpk-docker)
- [ ] cp .env.example .env  and set production secrets
- [ ] Confirm VPK_S1/VPK_S1.dump and VPK_S1/filestore/VPK-S1 exist
- [ ] docker compose up -d --build
- [ ] ./docker/restore-vpk-s1.sh

Accept
- [ ] http://<host>:8069 shows database VPK-S1
- [ ] Login OK; attachments open
- [ ] http://<host>:8080 OnlyOffice up
- [ ] ONLYOFFICE JWT matches .env
- [ ] Changed admin_passwd / DB password / JWT for production

Full steps: see INSTALL.md
EOF

# Optional SHA256 of backup for integrity
if [ -n "${BACKUP_SRC}" ] && command -v shasum >/dev/null 2>&1; then
  (
    cd "${STAGE}/VPK_S1"
    shasum -a 256 "$(basename "${BACKUP_SRC}")" > "$(basename "${BACKUP_SRC}").sha256"
  )
fi

rm -f "${ZIP_PATH}"
echo "creating ${ZIP_PATH} ..."
(
  cd "${DIST}"
  # stage dir is named odoo18vpk-docker so unzip yields that folder
  rm -rf "${DIST}/odoo18vpk-docker"
  mv "${STAGE}" "${DIST}/odoo18vpk-docker"
  zip -r -q "${ZIP_NAME}" odoo18vpk-docker \
    -x "*.DS_Store" \
    -x "*__pycache__/*"
  rm -rf "${DIST}/odoo18vpk-docker"
)

ls -lh "${ZIP_PATH}"
echo
echo "Package ready:"
echo "  ${ZIP_PATH}"
if [ -n "${BACKUP_SRC}" ]; then
  echo "  backup also copied to: ${DIST}/$(basename "${BACKUP_SRC}")"
fi
echo
echo "Send to Infra:"
echo "  1) ${ZIP_PATH}"
echo "  2) Point them to INSTALL.md + CHECKLIST.txt inside the zip"
echo
# size hint
du -h "${ZIP_PATH}"
