# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from dateutil.relativedelta import relativedelta

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_round


class WorkAcceptance(models.Model):
    _inherit = "work.acceptance"

    state = fields.Selection(
        selection_add=[
            ("draft", "ร่าง"),
            ("accept", "ยืนยันตรวจรับ"),
            ("cancel", "ยกเลิก"),
        ]
    )

    purchase_id = fields.Many2one(
        comodel_name="purchase.order",
        string="Purchase Order",
        readonly=False,
    )

    @api.model
    def _vpk_apply_thai_wa_state_labels(self):
        """ใส่ป้ายสถานะภาษาไทยให้ทุกภาษาที่ติดตั้งไว้"""
        labels = {
            "draft": "ร่าง",
            "accept": "ยืนยันตรวจรับ",
            "cancel": "ยกเลิก",
        }
        field = self.env["ir.model.fields"].sudo().search(
            [("model", "=", "work.acceptance"), ("name", "=", "state")],
            limit=1,
        )
        if not field:
            return
        selections = self.env["ir.model.fields.selection"].sudo().search(
            [("field_id", "=", field.id)]
        )
        langs = [code for code, _name in self.env["res.lang"].get_installed()]
        for selection in selections:
            label = labels.get(selection.value)
            if not label:
                continue
            for lang in langs:
                selection.with_context(lang=lang).write({"name": label})

    # --- Contract link ---
    contract_id = fields.Many2one(
        comodel_name="purchase.contract",
        string="สัญญาอ้างอิง",
        related="purchase_id.contract_id",
        store=True,
        readonly=True,
    )
    contract_installment_id = fields.Many2one(
        comodel_name="purchase.contract.installment",
        string="งวดงาน",
        tracking=True,
        domain="[('contract_id', '=', contract_id)]",
    )
    qc_id = fields.Many2one(
        comodel_name="vpk.stock.qc",
        string="ใบตรวจ QC",
        compute="_compute_qc_id",
        store=True,
        readonly=True,
        help="ใบตรวจคุณภาพสินค้าของใบรับเข้าคลังล่าสุดที่ผูกกับใบสั่งซื้อนี้",
    )

    # --- Related flow documents (e-GP → PR → PO → QC → สัญญา) ---
    related_request_count = fields.Integer(
        string="จำนวนใบขอซื้อ",
        compute="_compute_related_flow_documents",
    )
    related_requisition_count = fields.Integer(
        string="จำนวน e-GP",
        compute="_compute_related_flow_documents",
    )
    related_po_count = fields.Integer(
        string="จำนวนใบสั่งซื้อ",
        compute="_compute_related_flow_documents",
    )
    related_qc_count = fields.Integer(
        string="จำนวนใบตรวจ QC",
        compute="_compute_related_flow_documents",
    )
    qc_status = fields.Selection(
        selection=[
            ("none", "ยังไม่มี QC"),
            ("pending", "QC รอตรวจ"),
            ("failed", "QC ไม่ผ่าน"),
            ("passed", "QC ผ่าน"),
            ("not_required", "ไม่ต้อง QC"),
        ],
        string="สถานะ QC",
        compute="_compute_related_flow_documents",
    )
    related_contract_count = fields.Integer(
        string="จำนวนสัญญา",
        compute="_compute_related_flow_documents",
    )
    related_picking_count = fields.Integer(
        string="จำนวนใบรับสินค้า",
        compute="_compute_related_flow_documents",
    )

    # --- Committee / Inspector ---
    committee_ids = fields.One2many(
        comodel_name="work.acceptance.committee",
        inverse_name="wa_id",
        string="คณะกรรมการตรวจรับ",
        copy=True,
    )
    committee_source = fields.Char(
        string="ที่มาของคณะกรรมการ",
        compute="_compute_committee_source",
    )
    inspector_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ควบคุมงาน/ผู้ตรวจรับ",
        tracking=True,
    )

    # --- Acceptance detail ---
    acceptance_type = fields.Selection(
        selection=[
            ("full", "ตรวจรับครบถ้วน"),
            ("partial", "ตรวจรับบางส่วน"),
            ("reject", "ไม่ผ่านการตรวจรับ"),
        ],
        string="ผลการตรวจรับ",
        default="full",
        tracking=True,
    )
    acceptance_date = fields.Date(
        string="วันที่ตรวจรับ",
        default=fields.Date.context_today,
    )
    delivery_date = fields.Date(
        string="วันที่ส่งมอบงาน",
    )
    due_date_contract = fields.Date(
        string="วันครบกำหนดตามสัญญา",
    )
    is_late = fields.Boolean(
        string="ส่งงานล่าช้า",
        compute="_compute_is_late",
        store=True,
    )
    late_days = fields.Integer(
        string="จำนวนวันล่าช้า",
        compute="_compute_is_late",
        store=True,
    )
    penalty_amount = fields.Monetary(
        string="ค่าปรับ",
        currency_field="currency_id",
    )
    acceptance_note = fields.Text(
        string="รายละเอียดการตรวจรับ",
    )
    warranty_end_date = fields.Date(
        string="วันสิ้นสุดประกัน",
    )

    # --- บันทึกผลตรวจรับ (ใช้ออกใบตรวจรับการจัดซื้อ/จัดจ้าง) ---
    inspection_correct = fields.Boolean(
        string="ถูกต้อง",
        compute="_compute_inspection_result",
        store=True,
        readonly=False,
        help="ผลการตรวจรับข้อ ๑ ค่าเริ่มต้นตามช่อง 'ผลการตรวจรับ' แก้เองได้",
    )
    inspection_completeness = fields.Selection(
        selection=[
            ("complete", "ครบถ้วนตามสัญญา"),
            ("incomplete", "ไม่ครบถ้วนตามสัญญา"),
        ],
        string="ความครบถ้วน",
        compute="_compute_inspection_result",
        store=True,
        readonly=False,
    )
    has_penalty = fields.Boolean(
        string="มีค่าปรับ",
        compute="_compute_has_penalty",
        store=True,
        readonly=False,
    )
    payment_amount = fields.Monetary(
        string="จำนวนเงินที่เบิกจ่าย",
        compute="_compute_payment_amount",
        store=True,
        readonly=False,
        currency_field="currency_id",
        help="ค่าเริ่มต้น = มูลค่ารวมรายการตรวจรับ หักค่าปรับ แก้เองได้",
    )

    # --- Computed amounts ---
    amount_total = fields.Monetary(
        string="มูลค่ารวม",
        compute="_compute_amount_total",
        store=True,
        currency_field="currency_id",
    )
    requester_user_ids = fields.Many2many(
        comodel_name="res.users",
        string="ผู้ขอซื้อ/ขอจ้าง",
        compute="_compute_requester_notification",
    )
    requester_email_to = fields.Char(
        string="อีเมลผู้ขอซื้อ/ขอจ้าง",
        compute="_compute_requester_notification",
    )
    requester_notification_status = fields.Selection(
        selection=[
            ("pending", "รอส่ง"),
            ("queued", "เข้าคิวส่งแล้ว"),
            ("no_email", "ไม่พบอีเมลผู้ขอ"),
            ("error", "ส่งไม่สำเร็จ"),
        ],
        string="สถานะแจ้งผู้ขอ",
        default="pending",
        readonly=True,
        copy=False,
        tracking=True,
    )
    requester_notified_at = fields.Datetime(
        string="วันที่แจ้งผู้ขอ",
        readonly=True,
        copy=False,
    )
    requester_notification_error = fields.Text(
        string="ข้อผิดพลาดการแจ้งเตือน",
        readonly=True,
        copy=False,
    )
    requester_notification_mail_ids = fields.Many2many(
        comodel_name="mail.mail",
        relation="work_acceptance_requester_mail_rel",
        column1="work_acceptance_id",
        column2="mail_id",
        string="อีเมลแจ้งผู้ขอ",
        readonly=True,
        copy=False,
    )

    @api.depends("purchase_id", "purchase_id.contract_id", "committee_ids")
    def _compute_committee_source(self):
        for rec in self:
            labels = (
                rec.purchase_id._vpk_wa_committee_source_labels()
                if rec.purchase_id
                else []
            )
            rec.committee_source = " · ".join(labels)

    def action_load_committee(self):
        """ดึงคณะกรรมการตรวจรับจากใบขอซื้อ และการแต่งตั้งใน e-GP."""
        for rec in self:
            if rec.state != "draft":
                continue
            if not rec.purchase_id:
                raise UserError(_("เลือกใบสั่งซื้อก่อน จึงจะดึงรายชื่อคณะกรรมการได้"))
            commands = rec.purchase_id._get_wa_committee_from_pr()
            rec.committee_ids = [Command.clear(), *commands]
            if not commands:
                rec.message_post(
                    body=_("ไม่พบคณะกรรมการตรวจรับในใบขอซื้อหรือการแต่งตั้ง e-GP ของใบสั่งซื้อนี้")
                )
        return True

    @api.depends(
        "purchase_id",
        "purchase_id.picking_ids",
        "purchase_id.picking_ids.state",
        "purchase_id.picking_ids.date_done",
        "purchase_id.picking_ids.qc_ids",
    )
    def _compute_qc_id(self):
        for rec in self:
            if not rec.purchase_id:
                rec.qc_id = False
                continue
            rec.qc_id = (
                rec.purchase_id._vpk_latest_receipt_qc()
                or rec._vpk_related_qcs()[:1]
            )

    def _vpk_related_qcs(self):
        self.ensure_one()
        if not self.purchase_id:
            return self.env["vpk.stock.qc"]
        return self.purchase_id.sudo().qc_ids.filtered(
            lambda qc: qc.picking_id.state != "cancel"
        )

    def _vpk_qc_required(self):
        self.ensure_one()
        return bool(
            self.purchase_id.picking_ids.filtered(
                lambda picking: picking.picking_type_code == "incoming"
                and picking.state != "cancel"
            )
        )

    def _vpk_qc_status(self, qcs):
        if not qcs:
            if self and len(self) == 1 and self.purchase_id and not self._vpk_qc_required():
                return "not_required"
            return "none"
        if qcs.filtered(lambda qc: qc.state == "failed"):
            return "failed"
        if qcs.filtered(lambda qc: qc.state != "passed"):
            return "pending"
        return "passed"

    @api.depends(
        "purchase_id",
        "purchase_id.contract_id",
        "purchase_id.picking_ids",
        "purchase_id.picking_ids.state",
        "purchase_id.picking_ids.picking_type_code",
        "purchase_id.qc_ids",
        "purchase_id.qc_ids.state",
        "qc_id",
        "contract_id",
    )
    def _compute_related_flow_documents(self):
        for rec in self:
            order = rec.purchase_id
            if order:
                requests = order._vpk_linked_purchase_requests()
                requisitions = order._vpk_linked_requisitions()
                pickings = order.picking_ids.filtered(
                    lambda picking: picking.picking_type_code == "incoming"
                )
            else:
                requests = self.env["purchase.request"]
                requisitions = self.env["purchase.requisition"]
                pickings = self.env["stock.picking"]
            qcs = rec._vpk_related_qcs()
            rec.related_request_count = len(requests)
            rec.related_requisition_count = len(requisitions)
            rec.related_po_count = 1 if order else 0
            rec.related_qc_count = len(qcs)
            rec.qc_status = rec._vpk_qc_status(qcs)
            rec.related_contract_count = 1 if rec.contract_id else 0
            rec.related_picking_count = len(pickings)

    def _action_open_related_records(self, model, records, name):
        self.ensure_one()
        if not records:
            return False
        action = {
            "name": name,
            "type": "ir.actions.act_window",
            "res_model": model,
            "view_mode": "list,form",
            "domain": [("id", "in", records.ids)],
            "context": {"create": False},
        }
        if len(records) == 1:
            action["view_mode"] = "form"
            action["res_id"] = records.id
        return action

    def action_view_related_purchase_order(self):
        self.ensure_one()
        return self._action_open_related_records(
            "purchase.order", self.purchase_id, _("ใบสั่งซื้อ")
        )

    def action_view_related_purchase_requests(self):
        self.ensure_one()
        requests = (
            self.purchase_id._vpk_linked_purchase_requests()
            if self.purchase_id
            else self.env["purchase.request"]
        )
        return self._action_open_related_records(
            "purchase.request", requests, _("ใบขอซื้อ")
        )

    def action_view_related_requisition(self):
        self.ensure_one()
        requisitions = (
            self.purchase_id._vpk_linked_requisitions()
            if self.purchase_id
            else self.env["purchase.requisition"]
        )
        return self._action_open_related_records(
            "purchase.requisition",
            requisitions,
            _("เอกสารกระบวนการ e-GP"),
        )

    def action_view_related_qc(self):
        self.ensure_one()
        qcs = self._vpk_related_qcs()
        if qcs:
            return self._action_open_related_records(
                "vpk.stock.qc", qcs, _("ใบตรวจ QC")
            )
        pickings = self.purchase_id.picking_ids.filtered(
            lambda picking: picking.picking_type_code == "incoming"
            and picking.state != "cancel"
        )
        if len(pickings) == 1:
            return pickings.action_open_receipt_qc()
        raise UserError(
            _("ยังไม่มีใบตรวจ QC ของใบสั่งซื้อนี้ กรุณาตรวจคุณภาพที่ใบรับสินค้าก่อน")
        )

    def _check_qc_passed_before_accept(self):
        for rec in self:
            if not rec.purchase_id:
                continue
            status = rec._vpk_qc_status(rec._vpk_related_qcs())
            if status == "none":
                raise UserError(
                    _("ยังตรวจรับไม่ได้: ใบสั่งซื้อ %s ยังไม่มีการตรวจ QC "
                      "ต้องตรวจคุณภาพสินค้าให้ผ่านก่อน")
                    % rec.purchase_id.name
                )
            if status == "failed":
                raise UserError(
                    _("ยังตรวจรับไม่ได้: ผลตรวจ QC ของ %s ไม่ผ่าน")
                    % rec.purchase_id.name
                )
            if status == "pending":
                raise UserError(
                    _("ยังตรวจรับไม่ได้: ใบตรวจ QC ของ %s ยังรอตรวจ "
                      "ต้องตรวจคุณภาพให้ผ่านก่อน")
                    % rec.purchase_id.name
                )

    def action_view_related_contract(self):
        self.ensure_one()
        return self._action_open_related_records(
            "purchase.contract", self.contract_id, _("สัญญา")
        )

    def action_view_related_pickings(self):
        self.ensure_one()
        pickings = self.purchase_id.picking_ids.filtered(
            lambda picking: picking.picking_type_code == "incoming"
        )
        return self._action_open_related_records(
            "stock.picking", pickings, _("ใบรับสินค้า")
        )

    @api.depends("acceptance_type")
    def _compute_inspection_result(self):
        for rec in self:
            rec.inspection_correct = rec.acceptance_type != "reject"
            rec.inspection_completeness = (
                "complete" if rec.acceptance_type in (False, "full") else "incomplete"
            )

    @api.depends("penalty_amount")
    def _compute_has_penalty(self):
        for rec in self:
            rec.has_penalty = (rec.penalty_amount or 0.0) > 0

    @api.depends("amount_total", "penalty_amount")
    def _compute_payment_amount(self):
        for rec in self:
            rec.payment_amount = (rec.amount_total or 0.0) - (rec.penalty_amount or 0.0)

    @api.onchange("has_penalty")
    def _onchange_has_penalty(self):
        if not self.has_penalty:
            self.penalty_amount = 0.0

    @api.depends("delivery_date", "due_date_contract")
    def _compute_is_late(self):
        for rec in self:
            if rec.delivery_date and rec.due_date_contract:
                delta = (rec.delivery_date - rec.due_date_contract).days
                rec.is_late = delta > 0
                rec.late_days = max(delta, 0)
            else:
                rec.is_late = False
                rec.late_days = 0

    @api.depends("wa_line_ids.price_subtotal")
    def _compute_amount_total(self):
        for rec in self:
            rec.amount_total = sum(rec.wa_line_ids.mapped("price_subtotal"))

    @api.depends(
        "purchase_id.order_line.purchase_request_lines.request_id.requested_by",
        "purchase_id.order_line.purchase_request_lines.request_id.requested_by.email",
    )
    def _compute_requester_notification(self):
        for acceptance in self:
            requests = acceptance.sudo().purchase_id.order_line.mapped(
                "purchase_request_lines.request_id"
            )
            requesters = requests.mapped("requested_by")
            acceptance.requester_user_ids = requesters
            acceptance.requester_email_to = ", ".join(
                requesters.filtered("email").mapped("email")
            )

    def button_accept(self, force=False):
        for rec in self:
            if rec.acceptance_type == "reject":
                raise UserError(
                    _("ไม่สามารถตรวจรับได้ เนื่องจากผลการตรวจรับเป็น 'ไม่ผ่าน'")
                )
            if not rec.wa_line_ids:
                raise UserError(_("กรุณาระบุรายการตรวจรับอย่างน้อย 1 รายการ"))
        self._check_qc_passed_before_accept()
        result = super().button_accept(force=force)
        if isinstance(result, dict) and result.get("res_model") == "work.accepted.date.wizard":
            result["name"] = _("ลงวันที่ตรวจรับ")
            return result
        self.filtered(
            lambda acceptance: acceptance.state == "accept"
            and acceptance.requester_notification_status != "queued"
        ).action_send_requester_notification()
        return result

    def action_send_requester_notification(self):
        template = self.env.ref(
            "vpk_work_acceptance.mail_template_requester_acceptance_completed"
        )
        for acceptance in self:
            if acceptance.state != "accept":
                raise UserError(
                    _("ส่งอีเมลแจ้งผู้ขอได้หลังตรวจรับเรียบร้อยแล้วเท่านั้น")
                )
            if not acceptance.requester_email_to:
                acceptance.write({
                    "requester_notification_status": "no_email",
                    "requester_notification_error": (
                        "ไม่พบอีเมลผู้ขอซื้อ/ขอจ้างจาก PR ต้นทาง"
                    ),
                })
                acceptance.message_post(
                    body=_("ไม่พบอีเมลผู้ขอซื้อ/ขอจ้างจาก PR ต้นทาง")
                )
                continue
            try:
                mail_id = template.send_mail(
                    acceptance.id,
                    force_send=False,
                    email_values={
                        "email_to": acceptance.requester_email_to,
                    },
                )
                acceptance.write({
                    "requester_notification_status": "queued",
                    "requester_notified_at": fields.Datetime.now(),
                    "requester_notification_error": False,
                    "requester_notification_mail_ids": [(4, mail_id)],
                })
                acceptance.message_post(
                    body=_(
                        "เข้าคิวส่งอีเมลแจ้งผลตรวจรับให้ผู้ขอแล้ว: %s"
                    )
                    % acceptance.requester_email_to
                )
            except Exception as error:
                acceptance.write({
                    "requester_notification_status": "error",
                    "requester_notification_error": str(error),
                })

    def button_draft(self):
        result = super().button_draft()
        self.write({
            "requester_notification_status": "pending",
            "requester_notified_at": False,
            "requester_notification_error": False,
        })
        self._vpk_sync_auto_installment()
        return result

    @api.model
    def _vpk_is_procurement_user(self, user=None):
        user = user or self.env.user
        if user.has_group("base.group_system") or user.has_group(
            "purchase.group_purchase_manager"
        ):
            return True
        for xmlid in (
            "vpk_access_role.group_role_pur_buy",
            "vpk_access_role.group_role_pur_mgr",
            "vpk_access_role.group_role_pur_adm",
        ):
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if group and group in user.groups_id:
                return True
        return False

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self._vpk_is_procurement_user():
            raise UserError(
                _("ใบตรวจรับต้องสร้างโดยเจ้าหน้าที่จัดซื้อ หรือระบบสร้างให้อัตโนมัติเมื่อ QC ผ่าน "
                  "คณะกรรมการตรวจรับบันทึกผลและลงนามในใบที่สร้างแล้ว")
            )
        records = super().create(vals_list)
        for record, vals in zip(records, vals_list):
            if not vals.get("purchase_id"):
                continue
            if not vals.get("wa_line_ids") or not vals.get("committee_ids"):
                record._load_purchase_order_values()
        records._vpk_notify_committee()
        records._vpk_sync_auto_installment()
        return records

    def _vpk_apply_installment_to_lines(self):
        """PO ที่มีสัญญาคุม: มูลค่างวดไปที่รายการ และต่อชื่องวดท้ายคำอธิบาย."""
        for wa in self:
            installment = wa.contract_installment_id
            if (
                not installment
                or installment.auto_from_wa
                or not wa.contract_id
                or not wa.wa_line_ids
            ):
                continue
            lines = wa.wa_line_ids
            if installment.product_id:
                matched = lines.filtered(
                    lambda line: line.product_id == installment.product_id
                )
                if matched:
                    lines = matched
            wa._vpk_set_line_amounts(lines, installment.amount or 0.0)
            label = (installment.name or "").strip()
            for line in lines:
                line.name = wa._vpk_line_name_with_installment(line, label)

    def _vpk_line_name_with_installment(self, line, label):
        base = (line.purchase_line_id.name or "").strip()
        if not base:
            base = (line.name or line.product_id.display_name or "").strip()
            names = [
                (name or "").strip()
                for name in line.wa_id.contract_id.installment_ids.mapped("name")
            ]
            for inst_name in sorted(names, key=len, reverse=True):
                suffix = " %s" % inst_name
                if inst_name and base.endswith(suffix):
                    base = base[: -len(suffix)].rstrip()
                    break
        if not label:
            return base
        suffix = " %s" % label
        if base.endswith(suffix):
            return base
        return "%s%s" % (base, suffix)

    def _vpk_set_line_amounts(self, lines, amount):
        currency = self.currency_id or self.company_id.currency_id
        rounding = currency.rounding if currency else 0.01
        weights = [
            (line.product_qty or 0.0) * (line.price_unit or 0.0) for line in lines
        ]
        total_weight = sum(weights)
        allocated = 0.0
        last_index = len(lines) - 1
        for index, line in enumerate(lines):
            if index == last_index:
                share = amount - allocated
            elif total_weight:
                share = float_round(
                    amount * weights[index] / total_weight, precision_rounding=rounding
                )
                allocated += share
            else:
                share = float_round(amount / len(lines), precision_rounding=rounding)
                allocated += share
            qty = line.product_qty or 1.0
            if not line.product_qty:
                line.product_qty = qty
            line.price_unit = share / qty

    @api.onchange("contract_installment_id")
    def _onchange_contract_installment_id(self):
        self._vpk_apply_installment_to_lines()

    def _vpk_contract_needs_auto_installment(self):
        self.ensure_one()
        contract = self.contract_id
        if not contract or contract.state == "cancel":
            return False
        if contract.payment_type == "invoice":
            return True
        return not contract.installment_ids.filtered(lambda inst: not inst.auto_from_wa)

    def _vpk_sync_auto_installment(self):
        """สัญญาที่ไม่ได้กำหนดงวดไว้ล่วงหน้า สร้างงวดตามมูลค่าใบตรวจรับ."""
        if self.env.context.get("vpk_skip_installment_sync"):
            return
        Installment = self.env["purchase.contract.installment"].sudo()
        for wa in self.filtered(lambda rec: rec.state != "cancel"):
            amount = sum(wa.wa_line_ids.mapped("price_subtotal"))
            date_planned = fields.Date.to_date(wa.date_due) or fields.Date.context_today(wa)
            installment = wa.contract_installment_id.sudo()
            if installment:
                if (
                    installment.auto_from_wa
                    and wa.state == "draft"
                    and abs(installment.amount - amount) > 0.001
                ):
                    installment.write({"amount": amount, "date_planned": date_planned})
                continue
            if not amount or not wa._vpk_contract_needs_auto_installment():
                continue
            contract = wa.contract_id.sudo()
            installment = Installment.create(
                {
                    "contract_id": contract.id,
                    "sequence": max(contract.installment_ids.mapped("sequence") or [0]) + 1,
                    "name": _("งวดที่ %s") % (len(contract.installment_ids) + 1),
                    "amount": amount,
                    "date_planned": date_planned,
                    "note": _("สร้างจากใบตรวจรับ %s") % wa.name,
                    "auto_from_wa": True,
                }
            )
            wa.with_context(vpk_skip_installment_sync=True).write(
                {"contract_installment_id": installment.id}
            )
            wa.message_post(
                body=_("สร้าง%s ของสัญญา %s มูลค่า %s อัตโนมัติ (สัญญาไม่ได้กำหนดงวดไว้ล่วงหน้า)")
                % (installment.name, contract.name, "{:,.2f}".format(amount))
            )

    def _vpk_release_auto_installment(self):
        installments = self.mapped("contract_installment_id").filtered("auto_from_wa")
        if not installments:
            return
        self.with_context(vpk_skip_installment_sync=True).write(
            {"contract_installment_id": False}
        )
        installments.sudo().filtered(
            lambda inst: not inst.wa_ids.filtered(lambda wa: wa.state != "cancel")
            and not inst.purchase_request_line_ids
        ).unlink()

    def button_cancel(self):
        result = super().button_cancel()
        self.filtered(lambda wa: wa.state == "cancel")._vpk_release_auto_installment()
        return result

    def unlink(self):
        installments = self.mapped("contract_installment_id").filtered("auto_from_wa")
        result = super().unlink()
        installments.sudo().filtered(
            lambda inst: not inst.wa_ids and not inst.purchase_request_line_ids
        ).unlink()
        return result

    def _vpk_notify_committee(self):
        """ส่งงานให้คณะกรรมการตรวจรับบันทึกผลและลงนาม."""
        activity_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        for record in self.filtered(lambda wa: wa.state == "draft"):
            users = record.committee_ids.mapped("employee_id").filtered(
                lambda user: user.active and not user.share
            )
            if not users:
                continue
            record.sudo().message_subscribe(partner_ids=users.partner_id.ids)
            existing = record.sudo().activity_ids.filtered(
                lambda act: act.activity_type_id == activity_type
            ).mapped("user_id")
            for user in users - existing:
                record.sudo().activity_schedule(
                    act_type_xmlid="mail.mail_activity_data_todo",
                    user_id=user.id,
                    summary=_("บันทึกผลตรวจรับและลงนาม"),
                    note=_("ใบตรวจรับ %s (ใบสั่งซื้อ %s) รอคณะกรรมการบันทึกผลตรวจรับและลงนาม")
                    % (record.name, record.purchase_id.name or "-"),
                )

    def write(self, vals):
        result = super().write(vals)
        if "purchase_id" in vals and "committee_ids" not in vals:
            self.filtered(
                lambda record: record.purchase_id and not record.committee_ids
            )._load_purchase_order_values()
        if {"purchase_id", "committee_ids"}.intersection(vals):
            self._vpk_notify_committee()
        if "contract_installment_id" in vals:
            self.filtered(lambda wa: wa.state == "draft")._vpk_apply_installment_to_lines()
        if {"purchase_id", "wa_line_ids", "contract_installment_id", "date_due"}.intersection(vals):
            self._vpk_sync_auto_installment()
        return result

    def _load_purchase_order_values(self):
        for record in self.filtered("purchase_id"):
            values = record.purchase_id._prepare_work_acceptance_values(record)
            if record.wa_line_ids:
                values.pop("wa_line_ids", None)
            if record.committee_ids:
                values.pop("committee_ids", None)
            if values:
                record.write(values)

    @api.onchange("purchase_id")
    def _onchange_purchase_id_load(self):
        if not self.purchase_id:
            self.wa_line_ids = [Command.clear()]
            self.committee_ids = [Command.clear()]
            self.contract_installment_id = False
            self.due_date_contract = False
            self.warranty_end_date = False
            return
        self.update(self.purchase_id._prepare_work_acceptance_values(self))
        self._vpk_apply_installment_to_lines()


class WorkAcceptanceCommittee(models.Model):
    _name = "work.acceptance.committee"
    _description = "คณะกรรมการตรวจรับ"
    _order = "sequence, id"

    wa_id = fields.Many2one(
        comodel_name="work.acceptance",
        string="ใบตรวจรับ",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(
        string="ชื่อ-สกุล",
        required=True,
    )
    position = fields.Char(
        string="ตำแหน่ง",
    )
    role = fields.Selection(
        selection=[
            ("chairman", "ประธานกรรมการ"),
            ("member", "กรรมการ"),
            ("secretary", "กรรมการและเลขานุการ"),
        ],
        string="บทบาท",
        default="member",
        required=True,
    )
    employee_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ใช้งาน",
    )
    origin = fields.Char(string="ที่มา", readonly=True)
    note = fields.Char(string="หมายเหตุ")
