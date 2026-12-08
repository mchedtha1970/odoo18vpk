# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, fields, models


class PurchaseContractInstallment(models.Model):
    _inherit = "purchase.contract.installment"

    wa_ids = fields.One2many(
        comodel_name="work.acceptance",
        inverse_name="contract_installment_id",
        string="ใบตรวจรับ",
    )

    @api.depends(
        "purchase_request_line_ids",
        "purchase_request_line_ids.request_id.state",
        "purchase_request_line_ids.cancelled",
        "wa_ids.state",
    )
    def _compute_is_used(self):
        super()._compute_is_used()
        for line in self.filtered(lambda rec: not rec.is_used):
            line.is_used = bool(line.wa_ids.filtered(lambda wa: wa.state != "cancel"))
