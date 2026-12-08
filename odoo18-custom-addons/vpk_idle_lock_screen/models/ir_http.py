from odoo import models
from odoo.http import request

TIMEOUT_PARAM = "vpk_idle_lock.timeout_minutes"
LEGACY_TIMEOUT_PARAM = "cm_idle_lock.timeout_minutes"
DEFAULT_TIMEOUT_MINUTES = 45


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        result = super().session_info()
        icp = self.env["ir.config_parameter"].sudo()
        value = icp.get_param(TIMEOUT_PARAM)
        if value in (None, False, ""):
            value = icp.get_param(LEGACY_TIMEOUT_PARAM)
        try:
            minutes = float(value) if value not in (None, False, "") else DEFAULT_TIMEOUT_MINUTES
        except ValueError:
            minutes = DEFAULT_TIMEOUT_MINUTES
        locked = bool(
            request
            and (
                request.session.get("vpk_idle_locked")
                or request.session.get("cm_idle_locked")
            )
        )
        result["vpk_idle_lock"] = {
            "minutes": max(minutes, 0),
            "locked": locked,
            "login": self.env.user.login,
        }
        return result
