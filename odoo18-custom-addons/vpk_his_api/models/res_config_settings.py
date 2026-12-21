# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import secrets

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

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
    vpk_his_oauth_inbound_client_id = fields.Char(
        string="Client ID สำหรับ HIS",
        config_parameter="vpk_his_api.oauth_inbound_client_id",
        help="HIS ใช้ค่านี้ขอ Access Token จาก ERP",
    )
    vpk_his_oauth_inbound_client_secret = fields.Char(
        string="Client Secret สำหรับ HIS",
        config_parameter="vpk_his_api.oauth_inbound_client_secret",
        help="HIS ใช้ค่านี้ขอ Access Token จาก ERP",
    )
    vpk_his_oauth_token_ttl = fields.Integer(
        string="อายุ Token ที่ออกให้ HIS (วินาที)",
        config_parameter="vpk_his_api.oauth_token_ttl",
        default=600,
    )
    vpk_his_oauth_his_base_url = fields.Char(
        string="HIS Base URL",
        config_parameter="vpk_his_api.oauth_his_base_url",
        help="โฮสต์ของ HIS โดยไม่ใส่ path เช่น http://host.docker.internal:8090",
    )
    vpk_his_oauth_his_api_key = fields.Char(
        string="HIS API Key",
        config_parameter="vpk_his_api.oauth_his_api_key",
        help="ส่งใน Header x-api-key เมื่อ ERP เรียก HIS",
    )
    vpk_his_oauth_his_client_id = fields.Char(
        string="Client ID ของ ERP ที่ HIS ออกให้",
        config_parameter="vpk_his_api.oauth_his_client_id",
    )
    vpk_his_oauth_his_client_secret = fields.Char(
        string="Client Secret ของ ERP ที่ HIS ออกให้",
        config_parameter="vpk_his_api.oauth_his_client_secret",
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

    @api.constrains("vpk_his_oauth_token_ttl")
    def _check_his_oauth_token_ttl(self):
        for rec in self:
            ttl = rec.vpk_his_oauth_token_ttl
            if ttl and (ttl < 120 or ttl > 86400):
                raise ValidationError(_("อายุ Token ต้องอยู่ระหว่าง 120 ถึง 86400 วินาที"))

    def set_values(self):
        self._check_his_auto_post_settings()
        self._check_his_oauth_token_ttl()
        super().set_values()
        self._sync_his_auto_post_cron()
        self.env["vpk.his.oauth.client"].ensure_inbound_credentials()
        self.env["vpk.his.oauth.client"].clear_outbound_session()

    def _notify(self, title, message, notif_type="success", sticky=False):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": notif_type,
                "sticky": sticky,
            },
        }

    def action_test_his_oauth_token(self):
        self.ensure_one()
        self.set_values()
        try:
            result = self.env["vpk.his.oauth.client"].request_his_token(force=True)
        except UserError as err:
            return self._notify(_("HIS OAuth"), str(err), "danger", sticky=True)
        return self._notify(
            _("HIS OAuth"),
            _("ขอ Token จาก HIS สำเร็จ อายุ %s วินาที") % result["expires_in"],
        )

    def action_test_his_oauth_call(self):
        self.ensure_one()
        self.set_values()
        try:
            status, body = self.env["vpk.his.oauth.client"].call_his(
                "GET",
                "/stock-balance-info",
                query={"store_code": "PHARM01", "page": 1, "page_size": 1},
            )
        except UserError as err:
            return self._notify(_("HIS OAuth"), str(err), "danger", sticky=True)
        status_code = (body.get("status") or {}).get("code")
        if status != 200:
            return self._notify(
                _("HIS OAuth"),
                _("เรียก HIS ได้ HTTP %s") % status,
                "danger",
                sticky=True,
            )
        return self._notify(
            _("HIS OAuth"),
            _("เรียก HIS ด้วย Token สำเร็จ status.code = %s") % status_code,
        )

    def action_rotate_his_inbound_secret(self):
        self.ensure_one()
        secret = secrets.token_urlsafe(24)
        self.env["ir.config_parameter"].sudo().set_param(
            "vpk_his_api.oauth_inbound_client_secret", secret
        )
        self.env["vpk.his.oauth.token"].revoke_all()
        self.vpk_his_oauth_inbound_client_secret = secret
        return self._notify(
            _("HIS OAuth"),
            _("สร้าง Client Secret ใหม่แล้ว และเพิกถอน Token เดิมทั้งหมด"),
            sticky=True,
        )

    def action_revoke_his_inbound_tokens(self):
        self.ensure_one()
        self.env["vpk.his.oauth.token"].revoke_all()
        return self._notify(_("HIS OAuth"), _("เพิกถอน Token ที่ออกให้ HIS ทั้งหมดแล้ว"))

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
