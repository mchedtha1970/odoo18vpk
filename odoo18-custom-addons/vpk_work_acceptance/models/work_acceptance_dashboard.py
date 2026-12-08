# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.tools.float_utils import float_compare
from odoo.tools.misc import formatLang, format_datetime


_BILL_TYPES = ("in_invoice", "in_refund")
_BILL_STATES = ("draft", "posted")
_PO_STATES = ("purchase", "done")


class WorkAcceptance(models.Model):
    _inherit = "work.acceptance"

    @api.model
    def get_work_acceptance_dashboard(self):
        """Central board for committee inspection after warehouse receipt or vendor bill."""
        company = self.env.company
        now = fields.Datetime.now()
        goods_rows, goods_count = self._dashboard_goods_rows(company)
        service_rows, service_count = self._dashboard_service_rows(company)
        waiting_qc = self._dashboard_waiting_qc_pickings(company)
        draft_was = self.search(
            [
                ("state", "=", "draft"),
                ("company_id", "=", company.id),
            ]
        )
        blocked_drafts = draft_was.filtered(
            lambda wa: wa.qc_status not in ("passed", "not_required")
        )
        waiting_qc_action = {
            "type": "ir.actions.act_window",
            "name": _("ใบรับสินค้ารอ QC"),
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", waiting_qc.ids)],
        }
        accepted_domain = [
            ("state", "=", "accept"),
            ("company_id", "=", company.id),
            ("date_accept", ">=", fields.Datetime.subtract(now, days=7)),
        ]
        accepted_7d = self.search_count(accepted_domain)
        draft_action = self._dashboard_wa_list_action(
            _("ใบตรวจรับฉบับร่าง"),
            [("state", "=", "draft"), ("company_id", "=", company.id)],
        )
        accepted_action = self._dashboard_wa_list_action(
            _("ตรวจรับแล้ว 7 วัน"), accepted_domain
        )
        all_action = self._dashboard_wa_list_action(
            _("รายการตรวจรับมอบงาน"),
            [("company_id", "=", company.id)],
        )
        return {
            "updated_at": self._dashboard_format_dt(now),
            "all_action": all_action,
            "kpis": [
                {
                    "id": "waiting_qc",
                    "label": "รอ QC",
                    "hint": "ใบรับสินค้าที่ยังไม่ผ่าน QC ยังตรวจรับไม่ได้",
                    "value": str(len(waiting_qc)),
                    "tone": "warn" if waiting_qc else "muted",
                    "action": waiting_qc_action if waiting_qc else False,
                },
                {
                    "id": "goods",
                    "label": "สินค้าพร้อมตรวจรับ",
                    "hint": "QC ผ่านแล้ว รอกรรมการตรวจรับ",
                    "value": str(goods_count),
                    "tone": "navy" if goods_count else "muted",
                },
                {
                    "id": "services",
                    "label": "บริการพร้อมตรวจรับ",
                    "hint": "งานบริการ (ไม่ต้อง QC) มีใบแจ้งหนี้แล้ว",
                    "value": str(service_count),
                    "tone": "gold" if service_count else "muted",
                },
                {
                    "id": "draft",
                    "label": "ใบตรวจรับฉบับร่าง",
                    "hint": (
                        _("สร้างแล้ว ยังไม่ตรวจรับ · รอ QC %s ใบ") % len(blocked_drafts)
                        if blocked_drafts
                        else _("สร้างแล้ว ยังไม่ตรวจรับ")
                    ),
                    "value": str(len(draft_was)),
                    "tone": "warn" if draft_was else "muted",
                    "action": draft_action,
                },
                {
                    "id": "accepted",
                    "label": "ตรวจรับแล้ว 7 วัน",
                    "hint": "ใบตรวจรับที่กรรมการรับงานแล้ว",
                    "value": str(accepted_7d),
                    "tone": "ok",
                    "action": accepted_action,
                },
            ],
            "goods": {
                "title": "สินค้าที่ QC ผ่านแล้ว",
                "empty": "ยังไม่มีสินค้าที่ QC ผ่านและรอตรวจรับ",
                "rows": goods_rows,
            },
            "services": {
                "title": "บริการที่มีใบแจ้งหนี้ส่งมา",
                "empty": "ยังไม่มีบริการที่มีใบแจ้งหนี้และรอตรวจรับ",
                "rows": service_rows,
            },
            "drafts": {
                "title": "ใบตรวจรับฉบับร่าง",
                "empty": "ยังไม่มีใบตรวจรับฉบับร่าง",
                "rows": [self._dashboard_wa_row(wa) for wa in draft_was[:20]],
            },
        }

    @api.model
    def action_open_dashboard_item(self, key):
        """Open the related WA, or create one from the purchase order."""
        if not key or ":" not in str(key):
            return False
        kind, rec_id = str(key).split(":", 1)
        if not rec_id.isdigit():
            return False
        rec_id = int(rec_id)
        if kind == "wa":
            return self._dashboard_form_action("work.acceptance", rec_id)
        if kind == "picking":
            return self._dashboard_form_action("stock.picking", rec_id)
        if kind == "bill":
            return self._dashboard_form_action("account.move", rec_id)
        if kind == "qc":
            return self._dashboard_form_action("vpk.stock.qc", rec_id)
        if kind == "contract":
            return self._dashboard_form_action("purchase.contract", rec_id)
        if kind == "po":
            order = self.env["purchase.order"].browse(rec_id).exists()
            if not order:
                return False
            return self._dashboard_open_or_create_wa(order)
        return False

    def _dashboard_wa_list_action(self, name, domain):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "work.acceptance",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": domain,
        }

    def _dashboard_open_or_create_wa(self, order):
        drafts = order.wa_ids.filtered(lambda wa: wa.state == "draft")
        if len(drafts) == 1:
            return self._dashboard_form_action("work.acceptance", drafts.id)
        if drafts:
            return {
                "type": "ir.actions.act_window",
                "name": _("ใบตรวจรับมอบงาน"),
                "res_model": "work.acceptance",
                "view_mode": "list,form",
                "domain": [("id", "in", drafts.ids)],
                "context": {"default_purchase_id": order.id},
            }
        return order.with_context(create_wa=True).action_view_wa()

    def _dashboard_form_action(self, model, rec_id):
        return {
            "type": "ir.actions.act_window",
            "res_model": model,
            "res_id": rec_id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    def _dashboard_goods_rows(self, company):
        """สินค้าที่ QC ผ่านแล้ว และยังตรวจรับไม่ครบ."""
        qcs = self.env["vpk.stock.qc"].search(
            [
                ("state", "=", "passed"),
                ("purchase_id", "!=", False),
                ("purchase_id.state", "in", _PO_STATES),
                ("picking_id.state", "!=", "cancel"),
                ("company_id", "=", company.id),
            ],
            order="date_done desc, id desc",
            limit=400,
        )
        latest = {}
        for qc in qcs:
            latest.setdefault(qc.purchase_id.id, qc)
        rows = []
        for qc in latest.values():
            order = qc.purchase_id
            pending_qty, pending_amount = self._dashboard_goods_pending(order)
            if float_compare(pending_qty, 0.0, precision_rounding=0.0001) <= 0:
                continue
            rows.append(
                self._dashboard_po_row(
                    order,
                    source="goods",
                    source_label=qc.picking_id.name,
                    source_key=f"picking:{qc.picking_id.id}",
                    when=self._dashboard_format_dt(qc.date_done),
                    pending_qty=pending_qty,
                    pending_amount=pending_amount,
                    qc=qc,
                )
            )
        return rows[:20], len(rows)

    def _dashboard_waiting_qc_pickings(self, company):
        """ใบรับสินค้าที่ยังไม่ผ่าน QC จึงยังตรวจรับไม่ได้."""
        pickings = self.env["stock.picking"].search(
            [
                ("picking_type_code", "=", "incoming"),
                ("state", "not in", ("draft", "done", "cancel")),
                ("purchase_id.state", "in", _PO_STATES),
                ("company_id", "=", company.id),
            ]
        )
        return pickings.filtered(
            lambda picking: not picking.qc_ids.filtered(lambda qc: qc.state == "passed")
        )

    def _dashboard_service_rows(self, company):
        Move = self.env["account.move"]
        bills = Move.search(
            [
                ("move_type", "in", _BILL_TYPES),
                ("state", "in", _BILL_STATES),
                ("company_id", "=", company.id),
                ("invoice_line_ids.purchase_line_id", "!=", False),
            ],
            order="invoice_date desc, id desc",
            limit=400,
        )
        latest = {}
        for bill in bills:
            po_ids = bill.invoice_line_ids.purchase_line_id.order_id
            for order in po_ids:
                if order.id not in latest:
                    latest[order.id] = bill
        rows = []
        for order_id, bill in latest.items():
            order = self.env["purchase.order"].browse(order_id)
            if order.state not in _PO_STATES:
                continue
            pending_qty, pending_amount = self._dashboard_service_pending(order)
            if (
                float_compare(pending_qty, 0.0, precision_rounding=0.0001) <= 0
            ):
                continue
            rows.append(
                self._dashboard_po_row(
                    order,
                    source="service",
                    source_label=bill.name if bill.name not in (False, "/") else _("ใบแจ้งหนี้ฉบับร่าง"),
                    source_key=f"bill:{bill.id}",
                    when=self._dashboard_format_date(bill.invoice_date),
                    pending_qty=pending_qty,
                    pending_amount=pending_amount,
                )
            )
        return rows[:20], len(rows)

    def _dashboard_goods_pending(self, order):
        """จำนวนที่ QC ผ่านแล้ว หักที่ตรวจรับไปแล้ว."""
        passed = {}
        for qc in order.qc_ids.filtered(
            lambda qc: qc.state == "passed" and qc.picking_id.state != "cancel"
        ):
            for move in qc.picking_id.move_ids.filtered(
                lambda move: move.state != "cancel" and move.purchase_line_id
            ):
                line = move.purchase_line_id
                passed[line.id] = passed.get(line.id, 0.0) + move.product_uom._compute_quantity(
                    move.quantity or move.product_uom_qty, line.product_uom
                )
        qty = 0.0
        amount = 0.0
        for line in order.order_line:
            if line.display_type or self._dashboard_is_service_line(line):
                continue
            pending = max(passed.get(line.id, 0.0) - (line.qty_accepted or 0.0), 0.0)
            if float_compare(pending, 0.0, precision_rounding=line.product_uom.rounding or 0.01) <= 0:
                continue
            qty += pending
            amount += pending * (line.price_unit or 0.0)
        return qty, amount

    def _dashboard_service_pending(self, order):
        qty = 0.0
        amount = 0.0
        for line in order.order_line:
            if line.display_type or not self._dashboard_is_service_line(line):
                continue
            pending = max((line.product_qty or 0.0) - (line.qty_accepted or 0.0), 0.0)
            if float_compare(pending, 0.0, precision_rounding=line.product_uom.rounding or 0.01) <= 0:
                continue
            qty += pending
            amount += pending * (line.price_unit or 0.0)
        return qty, amount

    def _dashboard_is_service_line(self, line):
        nature = getattr(line.order_id, "procurement_nature", "buy") or "buy"
        if nature in ("hire", "lease"):
            return line.product_id.type == "service" or not line.product_id.is_storable
        return line.product_id.type == "service"

    def _dashboard_po_row(
        self,
        order,
        source,
        source_label,
        source_key,
        when,
        pending_qty,
        pending_amount,
        qc=False,
    ):
        drafts = order.wa_ids.filtered(lambda wa: wa.state == "draft")
        accepted = order.wa_ids.filtered(lambda wa: wa.state == "accept")
        if drafts:
            status = "draft"
            status_label = _("มีใบร่าง")
        elif accepted:
            status = "partial"
            status_label = _("ตรวจรับบางส่วน")
        else:
            status = "ready"
            status_label = _("รอสร้างใบตรวจรับ")
        wa = drafts[:1] or accepted[:1]
        row = {
            "key": f"po:{order.id}",
            "source": source,
            "po_name": order.name,
            "vendor": order.partner_id.display_name,
            "committee": self._dashboard_committee_label(order),
            "source_label": source_label,
            "source_key": source_key,
            "when": when,
            "qty": self._dashboard_format_qty(pending_qty),
            "amount": self._dashboard_format_money(pending_amount, order.currency_id),
            "status": status,
            "status_label": status_label,
            "wa_key": f"wa:{wa.id}" if wa else False,
            "wa_name": wa.name if wa else False,
        }
        row.update(self._dashboard_qc_fields(qc))
        row.update(self._dashboard_project_fields(order))
        return row

    def _dashboard_wa_row(self, wa):
        qc = wa.qc_id or (
            wa.purchase_id._vpk_latest_receipt_qc() if wa.purchase_id else False
        )
        ready = wa.qc_status in ("passed", "not_required")
        row = {
            "key": f"wa:{wa.id}",
            "source": "draft",
            "po_name": wa.purchase_id.name or "-",
            "vendor": wa.partner_id.display_name,
            "committee": self._dashboard_committee_label(wa.purchase_id),
            "source_label": wa.name,
            "source_key": f"wa:{wa.id}",
            "when": self._dashboard_format_dt(wa.date_due or wa.date_receive),
            "qty": self._dashboard_format_qty(sum(wa.wa_line_ids.mapped("product_qty"))),
            "amount": self._dashboard_format_money(
                sum(wa.wa_line_ids.mapped("price_subtotal")),
                wa.currency_id or wa.purchase_id.currency_id,
            ),
            "status": "accept_ready" if ready else "blocked",
            "status_label": dict(
                passed=_("พร้อมตรวจรับ"),
                not_required=_("พร้อมตรวจรับ"),
                failed=_("QC ไม่ผ่าน"),
            ).get(wa.qc_status, _("รอ QC")),
            "wa_key": f"wa:{wa.id}",
            "wa_name": wa.name,
        }
        row.update(self._dashboard_qc_fields(qc))
        row.update(self._dashboard_project_fields(wa.purchase_id))
        return row

    def _dashboard_project_fields(self, order):
        if not order:
            return {"project_ref": "", "project_name": "", "contract_label": "", "contract_key": False}
        requisition = order._vpk_linked_requisitions()[:1]
        request = order._vpk_linked_purchase_requests()[:1]
        project_ref = requisition.egp_reference or (
            request.egp_project_reference if "egp_project_reference" in request._fields else ""
        )
        project_name = requisition.egp_project_name or (
            request.egp_project_name if "egp_project_name" in request._fields else ""
        )
        contract = order.sudo().contract_id
        return {
            "project_ref": project_ref or "",
            "project_name": project_name or "",
            "contract_label": contract.name if contract else "",
            "contract_key": f"contract:{contract.id}" if contract else False,
        }

    def _dashboard_qc_fields(self, qc):
        if not qc:
            return {"qc_label": "", "qc_key": False}
        return {
            "qc_label": qc.name,
            "qc_key": f"qc:{qc.id}",
        }

    def _dashboard_committee_label(self, order):
        if not order:
            return ""
        names = []
        seen = set()

        def add_members(members):
            for member in members:
                if getattr(member, "confirm_state", False) == "declined":
                    continue
                name = member.name or (
                    member.employee_id.display_name if member.employee_id else ""
                )
                if not name or name in seen:
                    continue
                seen.add(name)
                if member.approve_role == "chairman":
                    names.insert(0, name)
                else:
                    names.append(name)

        for request in order._vpk_linked_purchase_requests():
            if "work_acceptance_committee_ids" in request._fields:
                add_members(request.work_acceptance_committee_ids)
        for requisition in order._vpk_linked_requisitions():
            if "work_acceptance_committee_ids" in requisition._fields:
                add_members(requisition.work_acceptance_committee_ids)
        return " · ".join(names[:4])

    def _dashboard_format_money(self, amount, currency):
        return formatLang(self.env, amount or 0.0, currency_obj=currency)

    def _dashboard_format_qty(self, qty):
        return formatLang(self.env, qty or 0.0, digits=2)

    def _dashboard_format_dt(self, value):
        if not value:
            return ""
        return format_datetime(self.env, value, tz="Asia/Bangkok", dt_format="dd/MM/yyyy HH:mm")

    def _dashboard_format_date(self, value):
        if not value:
            return ""
        return value.strftime("%d/%m/%Y")
