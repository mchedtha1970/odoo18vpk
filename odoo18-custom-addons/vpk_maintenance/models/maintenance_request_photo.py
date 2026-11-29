# -*- coding: utf-8 -*-
from odoo import fields, models


class MaintenanceRequestPhoto(models.Model):
    _name = "maintenance.request.photo"
    _description = "รูปภาพประกอบคำขอซ่อม"
    _order = "sequence, id"

    request_id = fields.Many2one(
        comodel_name="maintenance.request",
        string="คำขอซ่อม",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    image = fields.Image(string="รูปภาพ", required=True, max_width=1920, max_height=1920)
    name = fields.Char(string="คำอธิบายรูป")
    phase = fields.Selection(
        selection=[
            ("notice", "ตอนแจ้งซ่อม"),
            ("repair_done", "หลังซ่อมเสร็จ"),
        ],
        string="ช่วงรูป",
        default="notice",
        required=True,
        index=True,
    )
