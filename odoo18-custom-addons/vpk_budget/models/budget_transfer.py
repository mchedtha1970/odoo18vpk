# -*- coding: utf-8 -*-
# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class VpkBudgetTransfer(models.Model):
    _name = "vpk.budget.transfer"
    _description = "ใบขอโอนย้ายงบประมาณ (Budget Transfer)"
    _inherit = ["mail.thread", "mail.activity.mixin", "tier.validation"]
    _order = "id desc"

    # Central VPK Tier Validation integration
    _state_from = ["draft", "submitted", "in_progress"]
    _state_to = ["done"]
    _cancel_state = "cancelled"
    _tier_validation_manual_config = False

    name = fields.Char(
        string="เลขที่เอกสารโอนงบ",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
        tracking=True,
    )
    date = fields.Date(
        string="วันที่ขอโอน",
        required=True,
        default=fields.Date.context_today,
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
        string="ผู้ขอโอนงบประมาณ",
        required=True,
        default=lambda self: self.env.user,
        tracking=True,
    )
    annual_budget_id = fields.Many2one(
        comodel_name="budget.budget",
        string="แผนงบประมาณประจำปี",
        required=True,
        domain="[('company_id', '=', company_id)]",
        tracking=True,
    )
    fiscal_year = fields.Char(
        string="ปีงบประมาณ (พ.ศ.)",
        compute="_compute_fiscal_year",
        store=True,
        readonly=False,
        tracking=True,
    )
    transfer_type = fields.Selection(
        selection=[
            ("between_post", "โอนเปลี่ยนหมวดงบประมาณ (ภายในหน่วยงานเดียวกัน)"),
            ("between_dept", "โอนย้ายระหว่างหน่วยงาน (ต่างศูนย์ต้นทุน)"),
            ("between_dept_post", "โอนย้ายข้ามหน่วยงานและหมวดงบประมาณ"),
            ("between_fund", "โอนเปลี่ยนแหล่งเงิน (กรณีได้รับอนุมัติพิเศษ)"),
        ],
        string="ประเภทการโอนย้าย",
        required=True,
        default="between_post",
        tracking=True,
    )
    approval_doc_no = fields.Char(
        string="เลขที่บันทึกข้อความ / หนังสืออนุมัติ",
        tracking=True,
    )
    approval_date = fields.Date(
        string="วันที่หนังสืออนุมัติ",
        tracking=True,
    )
    reason = fields.Text(
        string="เหตุผลความจำเป็นในการโอนย้ายงบประมาณ",
        tracking=True,
    )
    line_ids = fields.One2many(
        comodel_name="vpk.budget.transfer.line",
        inverse_name="transfer_id",
        string="รายการคู่โอนงบประมาณ",
        copy=True,
    )
    history_ids = fields.One2many(
        comodel_name="vpk.budget.adjustment.history",
        inverse_name="transfer_id",
        string="ประวัติการเปลี่ยนแปลงยอดงบประมาณ",
        readonly=True,
    )
    line_count = fields.Integer(
        string="จำนวนรายการโอน",
        compute="_compute_counts",
    )
    history_count = fields.Integer(
        string="จำนวนรายการประวัติ",
        compute="_compute_counts",
    )
    total_transfer_amount = fields.Monetary(
        string="ยอดเงินขอโอนรวม",
        compute="_compute_total_transfer_amount",
        store=True,
        currency_field="currency_id",
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "ร่าง"),
            ("submitted", "รออนุมัติ"),
            ("in_progress", "กำลังพิจารณาตามลำดับ"),
            ("done", "อนุมัติและโอนงบแล้ว"),
            ("reversed", "กลับรายการโอนแล้ว"),
            ("cancelled", "ยกเลิก"),
        ],
        string="สถานะ",
        default="draft",
        required=True,
        copy=False,
        tracking=True,
    )
    approved_by_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้อนุมัติลำดับสุดท้าย",
        readonly=True,
        copy=False,
        tracking=True,
    )
    approved_date = fields.Datetime(
        string="วันเวลาอนุมัติครบ",
        readonly=True,
        copy=False,
    )
    executed_by_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ดำเนินการโอนงบ",
        readonly=True,
        copy=False,
    )
    executed_date = fields.Datetime(
        string="วันเวลาโอนงบจริง",
        readonly=True,
        copy=False,
    )
    reversed_by_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้กลับรายการโอน",
        readonly=True,
        copy=False,
    )
    reversed_date = fields.Datetime(
        string="วันเวลากลับรายการโอน",
        readonly=True,
        copy=False,
    )
    reverse_reason = fields.Text(
        string="เหตุผลการกลับรายการโอน",
        readonly=True,
        copy=False,
    )

    @api.depends("annual_budget_id", "annual_budget_id.date_to", "date")
    def _compute_fiscal_year(self):
        for rec in self:
            ref_date = (
                rec.annual_budget_id.date_to
                if rec.annual_budget_id and rec.annual_budget_id.date_to
                else rec.date
            )
            if ref_date:
                rec.fiscal_year = str(ref_date.year + 543)
            elif not rec.fiscal_year:
                rec.fiscal_year = str(fields.Date.context_today(rec).year + 543)

    @api.depends("line_ids", "history_ids")
    def _compute_counts(self):
        for rec in self:
            rec.line_count = len(rec.line_ids)
            rec.history_count = len(rec.history_ids)

    @api.depends("line_ids.transfer_amount")
    def _compute_total_transfer_amount(self):
        for rec in self:
            rec.total_transfer_amount = sum(rec.line_ids.mapped("transfer_amount"))

    @api.model
    def _get_under_validation_exceptions(self):
        res = super()._get_under_validation_exceptions()
        return list(
            set(
                res
                + [
                    "state",
                    "approved_by_id",
                    "approved_date",
                    "executed_by_id",
                    "executed_date",
                ]
            )
        )

    @api.model
    def _get_after_validation_exceptions(self):
        res = super()._get_after_validation_exceptions()
        return list(
            set(
                res
                + [
                    "state",
                    "approved_by_id",
                    "approved_date",
                    "executed_by_id",
                    "executed_date",
                    "reversed_by_id",
                    "reversed_date",
                    "reverse_reason",
                    "approval_doc_no",
                    "approval_date",
                ]
            )
        )

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = seq.next_by_code("vpk.budget.transfer") or _("New")
        return super().create(vals_list)

    def _validate_transfer_lines(self):
        """Validate all transfer lines & enforce cumulative source availability Hard Block."""
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("กรุณาเพิ่มรายการคู่โอนงบประมาณอย่างน้อย 1 รายการ"))
        if not (self.reason or "").strip():
            raise UserError(_("กรุณาระบุเหตุผลความจำเป็นในการโอนย้ายงบประมาณ"))

        source_totals = defaultdict(float)
        source_records = {}

        for idx, line in enumerate(self.line_ids, start=1):
            if (line.transfer_amount or 0.0) <= 0.0:
                raise UserError(
                    _("รายการที่ %s: ยอดเงินขอโอนต้องมากกว่า 0 บาท") % idx
                )
            src = line.source_budget_line_id
            if not src:
                raise UserError(_("รายการที่ %s: กรุณาระบุรายการงบประมาณต้นทาง") % idx)

            if line.create_dest_line:
                if (
                    not line.dest_analytic_account_id
                    or not line.dest_general_budget_id
                    or not line.dest_fund_source_id
                ):
                    raise UserError(
                        _(
                            "รายการที่ %s: กรณีสร้างรายการงบปลายทางใหม่ "
                            "กรุณาระบุหน่วยงานปลายทาง หมวดงบปลายทาง และแหล่งเงินปลายทางให้ครบถ้วน"
                        )
                        % idx
                    )
                if (
                    line.dest_analytic_account_id == src.analytic_account_id
                    and line.dest_general_budget_id == src.general_budget_id
                    and line.dest_fund_source_id == src.fund_source_id
                    and (line.dest_budget_group_id == src.budget_group_id)
                ):
                    raise UserError(
                        _(
                            "รายการที่ %s: รายการงบปลายทางที่ขอสร้างใหม่มีหน่วยงาน/หมวด/แหล่งเงินเหมือนต้นทาง"
                        )
                        % idx
                    )
            else:
                dst = line.dest_budget_line_id
                if not dst:
                    raise UserError(
                        _(
                            "รายการที่ %s: กรุณาเลือกรายการงบประมาณปลายทาง "
                            "หรือติ๊ก 'สร้างรายการงบปลายทางใหม่'"
                        )
                        % idx
                    )
                if dst.id == src.id:
                    raise UserError(
                        _(
                            "รายการที่ %s: รายการงบประมาณต้นทางและปลายทางต้องไม่เป็นรายการเดียวกัน"
                        )
                        % idx
                    )

            source_totals[src.id] += line.transfer_amount
            source_records[src.id] = src

        # Hard Block: check cumulative transfer_out against live pr_available_amount
        for src_id, total_out in source_totals.items():
            src = source_records[src_id]
            src.invalidate_recordset(
                [
                    "planned_amount",
                    "practical_amount",
                    "pr_reserved_amount",
                    "po_committed_amount",
                    "carryover_reserved_amount",
                    "pr_available_amount",
                ]
            )
            avail = src.pr_available_amount or 0.0
            if total_out > avail + 0.005:
                raise UserError(
                    _(
                        "ไม่สามารถโอนงบประมาณได้ เนื่องจากยอดโอนออกเกินงบคงเหลือที่โอนได้\n"
                        "- รายการงบต้นทาง: %(dept)s / %(post)s\n"
                        "- งบประมาณตามแผนปัจจุบัน: %(planned)s บาท\n"
                        "- ใช้จริง/จอง PR/ผูกพัน PO/กันเหลื่อมปี: %(used)s บาท\n"
                        "- คงเหลือที่โอนได้จริง: %(avail)s บาท\n"
                        "- ยอดขอโอนออกรวมในเอกสารนี้: %(req)s บาท"
                    )
                    % {
                        "dept": src.analytic_account_id.display_name or "-",
                        "post": src.general_budget_id.display_name or "-",
                        "planned": f"{(src.planned_amount or 0.0):,.2f}",
                        "used": f"{max((src.planned_amount or 0.0) - avail, 0.0):,.2f}",
                        "avail": f"{avail:,.2f}",
                        "req": f"{total_out:,.2f}",
                    }
                )

    def action_load_default_approvers(self):
        """Auto-populate VPK approver lines according to hospital transfer thresholds."""
        ApprovalLine = self.env["vpk.approval.line"].sudo()
        Users = self.env["res.users"].sudo()
        mgr_group = self.env.ref("vpk_budget.group_vpk_budget_manager", raise_if_not_found=False)

        budget_head = Users.search(
            [("login", "=", "rbac_budget_head@vpk.local"), ("active", "=", True)],
            limit=1,
        )
        if not budget_head and mgr_group:
            budget_head = Users.search(
                [("groups_id", "in", [mgr_group.id]), ("id", "!=", 1), ("active", "=", True)],
                limit=1,
            )

        director = Users.search(
            [("login", "=", "rbac_director@vpk.local"), ("active", "=", True)],
            limit=1,
        )

        for rec in self:
            if rec.state != "draft":
                raise UserError(_("โหลดรายชื่อผู้อนุมัติได้เฉพาะเอกสารสถานะ 'ร่าง'"))
            rec.vpk_approver_line_ids.sudo().unlink()

            needs_director = bool(
                rec.total_transfer_amount >= 100000.0
                or rec.transfer_type in ("between_dept", "between_dept_post", "between_fund")
            )
            approvers = []
            if budget_head:
                approvers.append(
                    {
                        "res_model": rec._name,
                        "res_id": rec.id,
                        "sequence": 10,
                        "user_id": budget_head.id,
                        "is_check": needs_director,
                        "is_sign": not needs_director,
                    }
                )
            if needs_director and director and director != budget_head:
                approvers.append(
                    {
                        "res_model": rec._name,
                        "res_id": rec.id,
                        "sequence": 20,
                        "user_id": director.id,
                        "is_check": False,
                        "is_sign": True,
                    }
                )
            if not approvers:
                raise UserError(
                    _("ไม่พบผู้ใช้กลุ่มหัวหน้างานงบประมาณในระบบ กรุณาเพิ่มผู้อนุมัติในตารางด้วยตนเอง")
                )
            ApprovalLine.create(approvers)
            rec.message_post(
                body=_("โหลดรายชื่อผู้อนุมัติตามเกณฑ์อัตโนมัติ จำนวน %s ลำดับ") % len(approvers)
            )
        return True

    def action_submit(self):
        """Validate lines + start VPK Tier Validation."""
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("ส่งขออนุมัติได้เฉพาะเอกสารสถานะ 'ร่าง'"))
            rec._validate_transfer_lines()
            if not rec.need_validation:
                raise UserError(
                    _(
                        "ยังไม่ได้กำหนดลำดับการอนุมัติสำหรับใบขอโอนย้ายงบประมาณ\n"
                        "กรุณาไปที่เมนู กล่องอนุมัติเอกสาร → กำหนดลำดับการอนุมัติ"
                    )
                )
            reviews = rec.request_validation()
            if reviews:
                rec._update_counter({"review_created": True})
            rec.with_context(skip_validation_check=True).write({"state": "submitted"})
            rec.sudo().message_post(
                body=_(
                    "ส่งคำขอโอนย้ายงบประมาณวงเงินรวม %s บาท เข้าสู่กระบวนการอนุมัติตามลำดับแล้ว"
                )
                % f"{rec.total_transfer_amount:,.2f}"
            )
        return True

    def _get_or_create_dest_budget_line(self, line):
        """Resolve destination budget.lines; auto-create if create_dest_line is enabled."""
        self.ensure_one()
        if not line.create_dest_line and line.dest_budget_line_id:
            return line.dest_budget_line_id

        BudgetLine = self.env["budget.lines"].sudo()
        domain = [
            ("budget_id", "=", self.annual_budget_id.id),
            ("analytic_account_id", "=", line.dest_analytic_account_id.id),
            ("general_budget_id", "=", line.dest_general_budget_id.id),
            ("fund_source_id", "=", line.dest_fund_source_id.id),
        ]
        if line.dest_budget_group_id:
            domain.append(("budget_group_id", "=", line.dest_budget_group_id.id))
        else:
            domain.append(("budget_group_id", "=", False))

        existing = BudgetLine.search(domain, limit=1)
        if existing:
            line.sudo().with_context(skip_validation_check=True).write(
                {"dest_budget_line_id": existing.id}
            )
            return existing

        new_bline = BudgetLine.with_context(skip_budget_history_log=True).create(
            {
                "budget_id": self.annual_budget_id.id,
                "analytic_account_id": line.dest_analytic_account_id.id,
                "general_budget_id": line.dest_general_budget_id.id,
                "fund_source_id": line.dest_fund_source_id.id,
                "budget_group_id": line.dest_budget_group_id.id if line.dest_budget_group_id else False,
                "plan_type": "in_plan",
                "budget_nature": "annual",
                "planned_amount": 0.0,
                "requested_amount": 0.0,
                "date_from": self.annual_budget_id.date_from,
                "date_to": self.annual_budget_id.date_to,
            }
        )
        line.sudo().with_context(skip_validation_check=True).write(
            {"dest_budget_line_id": new_bline.id}
        )
        return new_bline

    def _apply_budget_transfer(self):
        """Atomically move planned_amount from source to dest & write immutable history rows."""
        History = self.env["vpk.budget.adjustment.history"].sudo()
        for rec in self:
            if rec.state == "done":
                continue
            # Re-validate source availability right before executing!
            rec._validate_transfer_lines()
            now = fields.Datetime.now()
            approver_id = self.env.user.id

            for line in rec.line_ids:
                src = line.source_budget_line_id.sudo()
                dst = rec._get_or_create_dest_budget_line(line).sudo()
                amt = float(line.transfer_amount or 0.0)

                src.invalidate_recordset(["planned_amount", "pr_available_amount"])
                dst.invalidate_recordset(["planned_amount", "pr_available_amount"])

                src_before = float(src.planned_amount or 0.0)
                src_avail_before = float(src.pr_available_amount or 0.0)
                src_after = src_before - amt
                src_avail_after = src_avail_before - amt

                dst_before = float(dst.planned_amount or 0.0)
                dst_avail_before = float(dst.pr_available_amount or 0.0)
                dst_after = dst_before + amt
                dst_avail_after = dst_avail_before + amt

                # Freeze line snapshot values for permanent audit fidelity
                line.sudo().with_context(skip_validation_check=True).write(
                    {
                        "snapshot_source_before": src_before,
                        "snapshot_source_avail_before": src_avail_before,
                        "snapshot_source_after": src_after,
                        "snapshot_dest_before": dst_before,
                        "snapshot_dest_after": dst_after,
                        "is_snapshot_frozen": True,
                    }
                )

                # Update planned_amount on both budget lines (suppress duplicate manual_adjust log)
                src.with_context(skip_budget_history_log=True).write(
                    {"planned_amount": src_after}
                )
                dst.with_context(skip_budget_history_log=True).write(
                    {"planned_amount": dst_after}
                )

                # Record immutable audit history rows (OUT on source, IN on destination)
                History.create(
                    [
                        {
                            "change_date": now,
                            "fiscal_year": rec.fiscal_year,
                            "budget_id": src.budget_id.id,
                            "budget_line_id": src.id,
                            "analytic_account_id": src.analytic_account_id.id,
                            "general_budget_id": src.general_budget_id.id,
                            "fund_source_id": src.fund_source_id.id,
                            "budget_group_id": src.budget_group_id.id if src.budget_group_id else False,
                            "change_type": "transfer_out",
                            "transfer_id": rec.id,
                            "transfer_line_id": line.id,
                            "counterpart_budget_line_id": dst.id,
                            "counterpart_analytic_account_id": dst.analytic_account_id.id,
                            "counterpart_general_budget_id": dst.general_budget_id.id,
                            "amount_before": src_before,
                            "delta_amount": -amt,
                            "amount_after": src_after,
                            "available_before": src_avail_before,
                            "available_after": src_avail_after,
                            "requested_by_id": rec.requester_id.id,
                            "approved_by_id": approver_id,
                            "executed_by_id": approver_id,
                            "approval_doc_no": rec.approval_doc_no or rec.name,
                            "reason": line.note or rec.reason,
                        },
                        {
                            "change_date": now,
                            "fiscal_year": rec.fiscal_year,
                            "budget_id": dst.budget_id.id,
                            "budget_line_id": dst.id,
                            "analytic_account_id": dst.analytic_account_id.id,
                            "general_budget_id": dst.general_budget_id.id,
                            "fund_source_id": dst.fund_source_id.id,
                            "budget_group_id": dst.budget_group_id.id if dst.budget_group_id else False,
                            "change_type": "transfer_in",
                            "transfer_id": rec.id,
                            "transfer_line_id": line.id,
                            "counterpart_budget_line_id": src.id,
                            "counterpart_analytic_account_id": src.analytic_account_id.id,
                            "counterpart_general_budget_id": src.general_budget_id.id,
                            "amount_before": dst_before,
                            "delta_amount": amt,
                            "amount_after": dst_after,
                            "available_before": dst_avail_before,
                            "available_after": dst_avail_after,
                            "requested_by_id": rec.requester_id.id,
                            "approved_by_id": approver_id,
                            "executed_by_id": approver_id,
                            "approval_doc_no": rec.approval_doc_no or rec.name,
                            "reason": line.note or rec.reason,
                        },
                    ]
                )

            rec.sudo().with_context(
                skip_validation_check=True, vpk_syncing_transfer_tier=True
            ).write(
                {
                    "state": "done",
                    "approved_by_id": approver_id,
                    "approved_date": now,
                    "executed_by_id": approver_id,
                    "executed_date": now,
                }
            )
            rec.sudo().message_post(
                body=_(
                    "อนุมัติครบทุกลำดับแล้ว — ระบบดำเนินการโอนย้ายงบประมาณรวม %s บาท "
                    "และบันทึกตารางประวัติการเปลี่ยนแปลงเรียบร้อยแล้ว"
                )
                % f"{rec.total_transfer_amount:,.2f}"
            )

    def _check_state_conditions(self, vals):
        if self.env.context.get("vpk_syncing_transfer_tier"):
            return False
        return super()._check_state_conditions(vals)

    def _sync_state_from_tier(self):
        """Sync document state from tier reviews; auto-execute budget transfer when fully validated."""
        if self.env.context.get("vpk_syncing_transfer_tier"):
            return
        for rec in self:
            rec.invalidate_recordset(["validation_status", "validated", "review_ids"])
            reviews = rec.review_ids
            if not reviews:
                continue
            if rec.validation_status == "validated":
                if rec.state not in ("done", "reversed"):
                    rec.with_context(vpk_syncing_transfer_tier=True)._apply_budget_transfer()
            elif rec.validation_status == "rejected":
                if rec.state != "cancelled":
                    rec.sudo().with_context(
                        skip_validation_check=True, vpk_syncing_transfer_tier=True
                    ).write({"state": "cancelled"})
            elif reviews.filtered(lambda r: r.status == "approved"):
                if rec.state in ("draft", "submitted"):
                    rec.sudo().with_context(
                        skip_validation_check=True, vpk_syncing_transfer_tier=True
                    ).write({"state": "in_progress"})

    def _validate_tier(self, tiers=False):
        res = super()._validate_tier(tiers)
        self._sync_state_from_tier()
        return res

    def _rejected_tier(self, tiers=False):
        res = super()._rejected_tier(tiers)
        self.with_context(skip_validation_check=True).write({"state": "cancelled"})
        self.sudo().message_post(body=_("คำขอโอนย้ายงบประมาณถูกไม่อนุมัติและยกเลิกแล้ว"))
        return res

    def restart_validation(self):
        res = super().restart_validation()
        to_reset = self.filtered(lambda r: r.state in ("submitted", "in_progress"))
        if to_reset:
            to_reset.with_context(skip_validation_check=True).write(
                {"state": "draft", "approved_by_id": False, "approved_date": False}
            )
        return res

    def action_reverse_transfer(self):
        """Reverse an already-executed budget transfer with Hard Block check on destination."""
        History = self.env["vpk.budget.adjustment.history"].sudo()
        for rec in self:
            if rec.state != "done":
                raise UserError(_("กลับรายการโอนได้เฉพาะเอกสารที่โอนงบแล้ว (สถานะ 'อนุมัติและโอนงบแล้ว')"))

            # Hard Block: check destination still has enough available budget to give back
            dest_totals = defaultdict(float)
            dest_records = {}
            for line in rec.line_ids:
                dst = line.dest_budget_line_id.sudo()
                if not dst:
                    raise UserError(_("ไม่พบรายการงบปลายทางสำหรับกลับรายการ"))
                dest_totals[dst.id] += float(line.transfer_amount or 0.0)
                dest_records[dst.id] = dst

            for dst_id, total_back in dest_totals.items():
                dst = dest_records[dst_id]
                dst.invalidate_recordset(["planned_amount", "pr_available_amount"])
                avail = float(dst.pr_available_amount or 0.0)
                if total_back > avail + 0.005:
                    raise UserError(
                        _(
                            "ไม่สามารถกลับรายการโอนได้ เนื่องจากรายการงบปลายทางมีการใช้/จอง/ผูกพันงบไปแล้ว\n"
                            "- รายการงบปลายทาง: %(dept)s / %(post)s\n"
                            "- ยอดคงเหลือปัจจุบันที่คืนได้: %(avail)s บาท\n"
                            "- ยอดที่ต้องคืนกลับต้นทาง: %(req)s บาท"
                        )
                        % {
                            "dept": dst.analytic_account_id.display_name or "-",
                            "post": dst.general_budget_id.display_name or "-",
                            "avail": f"{avail:,.2f}",
                            "req": f"{total_back:,.2f}",
                        }
                    )

            now = fields.Datetime.now()
            rev_user_id = self.env.user.id
            for line in rec.line_ids:
                src = line.source_budget_line_id.sudo()
                dst = line.dest_budget_line_id.sudo()
                amt = float(line.transfer_amount or 0.0)

                src.invalidate_recordset(["planned_amount", "pr_available_amount"])
                dst.invalidate_recordset(["planned_amount", "pr_available_amount"])

                src_before = float(src.planned_amount or 0.0)
                src_avail_before = float(src.pr_available_amount or 0.0)
                dst_before = float(dst.planned_amount or 0.0)
                dst_avail_before = float(dst.pr_available_amount or 0.0)

                src.with_context(skip_budget_history_log=True).write(
                    {"planned_amount": src_before + amt}
                )
                dst.with_context(skip_budget_history_log=True).write(
                    {"planned_amount": dst_before - amt}
                )

                History.create(
                    [
                        {
                            "change_date": now,
                            "fiscal_year": rec.fiscal_year,
                            "budget_id": dst.budget_id.id,
                            "budget_line_id": dst.id,
                            "analytic_account_id": dst.analytic_account_id.id,
                            "general_budget_id": dst.general_budget_id.id,
                            "fund_source_id": dst.fund_source_id.id,
                            "budget_group_id": dst.budget_group_id.id if dst.budget_group_id else False,
                            "change_type": "reverse_out",
                            "transfer_id": rec.id,
                            "transfer_line_id": line.id,
                            "counterpart_budget_line_id": src.id,
                            "counterpart_analytic_account_id": src.analytic_account_id.id,
                            "counterpart_general_budget_id": src.general_budget_id.id,
                            "amount_before": dst_before,
                            "delta_amount": -amt,
                            "amount_after": dst_before - amt,
                            "available_before": dst_avail_before,
                            "available_after": dst_avail_before - amt,
                            "requested_by_id": rev_user_id,
                            "approved_by_id": rev_user_id,
                            "executed_by_id": rev_user_id,
                            "approval_doc_no": rec.approval_doc_no or rec.name,
                            "reason": _("กลับรายการโอนงบประมาณ %s") % rec.name,
                        },
                        {
                            "change_date": now,
                            "fiscal_year": rec.fiscal_year,
                            "budget_id": src.budget_id.id,
                            "budget_line_id": src.id,
                            "analytic_account_id": src.analytic_account_id.id,
                            "general_budget_id": src.general_budget_id.id,
                            "fund_source_id": src.fund_source_id.id,
                            "budget_group_id": src.budget_group_id.id if src.budget_group_id else False,
                            "change_type": "reverse_in",
                            "transfer_id": rec.id,
                            "transfer_line_id": line.id,
                            "counterpart_budget_line_id": dst.id,
                            "counterpart_analytic_account_id": dst.analytic_account_id.id,
                            "counterpart_general_budget_id": dst.general_budget_id.id,
                            "amount_before": src_before,
                            "delta_amount": amt,
                            "amount_after": src_before + amt,
                            "available_before": src_avail_before,
                            "available_after": src_avail_before + amt,
                            "requested_by_id": rev_user_id,
                            "approved_by_id": rev_user_id,
                            "executed_by_id": rev_user_id,
                            "approval_doc_no": rec.approval_doc_no or rec.name,
                            "reason": _("กลับรายการโอนงบประมาณ %s") % rec.name,
                        },
                    ]
                )

            rec.with_context(skip_validation_check=True).write(
                {
                    "state": "reversed",
                    "reversed_by_id": rev_user_id,
                    "reversed_date": now,
                    "reverse_reason": _("กลับรายการโอนโดย %s") % self.env.user.display_name,
                }
            )
            rec.sudo().message_post(
                body=_(
                    "กลับรายการโอนงบประมาณรวม %s บาท คืนยอดต้นทางและบันทึกประวัติเรียบร้อยแล้ว"
                )
                % f"{rec.total_transfer_amount:,.2f}"
            )
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state in ("done", "reversed"):
                raise UserError(
                    _("เอกสารที่โอนงบแล้วไม่สามารถยกเลิกโดยตรงได้ กรุณาใช้ปุ่ม 'กลับรายการโอน'")
                )
            if rec.review_ids:
                rec.review_ids.sudo().unlink()
            rec.with_context(skip_validation_check=True).write({"state": "cancelled"})
        return True

    def action_reset_draft(self):
        for rec in self:
            if rec.state != "cancelled":
                raise UserError(_("ตั้งเป็นร่างได้เฉพาะเอกสารที่ยกเลิกแล้ว"))
            if rec.review_ids:
                rec.review_ids.sudo().unlink()
            rec.with_context(skip_validation_check=True).write(
                {
                    "state": "draft",
                    "approved_by_id": False,
                    "approved_date": False,
                }
            )
        return True

    def action_view_history(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("ประวัติการเปลี่ยนแปลงยอดงบประมาณ (%s)") % self.name,
            "res_model": "vpk.budget.adjustment.history",
            "view_mode": "list,form,pivot",
            "domain": [("transfer_id", "=", self.id)],
        }


