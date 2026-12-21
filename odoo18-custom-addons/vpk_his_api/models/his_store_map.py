# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .his_inventory_common import InventoryError


class HisStoreMap(models.Model):
    _name = "vpk.his.store.map"
    _description = "HIS Store Map"
    _order = "his_store_code, id"
    _rec_name = "his_store_code"

    his_store_code = fields.Char(required=True, index=True)
    name = fields.Char()
    warehouse_id = fields.Many2one("stock.warehouse", required=True, ondelete="restrict")
    location_id = fields.Many2one("stock.location", ondelete="restrict")
    store_type = fields.Selection(
        [
            ("Main", "Main"),
            ("Sub", "Sub"),
            ("Exchange", "Exchange"),
            ("Disposal", "Disposal"),
        ],
        required=True,
    )
    stock_category = fields.Selection(
        [("MEDICINE", "MEDICINE"), ("SUPPLY", "SUPPLY")],
        required=True,
    )
    analytic_account_id = fields.Many2one(
        "account.analytic.account", required=True, ondelete="restrict"
    )
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    sync_message = fields.Char(readonly=True)

    _sql_constraints = [
        (
            "his_store_code_company_uniq",
            "unique(his_store_code, company_id)",
            "HIS store code must be unique per company.",
        )
    ]

    @api.depends("his_store_code", "name", "warehouse_id")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = rec.name or rec.warehouse_id.name or rec.his_store_code

    def store_name(self):
        self.ensure_one()
        return self.name or self.warehouse_id.name or self.his_store_code

    def stock_location(self):
        self.ensure_one()
        return self.location_id or self.warehouse_id.lot_stock_id

    @api.model
    def find_by_his_code(self, store_code, company=None):
        code = (store_code or "").strip()
        if not code:
            raise InventoryError("INV-ERR-009", "store_code is required")
        company = company or self.env.company
        rec = self.sudo().search(
            [
                ("his_store_code", "=", code),
                ("company_id", "=", company.id),
                ("active", "=", True),
            ],
            limit=1,
        )
        if not rec:
            raise InventoryError("INV-ERR-002", "Store code %s not found" % code)
        return rec

    @api.model
    def find_by_location(self, location, company=None):
        if not location:
            return self.browse()
        company = company or location.company_id or self.env.company
        rec = self.sudo().search(
            [
                ("company_id", "=", company.id),
                ("active", "=", True),
                ("location_id", "=", location.id),
            ],
            limit=1,
        )
        if rec:
            return rec
        warehouse = location.warehouse_id
        if not warehouse:
            warehouse = self.env["stock.warehouse"].sudo().search(
                [("lot_stock_id", "parent_of", location.id)], limit=1
            )
        if warehouse:
            rec = self.sudo().search(
                [
                    ("company_id", "=", company.id),
                    ("active", "=", True),
                    ("warehouse_id", "=", warehouse.id),
                    ("location_id", "=", False),
                ],
                limit=1,
            )
            if rec:
                return rec
            rec = self.sudo().search(
                [
                    ("company_id", "=", company.id),
                    ("active", "=", True),
                    ("warehouse_id", "=", warehouse.id),
                ],
                limit=1,
            )
        return rec

    @api.model
    def require_store_type(self, store_type, company=None):
        company = company or self.env.company
        rec = self.sudo().search(
            [
                ("store_type", "=", store_type),
                ("company_id", "=", company.id),
                ("active", "=", True),
            ],
            limit=1,
        )
        if not rec:
            raise InventoryError(
                "INV-ERR-002",
                "No active %s store is mapped" % store_type,
            )
        return rec

    @api.constrains("location_id", "warehouse_id")
    def _check_location_warehouse(self):
        for rec in self:
            if rec.location_id and rec.warehouse_id:
                warehouse = rec.location_id.warehouse_id
                if warehouse and warehouse != rec.warehouse_id:
                    raise ValidationError(
                        _("Location must belong to the mapped warehouse.")
                    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_inv002()
        return records

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("skip_his_inventory_sync"):
            return res
        sync_fields = {
            "his_store_code",
            "name",
            "warehouse_id",
            "location_id",
            "store_type",
            "stock_category",
            "analytic_account_id",
            "active",
        }
        if sync_fields & set(vals):
            self._sync_inv002()
        return res

    def _sync_inv002(self):
        outbound = self.env["vpk.his.inventory.outbound"]
        for rec in self:
            outbound.send_store_master(rec)
