# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import models


class PurchaseRequestLineMakePurchaseOrder(models.TransientModel):
    _inherit = "purchase.request.line.make.purchase.order"

    def _must_create_egp_before_po(self, request_line):
        """อนุญาตสร้าง PO จากหน้า PR ได้เลย ไม่บังคับเปิด e-GP ก่อน"""
        return False
