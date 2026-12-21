# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .his_inventory_common import InventoryError, dump_json, load_json


class HisInventoryQueue(models.Model):
    _name = "vpk.his.inventory.queue"
    _description = "HIS Inventory Queue"
    _order = "id desc"
    _inherit = ["mail.thread"]

    name = fields.Char(required=True, copy=False, default="/", index=True)
    transaction_id = fields.Char(index=True)
    interface = fields.Selection(
        [
            ("TRANSFER", "TRANSFER"),
            ("EXCHANGE", "EXCHANGE"),
            ("DISPOSAL", "DISPOSAL"),
            ("PATIENT_ISSUE", "PATIENT_ISSUE"),
        ],
        required=True,
        index=True,
    )
    event_type = fields.Selection(
        [
            ("REQUESTED", "REQUESTED"),
            ("TRANSFERRED", "TRANSFERRED"),
            ("CONFIRMED", "CONFIRMED"),
        ],
        index=True,
    )
    document_no = fields.Char(index=True)
    request_no = fields.Char()
    payload_json = fields.Text()
    payload_hash = fields.Char()
    state = fields.Selection(
        [
            ("queued", "Queued"),
            ("picking_created", "Picking Created"),
            ("waiting_confirm", "Waiting Confirm"),
            ("done", "Done"),
            ("failed", "Failed"),
            ("cancelled", "Cancelled"),
        ],
        default="queued",
        required=True,
        tracking=True,
        index=True,
    )
    his_status = fields.Selection(
        [
            ("PENDING", "PENDING"),
            ("PROCESSING", "PROCESSING"),
            ("POSTED", "POSTED"),
            ("FAILED", "FAILED"),
            ("RETRYING", "RETRYING"),
            ("CANCELLED", "CANCELLED"),
        ],
        default="PENDING",
        required=True,
        tracking=True,
    )
    picking_ids = fields.Many2many("stock.picking", string="Pickings")
    error_code = fields.Char()
    error_message = fields.Text()
    errors_json = fields.Text()
    reference_no = fields.Char()
    source_store_code = fields.Char()
    dest_store_code = fields.Char()
    employee_ref = fields.Char(string="รหัสพนักงาน HIS")
    exchange_vendor_note = fields.Text(string="ผลประสาน vendor")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    line_ids = fields.One2many("vpk.his.inventory.queue.line", "queue_id")
    txn_id = fields.Many2one("vpk.his.inventory.txn", ondelete="set null")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("vpk.his.inventory.queue")
                    or "/"
                )
        return super().create(vals_list)

    def payload(self):
        self.ensure_one()
        return load_json(self.payload_json, default={})

    def action_create_picking(self):
        inbound = self.env["vpk.his.inventory.inbound"]
        for queue in self:
            if queue.picking_ids.filtered(lambda p: p.state != "cancel"):
                raise UserError(_("ใบนี้มี Stock Picking แล้ว ห้ามตัดสต็อกซ้ำ"))
            if queue.state not in ("queued", "failed"):
                raise UserError(_("สร้าง Stock Picking ได้เมื่อคิวอยู่ queued หรือ failed"))
            inbound.process_queue(queue)
        return True

    def action_confirm_batch_mismatch(self):
        inbound = self.env["vpk.his.inventory.inbound"]
        for queue in self:
            if queue.state != "waiting_confirm":
                raise UserError(_("ยืนยันได้เมื่อคิวรอเภสัชกรยืนยันยอด batch"))
            inbound.confirm_waiting_queue(queue)
        return True

    def action_record_vendor_result(self):
        self.ensure_one()
        if self.interface != "EXCHANGE":
            raise UserError(_("ใช้ได้กับงานแลกเปลี่ยนเท่านั้น"))
        return {
            "type": "ir.actions.act_window",
            "name": _("บันทึกผลประสาน vendor"),
            "res_model": "vpk.his.inventory.queue",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": {"form_view_ref": "vpk_his_api.view_his_inventory_queue_vendor_form"},
        }

    def action_apply_vendor_result(self):
        inbound = self.env["vpk.his.inventory.inbound"]
        for queue in self:
            inbound.apply_exchange_vendor_result(queue)
        return True

    def mark_failed(self, error):
        self.ensure_one()
        if isinstance(error, InventoryError):
            code, message, errors = error.error_code, error.message, error.errors
        else:
            code, message, errors = "INV-ERR-011", str(error), []
        self.write(
            {
                "state": "failed",
                "his_status": "FAILED",
                "error_code": code,
                "error_message": message,
                "errors_json": dump_json(errors),
            }
        )
        if self.txn_id:
            self.txn_id.mark_status(
                "FAILED",
                error_code=code,
                message=message,
                errors_json=dump_json(errors),
            )


class HisInventoryQueueLine(models.Model):
    _name = "vpk.his.inventory.queue.line"
    _description = "HIS Inventory Queue Line"
    _order = "line_no, id"

    queue_id = fields.Many2one(
        "vpk.his.inventory.queue", required=True, ondelete="cascade"
    )
    line_no = fields.Integer()
    item_code = fields.Char()
    product_id = fields.Many2one("product.product")
    batch_no = fields.Char()
    lot_id = fields.Many2one("stock.lot")
    expiry_date = fields.Date()
    qty = fields.Float()
    requested_qty = fields.Float()
    transferred_qty = fields.Float()
    uom = fields.Char()
    disposal_reason_code = fields.Char()
    disposal_reason = fields.Char()
    patient_hn = fields.Char()
    visit_no = fields.Char()
    patient_type = fields.Char()
    exchangeable = fields.Boolean(string="เปลี่ยนได้")
