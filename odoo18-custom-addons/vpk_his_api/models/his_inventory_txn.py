# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, fields, models

from .his_inventory_common import dump_json, load_json, payload_hash


class HisInventoryTxn(models.Model):
    _name = "vpk.his.inventory.txn"
    _description = "HIS Inventory Transaction"
    _order = "id desc"
    _rec_name = "transaction_id"

    transaction_id = fields.Char(required=True, index=True)
    direction = fields.Selection(
        [("inbound", "Inbound"), ("outbound", "Outbound")],
        required=True,
        index=True,
    )
    interface = fields.Selection(
        [
            ("ITEM_MASTER", "ITEM_MASTER"),
            ("STORE_MASTER", "STORE_MASTER"),
            ("TRANSFER", "TRANSFER"),
            ("EXCHANGE", "EXCHANGE"),
            ("DISPOSAL", "DISPOSAL"),
            ("PATIENT_ISSUE", "PATIENT_ISSUE"),
            ("GOODS_RECEIPT", "GOODS_RECEIPT"),
            ("STOCK_BALANCE", "STOCK_BALANCE"),
        ],
        required=True,
        index=True,
    )
    document_no = fields.Char(index=True)
    payload_hash = fields.Char(index=True)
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
        index=True,
    )
    queue_id = fields.Many2one("vpk.his.inventory.queue", ondelete="set null")
    reference_no = fields.Char()
    error_code = fields.Char()
    message = fields.Text()
    errors_json = fields.Text()
    received_at = fields.Datetime(default=fields.Datetime.now)
    processed_at = fields.Datetime()
    retry_count = fields.Integer(default=0)
    last_payload_json = fields.Text()
    last_response_json = fields.Text()
    last_http_status = fields.Integer()
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )

    _sql_constraints = [
        (
            "transaction_company_uniq",
            "unique(transaction_id, company_id)",
            "transaction_id must be unique per company.",
        )
    ]

    @api.model
    def find(self, transaction_id, company=None):
        company = company or self.env.company
        return self.sudo().search(
            [
                ("transaction_id", "=", transaction_id),
                ("company_id", "=", company.id),
            ],
            limit=1,
        )

    def stored_response(self):
        self.ensure_one()
        stored = load_json(self.last_response_json, default=None)
        if stored:
            return stored, self.last_http_status or 200
        body = {
            "transaction_id": self.transaction_id,
            "reference_no": self.reference_no or None,
            "status": "POSTED" if self.his_status == "POSTED" else (
                "FAILED" if self.his_status == "FAILED" else self.his_status
            ),
            "error_code": self.error_code or None,
            "message": self.message or "",
            "errors": load_json(self.errors_json, default=[]),
        }
        if self.queue_id.request_no:
            body["request_no"] = self.queue_id.request_no
        http_status = 200 if self.his_status == "POSTED" else (
            self.last_http_status or 422
        )
        return body, http_status

    def remember_response(self, body, http_status):
        self.ensure_one()
        self.sudo().write(
            {
                "last_response_json": dump_json(body),
                "last_http_status": http_status,
            }
        )

    def mark_status(self, status, **extra):
        vals = {"his_status": status}
        if status in ("POSTED", "FAILED", "CANCELLED"):
            vals["processed_at"] = fields.Datetime.now()
        vals.update(extra)
        self.sudo().write(vals)

    @api.model
    def create_inbound(self, transaction_id, interface, document_no, payload, queue=None):
        return self.sudo().create(
            {
                "transaction_id": transaction_id,
                "direction": "inbound",
                "interface": interface,
                "document_no": document_no,
                "payload_hash": payload_hash(payload),
                "his_status": "PENDING",
                "queue_id": queue.id if queue else False,
                "last_payload_json": dump_json(payload),
                "received_at": fields.Datetime.now(),
                "company_id": self.env.company.id,
            }
        )

    @api.model
    def create_outbound(self, transaction_id, interface, document_no, payload):
        return self.sudo().create(
            {
                "transaction_id": transaction_id,
                "direction": "outbound",
                "interface": interface,
                "document_no": document_no,
                "payload_hash": payload_hash(payload) if payload else False,
                "his_status": "PENDING",
                "last_payload_json": dump_json(payload) if payload else False,
                "received_at": fields.Datetime.now(),
                "company_id": self.env.company.id,
            }
        )

    def to_inv011(self):
        self.ensure_one()
        return {
            "transaction_id": self.transaction_id,
            "interface": self.interface,
            "document_no": self.document_no or None,
            "status": self.his_status,
            "reference_no": self.reference_no or None,
            "error_code": self.error_code or None,
            "message": self.message or None,
            "errors": load_json(self.errors_json, default=[]),
            "received_at": self._iso(self.received_at),
            "processed_at": self._iso(self.processed_at) if self.processed_at else None,
        }

    def _iso(self, value):
        from .his_inventory_common import to_his_datetime

        return to_his_datetime(value) if value else None
