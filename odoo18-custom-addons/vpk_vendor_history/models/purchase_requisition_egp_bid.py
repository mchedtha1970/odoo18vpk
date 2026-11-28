from odoo import models


class PurchaseRequisitionEgpBid(models.Model):
    _inherit = "purchase.requisition.egp.bid"

    def write(self, vals):
        res = super().write(vals)
        if vals.get("is_winner"):
            # กลุ่มผู้ค้าเป็นข้อมูลที่ระบบอัปเดตเอง เจ้าหน้าที่พัสดุไม่มีสิทธิ์แก้ข้อมูลผู้ติดต่อ
            for bid in self.sudo().filtered("is_winner"):
                # ผู้ชนะ → ผู้ค้าปกติ
                if bid.partner_id:
                    bid.partner_id._mark_as_regular_vendor()
                # ผู้เสนอราคาอื่นในรอบเดียวกันที่ไม่ได้ชนะ
                losers = bid.requisition_id.egp_bid_ids.filtered(
                    lambda b: not b.is_winner and b.partner_id
                )
                losers.mapped("partner_id")._mark_as_unselected_bidder()
        return res
