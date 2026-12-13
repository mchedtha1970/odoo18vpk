# -*- coding: utf-8 -*-
# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


def _parse_be_fiscal_year(fy_str):
    """Parse Thai Buddhist fiscal year string (e.g. '2569') into CE integer year."""
    if not fy_str:
        return None
    s = str(fy_str).strip()
    if not s.isdigit():
        return None
    yr = int(s)
    return yr - 543 if yr > 2400 else yr


def _thai_fiscal_year_bounds(fy_str):
    """Return (date_from, date_to) for Thai fiscal year (Oct 1 prev CE -> Sep 30 CE)."""
    ce = _parse_be_fiscal_year(fy_str)
    if not ce:
        return (False, False)
    return (date(ce - 1, 10, 1), date(ce, 9, 30))


class VpkBudgetMultiyear(models.Model):
    _name = "vpk.budget.multiyear"
    _description = "งบผูกพันข้ามปี (Multi-year Commitment Budget)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="เลขที่เอกสาร",
        required=True,
        copy=False,
        default=lambda self: _("New"),
        tracking=True,
    )
    project_name = fields.Char(
        string="ชื่อโครงการ / รายการผูกพันข้ามปี",
        required=True,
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
    requester_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้รับผิดชอบ / ผู้บันทึก",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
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
    purchase_order_id = fields.Many2one(
        comodel_name="purchase.order",
        string="ใบสั่งซื้อ / สั่งจ้างอ้างอิง (PO)",
        tracking=True,
        domain="[('state', 'in', ('purchase', 'done'))]",
    )
    contract_ref = fields.Char(
        string="เลขที่สัญญา / โครงการ",
        tracking=True,
    )
    request_id = fields.Many2one(
        comodel_name="departmental.budget.request",
        string="ใบคำของบก่อสร้างต้นเรื่อง",
        index=True,
        copy=False,
        tracking=True,
        help="ใบคำของบประมาณปีที่ 1 ที่เป็นต้นเรื่องของโครงการผูกพันข้ามปีนี้",
    )
    request_line_id = fields.Many2one(
        comodel_name="departmental.budget.request.line",
        string="รายการคำของบต้นเรื่อง",
        index=True,
        copy=False,
    )
    construction_location = fields.Char(
        string="สถานที่ก่อสร้าง",
        tracking=True,
    )
    approval_doc_no = fields.Char(
        string="เลขที่หนังสืออนุมัติผูกพันข้ามปี",
        tracking=True,
    )
    approval_date = fields.Date(
        string="วันที่อนุมัติผูกพันข้ามปี",
        tracking=True,
    )
    start_fiscal_year = fields.Char(
        string="ปีงบประมาณเริ่มต้น (พ.ศ.)",
        required=True,
        default=lambda self: str(fields.Date.context_today(self).year + 543),
        tracking=True,
    )
    end_fiscal_year = fields.Char(
        string="ปีงบประมาณสิ้นสุด (พ.ศ.)",
        required=True,
        default=lambda self: str(fields.Date.context_today(self).year + 545),
        tracking=True,
    )
    line_ids = fields.One2many(
        comodel_name="vpk.budget.multiyear.line",
        inverse_name="multiyear_id",
        string="แผนแบ่งวงเงินรายปีงบประมาณ",
        copy=True,
    )
    carryover_ids = fields.One2many(
        comodel_name="vpk.budget.carryover",
        inverse_name="multiyear_id",
        string="รายการกันเงินเหลื่อมปีที่เกี่ยวข้อง",
    )
    carryover_count = fields.Integer(
        string="จำนวนรายการกันเงินเหลื่อมปี",
        compute="_compute_counts",
    )
    budget_line_count = fields.Integer(
        string="จำนวนรายการงบประจำปีที่สร้าง",
        compute="_compute_counts",
    )
    total_approved_amount = fields.Monetary(
        string="วงเงินผูกพันรวมทั้งโครงการ",
        compute="_compute_amounts",
        store=True,
        currency_field="currency_id",
        tracking=True,
    )
    allocated_amount = fields.Monetary(
        string="จัดสรรลงแผนงบแล้ว",
        compute="_compute_amounts",
        store=True,
        currency_field="currency_id",
    )
    disbursed_amount = fields.Monetary(
        string="เบิกจ่ายสะสมจริง",
        compute="_compute_amounts",
        currency_field="currency_id",
    )
    remaining_amount = fields.Monetary(
        string="คงเหลือทั้งโครงการ",
        compute="_compute_amounts",
        currency_field="currency_id",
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
    note = fields.Text(string="หมายเหตุ / รายละเอียดโครงการ")
    state = fields.Selection(
        selection=[
            ("draft", "ร่าง"),
            ("submitted", "รออนุมัติ"),
            ("active", "กำลังใช้งาน (ผูกพัน)"),
            ("done", "เสร็จสิ้น"),
            ("cancelled", "ยกเลิก"),
        ],
        string="สถานะ",
        default="draft",
        required=True,
        tracking=True,
    )

    @api.depends("line_ids.budget_line_id", "carryover_ids")
    def _compute_counts(self):
        for rec in self:
            rec.budget_line_count = len(rec.line_ids.filtered("budget_line_id"))
            rec.carryover_count = len(rec.carryover_ids)

    @api.depends(
        "line_ids.planned_amount",
        "line_ids.budget_line_id",
        "line_ids.disbursed_amount",
    )
    def _compute_amounts(self):
        for rec in self:
            total = sum(rec.line_ids.mapped("planned_amount"))
            allocated = sum(
                rec.line_ids.filtered("budget_line_id").mapped("planned_amount")
            )
            disbursed = sum(rec.line_ids.mapped("disbursed_amount"))
            rec.total_approved_amount = total
            rec.allocated_amount = allocated
            rec.disbursed_amount = disbursed
            rec.remaining_amount = max(total - disbursed, 0.0)

    @api.constrains("start_fiscal_year", "end_fiscal_year")
    def _check_fiscal_years(self):
        for rec in self:
            y_start = _parse_be_fiscal_year(rec.start_fiscal_year)
            y_end = _parse_be_fiscal_year(rec.end_fiscal_year)
            if not y_start or not y_end:
                raise ValidationError(
                    _("กรุณาระบุปีงบประมาณเริ่มต้นและสิ้นสุดเป็นตัวเลข พ.ศ. 4 หลัก เช่น 2569")
                )
            if y_end < y_start:
                raise ValidationError(
                    _("ปีงบประมาณสิ้นสุด (%s) ต้องไม่น้อยกว่าปีงบประมาณเริ่มต้น (%s)")
                    % (rec.end_fiscal_year, rec.start_fiscal_year)
                )

    @api.model_create_multi
    def create(self, vals_list):
        seq_model = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    seq_model.next_by_code("vpk.budget.multiyear") or _("New")
                )
        return super().create(vals_list)

    def action_submit(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("ส่งอนุมัติได้เฉพาะรายการสถานะ 'ร่าง'"))
            if not rec.line_ids:
                raise UserError(
                    _("กรุณาเพิ่มตารางแผนแบ่งวงเงินรายปีงบประมาณอย่างน้อย 1 ปีก่อนส่งอนุมัติ")
                )
            if rec.total_approved_amount <= 0:
                raise UserError(_("วงเงินผูกพันรวมต้องมากกว่า 0 บาท"))
            rec.state = "submitted"
            rec.message_post(body=_("ส่งอนุมัติงบผูกพันข้ามปีแล้ว"))

    def action_approve(self):
        for rec in self:
            if rec.state not in ("draft", "submitted"):
                raise UserError(_("อนุมัติได้เฉพาะรายการสถานะ 'ร่าง' หรือ 'รออนุมัติ'"))
            if not rec.line_ids or rec.total_approved_amount <= 0:
                raise UserError(_("กรุณาระบุแผนแบ่งวงเงินรายปีให้ครบถ้วนก่อนอนุมัติ"))
            rec.write(
                {
                    "state": "active",
                    "approved_by_id": self.env.user.id,
                    "approved_date": fields.Datetime.now(),
                }
            )
            rec.message_post(
                body=_("อนุมัติงบผูกพันข้ามปี วงเงินรวม %s บาท")
                % f"{rec.total_approved_amount:,.2f}"
            )

    def action_allocate_all_lines(self):
        """Create budget.lines for all multi-year tranches that already have annual_budget_id."""
        created_count = 0
        for rec in self:
            if rec.state != "active":
                raise UserError(_("จัดสรรลงแผนงบได้เฉพาะงบผูกพันข้ามปีที่อนุมัติแล้ว"))
            target_lines = rec.line_ids.filtered(
                lambda l: l.annual_budget_id and not l.budget_line_id
            )
            if not target_lines:
                raise UserError(
                    _(
                        "ไม่พบงวดปีงบประมาณที่พร้อมจัดสรร (กรุณาระบุ 'แผนงบประมาณประจำปี' ในตารางรายปีที่ยังไม่ได้จัดสรร)"
                    )
                )
            for line in target_lines:
                line.action_create_budget_line()
                created_count += 1
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("จัดสรรงบผูกพันข้ามปีสำเร็จ"),
                "message": _("สร้างรายการงบประมาณ (budget.lines) จำนวน %s งวดปีเรียบร้อยแล้ว")
                % created_count,
                "type": "success",
                "sticky": False,
            },
        }

    def action_mark_done(self):
        for rec in self:
            if rec.state != "active":
                raise UserError(_("ปิดโครงการได้เฉพาะสถานะ 'กำลังใช้งาน'"))
            rec.state = "done"
            rec.line_ids.filtered(lambda l: l.state != "done").write({"state": "done"})
            rec.message_post(body=_("ปิดโครงการงบผูกพันข้ามปีเรียบร้อยแล้ว"))

    def action_cancel(self):
        for rec in self:
            if rec.line_ids.filtered("budget_line_id"):
                raise UserError(
                    _("ไม่สามารถยกเลิกได้ เนื่องจากมีการจัดสรรลงรายการงบประมาณ (budget.lines) แล้ว")
                )
            rec.state = "cancelled"

    def action_reset_draft(self):
        for rec in self:
            if rec.state != "cancelled":
                raise UserError(_("ย้อนกลับเป็นร่างได้เฉพาะสถานะ 'ยกเลิก'"))
            rec.state = "draft"

    def action_view_budget_request(self):
        self.ensure_one()
        if not self.request_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("ใบคำของบก่อสร้างต้นเรื่อง"),
            "res_model": "departmental.budget.request",
            "res_id": self.request_id.id,
            "view_mode": "form",
        }

    def action_view_budget_lines(self):
        self.ensure_one()
        line_ids = self.line_ids.mapped("budget_line_id").ids
        return {
            "type": "ir.actions.act_window",
            "name": _("รายการงบประมาณ (งบผูกพันข้ามปี)"),
            "res_model": "budget.lines",
            "view_mode": "list,form",
            "domain": [("id", "in", line_ids)],
        }

    def action_view_carryovers(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("รายการกันเงินไว้เบิกเหลื่อมปี"),
            "res_model": "vpk.budget.carryover",
            "view_mode": "list,form",
            "domain": [("multiyear_id", "=", self.id)],
            "context": {
                "default_multiyear_id": self.id,
                "default_analytic_account_id": self.analytic_account_id.id,
                "default_fund_source_id": self.fund_source_id.id,
                "default_general_budget_id": self.general_budget_id.id,
                "default_budget_group_id": self.budget_group_id.id,
                "default_purchase_order_id": self.purchase_order_id.id,
                "default_contract_ref": self.contract_ref,
            },
        }


