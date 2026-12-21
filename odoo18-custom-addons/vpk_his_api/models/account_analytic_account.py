# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, fields, models


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    vpk_his_hospital_code = fields.Char(string="HIS Hospital Code")
    vpk_his_specific_stock = fields.Char(string="HIS Specific Stock")
    vpk_his_department_code = fields.Char(string="HIS Department Code")
    vpk_his_station_code = fields.Char(string="HIS Station Code")

    def _vpk_his_is_station_account(self):
        self.ensure_one()
        if "vpk_budget_level" in self._fields and self.vpk_budget_level == "unit":
            return True
        return bool(self.vpk_his_station_code)

    @api.model
    def vpk_his_find_department(self, department_code):
        code = (department_code or "").strip()
        if not code:
            return self.browse()
        return self.sudo().search([("vpk_his_department_code", "=", code)], limit=1)

    @api.model
    def vpk_his_find_station(self, station_code):
        code = (station_code or "").strip()
        if not code:
            return self.browse()
        accounts = self.sudo().search([("vpk_his_station_code", "=", code)])
        return accounts.filtered(lambda rec: rec._vpk_his_is_station_account())[:1]
