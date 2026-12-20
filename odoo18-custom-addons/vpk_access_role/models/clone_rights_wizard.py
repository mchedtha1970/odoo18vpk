from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .role_tools import has_role, roles_enforced


class VpkCloneRightsWizard(models.TransientModel):
    _name = "vpk.clone.rights.wizard"
    _description = "clone สิทธิและเมนูจากผู้ใช้หนึ่งไปอีกผู้ใช้"

    source_user_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ใช้ต้นทาง",
        required=True,
        domain=[("share", "=", False)],
    )
    target_user_ids = fields.Many2many(
        comodel_name="res.users",
        relation="vpk_clone_rights_wizard_target_rel",
        column1="wizard_id",
        column2="user_id",
        string="ผู้ใช้ปลายทาง",
        domain="[('share', '=', False), ('id', '!=', source_user_id)]",
    )
    state = fields.Selection(
        [("draft", "ก่อนยืนยัน"), ("done", "ทำรายการแล้ว")],
        default="draft",
        required=True,
    )
    result_line_ids = fields.One2many(
        comodel_name="vpk.clone.rights.wizard.line",
        inverse_name="wizard_id",
        string="ผลรายคน",
    )
    success_count = fields.Integer(string="สำเร็จ", compute="_compute_result_counts")
    fail_count = fields.Integer(string="ไม่สำเร็จ", compute="_compute_result_counts")
    all_success = fields.Boolean(compute="_compute_result_counts")

    @api.depends("result_line_ids.success", "state")
    def _compute_result_counts(self):
        for wizard in self:
            lines = wizard.result_line_ids
            wizard.success_count = len(lines.filtered("success"))
            wizard.fail_count = len(lines.filtered(lambda line: not line.success))
            wizard.all_success = bool(lines) and wizard.fail_count == 0

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        source_id = values.get("source_user_id") or self.env.context.get("default_source_user_id")
        if not source_id:
            raise UserError(_("ไม่พบผู้ใช้ต้นทาง"))
        source = self.env["res.users"].browse(source_id).exists()
        if not source:
            raise UserError(_("ไม่พบผู้ใช้ต้นทาง"))
        if source.share:
            raise UserError(_("clone ได้เฉพาะผู้ใช้ภายใน"))
        self._vpk_check_clone_access()
        return values

    @api.model
    def _vpk_check_clone_access(self):
        if self.env.is_superuser():
            return
        actor = self.env.user
        if not roles_enforced(self.env):
            if not actor.has_group("base.group_erp_manager"):
                raise AccessError(_("กำหนดบทบาทได้เฉพาะผู้ถือบทบาท SYS-SEC ผู้ดูแลสิทธิ์"))
            return
        can_assign_roles = has_role(actor, "SYS-SEC", "SYS-SUPER")
        can_toggle_menus = actor.has_group("base.group_system") or can_assign_roles
        if not can_assign_roles:
            raise AccessError(_("กำหนดบทบาทได้เฉพาะผู้ถือบทบาท SYS-SEC ผู้ดูแลสิทธิ์"))
        if not can_toggle_menus:
            raise AccessError(
                _("เปิด-ปิดเมนูรายผู้ใช้ได้เฉพาะผู้ถือบทบาท SYS-SEC ผู้ดูแลสิทธิ์ หรือผู้ดูแลระบบ")
            )

    def _vpk_source_snapshot(self, source):
        source.ensure_one()
        sudo_source = source.sudo()
        return {
            "rbac_ids": set(source._vpk_rbac_role_groups().ids),
            "function_ids": set(source._vpk_held_function_role_groups().ids),
            "group_ids": set(sudo_source.groups_id.ids),
            "department_ids": set(sudo_source.vpk_department_analytic_ids.ids),
            "location_ids": set(sudo_source.vpk_stock_location_ids.ids),
            "sod_exception": bool(sudo_source.vpk_sod_exception),
            "sod_reason": sudo_source.vpk_sod_exception_reason or "",
            "hidden_ids": set(sudo_source.vpk_hidden_menu_ids.ids),
            "grant_ids": set(sudo_source.vpk_grant_menu_ids.ids),
            "menu_ids": set(source._vpk_current_menu_ids()),
        }

    def _vpk_assert_source_unchanged(self, source, snapshot):
        current = self._vpk_source_snapshot(source)
        watched = (
            "rbac_ids",
            "function_ids",
            "group_ids",
            "department_ids",
            "location_ids",
            "sod_exception",
            "sod_reason",
            "hidden_ids",
            "grant_ids",
            "menu_ids",
        )
        if any(current[key] != snapshot[key] for key in watched):
            raise UserError(_("ผู้ใช้ต้นทางถูกเปลี่ยนระหว่าง clone"))

    def _vpk_target_before_snapshot(self, target):
        sudo_target = target.sudo()
        return {
            "group_ids": set(sudo_target.groups_id.ids),
            "rbac_ids": set(target._vpk_rbac_role_groups().ids),
            "function_ids": set(target._vpk_held_function_role_groups().ids),
            "department_ids": set(sudo_target.vpk_department_analytic_ids.ids),
            "location_ids": set(sudo_target.vpk_stock_location_ids.ids),
            "sod_exception": bool(sudo_target.vpk_sod_exception),
            "sod_reason": sudo_target.vpk_sod_exception_reason or "",
            "company_ids": set(sudo_target.company_ids.ids),
            "company_id": sudo_target.company_id.id,
        }

    def _vpk_check_target_before_write(self, source, target):
        if target.share:
            raise UserError(_("ปลายทางต้องเป็นผู้ใช้ภายใน"))
        if target == source:
            raise UserError(_("ปลายทางต้องไม่ใช่ผู้ใช้ต้นทาง"))
        actor = self.env.user
        if (
            roles_enforced(self.env)
            and has_role(actor, "SYS-SEC")
            and not has_role(actor, "SYS-SUPER")
            and target == actor
        ):
            raise AccessError(_("ผู้ดูแลสิทธิ์กำหนดบทบาทให้ตนเองไม่ได้"))

    def _vpk_merge_roles(self, source, target):
        groups_to_add = (
            source._vpk_rbac_role_groups() | source._vpk_held_function_role_groups()
        ) - target.groups_id
        if groups_to_add:
            target.write({"groups_id": [(4, group.id) for group in groups_to_add]})

    def _vpk_protected_menu_mismatch(self, target, source_menu_ids, target_menu_ids):
        if not (
            target.has_group("base.group_system")
            or has_role(target, "SYS-SEC", "SYS-SUPER")
        ):
            return False
        protected_ids = self.env["ir.ui.menu"]._vpk_protected_menu_ids()
        extra_protected = (target_menu_ids & protected_ids) - source_menu_ids
        missing_protected = (source_menu_ids & protected_ids) - target_menu_ids
        return bool(extra_protected or missing_protected)

    def _vpk_verify_clone_result(self, source, target, source_snapshot, before):
        target.invalidate_recordset()
        target_menu_ids = set(target._vpk_current_menu_ids())
        source_menu_ids = source_snapshot["menu_ids"]
        if target_menu_ids != source_menu_ids:
            if self._vpk_protected_menu_mismatch(target, source_menu_ids, target_menu_ids):
                raise UserError(_("ชุดเมนูตรงกับต้นทางไม่ได้เพราะเมนูระบบที่ป้องกัน"))
            raise UserError(_("ชุดเมนูตรงกับต้นทางไม่ได้"))

        target_rbac_ids = set(target._vpk_rbac_role_groups().ids)
        target_function_ids = set(target._vpk_held_function_role_groups().ids)
        if not source_snapshot["rbac_ids"].issubset(target_rbac_ids):
            raise UserError(_("ปลายทางยังไม่มีบทบาท RBAC ของต้นทางครบ"))
        if not source_snapshot["function_ids"].issubset(target_function_ids):
            raise UserError(_("ปลายทางยังไม่มีบทบาทตามหน้าที่ของต้นทางครบ"))
        if not before["rbac_ids"].issubset(target_rbac_ids):
            raise UserError(_("บทบาท RBAC เดิมของปลายทางถูกถอน"))
        if not before["function_ids"].issubset(target_function_ids):
            raise UserError(_("บทบาทตามหน้าที่เดิมของปลายทางถูกถอน"))

        sudo_target = target.sudo()
        if set(sudo_target.vpk_department_analytic_ids.ids) != before["department_ids"]:
            raise UserError(_("หน่วยงานที่รับผิดชอบของปลายทางถูกเปลี่ยน"))
        if set(sudo_target.vpk_stock_location_ids.ids) != before["location_ids"]:
            raise UserError(_("คลังย่อยที่รับผิดชอบของปลายทางถูกเปลี่ยน"))
        if bool(sudo_target.vpk_sod_exception) != before["sod_exception"]:
            raise UserError(_("การยกเว้นการแบ่งแยกหน้าที่ของปลายทางถูกเปลี่ยน"))
        if (sudo_target.vpk_sod_exception_reason or "") != before["sod_reason"]:
            raise UserError(_("เหตุผลการยกเว้นการแบ่งแยกหน้าที่ของปลายทางถูกเปลี่ยน"))
        if set(sudo_target.company_ids.ids) != before["company_ids"] or sudo_target.company_id.id != before["company_id"]:
            raise UserError(_("บริษัทของปลายทางถูกเปลี่ยน"))

        after_groups = sudo_target.groups_id
        if set(before["group_ids"]) - set(after_groups.ids):
            raise UserError(_("กลุ่มสิทธิ์เดิมของปลายทางถูกถอน"))
        added_groups = source._vpk_rbac_role_groups() | source._vpk_held_function_role_groups()
        allowed_groups = (
            self.env["res.groups"].browse(list(before["group_ids"]))
            | added_groups
            | added_groups.mapped("trans_implied_ids")
        )
        unexpected = after_groups - allowed_groups
        if unexpected:
            raise UserError(_("มีการเพิ่มกลุ่มสิทธิ์นอกบทบาท VPK ของปลายทาง"))

    def _vpk_clone_one(self, source, target, source_snapshot):
        self._vpk_check_target_before_write(source, target)
        before = self._vpk_target_before_snapshot(target)
        self._vpk_merge_roles(source, target)
        target._vpk_align_menus_to_source(source_snapshot["menu_ids"])
        self._vpk_verify_clone_result(source, target, source_snapshot, before)

    def _vpk_error_message(self, err):
        if isinstance(err, (AccessError, UserError, ValidationError)):
            return err.args[0] if err.args else str(err)
        return str(err) or _("clone ไม่สำเร็จ")

    def action_confirm(self):
        self.ensure_one()
        self._vpk_check_clone_access()
        source = self.source_user_id
        if not source:
            raise UserError(_("ไม่พบผู้ใช้ต้นทาง"))
        if source.share:
            raise UserError(_("clone ได้เฉพาะผู้ใช้ภายใน"))
        if not self.target_user_ids:
            raise UserError(_("ต้องเลือกผู้ใช้ปลายทางอย่างน้อย 1 คน"))

        source_snapshot = self._vpk_source_snapshot(source)
        line_vals = []
        for target in self.target_user_ids:
            try:
                with self.env.cr.savepoint():
                    self._vpk_clone_one(source, target, source_snapshot)
                line_vals.append({
                    "user_id": target.id,
                    "success": True,
                    "message": _("สำเร็จ"),
                })
            except Exception as err:
                self.env.invalidate_all()
                line_vals.append({
                    "user_id": target.id,
                    "success": False,
                    "message": self._vpk_error_message(err),
                })

        self._vpk_assert_source_unchanged(source, source_snapshot)
        self.write({
            "state": "done",
            "result_line_ids": [(5, 0, 0)] + [(0, 0, vals) for vals in line_vals],
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("clone สิทธิและเมนู"),
            "res_model": "vpk.clone.rights.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class VpkCloneRightsWizardLine(models.TransientModel):
    _name = "vpk.clone.rights.wizard.line"
    _description = "ผล clone สิทธิและเมนูรายคน"
    _order = "id"

    wizard_id = fields.Many2one(
        comodel_name="vpk.clone.rights.wizard",
        required=True,
        ondelete="cascade",
    )
    user_id = fields.Many2one("res.users", string="ผู้ใช้ปลายทาง", required=True)
    success = fields.Boolean(string="สำเร็จ")
    message = fields.Char(string="ผล")
