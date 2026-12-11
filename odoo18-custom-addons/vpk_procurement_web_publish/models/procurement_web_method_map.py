# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, fields, models

API_METHODS = [
    ("e-bidding", "ประกวดราคาอิเล็กทรอนิกส์ (e-bidding)"),
    ("e-market", "ตลาดอิเล็กทรอนิกส์ (e-market)"),
    ("selection", "วิธีคัดเลือก"),
    ("specific", "วิธีเฉพาะเจาะจง"),
    ("other", "อื่น ๆ"),
]

API_METHOD_LABELS = {
    "e-bidding": "ประกวดราคาอิเล็กทรอนิกส์",
    "e-market": "ตลาดอิเล็กทรอนิกส์",
    "selection": "วิธีคัดเลือก",
    "specific": "วิธีเฉพาะเจาะจง",
    "other": "อื่น ๆ",
}

_NAME_RULES = (
    ("e-bidding", ("e-bidding", "ebidding", "ประกวดราคาอิเล็กทรอนิกส์")),
    ("e-market", ("e-market", "emarket", "ตลาดอิเล็กทรอนิกส์")),
    ("selection", ("คัดเลือก", "selection")),
    ("specific", ("เฉพาะเจาะจง", "specific")),
)


class ProcurementWebMethodMap(models.Model):
    _name = "procurement.web.method.map"
    _description = "จับคู่วิธีจัดหากับประกาศเว็บไซต์"
    _order = "procurement_method_id"

    procurement_method_id = fields.Many2one(
        comodel_name="procurement.method",
        string="วิธีจัดหาใน ERP",
        required=True,
        ondelete="cascade",
    )
    api_method = fields.Selection(
        selection=API_METHODS,
        string="ค่าที่ส่งเว็บไซต์",
        required=True,
    )

    _sql_constraints = [
        (
            "procurement_method_uniq",
            "unique(procurement_method_id)",
            "วิธีจัดหานี้จับคู่ไว้แล้ว",
        ),
    ]

    @api.model
    def _resolve(self, method):
        if not method:
            return False
        mapping = self.sudo().search([("procurement_method_id", "=", method.id)], limit=1)
        if mapping:
            return mapping.api_method
        name = (method.name or "").lower()
        for api_method, keywords in _NAME_RULES:
            if any(keyword in name for keyword in keywords):
                return api_method
        return "other"
