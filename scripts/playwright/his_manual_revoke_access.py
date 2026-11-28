"""ถอนสิทธิ์ชั่วคราวหลังจับภาพคู่มือ HIS."""
GRANT = False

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
cmds = []
for xmlid in XMLIDS:
    grp = env.ref(xmlid)
    cmds.append((3, grp.id))
user.write({"groups_id": cmds})
env.cr.commit()
print("revoked", LOGIN)
for xmlid in XMLIDS:
    print(xmlid, user.has_group(xmlid))