# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, models
from odoo.exceptions import UserError


class PurchaseRequestLineMakePurchaseRequisition(models.TransientModel):
    _inherit = "purchase.request.line.make.purchase.requisition"

    def _vpk_purchase_requests_from_context(self):
        active_model = self.env.context.get("active_model")
        active_ids = self.env.context.get("active_ids")
        if not active_model or not active_ids:
            return self.env["purchase.request"]
        records = self.env[active_model].browse(active_ids)
        if active_model == "purchase.request.line":
            return records.mapped("request_id")
        return records

    def _validate_purchase_request_selection(self):
        super()._validate_purchase_request_selection()
        for request in self._vpk_purchase_requests_from_context():
            if request._get_egp_requisitions():
                raise UserError(
                    _("ใบขอซื้อ %s มีกระบวนการ e-GP แล้ว") % request.display_name
                )
            if (
                "procurement_verified" in request._fields
                and not request.procurement_verified
                and request.state != "approved"
            ):
                raise UserError(
                    _(
                        "กรุณากดยืนยันการตรวจสอบรายการใบขอซื้อ %s ก่อนส่งเข้าระบบ e-GP"
                    )
                    % request.display_name
                )

    @api.model
    def _prepare_purchase_requisition(self, picking_type, group_id, company, origin):
        data = super()._prepare_purchase_requisition(picking_type, group_id, company, origin)
        data["requisition_type"] = "egp_procurement"
        return data

    @api.model
    def _vpk_prices_from_purchase_request_line(self, request_line, product_qty=None):
        """ดึงราคาต่อหน่วยและราคารวมจากรายการใบขอซื้อ"""
        qty = product_qty if product_qty is not None else (request_line.product_qty or 0.0)
        unit = 0.0
        if "budget_unit_price" in request_line._fields and request_line.budget_unit_price:
            unit = request_line.budget_unit_price
        elif request_line.estimated_cost and qty:
            unit = request_line.estimated_cost / qty
        elif request_line.estimated_cost:
            unit = request_line.estimated_cost
        total = request_line.estimated_cost or ((unit or 0.0) * (qty or 0.0))
        return unit or 0.0, total or 0.0

    @api.model
    def _prepare_purchase_requisition_line(self, pr, item):
        data = super()._prepare_purchase_requisition_line(pr, item)
        unit, total = self._vpk_prices_from_purchase_request_line(
            item.line_id, item.product_qty
        )
        data["price_unit"] = unit
        data["budget_amount"] = total
        return data

    def _vpk_sync_egp_line_prices_from_pr(self, requisitions):
        """เติมราคาต่อหน่วย/ราคารวมจากใบขอซื้อ กรณีสร้างใหม่หรือรวมรายการเดิม"""
        for line in requisitions.mapped("line_ids"):
            request_lines = line.purchase_request_lines.filtered(
                lambda request_line: not request_line.cancelled
            )
            if not request_lines:
                continue
            qty = line.product_qty or sum(request_lines.mapped("product_qty")) or 0.0
            total = sum(request_lines.mapped("estimated_cost")) or 0.0
            unit = 0.0
            if len(request_lines) == 1:
                unit, total = self._vpk_prices_from_purchase_request_line(
                    request_lines, qty
                )
            elif total and qty:
                unit = total / qty
            vals = {}
            if not line.price_unit and unit:
                vals["price_unit"] = unit
            if not line.budget_amount and total:
                vals["budget_amount"] = total
            elif line.price_unit and not line.budget_amount and line.product_qty:
                vals["budget_amount"] = line.price_unit * line.product_qty
            if vals:
                line.write(vals)

    def make_purchase_requisition(self):
        result = super().make_purchase_requisition()
        requisitions = self.env["purchase.requisition.line"].search(
            [("purchase_request_lines", "in", self.item_ids.mapped("line_id").ids)]
        ).mapped("requisition_id")
        for requisition in requisitions.filtered(
            lambda record: record.requisition_type == "egp_procurement"
        ):
            purchase_request = requisition.line_ids.purchase_request_lines.request_id[:1]
            if purchase_request:
                requisition.write(
                    {
                        "purchase_request_id": purchase_request.id,
                        "procurement_type_id": purchase_request.procurement_type_id.id,
                        "purchase_type_id": purchase_request.purchase_type_id.id,
                        "procurement_method_id": purchase_request.procurement_method_id.id,
                        "reference": purchase_request.name,
                    }
                )
                requisition._copy_committees_from_purchase_request()
            self._vpk_sync_egp_line_prices_from_pr(requisition)
        return result
