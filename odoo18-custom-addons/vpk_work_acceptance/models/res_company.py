# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields, models

WA_CREATE_MODES = [
    ("manual", "จัดซื้อสร้างใบตรวจรับ ให้คณะกรรมการบันทึกผลและลงนาม"),
    ("auto_qc", "สร้างใบตรวจรับอัตโนมัติเมื่อ QC ผ่าน"),
]


class ResCompany(models.Model):
    _inherit = "res.company"

    vpk_wa_create_mode = fields.Selection(
        selection=WA_CREATE_MODES,
        string="วิธีสร้างใบตรวจรับ",
        default="manual",
        required=True,
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    vpk_wa_create_mode = fields.Selection(
        related="company_id.vpk_wa_create_mode",
        readonly=False,
    )
