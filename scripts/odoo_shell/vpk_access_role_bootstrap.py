# มอบหรือถอนบทบาท VPK ครบ (ดูโมดูล vpk_access_role)
#   docker compose exec odoo odoo shell -c /etc/odoo/odoo.conf -d VPK-S1 --no-http \\
#     < scripts/odoo_shell/vpk_access_role_bootstrap.py
GRANT = True  # False = ถอนบทบาท VPK ออกจากกลุ่มบทบาท 12 ตัว
LOGIN = None  # เช่น "uat.dept" — ว่าง = ทุกผู้ใช้ภายใน
EXCLUDE_PRIVILEGED = True  # ไม่แตะ root / admin / public

Users = env["res.users"].sudo()
if LOGIN:
    user = Users.search([("login", "=", LOGIN)], limit=1)
    if not user:
        raise SystemExit(f"no user {LOGIN}")
    if GRANT:
        user._vpk_grant_all_role_groups()
    else:
        user._vpk_revoke_all_role_groups()
    count = 1
    users = user
else:
    if GRANT:
        count = Users.vpk_grant_all_internal_users(EXCLUDE_PRIVILEGED)
    else:
        count = Users.vpk_revoke_all_internal_users(EXCLUDE_PRIVILEGED)
    users = Users.search(Users._vpk_internal_users_domain(EXCLUDE_PRIVILEGED))

env.cr.commit()
print("grant" if GRANT else "revoke", "count=", count)
for u in users[:20]:
    print(u.login, u.vpk_role_labels or "-")
if len(users) > 20:
    print("... +%s more" % (len(users) - 20))