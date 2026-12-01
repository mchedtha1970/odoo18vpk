# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, fields, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    wa_accepted = fields.Boolean(
        related="purchase_id.wa_accepted",
        string="ตรวจรับแล้ว",
    )

    def action_open_committee_work_acceptance(self):
        """เปิด/สร้างใบตรวจรับมอบงานจากใบรับสินค้า สำหรับคณะกรรมการตรวจรับ"""
        self.ensure_one()
        if self.picking_type_code != "incoming":
            raise UserError(_("ใช้ได้เฉพาะใบรับสินค้าเข้าคลัง"))
        order = self.purchase_id
        if not order:
            raise UserError(_("ใบรับสินค้านี้ไม่ได้เชื่อมกับใบสั่งซื้อ"))
        if order.state not in ("purchase", "done"):
            raise UserError(_("ใบสั่งซื้อยังไม่ยืนยัน ไม่สามารถสร้างใบตรวจรับได้"))
        drafts = order.wa_ids.filtered(lambda wa: wa.state == "draft")
        if len(drafts) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": _("รับมอบงานของกรรมการ"),
                "res_model": "work.acceptance",
                "res_id": drafts.id,
                "view_mode": "form",
                "views": [(False, "form")],
                "target": "current",
            }
        if drafts:
            return {
                "type": "ir.actions.act_window",
                "name": _("รับมอบงานของกรรมการ"),
                "res_model": "work.acceptance",
                "view_mode": "list,form",
                "domain": [("id", "in", drafts.ids)],
                "context": {"default_purchase_id": order.id},
                "target": "current",
            }
        return order.with_context(create_wa=True).action_view_wa()
