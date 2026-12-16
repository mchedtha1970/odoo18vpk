from odoo import models

BUDGET_UNIT_ROLES = ("vpk_access_role.group_role_bud_off", "vpk_access_role.group_role_bud_mgr")


class VpkBudgetNotifyRule(models.Model):
    _inherit = "vpk.budget.notify.rule"

    def _recipients(self, request):
        """หน่วยงบประมาณ = ผู้ถือบทบาท BUD-OFF / BUD-MGR

        กลุ่ม group_budget_request_budget_unit ถูกให้มากับกลุ่มเดิมหลายกลุ่ม ผู้ใช้เกือบทุกคนจึงอยู่ในกลุ่มนั้น
        """
        users = super()._recipients(request)
        if not self.notify_budget_unit:
            return users
        officers = self.env["res.users"]
        for xmlid in BUDGET_UNIT_ROLES:
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if group:
                officers |= group.sudo().users
        if not officers:
            return users
        explicit = self.sudo().group_ids.users | self.sudo().user_ids
        if self.notify_requester:
            explicit |= request.requester_id
        users = (officers | explicit).filtered(lambda user: user.active and not user.share)
        if self.exclude_sender:
            users -= self.env.user
        return users
