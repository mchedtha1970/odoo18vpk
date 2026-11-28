from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    vpk_budget_level = fields.Selection(
        selection=[
            ("mission", "กลุ่มภารกิจ"),
            ("group", "กลุ่มงาน"),
            ("unit", "หน่วยงาน / ward"),
        ],
        string="ระดับหน่วยงาน",
        default="unit",
    )
    vpk_budget_parent_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="สังกัด",
        index=True,
        ondelete="set null",
        help="หน่วยงานระดับบนสำหรับรวมยอดใน Dashboard งบประมาณ",
    )
    vpk_budget_child_ids = fields.One2many(
        comodel_name="account.analytic.account",
        inverse_name="vpk_budget_parent_id",
        string="หน่วยงานในสังกัด",
    )
    vpk_budget_user_ids = fields.Many2many(
        comodel_name="res.users",
        relation="vpk_budget_analytic_user_rel",
        column1="analytic_account_id",
        column2="user_id",
        string="ผู้ดูแลหน่วยงาน (งบประมาณ)",
        help="ผู้ใช้ที่เห็นข้อมูลของหน่วยงานนี้และหน่วยงานในสังกัดใน Dashboard งบประมาณ",
    )

    @api.constrains("vpk_budget_parent_id")
    def _check_vpk_budget_parent_cycle(self):
        for account in self:
            seen = {account.id}
            parent = account.vpk_budget_parent_id
            while parent:
                if parent.id in seen:
                    raise ValidationError(_("สังกัดของหน่วยงานวนกลับมาที่ตัวเอง"))
                seen.add(parent.id)
                parent = parent.vpk_budget_parent_id

    def _vpk_budget_descendant_ids(self):
        ids = set(self.ids)
        frontier = self
        while frontier:
            frontier = self.search([("vpk_budget_parent_id", "in", frontier.ids)])
            frontier = frontier.filtered(lambda acc: acc.id not in ids)
            ids.update(frontier.ids)
        return ids

    def _vpk_budget_ancestor(self, level):
        self.ensure_one()
        seen = set()
        current = self
        while current and current.id not in seen:
            if current.vpk_budget_level == level:
                return current
            seen.add(current.id)
            current = current.vpk_budget_parent_id
        return self
