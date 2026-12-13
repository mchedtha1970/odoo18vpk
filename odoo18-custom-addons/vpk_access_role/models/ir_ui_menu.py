from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .role_tools import has_role, roles_enforced

PROTECTED_MENU_XMLIDS = (
    "vpk_access_role.menu_vpk_access_role_root",
    "vpk_access_role.menu_vpk_access_role_users",
    "vpk_access_role.menu_vpk_access_role_menus",
)


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    vpk_root_menu_id = fields.Many2one(
        comodel_name="ir.ui.menu",
        string="แอปหลัก",
        compute="_compute_vpk_menu_hierarchy",
        store=True,
        index=True,
        ondelete="set null",
    )
    vpk_menu_level = fields.Integer(
        string="ระดับเมนู",
        compute="_compute_vpk_menu_hierarchy",
        store=True,
    )
    vpk_is_root = fields.Boolean(
        string="เป็นแอปหลัก",
        compute="_compute_vpk_menu_hierarchy",
        store=True,
    )
    vpk_hidden_user_ids = fields.Many2many(
        comodel_name="res.users",
        relation="vpk_access_role_hidden_menu_user_rel",
        column1="menu_id",
        column2="user_id",
        string="ซ่อนจากผู้ใช้เฉพาะราย",
        domain=[("share", "=", False)],
        groups="base.group_erp_manager",
        help="ผู้ใช้ที่ถูกเลือกจะไม่เห็นเมนูนี้และเมนูย่อยภายใต้เมนูนี้",
    )
    vpk_hidden_user_count = fields.Integer(
        string="ซ่อนรายบุคคล",
        compute="_compute_vpk_hidden_user_count",
        groups="base.group_erp_manager",
    )
    vpk_role_group_ids = fields.Many2many(
        comodel_name="res.groups",
        string="บทบาท RBAC ที่มองเห็น",
        compute="_compute_vpk_role_group_ids",
        inverse="_inverse_vpk_role_group_ids",
        domain=[("vpk_role_code", "!=", False)],
        groups="base.group_erp_manager",
        help="บทบาท VPK RBAC ที่กำหนดไว้บนเมนูนี้ (ถ้าไม่กำหนดกลุ่มสิทธิ์ใดเลย ผู้ใช้ทุกบทบาทจะมองเห็น)",
    )

    @api.depends("parent_id", "parent_path")
    def _compute_vpk_menu_hierarchy(self):
        for menu in self:
            path = (menu.parent_path or "").strip("/")
            if path:
                parts = [int(p) for p in path.split("/") if p.isdigit()]
                root_id = parts[0] if parts else (menu.id if isinstance(menu.id, int) else False)
                level = max(len(parts) - 1, 0)
            else:
                cur = menu
                level = 0
                seen = set()
                while cur.parent_id and cur.parent_id.id not in seen:
                    seen.add(cur.id)
                    cur = cur.parent_id
                    level += 1
                root_id = cur.id if isinstance(cur.id, int) else False
            menu.vpk_root_menu_id = root_id
            menu.vpk_menu_level = level
            menu.vpk_is_root = not bool(menu.parent_id)

    @api.depends("vpk_hidden_user_ids")
    def _compute_vpk_hidden_user_count(self):
        for menu in self:
            menu.vpk_hidden_user_count = len(menu.vpk_hidden_user_ids)

    @api.depends("groups_id")
    def _compute_vpk_role_group_ids(self):
        for menu in self:
            menu.vpk_role_group_ids = menu.groups_id.filtered("vpk_role_code")

    def _inverse_vpk_role_group_ids(self):
        all_roles = self.env["res.groups"].search([("vpk_role_code", "!=", False)])
        for menu in self:
            current = menu.groups_id & all_roles
            wanted = menu.vpk_role_group_ids
            cmds = [(3, g.id) for g in current - wanted] + [(4, g.id) for g in wanted - current]
            if cmds:
                menu.write({"groups_id": cmds})

    @api.model
    def _vpk_protected_menu_ids(self):
        ids = set()
        for xmlid in PROTECTED_MENU_XMLIDS:
            rec = self.env.ref(xmlid, raise_if_not_found=False)
            if rec:
                ids.add(rec.id)
        return ids

    @api.model
    def _vpk_check_menu_admin_access(self):
        if self.env.is_superuser() or not roles_enforced(self.env):
            return
        actor = self.env.user
        if not (
            actor.has_group("base.group_system")
            or has_role(actor, "SYS-SEC", "SYS-SUPER")
        ):
            raise AccessError(_("เปิด-ปิดเมนูได้เฉพาะผู้ถือบทบาท SYS-SEC ผู้ดูแลสิทธิ์ หรือผู้ดูแลระบบ"))

    def _vpk_check_not_protected(self):
        protected = self._vpk_protected_menu_ids()
        blocked = self.filtered(lambda m: m.id in protected)
        if blocked:
            names = ", ".join(blocked.mapped("complete_name"))
            raise UserError(
                _(
                    "ไม่สามารถปิดเมนู «%(names)s» ได้ เพื่อป้องกันไม่ให้ผู้ดูแลสิทธิ์เข้าหน้าตั้งค่าไม่ได้",
                    names=names,
                )
            )

    def write(self, values):
        watched_keys = {"active", "vpk_hidden_user_ids", "groups_id"}
        if watched_keys & set(values.keys()):
            self._vpk_check_menu_admin_access()
        if values.get("active") is False:
            self._vpk_check_not_protected()
        res = super().write(values)
        if "vpk_hidden_user_ids" in values:
            self.env.registry.clear_cache()
        return res

    @api.model
    def _vpk_subtract_hidden_menus(self, visible_ids, hidden_menus):
        if not visible_ids or not hidden_menus:
            return visible_ids
        blocked_ids = set(
            self.sudo()
            .with_context({"ir.ui.menu.full_list": True, "active_test": False})
            .search([("id", "child_of", hidden_menus.ids)])
            .ids
        )
        if (
            self.env.user.has_group("base.group_system")
            or has_role(self.env.user, "SYS-SEC", "SYS-SUPER")
        ):
            blocked_ids -= self._vpk_protected_menu_ids()
        remaining = visible_ids - blocked_ids
        if not remaining or remaining == visible_ids:
            return remaining
        rem_menus = (
            self.sudo()
            .with_context({"ir.ui.menu.full_list": True, "active_test": False})
            .browse(list(remaining))
        )
        parent_map = {m.id: m.parent_id.id for m in rem_menus}
        action_ids = {m.id for m in rem_menus if m.action}
        kept = set()
        for mid in action_ids:
            cur = mid
            while cur and cur in remaining and cur not in kept:
                kept.add(cur)
                cur = parent_map.get(cur)
        return kept

    @api.model
    def _vpk_reachable_menu_ids(self, visible_ids):
        """Keep only menu IDs whose full ancestor chain up to a root app is in visible_ids."""
        if not visible_ids:
            return set()
        blacklisted = set(self._load_menus_blacklist() or [])
        visible_ids = set(visible_ids) - blacklisted
        if not visible_ids:
            return set()
        menus = (
            self.sudo()
            .with_context({"ir.ui.menu.full_list": True, "active_test": False})
            .browse(list(visible_ids))
        )
        parent_map = {m.id: m.parent_id.id for m in menus}
        roots = {m.id for m in menus if not m.parent_id}
        reachable = set()
        for mid in visible_ids:
            cur = mid
            chain = []
            seen = set()
            while cur and cur in visible_ids and cur not in seen:
                seen.add(cur)
                if cur in reachable:
                    reachable.update(chain)
                    break
                chain.append(cur)
                if cur in roots:
                    reachable.update(chain)
                    break
                cur = parent_map.get(cur)
        return reachable

    @api.model
    def _visible_menu_ids(self, debug=False):
        visible_ids = set(super()._visible_menu_ids(debug=debug))
        if self.env.is_superuser() or self.env.context.get("vpk_ignore_user_hidden_menus"):
            return visible_ids
        user = self.env.user.sudo()
        for menu in user.vpk_grant_menu_ids:
            visible_ids.add(menu.id)
            parent = menu.parent_id
            while parent:
                visible_ids.add(parent.id)
                parent = parent.parent_id
        hidden = user.vpk_hidden_menu_ids
        if not hidden or not visible_ids:
            return visible_ids
        return self._vpk_subtract_hidden_menus(visible_ids, hidden)

    def action_vpk_remove_from_user_allowed(self):
        """ลบเมนูนี้ออกจากรายการเมนูที่ให้สิทธิ ของผู้ใช้ที่เปิดฟอร์มอยู่"""
        user_id = self.env.context.get("vpk_menu_target_user_id")
        user = self.env["res.users"].browse(user_id).exists()
        if not user:
            raise UserError(_("ไม่พบผู้ใช้ที่จะลบเมนู"))
        user._vpk_check_menu_visibility_write()
        subtree = self.sudo().with_context(**{"ir.ui.menu.full_list": True}).search(
            [("id", "child_of", self.ids)]
        )
        user.write({
            "vpk_grant_menu_ids": [(3, menu_id) for menu_id in subtree.ids],
            "vpk_hidden_menu_ids": [(4, menu_id) for menu_id in self.ids],
        })
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    def action_vpk_enable_menu(self):
        self._vpk_check_menu_admin_access()
        self.write({"active": True})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("เปิดใช้งานเมนู"),
                "message": _("เปิดใช้งานแล้ว %s เมนู (รีเฟรชหน้าเพื่อดูเมนูที่อัปเดต)") % len(self),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def action_vpk_disable_menu(self):
        self._vpk_check_menu_admin_access()
        self._vpk_check_not_protected()
        self.write({"active": False})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("ปิดใช้งานเมนู"),
                "message": _("ปิดใช้งานแล้ว %s เมนู (รีเฟรชหน้าเพื่อดูเมนูที่อัปเดต)") % len(self),
                "type": "warning",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def action_vpk_enable_with_children(self):
        self._vpk_check_menu_admin_access()
        menus = self.with_context({"ir.ui.menu.full_list": True, "active_test": False}).search(
            [("id", "child_of", self.ids)]
        )
        menus.write({"active": True})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("เปิดใช้งานเมนูพร้อมเมนูย่อย"),
                "message": _("เปิดใช้งานแล้ว %s เมนู (รีเฟรชหน้าเพื่อดูเมนูที่อัปเดต)") % len(menus),
                "type": "success",
                "sticky": False,
            },
        }

    def action_vpk_disable_with_children(self):
        self._vpk_check_menu_admin_access()
        menus = self.with_context({"ir.ui.menu.full_list": True, "active_test": False}).search(
            [("id", "child_of", self.ids)]
        )
        menus._vpk_check_not_protected()
        menus.write({"active": False})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("ปิดใช้งานเมนูพร้อมเมนูย่อย"),
                "message": _("ปิดใช้งานแล้ว %s เมนู (รีเฟรชหน้าเพื่อดูเมนูที่อัปเดต)") % len(menus),
                "type": "warning",
                "sticky": False,
            },
        }
