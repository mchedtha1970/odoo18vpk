# -*- coding: utf-8 -*-
# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import date, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .budget_multiyear import _parse_be_fiscal_year, _thai_fiscal_year_bounds


def _default_carryover_expiry_date(target_fy_str):
    """Default Thai government carry-over deadline: March 31 of target fiscal year."""
    ce = _parse_be_fiscal_year(target_fy_str)
    if not ce:
        today = date.today()
        return date(today.year + 1, 3, 31)
    return date(ce, 3, 31)


class VpkBudgetCarryover(models.Model):
    _name = "vpk.budget.carryover"
    _description = "การกันเงินไว้เบิกเหลื่อมปี (Budget Carry-over)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="เลขที่เอกสารกันเงิน",
        required=True,
        copy=False,
        default=lambda self: _("New"),
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="องค์กร",
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="company_id.currency_id",
        readonly=True,
    )
    request_date = fields.Date(
        string="วันที่ยื่นขอกันเงิน",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    source_fiscal_year = fields.Char(
        string="ปีงบประมาณต้นทาง (พ.ศ.)",
        required=True,
        default=lambda self: str(fields.Date.context_today(self).year + 543),
        tracking=True,
    )
    target_fiscal_year = fields.Char(
        string="ปีงบประมาณที่กันไปเบิก (พ.ศ.)",
        required=True,
        default=lambda self: str(fields.Date.context_today(self).year + 544),
        tracking=True,
    )
    carryover_type = fields.Selection(
        selection=[
            ("committed", "มีหนี้ผูกพัน (PO / สัญญาแล้ว)"),
            ("uncommitted", "ไม่มีหนี้ผูกพัน (กรณีได้รับอนุมัติพิเศษ)"),
        ],
        string="ประเภทการกันเงิน",
        default="committed",
        required=True,
        tracking=True,
    )
    multiyear_id = fields.Many2one(
        comodel_name="vpk.budget.multiyear",
        string="โครงการงบผูกพันข้ามปี (ถ้ามี)",
        tracking=True,
    )
    purchase_order_id = fields.Many2one(
        comodel_name="purchase.order",
        string="ใบสั่งซื้อ / สั่งจ้าง (PO)",
        domain="[('state', 'in', ('purchase', 'done'))]",
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="ผู้จำหน่าย / คู่สัญญา",
        tracking=True,
    )
    contract_ref = fields.Char(
        string="เลขที่สัญญา / ใบสั่งจ้าง",
        tracking=True,
    )
    gfmis_po_number = fields.Char(
        string="เลขที่ PO ใน GFMIS",
        tracking=True,
        help="เลขที่ใบสั่งซื้อสั่งจ้างในระบบ New GFMIS Thai (ถ้ามี)",
    )
    source_budget_id = fields.Many2one(
        comodel_name="budget.budget",
        string="แผนงบประมาณปีต้นทาง",
        domain="[('company_id', '=', company_id)]",
        tracking=True,
    )
    source_budget_line_id = fields.Many2one(
        comodel_name="budget.lines",
        string="รายการงบประมาณปีต้นทาง",
        tracking=True,
    )
    target_budget_id = fields.Many2one(
        comodel_name="budget.budget",
        string="แผนงบประมาณปีเป้าหมาย (สำหรับสร้างบรรทัดงบเงินกัน)",
        domain="[('company_id', '=', company_id)]",
        tracking=True,
    )
    target_budget_line_id = fields.Many2one(
        comodel_name="budget.lines",
        string="รายการงบเงินกันเหลื่อมปี (budget.lines)",
        readonly=True,
        copy=False,
    )
    analytic_account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="หน่วยงาน / ศูนย์ต้นทุน",
        required=True,
        tracking=True,
    )
    fund_source_id = fields.Many2one(
        comodel_name="vpk.budget.fund.source",
        string="แหล่งเงิน",
        required=True,
        tracking=True,
    )
    general_budget_id = fields.Many2one(
        comodel_name="account.budget.post",
        string="หมวดงบประมาณ",
        required=True,
        tracking=True,
    )
    budget_group_id = fields.Many2one(
        comodel_name="vpk.budget.group",
        string="กลุ่มงบประมาณ",
        tracking=True,
    )
    po_open_committed_amount = fields.Monetary(
        string="ยอดผูกพันคงค้างตาม PO",
        compute="_compute_po_open_committed",
        currency_field="currency_id",
    )
    carryover_amount = fields.Monetary(
        string="วงเงินที่ขอกันไว้เบิกเหลื่อมปี",
        required=True,
        currency_field="currency_id",
        tracking=True,
    )
    disbursed_amount = fields.Monetary(
        string="ยอดเบิกจ่ายจริงแล้ว",
        compute="_compute_disbursement",
        store=True,
        currency_field="currency_id",
    )
    remaining_amount = fields.Monetary(
        string="ยอดเงินกันคงเหลือ",
        compute="_compute_disbursement",
        store=True,
        currency_field="currency_id",
    )
    lapsed_amount = fields.Monetary(
        string="ยอดตกพับ (พ้นกำหนด)",
        default=0.0,
        readonly=True,
        copy=False,
        currency_field="currency_id",
        tracking=True,
    )
    utilization_pct = fields.Float(
        string="ร้อยละการเบิกจ่าย (%)",
        compute="_compute_disbursement",
        store=True,
    )
    initial_expiry_date = fields.Date(
        string="วันครบกำหนดเบิกจ่ายเริ่มต้น",
        required=True,
        default=lambda self: _default_carryover_expiry_date(
            str(fields.Date.context_today(self).year + 544)
        ),
        tracking=True,
    )
    current_expiry_date = fields.Date(
        string="วันครบกำหนดเบิกจ่ายปัจจุบัน",
        required=True,
        default=lambda self: _default_carryover_expiry_date(
            str(fields.Date.context_today(self).year + 544)
        ),
        tracking=True,
        help="อัปเดตอัตโนมัติเมื่ออนุมัติคำขอขยายเวลาการกันเงิน",
    )
    days_until_expiry = fields.Integer(
        string="เหลือเวลา (วัน)",
        compute="_compute_expiry_metrics",
    )
    is_expiring_soon = fields.Boolean(
        string="ใกล้หมดเขต (≤30 วัน)",
        compute="_compute_expiry_metrics",
    )
    is_overdue = fields.Boolean(
        string="เลยกำหนดแล้ว",
        compute="_compute_expiry_metrics",
    )
    last_alert_threshold = fields.Integer(
        string="เกณฑ์แจ้งเตือนล่าสุด (วัน)",
        default=0,
        copy=False,
    )
    extension_ids = fields.One2many(
        comodel_name="vpk.budget.carryover.extension",
        inverse_name="carryover_id",
        string="ประวัติคำขอขยายเวลาการกันเงิน",
    )
    extension_count = fields.Integer(
        string="จำนวนครั้งที่ขอขยายเวลา",
        compute="_compute_extension_and_bill_counts",
    )
    approved_extension_count = fields.Integer(
        string="อนุมัติขยายเวลาแล้ว (ครั้ง)",
        compute="_compute_extension_and_bill_counts",
        store=True,
    )
    bill_ids = fields.One2many(
        comodel_name="account.move",
        inverse_name="budget_carryover_id",
        string="ใบแจ้งหนี้ / รายการตั้งหนี้ที่ตัดยอดเงินกันนี้",
    )
    bill_count = fields.Integer(
        string="จำนวนใบแจ้งหนี้",
        compute="_compute_extension_and_bill_counts",
    )
    reason = fields.Text(
        string="เหตุผลความจำเป็นในการขอกันเงิน",
        required=True,
        tracking=True,
    )
    approval_doc_no = fields.Char(
        string="เลขที่หนังสืออนุมัติกันเงิน (GFMIS / ภายใน)",
        tracking=True,
    )
    approval_date = fields.Date(
        string="วันที่อนุมัติตามหนังสือ",
        tracking=True,
    )
    requester_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ยื่นคำขอ",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    reviewed_by_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ตรวจสอบงบประมาณ",
        readonly=True,
        copy=False,
    )
    reviewed_date = fields.Datetime(
        string="วันที่ตรวจงบประมาณ",
        readonly=True,
        copy=False,
    )
    approved_by_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้อนุมัติ",
        readonly=True,
        copy=False,
        tracking=True,
    )
    approved_date = fields.Datetime(
        string="วันที่อนุมัติในระบบ",
        readonly=True,
        copy=False,
    )
    reject_reason = fields.Text(
        string="เหตุผลที่ไม่อนุมัติ",
        readonly=True,
        copy=False,
    )
    state = fields.Selection(
        selection=[
            ("draft", "ร่าง"),
            ("submitted", "รอตรวจงบประมาณ"),
            ("reviewed", "ผ่านตรวจงบ / รออนุมัติ"),
            ("active", "อนุมัติ / กำลังใช้งาน"),
            ("closed", "เบิกจ่ายครบแล้ว"),
            ("lapsed", "ตกพับ / หมดเขต"),
            ("rejected", "ไม่อนุมัติ"),
            ("cancelled", "ยกเลิก"),
        ],
        string="สถานะ",
        default="draft",
        required=True,
        tracking=True,
    )

    @api.depends("purchase_order_id", "purchase_order_id.budget_committed_amount", "source_budget_line_id")
    def _compute_po_open_committed(self):
        for rec in self:
            if rec.purchase_order_id:
                rec.po_open_committed_amount = rec.purchase_order_id.budget_committed_amount or 0.0
            elif rec.source_budget_line_id:
                rec.po_open_committed_amount = rec.source_budget_line_id.po_committed_amount or 0.0
            else:
                rec.po_open_committed_amount = 0.0

    @api.depends(
        "carryover_amount",
        "bill_ids.state",
        "bill_ids.move_type",
        "bill_ids.amount_total_signed",
        "bill_ids.amount_total",
    )
    def _compute_disbursement(self):
        for rec in self:
            posted_bills = rec.bill_ids.filtered(
                lambda m: m.state == "posted" and m.move_type in ("in_invoice", "in_refund")
            )
            disbursed = 0.0
            for bill in posted_bills:
                amt = bill.amount_total
                if bill.currency_id and rec.currency_id and bill.currency_id != rec.currency_id:
                    amt = bill.currency_id._convert(
                        amt, rec.currency_id, rec.company_id, bill.date or fields.Date.context_today(rec)
                    )
                if bill.move_type == "in_refund":
                    disbursed -= amt
                else:
                    disbursed += amt
            disbursed = max(disbursed, 0.0)
            rec.disbursed_amount = disbursed
            rec.remaining_amount = max((rec.carryover_amount or 0.0) - disbursed, 0.0)
            rec.utilization_pct = (
                (disbursed / rec.carryover_amount) * 100.0 if rec.carryover_amount else 0.0
            )

    @api.depends("current_expiry_date", "state")
    def _compute_expiry_metrics(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.current_expiry_date and rec.state == "active":
                delta = (rec.current_expiry_date - today).days
                rec.days_until_expiry = delta
                rec.is_expiring_soon = 0 <= delta <= 30
                rec.is_overdue = delta < 0
            else:
                rec.days_until_expiry = 0
                rec.is_expiring_soon = False
                rec.is_overdue = False

    @api.depends("extension_ids", "extension_ids.state", "bill_ids")
    def _compute_extension_and_bill_counts(self):
        for rec in self:
            rec.extension_count = len(rec.extension_ids)
            rec.approved_extension_count = len(
                rec.extension_ids.filtered(lambda e: e.state == "approved")
            )
            rec.bill_count = len(rec.bill_ids)

    @api.onchange("source_fiscal_year")
    def _onchange_source_fiscal_year(self):
        for rec in self:
            ce = _parse_be_fiscal_year(rec.source_fiscal_year)
            if ce:
                target_be = str(ce + 544)
                rec.target_fiscal_year = target_be
                exp = _default_carryover_expiry_date(target_be)
                rec.initial_expiry_date = exp
                rec.current_expiry_date = exp

    @api.onchange("initial_expiry_date")
    def _onchange_initial_expiry_date(self):
        for rec in self:
            if rec.initial_expiry_date and rec.state == "draft":
                rec.current_expiry_date = rec.initial_expiry_date

    @api.onchange("purchase_order_id")
    def _onchange_purchase_order_id(self):
        for rec in self:
            po = rec.purchase_order_id
            if not po:
                continue
            rec.partner_id = po.partner_id
            if po.budget_committed_amount and not rec.carryover_amount:
                rec.carryover_amount = po.budget_committed_amount
            bline = po.order_line.mapped("budget_line_id")[:1]
            if bline:
                rec.source_budget_line_id = bline
                rec.source_budget_id = bline.budget_id
                rec.analytic_account_id = bline.analytic_account_id
                rec.fund_source_id = bline.fund_source_id
                rec.general_budget_id = bline.general_budget_id
                rec.budget_group_id = bline.budget_group_id

    @api.onchange("source_budget_line_id")
    def _onchange_source_budget_line_id(self):
        for rec in self:
            bline = rec.source_budget_line_id
            if not bline:
                continue
            rec.source_budget_id = bline.budget_id
            rec.analytic_account_id = bline.analytic_account_id
            if bline.fund_source_id:
                rec.fund_source_id = bline.fund_source_id
            if bline.general_budget_id:
                rec.general_budget_id = bline.general_budget_id
            if bline.budget_group_id:
                rec.budget_group_id = bline.budget_group_id
            if not rec.carryover_amount and bline.po_committed_amount:
                rec.carryover_amount = bline.po_committed_amount

    @api.constrains("carryover_amount", "initial_expiry_date", "current_expiry_date", "source_budget_line_id", "state")
    def _check_carryover_rules(self):
        for rec in self:
            if rec.carryover_amount <= 0:
                raise ValidationError(_("วงเงินที่ขอกันไว้เบิกเหลื่อมปีต้องมากกว่า 0 บาท"))
            if rec.initial_expiry_date and rec.current_expiry_date and rec.current_expiry_date < rec.initial_expiry_date:
                raise ValidationError(
                    _("วันครบกำหนดเบิกจ่ายปัจจุบันต้องไม่น้อยกว่าวันครบกำหนดเริ่มต้น")
                )
            if rec.source_budget_line_id and rec.state in ("submitted", "reviewed", "active"):
                siblings = self.search(
                    [
                        ("source_budget_line_id", "=", rec.source_budget_line_id.id),
                        ("state", "in", ("submitted", "reviewed", "active")),
                    ]
                )
                total_co = sum(siblings.mapped("carryover_amount"))
                planned = rec.source_budget_line_id.planned_amount or 0.0
                if planned and total_co > planned + 0.01:
                    raise ValidationError(
                        _(
                            "ยอดรวมการขอกันเงินเหลื่อมปี (%s บาท) เกินวงเงินที่ได้รับจัดสรรของรายการงบต้นทาง (%s บาท)"
                        )
                        % (f"{total_co:,.2f}", f"{planned:,.2f}")
                    )

    @api.model_create_multi
    def create(self, vals_list):
        seq_model = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    seq_model.next_by_code("vpk.budget.carryover") or _("New")
                )
            if vals.get("initial_expiry_date") and not vals.get("current_expiry_date"):
                vals["current_expiry_date"] = vals["initial_expiry_date"]
        return super().create(vals_list)

    def _create_target_carryover_budget_line(self):
        """Optionally materialize a separate carry-over budget.lines record on target_budget_id."""
        BudgetLine = self.env["budget.lines"]
        for rec in self:
            if rec.target_budget_line_id or not rec.target_budget_id:
                continue
            date_from = rec.target_budget_id.date_from
            date_to = rec.current_expiry_date or rec.target_budget_id.date_to
            if not date_from:
                date_from, _end = _thai_fiscal_year_bounds(rec.target_fiscal_year)
            if not date_from:
                date_from = fields.Date.context_today(rec)
            if not date_to or date_to < date_from:
                date_to = rec.target_budget_id.date_to or (date_from + timedelta(days=180))
            bline = BudgetLine.create(
                {
                    "budget_id": rec.target_budget_id.id,
                    "analytic_account_id": rec.analytic_account_id.id,
                    "general_budget_id": rec.general_budget_id.id,
                    "fund_source_id": rec.fund_source_id.id,
                    "budget_group_id": rec.budget_group_id.id if rec.budget_group_id else False,
                    "plan_type": "in_plan",
                    "budget_nature": "carryover",
                    "carryover_id": rec.id,
                    "planned_amount": rec.carryover_amount,
                    "requested_amount": rec.carryover_amount,
                    "date_from": date_from,
                    "date_to": date_to,
                }
            )
            rec.target_budget_line_id = bline.id

    def action_submit(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("ส่งตรวจงบได้เฉพาะรายการสถานะ 'ร่าง'"))
            if rec.carryover_type == "committed" and not (
                rec.purchase_order_id or rec.contract_ref or rec.gfmis_po_number
            ):
                raise UserError(
                    _("กรณีมีหนี้ผูกพัน กรุณาระบุใบสั่งซื้อ (PO) หรือเลขที่สัญญา / เลข PO GFMIS")
                )
            rec.state = "submitted"
            rec.message_post(
                body=_("ส่งคำขอกันเงินไว้เบิกเหลื่อมปี วงเงิน %s บาท (ครบกำหนด %s)")
                % (f"{rec.carryover_amount:,.2f}", rec.current_expiry_date)
            )

    def action_budget_review(self):
        for rec in self:
            if rec.state != "submitted":
                raise UserError(_("ตรวจสอบงบได้เฉพาะสถานะ 'รอตรวจงบประมาณ'"))
            rec.write(
                {
                    "state": "reviewed",
                    "reviewed_by_id": self.env.user.id,
                    "reviewed_date": fields.Datetime.now(),
                }
            )
            rec.message_post(body=_("กลุ่มงานงบประมาณตรวจสอบยอดและเอกสารเรียบร้อยแล้ว — เสนอผู้อนุมัติ"))

    def action_approve(self):
        for rec in self:
            if rec.state not in ("submitted", "reviewed"):
                raise UserError(_("อนุมัติได้เฉพาะสถานะ 'รอตรวจงบประมาณ' หรือ 'ผ่านตรวจงบ/รออนุมัติ'"))
            rec.write(
                {
                    "state": "active",
                    "approved_by_id": self.env.user.id,
                    "approved_date": fields.Datetime.now(),
                    "lapsed_amount": 0.0,
                }
            )
            rec._create_target_carryover_budget_line()
            rec.message_post(
                body=_(
                    "อนุมัติการกันเงินไว้เบิกเหลื่อมปีแล้ว — วงเงิน %s บาท เบิกจ่ายได้ถึงวันที่ %s"
                )
                % (f"{rec.carryover_amount:,.2f}", rec.current_expiry_date)
            )

    def action_open_extend_wizard(self):
        self.ensure_one()
        if self.state not in ("active", "lapsed"):
            raise UserError(
                _("ขอขยายเวลาการกันเงินได้เฉพาะรายการสถานะ 'อนุมัติ/กำลังใช้งาน' หรือ 'ตกพับ/หมดเขต'")
            )
        next_no = len(self.extension_ids) + 1
        # Suggest extending by ~6 months (or to Sep 30 of the same year if currently <= Mar 31)
        cur = self.current_expiry_date or fields.Date.context_today(self)
        if cur.month <= 3:
            suggested = date(cur.year, 9, 30)
        elif cur.month <= 9:
            suggested = date(cur.year + 1, 3, 31)
        else:
            suggested = cur + timedelta(days=180)
        return {
            "type": "ir.actions.act_window",
            "name": _("ขอขยายเวลาการกันเงินไว้เบิกเหลื่อมปี"),
            "res_model": "vpk.budget.carryover.extend.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_carryover_id": self.id,
                "default_old_expiry_date": cur,
                "default_new_expiry_date": suggested,
                "default_extension_no": next_no,
            },
        }

    def action_close(self):
        for rec in self:
            if rec.state != "active":
                raise UserError(_("ปิดรายการได้เฉพาะสถานะ 'กำลังใช้งาน'"))
            rec.state = "closed"
            rec.message_post(
                body=_("ปิดรายการเงินกันไว้เบิกเหลื่อมปี (เบิกจ่ายแล้ว %s / %s บาท)")
                % (f"{rec.disbursed_amount:,.2f}", f"{rec.carryover_amount:,.2f}")
            )

    def action_lapse(self):
        for rec in self:
            if rec.state != "active":
                raise UserError(_("ปรับสถานะตกพับได้เฉพาะรายการสถานะ 'กำลังใช้งาน'"))
            lapsed = rec.remaining_amount
            rec.write({"state": "lapsed", "lapsed_amount": lapsed})
            rec.message_post(
                body=_(
                    "รายการกันเงินไว้เบิกเหลื่อมปีครบกำหนด/ตกพับแล้ว — ยอดตกพับคงเหลือ %s บาท"
                )
                % f"{lapsed:,.2f}"
            )

    def action_reject(self):
        for rec in self:
            if rec.state not in ("submitted", "reviewed"):
                raise UserError(_("ไม่อนุมัติได้เฉพาะรายการที่ส่งตรวจ/รออนุมัติ"))
            rec.state = "rejected"
            rec.message_post(body=_("ไม่อนุมัติคำขอกันเงินไว้เบิกเหลื่อมปี"))

    def action_cancel(self):
        for rec in self:
            if rec.bill_ids.filtered(lambda m: m.state == "posted"):
                raise UserError(
                    _("ไม่สามารถยกเลิกได้ เนื่องจากมีใบแจ้งหนี้ที่โพสต์ตัดยอดเงินกันนี้แล้ว")
                )
            rec.state = "cancelled"

    def action_reset_draft(self):
        for rec in self:
            if rec.state not in ("rejected", "cancelled"):
                raise UserError(_("ย้อนกลับเป็นร่างได้เฉพาะสถานะ 'ไม่อนุมัติ' หรือ 'ยกเลิก'"))
            rec.state = "draft"

    def action_view_extensions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("ประวัติคำขอขยายเวลาการกันเงิน"),
            "res_model": "vpk.budget.carryover.extension",
            "view_mode": "list,form",
            "domain": [("carryover_id", "=", self.id)],
            "context": {"default_carryover_id": self.id},
        }

    def action_view_bills(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("ใบแจ้งหนี้ที่ตัดยอดเงินกันเหลื่อมปี"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", self.bill_ids.ids)],
        }

    def _sync_state_after_disbursement(self):
        """Auto-close when fully disbursed, or reopen if bill cancelled within expiry date."""
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.state == "active" and rec.remaining_amount <= 0.01:
                rec.state = "closed"
                rec.message_post(
                    body=_("ปิดรายการอัตโนมัติ เนื่องจากเบิกจ่ายครบ 100%% (%s บาท)")
                    % f"{rec.disbursed_amount:,.2f}"
                )
            elif rec.state == "closed" and rec.remaining_amount > 0.01:
                if rec.current_expiry_date and rec.current_expiry_date >= today:
                    rec.state = "active"
                    rec.message_post(
                        body=_("เปิดใช้งานรายการกันเงินอีกครั้ง เนื่องจากมีการยกเลิก/ปรับปรุงใบแจ้งหนี้ (คงเหลือ %s บาท)")
                        % f"{rec.remaining_amount:,.2f}"
                    )

    @api.model
    def _cron_check_carryover_expiry(self):
        """Daily job: remind before expiry (60/30/15 days) and auto-lapse expired active carryovers."""
        today = fields.Date.context_today(self)
        active_records = self.search([("state", "=", "active")])
        thresholds = (60, 30, 15)
        for rec in active_records:
            if not rec.current_expiry_date:
                continue
            if rec.remaining_amount <= 0.01:
                rec._sync_state_after_disbursement()
                continue
            days_left = (rec.current_expiry_date - today).days
            if days_left < 0:
                rec.action_lapse()
                continue
            for th in sorted(thresholds):
                if days_left <= th and (rec.last_alert_threshold == 0 or th < rec.last_alert_threshold):
                    rec.last_alert_threshold = th
                    summary = _("แจ้งเตือนเงินกันไว้เบิกเหลื่อมปีใกล้หมดเขต (%s วัน)") % days_left
                    note = _(
                        "รายการ %s เหลือเวลาเบิกจ่ายอีก %s วัน (ครบกำหนด %s) ยอดคงเหลือ %s บาท "
                        "กรุณาเร่งเบิกจ่ายหรือยื่นคำขอขยายเวลาการกันเงิน"
                    ) % (rec.name, days_left, rec.current_expiry_date, f"{rec.remaining_amount:,.2f}")
                    rec.activity_schedule(
                        "mail.mail_activity_data_todo",
                        user_id=rec.requester_id.id,
                        summary=summary,
                        note=note,
                        date_deadline=rec.current_expiry_date,
                    )
                    rec.message_post(body=note)
                    break


class VpkBudgetCarryoverExtension(models.Model):
    _name = "vpk.budget.carryover.extension"
    _description = "คำขอขยายเวลาการกันเงินไว้เบิกเหลื่อมปี"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="เลขที่คำขอขยายเวลา",
        required=True,
        copy=False,
        default=lambda self: _("New"),
        tracking=True,
    )
    carryover_id = fields.Many2one(
        comodel_name="vpk.budget.carryover",
        string="รายการกันเงินไว้เบิกเหลื่อมปี",
        required=True,
        ondelete="cascade",
        index=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        related="carryover_id.company_id",
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related="carryover_id.currency_id",
        readonly=True,
    )
    analytic_account_id = fields.Many2one(
        related="carryover_id.analytic_account_id",
        store=True,
        readonly=True,
    )
    fund_source_id = fields.Many2one(
        related="carryover_id.fund_source_id",
        store=True,
        readonly=True,
    )
    extension_no = fields.Integer(
        string="ครั้งที่ขยายเวลา",
        required=True,
        default=1,
        tracking=True,
    )
    request_date = fields.Date(
        string="วันที่ยื่นคำขอ",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    old_expiry_date = fields.Date(
        string="วันครบกำหนดเดิม",
        required=True,
        tracking=True,
    )
    new_expiry_date = fields.Date(
        string="วันครบกำหนดใหม่ที่ขอขยาย",
        required=True,
        tracking=True,
    )
    extended_days = fields.Integer(
        string="จำนวนวันที่ขยายเพิ่ม",
        compute="_compute_extended_days",
        store=True,
    )
    remaining_amount_at_request = fields.Monetary(
        string="ยอดเงินกันคงเหลือ ณ วันยื่นขอ",
        currency_field="currency_id",
        readonly=True,
    )
    reason = fields.Text(
        string="เหตุผลความจำเป็นในการขอขยายเวลา",
        required=True,
        tracking=True,
    )
    approval_doc_no = fields.Char(
        string="เลขที่หนังสืออนุมัติขยายเวลา",
        tracking=True,
    )
    approval_date = fields.Date(
        string="วันที่หนังสืออนุมัติ",
        tracking=True,
    )
    requester_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ยื่นคำขอ",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    approved_by_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้อนุมัติ",
        readonly=True,
        copy=False,
        tracking=True,
    )
    approved_date = fields.Datetime(
        string="วันที่อนุมัติในระบบ",
        readonly=True,
        copy=False,
    )
    state = fields.Selection(
        selection=[
            ("draft", "ร่าง"),
            ("submitted", "รออนุมัติขยายเวลา"),
            ("approved", "อนุมัติขยายเวลาแล้ว"),
            ("rejected", "ไม่อนุมัติ"),
            ("cancelled", "ยกเลิก"),
        ],
        string="สถานะ",
        default="draft",
        required=True,
        tracking=True,
    )

    @api.depends("old_expiry_date", "new_expiry_date")
    def _compute_extended_days(self):
        for rec in self:
            if rec.old_expiry_date and rec.new_expiry_date:
                rec.extended_days = (rec.new_expiry_date - rec.old_expiry_date).days
            else:
                rec.extended_days = 0

    @api.onchange("carryover_id")
    def _onchange_carryover_id(self):
        for rec in self:
            co = rec.carryover_id
            if not co:
                continue
            rec.old_expiry_date = co.current_expiry_date
            rec.remaining_amount_at_request = co.remaining_amount
            rec.extension_no = len(co.extension_ids) + 1

    @api.constrains("old_expiry_date", "new_expiry_date")
    def _check_dates(self):
        for rec in self:
            if rec.old_expiry_date and rec.new_expiry_date and rec.new_expiry_date <= rec.old_expiry_date:
                raise ValidationError(
                    _("วันครบกำหนดใหม่ (%s) ต้องมากกว่าวันครบกำหนดเดิม (%s)")
                    % (rec.new_expiry_date, rec.old_expiry_date)
                )

    @api.model_create_multi
    def create(self, vals_list):
        seq_model = self.env["ir.sequence"]
        Carryover = self.env["vpk.budget.carryover"]
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    seq_model.next_by_code("vpk.budget.carryover.extension") or _("New")
                )
            if vals.get("carryover_id"):
                co = Carryover.browse(vals["carryover_id"])
                vals.setdefault("old_expiry_date", co.current_expiry_date)
                vals.setdefault("remaining_amount_at_request", co.remaining_amount)
                if not vals.get("extension_no"):
                    vals["extension_no"] = len(co.extension_ids) + 1
        return super().create(vals_list)

    def action_submit(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("ส่งอนุมัติได้เฉพาะสถานะ 'ร่าง'"))
            if rec.carryover_id.state not in ("active", "lapsed"):
                raise UserError(
                    _("ขอขยายเวลาได้เฉพาะรายการกันเงินสถานะ 'อนุมัติ/กำลังใช้งาน' หรือ 'ตกพับ/หมดเขต'")
                )
            rec.state = "submitted"
            rec.message_post(
                body=_("ส่งคำขอขยายเวลาครั้งที่ %s จาก %s เป็น %s")
                % (rec.extension_no, rec.old_expiry_date, rec.new_expiry_date)
            )

    def action_approve(self):
        for rec in self:
            if rec.state not in ("draft", "submitted"):
                raise UserError(_("อนุมัติได้เฉพาะสถานะ 'ร่าง' หรือ 'รออนุมัติขยายเวลา'"))
            co = rec.carryover_id
            if co.state in ("closed", "cancelled"):
                raise UserError(_("ไม่สามารถขยายเวลาให้รายการกันเงินที่ปิดแล้วหรือยกเลิกแล้ว"))
            rec.write(
                {
                    "state": "approved",
                    "approved_by_id": self.env.user.id,
                    "approved_date": fields.Datetime.now(),
                }
            )
            co_vals = {
                "current_expiry_date": rec.new_expiry_date,
                "last_alert_threshold": 0,
            }
            if co.state == "lapsed":
                co_vals["state"] = "active"
                co_vals["lapsed_amount"] = 0.0
            co.write(co_vals)
            if co.target_budget_line_id:
                co.target_budget_line_id.write({"date_to": rec.new_expiry_date})
            co.message_post(
                body=_(
                    "อนุมัติขยายเวลาการกันเงินครั้งที่ %s (%s) : ขยายวันครบกำหนดจาก %s → %s (+%s วัน)%s"
                )
                % (
                    rec.extension_no,
                    rec.name,
                    rec.old_expiry_date,
                    rec.new_expiry_date,
                    rec.extended_days,
                    (" | หนังสือเลขที่ " + rec.approval_doc_no) if rec.approval_doc_no else "",
                )
            )

    def action_reject(self):
        for rec in self:
            if rec.state != "submitted":
                raise UserError(_("ไม่อนุมัติได้เฉพาะสถานะ 'รออนุมัติขยายเวลา'"))
            rec.state = "rejected"
            rec.carryover_id.message_post(
                body=_("ไม่อนุมัติคำขอขยายเวลาครั้งที่ %s (%s)") % (rec.extension_no, rec.name)
            )

    def action_cancel(self):
        for rec in self:
            if rec.state == "approved":
                raise UserError(_("ไม่สามารถยกเลิกคำขอขยายเวลาที่อนุมัติไปแล้ว"))
            rec.state = "cancelled"
