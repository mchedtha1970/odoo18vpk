import base64
import io
from collections import defaultdict
from datetime import date, timedelta

from odoo import _, api, fields, models

FY_MONTHS = ["ต.ค.", "พ.ย.", "ธ.ค.", "ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย."]
TH_MONTHS_FULL = [
    "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม",
]

SECTIONS = [
    ("material", "งบดำเนินงาน (วัสดุ)", "#10b981"),
    ("service", "งบดำเนินงาน (ใช้สอย)", "#0ea5e9"),
    ("asset", "งบลงทุน: ครุภัณฑ์", "#6366f1"),
    ("construction", "งบลงทุน: ที่ดินและสิ่งก่อสร้าง", "#f59e0b"),
    ("project", "โครงการ / กิจกรรม", "#ec4899"),
]
SECTION_LABEL = {key: label for key, label, _color in SECTIONS}

STAGES = [
    ("draft", "ร่างคำขอ"),
    ("plan_review", "งานแผนตรวจสอบ"),
    ("committee", "เสนอคณะกรรมการ"),
    ("approved", "อนุมัติ รอจัดซื้อ"),
    ("rejected", "ไม่อนุมัติ"),
    ("procurement", "จัดซื้อจัดจ้าง (e-GP)"),
    ("contract", "ลงนามสัญญา / PO"),
    ("acceptance", "ตรวจรับ"),
    ("disbursed", "เบิกจ่าย"),
]
STAGE_LABEL = dict(STAGES)
REQUEST_STATE_STAGE = {
    "draft": "draft",
    "submitted": "plan_review",
    "received": "plan_review",
    "review": "committee",
    "rejected": "rejected",
}

LEVELS = [("unit", "หน่วยงาน / ward"), ("group", "กลุ่มงาน"), ("mission", "กลุ่มภารกิจ")]
FUND_COLORS = ["#10b981", "#6366f1", "#f59e0b", "#8b5cf6", "#ec4899", "#06b6d4", "#84cc16", "#94a3b8"]


