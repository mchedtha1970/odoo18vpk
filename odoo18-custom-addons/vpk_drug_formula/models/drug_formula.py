import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .hospital_formula_data import FORMULAS


def _norm_name(name):
    text = (name or "").lower().replace("’", "'").replace("'", "")
    text = re.sub(r"[^0-9a-z\u0e00-\u0e7f]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _names_match(left, right):
    if not left or not right:
        return False
    if left == right:
        return True
    aliases = {
        "paraben concentration": "paraben conc",
        "cmc mucilage": "cmc mucilage",
    }
    left = aliases.get(left, left)
    right = aliases.get(right, right)
    if left == right:
        return True
    if left.startswith(right) or right.startswith(left):
        longer, shorter = (left, right) if len(left) >= len(right) else (right, left)
        rest = longer[len(shorter):].strip()
        return rest == "" or rest.isdigit()
    return False


class DrugFormula(models.Model):
    _name = "vpk.drug.formula"
    _description = "สูตรยาโรงพยาบาล"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "name, id"

    name = fields.Char(string="ชื่อสูตร", required=True, tracking=True)
    subtitle = fields.Char(string="ความแรง / รายละเอียด")
    code = fields.Char(
        string="รหัสล็อต",
        required=True,
        copy=False,
        tracking=True,
        help="รหัสนำหน้าล็อตบนฉลาก เช่น PRB, BS",
    )
    formula_type = fields.Selection(
        selection=[
            ("preparation", "สูตรเตรียม"),
            ("repack", "แบ่งบรรจุ"),
        ],
        string="ประเภท",
        default="preparation",
        required=True,
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="ยาสำเร็จรูป",
        tracking=True,
        help="สินค้าที่ใบสั่งผลิตจะรับเข้าคลัง",
    )
    standard_qty = fields.Float(
        string="ปริมาณหนึ่งรุ่น",
        digits="Product Unit of Measure",
        help="ปริมาณยาสำเร็จรูปตามสูตรมาตรฐาน ใช้เป็นปริมาณของ BoM",
    )
    uom_id = fields.Many2one(comodel_name="uom.uom", string="หน่วย")
    shelf_life_value = fields.Integer(string="อายุยา")
    shelf_life_unit = fields.Selection(
        selection=[
            ("day", "วัน"),
            ("month", "เดือน"),
            ("year", "ปี"),
        ],
        string="หน่วยอายุยา",
    )
    instruction = fields.Text(string="วิธีเตรียม")
    state = fields.Selection(
        selection=[
            ("draft", "ร่าง"),
            ("approved", "อนุมัติ"),
        ],
        string="สถานะ",
        default="draft",
        required=True,
        tracking=True,
        copy=False,
    )
    bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="BoM",
        copy=False,
        tracking=True,
    )
    line_ids = fields.One2many(
        comodel_name="vpk.drug.formula.line",
        inverse_name="formula_id",
        string="ส่วนประกอบ",
        copy=True,
    )
    pack_ids = fields.One2many(
        comodel_name="vpk.drug.formula.pack",
        inverse_name="formula_id",
        string="ขนาดบรรจุ",
        copy=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="บริษัท",
        default=lambda self: self.env.company,
    )
    active = fields.Boolean(default=True)
    currency_id = fields.Many2one(
        related="company_id.currency_id",
        string="สกุลเงิน",
    )
    component_cost_total = fields.Monetary(
        string="ต้นทุนส่วนประกอบ",
        currency_field="currency_id",
        compute="_compute_component_cost",
        help="ผลรวมราคาทุนของส่วนประกอบปริมาณคงที่ ตามราคาทุนบนสินค้า",
    )
    component_cost_per_unit = fields.Monetary(
        string="ต้นทุนต่อหน่วยยาสำเร็จรูป",
        currency_field="currency_id",
        compute="_compute_component_cost",
    )
    shelf_life_label = fields.Char(
        string="อายุยาที่ใช้",
        compute="_compute_shelf_life_label",
    )

    _sql_constraints = [
        (
            "vpk_drug_formula_code_uniq",
            "unique(code, company_id)",
            "รหัสล็อตของสูตรยาต้องไม่ซ้ำในบริษัทเดียวกัน",
        ),
    ]

    @api.depends("line_ids.component_cost", "standard_qty")
    def _compute_component_cost(self):
        for formula in self:
            total = sum(formula.line_ids.mapped("component_cost"))
            formula.component_cost_total = total
            formula.component_cost_per_unit = (
                total / formula.standard_qty if formula.standard_qty else 0.0
            )

    @api.depends("shelf_life_value", "shelf_life_unit")
    def _compute_shelf_life_label(self):
        labels = dict(self._fields["shelf_life_unit"].selection)
        for formula in self:
            if formula.shelf_life_value and formula.shelf_life_unit:
                formula.shelf_life_label = "%s %s" % (
                    formula.shelf_life_value,
                    labels.get(formula.shelf_life_unit, ""),
                )
            else:
                formula.shelf_life_label = ""

    def action_approve(self):
        incomplete = self.filtered(lambda formula: not formula.line_ids)
        if incomplete:
            raise UserError(_("สูตร %s ยังไม่มีส่วนประกอบ") % incomplete[0].name)
        self.write({"state": "approved"})
        return True

    def action_draft(self):
        self.write({"state": "draft"})
        return True

    def action_open_bom(self):
        self.ensure_one()
        if not self.bom_id:
            raise UserError(_("สูตรนี้ยังไม่มี BoM"))
        return {
            "type": "ir.actions.act_window",
            "name": _("BoM"),
            "res_model": "mrp.bom",
            "res_id": self.bom_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_create_bom(self):
        """สร้างหรือปรับบิลวัสดุจากส่วนประกอบปริมาณคงที่ของสูตรที่อนุมัติแล้ว"""
        self.ensure_one()
        if self.state != "approved":
            raise UserError(_("อนุมัติสูตรก่อนสร้าง BoM"))
        if not self.product_id:
            raise UserError(_("เลือกยาสำเร็จรูปก่อนสร้าง BoM"))
        if self.standard_qty <= 0:
            raise UserError(_("กำหนดปริมาณหนึ่งรุ่นก่อนสร้าง BoM"))
        uom = self.uom_id or self.product_id.uom_id
        if uom.category_id != self.product_id.uom_id.category_id:
            raise UserError(
                _("หน่วยของสูตร (%s) ไม่ตรงหมวดหน่วยของยาสำเร็จรูป (%s)")
                % (uom.display_name, self.product_id.uom_id.display_name)
            )
        pending = self.line_ids.filtered(
            lambda line: line.qty_mode == "manual" and line.master_qty <= 0
        )
        if pending:
            raise UserError(
                _("ส่วนประกอบเหล่านี้ต้องกำหนดปริมาณก่อนสร้าง BoM:\n%s")
                % "\n".join(pending.mapped("ingredient_name"))
            )
        fixed_lines = self.line_ids.filtered(
            lambda line: line.qty_mode == "fixed"
            or (line.qty_mode == "manual" and line.master_qty > 0)
        )
        if not fixed_lines:
            raise UserError(_("สูตรนี้ไม่มีส่วนประกอบปริมาณคงที่สำหรับใส่ใน BoM"))
        missing = fixed_lines.filtered(lambda line: not line._component_product())
        if missing:
            raise UserError(
                _("ส่วนประกอบเหล่านี้ยังไม่ได้ผูกสินค้า:\n%s")
                % "\n".join(missing.mapped("ingredient_name"))
            )
        no_qty = fixed_lines.filtered(lambda line: line.master_qty <= 0)
        if no_qty:
            raise UserError(
                _("ส่วนประกอบเหล่านี้ยังไม่มีปริมาณ MASTER:\n%s")
                % "\n".join(no_qty.mapped("ingredient_name"))
            )
        bom_lines = []
        for line in fixed_lines:
            product = line._component_product()
            line_uom = line.uom_id or product.uom_id
            if line_uom.category_id != product.uom_id.category_id:
                raise UserError(
                    _("หน่วยของ %s ไม่ตรงหมวดหน่วยของสินค้า %s")
                    % (line.ingredient_name, product.display_name)
                )
            bom_lines.append(
                (
                    0,
                    0,
                    {
                        "product_id": product.id,
                        "product_qty": line.master_qty,
                        "product_uom_id": line_uom.id,
                    },
                )
            )
        qs_lines = self.line_ids.filtered(lambda line: line.qty_mode == "qs")
        qs_note = ""
        if qs_lines:
            qs_note = "\n".join(
                _("ปรับปริมาตรด้วย %(name)s จนครบ %(qty)s %(uom)s")
                % {
                    "name": line.ingredient_name,
                    "qty": line.master_qty or self.standard_qty,
                    "uom": (line.uom_id or self.uom_id).name or "",
                }
                for line in qs_lines
            )
        vals = {
            "product_tmpl_id": self.product_id.product_tmpl_id.id,
            "product_id": self.product_id.id,
            "product_qty": self.standard_qty,
            "product_uom_id": uom.id,
            "code": self.code,
            "type": "normal",
            "company_id": self.company_id.id,
            "vpk_drug_formula_id": self.id,
            "vpk_qs_component_note": qs_note,
            "bom_line_ids": bom_lines,
        }
        if self.bom_id:
            self.bom_id.bom_line_ids.unlink()
            self.bom_id.write(vals)
            bom = self.bom_id
        else:
            bom = self.env["mrp.bom"].create(vals)
            self.bom_id = bom
        self.message_post(
            body=_("สร้าง BoM %(bom)s จากสูตรนี้แล้ว ปริมาณหนึ่งรุ่น %(qty)s %(uom)s")
            % {
                "bom": bom.display_name,
                "qty": self.standard_qty,
                "uom": uom.name or "",
            }
        )
        return self.action_open_bom()

    @api.model
    def _uom_from_code(self, code):
        """หาหน่วยที่มีอยู่แล้ว ไม่สร้างหน่วยใหม่"""
        Uom = self.env["uom.uom"]
        if not code:
            return Uom.browse()
        xmlids = {
            "g": "uom.product_uom_gram",
            "l": "uom.product_uom_litre",
            "unit": "uom.product_uom_unit",
        }
        xmlid = xmlids.get(code)
        if xmlid:
            uom = self.env.ref(xmlid, raise_if_not_found=False)
            if uom:
                return uom
        aliases = {
            "g": ["g", "กรัม"],
            "ml": ["ml", "mL", "มล.", "มล", "มิลลิลิตร"],
            "l": ["L", "l", "ลิตร"],
            "mg": ["mg", "มก.", "มก", "มิลลิกรัม"],
            "unit": ["Units", "หน่วย"],
        }
        for uname in aliases.get(code, []):
            uom = Uom.search([("name", "=ilike", uname)], limit=1)
            if uom:
                return uom
        # ml คือหน่วยที่ 1,000 หน่วยเท่ากับ 1 ลิตร, mg คือ 1,000 หน่วยเท่ากับ 1 กรัม
        ratios = {
            "ml": ("uom.product_uom_litre", 1000.0),
            "mg": ("uom.product_uom_gram", 1000.0),
        }
        if code in ratios:
            ref = self.env.ref(ratios[code][0], raise_if_not_found=False)
            if ref:
                for candidate in Uom.search([("category_id", "=", ref.category_id.id)]):
                    if candidate == ref:
                        continue
                    if abs(candidate._compute_quantity(ratios[code][1], ref) - 1.0) < 0.0001:
                        return candidate
        return Uom.browse()

    @api.model
    def _prepare_hospital_formula(self, spec):
        uom = self._uom_from_code(spec.get("uom_code"))
        lines = []
        for sequence, line in enumerate(spec.get("line_ids") or [], start=1):
            line_uom = self._uom_from_code(line.get("uom_code"))
            lines.append(
                (
                    0,
                    0,
                    {
                        "sequence": sequence * 10,
                        "ingredient_name": line["ingredient_name"],
                        "master_qty": line.get("master_qty") or 0.0,
                        "uom_id": line_uom.id,
                        "qty_mode": line.get("qty_mode") or "fixed",
                        "note": line.get("note") or False,
                    },
                )
            )
        packs = []
        for pack in spec.get("pack_ids") or []:
            pack_uom = self._uom_from_code(pack.get("uom_code"))
            packs.append(
                (
                    0,
                    0,
                    {
                        "name": pack["name"],
                        "qty": pack.get("qty") or 0.0,
                        "uom_id": pack_uom.id,
                    },
                )
            )
        return {
            "name": spec["name"],
            "subtitle": spec.get("subtitle") or False,
            "code": spec["code"],
            "formula_type": spec.get("formula_type") or "preparation",
            "standard_qty": spec.get("standard_qty") or 0.0,
            "uom_id": uom.id,
            "shelf_life_value": spec.get("shelf_life_value") or 0,
            "shelf_life_unit": spec.get("shelf_life_unit") or False,
            "instruction": spec.get("instruction") or False,
            "line_ids": lines,
            "pack_ids": packs,
        }

    @api.model
    def _load_hospital_formulas(self):
        """โหลดสูตรจากใบสูตรโรงพยาบาล โดยไม่ทับรายการที่บันทึกไว้แล้ว"""
        existing_codes = set(self.search([]).mapped("code"))
        created = self.browse()
        for spec in FORMULAS:
            if spec["code"] in existing_codes:
                continue
            created |= self.create(self._prepare_hospital_formula(spec))
            existing_codes.add(spec["code"])
        self.search([])._link_component_formulas()
        return True

    def _link_component_formulas(self):
        """ผูกส่วนประกอบที่ชื่อตรงกับสูตรอื่น เช่น Paraben Conc. ใน Base Syrup"""
        formulas = self.search([])
        lines = self.env["vpk.drug.formula.line"].search(
            [
                ("formula_id", "in", formulas.ids),
                ("component_formula_id", "=", False),
                ("product_id", "=", False),
            ]
        )
        for line in lines:
            key = _norm_name(line.ingredient_name)
            match = formulas.filtered(
                lambda formula, key=key, current=line.formula_id: formula != current
                and _names_match(key, _norm_name(formula.name))
            )[:1]
            if match:
                line.component_formula_id = match


class DrugFormulaLine(models.Model):
    _name = "vpk.drug.formula.line"
    _description = "ส่วนประกอบสูตรยา"
    _order = "sequence, id"

    formula_id = fields.Many2one(
        comodel_name="vpk.drug.formula",
        string="สูตร",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    ingredient_name = fields.Char(string="ส่วนประกอบ", required=True)
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="สินค้าในคลัง",
    )
    component_formula_id = fields.Many2one(
        comodel_name="vpk.drug.formula",
        string="สูตรที่เกี่ยวข้อง",
        help="ใช้เมื่อส่วนประกอบนี้เป็นยาที่เตรียมจากสูตรอื่น",
    )
    qty_mode = fields.Selection(
        selection=[
            ("fixed", "ปริมาณคงที่"),
            ("qs", "ปรับจนครบปริมาตร"),
            ("manual", "กำหนดตอนผลิต"),
        ],
        string="วิธีคิดปริมาณ",
        default="fixed",
        required=True,
    )
    master_qty = fields.Float(
        string="ปริมาณ MASTER",
        digits="Product Unit of Measure",
    )
    uom_id = fields.Many2one(comodel_name="uom.uom", string="หน่วย")
    note = fields.Char(string="หมายเหตุ")
    currency_id = fields.Many2one(
        related="formula_id.currency_id",
        string="สกุลเงิน",
    )
    component_unit_cost = fields.Monetary(
        string="ต้นทุนต่อหน่วย",
        currency_field="currency_id",
        compute="_compute_component_cost",
    )
    component_cost = fields.Monetary(
        string="ต้นทุน",
        currency_field="currency_id",
        compute="_compute_component_cost",
    )

    @api.depends(
        "product_id",
        "component_formula_id",
        "component_formula_id.product_id",
        "master_qty",
        "uom_id",
        "qty_mode",
    )
    def _compute_component_cost(self):
        for line in self:
            product = line._component_product()
            if not product or line.qty_mode == "qs" or line.master_qty <= 0:
                line.component_unit_cost = 0.0
                line.component_cost = 0.0
                continue
            uom = line.uom_id or product.uom_id
            unit_cost = product.uom_id._compute_price(product.standard_price, uom)
            line.component_unit_cost = unit_cost
            line.component_cost = unit_cost * line.master_qty

    def write(self, vals):
        locked_fields = {"ingredient_name", "master_qty", "uom_id", "qty_mode", "sequence", "note"}
        if locked_fields & set(vals):
            approved = self.filtered(lambda line: line.formula_id.state != "draft")
            if approved:
                raise UserError(_("แก้ปริมาณหรือชื่อส่วนประกอบได้เมื่อสูตรยังเป็นร่าง"))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        formula_ids = [vals["formula_id"] for vals in vals_list if vals.get("formula_id")]
        approved = self.env["vpk.drug.formula"].browse(formula_ids).filtered(
            lambda formula: formula.state != "draft"
        )
        if approved:
            raise UserError(_("เพิ่มส่วนประกอบได้เมื่อสูตรยังเป็นร่าง"))
        return super().create(vals_list)

    def unlink(self):
        approved = self.filtered(lambda line: line.formula_id.state != "draft")
        if approved:
            raise UserError(_("ลบส่วนประกอบได้เมื่อสูตรยังเป็นร่าง"))
        return super().unlink()

    def _component_product(self):
        self.ensure_one()
        if self.product_id:
            return self.product_id
        return self.component_formula_id.product_id


class DrugFormulaPack(models.Model):
    _name = "vpk.drug.formula.pack"
    _description = "ขนาดบรรจุสูตรยา"
    _order = "qty, id"

    formula_id = fields.Many2one(
        comodel_name="vpk.drug.formula",
        string="สูตร",
        required=True,
        ondelete="cascade",
        index=True,
    )
    name = fields.Char(string="ขนาด", required=True)
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="สินค้าขนาดนี้",
    )
    qty = fields.Float(string="ปริมาณ", digits="Product Unit of Measure")
    uom_id = fields.Many2one(comodel_name="uom.uom", string="หน่วย")
