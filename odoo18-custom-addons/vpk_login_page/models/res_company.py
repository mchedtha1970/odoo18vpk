# -*- coding: utf-8 -*-
from odoo import models


class ResCompany(models.Model):
    _inherit = "res.company"

    def _vpk_sync_logo_web_from_partner(self):
        """Keep login ``/web/binary/company_logo`` aligned with the company form image."""
        for company in self:
            partner = company.partner_id
            if partner and partner.image_1920:
                company.logo_web = partner.image_1920