import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

SECTION_ORDER = ("material", "service", "asset", "construction", "project")

SERVICE_FORM_CODE = "service_budget"
SERVICE_BUDGET_TYPE_CODE = "service_budget"
SERVICE_GROUP_CODE = "SERVICE"
SERVICE_GROUP_NAME = "ค่าใช้สอย"
SERVICE_CATEG_ROOT = "หมวดใช้สอย"
# (subtype code, subtype name, product category under SERVICE_CATEG_ROOT)
SERVICE_SUBTYPES = [
    ("SVC_HIRE", "ค่าจ้างเหมาบริการ", "ค่าจ้างเหมาบริการ"),
    ("SVC_REPAIR", "ค่าจ้างซ่อม", "ค่าจ้างซ่อม"),
    ("SVC_MAINT", "ค่าจ้างบำรุงรักษา", "ค่าจ้างบำรุงรักษา"),
    ("SVC_RENT", "ค่าเช่า", "ค่าเช่า"),
    ("SVC_DESIGN", "ค่าจ้างออกแบบ", "ค่าจ้างออกแบบ"),
    ("SVC_MOVE", "ค่าจ้างย้ายและค่าจ้างติดตั้ง", "ค่าจ้างย้ายและค่าจ้างติดตั้ง"),
    ("SVC_CONSULT", "ค่าจ้างที่ปรึกษา", "ค่าจ้างที่ปรึกษา"),
    ("SVC_OTHER", "ค่าใช้สอยอื่น", "ค่าใช้สอย"),
]


