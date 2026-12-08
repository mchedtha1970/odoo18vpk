# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class PurchaseContract(models.Model):
    """ทะเบียนสัญญาหลัก (Master Contract Record)."""

    _name = "purchase.contract"
    _description = "Master Purchase Contract"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="รหัสสัญญา",
        required=True,
        copy=False,
        default=lambda self: _("New"),
        tracking=True,
        index=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="คู่ค้า",
        tracking=True,
        domain="[('supplier_rank', '>', 0)]",
        context={"res_partner_search_mode": "supplier"},
    )
    contract_type_id = fields.Many2one(
        comodel_name="purchase.contract.type",
        string="ประเภทสัญญา",
        tracking=True,
        index=True,
        help="ประเภทสัญญาที่เลือกจากตาราง master",
    )
    contract_category_id = fields.Many2one(
        comodel_name="purchase.contract.category",
        related="contract_type_id.category_id",
        string="หมวดสัญญา",
        store=True,
        readonly=True,
    )
    quantity_policy = fields.Selection(
        selection=[
            ("fixed", "กำหนดจำนวน"),
            ("unlimited", "จะซื้อจะขายไม่จำกัดจำนวน"),
        ],
        string="ลักษณะปริมาณ",
        default="fixed",
        required=True,
        tracking=True,
        help="ไม่จำกัดจำนวน: รายการในสัญญาเป็นราคาต่อหน่วยที่ตกลงไว้ "
        "หน่วยงานเปิดใบขอซื้อ ดึงราคานี้ แล้วใส่จำนวนที่ต้องการซื้อ",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="บริษัท",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="สกุลเงิน",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    payment_type = fields.Selection(
        selection=[
            ("once", "จ่ายครั้งเดียว"),
            ("installment", "จ่ายตามงวดเงินที่กำหนด"),
            ("invoice", "จ่ายตามใบแจ้งหนี้ (สร้างงวดเมื่อตรวจรับ)"),
        ],
        string="ประเภทการจ่ายเงิน",
        default="installment",
        required=True,
        tracking=True,
    )
    has_advance_payment = fields.Selection(
        selection=[
            ("advance", "จ่ายเงินล่วงหน้า"),
            ("no_advance", "ไม่จ่ายเงินล่วงหน้า"),
        ],
        string="การชำระเงินให้แก่คู่ค้ามีการจ่ายเงินล่วงหน้าหรือไม่",
        default="no_advance",
        required=True,
        tracking=True,
    )
    amount_total = fields.Monetary(
        string="มูลค่ารวมสัญญา",
        currency_field="currency_id",
        tracking=True,
        default=0.0,
        help="วงเงินสัญญารวมที่ใช้ตรวจยอดคงเหลือ สัญญาไม่จำกัดจำนวนไม่ใช้ยอดนี้เป็นเพดาน",
    )
    date_start = fields.Date(
        string="วันเริ่มสัญญา",
        default=fields.Date.context_today,
        tracking=True,
    )
    delivery_due_date = fields.Date(
        string="ส่งมอบของภายในวันที่",
        tracking=True,
        help="วันที่ครบกำหนดส่งมอบของ คำนวณจากวันเริ่มสัญญาและจำนวนวันได้ และแก้ไขได้",
    )
    delivery_term_days = fields.Integer(
        string="ส่งมอบของภายใน (จำนวนวัน)",
        tracking=True,
        help="จำนวนวันนับจากวันเริ่มสัญญาถึงวันส่งมอบของ คำนวณอัตโนมัติและแก้ไขได้",
    )
    date_end = fields.Date(string="วันสิ้นสุดสัญญา", tracking=True)
    # Warranty / defect guarantee period
    warranty_period_years = fields.Integer(
        string="ระยะเวลาการรับประกัน (ปี)",
        default=0,
        tracking=True,
        help="จำนวนปีของระยะเวลาการรับประกันความชำรุดบกพร่องหรือการชดใช้",
    )
    warranty_period_months = fields.Integer(
        string="ระยะเวลาการรับประกัน (เดือน)",
        default=0,
        tracking=True,
        help="จำนวนเดือนของระยะเวลาการรับประกันความชำรุดบกพร่องหรือการชดใช้",
    )
    warranty_period_days = fields.Integer(
        string="ระยะเวลาการรับประกัน (วัน)",
        default=0,
        tracking=True,
        help="จำนวนวันของระยะเวลาการรับประกันความชำรุดบกพร่องหรือการชดใช้",
    )
    warranty_fix_days = fields.Integer(
        string="ระยะเวลาให้แก้ไข/ซ่อมแซมให้เสร็จ (วัน)",
        default=15,
        tracking=True,
        help="จำนวนวันให้อีกฝ่ายแก้ไขหรือซ่อมแซมหลังได้รับแจ้ง",
    )
    description = fields.Text(string="เงื่อนไขข้อตกลง")
    payment_term_note = fields.Text(
        string="เงื่อนไขแบ่งงวดจ่ายเงิน",
        help="สรุปเงื่อนไขการแบ่งงวดจ่ายเงินตามสัญญา",
    )
    contract_attachment_ids = fields.Many2many(
        comodel_name="ir.attachment",
        relation="purchase_contract_ir_attachment_rel",
        column1="contract_id",
        column2="attachment_id",
        string="เอกสารสัญญา",
        copy=False,
        help="แนบสัญญาที่ลงนามแล้ว TOR หลักประกัน และเอกสารประกอบสัญญา",
    )
    contract_attachment_count = fields.Integer(
        string="จำนวนเอกสารสัญญา",
        compute="_compute_contract_attachment_count",
    )
    requisition_id = fields.Many2one(
        comodel_name="purchase.requisition",
        string="เอกสาร e-GP อ้างอิง",
        tracking=True,
        index=True,
        copy=False,
        domain="[('requisition_type', '=', 'egp_procurement')]",
    )
    egp_reference = fields.Char(
        string="เลขที่โครงการ (e-GP)",
        related="requisition_id.egp_reference",
        store=True,
        readonly=True,
    )
    egp_consideration_type = fields.Selection(
        related="requisition_id.egp_consideration_type",
        string="การพิจารณา",
        store=True,
        readonly=True,
        help="ดึงจากกระบวนการ e-GP ที่อ้างอิง",
    )
    egp_contract_control_no = fields.Char(
        string="เลขคุมสัญญาในระบบ e-GP",
        tracking=True,
        copy=False,
        help="เลขคุมสัญญาที่ออกจากระบบจัดซื้อจัดจ้างภาครัฐ (e-GP)",
    )
    contract_po_number = fields.Char(
        string="เลขที่สัญญา / ใบสั่งซื้อ",
        tracking=True,
        copy=False,
        help="เลขที่สัญญาของโรงพยาบาล หรือเลขที่ใบสั่งซื้อ",
    )
    state = fields.Selection(
        selection=[
            ("draft", "แบบร่าง"),
            ("confirmed", "มีผลบังคับใช้"),
            ("done", "ปิดสัญญา"),
            ("cancel", "ยกเลิก"),
        ],
        string="สถานะ",
        default="draft",
        required=True,
        tracking=True,
        copy=False,
    )
    installment_ids = fields.One2many(
        comodel_name="purchase.contract.installment",
        inverse_name="contract_id",
        string="งวดจ่ายเงิน",
        copy=True,
    )
    line_ids = fields.One2many(
        comodel_name="purchase.contract.line",
        inverse_name="contract_id",
        string="รายการสินค้าที่ตกลงซื้อขาย",
        copy=True,
    )
    purchase_request_ids = fields.One2many(
        comodel_name="purchase.request",
        inverse_name="contract_id",
        string="ใบขอซื้อ",
    )
    purchase_order_ids = fields.One2many(
        comodel_name="purchase.order",
        inverse_name="contract_id",
        string="ใบสั่งซื้อ",
    )
    vendor_bill_ids = fields.One2many(
        comodel_name="account.move",
        inverse_name="contract_id",
        string="ใบแจ้งหนี้",
    )
    amount_pr_reserved = fields.Monetary(
        string="ยอดจองจาก PR",
        compute="_compute_amounts",
        currency_field="currency_id",
        store=True,
    )
    amount_po_confirmed = fields.Monetary(
        string="ยอดตัดจาก PO",
        compute="_compute_amounts",
        currency_field="currency_id",
        store=True,
    )

    @api.depends("contract_attachment_ids")
    def _compute_contract_attachment_count(self):
        for contract in self:
            contract.contract_attachment_count = len(
                contract.contract_attachment_ids
            )

    def action_view_contract_attachments(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("เอกสารสัญญา - %s") % self.display_name,
            "res_model": "ir.attachment",
            "view_mode": "list,form",
            "domain": [("id", "in", self.contract_attachment_ids.ids)],
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
            },
        }
    amount_consumed = fields.Monetary(
        string="ยอดใช้ไปแล้ว",
        compute="_compute_amounts",
        currency_field="currency_id",
        store=True,
    )
    amount_remaining = fields.Monetary(
        string="มูลค่าคงเหลือของสัญญา",
        compute="_compute_amounts",
        currency_field="currency_id",
        store=True,
    )
    source_request_id = fields.Many2one(
        comodel_name="purchase.request",
        string="PR e-bidding ต้นทาง",
        related="requisition_id.purchase_request_id",
        readonly=True,
        help="ใบขอซื้อที่เปิดกระบวนการ e-GP จนได้สัญญานี้",
    )
    all_request_ids = fields.Many2many(
        comodel_name="purchase.request",
        string="ใบขอซื้อที่เกี่ยวข้อง",
        compute="_compute_related_documents",
        help="PR e-bidding ต้นทาง และ PR ที่เปิดตามสัญญานี้",
    )
    picking_ids = fields.Many2many(
        comodel_name="stock.picking",
        string="ใบรับสินค้า",
        compute="_compute_related_documents",
    )
    picking_count = fields.Integer(compute="_compute_document_counts")
    purchase_request_count = fields.Integer(compute="_compute_document_counts")
    purchase_order_count = fields.Integer(compute="_compute_document_counts")
    vendor_bill_count = fields.Integer(compute="_compute_document_counts")

    _sql_constraints = [
        (
            "name_company_uniq",
            "unique(name, company_id)",
            "รหัสสัญญาต้องไม่ซ้ำในบริษัทเดียวกัน",
        ),
    ]

    @api.depends(
        "amount_total",
        "purchase_request_ids.state",
        "purchase_request_ids.estimated_cost",
        "purchase_request_ids.line_ids.cancelled",
        "purchase_request_ids.line_ids.estimated_cost",
        "purchase_request_ids.line_ids.purchase_lines",
        "purchase_request_ids.line_ids.purchase_lines.state",
        "purchase_request_ids.line_ids.purchase_lines.order_id.state",
        "purchase_request_ids.line_ids.purchase_lines.order_id.amount_untaxed",
        "purchase_order_ids.state",
        "purchase_order_ids.amount_untaxed",
    )
    def _compute_amounts(self):
        for contract in self:
            consumed = contract._get_consumed_amount()
            contract.amount_po_confirmed = contract._get_po_confirmed_amount()
            contract.amount_pr_reserved = max(
                0.0, consumed - contract.amount_po_confirmed
            )
            contract.amount_consumed = consumed
            contract.amount_remaining = (contract.amount_total or 0.0) - consumed

    @api.depends(
        "requisition_id.purchase_request_id",
        "purchase_request_ids",
        "purchase_order_ids.picking_ids",
    )
    def _compute_related_documents(self):
        for contract in self:
            sudo_contract = contract.sudo()
            contract.all_request_ids = (
                sudo_contract.requisition_id.purchase_request_id
                | sudo_contract.purchase_request_ids
            )
            contract.picking_ids = sudo_contract.purchase_order_ids.filtered(
                lambda order: order.state != "cancel"
            ).mapped("picking_ids")

    def _compute_document_counts(self):
        for contract in self:
            sudo_contract = contract.sudo()
            contract.purchase_request_count = len(
                sudo_contract.requisition_id.purchase_request_id
                | sudo_contract.purchase_request_ids
            )
            contract.picking_count = len(
                sudo_contract.purchase_order_ids.filtered(
                    lambda order: order.state != "cancel"
                ).mapped("picking_ids")
            )
            contract.purchase_order_count = len(
                sudo_contract.purchase_order_ids.filtered(
                    lambda order: order.state != "cancel"
                )
            )
            contract.vendor_bill_count = len(
                sudo_contract.vendor_bill_ids.filtered(
                    lambda move: move.move_type in ("in_invoice", "in_refund")
                    and move.state != "cancel"
                )
            )

    def _get_po_line_contract_amount(self, order):
        """มูลค่า PO ที่ใช้ตัดสัญญา — ใช้ยอดยังไม่รวมภาษีให้สอดคล้องกับ estimated_cost ของ PR."""
        return order.amount_untaxed

    def _get_po_confirmed_amount(self, exclude_orders=None):
        """มูลค่า PO ที่ยืนยันแล้ว (ตัดลดวงเงินสัญญา)."""
        self.ensure_one()
        exclude_ids = exclude_orders.ids if exclude_orders else []
        orders = self.purchase_order_ids.filtered(
            lambda order: order.state in ("purchase", "done")
            and order.id not in exclude_ids
        )
        return sum(self._get_po_line_contract_amount(order) for order in orders)

    def _get_pr_reserved_amount(self, exclude_requests=None):
        """ยอด PR ที่ยังจองวงเงินสัญญา (ยังไม่ถูกครอบด้วย PO ที่ยืนยันแล้ว)."""
        self.ensure_one()
        exclude_ids = exclude_requests.ids if exclude_requests else []
        amount = 0.0
        for request in self.purchase_request_ids.filtered(
            lambda pr: pr.state in ("to_approve", "approved", "in_progress")
            and pr.id not in exclude_ids
        ):
            pr_amount = request._get_contract_amount()
            covered = request._get_contract_covered_by_po_amount()
            amount += max(0.0, pr_amount - covered)
        return amount

    def _get_consumed_amount(self, exclude_requests=None, exclude_orders=None):
        """
        มูลค่าที่ใช้ไปแล้ว = มูลค่า PO ที่ยืนยัน + ยอด PR ที่จองค้างอยู่
        (ไม่นับซ้ำเมื่อ PR ถูกแปลงเป็น PO แล้ว)
        """
        self.ensure_one()
        return self._get_po_confirmed_amount(
            exclude_orders=exclude_orders
        ) + self._get_pr_reserved_amount(exclude_requests=exclude_requests)

    def get_remaining_amount(self, exclude_requests=None, exclude_orders=None):
        self.ensure_one()
        return (self.amount_total or 0.0) - self._get_consumed_amount(
            exclude_requests=exclude_requests,
            exclude_orders=exclude_orders,
        )

    def _format_amount(self, amount):
        self.ensure_one()
        return "{:,.2f}".format(amount or 0.0)

    def _check_amount_available(self, required_amount, exclude_requests=None, exclude_orders=None):
        """Hard Block ถ้ามูลค่างวดปัจจุบันเกินยอดคงเหลือสัญญา."""
        self.ensure_one()
        if self.state != "confirmed":
            raise UserError(
                _(
                    "สัญญา %(contract)s ยังไม่มีผลบังคับใช้ (สถานะ: %(state)s)"
                )
                % {
                    "contract": self.display_name,
                    "state": dict(self._fields["state"].selection).get(self.state),
                }
            )
        remaining = self.get_remaining_amount(
            exclude_requests=exclude_requests,
            exclude_orders=exclude_orders,
        )
        if required_amount - remaining > 1e-6:
            raise UserError(
                _(
                    "มูลค่าเอกสารเกินวงเงินคงเหลือของสัญญา (Hard Block)\n\n"
                    "สัญญา: %(contract)s\n"
                    "มูลค่ารวมสัญญา: %(total)s\n"
                    "ยอดคงเหลือ: %(remaining)s\n"
                    "มูลค่าเอกสารงวดนี้: %(required)s\n"
                    "ส่วนเกิน: %(over)s"
                )
                % {
                    "contract": self.display_name,
                    "total": self._format_amount(self.amount_total),
                    "remaining": self._format_amount(remaining),
                    "required": self._format_amount(required_amount),
                    "over": self._format_amount(required_amount - remaining),
                }
            )
        return remaining

    @api.onchange("delivery_due_date")
    def _onchange_delivery_due_date(self):
        if self.date_start and self.delivery_due_date:
            self.delivery_term_days = (
                self.delivery_due_date - self.date_start
            ).days

    @api.onchange("date_start", "delivery_term_days")
    def _onchange_delivery_term_days(self):
        if self.date_start and self.delivery_term_days not in (False, None):
            self.delivery_due_date = self.date_start + timedelta(
                days=self.delivery_term_days or 0
            )

    def _prepare_delivery_vals(self, vals):
        vals = dict(vals)
        start = vals.get("date_start") or fields.Date.context_today(self)
        start = fields.Date.to_date(start) if start else False
        due = vals.get("delivery_due_date")
        due = fields.Date.to_date(due) if due else False
        has_days = "delivery_term_days" in vals
        has_due = bool(due)
        if start and has_days and not has_due:
            vals["delivery_due_date"] = start + timedelta(
                days=vals.get("delivery_term_days") or 0
            )
        elif start and has_due and not has_days:
            vals["delivery_term_days"] = (due - start).days
        return vals

    def _realign_delivery(self, touched):
        self.ensure_one()
        if not self.date_start:
            return
        updates = {}
        if "delivery_term_days" in touched and "delivery_due_date" not in touched:
            due = self.date_start + timedelta(days=self.delivery_term_days or 0)
            if due != self.delivery_due_date:
                updates["delivery_due_date"] = due
        elif "delivery_due_date" in touched:
            days = (
                (self.delivery_due_date - self.date_start).days
                if self.delivery_due_date
                else 0
            )
            if days != self.delivery_term_days:
                updates["delivery_term_days"] = days
        elif "date_start" in touched:
            due = self.date_start + timedelta(days=self.delivery_term_days or 0)
            if due != self.delivery_due_date:
                updates["delivery_due_date"] = due
        if updates:
            super(PurchaseContract, self).write(updates)

    def _quantity_policy_from_type(self, contract_type_id):
        if not contract_type_id:
            return False
        contract_type = self.env["purchase.contract.type"].browse(contract_type_id)
        return contract_type.quantity_policy or False

    @api.onchange("contract_type_id")
    def _onchange_contract_type_id(self):
        if self.contract_type_id:
            self.quantity_policy = self.contract_type_id.quantity_policy

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            if vals.get("name", _("New")) in (_("New"), "New", False):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("purchase.contract") or _("New")
                )
            if not vals.get("contract_po_number"):
                vals["contract_po_number"] = vals.get("name")
            if vals.get("contract_type_id") and "quantity_policy" not in vals:
                policy = self._quantity_policy_from_type(vals["contract_type_id"])
                if policy:
                    vals["quantity_policy"] = policy
            prepared.append(self._prepare_delivery_vals(vals))
        records = super().create(prepared)
        records.filtered(
            lambda contract: contract.quantity_policy == "unlimited"
        )._release_source_bidding_budget()
        return records

    def write(self, vals):
        if vals.get("contract_type_id") and "quantity_policy" not in vals:
            policy = self._quantity_policy_from_type(vals["contract_type_id"])
            if policy:
                vals = dict(vals, quantity_policy=policy)
        delivery_keys = {"date_start", "delivery_due_date", "delivery_term_days"}
        touched = delivery_keys.intersection(vals)
        result = super().write(vals)
        if touched:
            for contract in self:
                contract._realign_delivery(touched)
        if {"quantity_policy", "contract_type_id", "requisition_id"} & set(vals):
            self.filtered(
                lambda contract: contract.quantity_policy == "unlimited"
            )._release_source_bidding_budget()
        return result

    def _source_bidding_requests(self):
        """ใบขอซื้อประกวดราคาที่นำไปสู่สัญญานี้ ไม่รวมใบที่เปิดมาสั่งของตามสัญญา."""
        requests = self.env["purchase.request"]
        for contract in self:
            requisition = contract.requisition_id
            if not requisition:
                continue
            if requisition.purchase_request_id:
                requests |= requisition.purchase_request_id
            requests |= requisition.line_ids.mapped(
                "purchase_request_lines.request_id"
            )
        return requests.filtered(
            lambda request: request.contract_id.quantity_policy != "unlimited"
        )

    def _release_source_bidding_budget(self):
        contracts = self.filtered(lambda contract: contract.quantity_policy == "unlimited")
        contracts._source_bidding_requests().sudo().filtered(
            lambda request: not request.budget_force_reserve
        )._mark_price_agreement_only()

    @api.constrains("amount_total")
    def _check_amount_total(self):
        for contract in self:
            if contract.amount_total < 0:
                raise ValidationError(_("มูลค่ารวมสัญญาต้องไม่ติดลบ"))

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for contract in self:
            if (
                contract.date_start
                and contract.date_end
                and contract.date_end < contract.date_start
            ):
                raise ValidationError(_("วันสิ้นสุดสัญญาต้องไม่ก่อนวันเริ่มสัญญา"))

    @api.constrains("date_start", "delivery_due_date")
    def _check_delivery_due_date(self):
        for contract in self:
            if (
                contract.date_start
                and contract.delivery_due_date
                and contract.delivery_due_date < contract.date_start
            ):
                raise ValidationError(_("วันส่งมอบของต้องไม่ก่อนวันเริ่มสัญญา"))

    def _ensure_open_for_calloff(self):
        """สัญญาจะซื้อจะขายไม่จำกัดจำนวนที่หน่วยงานดึงไปเปิดใบขอซื้อได้."""
        self.ensure_one()
        if self.quantity_policy != "unlimited":
            raise UserError(
                _("ดึงรายการราคาได้เฉพาะสัญญาจะซื้อจะขายไม่จำกัดจำนวน")
            )
        if self.state not in ("draft", "confirmed"):
            raise UserError(
                _("สัญญา %(contract)s ใช้เปิดใบขอซื้อไม่ได้ (สถานะไม่พร้อม)")
                % {"contract": self.display_name}
            )
        today = fields.Date.context_today(self)
        if self.date_start and self.date_start > today:
            raise UserError(
                _("สัญญา %(contract)s ยังไม่ถึงวันเริ่ม")
                % {"contract": self.display_name}
            )
        if self.date_end and self.date_end < today:
            raise UserError(
                _("สัญญา %(contract)s สิ้นสุดแล้ว")
                % {"contract": self.display_name}
            )
        if not self.line_ids:
            raise UserError(
                _("สัญญา %(contract)s ยังไม่มีรายการสินค้า")
                % {"contract": self.display_name}
            )
        missing_price = self.line_ids.filtered(lambda line: not line.price_unit)
        if missing_price:
            raise UserError(
                _("สัญญา %(contract)s ยังไม่มีราคาต่อหน่วยครบทุกรายการ")
                % {"contract": self.display_name}
            )

    @api.depends("name", "partner_id.name")
    def _compute_display_name(self):
        for contract in self:
            name = contract.name or ""
            if contract.partner_id:
                name = "%s — %s" % (name, contract.partner_id.name)
            contract.display_name = name

    def action_confirm(self):
        self.check_access("write")
        for contract in self:
            if not contract.partner_id:
                raise UserError(_("กรุณาระบุคู่ค้าก่อนยืนยันสัญญา"))
            if contract.quantity_policy == "unlimited":
                if not contract.line_ids:
                    raise UserError(
                        _("กรุณาใส่รายการสินค้าและราคาต่อหน่วยก่อนยืนยันสัญญาไม่จำกัดจำนวน")
                    )
                missing_price = contract.line_ids.filtered(
                    lambda line: not line.price_unit
                )
                if missing_price:
                    raise UserError(
                        _("กรุณาระบุราคาต่อหน่วยทุกรายการในสัญญาไม่จำกัดจำนวน")
                    )
            elif not contract.amount_total:
                raise UserError(_("กรุณาระบุมูลค่ารวมสัญญาก่อนยืนยัน"))
            planned = contract.installment_ids.filtered(lambda inst: not inst.auto_from_wa)
            if (
                contract.quantity_policy != "unlimited"
                and contract.payment_type != "invoice"
                and planned
            ):
                installment_total = sum(planned.mapped("amount"))
                if abs(installment_total - contract.amount_total) > 0.01:
                    raise UserError(
                        _(
                            "ผลรวมงวดจ่ายเงิน (%(installments)s) ไม่เท่ากับมูลค่ารวมสัญญา (%(total)s)"
                        )
                        % {
                            "installments": contract._format_amount(installment_total),
                            "total": contract._format_amount(contract.amount_total),
                        }
                    )
        self.write({"state": "confirmed"})

    def action_done(self):
        self.write({"state": "done"})

    def action_cancel(self):
        linked_active = self.filtered(
            lambda contract: contract.purchase_request_ids.filtered(
                lambda pr: pr.state not in ("rejected", "done")
            )
            or contract.purchase_order_ids.filtered(
                lambda po: po.state in ("purchase", "done")
            )
        )
        if linked_active:
            raise UserError(
                _(
                    "ไม่สามารถยกเลิกสัญญาที่มี PR/PO ที่ยังใช้งานอยู่: %s"
                )
                % ", ".join(linked_active.mapped("display_name"))
            )
        self.write({"state": "cancel"})

    def action_draft(self):
        self.write({"state": "draft"})

    def action_view_purchase_requests(self):
        self.ensure_one()
        return {
            "name": _("ใบขอซื้อของสัญญา"),
            "type": "ir.actions.act_window",
            "res_model": "purchase.request",
            "view_mode": "list,form",
            "domain": [("id", "in", self.sudo().all_request_ids.ids)],
            "context": {"default_contract_id": self.id},
        }

    def action_view_pickings(self):
        self.ensure_one()
        return {
            "name": _("ใบรับสินค้าของสัญญา"),
            "type": "ir.actions.act_window",
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "domain": [("id", "in", self.sudo().picking_ids.ids)],
        }

    def action_view_purchase_orders(self):
        self.ensure_one()
        return {
            "name": _("ใบสั่งซื้อของสัญญา"),
            "type": "ir.actions.act_window",
            "res_model": "purchase.order",
            "view_mode": "list,form",
            "domain": [("contract_id", "=", self.id)],
            "context": {"default_contract_id": self.id},
        }

    def action_view_vendor_bills(self):
        self.ensure_one()
        return {
            "name": _("ใบแจ้งหนี้ของสัญญา"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [
                ("contract_id", "=", self.id),
                ("move_type", "in", ("in_invoice", "in_refund")),
            ],
            "context": {
                "default_contract_id": self.id,
                "default_move_type": "in_invoice",
            },
        }

    def _egp_ensure_single_installment_for_once(self):
        """เมื่อจ่ายครั้งเดียว ให้มีงวดเดียวเต็มมูลค่าสัญญา (ถ้ายังไม่มีงวด)."""
        Installment = self.env["purchase.contract.installment"]
        for contract in self.filtered(lambda rec: rec.payment_type == "once"):
            if contract.installment_ids:
                continue
            amount = contract.amount_total or 0.0
            if amount <= 0:
                continue
            Installment.create(
                {
                    "contract_id": contract.id,
                    "name": _("งวดที่ 1"),
                    "sequence": 1,
                    "amount": amount,
                    "percent": 100.0,
                    "note": _("จ่ายครั้งเดียวตามสัญญา"),
                }
            )

    def action_open_generate_installments(self):
        """เปิด wizard สร้างรายการงวดงาน."""
        self.ensure_one()
        return {
            "name": _("สร้างรายการงวดงาน"),
            "type": "ir.actions.act_window",
            "res_model": "purchase.contract.generate.installments",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contract_id": self.id},
        }

    def action_open_tracking_report(self):
        """Contract Tracking Report — รวมเอกสารที่อ้างอิงสัญญานี้."""
        self.ensure_one()
        return {
            "name": _("ติดตามสัญญา: %s") % self.display_name,
            "type": "ir.actions.act_window",
            "res_model": "purchase.contract",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    @api.model
    def _get_view(self, view_id=None, view_type="form", **options):
        arch, view = super()._get_view(view_id=view_id, view_type=view_type, **options)
        if view_type == "form" and self.env[
            "purchase.request"
        ]._vpk_is_department_related_viewer():
            arch.set("edit", "false")
            arch.set("create", "false")
            arch.set("delete", "false")
        return arch, view


class PurchaseContractLine(models.Model):
    _name = "purchase.contract.line"
    _description = "รายการสินค้าที่ชนะในสัญญา"
    _order = "id"

    contract_id = fields.Many2one(
        comodel_name="purchase.contract",
        string="สัญญา",
        required=True,
        ondelete="cascade",
        index=True,
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="สินค้า",
        required=True,
    )
    name = fields.Text(string="คำอธิบายรายการ")
    product_qty = fields.Float(
        string="ปริมาณอ้างอิง",
        digits="Product Unit of Measure",
        default=1.0,
        help="สัญญาไม่จำกัดจำนวนใช้ปริมาณนี้เป็นปริมาณอ้างอิงจากประกวดราคา "
        "จำนวนที่จะซื้อแต่ละครั้งระบุในใบขอซื้อ",
    )
    product_uom_id = fields.Many2one(
        comodel_name="uom.uom",
        string="หน่วยวัด",
    )
    currency_id = fields.Many2one(
        related="contract_id.currency_id",
        store=True,
        readonly=True,
    )
    price_unit = fields.Monetary(
        string="ราคาต่อหน่วยที่เสนอ",
        currency_field="currency_id",
    )
    price_subtotal = fields.Monetary(
        string="ราคารวมที่เสนอ",
        currency_field="currency_id",
        compute="_compute_price_subtotal",
        store=True,
    )
    egp_bid_line_id = fields.Many2one(
        comodel_name="purchase.requisition.egp.bid.line",
        string="รายการเปรียบเทียบราคา",
        ondelete="set null",
        copy=False,
    )

    @api.depends("product_qty", "price_unit")
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = (line.product_qty or 0.0) * (line.price_unit or 0.0)


class PurchaseContractInstallment(models.Model):
    _name = "purchase.contract.installment"
    _description = "Contract Payment Installment"
    _order = "sequence, id"

    contract_id = fields.Many2one(
        comodel_name="purchase.contract",
        string="สัญญา",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string="ชื่องวด", required=True)
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="สินค้า/บริการ",
        domain="[('purchase_ok', '=', True)]",
        help="สินค้าหรือบริการที่เบิกในงวดนี้ — จะถูกดึงไปสร้างรายการ PR อัตโนมัติ",
    )
    amount = fields.Monetary(
        string="มูลค่างวด",
        required=True,
        currency_field="currency_id",
    )
    percent = fields.Float(
        string="% ของสัญญา",
        compute="_compute_percent",
        store=True,
        digits=(16, 2),
    )
    date_planned = fields.Date(string="กำหนดจ่าย/เบิก")
    note = fields.Char(string="หมายเหตุ")
    auto_from_wa = fields.Boolean(
        string="สร้างจากใบตรวจรับ",
        readonly=True,
        copy=False,
        help="งวดที่ระบบสร้างตอนสร้างใบตรวจรับ สำหรับสัญญาที่ไม่ได้กำหนดงวดไว้ล่วงหน้า",
    )
    currency_id = fields.Many2one(
        related="contract_id.currency_id",
        store=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        related="contract_id.company_id",
        store=True,
        readonly=True,
    )
    purchase_request_line_ids = fields.One2many(
        comodel_name="purchase.request.line",
        inverse_name="contract_installment_id",
        string="PR Lines",
    )
    is_used = fields.Boolean(
        string="ใช้แล้ว",
        compute="_compute_is_used",
        store=True,
        help="งวดนี้ถูกอ้างอิงใน PR แล้ว",
    )

    @api.depends(
        "purchase_request_line_ids",
        "purchase_request_line_ids.request_id.state",
        "purchase_request_line_ids.cancelled",
    )
    def _compute_is_used(self):
        for line in self:
            line.is_used = bool(
                line.purchase_request_line_ids.filtered(
                    lambda prl: prl.request_id.state not in ("rejected",)
                    and not prl.cancelled
                )
            )

    @api.depends("amount", "contract_id.amount_total")
    def _compute_percent(self):
        for line in self:
            total = line.contract_id.amount_total or 0.0
            line.percent = (line.amount / total * 100.0) if total else 0.0