class VpkBudgetMonitor(models.AbstractModel):
    _name = "vpk.budget.monitor"
    _description = "Dashboard ติดตามงบประมาณประจำปี"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @api.model
    def get_dashboard_data(self, filters=None):
        ctx = self._prepare_context(filters or {})
        items = self._collect_items(ctx)
        visible = self._apply_item_filters(items, ctx)
        return self._build_payload(ctx, items, visible)

    @api.model
    def get_department_history(self, department_id, filters=None):
        """Requested vs approved vs actual for the department over the last five fiscal years."""
        ctx = self._prepare_context(filters or {})
        account = self.env["account.analytic.account"].browse(int(department_id)).exists()
        if not account or not self._department_allowed(ctx, account.id):
            return []
        dept_ids = account._vpk_budget_descendant_ids()
        Request = self.env["departmental.budget.request"].sudo()
        Budget = self.env["budget.budget"]
        rows = []
        fiscal_year = int(ctx["fiscal_year"])
        for year in range(fiscal_year - 4, fiscal_year + 1):
            requests = Request.search(
                [("fiscal_year", "=", str(year)), ("analytic_account_id", "in", list(dept_ids))]
            )
            _fy, _options, budgets = Budget._get_fiscal_year_budgets(str(year))
            lines = budgets.mapped("budget_line").filtered(
                lambda line: line.analytic_account_id.id in dept_ids
            )
            rows.append(
                {
                    "year": str(year),
                    "requested": sum(requests.mapped("total_amount")),
                    "approved": sum(
                        requests.filtered(lambda r: r.state == "approved").mapped(
                            "total_received_budget_amount"
                        )
                    ),
                    "actual": sum(Budget._line_spent_amount(line) for line in lines),
                }
            )
        return rows

    @api.model
    def export_xlsx(self, filters=None):
        import xlsxwriter

        data = self.get_dashboard_data(filters)
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {"in_memory": True})
        head = book.add_format({"bold": True, "bg_color": "#0f766e", "font_color": "#ffffff", "border": 1, "text_wrap": True, "valign": "vcenter"})
        title = book.add_format({"bold": True, "font_size": 14})
        money = book.add_format({"num_format": "#,##0.00", "border": 1})
        pct = book.add_format({"num_format": "0.0", "border": 1})
        text = book.add_format({"border": 1, "text_wrap": True, "valign": "top"})

        def table(sheet, row, headers, rows, widths):
            for col, (label, width) in enumerate(zip(headers, widths)):
                sheet.write(row, col, label, head)
                sheet.set_column(col, col, width)
            for values in rows:
                row += 1
                for col, value in enumerate(values):
                    if isinstance(value, float) or isinstance(value, int) and not isinstance(value, bool):
                        sheet.write_number(row, col, value, pct if headers[col].startswith("%") else money)
                    else:
                        sheet.write(row, col, value or "", text)
            return row + 2

        kpi = data["kpi"]
        sheet = book.add_worksheet("สรุปภาพรวม")
        sheet.write(0, 0, f"ติดตามงบประมาณประจำปี {data['fiscal_year']}", title)
        sheet.write(1, 0, data["as_of_label"])
        sheet.write(2, 0, data["filter_label"])
        table(
            sheet,
            4,
            ["ตัวชี้วัด", "จำนวน"],
            [
                ["วงเงินขอตั้ง", kpi["requested"]],
                ["วงเงินอนุมัติ", kpi["approved"]],
                ["% อนุมัติ", kpi["approve_pct"]],
                ["จอง PR", kpi["reserved"]],
                ["ก่อหนี้ผูกพัน (PO / สัญญา)", kpi["committed"]],
                ["เบิกจ่ายแล้ว", kpi["actual"]],
                ["คงเหลือ", kpi["remaining"]],
                ["% เบิกจ่าย", kpi["actual_pct"]],
                ["% เป้าเบิกจ่าย ณ วันที่ข้อมูล", kpi["target_pct"]],
            ],
            [42, 22],
        )

        sheet = book.add_worksheet("รายหน่วยงาน")
        table(
            sheet,
            0,
            ["หน่วยงาน", "ระดับ", "ขอตั้ง", "อนุมัติ", "% อนุมัติ", "จอง PR", "ผูกพัน", "เบิกจ่าย", "% เบิกจ่าย", "คงเหลือ"],
            [
                [r["name"], r["level_label"], r["requested"], r["approved"], r["approve_pct"], r["reserved"], r["committed"], r["actual"], r["actual_pct"], r["remaining"]]
                for r in data["departments"]["rows"]
            ],
            [40, 14, 16, 16, 10, 16, 16, 16, 10, 16],
        )

        sheet = book.add_worksheet("รายประเภทงบ")
        table(
            sheet,
            0,
            ["ประเภทงบ", "จำนวนรายการ", "ขอตั้ง", "อนุมัติ", "จอง PR", "ผูกพัน", "เบิกจ่าย", "% เบิกจ่าย", "คงเหลือ"],
            [
                [r["name"], r["count"], r["requested"], r["approved"], r["reserved"], r["committed"], r["actual"], r["actual_pct"], r["remaining"]]
                for r in data["types"]["rows"]
            ],
            [36, 12, 16, 16, 16, 16, 16, 10, 16],
        )

        sheet = book.add_worksheet("รายการคำขอ")
        table(
            sheet,
            0,
            ["เลขที่คำขอ", "หน่วยงาน", "ประเภทงบ", "หมวด", "รายการ", "แหล่งเงิน", "ความจำเป็น", "ยุทธศาสตร์", "สถานะ", "ขอตั้ง", "อนุมัติ", "จอง PR", "ผูกพัน", "เบิกจ่าย", "คงเหลือ"],
            [
                [i["request_name"], i["department"], i["section_label"], i["category"], i["name"], i["fund"], i["priority_label"], i["strategy"], i["stage_label"], i["requested"], i["approved"], i["reserved"], i["committed"], i["actual"], i["remaining"]]
                for i in data["items"]
            ],
            [18, 30, 24, 22, 40, 22, 14, 24, 20, 16, 16, 16, 16, 16, 16],
        )

        sheet = book.add_worksheet("รายการแจ้งเตือน")
        rows = []
        for group in data["exceptions"]:
            for entry in group["entries"]:
                rows.append([group["title"], entry["title"], entry["detail"], entry["amount"]])
        table(sheet, 0, ["ประเภท", "รายการ", "รายละเอียด", "จำนวนเงิน"], rows, [36, 44, 50, 16])

        book.close()
        name = f"ติดตามงบประมาณ-{data['fiscal_year']}-{fields.Date.context_today(self)}.xlsx"
        attachment = self.env["ir.attachment"].create(
            {
                "name": name,
                "datas": base64.b64encode(output.getvalue()),
                "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "res_model": self._name,
            }
        )
        return {"url": f"/web/content/{attachment.id}?download=true", "name": name}

    # ------------------------------------------------------------------
    # Context, filters and access scope
    # ------------------------------------------------------------------
    @api.model
    def _prepare_context(self, filters):
        Budget = self.env["budget.budget"]
        fiscal_year, year_options, year_budgets = Budget._get_fiscal_year_budgets(
            filters.get("fiscal_year") or None
        )
        budget_id = int(filters.get("budget_id") or 0)
        budgets = year_budgets.filtered(lambda b: b.id == budget_id) if budget_id else year_budgets
        period_start, period_end = Budget._overview_period(fiscal_year, budgets)
        today = fields.Date.context_today(self)
        quarter = int(filters.get("quarter") or 0)
        if quarter:
            quarter_end = self._quarter_end(period_start, quarter)
            as_of = min(quarter_end, today) if period_start <= today <= period_end else quarter_end
        else:
            as_of = min(max(today, period_start), period_end)
        months_elapsed = Budget._months_elapsed(period_start, as_of)
        settings = budgets[:1]
        targets = [
            settings.vpk_target_q1_pct if settings else 32.0,
            settings.vpk_target_q2_pct if settings else 54.0,
            settings.vpk_target_q3_pct if settings else 77.0,
            settings.vpk_target_q4_pct if settings else 100.0,
        ]
        scope_ids = self._user_scope_department_ids()
        department_id = int(filters.get("department_id") or 0)
        department_ids = None
        if department_id:
            account = self.env["account.analytic.account"].browse(department_id).exists()
            department_ids = account._vpk_budget_descendant_ids() if account else set()
        return {
            "fiscal_year": fiscal_year,
            "year_options": year_options,
            "budget_id": budgets.id if len(budgets) == 1 else 0,
            "budget_options": [{"id": 0, "name": _("ทุกเล่มงบประมาณ")}]
            + [
                {"id": budget.id, "name": budget.name}
                for budget in year_budgets.sorted("name")
                if self._budget_in_fiscal_year(budget, fiscal_year)
            ],
            "budgets": budgets,
            "period_start": period_start,
            "period_end": period_end,
            "today": today,
            "as_of": as_of,
            "quarter": quarter,
            "months_elapsed": months_elapsed,
            "targets": targets,
            "idle_days": settings.vpk_idle_alert_days if settings else 60,
            "contract_days": settings.vpk_contract_alert_days if settings else 30,
            "high_value": settings.vpk_high_value_threshold if settings else 1000000.0,
            "scope_ids": scope_ids,
            "department_id": department_id,
            "department_ids": department_ids,
            "section": filters.get("section") or "",
            "fund_source_id": int(filters.get("fund_source_id") or 0),
            "stage": filters.get("stage") or "",
            "level": filters.get("level") or "unit",
        }

    @api.model
    def _quarter_end(self, period_start, quarter):
        month = period_start.month + quarter * 3
        year = period_start.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        first_next = date(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1)
        return first_next - timedelta(days=1)

    @api.model
    def _budget_in_fiscal_year(self, budget, fiscal_year):
        """Match the year written in the book name, e.g. 'พ.ศ. 2570'.

        Books without a year in the name fall back to overlapping the
        government fiscal year, 1 October through 30 September.
        """
        year = str(fiscal_year)
        named = [token for token in (budget.name or "").replace(".", " ").split() if token.isdigit() and len(token) == 4]
        if named:
            return year in named
        try:
            ce = int(year) - 543
        except (TypeError, ValueError):
            return True
        period_start, period_end = date(ce - 1, 10, 1), date(ce, 9, 30)
        start = budget.date_from or period_start
        end = budget.date_to or period_end
        return start <= period_end and end >= period_start

    @api.model
    def _user_scope_department_ids(self):
        """None means the user sees every department (งานแผน / ผู้บริหาร)."""
        if self.env["departmental.budget.request"]._user_sees_all_budget_requests() or self.env.su:
            return None
        Account = self.env["account.analytic.account"].sudo()
        managed = Account.search([("vpk_budget_user_ids", "in", self.env.uid)])
        ids = managed._vpk_budget_descendant_ids() if managed else set()
        own = self.env["departmental.budget.request"].sudo().search(
            [("requester_id", "=", self.env.uid)]
        )
        ids.update(own.mapped("analytic_account_id").ids)
        return ids

    @api.model
    def _department_allowed(self, ctx, department_id):
        return ctx["scope_ids"] is None or department_id in ctx["scope_ids"]

    # ------------------------------------------------------------------
    # Item collection: one item per request line (or per manual budget line)
    # ------------------------------------------------------------------
    @api.model
    def _collect_items(self, ctx):
        Request = self.env["departmental.budget.request"].sudo()
        BudgetLines = self.env["budget.lines"].sudo()
        request_domain = [("fiscal_year", "=", ctx["fiscal_year"])]
        if ctx["budget_id"]:
            # annual_budget_id is the book named on the request; budget_record_id
            # is filled only once the request is approved.
            request_domain += [
                "|",
                ("annual_budget_id", "=", ctx["budget_id"]),
                ("budget_record_id", "=", ctx["budget_id"]),
            ]
        requests = Request.search(request_domain)
        request_lines = requests.mapped("line_ids")
        plan_lines = ctx["budgets"].sudo().mapped("budget_line")
        linked_lines = BudgetLines.search(
            [("request_id", "in", requests.ids)]
        ) | plan_lines
        lines_by_request_line = defaultdict(lambda: BudgetLines)
        lines_by_request = defaultdict(lambda: BudgetLines)
        manual_lines = BudgetLines
        for line in linked_lines:
            if line.request_line_id:
                lines_by_request_line[line.request_line_id.id] |= line
            elif line.request_id:
                lines_by_request[line.request_id.id] |= line
            else:
                manual_lines |= line

        downstream = self._downstream(linked_lines, ctx)
        Budget = self.env["budget.budget"]

        items = []
        for request in requests:
            req_lines = request_lines.filtered(lambda l, r=request: l.request_id == r)
            orphan = lines_by_request.get(request.id, BudgetLines)
            if not req_lines:
                req_lines = [False]
            for index, req_line in enumerate(req_lines):
                blines = lines_by_request_line.get(req_line.id, BudgetLines) if req_line else BudgetLines
                if index == 0:
                    blines |= orphan
                items.append(self._make_item(ctx, downstream, Budget, request, req_line, blines))
        for line in manual_lines:
            items.append(self._make_item(ctx, downstream, Budget, False, False, line))
        return [item for item in items if self._department_allowed(ctx, item["department_id"])]

    @api.model
    def _make_item(self, ctx, downstream, Budget, request, req_line, blines):
        department = (request.analytic_account_id if request else False) or blines[:1].analytic_account_id
        fund = (request.fund_source_id if request else False) or blines[:1].fund_source_id
        section = self._item_section(request, req_line, blines, Budget)
        if request:
            requested = request._line_header_requested_amount(req_line) if req_line else request.total_amount
            if request.state == "approved":
                approved = (req_line.allocated_budget_amount if req_line else request.total_received_budget_amount) or 0.0
                if not approved and blines:
                    approved = sum(blines.mapped("planned_amount"))
            else:
                approved = 0.0
        else:
            requested = approved = sum(blines.mapped("planned_amount"))

        reserved = committed = actual = 0.0
        monthly = [0.0] * 12
        pr_ids, po_ids, move_ids, contract_ids, wa_ids, pr_req_ids = set(), set(), set(), set(), set(), set()
        received = False
        for line in blines:
            info = downstream.get(line.id)
            if not info:
                continue
            reserved += info["reserved"]
            committed += info["committed"]
            actual += info["actual"]
            for month_index, amount in enumerate(info["monthly"]):
                monthly[month_index] += amount
            pr_ids |= info["pr_ids"]
            pr_req_ids |= info["pr_request_ids"]
            po_ids |= info["po_ids"]
            move_ids |= info["move_ids"]
            contract_ids |= info["contract_ids"]
            wa_ids |= info["wa_ids"]
            received = received or info["received"]

        if request and request.state != "approved":
            stage = REQUEST_STATE_STAGE.get(request.state, "draft")
        elif actual > 0.005 or move_ids:
            stage = "disbursed"
        elif received or wa_ids:
            stage = "acceptance"
        elif po_ids or contract_ids:
            stage = "contract"
        elif pr_ids:
            stage = "procurement"
        else:
            stage = "approved"

        if request and request.state == "rejected":
            decision = "rejected"
        elif request and request.state == "approved":
            decision = "reduced" if approved + 0.5 < requested else "full"
        elif not request:
            decision = "full"
        else:
            decision = "pending"

        category, name = self._item_category(section, request, req_line, blines)
        approved_at = request.approved_date or request.write_date if request else False
        age_text = (req_line.current_age_year or "").strip() if req_line else ""
        request_kind = req_line.request_kind if req_line else False
        if req_line and not request_kind:
            if req_line.qty_replacement:
                request_kind = "replace"
            elif req_line.qty_new_purchase:
                request_kind = "new"
            elif req_line.qty_addition:
                request_kind = "expand"
        unit_price = req_line.unit_price if req_line else 0.0
        first_line = blines[:1]
        multiyear = first_line.multiyear_line_id.multiyear_id if first_line and first_line.multiyear_line_id else False
        if request:
            request_name = request.name
        elif multiyear:
            request_name = _("งบผูกพัน %s") % multiyear.name
        else:
            request_name = _("ตั้งตรงในแผนงบประมาณ")
        construction_location = (
            (req_line.construction_location if req_line else "")
            or (multiyear.construction_location if multiyear else "")
            or (multiyear.request_line_id.construction_location if multiyear and multiyear.request_line_id else "")
        )
        return {
            "key": f"{request.id if request else 0}-{req_line.id if req_line else blines[:1].id}",
            "request_id": request.id if request else (multiyear.request_id.id if multiyear and multiyear.request_id else 0),
            "request_name": request_name,
            "request_line_id": req_line.id if req_line else 0,
            "plan_type": request.plan_type if request else "in_plan",
            "department_id": department.id if department else 0,
            "department": department.display_name if department else _("ไม่ระบุหน่วยงาน"),
            "fund_id": fund.id if fund else 0,
            "fund": fund.name if fund else _("ไม่ระบุแหล่งเงิน"),
            "section": section,
            "section_label": SECTION_LABEL.get(section, section),
            "category": category,
            "name": name,
            "priority": request.priority_level if request else "",
            "priority_label": dict(request._fields["priority_level"].selection).get(request.priority_level, "") if request else "",
            "strategy": request.strategy_id.display_name if request and request.strategy_id else "",
            "request_kind": request_kind or "",
            "age_text": age_text,
            "quantity": (req_line.requested_quantity or req_line.quantity) if req_line else 0.0,
            "unit_price": unit_price,
            "construction_location": construction_location,
            "stage": stage,
            "stage_label": STAGE_LABEL[stage],
            "decision": decision,
            "requested": requested,
            "approved": approved,
            "reserved": reserved,
            "committed": committed,
            "actual": actual,
            "remaining": approved - committed - actual,
            "actual_pct": self._pct(actual, approved),
            "monthly": monthly,
            "approved_at": fields.Datetime.to_string(approved_at) if approved_at else "",
            "docs": {
                "purchase.request": sorted(pr_req_ids),
                "purchase.order": sorted(po_ids),
                "purchase.contract": sorted(contract_ids),
                "work.acceptance": sorted(wa_ids),
                "account.move": sorted(move_ids),
            },
            "budget_line_ids": blines.ids,
        }

    @api.model
    def _item_section(self, request, req_line, blines, Budget):
        section = (req_line.section_key if req_line else False) or (request.form_section_key if request else False)
        if section in SECTION_LABEL:
            return section
        if blines:
            first_line = blines[:1]
            my_req_line = first_line.multiyear_line_id.multiyear_id.request_line_id if first_line.multiyear_line_id else False
            if my_req_line and my_req_line.section_key in SECTION_LABEL:
                return my_req_line.section_key
            post_section = getattr(first_line.general_budget_id, "section_key", False)
            if post_section in SECTION_LABEL:
                return post_section
            type_key, _label = Budget._expense_type_meta(first_line)
            return {
                "operating": "material",
                "personnel": "material",
                "asset": "asset",
                "construction": "construction",
            }.get(type_key, "project")
        return "project"

    @api.model
    def _item_category(self, section, request, req_line, blines):
        line = blines[:1]
        multiyear = line.multiyear_line_id.multiyear_id if line and line.multiyear_line_id else False
        if section in ("material", "service"):
            group = (req_line.budget_group_id if req_line else False) or line.budget_group_id
            sub = (req_line.material_sub_type_id if req_line else False) or line.material_sub_type_id
            default = _("ใช้สอยอื่น ๆ") if section == "service" else _("วัสดุอื่น ๆ")
            category = group.name if group else default
            name = (sub.name if sub else "") or (req_line.item_name if req_line else "") or line.general_budget_id.name or category
            return category, name
        if section == "asset":
            categ = req_line.asset_categ_id if req_line else False
            category = categ.display_name if categ else (line.general_budget_id.name or _("ครุภัณฑ์อื่น ๆ"))
            product = req_line.asset_product_id if req_line else False
            name = (req_line.item_name if req_line else "") or (product.display_name if product else "") or category
            return category, name.strip()
        post = (req_line.budget_post_id if req_line else False) or line.general_budget_id
        category = post.name if post else SECTION_LABEL.get(section, "")
        name = (
            (req_line.item_name if req_line else "")
            or (multiyear.project_name if multiyear else "")
            or (request.name if request else "")
            or category
        ).strip()
        return category, name

    @api.model
    def _downstream(self, budget_lines, ctx):
        """Reservation, commitment, receipts and disbursement for each budget line."""
        result = {}
        if not budget_lines:
            return result
        for line in budget_lines:
            result[line.id] = {
                "reserved": 0.0,
                "committed": 0.0,
                "actual": 0.0,
                "monthly": [0.0] * 12,
                "pr_ids": set(),
                "pr_request_ids": set(),
                "po_ids": set(),
                "move_ids": set(),
                "contract_ids": set(),
                "wa_ids": set(),
                "received": False,
            }
            info = result[line.id]
            date_from = max(line.date_from, ctx["period_start"]) if line.date_from else ctx["period_start"]
            date_to = min(line.date_to, ctx["as_of"]) if line.date_to else ctx["as_of"]
            if date_from <= date_to:
                for month, amount in line._vpk_analytic_amount_rows(date_from, date_to, by_month=True):
                    index = self.env["budget.budget"]._month_index(month, ctx["period_start"])
                    if index is not None:
                        info["monthly"][index] += -amount
                        info["actual"] += -amount

        env = self.env
        if "purchase.request.line" in env:
            pr_lines = env["purchase.request.line"].sudo().search(
                [("budget_line_id", "in", budget_lines.ids), ("cancelled", "=", False)]
            )
            for pr_line in pr_lines:
                request = pr_line.request_id
                if not request or request.state in ("rejected", "cancel", "cancelled"):
                    continue
                info = result[pr_line.budget_line_id.id]
                info["reserved"] += pr_line._get_budget_effective_reserved_amount_company()
                info["pr_ids"].add(pr_line.id)
                info["pr_request_ids"].add(request.id)

        po_lines = env["purchase.order.line"].sudo().search(
            [("budget_line_id", "in", budget_lines.ids), ("order_id.state", "!=", "cancel")]
        )
        order_ids = set()
        for po_line in po_lines:
            info = result[po_line.budget_line_id.id]
            order = po_line.order_id
            approve_date = order.date_approve or order.date_order
            if approve_date and approve_date.date() > ctx["as_of"]:
                continue
            info["po_ids"].add(order.id)
            order_ids.add(order.id)
            if order.state in ("purchase", "done"):
                info["committed"] += po_line._get_budget_open_committed_amount_company()
                if po_line.qty_received:
                    info["received"] = True
            if "contract_id" in order._fields and order.contract_id:
                info["contract_ids"].add(order.contract_id.id)

        if order_ids and "work.acceptance" in env:
            acceptances = env["work.acceptance"].sudo().search(
                [("purchase_id", "in", list(order_ids)), ("state", "!=", "cancel")]
            )
            by_order = defaultdict(set)
            for acceptance in acceptances:
                by_order[acceptance.purchase_id.id].add(acceptance.id)
            for info in result.values():
                for order_id in info["po_ids"]:
                    info["wa_ids"] |= by_order.get(order_id, set())

        move_lines = env["account.move.line"].sudo().search(
            [
                ("budget_line_id", "in", budget_lines.ids),
                ("parent_state", "=", "posted"),
                ("date", "<=", ctx["as_of"]),
            ]
        )
        for move_line in move_lines:
            result[move_line.budget_line_id.id]["move_ids"].add(move_line.move_id.id)
        return result

    # ------------------------------------------------------------------
    # Filters
    # ------------------------------------------------------------------
    @api.model
    def _apply_item_filters(self, items, ctx):
        visible = []
        for item in items:
            if ctx["department_ids"] is not None and item["department_id"] not in ctx["department_ids"]:
                continue
            if ctx["section"] and item["section"] != ctx["section"]:
                continue
            if ctx["fund_source_id"] and item["fund_id"] != ctx["fund_source_id"]:
                continue
            if ctx["stage"] and item["stage"] != ctx["stage"]:
                continue
            visible.append(item)
        return visible

    # ------------------------------------------------------------------
    # Payload
    # ------------------------------------------------------------------
    @api.model
    def _build_payload(self, ctx, all_items, items):
        kpi = self._kpi(ctx, items)
        Account = self.env["account.analytic.account"].sudo()
        payload = {
            "fiscal_year": ctx["fiscal_year"],
            "year_options": ctx["year_options"],
            "budget_id": ctx["budget_id"],
            "budget_options": ctx["budget_options"],
            "quarter": ctx["quarter"],
            "as_of": fields.Date.to_string(ctx["as_of"]),
            "as_of_label": self._as_of_label(ctx),
            "months_elapsed": ctx["months_elapsed"],
            "month_labels": FY_MONTHS,
            "targets": ctx["targets"],
            "high_value": ctx["high_value"],
            "can_see_all": ctx["scope_ids"] is None,
            "filters": {
                "department_id": ctx["department_id"],
                "section": ctx["section"],
                "fund_source_id": ctx["fund_source_id"],
                "stage": ctx["stage"],
                "level": ctx["level"],
            },
            "options": {
                "departments": self._department_options(ctx, all_items, Account),
                "sections": [{"key": key, "name": label, "color": color} for key, label, color in SECTIONS],
                "funds": self._fund_options(all_items),
                "stages": [{"key": key, "name": label} for key, label in STAGES],
                "levels": [{"key": key, "name": label} for key, label in LEVELS],
            },
            "filter_label": self._filter_label(ctx, all_items),
            "kpi": kpi,
            "funnel": self._funnel(kpi),
            "scurve": self._scurve(ctx, items),
            "pipeline": self._pipeline(items),
            "decisions": self._decisions(items),
            "funds": self._fund_breakdown(items),
            "exceptions": self._exceptions(ctx, items),
            "departments": self._departments(ctx, items, Account),
            "types": self._types(ctx, items),
            "items": items,
        }
        return payload

    @api.model
    def _pct(self, part, whole):
        return (part / whole * 100.0) if whole else 0.0

    @api.model
    def _target_at(self, ctx, months):
        """Cumulative target %, linear inside each quarter."""
        targets = ctx["targets"]
        months = max(0, min(months, 12))
        quarter = min((months - 1) // 3, 3) if months else 0
        start_pct = targets[quarter - 1] if quarter else 0.0
        end_pct = targets[quarter]
        within = months - quarter * 3
        return start_pct + (end_pct - start_pct) * within / 3.0

    @api.model
    def _tone(self, actual_pct, target_pct):
        if actual_pct >= target_pct - 0.05:
            return "ok"
        if actual_pct >= target_pct - 10.0:
            return "warn"
        return "danger"

    @api.model
    def _as_of_label(self, ctx):
        as_of = ctx["as_of"]
        quarter_label = f" · ไตรมาส {ctx['quarter']}" if ctx["quarter"] else ""
        return (
            f"ข้อมูล ณ {as_of.day} {TH_MONTHS_FULL[as_of.month - 1]} {as_of.year + 543}"
            f" · เดือนที่ {ctx['months_elapsed']} จาก 12{quarter_label}"
        )

    @api.model
    def _filter_label(self, ctx, items):
        parts = [f"ปีงบประมาณ {ctx['fiscal_year']}"]
        if ctx["budget_id"]:
            parts.append(ctx["budgets"].name)
        if ctx["quarter"]:
            parts.append(f"ไตรมาส {ctx['quarter']}")
        if ctx["department_id"]:
            account = self.env["account.analytic.account"].sudo().browse(ctx["department_id"])
            parts.append(account.display_name)
        if ctx["section"]:
            parts.append(SECTION_LABEL.get(ctx["section"], ctx["section"]))
        if ctx["fund_source_id"]:
            fund = self.env["vpk.budget.fund.source"].sudo().browse(ctx["fund_source_id"])
            parts.append(fund.name)
        if ctx["stage"]:
            parts.append(STAGE_LABEL.get(ctx["stage"], ctx["stage"]))
        return " · ".join(parts)

    @api.model
    def _department_options(self, ctx, items, Account):
        ids = {item["department_id"] for item in items if item["department_id"]}
        accounts = Account.browse(list(ids))
        for account in list(accounts):
            parent = account.vpk_budget_parent_id
            seen = set()
            while parent and parent.id not in seen:
                seen.add(parent.id)
                if self._department_allowed(ctx, parent.id):
                    accounts |= parent
                parent = parent.vpk_budget_parent_id
        by_parent = defaultdict(list)
        account_ids = set(accounts.ids)
        for account in accounts.sorted(lambda acc: acc.display_name or ""):
            parent_id = account.vpk_budget_parent_id.id if account.vpk_budget_parent_id.id in account_ids else 0
            by_parent[parent_id].append(account)
        options = [{"id": 0, "name": "ทุกหน่วยงาน", "depth": 0}]

        def walk(parent_id, depth, guard):
            for account in by_parent.get(parent_id, []):
                if account.id in guard:
                    continue
                options.append({"id": account.id, "name": account.display_name, "depth": depth})
                walk(account.id, depth + 1, guard | {account.id})

        walk(0, 0, set())
        return options

    @api.model
    def _fund_options(self, items):
        seen = {}
        for item in items:
            if item["fund_id"]:
                seen[item["fund_id"]] = item["fund"]
        return [{"id": 0, "name": "ทุกแหล่งเงิน"}] + [
            {"id": key, "name": name} for key, name in sorted(seen.items(), key=lambda kv: kv[1])
        ]

    @api.model
    def _sum(self, items):
        totals = {"requested": 0.0, "approved": 0.0, "reserved": 0.0, "committed": 0.0, "actual": 0.0, "count": 0}
        for item in items:
            for key in ("requested", "approved", "reserved", "committed", "actual"):
                totals[key] += item[key]
            totals["count"] += 1
        totals["remaining"] = totals["approved"] - totals["committed"] - totals["actual"]
        totals["approve_pct"] = self._pct(totals["approved"], totals["requested"])
        totals["actual_pct"] = self._pct(totals["actual"], totals["approved"])
        totals["committed_pct"] = self._pct(totals["committed"], totals["approved"])
        return totals

    @api.model
    def _kpi(self, ctx, items):
        totals = self._sum(items)
        target_pct = self._target_at(ctx, ctx["months_elapsed"])
        quarter = ctx["quarter"] or min((ctx["months_elapsed"] - 1) // 3 + 1, 4)
        totals.update(
            {
                "target_pct": target_pct,
                "quarter_target_pct": ctx["targets"][quarter - 1],
                "quarter_no": quarter,
                "tone": self._tone(totals["actual_pct"], target_pct),
                "gap_pct": totals["actual_pct"] - target_pct,
                "remaining_after_reserve": totals["remaining"] - totals["reserved"],
                "request_count": len({item["request_id"] for item in items if item["request_id"]}),
            }
        )
        return totals

    @api.model
    def _funnel(self, kpi):
        engaged = kpi["committed"] + kpi["actual"]
        steps = [
            {"key": "requested", "label": "ขอตั้ง", "amount": kpi["requested"]},
            {"key": "approved", "label": "อนุมัติ", "amount": kpi["approved"]},
            {"key": "engaged", "label": "ก่อหนี้แล้ว (ผูกพัน + เบิกจ่าย)", "amount": engaged},
            {"key": "actual", "label": "เบิกจ่าย", "amount": kpi["actual"]},
        ]
        gaps = [
            {"label": "ปรับลด / ไม่อนุมัติ", "amount": max(kpi["requested"] - kpi["approved"], 0.0)},
            {"label": "ยังไม่ก่อหนี้", "amount": max(kpi["approved"] - engaged, 0.0)},
            {"label": "ผูกพันรอเบิกจ่าย", "amount": kpi["committed"]},
        ]
        base = kpi["requested"] or kpi["approved"] or 1.0
        for step in steps:
            step["pct_of_base"] = self._pct(step["amount"], base)
        return {"steps": steps, "gaps": gaps}

    @api.model
    def _scurve(self, ctx, items):
        approved = sum(item["approved"] for item in items)
        monthly = [0.0] * 12
        for item in items:
            for index, amount in enumerate(item["monthly"]):
                monthly[index] += amount
        actual_points, plan_points = [], []
        running = 0.0
        for index in range(12):
            running += monthly[index]
            actual_points.append(running if index < ctx["months_elapsed"] else None)
            plan_points.append(approved * self._target_at(ctx, index + 1) / 100.0)
        prior_points = self._prior_year_curve(ctx)
        return {
            "labels": FY_MONTHS,
            "actual": actual_points,
            "plan": plan_points,
            "prior": prior_points,
            "monthly": monthly,
            "approved": approved,
        }

    @api.model
    def _prior_year_curve(self, ctx):
        try:
            prior_year = str(int(ctx["fiscal_year"]) - 1)
        except (TypeError, ValueError):
            return []
        Budget = self.env["budget.budget"]
        _fy, _options, budgets = Budget._get_fiscal_year_budgets(prior_year)
        if ctx["budget_id"]:
            selected_name = ctx["budgets"].name
            same_name = budgets.filtered(lambda b: b.name == selected_name)
            budgets = same_name or budgets
        lines = budgets.sudo().mapped("budget_line")
        if ctx["department_ids"] is not None:
            lines = lines.filtered(lambda l: l.analytic_account_id.id in ctx["department_ids"])
        if ctx["scope_ids"] is not None:
            lines = lines.filtered(lambda l: l.analytic_account_id.id in ctx["scope_ids"])
        if ctx["fund_source_id"]:
            lines = lines.filtered(lambda l: l.fund_source_id.id == ctx["fund_source_id"])
        if not lines:
            return []
        start, end = Budget._overview_period(prior_year, budgets)
        monthly = Budget._monthly_actual(lines, start, end)
        points, running = [], 0.0
        for amount in monthly:
            running += amount
            points.append(running)
        return points if running else []

    @api.model
    def _pipeline(self, items):
        buckets = {key: {"key": key, "label": label, "count": 0, "amount": 0.0} for key, label in STAGES}
        for item in items:
            bucket = buckets[item["stage"]]
            bucket["count"] += 1
            bucket["amount"] += item["approved"] or item["requested"]
        return list(buckets.values())

    @api.model
    def _decisions(self, items):
        labels = {"full": "อนุมัติเต็มวงเงิน", "reduced": "ปรับลด", "rejected": "ไม่อนุมัติ", "pending": "รอพิจารณา"}
        result = {key: {"key": key, "label": label, "count": 0, "requested": 0.0, "approved": 0.0} for key, label in labels.items()}
        for item in items:
            bucket = result[item["decision"]]
            bucket["count"] += 1
            bucket["requested"] += item["requested"]
            bucket["approved"] += item["approved"]
        return list(result.values())

    @api.model
    def _fund_breakdown(self, items):
        funds = {}
        for item in items:
            bucket = funds.setdefault(item["fund_id"], {"id": item["fund_id"], "name": item["fund"], "requested": 0.0, "approved": 0.0, "actual": 0.0})
            bucket["requested"] += item["requested"]
            bucket["approved"] += item["approved"]
            bucket["actual"] += item["actual"]
        rows = sorted(funds.values(), key=lambda row: row["approved"] or row["requested"], reverse=True)
        total = sum(row["approved"] or row["requested"] for row in rows) or 1.0
        for index, row in enumerate(rows):
            row["color"] = FUND_COLORS[index % len(FUND_COLORS)]
            row["share_pct"] = self._pct(row["approved"] or row["requested"], total)
        return rows

    # ------------------------------------------------------------------
    # Exceptions
    # ------------------------------------------------------------------
    @api.model
    def _exceptions(self, ctx, items):
        groups = []
        today = ctx["today"]

        idle = []
        for item in items:
            if item["stage"] != "approved" or not item["approved_at"] or item["approved"] <= 0:
                continue
            approved_at = fields.Datetime.to_datetime(item["approved_at"]).date()
            days = (today - approved_at).days
            if days > ctx["idle_days"]:
                idle.append(
                    {
                        "title": f"{item['name']} ({item['department']})",
                        "detail": f"อนุมัติแล้ว {days} วัน ยังไม่มีใบขอซื้อ · {item['request_name']}",
                        "amount": item["approved"],
                        "item_key": item["key"],
                        "tone": "danger" if days > ctx["idle_days"] * 2 else "warn",
                    }
                )
        groups.append(
            {
                "key": "idle",
                "title": f"อนุมัติแล้วแต่ยังไม่เริ่มจัดซื้อเกิน {ctx['idle_days']} วัน",
                "entries": sorted(idle, key=lambda e: -e["amount"]),
            }
        )

        groups.append(
            {
                "key": "contract",
                "title": f"สัญญา / PO ใกล้ครบกำหนดส่งมอบ ({ctx['contract_days']} วัน) หรือเลยกำหนด",
                "entries": self._contract_exceptions(ctx, items),
            }
        )

        risk = []
        if ctx["months_elapsed"] >= 7:
            for item in items:
                if item["approved"] <= 0:
                    continue
                uncommitted = item["approved"] - item["committed"] - item["actual"] - item["reserved"]
                if uncommitted > 0.5 and item["stage"] in ("approved", "procurement"):
                    risk.append(
                        {
                            "title": f"{item['name']} ({item['department']})",
                            "detail": "ยังไม่ก่อหนี้ผูกพัน เสี่ยงงบตกพับเมื่อสิ้นปีงบประมาณ",
                            "amount": uncommitted,
                            "item_key": item["key"],
                            "tone": "danger" if ctx["months_elapsed"] >= 10 else "warn",
                        }
                    )
                elif item["committed"] > 0.5 and ctx["months_elapsed"] >= 10:
                    risk.append(
                        {
                            "title": f"{item['name']} ({item['department']})",
                            "detail": "ผูกพันแล้วยังเบิกจ่ายไม่ครบ อาจต้องขอกันเงินไว้เบิกเหลื่อมปี",
                            "amount": item["committed"],
                            "item_key": item["key"],
                            "tone": "warn",
                        }
                    )
        groups.append(
            {
                "key": "lapse",
                "title": "เสี่ยงต้องกันเงินเหลื่อมปี หรือเสี่ยงตกพับ (ไตรมาส 3–4)",
                "entries": sorted(risk, key=lambda e: -e["amount"]),
            }
        )

        by_department = defaultdict(lambda: {"approved": 0.0, "used": 0.0, "off_plan": set(), "name": ""})
        for item in items:
            bucket = by_department[item["department_id"]]
            bucket["name"] = item["department"]
            bucket["approved"] += item["approved"]
            bucket["used"] += item["committed"] + item["actual"] + item["reserved"]
            if item["plan_type"] == "off_plan" and item["request_id"]:
                bucket["off_plan"].add(item["request_id"])
        over = []
        for dept_id, bucket in by_department.items():
            if bucket["used"] > bucket["approved"] + 0.5:
                over.append(
                    {
                        "title": bucket["name"],
                        "detail": "จอง / ผูกพัน / เบิกจ่ายรวมเกินวงเงินอนุมัติ",
                        "amount": bucket["used"] - bucket["approved"],
                        "department_id": dept_id,
                        "tone": "danger",
                    }
                )
            if len(bucket["off_plan"]) >= 2:
                over.append(
                    {
                        "title": bucket["name"],
                        "detail": f"ขอตั้งงบนอกแผน / ขอเปลี่ยนแปลง {len(bucket['off_plan'])} ครั้งในปีนี้",
                        "amount": 0.0,
                        "department_id": dept_id,
                        "tone": "warn",
                    }
                )
        groups.append(
            {
                "key": "over",
                "title": "หน่วยงานใช้เกินวงเงินอนุมัติ หรือขอเปลี่ยนแปลงงบบ่อย",
                "entries": sorted(over, key=lambda e: -e["amount"]),
            }
        )
        return groups

    @api.model
    def _contract_exceptions(self, ctx, items):
        order_ids = set()
        item_by_order = {}
        for item in items:
            for order_id in item["docs"]["purchase.order"]:
                order_ids.add(order_id)
                item_by_order.setdefault(order_id, item)
        if not order_ids:
            return []
        today = ctx["today"]
        horizon = today + timedelta(days=ctx["contract_days"])
        entries = []
        orders = self.env["purchase.order"].sudo().browse(list(order_ids)).filtered(
            lambda o: o.state in ("purchase", "done")
        )
        seen_contracts = set()
        for order in orders:
            pending = any(line.qty_received < line.product_qty for line in order.order_line if not line.display_type)
            if not pending:
                continue
            contract = order.contract_id if "contract_id" in order._fields else False
            if contract and contract.state == "confirmed":
                if contract.id in seen_contracts:
                    continue
                seen_contracts.add(contract.id)
                due = contract.delivery_due_date or contract.date_end
                label = contract.display_name
            else:
                due = order.date_planned.date() if order.date_planned else False
                label = order.name
            if not due or due > horizon:
                continue
            item = item_by_order.get(order.id)
            overdue = due < today
            days = (today - due).days if overdue else (due - today).days
            entries.append(
                {
                    "title": f"{label} · {order.partner_id.display_name}",
                    "detail": (f"เลยกำหนดส่งมอบ {days} วัน" if overdue else f"ครบกำหนดส่งมอบในอีก {days} วัน")
                    + (f" · {item['department']}" if item else ""),
                    "amount": order.amount_total,
                    "res_model": "purchase.contract" if contract else "purchase.order",
                    "res_id": contract.id if contract else order.id,
                    "tone": "danger" if overdue else "warn",
                }
            )
        return sorted(entries, key=lambda e: (e["tone"] != "danger", -e["amount"]))

    # ------------------------------------------------------------------
    # Department tab
    # ------------------------------------------------------------------
    @api.model
    def _departments(self, ctx, items, Account):
        level = ctx["level"]
        level_label = dict(LEVELS)
        groups = {}
        for item in items:
            account = Account.browse(item["department_id"]) if item["department_id"] else Account
            target = account._vpk_budget_ancestor(level) if account and level != "unit" else account
            key = target.id if target else 0
            bucket = groups.setdefault(
                key,
                {
                    "id": key,
                    "name": target.display_name if target else _("ไม่ระบุหน่วยงาน"),
                    "level_label": level_label.get(target.vpk_budget_level, "") if target else "",
                    "items": [],
                },
            )
            bucket["items"].append(item)
        target_pct = self._target_at(ctx, ctx["months_elapsed"])
        rows = []
        months = ctx["months_elapsed"]
        for bucket in groups.values():
            totals = self._sum(bucket["items"])
            monthly = [0.0] * 12
            for item in bucket["items"]:
                for index, amount in enumerate(item["monthly"]):
                    monthly[index] += amount
            late_share = self._pct(sum(monthly[9:12]), sum(monthly)) if sum(monthly) else 0.0
            rows.append(
                {
                    "id": bucket["id"],
                    "name": bucket["name"],
                    "level_label": bucket["level_label"],
                    **totals,
                    "tone": self._tone(totals["actual_pct"], target_pct) if totals["approved"] else "mute",
                    "monthly": monthly,
                    "late_share": late_share,
                    "item_keys": [item["key"] for item in bucket["items"]],
                }
            )
        rows.sort(key=lambda row: row["approved"] or row["requested"], reverse=True)
        heat_max = max((max(row["monthly"]) for row in rows), default=0.0) or 1.0
        return {
            "rows": rows,
            "target_pct": target_pct,
            "heat_max": heat_max,
            "months_elapsed": months,
        }

    # ------------------------------------------------------------------
    # Budget type tab
    # ------------------------------------------------------------------
    @api.model
    def _types(self, ctx, items):
        rows = []
        by_section = defaultdict(list)
        for item in items:
            by_section[item["section"]].append(item)
        for key, label, color in SECTIONS:
            totals = self._sum(by_section.get(key, []))
            rows.append({"key": key, "name": label, "color": color, **totals})

        treemap = []
        for key, label, color in SECTIONS:
            section_items = by_section.get(key, [])
            value = sum(item["approved"] or item["requested"] for item in section_items)
            if not value:
                continue
            categories = defaultdict(list)
            for item in section_items:
                categories[item["category"] or label].append(item)
            category_rows = []
            for name, cat_items in categories.items():
                cat_value = sum(i["approved"] or i["requested"] for i in cat_items)
                if not cat_value:
                    continue
                leaves = sorted(
                    (
                        {"name": i["name"], "value": i["approved"] or i["requested"], "key": i["key"]}
                        for i in cat_items
                        if (i["approved"] or i["requested"])
                    ),
                    key=lambda leaf: -leaf["value"],
                )
                category_rows.append({"name": name, "value": cat_value, "leaves": leaves[:8], "more": max(len(leaves) - 8, 0)})
            category_rows.sort(key=lambda row: -row["value"])
            treemap.append({"key": key, "name": label, "color": color, "value": value, "categories": category_rows})

        departments = {}
        for item in items:
            dept = departments.setdefault(item["department_id"], {"id": item["department_id"], "name": item["department"], "cells": defaultdict(float), "total": 0.0})
            amount = item["approved"] or item["requested"]
            dept["cells"][item["section"]] += amount
            dept["total"] += amount
        matrix_rows = sorted(departments.values(), key=lambda d: -d["total"])
        matrix_max = max((max(d["cells"].values(), default=0.0) for d in matrix_rows), default=0.0) or 1.0
        matrix = [
            {"id": d["id"], "name": d["name"], "total": d["total"], "cells": [d["cells"].get(key, 0.0) for key, _l, _c in SECTIONS]}
            for d in matrix_rows
        ]

        return {
            "rows": rows,
            "treemap": treemap,
            "matrix": {"rows": matrix, "max": matrix_max},
            "material": self._material_detail(ctx, by_section.get("material", [])),
            "asset": self._asset_detail(ctx, by_section.get("asset", [])),
            "construction": self._construction_detail(ctx, by_section.get("construction", [])),
            "project": self._project_detail(by_section.get("project", [])),
        }

    @api.model
    def _material_detail(self, ctx, items):
        approved = sum(item["approved"] for item in items)
        monthly = [0.0] * 12
        for item in items:
            for index, amount in enumerate(item["monthly"]):
                monthly[index] += amount
        plan = approved / 12.0 if approved else 0.0
        categories = defaultdict(lambda: {"approved": 0.0, "actual": 0.0, "committed": 0.0})
        for item in items:
            bucket = categories[item["category"]]
            bucket["approved"] += item["approved"]
            bucket["actual"] += item["actual"]
            bucket["committed"] += item["committed"]
        rows = [
            {"name": name, **vals, "actual_pct": self._pct(vals["actual"], vals["approved"])}
            for name, vals in sorted(categories.items(), key=lambda kv: -kv[1]["approved"])
        ]
        stock = self._material_stock_by_category(items)
        for row in rows:
            row["stock_value"] = stock.get(row["name"], 0.0)
        elapsed = ctx["months_elapsed"]
        return {
            "monthly": monthly,
            "plan_monthly": plan,
            "avg_monthly": sum(monthly[:elapsed]) / elapsed if elapsed else 0.0,
            "categories": rows,
        }

    @api.model
    def _material_stock_by_category(self, items):
        if "stock.quant" not in self.env:
            return {}
        names = {item["category"] for item in items if item["category"]}
        groups = self.env["vpk.budget.group"].sudo().search([("name", "in", list(names))])
        result = {}
        Quant = self.env["stock.quant"].sudo()
        for group in groups.filtered("product_categ_id"):
            quants = Quant.search(
                [
                    ("location_id.usage", "=", "internal"),
                    ("product_id.categ_id", "child_of", group.product_categ_id.id),
                ]
            )
            result[group.name] = sum(q.quantity * q.product_id.standard_price for q in quants)
        return result

    @api.model
    def _asset_detail(self, ctx, items):
        kinds = {
            "replace": "ทดแทน",
            "new": "จัดใหม่",
            "expand": "ขยายบริการ",
            "adequacy": "ให้เพียงพอ",
            "": "ไม่ระบุ",
        }
        split = {key: {"key": key, "label": label, "count": 0, "requested": 0.0, "approved": 0.0} for key, label in kinds.items()}
        ages = []
        for item in items:
            bucket = split.get(item["request_kind"] or "", split[""])
            bucket["count"] += 1
            bucket["requested"] += item["requested"]
            bucket["approved"] += item["approved"]
            if item["request_kind"] == "replace":
                digits = "".join(ch if ch.isdigit() or ch == "." else " " for ch in item["age_text"]).split()
                if digits:
                    try:
                        ages.append(float(digits[0]))
                    except ValueError:
                        pass
        high_value = [
            {
                "key": item["key"],
                "name": item["name"],
                "department": item["department"],
                "unit_price": item["unit_price"],
                "approved": item["approved"],
                "stage_label": item["stage_label"],
            }
            for item in items
            if item["unit_price"] >= ctx["high_value"]
        ]
        rows = sorted(items, key=lambda i: -(i["approved"] or i["requested"]))
        return {
            "split": [row for row in split.values() if row["count"]],
            "avg_age": sum(ages) / len(ages) if ages else 0.0,
            "age_count": len(ages),
            "high_value": sorted(high_value, key=lambda r: -r["unit_price"]),
            "item_keys": [item["key"] for item in rows[:30]],
        }

    @api.model
    def _construction_detail(self, ctx, items):
        rows = []
        contract_model = "purchase.contract" in self.env
        for item in sorted(items, key=lambda i: -(i["approved"] or i["requested"])):
            contract_end = ""
            contract_name = ""
            if contract_model and item["docs"]["purchase.contract"]:
                contract = self.env["purchase.contract"].sudo().browse(item["docs"]["purchase.contract"][0])
                contract_name = contract.display_name
                end = contract.date_end or contract.delivery_due_date
                contract_end = fields.Date.to_string(end) if end else ""
            rows.append(
                {
                    "key": item["key"],
                    "name": item["name"],
                    "location": item["construction_location"] or "",
                    "department": item["department"],
                    "approved": item["approved"],
                    "committed": item["committed"],
                    "actual": item["actual"],
                    "paid_pct": self._pct(item["actual"], item["approved"]),
                    "contract": contract_name,
                    "contract_end": contract_end,
                    "stage_label": item["stage_label"],
                }
            )
        return {"rows": rows}

    @api.model
    def _project_detail(self, items):
        rows = [
            {
                "key": item["key"],
                "name": item["name"],
                "department": item["department"],
                "strategy": item["strategy"],
                "approved": item["approved"],
                "actual": item["actual"],
                "actual_pct": item["actual_pct"],
                "stage_label": item["stage_label"],
            }
            for item in sorted(items, key=lambda i: -(i["approved"] or i["requested"]))
        ]
        return {"rows": rows}
