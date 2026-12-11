# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import timedelta

from odoo import api, fields, models


class ProcurementWebAnnouncementLog(models.Model):
    _name = "procurement.web.announcement.log"
    _description = "ประวัติการเรียก API เว็บไซต์โรงพยาบาล"
    _order = "id desc"
    _rec_name = "erp_ref"

    announcement_id = fields.Many2one(
        comodel_name="procurement.web.announcement",
        string="ประกาศ",
        ondelete="set null",
        index=True,
    )
    erp_ref = fields.Char(string="ERP Ref", index=True)
    http_method = fields.Char(string="Method")
    path = fields.Char(string="Path")
    http_status = fields.Integer(string="HTTP")
    action = fields.Char(string="Action")
    error_code = fields.Char(string="Error code")
    error_message = fields.Text(string="Error message")
    request_body = fields.Text(string="Request")
    response_body = fields.Text(string="Response")
    duration_ms = fields.Integer(string="เวลา (ms)")
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ส่ง",
        default=lambda self: self.env.user,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="บริษัท",
        default=lambda self: self.env.company,
        index=True,
    )

    @api.model
    def _gc_old_logs(self):
        days = int(
            self.env["ir.config_parameter"].sudo().get_param(
                "vpk_procurement_web.log_days", 365
            )
            or 365
        )
        days = max(days, 365)
        limit = fields.Datetime.now() - timedelta(days=days)
        self.sudo().search([("create_date", "<", limit)]).unlink()
