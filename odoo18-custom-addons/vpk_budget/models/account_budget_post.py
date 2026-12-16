# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class AccountBudgetPost(models.Model):
    _inherit = "account.budget.post"

    account_code = fields.Char(
        string="บัญชี",
        compute="_compute_account_code",
        store=True,
    )
    section_key = fields.Selection(
        selection=[
            ("material", "วัสดุ"),
            ("service", "ใช้สอย"),
            ("asset", "ครุภัณฑ์"),
            ("construction", "ก่อสร้าง"),
            ("project", "โครงการ"),
        ],
        string="กลุ่มแบบฟอร์ม",
        compute="_compute_section_key",
        store=True,
        readonly=False,
        index=True,
        help="ใช้กรองหมวดงบประมาณให้ตรงกับแบบฟอร์มคำของบ เช่น วัสดุ / ครุภัณฑ์",
    )
    product_categ_id = fields.Many2one(
        comodel_name="product.category",
        string="หมวดสินค้า (Product Category)",
        ondelete="set null",
        index=True,
        help=(
            "หมวดสินค้าที่ใช้กรองและโหลดรายการในคำของบของหมวดงบนี้ "
            "ถ้ากำหนดไว้ ระบบใช้ค่านี้ก่อนหมวดสินค้าของประเภทวัสดุย่อยหรือกลุ่มครุภัณฑ์"
        ),
    )
    form_type_id = fields.Many2one(
        comodel_name="vpk.budget.request.form.type",
        string="แบบฟอร์มคำของบ",
        ondelete="set null",
        index=True,
        help=(
            "ถ้ากำหนด หมวดงบนี้จะแสดงเฉพาะในแบบฟอร์มที่เลือก "
            "แบบฟอร์มที่มีหมวดงบผูกไว้จะแสดงเฉพาะหมวดงบเหล่านั้น"
        ),
    )
    vpk_linked_product_label = fields.Char(
        string="หมวดสินค้าที่พบจากวัสดุ/ครุภัณฑ์",
        compute="_compute_vpk_linked_product_label",
        help="หมวดสินค้าที่หาได้จากประเภทวัสดุย่อยหรือกลุ่มครุภัณฑ์ตามชื่อหมวดงบ",
    )

    @api.depends("account_ids", "account_ids.code", "account_ids.name")
    def _compute_account_code(self):
        for post in self:
            labels = []
            for account in post.account_ids:
                if not account.code and not account.name:
                    continue
                code = account.code or ""
                name = account.name or ""
                labels.append(f"[{code}] {name}" if code else name)
            post.account_code = ", ".join(labels)

    @api.model
    def _guess_section_key(self, name):
        text = (name or "").strip().casefold()
        if not text:
            return False
        if "ค่าใช้สอย" in text:
            return "service"
        if "ค่าวัสดุ" in text or "หมวดค่าวัสดุ" in text:
            return "material"
        if "ครุภัณฑ์" in text:
            return "asset"
        if "ก่อสร้าง" in text:
            return "construction"
        if "โครงการ" in text:
            return "project"
        return False

    @api.depends("name")
    def _compute_section_key(self):
        for post in self:
            guessed = self._guess_section_key(post.name)
            # Keep a manually set value when name no longer matches a known pattern.
            if guessed:
                post.section_key = guessed
            elif not post.section_key:
                post.section_key = False

    def _vpk_subtype_index(self):
        index = {}
        subtypes = self.env["vpk.budget.material.sub.type"].search([("active", "=", True)])
        for subtype in subtypes:
            group_name = (subtype.budget_group_id.name or "").strip()
            subtype_name = (subtype.name or "").strip()
            if group_name and subtype_name:
                index[(group_name, subtype_name)] = subtype
            if subtype_name and subtype_name not in index:
                index[subtype_name] = subtype
        return index

    def _vpk_material_product_categories(self, subtype_index):
        self.ensure_one()
        parts = [part.strip() for part in (self.name or "").split(" - ") if part.strip()]
        subtype_name = parts[-1] if parts else ""
        group_name = parts[-2] if len(parts) >= 2 else ""
        subtype = subtype_index.get((group_name, subtype_name)) or subtype_index.get(subtype_name)
        if not subtype:
            return self.env["product.category"]
        if subtype.product_categ_id:
            return subtype.product_categ_id
        return subtype.budget_group_id.product_categ_id

    def _vpk_asset_product_categories(self, asset_categories):
        self.ensure_one()
        name = (self.name or "").strip()
        tail = name.split(" - ")[-1].strip()
        tokens = set()
        for piece in tail.replace("และ", "\n").splitlines():
            piece = piece.strip(" /")
            if len(piece) >= 4 and piece != "ครุภัณฑ์":
                tokens.add(piece)
        matched = asset_categories.filtered(
            lambda category: category.name
            and (
                category.name in name
                or any(token in category.name or category.name in token for token in tokens)
            )
        )
        if len(matched) > 1:
            names = set(matched.mapped("name"))
            matched = matched.filtered(
                lambda category: not any(
                    other != category.name and category.name in other for other in names
                )
            )
        return matched.mapped("product_categ_id")

    def _vpk_suggested_product_categories(self, subtype_index=None, asset_categories=None):
        """Product categories found from material subtypes or asset groups by post name."""
        self.ensure_one()
        if self.section_key in ("material", "service"):
            if subtype_index is None:
                subtype_index = self._vpk_subtype_index()
            return self._vpk_material_product_categories(subtype_index)
        if self.section_key == "asset":
            if asset_categories is None:
                asset_categories = self.env["vpk.budget.asset.category"].search(
                    [("active", "=", True)]
                )
            return self._vpk_asset_product_categories(asset_categories)
        return self.env["product.category"]

    @api.depends("name", "section_key")
    def _compute_vpk_linked_product_label(self):
        subtype_index = self._vpk_subtype_index()
        asset_categories = self.env["vpk.budget.asset.category"].search([("active", "=", True)])
        for post in self:
            categories = post._vpk_suggested_product_categories(
                subtype_index, asset_categories
            )
            post.vpk_linked_product_label = ", ".join(categories.mapped("complete_name"))

    def _vpk_fill_product_categ_from_suggestion(self, overwrite=False):
        """Copy the single suggested category; return (filled, ambiguous, missing) posts."""
        Post = self.env["account.budget.post"]
        filled = ambiguous = missing = Post
        subtype_index = self._vpk_subtype_index()
        asset_categories = self.env["vpk.budget.asset.category"].search([("active", "=", True)])
        for post in self:
            if post.product_categ_id and not overwrite:
                continue
            categories = post._vpk_suggested_product_categories(
                subtype_index, asset_categories
            )
            if len(categories) == 1:
                if post.product_categ_id != categories:
                    post.product_categ_id = categories
                filled |= post
            elif categories:
                ambiguous |= post
            else:
                missing |= post
        return filled, ambiguous, missing

    def action_pull_product_category(self):
        posts = self or self.search([("product_categ_id", "=", False)])
        filled, ambiguous, missing = posts._vpk_fill_product_categ_from_suggestion(
            overwrite=bool(self)
        )
        message = _("ดึงหมวดสินค้าแล้ว %s หมวดงบ") % len(filled)
        if ambiguous:
            message += _(" | พบหลายหมวดสินค้า ต้องเลือกเอง %s หมวดงบ") % len(ambiguous)
        if missing:
            message += _(" | ไม่พบหมวดสินค้า %s หมวดงบ") % len(missing)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("หมวดงบประมาณ"),
                "message": message,
                "type": "success" if filled else "warning",
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("section_key"):
                vals["section_key"] = self._guess_section_key(vals.get("name"))
        return super().create(vals_list)
