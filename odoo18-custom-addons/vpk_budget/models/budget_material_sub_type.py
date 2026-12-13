from odoo import _, api, fields, models


class VpkBudgetMaterialSubType(models.Model):
    _name = "vpk.budget.material.sub.type"
    _description = "Budget Material Sub Type"
    _order = "budget_group_id, sequence, name"

    sequence = fields.Integer(default=10)
    name = fields.Char(string="ชื่อประเภทวัสดุย่อย", required=True)
    code = fields.Char(required=True)
    budget_group_id = fields.Many2one(
        comodel_name="vpk.budget.group",
        string="กลุ่มงบประมาณ",
        required=True,
        ondelete="restrict",
    )
    product_categ_id = fields.Many2one(
        comodel_name="product.category",
        string="หมวดสินค้า",
        help="ใช้หมวดสินค้านี้เลือกรายการแทนหมวดสินค้าของกลุ่มงบประมาณ",
    )
    group_product_categ_id = fields.Many2one(
        comodel_name="product.category",
        related="budget_group_id.product_categ_id",
        string="หมวดสินค้าของกลุ่ม",
    )
    active = fields.Boolean(default=True)
    description = fields.Text(string="รายละเอียด")

    _sql_constraints = [
        (
            "vpk_budget_material_sub_type_code_group_uniq",
            "unique(budget_group_id, code)",
            "Material sub type code must be unique within the same budget group.",
        ),
    ]

    @api.model
    def name_search(self, name="", args=None, operator="ilike", limit=100):
        args = list(args or [])
        budget_group_id = self.env.context.get("material_sub_type_budget_group_id")
        if budget_group_id:
            args.append(("budget_group_id", "=", budget_group_id))
        return super().name_search(name, args, operator, limit)

    def _match_product_category(self):
        """Match a child product category under this subtype's budget group."""
        self.ensure_one()
        Category = self.env["product.category"]
        parent = self.group_product_categ_id or self.budget_group_id._match_main_product_categ()
        if not parent:
            return Category.browse()
        children = Category.search(
            [("id", "child_of", parent.id), ("id", "!=", parent.id)]
        )
        needle = (self.name or "").strip()
        if not needle or not children:
            return Category.browse()
        strip = self.env["vpk.budget.group"]._strip_categ_prefix

        def short_name(category):
            return strip(category.name)

        exact = children.filtered(
            lambda category: short_name(category) == needle or category.name == needle
        )
        if len(exact) == 1:
            return exact
        contains = children.filtered(
            lambda category: needle in short_name(category) or short_name(category) in needle
        )
        if len(contains) == 1:
            return contains
        return Category.browse()

    def action_link_product_category(self):
        records = self or self.search([("product_categ_id", "=", False)])
        linked = 0
        for record in records:
            matched = record._match_product_category()
            if matched and record.product_categ_id != matched:
                record.product_categ_id = matched
                linked += 1
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("ประเภทวัสดุย่อย"),
                "message": _("ผูกหมวดสินค้าแล้ว %s รายการ") % linked,
                "type": "success",
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }
