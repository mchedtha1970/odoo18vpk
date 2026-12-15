from odoo import fields, models


class MrpBom(models.Model):
    _inherit = "mrp.bom"

    vpk_drug_formula_id = fields.Many2one(
        comodel_name="vpk.drug.formula",
        string="สูตรยา",
        copy=False,
        index=True,
        ondelete="set null",
    )
    vpk_qs_component_note = fields.Text(
        string="ส่วนประกอบที่ปรับปริมาตร",
        help="ตัวทำละลายที่ปรับจนครบปริมาตร ไม่ได้ใส่เป็นปริมาณคงที่ใน BoM",
    )
