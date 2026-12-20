from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import str2bool

from .constants import BOOTSTRAP_PARAM

ROLE_FLAGS = (
    ("vpk_role_department", "vpk_access_role.group_role_department", "หน่วยงานผู้ขอ"),
    ("vpk_role_budget", "vpk_access_role.group_role_budget", "หน่วยงบประมาณ"),
    ("vpk_role_procurement", "vpk_access_role.group_role_procurement", "พัสดุและจัดซื้อ"),
    ("vpk_role_warehouse", "vpk_access_role.group_role_warehouse", "คลังสินค้า"),
    ("vpk_role_asset", "vpk_access_role.group_role_asset", "ทรัพย์สิน"),
    ("vpk_role_maintenance", "vpk_access_role.group_role_maintenance", "ช่างซ่อมบำรุง"),
    ("vpk_role_payable", "vpk_access_role.group_role_payable", "เจ้าหนี้"),
    ("vpk_role_finance", "vpk_access_role.group_role_finance", "การเงิน"),
    ("vpk_role_account", "vpk_access_role.group_role_account", "บัญชี"),
    ("vpk_role_warehouse_head", "vpk_access_role.group_role_warehouse_head", "หัวหน้าคลัง"),
    ("vpk_role_finance_head", "vpk_access_role.group_role_finance_head", "หัวหน้าการเงิน"),
    ("vpk_role_account_head", "vpk_access_role.group_role_account_head", "หัวหน้าบัญชี"),
)