class VpkBudgetMultiyearLine(models.Model):
    _name = "vpk.budget.multiyear.line"
    _description = "แผนจัดสรรงบผูกพันข้ามปีรายปีงบประมาณ"
    _order = "fiscal_year asc, sequence asc, id asc"

    multiyear_id = fields.Many2one(
        comodel_name="vpk.budget.multiyear",
        string="โครงการงบผูกพันข้ามปี",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(string="ลำดับ", default=10)
    company_id = fields.Many2one(
        related="multiyear_id.company_id",
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related="multiyear_id.currency_id",
        readonly=True,
    )
    fiscal_year = fields.Char(
        string="ปีงบประมาณ (พ.ศ.)",
        required=True,
    )
    annual_budget_id = fields.Many2one(
        comodel_name="budget.budget",
        string="แผนงบประมาณประจำปีเป้าหมาย",
        domain="[('company_id', '=', company_id)]",
    )
    planned_amount = fields.Monetary(
        string="วงเงินผูกพันงวดปีนี้",
        required=True,
        currency_field="currency_id",
    )
    budget_line_id = fields.Many2one(
        comodel_name="budget.lines",
        string="รายการงบประมาณที่สร้าง",
        readonly=True,
        copy=False,
    )
    disbursed_amount = fields.Monetary(
        string="เบิกจ่ายจริง",
        compute="_compute_line_usage",
        currency_field="currency_id",
    )
    remaining_amount = fields.Monetary(
        string="คงเหลือของงวดปีนี้",
        compute="_compute_line_usage",
        currency_field="currency_id",
    )
    state = fields.Selection(
        selection=[
            ("planned", "วางแผน"),
            ("allocated", "จัดสรรลงแผนงบแล้ว"),
            ("done", "เบิกจ่ายครบแล้ว"),
        ],
        string="สถานะงวด",
        default="planned",
        readonly=True,
    )
    note = fields.Char(string="หมายเหตุ")

    @api.constrains("planned_amount")
    def _check_planned_amount(self):
        for line in self:
            if line.planned_amount <= 0:
                raise ValidationError(_("วงเงินผูกพันรายปีต้องมากกว่า 0 บาท"))

    @api.depends("planned_amount", "budget_line_id", "budget_line_id.practical_amount")
    def _compute_line_usage(self):
        for line in self:
            if line.budget_line_id:
                practical = line.budget_line_id.practical_amount or 0.0
                spent = abs(practical) if practical < 0 else practical
            else:
                spent = 0.0
            line.disbursed_amount = spent
            line.remaining_amount = max((line.planned_amount or 0.0) - spent, 0.0)

    def action_create_budget_line(self):
        """Allocate this multi-year tranche into a budget.lines record of the annual budget."""
        BudgetLine = self.env["budget.lines"]
        for line in self:
            parent = line.multiyear_id
            if parent.state != "active":
                raise UserError(_("ต้องอนุมัติเอกสารงบผูกพันข้ามปีก่อนจัดสรรลงแผนงบประจำปี"))
            if line.budget_line_id:
                raise UserError(_("งวดปี %s จัดสรรลงรายการงบประมาณแล้ว") % line.fiscal_year)
            if not line.annual_budget_id:
                raise UserError(
                    _("กรุณาเลือก 'แผนงบประมาณประจำปีเป้าหมาย' สำหรับปีงบประมาณ %s")
                    % line.fiscal_year
                )
            date_from = line.annual_budget_id.date_from
            date_to = line.annual_budget_id.date_to
            if not (date_from and date_to):
                date_from, date_to = _thai_fiscal_year_bounds(line.fiscal_year)
            if not (date_from and date_to):
                raise UserError(
                    _("ไม่สามารถคำนวณช่วงวันที่ของปีงบประมาณ %s ได้") % line.fiscal_year
                )
            bline = BudgetLine.create(
                {
                    "budget_id": line.annual_budget_id.id,
                    "analytic_account_id": parent.analytic_account_id.id,
                    "general_budget_id": parent.general_budget_id.id,
                    "fund_source_id": parent.fund_source_id.id,
                    "budget_group_id": parent.budget_group_id.id if parent.budget_group_id else False,
                    "plan_type": "in_plan",
                    "budget_nature": "multiyear",
                    "multiyear_line_id": line.id,
                    "planned_amount": line.planned_amount,
                    "requested_amount": line.planned_amount,
                    "date_from": date_from,
                    "date_to": date_to,
                }
            )
            line.write({"budget_line_id": bline.id, "state": "allocated"})
            parent.message_post(
                body=_(
                    "จัดสรรงวดปีงบ %s วงเงิน %s บาท ลงแผนงบ '%s' (Budget Line #%s)"
                )
                % (
                    line.fiscal_year,
                    f"{line.planned_amount:,.2f}",
                    line.annual_budget_id.display_name,
                    bline.id,
                )
            )
