# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import logging

from markupsafe import Markup

from odoo import _, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class PurchaseRequisitionWinnerAnnouncement(models.Model):
    _inherit = "purchase.requisition.winner.announcement"

    def _web_publish_content(self):
        self.ensure_one()
        parts = [Markup("<p><strong>%s</strong></p>") % self.subject]
        if self.egp_reference:
            parts.append(Markup("<p>เลขที่โครงการ e-GP: %s</p>") % self.egp_reference)
        if self.winner_partner_id:
            parts.append(Markup("<p>ผู้ชนะการเสนอราคา: %s</p>") % self.winner_partner_id.name)
        if self.winner_amount:
            parts.append(
                Markup("<p>ราคาที่เสนอ: %s บาท</p>") % "{:,.2f}".format(self.winner_amount)
            )
        return str(Markup("").join(parts))

    def _web_publish_prepare(self):
        self.ensure_one()
        if self.state != "published":
            raise UserError(_("ต้องเผยแพร่ประกาศผู้ชนะใน ERP ก่อนส่งขึ้นเว็บไซต์"))
        requisition = self.requisition_id
        documents = requisition.egp_document_ids.filtered(
            lambda doc: doc.document_type_code == "winner_announcement" and doc.document_file
        ).sorted(lambda doc: (doc.sequence, doc.id))
        Announcement = self.env["procurement.web.announcement"]
        vals = requisition._web_publish_base_vals(self.date)
        vals.update(
            {
                "erp_ref": Announcement._ref_for_requisition(requisition, "WIN"),
                "title": (self.subject or _("ประกาศผู้ชนะการเสนอราคา"))[:300],
                "content": self._web_publish_content(),
            }
        )
        files = [
            (doc.document_file, doc.document_filename or "winner.pdf", _("ประกาศผู้ชนะการเสนอราคา"))
            for doc in documents
        ]
        return Announcement._get_or_create_from_source(self, "winner", vals, files)

    def action_web_publish(self):
        self.ensure_one()
        return self._web_publish_prepare()._open_form()

    def action_publish(self):
        res = super().action_publish()
        icp = self.env["ir.config_parameter"].sudo()
        if icp.get_param("vpk_procurement_web.auto_queue_winner") not in ("True", "1", "true"):
            return res
        for announcement in self:
            try:
                with self.env.cr.savepoint():
                    announcement._web_publish_prepare().action_queue()
            except UserError as error:
                announcement.message_post(
                    body=_("ยังไม่ได้ส่งประกาศขึ้นเว็บไซต์อัตโนมัติ: %s") % error.args[0]
                )
        return res
