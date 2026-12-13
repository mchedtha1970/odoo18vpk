from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .role_tools import has_role, roles_enforced


class ResUsers(models.Model):
    _inherit = "res.users"

    vpk_hidden_menu_ids = fields.Many2many(
        comodel_name="ir.ui.menu",
        relation="vpk_access_role_hidden_menu_user_rel",
        column1="user_id",
        column2="menu_id",
        string="เมนูที่ปิดการมองเห็น",
        groups="base.group_erp_manager",
        help="เมนูที่ปิดการมองเห็นเฉพาะผู้ใช้นี้ (รวมเมนูย่อยทั้งหมดภายใต้เมนูที่เลือก)",
    )
    vpk_hidden_menu_count = fields.Integer(
        string="เมนูที่ปิด",
        compute="_compute_vpk_hidden_menu_count",
        groups="base.group_erp_manager",
    )

    @api.depends("vpk_hidden_menu_ids")
    def _compute_vpk_hidden_menu_count(self):
        for user in self:
            user.vpk_hidden_menu_count = len(user.vpk_hidden_menu_ids)

    def _vpk_check_menu_visibility_write(self):
        if self.env.is_superuser() or not roles_enforced(self.env):
            return
        actor = self.env.user
        if not (
            actor.has_group("base.group_system")
            or has_role(actor, "SYS-SEC", "SYS-SUPER")
        ):
            raise AccessError(_("เปิด-ปิดเมนูรายผู้ใช้ได้เฉพาะผู้ถือบทบาท SYS-SEC ผู้ดูแลสิทธิ์ หรือผู้ดูแลระบบ"))

    def write(self, vals):
        if "vpk_hidden_menu_ids" in vals:
            self._vpk_check_menu_visibility_write()
        res = super().write(vals)
        if "vpk_hidden_menu_ids" in vals:
            self.env.registry.clear_cache()
        return res

    def action_open_vpk_user_menu_manager(self):
        self.ensure_one()
        self._vpk_check_menu_visibility_write()
        line_model = self.env["vpk.user.menu.line"]
        line_model._vpk_rebuild_for_user(self)
        return {
            "type": "ir.actions.act_window",
            "name": _("เปิด-ปิดเมนู: %s", self.name),
            "res_model": "vpk.user.menu.line",
            "view_mode": "list",
            "view_id": self.env.ref("vpk_access_role.view_vpk_user_menu_line_list").id,
            "search_view_id": self.env.ref("vpk_access_role.view_vpk_user_menu_line_search").id,
            "domain": [("owner_id", "=", self.env.uid), ("user_id", "=", self.id)],
            "context": {
                "search_default_group_by_root": 1,
                "vpk_menu_target_user_id": self.id,
            },
            "target": "current",
        }


