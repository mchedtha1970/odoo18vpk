# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    budget_analytic_account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="หน่วยงานงบประมาณ",
        copy=False,
        tracking=True,
    )
    budget_fund_source_id = fields.Many2one(
        comodel_name="vpk.budget.fund.source",
        string="แหล่งเงิน",
        copy=False,
        tracking=True,
    )
    budget_carryover_id = fields.Many2one(
        comodel_name="vpk.budget.carryover",
        string="เงินกันไว้เบิกเหลื่อมปี",
        copy=False,
        tracking=True,
        domain="[('state', '=', 'active'), ('company_id', '=', company_id)]",
        help="เลือกกรณีตั้งหนี้/เบิกจ่ายตัดจากวงเงินกันไว้เบิกเหลื่อมปี",
    )

    def _vpk_budget_touch_purchase_lines(self):
        """Recompute PO open commitment after vendor bill post/cancel.

        ตั้งเจ้าหนี้ → qty_invoiced เพิ่ม → งบผูกพัน PO ลด และใช้จริงมาจาก analytic.
        """
        PurchaseLine = self.env["purchase.order.line"]
        po_lines = PurchaseLine.browse()
        for move in self:
            if move.move_type not in ("in_invoice", "in_refund"):
                continue
            for line in move.line_ids:
                if line.purchase_line_id:
                    po_lines |= line.purchase_line_id
        if po_lines:
            po_lines._compute_budget_open_committed_amount()
            po_lines.mapped("order_id")._compute_budget_committed_amount()

    def _vpk_sync_budget_from_po(self):
        """Pull budget header fields from the linked PO's PR."""
        for move in self:
            if move.move_type not in ("in_invoice", "in_refund"):
                continue
            po_lines = move.line_ids.mapped("purchase_line_id")
            if not po_lines:
                continue
            vals = {}
            if not move.budget_carryover_id:
                po_ids = po_lines.mapped("order_id").ids
                active_co = self.env["vpk.budget.carryover"].search(
                    [
                        ("purchase_order_id", "in", po_ids),
                        ("state", "=", "active"),
                        ("company_id", "=", move.company_id.id),
                    ],
                    limit=1,
                )
                if active_co:
                    vals["budget_carryover_id"] = active_co.id
                    if not move.budget_analytic_account_id and active_co.analytic_account_id:
                        vals["budget_analytic_account_id"] = active_co.analytic_account_id.id
                    if not move.budget_fund_source_id and active_co.fund_source_id:
                        vals["budget_fund_source_id"] = active_co.fund_source_id.id
            pr_lines = po_lines.mapped("purchase_request_lines")
            if pr_lines:
                pr = pr_lines[:1].request_id
                if pr.budget_analytic_account_id and not move.budget_analytic_account_id and "budget_analytic_account_id" not in vals:
                    vals["budget_analytic_account_id"] = pr.budget_analytic_account_id.id
                if pr.budget_fund_source_id and not move.budget_fund_source_id and "budget_fund_source_id" not in vals:
                    vals["budget_fund_source_id"] = pr.budget_fund_source_id.id
            if vals:
                move.write(vals)

    def _vpk_check_carryover_budget(self):
        """Hard Block when posting a vendor bill linked to a carry-over budget."""
        for move in self:
            if move.move_type != "in_invoice" or not move.budget_carryover_id:
                continue
            co = move.budget_carryover_id
            if co.state != "active":
                raise UserError(
                    _(
                        "ไม่สามารถยืนยันใบแจ้งหนี้ได้: เอกสารกันเงินเหลื่อมปี %s อยู่ในสถานะ '%s' "
                        "(ต้องอยู่ในสถานะ 'อนุมัติ / กำลังใช้งาน')"
                    )
                    % (co.name, dict(co._fields["state"].selection).get(co.state, co.state))
                )
            bill_date = move.invoice_date or move.date or fields.Date.context_today(move)
            if co.current_expiry_date and bill_date > co.current_expiry_date:
                raise UserError(
                    _(
                        "ไม่สามารถยืนยันใบแจ้งหนี้ได้: วันที่เอกสาร (%s) เกินวันครบกำหนดเบิกจ่ายเงินกันเหลื่อมปี %s (%s)\n"
                        "กรุณายื่นคำขอและอนุมัติ 'ขยายเวลาการกันเงิน' ก่อนดำเนินการต่อ"
                    )
                    % (bill_date, co.name, co.current_expiry_date)
                )
            bill_amt = move.amount_total
            if move.currency_id and co.currency_id and move.currency_id != co.currency_id:
                bill_amt = move.currency_id._convert(
                    bill_amt, co.currency_id, co.company_id, bill_date
                )
            # Re-check remaining excluding this move (currently draft)
            if bill_amt > (co.remaining_amount + 0.01):
                raise UserError(
                    _(
                        "งบเงินกันไว้เบิกเหลื่อมปีไม่เพียงพอ (%s)\n"
                        "- วงเงินกันเหลื่อมปีทั้งหมด: %s บาท\n"
                        "- เบิกจ่ายไปแล้ว: %s บาท\n"
                        "- คงเหลือเบิกได้: %s บาท\n"
                        "- ยอดใบแจ้งหนี้ครั้งนี้: %s บาท"
                    )
                    % (
                        co.name,
                        f"{co.carryover_amount:,.2f}",
                        f"{co.disbursed_amount:,.2f}",
                        f"{co.remaining_amount:,.2f}",
                        f"{bill_amt:,.2f}",
                    )
                )

    def _vpk_touch_carryovers(self):
        carryovers = self.mapped("budget_carryover_id")
        if carryovers:
            carryovers._compute_disbursement()
            carryovers._sync_state_after_disbursement()

    def action_post(self):
        self._vpk_sync_budget_from_po()
        self._vpk_check_carryover_budget()
        self.line_ids._vpk_apply_budget_analytic()
        res = super().action_post()
        self._vpk_budget_touch_purchase_lines()
        self._vpk_touch_carryovers()
        return res

    def button_draft(self):
        res = super().button_draft()
        self._vpk_budget_touch_purchase_lines()
        self._vpk_touch_carryovers()
        return res

    def button_cancel(self):
        res = super().button_cancel()
        self._vpk_budget_touch_purchase_lines()
        self._vpk_touch_carryovers()
        return res


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    budget_post_id = fields.Many2one(
        comodel_name="account.budget.post",
        string="หมวดงบประมาณ",
        copy=False,
        index=True,
    )
    budget_line_id = fields.Many2one(
        comodel_name="budget.lines",
        string="รายการงบประมาณ",
        copy=False,
        index=True,
    )

    def _vpk_apply_budget_analytic(self):
        """ยอดใช้จริงของบรรทัดงบนับจาก analytic line ของหน่วยงาน จึงต้องมี analytic เสมอ"""
        for line in self:
            if line.analytic_distribution or line.display_type != "product":
                continue
            budget_line = line.budget_line_id or line.purchase_line_id.budget_line_id
            analytic = budget_line.analytic_account_id
            if not analytic:
                continue
            vals = {"analytic_distribution": {str(analytic.id): 100}}
            if not line.budget_line_id:
                vals["budget_line_id"] = budget_line.id
            line.write(vals)

    @api.onchange("budget_post_id")
    def _onchange_budget_post_id_set_account(self):
        for line in self:
            if not line.budget_post_id:
                continue
            accounts = line.budget_post_id.account_ids
            if accounts and line.account_id not in accounts:
                line.account_id = accounts[:1]
