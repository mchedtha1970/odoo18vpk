from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["vpk.budget.request.form.type"]._vpk_ensure_service_budget_form()
