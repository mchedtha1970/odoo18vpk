from odoo import fields, models

from .role_tools import user_role_codes


class ResGroups(models.Model):
    _inherit = "res.groups"

    vpk_role_code = fields.Char(string="รหัสบทบาท VPK", index=True, readonly=True)

    def write(self, vals):
        role_groups = self.filtered("vpk_role_code")
        if "users" not in vals or not role_groups:
            return super().write(vals)
        users_before = role_groups.users
        before = {user.id: user_role_codes(user) for user in users_before}
        res = super().write(vals)
        users = users_before | role_groups.users
        for user in users - users_before:
            before[user.id] = set()
        users._vpk_after_role_change(before)
        return res
