from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        info = super().session_info()
        user = self.env.user
        if user and not user._is_public():
            departments = user.sudo().vpk_department_analytic_ids
            info["vpk_department_names"] = [
                name for name in departments.mapped("name") if name
            ]
        return info
