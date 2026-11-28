"""ชั่วคราว: ให้ uat.gfmis เห็น Settings + เมนู HIS สำหรับจับภาพคู่มือ (รันใน odoo shell)."""
from __future__ import annotations

GRANT = True  # ตั้ง False ใน revoke script

LOGIN = "uat.gfmis"
XMLIDS = [
    "base.group_system",
    "vpk_his_api.group_his_manager",
    "vpk_his_api.group_his_accountant",
    "vpk_his_api.group_his_pharmacist",
    "vpk_his_api.group_his_user",
    "stock.group_stock_manager",
]

user = env["res.users"].sudo().search([("login", "=", LOGIN)], limit=1)
if not user:
    raise SystemExit(f"no user {LOGIN}")

cmds = []
for xmlid in XMLIDS:
    grp = env.ref(xmlid)
    cmds.append((4 if GRANT else 3, grp.id))

user.write({"groups_id": cmds})
env.cr.commit()
for xmlid in XMLIDS:
    print(xmlid, user.has_group(xmlid))