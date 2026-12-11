# -*- coding: utf-8 -*-
from odoo import models


class ResPartner(models.Model):
    _inherit = "res.partner"

    def write(self, vals):
        res = super().write(vals)
        if "image_1920" in vals:
            companies = self.env["res.company"].sudo().search([("partner_id", "in", self.ids)])
            companies._vpk_sync_logo_web_from_partner()
        return res