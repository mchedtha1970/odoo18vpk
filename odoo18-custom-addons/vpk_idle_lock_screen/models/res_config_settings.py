from odoo import api, fields, models

TIMEOUT_PARAM = "vpk_idle_lock.timeout_minutes"
DEFAULT_TIMEOUT_MINUTES = 45


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    vpk_idle_lock_timeout_minutes = fields.Float(
        string="ล็อกหน้าจอเมื่อไม่ใช้งาน (นาที)",
        default=DEFAULT_TIMEOUT_MINUTES,
        help="จำนวนนาทีที่ไม่มีเมาส์หรือแป้นพิมพ์ก่อนล็อกหน้าจอ ใส่ 0 เพื่อปิด",
    )

    def set_values(self):
        super().set_values()
        self.env["ir.config_parameter"].sudo().set_param(
            TIMEOUT_PARAM,
            str(max(self.vpk_idle_lock_timeout_minutes or 0.0, 0.0)),
        )

    @api.model
    def get_values(self):
        res = super().get_values()
        value = self.env["ir.config_parameter"].sudo().get_param(TIMEOUT_PARAM)
        try:
            minutes = float(value) if value not in (None, False, "") else DEFAULT_TIMEOUT_MINUTES
        except ValueError:
            minutes = DEFAULT_TIMEOUT_MINUTES
        res["vpk_idle_lock_timeout_minutes"] = minutes
        return res
