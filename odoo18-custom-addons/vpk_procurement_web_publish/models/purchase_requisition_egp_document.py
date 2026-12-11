# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import UserError

WEB_DOC_TYPES = {
    "draft_announcement": "draft_tor",
    "tor": "draft_tor",
    "invitation": "invitation",
}
FILE_TITLES = {
    "draft_announcement": "ร่างประกาศ",
    "tor": "ร่างขอบเขตของงาน (TOR)",
    "invitation": "ประกาศเชิญชวน",
}


class PurchaseRequisitionEgpDocument(models.Model):
    _inherit = "purchase.requisition.egp.document"

    web_publishable = fields.Boolean(compute="_compute_web_publishable")

    @api.depends("document_type_code", "document_file")
    def _compute_web_publishable(self):
        for record in self:
            record.web_publishable = bool(
                record.document_type_code in WEB_DOC_TYPES and record.document_file
            )

    def action_web_publish(self):
        self.ensure_one()
        announce_type = WEB_DOC_TYPES.get(self.document_type_code)
        if not announce_type:
            raise UserError(_("ส่งขึ้นเว็บได้เฉพาะร่างประกาศ, TOR และประกาศเชิญชวน"))
        requisition = self.requisition_id
        codes = [code for code, kind in WEB_DOC_TYPES.items() if kind == announce_type]
        documents = requisition.egp_document_ids.filtered(
            lambda doc: doc.document_type_code in codes and doc.document_file
        ).sorted(lambda doc: (doc.sequence, doc.id))
        if not documents:
            raise UserError(_("ยังไม่มีไฟล์เอกสาร ให้แนบหรือสร้างเอกสารก่อนส่งขึ้นเว็บ"))

        Announcement = self.env["procurement.web.announcement"]
        announce_date = self.document_date or fields.Date.context_today(self)
        project = requisition.egp_project_name or requisition.name
        if announce_type == "draft_tor":
            title = _("ร่างประกาศและร่างขอบเขตของงาน %s") % project
        else:
            title = _("ประกาศเชิญชวน %s") % project
        vals = requisition._web_publish_base_vals(announce_date)
        vals.update(
            {
                "erp_ref": Announcement._ref_for_requisition(
                    requisition, "TOR" if announce_type == "draft_tor" else "INV"
                ),
                "title": title[:300],
            }
        )
        files = [
            (
                doc.document_file,
                doc.document_filename or "document.pdf",
                FILE_TITLES.get(doc.document_type_code) or doc.document_type_id.name,
            )
            for doc in documents
        ]
        # The project, not this single row, is the source: TOR and draft share one news item.
        announcement = Announcement._get_or_create_from_source(
            requisition, announce_type, vals, files
        )
        return announcement._open_form()
