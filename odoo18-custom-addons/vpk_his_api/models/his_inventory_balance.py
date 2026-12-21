# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, fields, models
from odoo.exceptions import UserError

from .his_inventory_common import to_his_datetime


class HisInventoryBalance(models.Model):
    _name = "vpk.his.inventory.balance"
    _description = "HIS Stock Balance Reconciliation"
    _order = "id desc"

    name = fields.Char(required=True, default="HIS Stock Balance")
    as_of = fields.Char()
    store_code = fields.Char()
    item_code = fields.Char()
    batch_no = fields.Char()
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Done"), ("failed", "Failed")],
        default="draft",
        required=True,
    )
    message = fields.Text()
    line_ids = fields.One2many("vpk.his.inventory.balance.line", "balance_id")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )

    def action_fetch(self):
        outbound = self.env["vpk.his.inventory.outbound"]
        for rec in self:
            rec.line_ids.unlink()
            try:
                result = outbound.fetch_stock_balance(
                    as_of=rec.as_of or None,
                    store_code=rec.store_code or None,
                    item_code=rec.item_code or None,
                    batch_no=rec.batch_no or None,
                )
            except UserError as err:
                rec.write({"state": "failed", "message": str(err)})
                continue
            rec.as_of = result.get("as_of") or rec.as_of or to_his_datetime(
                fields.Datetime.now()
            )
            lines = []
            for row in result.get("items") or []:
                erp_qty = rec._erp_qty(
                    row.get("store_code"), row.get("item_code"), row.get("batch_no")
                )
                his_qty = float(row.get("on_hand_qty") or 0)
                lines.append(
                    (
                        0,
                        0,
                        {
                            "store_code": row.get("store_code"),
                            "item_code": row.get("item_code"),
                            "batch_no": row.get("batch_no"),
                            "base_uom": row.get("base_uom"),
                            "on_hand_qty": his_qty,
                            "available_qty": float(row.get("available_qty") or 0),
                            "erp_qty": erp_qty,
                            "difference_qty": erp_qty - his_qty,
                        },
                    )
                )
            rec.write({"line_ids": lines, "state": "done", "message": False})
        return True

    def _erp_qty(self, store_code, item_code, batch_no):
        store = self.env["vpk.his.store.map"].sudo().search(
            [
                ("his_store_code", "=", store_code),
                ("store_type", "=", "Sub"),
                ("company_id", "=", self.company_id.id),
            ],
            limit=1,
        )
        if not store:
            return 0.0
        product = self.env["product.product"].sudo().search(
            [("default_code", "=", item_code)], limit=1
        )
        if not product:
            return 0.0
        domain = [
            ("product_id", "=", product.id),
            ("location_id", "child_of", store.stock_location().id),
        ]
        if batch_no:
            lot = self.env["stock.lot"].sudo().search(
                [("name", "=", batch_no), ("product_id", "=", product.id)], limit=1
            )
            if not lot:
                return 0.0
            domain.append(("lot_id", "=", lot.id))
        quants = self.env["stock.quant"].sudo().search(domain)
        return sum(quants.mapped("quantity"))


class HisInventoryBalanceLine(models.Model):
    _name = "vpk.his.inventory.balance.line"
    _description = "HIS Stock Balance Line"

    balance_id = fields.Many2one(
        "vpk.his.inventory.balance", required=True, ondelete="cascade"
    )
    store_code = fields.Char()
    item_code = fields.Char()
    batch_no = fields.Char()
    base_uom = fields.Char()
    on_hand_qty = fields.Float()
    available_qty = fields.Float()
    erp_qty = fields.Float()
    difference_qty = fields.Float()
