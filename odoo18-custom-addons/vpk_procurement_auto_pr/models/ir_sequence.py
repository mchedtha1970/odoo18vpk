from odoo import fields, models


class IrSequence(models.Model):
    _inherit = "ir.sequence"

    def _create_date_range_seq(self, date):
        # web_save / RPC often passes sequence_date as str; OCA sequence_reset_period
        # expects a date and crashes on date.year otherwise.
        date = fields.Date.to_date(date) or fields.Date.context_today(self)
        return super()._create_date_range_seq(date)
