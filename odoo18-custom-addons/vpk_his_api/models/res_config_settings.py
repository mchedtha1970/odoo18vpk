# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

ICT = ZoneInfo("Asia/Bangkok")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    vpk_his_api_key = fields.Char(
        string="HIS API Key",
        config_parameter="vpk_his_api.api_key",
        help="ส่งใน Header: X-Api-Key หรือ Authorization: Bearer <key>",
    )
    vpk_his_api_enabled = fields.Boolean(
        string="Enable HIS API",
        config_parameter="vpk_his_api.enabled",
        default=True,
    )
    vpk_his_post_mode = fields.Selection(
        [
            ("manual", "ให้คนกดยืนยัน (ค่าเดิม)"),
            ("scheduled", "ทำรายการอัตโนมัติตามตารางเวลา"),
        ],
        string="วิธียืนยันรายการ",
        config_parameter="vpk_his_api.post_mode",
        default="manual",
        help="ค่าเดิมให้เจ้าหน้าที่ยืนยัน Queue หรือ POS เอง "
        "หรือให้ระบบยืนยันรายการสถานะ Ready ตามเวลาที่กำหนด",
    )
    vpk_his_auto_post_pos = fields.Boolean(
        string="POS — รายได้และมัดจำ",
        config_parameter="vpk_his_api.auto_post_pos",
        help="ยืนยันคิวรายได้ (POS) และรับมัดจำที่สถานะ Ready",
    )
    vpk_his_auto_post_queue = fields.Boolean(
        string="Queue — ตัดจ่ายยาและเบิกเติม",
        config_parameter="vpk_his_api.auto_post_queue",
        help="ยืนยันคิวตัดจ่ายยา และสร้างใบโอนของคำขอเบิกเติมที่สถานะ Ready",
    )
    vpk_his_auto_post_hour = fields.Integer(
        string="ชั่วโมง",
        config_parameter="vpk_his_api.auto_post_hour",
        default=23,
        help="ชั่วโมงตามเวลาประเทศไทย (0–23)",
    )
    vpk_his_auto_post_minute = fields.Integer(
        string="นาที",
        config_parameter="vpk_his_api.auto_post_minute",
        default=0,
        help="นาทีตามเวลาประเทศไทย (0–59)",
    )
    vpk_his_master_push_url_products = fields.Char(
        string="HIS URL รับ Master สินค้า",
        config_parameter="vpk_his_api.master_push_url_products",
        help="URL ฝั่ง HIS สำหรับ POST master สินค้า (ว่าง = สร้าง payload อย่างเดียว ยังไม่ส่ง)",
    )
    vpk_his_master_push_url_warehouses = fields.Char(
        string="HIS URL รับ Master คลัง",
        config_parameter="vpk_his_api.master_push_url_warehouses",
        help="URL ฝั่ง HIS สำหรับ POST master คลัง (ว่าง = สร้าง payload อย่างเดียว ยังไม่ส่ง)",
    )

    @api.constrains(
        "vpk_his_post_mode",
        "vpk_his_auto_post_pos",
        "vpk_his_auto_post_queue",
        "vpk_his_auto_post_hour",
        "vpk_his_auto_post_minute",
    )
    def _check_his_auto_post_settings(self):
        for rec in self:
            hour = rec.vpk_his_auto_post_hour
            minute = rec.vpk_his_auto_post_minute
            if hour is False or not 0 <= hour <= 23:
                raise ValidationError(_("ชั่วโมงต้องอยู่ระหว่าง 0 ถึง 23"))
            if minute is False or not 0 <= minute <= 59:
                raise ValidationError(_("นาทีต้องอยู่ระหว่าง 0 ถึง 59"))
            if rec.vpk_his_post_mode == "scheduled" and not (
                rec.vpk_his_auto_post_pos or rec.vpk_his_auto_post_queue
            ):
                raise ValidationError(
                    _("ถ้าเลือกทำรายการอัตโนมัติ ต้องเลือกอย่างน้อย POS หรือ Queue")
                )

    def set_values(self):
        self._check_his_auto_post_settings()
        super().set_values()
        self._sync_his_auto_post_cron()

    def _sync_his_auto_post_cron(self):
        cron = self.env.ref(
            "vpk_his_api.ir_cron_his_auto_post", raise_if_not_found=False
        )
        if not cron:
            return
        for rec in self:
            scheduled = rec.vpk_his_post_mode == "scheduled" and (
                rec.vpk_his_auto_post_pos or rec.vpk_his_auto_post_queue
            )
            cron.sudo().write(
                {
                    "active": scheduled,
                    "nextcall": _next_daily_utc(
                        rec.vpk_his_auto_post_hour,
                        rec.vpk_his_auto_post_minute,
                    ),
                }
            )

def _next_daily_utc(hour, minute):
    """Next run at the given Thailand clock time, stored as naive UTC."""
    now = datetime.now(ICT)
    slot = now.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
    if slot <= now:
        slot += timedelta(days=1)
    return slot.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
