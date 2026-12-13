# -*- coding: utf-8 -*-
# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class VpkBudgetCarryoverExtendWizard(models.TransientModel):
    _name = "vpk.budget.carryover.extend.wizard"
    _description = "Wizard ขอขยายเวลาการกันเงินไว้เบิกเหลื่อมปี"

    carryover_id = fields.Many2one(
        comodel_name="vpk.budget.carryover",
        string="รายการกันเงินไว้เบิกเหลื่อมปี",
        required=True,
        readonly=True,
    )
    extension_no = fields.Integer(
        string="ครั้งที่ขยายเวลา",
        required=True,
        readonly=True,
    )
    old_expiry_date = fields.Date(
        string="วันครบกำหนดเดิม",
        required=True,
        readonly=True,
    )
    new_expiry_date = fields.Date(
        string="วันครบกำหนดใหม่ที่ขอขยาย",
        required=True,
    )
    approval_doc_no = fields.Char(
        string="เลขที่หนังสือขอ/อนุมัติขยายเวลา (ถ้ามี)",
    )
    approval_date = fields.Date(
        string="วันที่หนังสือ (ถ้ามี)",
    )
    reason = fields.Text(
        string="เหตุผลความจำเป็นในการขอขยายเวลา",
        required=True,
    )
    submit_immediately = fields.Boolean(
        string="ส่งอนุมัติทันทีหลังสร้างคำขอ",
        default=True,
    )

    @api.constrains("old_expiry_date", "new_expiry_date")
    def _check_dates(self):
        for wiz in self:
            if wiz.old_expiry_date and wiz.new_expiry_date and wiz.new_expiry_date <= wiz.old_expiry_date:
                raise ValidationError(
                    _("วันครบกำหนดใหม่ (%s) ต้องมากกว่าวันครบกำหนดเดิม (%s)")
                    % (wiz.new_expiry_date, wiz.old_expiry_date)
                )

    def action_confirm(self):
        self.ensure_one()
        ext = self.env["vpk.budget.carryover.extension"].create(
            {
                "carryover_id": self.carryover_id.id,
                "extension_no": self.extension_no,
                "old_expiry_date": self.old_expiry_date,
                "new_expiry_date": self.new_expiry_date,
                "remaining_amount_at_request": self.carryover_id.remaining_amount,
                "approval_doc_no": self.approval_doc_no,
                "approval_date": self.approval_date,
                "reason": self.reason,
            }
        )
        if self.submit_immediately:
            ext.action_submit()
        return {
            "type": "ir.actions.act_window",
            "name": _("คำขอขยายเวลาการกันเงิน"),
            "res_model": "vpk.budget.carryover.extension",
            "res_id": ext.id,
            "view_mode": "form",
            "target": "current",
        }
