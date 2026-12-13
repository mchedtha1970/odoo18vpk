# -*- coding: utf-8 -*-
# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.budget_carryover import _default_carryover_expiry_date
from ..models.budget_multiyear import _parse_be_fiscal_year


class VpkBudgetCarryoverBatchWizard(models.TransientModel):
    _name = "vpk.budget.carryover.batch.wizard"
    _description = "คัดกรองรายการผูกพันค้างจ่ายปลายปีเพื่อสร้างคำขอกันเงินเหลื่อมปี"

    company_id = fields.Many2one(
        comodel_name="res.company",
        default=lambda self: self.env.company,
        required=True,
    )
    source_fiscal_year = fields.Char(
        string="ปีงบประมาณต้นทาง (พ.ศ.)",
        required=True,
        default=lambda self: str(fields.Date.context_today(self).year + 543),
    )
    target_fiscal_year = fields.Char(
        string="ปีงบประมาณที่กันไปเบิก (พ.ศ.)",
        required=True,
        default=lambda self: str(fields.Date.context_today(self).year + 544),
    )
    target_budget_id = fields.Many2one(
        comodel_name="budget.budget",
        string="แผนงบประมาณปีเป้าหมาย (ไม่บังคับ)",
        domain="[('company_id', '=', company_id)]",
    )
    fund_source_id = fields.Many2one(
        comodel_name="vpk.budget.fund.source",
        string="กรองตามแหล่งเงิน (ไม่บังคับ)",
    )
    analytic_account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="กรองตามหน่วยงาน (ไม่บังคับ)",
    )
    initial_expiry_date = fields.Date(
        string="วันครบกำหนดเบิกจ่ายเริ่มต้น",
        required=True,
        default=lambda self: _default_carryover_expiry_date(
            str(fields.Date.context_today(self).year + 544)
        ),
    )
    default_reason = fields.Text(
        string="เหตุผลเริ่มต้นในการขอกันเงิน",
        default="ก่อหนี้ผูกพัน (PO) แล้วแต่ผู้จำหน่ายยังส่งมอบ/ตรวจรับไม่แล้วเสร็จภายในสิ้นปีงบประมาณ",
        required=True,
    )
    line_ids = fields.One2many(
        comodel_name="vpk.budget.carryover.batch.wizard.line",
        inverse_name="wizard_id",
        string="รายการ PO ผูกพันค้างจ่ายที่ตรวจพบ",
    )

    @api.onchange("source_fiscal_year")
    def _onchange_source_fiscal_year(self):
        for wiz in self:
            ce = _parse_be_fiscal_year(wiz.source_fiscal_year)
            if ce:
                target_be = str(ce + 544)
                wiz.target_fiscal_year = target_be
                wiz.initial_expiry_date = _default_carryover_expiry_date(target_be)

    def action_load_candidates(self):
        """Find confirmed POs with open budget commitment that do not have an active carryover yet."""
        self.ensure_one()
        self.line_ids.unlink()
        existing_po_ids = set(
            self.env["vpk.budget.carryover"]
            .search(
                [
                    ("purchase_order_id", "!=", False),
                    ("state", "in", ("draft", "submitted", "reviewed", "active")),
                ]
            )
            .mapped("purchase_order_id")
            .ids
        )
        pos = self.env["purchase.order"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("state", "in", ("purchase", "done")),
                ("budget_committed_amount", ">", 0.01),
            ],
            order="date_order asc, id asc",
        )
        line_vals = []
        for po in pos:
            if po.id in existing_po_ids:
                continue
            bline = po.order_line.mapped("budget_line_id")[:1]
            if not bline:
                continue
            if self.fund_source_id and bline.fund_source_id != self.fund_source_id:
                continue
            if self.analytic_account_id and bline.analytic_account_id != self.analytic_account_id:
                continue
            if not (bline.analytic_account_id and bline.fund_source_id and bline.general_budget_id):
                continue
            line_vals.append(
                {
                    "wizard_id": self.id,
                    "selected": True,
                    "purchase_order_id": po.id,
                    "partner_id": po.partner_id.id,
                    "source_budget_line_id": bline.id,
                    "analytic_account_id": bline.analytic_account_id.id,
                    "fund_source_id": bline.fund_source_id.id,
                    "general_budget_id": bline.general_budget_id.id,
                    "carryover_amount": po.budget_committed_amount,
                }
            )
        if line_vals:
            self.env["vpk.budget.carryover.batch.wizard.line"].create(line_vals)
        return {
            "type": "ir.actions.act_window",
            "name": _("คัดกรองรายการขอกันเงินไว้เบิกเหลื่อมปีปลายปี"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_create_carryovers(self):
        self.ensure_one()
        selected = self.line_ids.filtered(lambda l: l.selected and l.carryover_amount > 0)
        if not selected:
            raise UserError(_("กรุณากด 'ค้นหารายการ PO ค้างจ่าย' และเลือกอย่างน้อย 1 รายการ"))
        Carryover = self.env["vpk.budget.carryover"]
        created = Carryover.browse()
        for line in selected:
            bline = line.source_budget_line_id
            created |= Carryover.create(
                {
                    "source_fiscal_year": self.source_fiscal_year,
                    "target_fiscal_year": self.target_fiscal_year,
                    "carryover_type": "committed",
                    "purchase_order_id": line.purchase_order_id.id,
                    "partner_id": line.partner_id.id,
                    "source_budget_id": bline.budget_id.id if bline else False,
                    "source_budget_line_id": bline.id if bline else False,
                    "target_budget_id": self.target_budget_id.id if self.target_budget_id else False,
                    "analytic_account_id": line.analytic_account_id.id,
                    "fund_source_id": line.fund_source_id.id,
                    "general_budget_id": line.general_budget_id.id,
                    "budget_group_id": bline.budget_group_id.id if (bline and bline.budget_group_id) else False,
                    "carryover_amount": line.carryover_amount,
                    "initial_expiry_date": self.initial_expiry_date,
                    "current_expiry_date": self.initial_expiry_date,
                    "reason": self.default_reason,
                }
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("คำขอกันเงินไว้เบิกเหลื่อมปีที่สร้างใหม่"),
            "res_model": "vpk.budget.carryover",
            "view_mode": "list,form",
            "domain": [("id", "in", created.ids)],
        }


class VpkBudgetCarryoverBatchWizardLine(models.TransientModel):
    _name = "vpk.budget.carryover.batch.wizard.line"
    _description = "รายการคัดกรอง PO สำหรับกันเงินเหลื่อมปี"

    wizard_id = fields.Many2one(
        comodel_name="vpk.budget.carryover.batch.wizard",
        required=True,
        ondelete="cascade",
    )
    selected = fields.Boolean(string="เลือก", default=True)
    purchase_order_id = fields.Many2one(
        comodel_name="purchase.order",
        string="ใบสั่งซื้อ (PO)",
        readonly=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="ผู้จำหน่าย",
        readonly=True,
    )
    source_budget_line_id = fields.Many2one(
        comodel_name="budget.lines",
        string="รายการงบต้นทาง",
        readonly=True,
    )
    analytic_account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="หน่วยงาน",
        readonly=True,
    )
    fund_source_id = fields.Many2one(
        comodel_name="vpk.budget.fund.source",
        string="แหล่งเงิน",
        readonly=True,
    )
    general_budget_id = fields.Many2one(
        comodel_name="account.budget.post",
        string="หมวดงบ",
        readonly=True,
    )
    currency_id = fields.Many2one(
        related="wizard_id.company_id.currency_id",
        readonly=True,
    )
    carryover_amount = fields.Monetary(
        string="ยอดขอกันเงิน",
        currency_field="currency_id",
    )
