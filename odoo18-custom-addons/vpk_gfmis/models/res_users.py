# -*- coding: utf-8 -*-
from odoo import api, models

# Mirrors vpk_access_role (payable / finance / account) without requiring that module.
FINANCE_TEAM_TEST_USERS = [
    (
        "uat.payable",
        "ผู้ทดสอบเจ้าหนี้",
        [
            "account.group_account_invoice",
            "vpk_procurement_auto_pr.group_credit_note_creator",
        ],
    ),
    (
        "uat.finance",
        "ผู้ทดสอบการเงิน",
        [
            "vpk_disbursement_form.group_disbursement_form_user",
            "vpk_gfmis.group_gfmis_user",
        ],
    ),
    (
        "uat.account",
        "ผู้ทดสอบบัญชี",
        [
            "account.group_account_user",
            "vpk_hr_payroll_api.group_hr_payroll_accountant",
            "vpk_his_api.group_his_accountant",
        ],
    ),
]


class ResUsers(models.Model):
    _inherit = "res.users"

    @api.model
    def _vpk_setup_gfmis_test_user(self):
        user = self.env.ref("vpk_gfmis.user_uat_gfmis", raise_if_not_found=False)
        if not user:
            user = self.sudo().search([("login", "=", "uat.gfmis")], limit=1)
        if not user:
            return
        password = self.env["ir.config_parameter"].sudo().get_param(
            "vpk_login_page.test_users_password"
        )
        vals = {
            "lang": "th_TH",
            "tz": "Asia/Bangkok",
        }
        if password:
            vals["password"] = password
        group_xmlids = [
            "account.group_account_user",
            "account.group_account_manager",
            "analytic.group_analytic_accounting",
            "base_accounting_kit.group_account_dashboard",
            "vpk_gfmis.group_gfmis_manager",
        ]
        group_commands = []
        for xmlid in group_xmlids:
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if group:
                group_commands.append((4, group.id))
        if group_commands:
            vals["groups_id"] = group_commands
        user.sudo().with_context(no_reset_password=True).write(vals)

    @api.model
    def _vpk_setup_finance_team_test_users(self):
        password = self.env["ir.config_parameter"].sudo().get_param(
            "vpk_login_page.test_users_password"
        )
        company = self.env.ref("base.main_company")
        Users = self.sudo().with_context(no_reset_password=True, active_test=False)
        for login, name, group_xmlids in FINANCE_TEAM_TEST_USERS:
            group_ids = [self.env.ref("base.group_user").id]
            for xmlid in group_xmlids:
                group = self.env.ref(xmlid, raise_if_not_found=False)
                if group:
                    group_ids.append(group.id)
            user = Users.search([("login", "=", login)], limit=1)
            if user:
                user.write({"groups_id": [(4, gid) for gid in group_ids]})
                continue
            vals = {
                "name": name,
                "login": login,
                "email": "%s@vpk.local" % login,
                "lang": "th_TH",
                "tz": "Asia/Bangkok",
                "company_id": company.id,
                "company_ids": [(6, 0, company.ids)],
                "groups_id": [(6, 0, group_ids)],
            }
            if password:
                vals["password"] = password
            Users.create(vals)
