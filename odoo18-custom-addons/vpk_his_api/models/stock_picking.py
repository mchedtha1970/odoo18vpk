# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, fields, models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    vpk_his_inventory_queue_id = fields.Many2one(
        "vpk.his.inventory.queue", string="HIS Inventory Queue", copy=False
    )
    vpk_his_transaction_id = fields.Char(string="HIS Transaction", copy=False)
    vpk_his_request_no = fields.Char(string="HIS Request No", copy=False)
    vpk_his_exchange_no = fields.Char(string="HIS Exchange No", copy=False)
    vpk_his_skip_outbound = fields.Boolean(copy=False)

    def _action_done(self):
        res = super()._action_done()
        self._vpk_his_close_requisition_batches()
        self._vpk_his_notify_inventory()
        return res

    def _vpk_his_notify_inventory(self):
        outbound = self.env["vpk.his.inventory.outbound"].sudo()
        for picking in self:
            if picking.picking_type_code == "incoming":
                outbound.send_goods_receipt(picking)
            elif picking.picking_type_code == "internal":
                outbound.send_transfer_done(picking)
            queue = picking.vpk_his_inventory_queue_id
            if queue and queue.interface == "EXCHANGE" and picking.state == "done":
                outbound.send_exchange_received(queue)
                if queue.state != "done":
                    queue.state = "done"

    def _vpk_his_close_requisition_batches(self):
        """Mark the HIS request posted only after every transfer step is done."""
        batches = self.env["vpk.his.batch"].sudo().search(
            [
                ("batch_type", "=", "stock_requisition"),
                ("state", "=", "ready"),
                ("picking_ids", "in", self.ids),
            ]
        )
        for batch in batches:
            pending = batch.picking_ids.filtered(
                lambda picking: picking.state not in ("done", "cancel")
            )
            done = batch.picking_ids.filtered(lambda picking: picking.state == "done")
            if done and not pending:
                batch.state = "posted"
                batch.message_post(body=_("โอนสินค้าจากคำขอ HIS ครบทุกขั้นตอนแล้ว"))