class VpkBudgetTransferLine(models.Model):
    _name = "vpk.budget.transfer.line"
    _description = "รายการคู่โอนย้ายงบประมาณ"
    _order = "sequence asc, id asc"

    transfer_id = fields.Many2one(
        comodel_name="vpk.budget.transfer",
        string="ใบขอโอนงบประมาณ",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(string="ลำดับ", default=10)
    company_id = fields.Many2one(
        related="transfer_id.company_id",
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related="transfer_id.currency_id",
        readonly=True,
    )
    annual_budget_id = fields.Many2one(
        related="transfer_id.annual_budget_id",
        readonly=True,
    )
    transfer_state = fields.Selection(
        related="transfer_id.state",
        readonly=True,
    )

    # Source budget line
    source_budget_line_id = fields.Many2one(
        comodel_name="budget.lines",
        string="รายการงบต้นทาง (โอนออก)",
        required=True,
        domain="[('budget_id', '=', annual_budget_id)]",
    )
    source_analytic_account_id = fields.Many2one(
        related="source_budget_line_id.analytic_account_id",
        string="หน่วยงานต้นทาง",
        store=True,
        readonly=True,
    )
    source_general_budget_id = fields.Many2one(
        related="source_budget_line_id.general_budget_id",
        string="หมวดงบต้นทาง",
        store=True,
        readonly=True,
    )
    source_fund_source_id = fields.Many2one(
        related="source_budget_line_id.fund_source_id",
        string="แหล่งเงินต้นทาง",
        store=True,
        readonly=True,
    )

    # Destination budget line (or auto-create target)
    create_dest_line = fields.Boolean(
        string="สร้างรายการงบปลายทางใหม่",
        default=False,
        help="ติ๊กเมื่อหน่วยงาน/หมวดปลายทางยังไม่มีรายการงบในแผนงบปีนี้ ระบบจะสร้างให้เมื่ออนุมัติครบ",
    )
    dest_budget_line_id = fields.Many2one(
        comodel_name="budget.lines",
        string="รายการงบปลายทาง (โอนเข้า)",
        domain="[('budget_id', '=', annual_budget_id), ('id', '!=', source_budget_line_id)]",
    )
    dest_analytic_account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="หน่วยงานปลายทาง",
    )
    dest_general_budget_id = fields.Many2one(
        comodel_name="account.budget.post",
        string="หมวดงบปลายทาง",
    )
    dest_fund_source_id = fields.Many2one(
        comodel_name="vpk.budget.fund.source",
        string="แหล่งเงินปลายทาง",
    )
    dest_budget_group_id = fields.Many2one(
        comodel_name="vpk.budget.group",
        string="กลุ่มงบปลายทาง",
    )

    transfer_amount = fields.Monetary(
        string="ยอดเงินขอโอน",
        required=True,
        currency_field="currency_id",
    )

    # Frozen snapshots saved at transfer execution
    is_snapshot_frozen = fields.Boolean(default=False, copy=False, readonly=True)
    snapshot_source_before = fields.Monetary(currency_field="currency_id", copy=False, readonly=True)
    snapshot_source_avail_before = fields.Monetary(currency_field="currency_id", copy=False, readonly=True)
    snapshot_source_after = fields.Monetary(currency_field="currency_id", copy=False, readonly=True)
    snapshot_dest_before = fields.Monetary(currency_field="currency_id", copy=False, readonly=True)
    snapshot_dest_after = fields.Monetary(currency_field="currency_id", copy=False, readonly=True)

    # Display fields (live while draft/pending, frozen after execution)
    source_planned_before = fields.Monetary(
        string="ต้นทางเดิม",
        compute="_compute_preview_amounts",
        currency_field="currency_id",
    )
    source_available_before = fields.Monetary(
        string="ต้นทางคงเหลือโอนได้",
        compute="_compute_preview_amounts",
        currency_field="currency_id",
    )
    source_planned_after = fields.Monetary(
        string="ต้นทางหลังโอน",
        compute="_compute_preview_amounts",
        currency_field="currency_id",
    )
    dest_planned_before = fields.Monetary(
        string="ปลายทางเดิม",
        compute="_compute_preview_amounts",
        currency_field="currency_id",
    )
    dest_planned_after = fields.Monetary(
        string="ปลายทางหลังโอน",
        compute="_compute_preview_amounts",
        currency_field="currency_id",
    )
    note = fields.Char(string="หมายเหตุ")

    @api.onchange("dest_budget_line_id")
    def _onchange_dest_budget_line_id(self):
        for line in self:
            if line.dest_budget_line_id:
                line.create_dest_line = False
                line.dest_analytic_account_id = line.dest_budget_line_id.analytic_account_id
                line.dest_general_budget_id = line.dest_budget_line_id.general_budget_id
                line.dest_fund_source_id = line.dest_budget_line_id.fund_source_id
                line.dest_budget_group_id = line.dest_budget_line_id.budget_group_id

    @api.onchange("create_dest_line")
    def _onchange_create_dest_line(self):
        for line in self:
            if line.create_dest_line:
                line.dest_budget_line_id = False
                if line.source_budget_line_id and not line.dest_fund_source_id:
                    line.dest_fund_source_id = line.source_budget_line_id.fund_source_id

    @api.depends(
        "is_snapshot_frozen",
        "snapshot_source_before",
        "snapshot_source_avail_before",
        "snapshot_source_after",
        "snapshot_dest_before",
        "snapshot_dest_after",
        "source_budget_line_id",
        "source_budget_line_id.planned_amount",
        "source_budget_line_id.pr_available_amount",
        "dest_budget_line_id",
        "dest_budget_line_id.planned_amount",
        "transfer_amount",
    )
    def _compute_preview_amounts(self):
        for line in self:
            if line.is_snapshot_frozen:
                line.source_planned_before = line.snapshot_source_before
                line.source_available_before = line.snapshot_source_avail_before
                line.source_planned_after = line.snapshot_source_after
                line.dest_planned_before = line.snapshot_dest_before
                line.dest_planned_after = line.snapshot_dest_after
                continue
            amt = line.transfer_amount or 0.0
            src_planned = line.source_budget_line_id.planned_amount if line.source_budget_line_id else 0.0
            src_avail = line.source_budget_line_id.pr_available_amount if line.source_budget_line_id else 0.0
            dst_planned = line.dest_budget_line_id.planned_amount if line.dest_budget_line_id else 0.0
            line.source_planned_before = src_planned
            line.source_available_before = src_avail
            line.source_planned_after = src_planned - amt
            line.dest_planned_before = dst_planned
            line.dest_planned_after = dst_planned + amt

    @api.model_create_multi
    def create(self, vals_list):
        BudgetLine = self.env["budget.lines"]
        for vals in vals_list:
            if vals.get("dest_budget_line_id") and not vals.get("create_dest_line"):
                dst = BudgetLine.browse(vals["dest_budget_line_id"])
                vals.setdefault("dest_analytic_account_id", dst.analytic_account_id.id)
                vals.setdefault("dest_general_budget_id", dst.general_budget_id.id)
                vals.setdefault("dest_fund_source_id", dst.fund_source_id.id)
                if dst.budget_group_id:
                    vals.setdefault("dest_budget_group_id", dst.budget_group_id.id)
        return super().create(vals_list)


