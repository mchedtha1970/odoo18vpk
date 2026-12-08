import logging

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .constants import (
    ENFORCE_PARAM,
    ROLE_NAMES,
    SOD_NON_TRANSACTION,
    SOD_PAIRS,
    SOD_PARAM,
    SOD_SYSTEM_ROLES,
)
from .role_tools import has_role, roles_enforced, user_role_codes

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = "res.users"

    vpk_role_group_ids = fields.Many2many(
        comodel_name="res.groups",
        string="บทบาท (RBAC)",
        compute="_compute_vpk_role_group_ids",
        inverse="_inverse_vpk_role_group_ids",
        domain=[("vpk_role_code", "!=", False)],
        groups="base.group_erp_manager",
    )
    vpk_role_codes = fields.Char(
        string="รหัสบทบาท",
        compute="_compute_vpk_role_group_ids",
        store=True,
        groups="base.group_erp_manager",
    )
    vpk_stock_location_ids = fields.Many2many(
        comodel_name="stock.location",
        relation="vpk_stock_location_user_rel",
        column1="user_id",
        column2="location_id",
        string="คลังย่อยที่รับผิดชอบ",
        domain=[("usage", "=", "internal")],
        help="ผู้ถือบทบาท INV-REQ เห็นใบโอนเข้า/ออกเฉพาะคลังเหล่านี้ (รวมคลังลูก)",
    )
    vpk_sod_exception = fields.Boolean(
        string="ยกเว้นการแบ่งแยกหน้าที่",
        groups="base.group_erp_manager",
        help="ใช้เมื่อบุคลากรไม่พอ ต้องมีคำสั่งแต่งตั้งและเหตุผล ผู้ตรวจสอบภายในทบทวนทุกไตรมาส",
    )
    vpk_sod_exception_reason = fields.Text(
        string="เหตุผล/เลขที่คำสั่งยกเว้น", groups="base.group_erp_manager"
    )
    vpk_sod_conflicts = fields.Char(
        string="บทบาทที่ขัดกัน",
        compute="_compute_vpk_sod_conflicts",
        groups="base.group_erp_manager",
    )

    @api.depends("groups_id")
    def _compute_vpk_role_group_ids(self):
        for user in self:
            roles = user.groups_id.filtered("vpk_role_code")
            user.vpk_role_group_ids = roles
            user.vpk_role_codes = ", ".join(sorted(roles.mapped("vpk_role_code")))

    def _inverse_vpk_role_group_ids(self):
        all_roles = self.env["res.groups"].search([("vpk_role_code", "!=", False)])
        for user in self:
            current = user.groups_id & all_roles
            wanted = user.vpk_role_group_ids
            cmds = [(3, g.id) for g in current - wanted] + [(4, g.id) for g in wanted - current]
            if cmds:
                user.write({"groups_id": cmds})

    @api.depends("groups_id")
    def _compute_vpk_sod_conflicts(self):
        for user in self:
            user.vpk_sod_conflicts = ", ".join(
                f"{a} + {b}" for a, b, _reason in self._vpk_sod_violations(user_role_codes(user))
            )

    @api.model
    def _vpk_sod_violations(self, codes):
        found = [(a, b, reason) for a, b, reason in SOD_PAIRS if a in codes and b in codes]
        for sys_code in SOD_SYSTEM_ROLES:
            if sys_code not in codes:
                continue
            for code in sorted(codes):
                if code.startswith(("SYS-", "ALL-")) or code in SOD_NON_TRANSACTION:
                    continue
                found.append((sys_code, code, _("ผู้ตั้งค่าระบบต้องไม่ทำธุรกรรม")))
        return found

    @api.model
    def _vpk_roles_enforced(self):
        return roles_enforced(self.env)

    def _vpk_has_role(self, *codes):
        self.ensure_one()
        return has_role(self, *codes)

    def _vpk_after_role_change(self, before):
        changed = self.filtered(lambda u: before.get(u.id) != user_role_codes(u))
        if not changed:
            return
        actor = self.env.user
        if not self.env.is_superuser() and roles_enforced(self.env):
            if not has_role(actor, "SYS-SEC", "SYS-SUPER"):
                raise AccessError(_("กำหนดบทบาทได้เฉพาะผู้ถือบทบาท SYS-SEC ผู้ดูแลสิทธิ์"))
            if actor in changed and not has_role(actor, "SYS-SUPER"):
                raise AccessError(_("ผู้ดูแลสิทธิ์กำหนดบทบาทให้ตนเองไม่ได้"))
        mode = self.env["ir.config_parameter"].sudo().get_param(SOD_PARAM, "block")
        if mode == "off":
            return
        for user in changed:
            if user.sudo().vpk_sod_exception:
                continue
            violations = self._vpk_sod_violations(user_role_codes(user))
            if not violations:
                continue
            lines = "\n".join(
                f"- {a} {ROLE_NAMES.get(a, '')} กับ {b} {ROLE_NAMES.get(b, '')}: {reason}"
                for a, b, reason in violations
            )
            message = _("ผู้ใช้ %(user)s ถือบทบาทที่ขัดกัน\n%(lines)s", user=user.name, lines=lines)
            if mode == "block":
                raise ValidationError(message)
            _logger.warning("vpk_access_role SoD: %s", message)

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        users._vpk_after_role_change({user.id: set() for user in users})
        return users

    def write(self, vals):
        before = {user.id: user_role_codes(user) for user in self}
        res = super().write(vals)
        self._vpk_after_role_change(before)
        return res

    @api.constrains("vpk_sod_exception", "vpk_sod_exception_reason")
    def _check_vpk_sod_exception_reason(self):
        for user in self:
            if user.vpk_sod_exception and not (user.vpk_sod_exception_reason or "").strip():
                raise ValidationError(_("ต้องระบุเหตุผลหรือเลขที่คำสั่งเมื่อยกเว้นการแบ่งแยกหน้าที่"))


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    vpk_access_role_enforce_roles = fields.Boolean(
        string="บังคับใช้สิทธิ์ตามบทบาท (RBAC)",
        config_parameter=ENFORCE_PARAM,
        default=False,
    )
    vpk_access_role_sod_mode = fields.Selection(
        [("block", "ห้ามบันทึก"), ("warn", "บันทึกได้แต่เตือนใน Log"), ("off", "ไม่ตรวจ")],
        string="การตรวจบทบาทที่ขัดกัน",
        config_parameter=SOD_PARAM,
        default="block",
    )
