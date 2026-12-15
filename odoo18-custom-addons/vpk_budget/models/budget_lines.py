import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class BudgetLines(models.Model):
    _inherit = "budget.lines"

    budget_id = fields.Many2one(string="Budget")
    analytic_account_id = fields.Many2one(string="Analytic Account")
    planned_amount = fields.Float(string="Planned Amount")
    practical_amount = fields.Float(
        compute="_compute_practical_amount",
        string="Practical Amount",
        digits=0,
    )
    theoretical_amount = fields.Float(
        compute="_compute_theoretical_amount",
        string="Theoretical Amount",
        digits=0,
    )
    percentage = fields.Float(
        compute="_compute_percentage",
        string="Achievement",
    )
    request_id = fields.Many2one(
        comodel_name="departmental.budget.request",
        string="Budget Request",
        index=True,
        readonly=True,
    )
    request_line_id = fields.Many2one(
        comodel_name="departmental.budget.request.line",
        string="Budget Request Line",
        index=True,
        readonly=True,
    )
    plan_type = fields.Selection(
        selection=[
            ("in_plan", "ในแผน"),
            ("off_plan", "นอกแผน"),
        ],
        string="ประเภทการตั้งงบประมาณ",
        default="in_plan",
        index=True,
    )
    budget_nature = fields.Selection(
        selection=[
            ("annual", "งบประจำปี"),
            ("multiyear", "งบผูกพันข้ามปี"),
            ("carryover", "เงินกันไว้เบิกเหลื่อมปี"),
        ],
        string="ลักษณะงบประมาณ",
        default="annual",
        index=True,
    )
    multiyear_line_id = fields.Many2one(
        comodel_name="vpk.budget.multiyear.line",
        string="งวดงบผูกพันข้ามปี",
        index=True,
        readonly=True,
        copy=False,
    )
    carryover_id = fields.Many2one(
        comodel_name="vpk.budget.carryover",
        string="เอกสารกันเงินเหลื่อมปี",
        index=True,
        readonly=True,
        copy=False,
    )
    carryover_expiry_date = fields.Date(
        related="carryover_id.current_expiry_date",
        string="วันครบกำหนดเงินกันเหลื่อมปี",
        readonly=True,
    )
    carryover_reserved_amount = fields.Float(
        string="งบที่กันไว้เบิกเหลื่อมปี",
        compute="_compute_pr_budget_amounts",
        digits=0,
        help="ยอดเงินที่กันไว้เบิกเหลื่อมปีจากรายการงบนี้ (ไม่ให้นำกลับมาใช้ซ้ำในปีเดิม)",
    )
    fund_source_id = fields.Many2one(
        comodel_name="vpk.budget.fund.source",
        string="Fund Source",
    )
    budget_group_id = fields.Many2one(
        comodel_name="vpk.budget.group",
        string="กลุ่มงบประมาณ",
        index=True,
    )
    material_sub_type_id = fields.Many2one(
        comodel_name="vpk.budget.material.sub.type",
        string="ประเภทวัสดุ",
        index=True,
    )
    requested_amount = fields.Float(string="Requested Amount", digits=0)
    pr_reserved_amount = fields.Float(
        string="งบ PR ที่จอง",
        compute="_compute_pr_budget_amounts",
        digits=0,
    )
    po_committed_amount = fields.Float(
        string="งบ PO ที่ผูกพัน",
        compute="_compute_pr_budget_amounts",
        digits=0,
        help="ยอดใบสั่งซื้อที่ยืนยันแล้วและยังไม่ได้ตั้งเจ้าหนี้",
    )
    pr_available_amount = fields.Float(
        string="งบคงเหลือหลังจอง/ผูกพัน",
        compute="_compute_pr_budget_amounts",
        digits=0,
    )
    adjustment_history_ids = fields.One2many(
        comodel_name="vpk.budget.adjustment.history",
        inverse_name="budget_line_id",
        string="ประวัติการโอน/เปลี่ยนแปลงงบ",
        readonly=True,
    )
    adjustment_history_count = fields.Integer(
        string="จำนวนประวัติการปรับปรุงงบ",
        compute="_compute_adjustment_history_count",
    )

    def _compute_pr_budget_amounts(self):
        purchase_request_line = self.env["purchase.request.line"]
        purchase_order_line = self.env["purchase.order.line"]
        Carryover = self.env["vpk.budget.carryover"]
        for line in self:
            reserved = 0.0
            pr_lines = purchase_request_line.sudo().search(
                [
                    ("budget_line_id", "=", line.id),
                    ("request_id.budget_reservation_active", "=", True),
                    ("cancelled", "=", False),
                ]
            )
            for pr_line in pr_lines:
                reserved += pr_line._get_budget_effective_reserved_amount_company()

            committed = 0.0
            po_lines = purchase_order_line.sudo().search(
                [
                    ("budget_line_id", "=", line.id),
                    ("order_id.state", "in", ("purchase", "done")),
                    ("state", "in", ("purchase", "done")),
                ]
            )
            for po_line in po_lines:
                committed += po_line._get_budget_open_committed_amount_company()

            carryovers = Carryover.sudo().search(
                [
                    ("source_budget_line_id", "=", line.id),
                    ("state", "in", ("active", "closed")),
                ]
            )
            carryover_reserved = sum(carryovers.mapped("carryover_amount"))
            # Avoid double-counting carryovers whose PO open commitment is already in `committed`
            extra_carryover_deduction = 0.0
            for co in carryovers:
                if co.purchase_order_id and co.purchase_order_id.state in ("purchase", "done"):
                    po_open_on_line = sum(
                        po_line._get_budget_open_committed_amount_company()
                        for po_line in po_lines.filtered(lambda l: l.order_id == co.purchase_order_id)
                    )
                    extra_carryover_deduction += max(
                        (co.carryover_amount or 0.0) - po_open_on_line, 0.0
                    )
                else:
                    extra_carryover_deduction += co.carryover_amount or 0.0

            actual = (
                abs(line.practical_amount or 0.0)
                if line.practical_amount < 0
                else (line.practical_amount or 0.0)
            )
            line.pr_reserved_amount = reserved
            line.po_committed_amount = committed
            line.carryover_reserved_amount = carryover_reserved
            line.pr_available_amount = (
                (line.planned_amount or 0.0)
                - actual
                - reserved
                - committed
                - extra_carryover_deduction
            )

    @api.depends(
        "analytic_account_id",
        "general_budget_id",
        "general_budget_id.account_ids",
        "date_from",
        "date_to",
    )
    def _get_analytic_column(self, analytic_account):
        """Return the column name in account_analytic_line for this account's plan.

        A missing project plan or a plan column that was never created must not
        raise: purchase-request line onchange reads this while adding a line.
        """
        if not analytic_account or not analytic_account.plan_id:
            return "account_id"
        try:
            column = analytic_account.plan_id._column_name()
        except Exception:
            _logger.warning(
                "Cannot resolve analytic column for account %s plan %s",
                analytic_account.id,
                analytic_account.plan_id.id,
                exc_info=True,
            )
            return False
        if not column or not str(column).replace("_", "").isalnum():
            return False
        self.env.cr.execute(
            """
            SELECT 1
              FROM information_schema.columns
             WHERE table_name = 'account_analytic_line'
               AND column_name = %s
            """,
            (column,),
        )
        if not self.env.cr.fetchone():
            _logger.warning(
                "Analytic column %s is missing on account_analytic_line",
                column,
            )
            return False
        return column

    def _compute_practical_amount(self):
        for line in self:
            if not line.general_budget_id or not line.date_from or not line.date_to:
                line.practical_amount = 0.0
                continue
            date_to = self.env.context.get("wizard_date_to") or line.date_to
            date_from = self.env.context.get("wizard_date_from") or line.date_from
            rows = line._vpk_analytic_amount_rows(date_from, date_to)
            line.practical_amount = -sum(amount for _month, amount in rows)

    def _vpk_analytic_amount_rows(self, date_from, date_to, by_month=False):
        """Analytic amounts counted toward this budget line, optionally per month.

        Journal items tagged with a budget line only count toward that line, so
        two budget lines sharing department and budget post do not double count.
        """
        self.ensure_one()
        acc_ids = self.general_budget_id.account_ids.ids
        if not (self.analytic_account_id and acc_ids and date_from and date_to):
            return []
        col = self._get_analytic_column(self.analytic_account_id)
        if not col:
            return []
        month_expr = "date_trunc('month', aal.date)::date" if by_month else "NULL::date"
        query = """
            SELECT {month_expr} AS month, SUM(aal.amount)
            FROM account_analytic_line aal
            LEFT JOIN account_move_line aml ON aml.id = aal.move_line_id
            WHERE aal.{col} = %s
                AND aal.date BETWEEN %s AND %s
                AND aal.general_account_id = ANY(%s)
                AND (aml.budget_line_id IS NULL OR aml.budget_line_id = %s)
            GROUP BY 1
        """.format(col=col, month_expr=month_expr)
        try:
            with self.env.cr.savepoint():
                self.env.cr.execute(
                    query,
                    (self.analytic_account_id.id, date_from, date_to, acc_ids, self.id),
                )
                return [
                    (month, amount or 0.0) for month, amount in self.env.cr.fetchall()
                ]
        except Exception:
            _logger.exception(
                "Budget practical amount query failed for budget line %s", self.id
            )
            return []

    @api.depends("planned_amount", "date_from", "date_to", "paid_date", "practical_amount")
    def _compute_theoretical_amount(self):
        today = fields.Datetime.now()
        for line in self:
            if not line.date_from or not line.date_to:
                line.theoretical_amount = 0.0
                continue

            if self.env.context.get("wizard_date_from") and self.env.context.get(
                "wizard_date_to"
            ):
                date_from = fields.Datetime.from_string(
                    self.env.context.get("wizard_date_from")
                )
                date_to = fields.Datetime.from_string(
                    self.env.context.get("wizard_date_to")
                )
                if date_from < fields.Datetime.from_string(line.date_from):
                    date_from = fields.Datetime.from_string(line.date_from)
                elif date_from > fields.Datetime.from_string(line.date_to):
                    date_from = False

                if date_to > fields.Datetime.from_string(line.date_to):
                    date_to = fields.Datetime.from_string(line.date_to)
                elif date_to < fields.Datetime.from_string(line.date_from):
                    date_to = False

                theo_amt = 0.0
                if date_from and date_to:
                    line_timedelta = fields.Datetime.from_string(
                        line.date_to
                    ) - fields.Datetime.from_string(line.date_from)
                    elapsed_timedelta = date_to - date_from
                    if elapsed_timedelta.days > 0 and line_timedelta.total_seconds():
                        theo_amt = (
                            elapsed_timedelta.total_seconds()
                            / line_timedelta.total_seconds()
                        ) * line.planned_amount
            elif line.paid_date:
                if fields.Datetime.from_string(line.date_to) <= fields.Datetime.from_string(
                    line.paid_date
                ):
                    theo_amt = 0.0
                else:
                    theo_amt = line.planned_amount
            else:
                line_timedelta = fields.Datetime.from_string(
                    line.date_to
                ) - fields.Datetime.from_string(line.date_from)
                elapsed_timedelta = fields.Datetime.from_string(today) - (
                    fields.Datetime.from_string(line.date_from)
                )
                if elapsed_timedelta.days < 0:
                    theo_amt = 0.0
                elif (
                    line_timedelta.days > 0
                    and fields.Datetime.from_string(today)
                    < fields.Datetime.from_string(line.date_to)
                ):
                    total_days = (line.date_to - line.date_from).days + 1
                    days_over = (fields.Date.today() - line.date_from).days + 1
                    theo_amt = line.planned_amount / total_days * days_over
                else:
                    theo_amt = line.planned_amount
            line.theoretical_amount = theo_amt

    @api.depends("practical_amount", "theoretical_amount")
    def _compute_percentage(self):
        for line in self:
            if line.theoretical_amount:
                line.percentage = (
                    float((line.practical_amount or 0.0) / line.theoretical_amount) * 100
                )
            else:
                line.percentage = 0.0

    @api.depends("adjustment_history_ids")
    def _compute_adjustment_history_count(self):
        for line in self:
            line.adjustment_history_count = len(line.adjustment_history_ids)

    def action_view_adjustment_history(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "ประวัติการเปลี่ยนแปลงยอดงบประมาณ",
            "res_model": "vpk.budget.adjustment.history",
            "view_mode": "list,form,pivot",
            "domain": [("budget_line_id", "=", self.id)],
        }

    def write(self, vals):
        """Auto-record manual_adjust audit rows whenever planned_amount is edited directly."""
        if (
            "planned_amount" in vals
            and not self.env.context.get("skip_budget_history_log")
            and "vpk.budget.adjustment.history" in self.env
        ):
            before_map = {}
            for line in self:
                before_map[line.id] = (
                    float(line.planned_amount or 0.0),
                    float(line.pr_available_amount or 0.0),
                )
            res = super().write(vals)
            History = self.env["vpk.budget.adjustment.history"].sudo()
            now = fields.Datetime.now()
            uid = self.env.user.id
            history_vals = []
            for line in self:
                before_amt, before_avail = before_map.get(line.id, (0.0, 0.0))
                after_amt = float(line.planned_amount or 0.0)
                delta = after_amt - before_amt
                if abs(delta) < 0.005:
                    continue
                fy = (
                    str(line.budget_id.date_to.year + 543)
                    if line.budget_id and line.budget_id.date_to
                    else str(fields.Date.context_today(line).year + 543)
                )
                history_vals.append(
                    {
                        "change_date": now,
                        "fiscal_year": fy,
                        "budget_id": line.budget_id.id,
                        "budget_line_id": line.id,
                        "analytic_account_id": line.analytic_account_id.id if line.analytic_account_id else False,
                        "general_budget_id": line.general_budget_id.id if line.general_budget_id else False,
                        "fund_source_id": line.fund_source_id.id if line.fund_source_id else False,
                        "budget_group_id": line.budget_group_id.id if line.budget_group_id else False,
                        "change_type": "manual_adjust",
                        "amount_before": before_amt,
                        "delta_amount": delta,
                        "amount_after": after_amt,
                        "available_before": before_avail,
                        "available_after": before_avail + delta,
                        "requested_by_id": uid,
                        "approved_by_id": uid,
                        "executed_by_id": uid,
                        "reason": "ปรับปรุงยอด Planned Amount บนรายการงบประมาณโดยตรง",
                    }
                )
            if history_vals:
                History.create(history_vals)
            return res
        return super().write(vals)