class ResUsers(models.Model):
    _inherit = "res.users"

    vpk_department_analytic_ids = fields.Many2many(
        comodel_name="account.analytic.account",
        relation="vpk_budget_analytic_user_rel",
        column1="user_id",
        column2="analytic_account_id",
        string="หน่วยงานที่รับผิดชอบ",
        help=(
            "บัญชีวิเคราะห์ของหน่วยงาน ใช้จำกัดคำของบ แผ่นตรวจนับ "
            "และใบขอซื้อของหน่วยงาน ร่วมกับหน่วยงานบนข้อมูลพนักงาน"
        ),
    )
    vpk_role_department = fields.Boolean(
        string="หน่วยงานผู้ขอ", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_department",
        groups="base.group_system",
    )
    vpk_role_budget = fields.Boolean(
        string="หน่วยงบประมาณ", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_budget",
        groups="base.group_system",
    )
    vpk_role_procurement = fields.Boolean(
        string="พัสดุและจัดซื้อ", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_procurement",
        groups="base.group_system",
    )
    vpk_role_warehouse = fields.Boolean(
        string="คลังสินค้า", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_warehouse",
        groups="base.group_system",
    )
    vpk_role_asset = fields.Boolean(
        string="ทรัพย์สิน", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_asset",
        groups="base.group_system",
    )
    vpk_role_maintenance = fields.Boolean(
        string="ช่างซ่อมบำรุง", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_maintenance",
        groups="base.group_system",
    )
    vpk_role_payable = fields.Boolean(
        string="เจ้าหนี้", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_payable",
        groups="base.group_system",
    )
    vpk_role_finance = fields.Boolean(
        string="การเงิน", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_finance",
        groups="base.group_system",
    )
    vpk_role_account = fields.Boolean(
        string="บัญชี", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_account",
        groups="base.group_system",
    )
    vpk_role_warehouse_head = fields.Boolean(
        string="หัวหน้าคลัง", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_warehouse_head",
        groups="base.group_system",
    )
    vpk_role_finance_head = fields.Boolean(
        string="หัวหน้าการเงิน", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_finance_head",
        groups="base.group_system",
    )
    vpk_role_account_head = fields.Boolean(
        string="หัวหน้าบัญชี", compute="_compute_vpk_roles", inverse="_inverse_vpk_role_account_head",
        groups="base.group_system",
    )
    vpk_role_labels = fields.Char(
        string="บทบาท",
        compute="_compute_vpk_roles",
        store=True,
        groups="base.group_system",
    )

    @api.depends("groups_id")
    def _compute_vpk_roles(self):
        groups = {
            xmlid: self.env.ref(xmlid, raise_if_not_found=False)
            for _field, xmlid, _label in ROLE_FLAGS
        }
        for user in self:
            labels = []
            for field_name, xmlid, label in ROLE_FLAGS:
                group = groups.get(xmlid)
                enabled = bool(group) and group in user.groups_id
                user[field_name] = enabled
                if enabled:
                    labels.append(label)
            user.vpk_role_labels = ", ".join(labels)

    def _vpk_set_role(self, field_name, xmlid):
        if self.env.context.get("vpk_setting_role"):
            return
        group = self.env.ref(xmlid, raise_if_not_found=False)
        if not group:
            return
        for user in self:
            user.with_context(vpk_setting_role=True).write(
                {"groups_id": [(4 if user[field_name] else 3, group.id)]}
            )

    def _inverse_vpk_role_department(self):
        self._vpk_set_role("vpk_role_department", "vpk_access_role.group_role_department")

    def _inverse_vpk_role_budget(self):
        self._vpk_set_role("vpk_role_budget", "vpk_access_role.group_role_budget")

    def _inverse_vpk_role_procurement(self):
        self._vpk_set_role("vpk_role_procurement", "vpk_access_role.group_role_procurement")

    def _inverse_vpk_role_warehouse(self):
        self._vpk_set_role("vpk_role_warehouse", "vpk_access_role.group_role_warehouse")

    def _inverse_vpk_role_asset(self):
        self._vpk_set_role("vpk_role_asset", "vpk_access_role.group_role_asset")

    def _inverse_vpk_role_maintenance(self):
        self._vpk_set_role("vpk_role_maintenance", "vpk_access_role.group_role_maintenance")

    def _inverse_vpk_role_payable(self):
        self._vpk_set_role("vpk_role_payable", "vpk_access_role.group_role_payable")

    def _inverse_vpk_role_finance(self):
        self._vpk_set_role("vpk_role_finance", "vpk_access_role.group_role_finance")

    def _inverse_vpk_role_account(self):
        self._vpk_set_role("vpk_role_account", "vpk_access_role.group_role_account")

    def _inverse_vpk_role_warehouse_head(self):
        self._vpk_set_role("vpk_role_warehouse_head", "vpk_access_role.group_role_warehouse_head")

    def _inverse_vpk_role_finance_head(self):
        self._vpk_set_role("vpk_role_finance_head", "vpk_access_role.group_role_finance_head")

    def _inverse_vpk_role_account_head(self):
        self._vpk_set_role("vpk_role_account_head", "vpk_access_role.group_role_account_head")

    @api.onchange("vpk_role_warehouse_head")
    def _onchange_vpk_role_warehouse_head(self):
        if self.vpk_role_warehouse_head:
            self.vpk_role_warehouse = True

    @api.onchange("vpk_role_finance_head")
    def _onchange_vpk_role_finance_head(self):
        if self.vpk_role_finance_head:
            self.vpk_role_finance = True

    @api.onchange("vpk_role_account_head")
    def _onchange_vpk_role_account_head(self):
        if self.vpk_role_account_head:
            self.vpk_role_account = True

    @api.onchange("vpk_role_warehouse", "vpk_role_finance", "vpk_role_account")
    def _onchange_vpk_role_keep_head(self):
        if self.vpk_role_warehouse_head:
            self.vpk_role_warehouse = True
        if self.vpk_role_finance_head:
            self.vpk_role_finance = True
        if self.vpk_role_account_head:
            self.vpk_role_account = True

    @api.model
    def vpk_bootstrap_mode_enabled(self):
        value = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(BOOTSTRAP_PARAM, "False")
        )
        return str2bool(value)

    @api.model
    def _vpk_all_role_groups(self):
        groups = self.env["res.groups"]
        for _field, xmlid, _label in ROLE_FLAGS:
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if group:
                groups |= group
        return groups

    @api.model
    def _vpk_function_role_groups(self):
        """กลุ่มบทบาทตามหน้าที่ 12 กลุ่มบนหน้ากำหนดสิทธิ์ รวมหัวหน้าคลัง หัวหน้าการเงิน หัวหน้าบัญชี"""
        return self._vpk_all_role_groups()

    def _vpk_held_function_role_groups(self):
        self.ensure_one()
        return self.groups_id & self._vpk_function_role_groups()

    def _vpk_rbac_role_groups(self):
        self.ensure_one()
        return self.groups_id.filtered("vpk_role_code")

    def _vpk_clone_rights_wizard_action(self):
        self.ensure_one()
        wizard_model = self.env["vpk.clone.rights.wizard"]
        wizard_model._vpk_check_clone_access()
        if self.share:
            raise UserError(_("clone ได้เฉพาะผู้ใช้ภายใน"))
        return {
            "type": "ir.actions.act_window",
            "name": _("clone สิทธิและเมนู"),
            "res_model": "vpk.clone.rights.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_source_user_id": self.id},
        }

    def action_open_vpk_clone_rights_wizard(self):
        self.ensure_one()
        return self._vpk_clone_rights_wizard_action()

    def action_vpk_clone_rights_from_list(self):
        if len(self) != 1:
            raise UserError(_("ต้องเลือกต้นทาง 1 คน"))
        return self._vpk_clone_rights_wizard_action()

    @api.model
    def _vpk_internal_users_domain(self, exclude_privileged=True):
        domain = [("share", "=", False), ("active", "=", True)]
        if exclude_privileged:
            skip = {
                self.env.ref("base.user_root").id,
                self.env.ref("base.public_user").id,
            }
            try:
                skip.add(self.env.ref("base.user_admin").id)
            except ValueError:
                pass
            domain.append(("id", "not in", list(skip)))
        return domain

    def _vpk_grant_all_role_groups(self):
        groups = self._vpk_all_role_groups()
        cmds = [(4, group.id) for group in groups]
        for user in self:
            user.write({"groups_id": cmds})

    def _vpk_revoke_all_role_groups(self):
        groups = self._vpk_all_role_groups()
        cmds = [(3, group.id) for group in groups]
        for user in self:
            user.write({"groups_id": cmds})

    @api.model
    def vpk_grant_all_internal_users(self, exclude_privileged=True):
        users = self.sudo().search(self._vpk_internal_users_domain(exclude_privileged))
        users._vpk_grant_all_role_groups()
        return len(users)

    @api.model
    def vpk_revoke_all_internal_users(self, exclude_privileged=True):
        users = self.sudo().search(self._vpk_internal_users_domain(exclude_privileged))
        users._vpk_revoke_all_role_groups()
        return len(users)

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        users.filtered("vpk_department_analytic_ids")._vpk_sync_inventory_departments()
        if self.vpk_bootstrap_mode_enabled():
            bootstrap_users = users.filtered(lambda u: not u.share and u.active)
            bootstrap_users._vpk_grant_all_role_groups()
        return users

    def write(self, vals):
        res = super().write(vals)
        if "vpk_department_analytic_ids" in vals and not self.env.context.get(
            "vpk_skip_department_sync"
        ):
            self._vpk_sync_inventory_departments()
        return res

    def _vpk_sync_inventory_departments(self):
        for user in self:
            departments = user.vpk_department_analytic_ids
            if user.asset_inventory_analytic_ids != departments:
                user.with_context(
                    vpk_skip_department_sync=True
                ).asset_inventory_analytic_ids = departments
