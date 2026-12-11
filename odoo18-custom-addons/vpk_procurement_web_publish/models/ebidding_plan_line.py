# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EbiddingPlanLine(models.Model):
    _inherit = "ebidding.plan.line"

    web_publishable = fields.Boolean(compute="_compute_web_publishable")

    @api.depends("line_state", "announcement_file")
    def _compute_web_publishable(self):
        for line in self:
            line.web_publishable = bool(
                line.line_state == "published" and line.announcement_file
            )

    def action_web_publish(self):
        self.ensure_one()
        if self.line_state != "published":
            raise UserError(_("ต้องเผยแพร่แผนบน e-GP ก่อนส่งขึ้นเว็บไซต์โรงพยาบาล"))
        if not self.announcement_file:
            raise UserError(_("ยังไม่มีไฟล์ประกาศเผยแพร่แผนจาก e-GP"))
        if not (self.plan_code or "").strip():
            raise UserError(_("ให้บันทึกรหัสแผนการจัดซื้อจัดจ้างจาก e-GP ก่อนส่งขึ้นเว็บ"))

        Announcement = self.env["procurement.web.announcement"]
        announce_date = self.publish_date or fields.Date.context_today(self)
        fiscal_year = int(self.fiscal_year) if (self.fiscal_year or "").isdigit() else (
            Announcement._fiscal_year_from_date(announce_date)
        )
        erp_ref = "PLAN-%s-%s" % (
            fiscal_year,
            Announcement._sanitize_ref(self.plan_code, max_len=64 - len("PLAN-%s-" % fiscal_year)),
        )
        vals = {
            "erp_ref": erp_ref,
            "title": (_("ประกาศเผยแพร่แผนการจัดซื้อจัดจ้าง %s") % self.project_name)[:300],
            "company_id": self.company_id.id,
            "budget": self.amount_total or 0.0,
            "announce_date": announce_date,
            "fiscal_year": fiscal_year,
            "egp_project_no": Announcement._egp_no(self.plan_code),
            "requisition_id": self.egp_requisition_ids[:1].id,
        }
        files = [
            (self.announcement_file, self.announcement_filename or "plan.pdf", _("ประกาศเผยแพร่แผน"))
        ]
        announcement = Announcement._get_or_create_from_source(self, "plan", vals, files)
        return announcement._open_form()
