from odoo import fields, models

from .constants import BOOTSTRAP_PARAM


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    vpk_access_role_bootstrap_all_roles = fields.Boolean(
        string="โหมดเปิดระบบ — มอบบทบาท VPK ครบให้ผู้ใช้ใหม่",
        config_parameter=BOOTSTRAP_PARAM,
        default=False,
        help="เมื่อเปิด ผู้ใช้ภายใน (พนักงาน) ที่สร้างใหม่จะได้รับบทบาท VPK ครบทั้ง 12 บทบาท "
        "ไม่มอบสิทธิผู้ดูแลระบบ (Settings) ปิดสวิตช์นี้เมื่อเริ่มกำหนดสิทธิจริง",
    )