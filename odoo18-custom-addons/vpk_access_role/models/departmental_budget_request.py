from odoo import api, models


class DepartmentalBudgetRequest(models.Model):
    _inherit = "departmental.budget.request"

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if "analytic_account_id" in fields_list and not values.get("analytic_account_id"):
            company_id = values.get("company_id") or self.env.company.id
            department = self.env.user.sudo().vpk_department_analytic_ids.filtered(
                lambda account: not account.company_id or account.company_id.id == company_id
            )[:1]
            if department:
                values["analytic_account_id"] = department.id
        return values
