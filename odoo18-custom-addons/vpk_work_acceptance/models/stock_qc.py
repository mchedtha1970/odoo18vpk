# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, models


class StockQc(models.Model):
    _inherit = "vpk.stock.qc"

    def action_confirm(self):
        result = super().action_confirm()
        self.filtered(lambda qc: qc.state == "passed")._vpk_auto_create_work_acceptance()
        return result

    def _vpk_auto_create_work_acceptance(self):
        for qc in self:
            order = qc.purchase_id
            if (
                not order
                or qc.company_id.vpk_wa_create_mode != "auto_qc"
                or order.state not in ("purchase", "done")
            ):
                continue
            draft = order.wa_ids.filtered(lambda wa: wa.state == "draft")[:1]
            if draft:
                qc.message_post(
                    body=_("QC ผ่าน ใช้ใบตรวจรับฉบับร่างที่มีอยู่ %s") % draft.name
                )
                continue
            acceptance = order.sudo()._vpk_create_work_acceptance_from_picking(
                qc.picking_id, user=self.env.user
            )
            if not acceptance:
                continue
            body = _("สร้างใบตรวจรับ %s อัตโนมัติจาก QC %s ที่ผ่านแล้ว") % (
                acceptance.name,
                qc.name,
            )
            qc.message_post(body=body)
            acceptance.message_post(body=body)
