# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, fields, models


class PurchaseRequisition(models.Model):
    _inherit = "purchase.requisition"

    web_announcement_ids = fields.One2many(
        comodel_name="procurement.web.announcement",
        inverse_name="requisition_id",
        string="ประกาศเว็บไซต์โรงพยาบาล",
    )
    web_announcement_count = fields.Integer(compute="_compute_web_announcement_count")

    def _compute_web_announcement_count(self):
        groups = self.env["procurement.web.announcement"]._read_group(
            [("requisition_id", "in", self.ids)], ["requisition_id"], ["__count"]
        )
        counts = {requisition.id: count for requisition, count in groups}
        for record in self:
            record.web_announcement_count = counts.get(record.id, 0)

    def action_view_web_announcements(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("ประกาศเว็บไซต์โรงพยาบาล"),
            "res_model": "procurement.web.announcement",
            "view_mode": "list,form",
            "domain": [("requisition_id", "=", self.id)],
            "context": {"default_requisition_id": self.id},
        }

    def _web_publish_fiscal_year(self, announce_date):
        self.ensure_one()
        plan_line = self.ebidding_plan_line_id if "ebidding_plan_line_id" in self._fields else False
        if plan_line and (plan_line.fiscal_year or "").isdigit():
            return int(plan_line.fiscal_year)
        return self.env["procurement.web.announcement"]._fiscal_year_from_date(announce_date)

    def _web_publish_base_vals(self, announce_date):
        """Common announcement values taken from the e-GP project."""
        self.ensure_one()
        Announcement = self.env["procurement.web.announcement"]
        return {
            "requisition_id": self.id,
            "company_id": self.company_id.id,
            "budget": self.purchase_request_amount_total or 0.0,
            "egp_project_no": Announcement._egp_no(self.egp_reference),
            "announce_date": announce_date,
            "fiscal_year": self._web_publish_fiscal_year(announce_date),
            "method": self.env["procurement.web.method.map"]._resolve(self.procurement_method_id),
        }
