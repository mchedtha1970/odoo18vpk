# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, fields, models
from odoo.exceptions import UserError


class ProcurementWebWithdrawWizard(models.TransientModel):
    _name = "procurement.web.withdraw.wizard"
    _description = "ถอนประกาศจากเว็บไซต์โรงพยาบาล"

    announcement_id = fields.Many2one(
        comodel_name="procurement.web.announcement",
        string="ประกาศ",
        required=True,
        readonly=True,
    )
    reason = fields.Char(string="เหตุผล", required=True)

    def action_confirm(self):
        self.ensure_one()
        if not self.env.user.has_group("purchase.group_purchase_manager"):
            raise UserError(_("เฉพาะผู้จัดการจัดซื้อถอนประกาศได้"))
        reason = (self.reason or "").strip()
        if not reason:
            raise UserError(_("กรุณาระบุเหตุผลที่ถอนประกาศ"))
        _status, _data, error = self.env["procurement.web.client"].withdraw(
            self.announcement_id, reason
        )
        if error:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("ถอนประกาศไม่สำเร็จ"),
                    "message": error,
                    "type": "danger",
                    "sticky": True,
                    "next": {"type": "ir.actions.act_window_close"},
                },
            }
        return {"type": "ir.actions.act_window_close"}