class BudgetRequestFormType(models.Model):
    _name = "vpk.budget.request.form.type"
    _description = "Budget Request Form Type"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(
        string="รหัส",
        required=True,
        help="รหัสอ้างอิงแบบฟอร์มคำของบ",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    line_type_ids = fields.One2many(
        comodel_name="vpk.budget.request.form.type.line",
        inverse_name="form_type_id",
        string="Line Types",
        copy=True,
    )
    allowed_line_type_codes = fields.Char(
        compute="_compute_allowed_line_type_codes",
        store=True,
    )
    budget_post_ids = fields.One2many(
        comodel_name="account.budget.post",
        inverse_name="form_type_id",
        string="หมวดงบประมาณ",
    )
    request_action_id = fields.Many2one(
        comodel_name="ir.actions.act_window",
        string="Department Request Action",
        copy=False,
        ondelete="set null",
    )
    request_menu_id = fields.Many2one(
        comodel_name="ir.ui.menu",
        string="Department Request Menu",
        copy=False,
        ondelete="set null",
    )
    request_server_action_id = fields.Many2one(
        comodel_name="ir.actions.server",
        string="Department Request Server Action",
        copy=False,
        ondelete="set null",
    )
    summary_action_id = fields.Many2one(
        comodel_name="ir.actions.act_window",
        string="Summary Wizard Action",
        copy=False,
        ondelete="set null",
    )
    summary_menu_id = fields.Many2one(
        comodel_name="ir.ui.menu",
        string="Summary Wizard Menu",
        copy=False,
        ondelete="set null",
    )

    _sql_constraints = [
        ("code_unique", "unique(code)", "Form type code must be unique."),
    ]

    @api.depends("line_type_ids", "line_type_ids.budget_type_id", "line_type_ids.line_type")
    def _compute_allowed_line_type_codes(self):
        for rec in self:
            rec.allowed_line_type_codes = ",".join(
                rec.line_type_ids.mapped("line_type")
            )

    def has_line_type(self, *line_types):
        self.ensure_one()
        allowed = set(self.line_type_ids.mapped("line_type"))
        return bool(allowed.intersection(line_types))

    def has_section(self, section_key):
        self.ensure_one()
        return bool(
            self.line_type_ids.filtered(
                lambda line: line.budget_type_id.section_key == section_key
            )
        )

    def _get_request_menu_name(self):
        self.ensure_one()
        return (self.name or self.code or "").strip()

    def _get_summary_menu_name(self):
        self.ensure_one()
        labels = {
            "material_budget": "หมวดวัสดุ",
            SERVICE_FORM_CODE: "หมวดใช้สอย",
            "asset": "หมวดพัสดุ",
            "construction": "ก่อสร้าง",
            "project": "โครงการ",
        }
        return labels.get(self.code) or self._get_request_menu_name()

    def _allowed_budget_posts(self, company=None):
        """Budget posts selectable in requests of this form type."""
        Post = self.env["account.budget.post"]
        if not self:
            return Post.browse()
        self.ensure_one()
        domain = []
        if company:
            domain.append(("company_id", "in", [False, company.id]))
        section = self._get_primary_section()
        if section:
            domain += ["|", ("section_key", "=", False), ("section_key", "=", section)]
        own = Post.search(domain + [("form_type_id", "=", self.id)])
        if own:
            return own
        return Post.search(domain + [("form_type_id", "=", False)])

    @api.model
    def _vpk_ensure_service_budget_form(self):
        """Create the ใช้สอย request form with its group, subtypes and budget posts."""
        Category = self.env["product.category"]
        root = Category.search([("complete_name", "=", SERVICE_CATEG_ROOT)], limit=1)
        if not root:
            _logger.warning("Skip ใช้สอย budget form: missing category %s", SERVICE_CATEG_ROOT)
            return self.browse()
        BudgetType = self.env["vpk.budget.type"].with_context(active_test=False)
        budget_type = BudgetType.search([("code", "=", SERVICE_BUDGET_TYPE_CODE)], limit=1)
        if not budget_type:
            budget_type = BudgetType.create(
                {
                    "name": "ใช้สอย",
                    "code": SERVICE_BUDGET_TYPE_CODE,
                    "section_key": "service",
                    "sequence": 15,
                }
            )

        form = self.with_context(active_test=False).search(
            [("code", "=", SERVICE_FORM_CODE)], limit=1
        )
        if form:
            # Earlier versions put the ใช้สอย form on the วัสดุ budget type.
            supplies = form.line_type_ids.filtered(
                lambda line: line.budget_type_id.code == "supplies_budget"
            )
            if supplies:
                supplies.write({"budget_type_id": budget_type.id})
            elif not form.line_type_ids:
                form.line_type_ids = [
                    (0, 0, {"budget_type_id": budget_type.id, "name": "ใช้สอย"})
                ]
            self.env["departmental.budget.request.line"].with_context(
                active_test=False
            ).search(
                [
                    ("request_id.form_type_id", "=", form.id),
                    ("budget_type_id.code", "=", "supplies_budget"),
                ]
            ).with_context(skip_budget_request_lock=True).write(
                {"budget_type_id": budget_type.id}
            )
            # base_account_budget rejects write() on an empty recordset.
            posts = form.budget_post_ids.filtered(
                lambda post: post.section_key != "service"
            )
            if posts:
                posts.write({"section_key": "service"})
        else:
            form = self.create(
                {
                    "name": "แบบฟอร์มตั้งงบหมวดใช้สอย",
                    "code": SERVICE_FORM_CODE,
                    "sequence": 15,
                    "line_type_ids": [
                        (0, 0, {"budget_type_id": budget_type.id, "name": "ใช้สอย"})
                    ],
                }
            )

        Group = self.env["vpk.budget.group"].with_context(active_test=False)
        group = Group.search([("code", "=", SERVICE_GROUP_CODE)], limit=1)
        if not group:
            group = Group.create(
                {
                    "name": SERVICE_GROUP_NAME,
                    "code": SERVICE_GROUP_CODE,
                    "sequence": 100,
                    "product_categ_id": root.id,
                }
            )

        SubType = self.env["vpk.budget.material.sub.type"].with_context(active_test=False)
        Post = self.env["account.budget.post"].with_context(active_test=False)
        company = self.env.company
        for seq, (code, name, categ_name) in enumerate(SERVICE_SUBTYPES, start=1):
            categ = Category.search(
                [("complete_name", "=", f"{SERVICE_CATEG_ROOT} / {categ_name}")], limit=1
            )
            subtype = SubType.search(
                [("budget_group_id", "=", group.id), ("code", "=", code)], limit=1
            )
            if not subtype:
                subtype = SubType.create(
                    {
                        "name": name,
                        "code": code,
                        "sequence": seq * 10,
                        "budget_group_id": group.id,
                        "product_categ_id": categ.id or False,
                    }
                )
            post_name = f"หมวด{SERVICE_GROUP_NAME} - {SERVICE_GROUP_NAME} - {name}"
            if Post.search_count([("name", "=", post_name), ("company_id", "=", company.id)]):
                continue
            categs = Category.search([("id", "child_of", categ.id)]) if categ else root
            accounts = categs.mapped("property_account_expense_categ_id")
            if not accounts:
                _logger.warning("Skip budget post %s: no expense account on %s", post_name, categ_name)
                continue
            Post.create(
                {
                    "name": post_name,
                    "company_id": company.id,
                    "account_ids": [(6, 0, accounts.ids)],
                    "section_key": "service",
                    "product_categ_id": categ.id or root.id,
                    "form_type_id": form.id,
                }
            )
        return form

    def _get_request_form_view(self):
        """ใช้สอยมีแบบฟอร์มของตัวเอง แบบฟอร์มอื่นใช้แบบฟอร์มคำของบหลัก"""
        if self and self._get_primary_section() == "service":
            view = self.env.ref(
                "vpk_budget.view_departmental_budget_request_form_service",
                raise_if_not_found=False,
            )
            if view:
                return view
        return self.env.ref("vpk_budget.view_departmental_budget_request_form")

    def _get_primary_section(self):
        self.ensure_one()
        for section_key in SECTION_ORDER:
            if self.has_section(section_key):
                return section_key
        return False

    @api.model
    def _ensure_default_line_type_mappings(self):
        """Create default budget type mappings when missing (safe on upgrade)."""
        defaults = {
            "budget_request_form_type_material": "supplies_budget",
            "budget_request_form_type_asset": "asset_budget",
            "budget_request_form_type_construction": "construction_budget",
            "budget_request_form_type_project": "project_budget",
        }
        line_model = self.env["vpk.budget.request.form.type.line"]
        budget_type_model = self.env["vpk.budget.type"]
        for line in line_model.search([("budget_type_id", "=", False)]):
            if not line.line_type:
                continue
            budget_type = budget_type_model.search(
                [("code", "=", line.line_type)], limit=1
            )
            if budget_type:
                line.budget_type_id = budget_type
        for xmlid, budget_type_code in defaults.items():
            form_type = self.env.ref(f"vpk_budget.{xmlid}", raise_if_not_found=False)
            budget_type = budget_type_model.search(
                [("code", "=", budget_type_code)], limit=1
            )
            if not form_type or not budget_type:
                continue
            if line_model.search_count(
                [
                    ("form_type_id", "=", form_type.id),
                    ("budget_type_id", "=", budget_type.id),
                ]
            ):
                continue
            line_model.create(
                {
                    "form_type_id": form_type.id,
                    "budget_type_id": budget_type.id,
                    "sequence": 10,
                }
            )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_department_budget_request_menus()
        return records

    def write(self, vals):
        res = super().write(vals)
        if any(key in vals for key in ("name", "code", "active", "sequence")):
            self._sync_department_budget_request_menus()
        return res

    def unlink(self):
        menus = self.request_menu_id | self.summary_menu_id
        actions = self.request_action_id | self.summary_action_id
        server_actions = self.request_server_action_id
        res = super().unlink()
        menus.sudo().exists().unlink()
        actions.sudo().exists().unlink()
        server_actions.sudo().exists().unlink()
        return res

    @api.model
    def _sync_department_budget_request_menus(self):
        self._sync_department_budget_request_list_menus()
        self._sync_department_budget_summary_menus()

    @api.model
    def _sync_department_budget_request_list_menus(self):
        """Create/update department budget request menus per form type."""
        parent_menu = self.env.ref(
            "vpk_budget.menu_departmental_budget_request_root",
            raise_if_not_found=False,
        )
        if not parent_menu:
            return

        self = self.sudo()
        list_view = self.env.ref(
            "vpk_budget.view_departmental_budget_request_list_by_form_type",
            raise_if_not_found=False,
        ) or self.env.ref("vpk_budget.view_departmental_budget_request_list")
        search_view = self.env.ref("vpk_budget.view_departmental_budget_request_search")
        user_group = self.env.ref("vpk_budget.group_vpk_budget_user")

        for form_type in self.with_context(active_test=False).search(
            [], order="sequence, name, id"
        ):
            menu_name = form_type._get_request_menu_name()
            form_view = form_type._get_request_form_view()
            form_section = False
            for section_key in SECTION_ORDER:
                if form_type.has_section(section_key):
                    form_section = section_key
                    break
            action_vals = {
                "name": menu_name,
                "type": "ir.actions.act_window",
                "res_model": "departmental.budget.request",
                "view_mode": "list,form",
                "domain": f"[('form_type_id', '=', {form_type.id})]",
                "context": repr(
                    {
                        "default_form_type_id": form_type.id,
                        "vpk_budget_form_section": form_section,
                    }
                ),
                "search_view_id": search_view.id,
            }
            if form_type.request_action_id:
                action = form_type.request_action_id
                action.write(action_vals)
            else:
                action = self.env["ir.actions.act_window"].create(action_vals)
                form_type.request_action_id = action

            action.write(
                {
                    "view_ids": [
                        (5, 0, 0),
                        (
                            0,
                            0,
                            {
                                "view_mode": "list",
                                "view_id": list_view.id,
                                "sequence": 1,
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "view_mode": "form",
                                "view_id": form_view.id,
                                "sequence": 2,
                            },
                        ),
                    ],
                }
            )

            server_vals = {
                "name": menu_name,
                "model_id": self.env["ir.model"]._get(
                    "departmental.budget.request"
                ).id,
                "state": "code",
                "code": "action = model.action_open_budget_requests(%s)"
                % form_type.id,
            }
            if form_type.request_server_action_id:
                server_action = form_type.request_server_action_id
                server_action.write(server_vals)
            else:
                server_action = self.env["ir.actions.server"].create(server_vals)
                form_type.request_server_action_id = server_action

            menu_vals = {
                "name": menu_name,
                "parent_id": parent_menu.id,
                "action": f"ir.actions.server,{server_action.id}",
                "sequence": form_type.sequence + 10,
                "groups_id": [(6, 0, [user_group.id])],
                "active": form_type.active,
            }
            if form_type.request_menu_id:
                form_type.request_menu_id.write(menu_vals)
            else:
                menu = self.env["ir.ui.menu"].create(menu_vals)
                form_type.request_menu_id = menu

    @api.model
    def _sync_department_budget_summary_menus(self):
        """Create/update summary wizard menus per form type."""
        parent_menu = self.env.ref(
            "vpk_budget.menu_departmental_budget_summary_root",
            raise_if_not_found=False,
        )
        if not parent_menu:
            return

        self = self.sudo()
        wizard_action = self.env.ref(
            "vpk_budget.action_departmental_budget_summary_wizard"
        )
        wizard_view = self.env.ref(
            "vpk_budget.view_departmental_budget_summary_wizard_form"
        )
        user_group = self.env.ref("vpk_budget.group_vpk_budget_user")

        for form_type in self.with_context(active_test=False).search(
            [], order="sequence, name, id"
        ):
            menu_name = form_type._get_summary_menu_name()
            action_vals = {
                "name": "สรุปแผนการใช้เงินบำรุง",
                "type": "ir.actions.act_window",
                "res_model": "departmental.budget.request.summary.wizard",
                "view_mode": "form",
                "target": "new",
                "context": repr(
                    {
                        "default_form_type_id": form_type.id,
                    }
                ),
            }
            if form_type.summary_action_id:
                action = form_type.summary_action_id
                action.write(action_vals)
            else:
                action = wizard_action.copy({"name": menu_name})
                action.write(action_vals)
                form_type.summary_action_id = action

            action.write(
                {
                    "view_ids": [
                        (5, 0, 0),
                        (
                            0,
                            0,
                            {
                                "view_mode": "form",
                                "view_id": wizard_view.id,
                                "sequence": 1,
                            },
                        ),
                    ],
                }
            )

            menu_vals = {
                "name": menu_name,
                "parent_id": parent_menu.id,
                "action": f"ir.actions.act_window,{action.id}",
                "sequence": form_type.sequence + 10,
                "groups_id": [(6, 0, [user_group.id])],
                "active": form_type.active,
            }
            if form_type.summary_menu_id:
                form_type.summary_menu_id.write(menu_vals)
            else:
                menu = self.env["ir.ui.menu"].create(menu_vals)
                form_type.summary_menu_id = menu