class VpkUserMenuLine(models.TransientModel):
    _name = "vpk.user.menu.line"
    _description = "รายการเปิด-ปิดเมนูรายผู้ใช้"
    _order = "root_sequence, parent_path, sequence, id"

    owner_id = fields.Many2one("res.users", required=True, default=lambda self: self.env.user, index=True)
    user_id = fields.Many2one("res.users", string="ผู้ใช้", required=True, index=True)
    menu_id = fields.Many2one("ir.ui.menu", string="เมนู", required=True, ondelete="cascade")
    root_menu_id = fields.Many2one("ir.ui.menu", string="แอปหลัก", index=True)
    parent_menu_id = fields.Many2one("ir.ui.menu", string="เมนูแม่")
    complete_name = fields.Char(string="ชื่อเมนู")
    parent_path = fields.Char()
    root_sequence = fields.Integer()
    sequence = fields.Integer()
    menu_level = fields.Integer(string="ระดับ")
    is_protected = fields.Boolean(string="เมนูระบบที่ป้องกัน")
    is_visible = fields.Boolean(string="เปิดแสดง")

    @api.model
    def _vpk_rebuild_for_user(self, target_user):
        self.sudo().search(
            [("owner_id", "=", self.env.uid), ("user_id", "=", target_user.id)]
        ).unlink()

        menu_env = self.env["ir.ui.menu"].with_user(target_user)
        base_visible_ids = menu_env._vpk_reachable_menu_ids(
            menu_env.with_context(vpk_ignore_user_hidden_menus=True)._visible_menu_ids(debug=False)
        )
        effective_visible_ids = menu_env._vpk_reachable_menu_ids(
            menu_env._visible_menu_ids(debug=False)
        )
        hidden_ids = set(target_user.sudo().vpk_hidden_menu_ids.ids) & base_visible_ids

        all_ids = base_visible_ids | hidden_ids
        if not all_ids:
            return self.browse()

        menus = (
            self.env["ir.ui.menu"]
            .sudo()
            .with_context({"ir.ui.menu.full_list": True, "active_test": False})
            .browse(list(all_ids))
            .filtered("active")
        )
        protected_ids = (
            self.env["ir.ui.menu"]._vpk_protected_menu_ids()
            if (
                target_user.has_group("base.group_system")
                or has_role(target_user, "SYS-SEC", "SYS-SUPER")
            )
            else set()
        )
        vals_list = []
        for menu in menus:
            root = menu.vpk_root_menu_id or menu
            vals_list.append(
                {
                    "owner_id": self.env.uid,
                    "user_id": target_user.id,
                    "menu_id": menu.id,
                    "root_menu_id": root.id,
                    "parent_menu_id": menu.parent_id.id,
                    "complete_name": menu.complete_name,
                    "parent_path": menu.parent_path or "",
                    "root_sequence": root.sequence,
                    "sequence": menu.sequence,
                    "menu_level": menu.vpk_menu_level,
                    "is_protected": menu.id in protected_ids,
                    "is_visible": menu.id in effective_visible_ids,
                }
            )
        return self.sudo().create(vals_list)

    def _vpk_sync_visibility_from_user(self, target_user):
        menu_env = self.env["ir.ui.menu"].with_user(target_user)
        effective_visible_ids = menu_env._vpk_reachable_menu_ids(
            menu_env._visible_menu_ids(debug=False)
        )
        lines = self.sudo().search(
            [("owner_id", "=", self.env.uid), ("user_id", "=", target_user.id)]
        )
        for line in lines:
            expected = line.menu_id.id in effective_visible_ids
            if line.is_visible != expected:
                super(VpkUserMenuLine, line).write({"is_visible": expected})

    def _vpk_unhide_menu_for_user(self, target_user, menu):
        """Unhide `menu` for `target_user`. If an ancestor was hidden, split it so siblings stay hidden."""
        menu_sudo = self.env["ir.ui.menu"].sudo().with_context(
            {"ir.ui.menu.full_list": True, "active_test": False}
        )
        hidden = set(target_user.sudo().vpk_hidden_menu_ids.ids)
        # Build chain from root down to menu
        chain = []
        cur = menu.sudo()
        seen = set()
        while cur and cur.id not in seen:
            seen.add(cur.id)
            chain.append(cur)
            cur = cur.parent_id
        chain.reverse()

        for idx, node in enumerate(chain):
            if node.id in hidden:
                hidden.discard(node.id)
                if idx + 1 < len(chain):
                    next_child = chain[idx + 1]
                    siblings = menu_sudo.search(
                        [("parent_id", "=", node.id), ("id", "!=", next_child.id)]
                    )
                    hidden.update(siblings.ids)

        # Also remove menu's own descendants that were hidden so re-enabling a folder shows its children
        desc_ids = set(menu_sudo.search([("id", "child_of", menu.id)]).ids)
        hidden -= desc_ids

        target_user.write({"vpk_hidden_menu_ids": [(6, 0, list(hidden))]})

    def _vpk_hide_menu_for_user(self, target_user, menu):
        protected_ids = (
            self.env["ir.ui.menu"]._vpk_protected_menu_ids()
            if (
                target_user.has_group("base.group_system")
                or has_role(target_user, "SYS-SEC", "SYS-SUPER")
            )
            else set()
        )
        menu_sudo = self.env["ir.ui.menu"].sudo().with_context(
            {"ir.ui.menu.full_list": True, "active_test": False}
        )
        subtree_ids = set(menu_sudo.search([("id", "child_of", menu.id)]).ids)
        if subtree_ids & protected_ids:
            raise UserError(
                _("ไม่สามารถปิดเมนู «%(name)s» สำหรับผู้ดูแลสิทธิ์ได้", name=menu.complete_name)
            )
        target_user.write({"vpk_hidden_menu_ids": [(4, menu.id)]})

    def write(self, vals):
        if "is_visible" not in vals or self.env.context.get("vpk_syncing_menu_lines"):
            return super().write(vals)
        want_visible = bool(vals["is_visible"])
        users_to_sync = self.env["res.users"]
        for line in self:
            target_user = line.user_id
            target_user._vpk_check_menu_visibility_write()
            if want_visible:
                self._vpk_unhide_menu_for_user(target_user, line.menu_id)
            else:
                self._vpk_hide_menu_for_user(target_user, line.menu_id)
            users_to_sync |= target_user
        res = super().write(vals)
        for target_user in users_to_sync:
            self.with_context(vpk_syncing_menu_lines=True)._vpk_sync_visibility_from_user(target_user)
        return res

    def action_vpk_show_selected(self):
        self.write({"is_visible": True})
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    def action_vpk_hide_selected(self):
        self.write({"is_visible": False})
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    def action_vpk_reset_all_visible(self):
        users = self.mapped("user_id")
        if not users and self.env.context.get("vpk_menu_target_user_id"):
            users = self.env["res.users"].browse(self.env.context["vpk_menu_target_user_id"])
        for user in users:
            user._vpk_check_menu_visibility_write()
            user.write({"vpk_hidden_menu_ids": [(5, 0, 0)]})
            self.with_context(vpk_syncing_menu_lines=True)._vpk_sync_visibility_from_user(user)
        return {"type": "ir.actions.client", "tag": "soft_reload"}
