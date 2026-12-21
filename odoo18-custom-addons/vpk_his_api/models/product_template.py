# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    vpk_his_item_kind = fields.Selection(
        [("medical", "medical"), ("supply", "supply")],
        string="HIS Item Kind",
    )
    vpk_his_connect = fields.Boolean(string="เชื่อม HIS")
    vpk_his_analytic_id = fields.Many2one(
        "account.analytic.account", string="HIS Analytic Account"
    )
    vpk_his_is_consignment = fields.Boolean(string="สินค้าฝากขาย")
    vpk_his_sync_message = fields.Char(string="ผลส่งทะเบียน HIS", readonly=True)

    @api.onchange("vpk_his_item_kind")
    def _onchange_vpk_his_item_kind(self):
        if self.vpk_his_item_kind:
            self.vpk_his_connect = True

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("vpk_his_item_kind") and "vpk_his_connect" not in vals:
                vals["vpk_his_connect"] = True
        records = super().create(vals_list)
        records._vpk_his_sync_item_master()
        return records

    def write(self, vals):
        if vals.get("vpk_his_item_kind") and "vpk_his_connect" not in vals:
            vals = dict(vals, vpk_his_connect=True)
        res = super().write(vals)
        if self.env.context.get("skip_his_inventory_sync"):
            return res
        watched = {
            "name",
            "default_code",
            "categ_id",
            "uom_id",
            "uom_po_id",
            "tracking",
            "use_expiration_date",
            "standard_price",
            "barcode",
            "active",
            "generic_name",
            "tmt_tpu",
            "vpk_his_item_kind",
            "vpk_his_connect",
            "vpk_his_analytic_id",
            "vpk_his_is_consignment",
        }
        if watched & set(vals):
            self._vpk_his_sync_item_master()
        return res

    def _vpk_his_sync_item_master(self):
        outbound = self.env["vpk.his.inventory.outbound"]
        for template in self.filtered("vpk_his_connect"):
            outbound.send_item_master(template)


class ProductProduct(models.Model):
    _inherit = "product.product"

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("skip_his_inventory_sync"):
            return res
        if {"default_code", "barcode", "active"} & set(vals):
            self.mapped("product_tmpl_id")._vpk_his_sync_item_master()
        return res
