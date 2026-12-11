# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    vpk_web_publish_enabled = fields.Boolean(
        string="เปิดการส่งประกาศขึ้นเว็บไซต์",
        config_parameter="vpk_procurement_web.enabled",
    )
    vpk_web_publish_base_url = fields.Char(
        string="Base URL",
        config_parameter="vpk_procurement_web.base_url",
        help="เช่น https://www.example.go.th/wp-json/erp/v1 "
        "ถ้า Permalink เป็น Plain ใช้ https://<host>/?rest_route=/erp/v1",
    )
    vpk_web_publish_api_key = fields.Char(
        string="API Key",
        config_parameter="vpk_procurement_web.api_key",
        groups="base.group_system",
    )
    vpk_web_publish_department = fields.Char(
        string="หน่วยงานเจ้าของเรื่อง",
        config_parameter="vpk_procurement_web.department",
        default="กลุ่มงานพัสดุ",
    )
    vpk_web_publish_timeout = fields.Integer(
        string="Timeout (วินาที)",
        config_parameter="vpk_procurement_web.timeout",
        default=120,
    )
    vpk_web_publish_max_file_mb = fields.Integer(
        string="ขนาดไฟล์สูงสุด (MB)",
        config_parameter="vpk_procurement_web.max_file_mb",
        default=10,
    )
    vpk_web_publish_max_files = fields.Integer(
        string="จำนวนไฟล์สูงสุดต่อประกาศ",
        config_parameter="vpk_procurement_web.max_files",
        default=20,
    )
    vpk_web_publish_log_days = fields.Integer(
        string="เก็บประวัติการส่ง (วัน)",
        config_parameter="vpk_procurement_web.log_days",
        default=365,
    )
    vpk_web_publish_auto_queue_winner = fields.Boolean(
        string="ส่งอัตโนมัติเมื่อเผยแพร่ประกาศผู้ชนะ",
        config_parameter="vpk_procurement_web.auto_queue_winner",
    )

    @api.constrains(
        "vpk_web_publish_base_url",
        "vpk_web_publish_timeout",
        "vpk_web_publish_log_days",
        "vpk_web_publish_max_file_mb",
        "vpk_web_publish_max_files",
    )
    def _check_vpk_web_publish(self):
        for rec in self:
            url = (rec.vpk_web_publish_base_url or "").strip()
            if url and not url.lower().startswith("https://"):
                raise ValidationError(_("Base URL ต้องขึ้นต้นด้วย https://"))
            if rec.vpk_web_publish_timeout and rec.vpk_web_publish_timeout < 120:
                raise ValidationError(_("Timeout ต้องไม่น้อยกว่า 120 วินาที"))
            if rec.vpk_web_publish_log_days and rec.vpk_web_publish_log_days < 365:
                raise ValidationError(_("ต้องเก็บประวัติการส่งอย่างน้อย 365 วัน"))
            if rec.vpk_web_publish_max_file_mb and not 1 <= rec.vpk_web_publish_max_file_mb <= 100:
                raise ValidationError(_("ขนาดไฟล์สูงสุดต้องอยู่ระหว่าง 1–100 MB"))
            if rec.vpk_web_publish_max_files and not 1 <= rec.vpk_web_publish_max_files <= 20:
                raise ValidationError(_("จำนวนไฟล์ต้องอยู่ระหว่าง 1–20"))

    def set_values(self):
        if self.vpk_web_publish_base_url:
            self.vpk_web_publish_base_url = self.vpk_web_publish_base_url.strip().rstrip("/")
        return super().set_values()

    def action_vpk_web_publish_ping(self):
        self.ensure_one()
        self.execute()
        return self.env["procurement.web.client"].action_ping()
