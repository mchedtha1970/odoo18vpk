from odoo import _, api, fields, models


class VpkUserMenuWizard(models.TransientModel):
    _name = "vpk.user.menu.wizard"
    _description = "เลือกเมนูย่อยที่ให้สิทธิ"

    user_id = fields.Many2one("res.users", required=True)
    available_root_ids = fields.Many2many(
        comodel_name="ir.ui.menu",
        relation="vpk_user_menu_wizard_root_rel",
        column1="wizard_id",
        column2="menu_id",
        string="แอปที่เลือกได้",
    )
    root_menu_id = fields.Many2one(
        comodel_name="ir.ui.menu",
        string="แอป",
        domain="[('id', 'in', available_root_ids)]",
    )
    line_ids = fields.One2many(
        comodel_name="vpk.user.menu.wizard.line",
        inverse_name="wizard_id",
        string="เมนูย่อย",
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if "available_root_ids" in fields_list:
            roots = self.env["ir.ui.menu"].sudo().with_context(
                **{"ir.ui.menu.full_list": True}
            ).search([("parent_id", "=", False), ("active", "=", True)])
            values["available_root_ids"] = [(6, 0, roots.ids)]
        return values

    def _menus_under_root(self, root):
        return self.env["ir.ui.menu"].sudo().with_context(
            **{"ir.ui.menu.full_list": True}
        ).search(
            [("id", "child_of", root.id), ("id", "!=", root.id), ("active", "=", True)],
            order="parent_path, sequence, id",
        )

    @api.onchange("root_menu_id")
    def _onchange_root_menu_id(self):
        commands = [(5, 0, 0)]
        root = self.root_menu_id
        if root and self.user_id:
            menus = self._menus_under_root(root)
            visible_ids = set(self.user_id._vpk_current_menu_ids())
            parents_with_children = {menu.parent_id.id for menu in menus if menu.parent_id}
            for index, menu in enumerate(menus):
                parts = [part for part in (menu.parent_path or "").split("/") if part]
                level = max(len(parts) - 2, 0)
                parent = menu.parent_id if menu.parent_id and menu.parent_id != root else False
                commands.append(
                    (
                        0,
                        0,
                        {
                            "sequence": index,
                            "menu_id": menu.id,
                            "parent_menu_id": parent.id if parent else False,
                            "level": level,
                            "has_children": menu.id in parents_with_children,
                            "menu_name": menu.name,
                            "display_label": menu.name,
                            "selected": menu.id in visible_ids,
                        },
                    )
                )
        self.line_ids = commands

    def action_select_all(self):
        self.line_ids.write({"selected": True})
        return None

    def action_clear_all(self):
        self.line_ids.write({"selected": False})
        return None

    def action_confirm(self):
        self.ensure_one()
        user = self.user_id
        user._vpk_check_menu_visibility_write()
        root = self.root_menu_id
        if not root:
            return {"type": "ir.actions.act_window_close"}
        subtree = self._menus_under_root(root)
        subtree_ids = set(subtree.ids)
        subtree_ids.add(root.id)
        ticked_ids = set(self.line_ids.filtered("selected").mapped("menu_id").ids)
        if ticked_ids:
            ticked_ids.add(root.id)
        parent = {menu.id: menu.parent_id.id for menu in subtree}
        parent[root.id] = root.parent_id.id
        keep_ids = set(ticked_ids)
        for menu_id in list(keep_ids):
            current = parent.get(menu_id)
            while current and current in subtree_ids and current not in keep_ids:
                keep_ids.add(current)
                current = parent.get(current)
        role_ids = set(user._vpk_role_menus().ids)
        hidden = user.vpk_hidden_menu_ids.filtered(lambda menu: menu.id not in subtree_ids)
        hide_tops = [
            menu_id
            for menu_id in subtree_ids
            if menu_id in role_ids
            and menu_id not in keep_ids
            and (
                not parent.get(menu_id)
                or parent[menu_id] in keep_ids
                or parent[menu_id] not in subtree_ids
            )
        ]
        grants = user.vpk_grant_menu_ids.filtered(lambda menu: menu.id not in subtree_ids)
        extra_ids = [menu_id for menu_id in ticked_ids if menu_id not in role_ids]
        user.write({
            "vpk_hidden_menu_ids": [(6, 0, hidden.ids + hide_tops)],
            "vpk_grant_menu_ids": [(6, 0, grants.ids + extra_ids)],
        })
        return {"type": "ir.actions.act_window_close"}


class VpkUserMenuWizardLine(models.TransientModel):
    _name = "vpk.user.menu.wizard.line"
    _description = "รายการเมนูย่อยในหน้าต่างเลือกเมนู"
    _order = "sequence, id"

    wizard_id = fields.Many2one("vpk.user.menu.wizard", required=True, ondelete="cascade")
    sequence = fields.Integer()
    menu_id = fields.Many2one("ir.ui.menu", required=True)
    parent_menu_id = fields.Many2one("ir.ui.menu", string="เมนูแม่")
    level = fields.Integer(string="ชั้น")
    has_children = fields.Boolean(string="มีเมนูย่อย")
    menu_name = fields.Char(string="ชื่อเมนู")
    display_label = fields.Char(string="เมนูย่อย")
    selected = fields.Boolean(string="ให้สิทธิ")
