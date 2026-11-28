from odoo import fields, models


class VpkBudgetStrategy(models.Model):
    _name = "vpk.budget.strategy"
    _description = "ยุทธศาสตร์ / เป้าประสงค์ที่คำของบตอบสนอง"
    _order = "sequence, code, id"

    sequence = fields.Integer(default=10)
    code = fields.Char(string="รหัส")
    name = fields.Char(string="ยุทธศาสตร์", required=True, translate=True)
    description = fields.Text(string="รายละเอียด")
    active = fields.Boolean(default=True)