class VpkBudgetAdjustmentHistory(models.Model):
    _name = "vpk.budget.adjustment.history"
    _description = "ประวัติการเปลี่ยนแปลงยอดงบประมาณ (Budget Adjustment History)"
    _order = "change_date desc, id desc"

    change_date = fields.Datetime(
        string="วันเวลาเปลี่ยนแปลง",
        required=True,
        default=fields.Datetime.now,
        index=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="องค์กร",
        required=True,
        default=lambda self: self.env.company,
        readonly=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="company_id.currency_id",
        readonly=True,
    )
    fiscal_year = fields.Char(
        string="ปีงบประมาณ (พ.ศ.)",
        index=True,
        readonly=True,
    )
    budget_id = fields.Many2one(
        comodel_name="budget.budget",
        string="แผนงบประมาณประจำปี",
        required=True,
        index=True,
        readonly=True,
    )
    budget_line_id = fields.Many2one(
        comodel_name="budget.lines",
        string="รายการงบประมาณ",
        required=True,
        index=True,
        ondelete="cascade",
        readonly=True,
    )
    analytic_account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="หน่วยงาน / ศูนย์ต้นทุน",
        index=True,
        readonly=True,
    )
    general_budget_id = fields.Many2one(
        comodel_name="account.budget.post",
        string="หมวดงบประมาณ",
        index=True,
        readonly=True,
    )
    fund_source_id = fields.Many2one(
        comodel_name="vpk.budget.fund.source",
        string="แหล่งเงิน",
        index=True,
        readonly=True,
    )
    budget_group_id = fields.Many2one(
        comodel_name="vpk.budget.group",
        string="กลุ่มงบประมาณ",
        readonly=True,
    )
    change_type = fields.Selection(
        selection=[
            ("transfer_out", "โอนออก (ลดงบ)"),
            ("transfer_in", "โอนเข้า (เพิ่มงบ)"),
            ("reverse_out", "กลับรายการโอน (ลดงบปลายทาง)"),
            ("reverse_in", "กลับรายการโอน (คืนงบต้นทาง)"),
            ("manual_adjust", "ปรับปรุงยอดแผนงบโดยตรง"),
        ],
        string="ประเภทการเปลี่ยนแปลง",
        required=True,
        index=True,
        readonly=True,
    )
    transfer_id = fields.Many2one(
        comodel_name="vpk.budget.transfer",
        string="เลขที่ใบโอนงบ",
        index=True,
        ondelete="set null",
        readonly=True,
    )
    transfer_line_id = fields.Many2one(
        comodel_name="vpk.budget.transfer.line",
        string="บรรทัดใบโอน",
        ondelete="set null",
        readonly=True,
    )
    counterpart_budget_line_id = fields.Many2one(
        comodel_name="budget.lines",
        string="รายการงบคู่โอน",
        ondelete="set null",
        readonly=True,
    )
    counterpart_analytic_account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="หน่วยงานคู่โอน",
        readonly=True,
    )
    counterpart_general_budget_id = fields.Many2one(
        comodel_name="account.budget.post",
        string="หมวดงบคู่โอน",
        readonly=True,
    )
    amount_before = fields.Monetary(
        string="ยอดงบเดิม",
        currency_field="currency_id",
        readonly=True,
    )
    delta_amount = fields.Monetary(
        string="ยอดเปลี่ยนแปลง (+/-)",
        currency_field="currency_id",
        readonly=True,
    )
    amount_after = fields.Monetary(
        string="ยอดงบใหม่",
        currency_field="currency_id",
        readonly=True,
    )
    available_before = fields.Monetary(
        string="คงเหลือเดิม",
        currency_field="currency_id",
        readonly=True,
    )
    available_after = fields.Monetary(
        string="คงเหลือใหม่",
        currency_field="currency_id",
        readonly=True,
    )
    requested_by_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ขอปรับปรุง",
        readonly=True,
    )
    approved_by_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้อนุมัติ",
        readonly=True,
    )
    executed_by_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ดำเนินการ",
        readonly=True,
    )
    approval_doc_no = fields.Char(
        string="เลขที่เอกสารอ้างอิง",
        readonly=True,
    )
    reason = fields.Text(
        string="เหตุผล / รายละเอียด",
        readonly=True,
    )

    def unlink(self):
        if not self.env.context.get("allow_history_cleanup") and not self.env.su:
            raise UserError(
                _("ไม่อนุญาตให้ลบประวัติการเปลี่ยนแปลงยอดงบประมาณ (Immutable Audit Log)")
            )
        return super().unlink()


class TierDefinitionBudgetTransfer(models.Model):
    _inherit = "tier.definition"

    @api.model
    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        if "vpk.budget.transfer" not in res:
            res.append("vpk.budget.transfer")
        return res
