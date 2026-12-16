import base64
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .budget_budget import TH_MONTHS

SUPPLY_SECTIONS = ("material", "service")
SUPPLY_LINE_TYPES = ("supplies_budget", "service_budget")


class DepartmentalBudgetRequest(models.Model):
    _name = "departmental.budget.request"
    _description = "Departmental Budget Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="เลขที่เอกสาร",
        required=True,
        default=lambda self: _("New"),
        copy=False,
        tracking=True,
    )
    request_date = fields.Date(
        string="วันที่ขอ",
        default=fields.Date.context_today,
        tracking=True,
    )
    fiscal_year = fields.Char(
        string="ปีงบประมาณ",
        required=True,
        default=lambda self: str(fields.Date.context_today(self).year + 543),
        tracking=True,
    )
    plan_type = fields.Selection(
        selection=[
            ("in_plan", "ในแผน"),
            ("off_plan", "นอกแผน"),
        ],
        string="ประเภทการตั้งงบประมาณ",
        default="in_plan",
        required=True,
        tracking=True,
        help="เลือก 'ในแผน' สำหรับการขอตั้งแผนงบประมาณประจำปีตามปกติ หรือเลือก 'นอกแผน' สำหรับการขอตั้งงบประมาณเพิ่มเติมเมื่องบประมาณที่ตั้งไว้ไม่เพียงพอ เพื่อขออนุมัติดำเนินการซื้อต่อไป",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
    )
    requester_id = fields.Many2one(
        comodel_name="res.users",
        string="ผู้ขอ",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    analytic_account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="หน่วยงาน / ศูนย์ต้นทุน",
        required=True,
        tracking=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    fund_source_id = fields.Many2one(
        comodel_name="vpk.budget.fund.source",
        string="แหล่งเงิน",
        required=True,
        tracking=True,
    )
    annual_budget_id = fields.Many2one(
        comodel_name="budget.budget",
        string="ชื่อแผนงบประมาณประจำปี",
        required=True,
        tracking=True,
        domain="[('company_id', '=', company_id)]",
    )
    form_type_id = fields.Many2one(
        comodel_name="vpk.budget.request.form.type",
        string="แบบฟอร์มคำของบ",
        required=True,
        tracking=True,
    )
    form_type_code = fields.Char(
        related="form_type_id.code",
        store=True,
        readonly=True,
    )
    show_asset_lines = fields.Boolean(compute="_compute_form_line_sections")
    show_material_lines = fields.Boolean(compute="_compute_form_line_sections")
    show_construction_lines = fields.Boolean(compute="_compute_form_line_sections")
    show_project_lines = fields.Boolean(compute="_compute_form_line_sections")
    form_section_key = fields.Char(
        string="กลุ่มแบบฟอร์ม",
        compute="_compute_form_section_key",
        store=True,
    )
    is_form_type_locked = fields.Boolean(compute="_compute_is_form_type_locked")
    budget_record_id = fields.Many2one(
        comodel_name="budget.budget",
        string="Created Budget",
        readonly=True,
        copy=False,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("submitted", "Submitted to Budget Unit"),
            ("received", "Received by Budget Unit"),
            ("review", "Under Internal Review"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="สถานะ",
        default="draft",
        tracking=True,
    )
    priority_level = fields.Selection(
        selection=[
            ("1", "จำเป็นเร่งด่วน"),
            ("2", "จำเป็น"),
            ("3", "ควรมี"),
        ],
        string="ลำดับความจำเป็น",
        default="2",
        tracking=True,
    )
    strategy_id = fields.Many2one(
        comodel_name="vpk.budget.strategy",
        string="ตอบยุทธศาสตร์",
        tracking=True,
    )
    can_edit_request_content = fields.Boolean(compute="_compute_edit_flags")
    can_edit_allocation = fields.Boolean(compute="_compute_edit_flags")
    submission_date = fields.Datetime(readonly=True, tracking=True)
    approved_date = fields.Datetime(string="วันที่อนุมัติ", readonly=True, copy=False, tracking=True)
    request_justification = fields.Text(
        string="เหตุผลประกอบคำขอตั้ง",
        tracking=True,
    )
    review_note = fields.Text(string="Review Note")
    total_amount = fields.Float(
        string="งบประมาณที่ขอ",
        digits=0,
        readonly=False,
        copy=False,
    )
    total_received_budget_amount = fields.Float(
        string="งบประมาณที่ได้รับ",
        digits=0,
        readonly=False,
        copy=False,
    )
    line_ids = fields.One2many(
        comodel_name="departmental.budget.request.line",
        inverse_name="request_id",
        copy=True,
    )
    asset_line_ids = fields.One2many(
        comodel_name="departmental.budget.request.line",
        inverse_name="request_id",
        domain=[("budget_type_id.section_key", "=", "asset")],
        copy=True,
    )
    material_line_ids = fields.One2many(
        comodel_name="departmental.budget.request.line",
        inverse_name="request_id",
        domain=[("budget_type_id.section_key", "in", SUPPLY_SECTIONS)],
        copy=True,
    )
    material_detail_ids = fields.One2many(
        comodel_name="departmental.budget.request.material.detail",
        inverse_name="request_id",
        string="รายละเอียดสินค้า",
        copy=True,
    )
    has_material_details = fields.Boolean(
        compute="_compute_material_detail_totals",
    )
    material_detail_total = fields.Float(
        string="รวมมูลค่ารายละเอียดสินค้า",
        compute="_compute_material_detail_totals",
        digits=0,
    )
    construction_line_ids = fields.One2many(
        comodel_name="departmental.budget.request.line",
        inverse_name="request_id",
        domain=[("budget_type_id.section_key", "=", "construction")],
        copy=True,
    )
    multiyear_ids = fields.One2many(
        comodel_name="vpk.budget.multiyear",
        inverse_name="request_id",
        string="ทะเบียนงบผูกพันข้ามปี",
        readonly=True,
    )
    multiyear_count = fields.Integer(
        string="จำนวนงบผูกพันข้ามปี",
        compute="_compute_multiyear_count",
    )
    project_line_ids = fields.One2many(
        comodel_name="departmental.budget.request.line",
        inverse_name="request_id",
        domain=[("budget_type_id.section_key", "=", "project")],
        copy=True,
    )
    material_sub_type_ids = fields.Many2many(
        comodel_name="vpk.budget.material.sub.type",
        relation="departmental_budget_request_material_sub_type_rel",
        column1="request_id",
        column2="material_sub_type_id",
        string="ประเภทวัสดุ",
        compute="_compute_material_sub_type_ids",
        store=True,
        readonly=True,
    )
    budget_group_ids = fields.Many2many(
        comodel_name="vpk.budget.group",
        relation="departmental_budget_request_budget_group_rel",
        column1="request_id",
        column2="budget_group_id",
        string="กลุ่มวัสดุ",
        compute="_compute_budget_group_ids",
        store=True,
        readonly=True,
    )
    load_budget_post_ids = fields.Many2many(
        comodel_name="account.budget.post",
        relation="departmental_budget_request_load_post_rel",
        column1="request_id",
        column2="budget_post_id",
        string="หมวดงบประมาณ",
        domain="[('id', 'in', allowed_budget_post_ids)]",
        copy=False,
        help="เลือกได้มากกว่า 1 หมวด ระบบจะโหลดรายการของทุกหมวดที่เลือก",
    )
    allowed_budget_post_ids = fields.Many2many(
        comodel_name="account.budget.post",
        string="หมวดงบประมาณที่เลือกได้",
        compute="_compute_allowed_budget_post_ids",
    )
    load_budget_post_id = fields.Many2one(
        comodel_name="account.budget.post",
        string="หมวดงบประมาณ",
        compute="_compute_load_budget_post_id",
        help="มีค่าเมื่อเลือกหมวดงบประมาณไว้หมวดเดียว ใช้เป็นค่าเริ่มต้นของรายการใหม่",
    )
    load_budget_post_count = fields.Integer(
        compute="_compute_load_budget_post_id",
    )
    load_budget_group_id = fields.Many2one(
        comodel_name="vpk.budget.group",
        string="กลุ่มวัสดุ",
        copy=False,
    )
    load_material_sub_type_id = fields.Many2one(
        comodel_name="vpk.budget.material.sub.type",
        string="ประเภทวัสดุ",
        domain="[('budget_group_id', '=', load_budget_group_id)]",
        copy=False,
    )
    asset_type_ids = fields.Many2many(
        comodel_name="vpk.budget.asset.type",
        relation="departmental_budget_request_asset_type_rel",
        column1="request_id",
        column2="asset_type_id",
        string="ประเภทครุภัณฑ์",
        compute="_compute_asset_header_fields",
        store=True,
        readonly=True,
    )
    asset_category_ids = fields.Many2many(
        comodel_name="vpk.budget.asset.category",
        relation="departmental_budget_request_asset_category_rel",
        column1="request_id",
        column2="asset_category_id",
        string="กลุ่มครุภัณฑ์",
        compute="_compute_asset_header_fields",
        store=True,
        readonly=True,
    )
    usage_history_year_y1 = fields.Char(compute="_compute_usage_history_years")
    usage_history_year_y2 = fields.Char(compute="_compute_usage_history_years")
    usage_history_year_y3 = fields.Char(compute="_compute_usage_history_years")
    usage_history_prior_year = fields.Char(compute="_compute_usage_history_years")
    usage_history_be_y1 = fields.Char(
        string="ปี พ.ศ. 1 ปีก่อน",
        compute="_compute_usage_history_years",
    )
    usage_history_be_y2 = fields.Char(
        string="ปี พ.ศ. 2 ปีก่อน",
        compute="_compute_usage_history_years",
    )
    usage_history_be_y3 = fields.Char(
        string="ปี พ.ศ. 3 ปีก่อน",
        compute="_compute_usage_history_years",
    )
    plan_year_be = fields.Char(
        string="ปี พ.ศ. แผนที่ขอ",
        compute="_compute_usage_history_years",
    )

    @api.model
    def get_budget_dashboard_data(self, fiscal_year=None, department_id=None):
        years = [
            year
            for year in self.search([], order="fiscal_year desc").mapped("fiscal_year")
            if year
        ]
        years = list(dict.fromkeys(years))
        fiscal_year = fiscal_year or (years[0] if years else str(fields.Date.context_today(self).year + 543))

        year_requests = self.search([("fiscal_year", "=", fiscal_year)])
        departments = self._dashboard_departments(year_requests)
        valid_department_ids = {item["id"] for item in departments}
        if department_id and int(department_id) not in valid_department_ids:
            department_id = None
        requests = self._filter_requests_by_department(year_requests, department_id)
        active_requests = requests.filtered(lambda request: request.state != "rejected")
        lines = active_requests.mapped("line_ids")

        state_labels = {
            "draft": "แบบร่าง",
            "submitted": "ส่งหน่วยงบประมาณ",
            "received": "รับเรื่องแล้ว",
            "review": "อยู่ระหว่างพิจารณา",
            "approved": "อนุมัติแล้ว",
            "rejected": "ไม่อนุมัติ",
        }
        state_colors = {
            "draft": "#7d776c",
            "submitted": "#d9783c",
            "received": "#5f8f86",
            "review": "#c4a15a",
            "approved": "#1b6f60",
            "rejected": "#b4533a",
        }
        state_totals = {state: 0.0 for state, _label in self._fields["state"].selection}
        state_counts = {state: 0 for state, _label in self._fields["state"].selection}
        for request in requests:
            state_totals[request.state] = state_totals.get(request.state, 0.0) + request.total_amount
            state_counts[request.state] = state_counts.get(request.state, 0) + 1

        total_requested = sum(active_requests.mapped("total_amount"))
        approved_total = state_totals.get("approved", 0.0)
        in_progress_total = (
            state_totals.get("submitted", 0.0)
            + state_totals.get("received", 0.0)
            + state_totals.get("review", 0.0)
        )
        draft_total = state_totals.get("draft", 0.0)

        category_totals = {
            "material": {"label": "วัสดุ", "amount": 0.0, "color": "#1b6f60"},
            "service": {"label": "ใช้สอย", "amount": 0.0, "color": "#3b82a0"},
            "asset_above": {"label": "ครุภัณฑ์ 100,000 บาทขึ้นไป", "amount": 0.0, "color": "#243037"},
            "asset_below": {"label": "ครุภัณฑ์ต่ำกว่า 100,000 บาท", "amount": 0.0, "color": "#5f8f86"},
            "construction": {"label": "สิ่งก่อสร้าง", "amount": 0.0, "color": "#d9783c"},
            "project": {"label": "โครงการ", "amount": 0.0, "color": "#8a6a45"},
        }
        for vals in category_totals.values():
            vals["allocated"] = 0.0
        department_totals = {}
        for line in lines:
            amount = line.total_amount or 0.0
            allocated = line.allocated_budget_amount or 0.0
            section = line.section_key
            category_key = section
            if section == "asset":
                form_label = "%s %s" % (
                    line.request_id.form_type_id.name or "",
                    line.request_id.form_type_id.code or "",
                )
                normalized = form_label.replace(",", "").replace(" ", "")
                category_key = (
                    "asset_below"
                    if "ต่ำกว่าแสน" in normalized or "100000" in normalized
                    else "asset_above"
                )
            if category_key in category_totals:
                category_totals[category_key]["amount"] += amount
                category_totals[category_key]["allocated"] += allocated

            department = line.request_id.analytic_account_id
            if department:
                dept_vals = department_totals.setdefault(
                    department.id,
                    {
                        "id": department.id,
                        "name": department.name,
                        "amount": 0.0,
                        "request_count": set(),
                    },
                )
                dept_vals["amount"] += amount
                dept_vals["request_count"].add(line.request_id.id)

        department_rows = []
        for vals in department_totals.values():
            department_rows.append(
                {
                    "id": vals["id"],
                    "name": vals["name"],
                    "amount": vals["amount"],
                    "request_count": len(vals["request_count"]),
                }
            )
        department_rows = sorted(
            department_rows,
            key=lambda item: item["amount"],
            reverse=True,
        )[:8]

        gap_rows = []
        for key, vals in category_totals.items():
            if not vals["amount"] and not vals["allocated"]:
                continue
            requested = vals["amount"]
            allocated = vals["allocated"]
            gap_rows.append(
                {
                    "key": key,
                    "label": vals["label"],
                    "color": vals["color"],
                    "requested": requested,
                    "allocated": allocated,
                    "gap": max(requested - allocated, 0.0),
                    "percent": round(allocated / requested * 100) if requested else 0,
                }
            )
        gap_rows.sort(key=lambda row: row["requested"], reverse=True)
        gap_requested = sum(row["requested"] for row in gap_rows)
        gap_allocated = sum(row["allocated"] for row in gap_rows)

        recent_requests = []
        plan_type_labels = dict(self._fields["plan_type"].selection)
        for request in requests.sorted(lambda req: (req.request_date or fields.Date.today(), req.id), reverse=True)[:6]:
            recent_requests.append(
                {
                    "id": request.id,
                    "name": request.name,
                    "department": request.analytic_account_id.name or "",
                    "form_type": request.form_type_id.name or "",
                    "plan_type": request.plan_type,
                    "plan_type_label": plan_type_labels.get(request.plan_type, ""),
                    "amount": request.total_amount,
                    "state": request.state,
                    "state_label": state_labels.get(request.state, request.state),
                }
            )

        state_breakdown = [
            {
                "state": state,
                "label": state_labels.get(state, state),
                "amount": state_totals.get(state, 0.0),
                "count": state_counts.get(state, 0),
                "color": state_colors.get(state, "#64748b"),
            }
            for state, _label in self._fields["state"].selection
            if state_counts.get(state, 0)
        ]
        category_breakdown = [
            {
                "key": key,
                "label": vals["label"],
                "amount": vals["amount"],
                "color": vals["color"],
            }
            for key, vals in category_totals.items()
            if vals["amount"]
        ]

        return {
            "fiscal_year": fiscal_year,
            "year_options": years or [fiscal_year],
            "department_id": int(department_id) if department_id else 0,
            "departments": departments,
            "cards": [
                {"label": "คำของบทั้งหมด", "amount": total_requested, "icon": "fa-folder-open", "color": "#243037"},
                {"label": "อนุมัติแล้ว", "amount": approved_total, "icon": "fa-check-circle", "color": "#1b6f60"},
                {"label": "อยู่ระหว่างดำเนินการ", "amount": in_progress_total, "icon": "fa-clock-o", "color": "#d9783c"},
                {"label": "แบบร่าง", "amount": draft_total, "icon": "fa-pencil-square-o", "color": "#7d776c"},
            ],
            "state_breakdown": state_breakdown,
            "category_breakdown": category_breakdown,
            "department_rows": department_rows,
            "recent_requests": recent_requests,
            "allocation_gap": {
                "rows": gap_rows,
                "requested": gap_requested,
                "allocated": gap_allocated,
                "gap": max(gap_requested - gap_allocated, 0.0),
                "percent": round(gap_allocated / gap_requested * 100) if gap_requested else 0,
                "max": max([row["requested"] for row in gap_rows] + [row["allocated"] for row in gap_rows] + [1.0]),
            },
        }

    @api.model
    def _dashboard_departments(self, requests):
        options = [{"id": 0, "name": "ทุกหน่วยงาน"}]
        seen = {}
        has_blank = False
        for request in requests:
            department = request.analytic_account_id
            if not department:
                has_blank = True
                continue
            seen.setdefault(department.id, department.display_name)
        for dept_id, name in sorted(seen.items(), key=lambda item: item[1]):
            options.append({"id": dept_id, "name": name})
        if has_blank:
            options.append({"id": -1, "name": "ไม่ระบุหน่วยงาน"})
        return options

    @api.model
    def _filter_requests_by_department(self, requests, department_id):
        if not department_id:
            return requests
        dept_id = int(department_id)
        if dept_id == -1:
            return requests.filtered(lambda request: not request.analytic_account_id)
        return requests.filtered(lambda request: request.analytic_account_id.id == dept_id)

    @api.depends(
        "form_type_id",
        "form_type_id.line_type_ids",
        "form_type_id.line_type_ids.budget_type_id",
        "form_type_id.line_type_ids.section_key",
    )
    def _compute_form_line_sections(self):
        exclusive_by_code = {
            "asset": "asset",
            "material_budget": "material",
            "service_budget": "service",
            "construction": "construction",
            "project": "project",
        }
        for rec in self:
            form_type = rec.form_type_id
            exclusive = exclusive_by_code.get(form_type.code) if form_type else False
            if exclusive:
                rec.show_asset_lines = exclusive == "asset"
                rec.show_material_lines = exclusive in SUPPLY_SECTIONS
                rec.show_construction_lines = exclusive == "construction"
                rec.show_project_lines = exclusive == "project"
                continue
            rec.show_asset_lines = form_type.has_section("asset") if form_type else False
            rec.show_material_lines = bool(form_type) and any(
                form_type.has_section(section) for section in SUPPLY_SECTIONS
            )
            rec.show_construction_lines = (
                form_type.has_section("construction") if form_type else False
            )
            rec.show_project_lines = (
                form_type.has_section("project") if form_type else False
            )

    @api.depends_context("vpk_budget_plan_label")
    def _compute_display_name(self):
        super()._compute_display_name()
        if not self.env.context.get("vpk_budget_plan_label"):
            return
        for rec in self:
            parts = [rec.name or ""]
            if rec.analytic_account_id:
                parts.append(rec.analytic_account_id.name)
            if rec.form_type_id:
                parts.append(rec.form_type_id.name)
            if rec.fiscal_year:
                parts.append(_("ปี %s") % rec.fiscal_year)
            rec.display_name = " - ".join(part for part in parts if part)

    @api.depends(
        "form_type_id",
        "form_type_id.line_type_ids",
        "form_type_id.line_type_ids.section_key",
    )
    def _compute_form_section_key(self):
        for rec in self:
            form_type = rec.form_type_id
            rec.form_section_key = (
                form_type._get_primary_section() if form_type else False
            )

    @api.depends("form_type_id", "form_type_id.budget_post_ids", "company_id", "form_section_key")
    def _compute_allowed_budget_post_ids(self):
        for rec in self:
            rec.allowed_budget_post_ids = rec.form_type_id._allowed_budget_posts(
                rec.company_id
            )

    @api.depends_context("default_form_type_id")
    def _compute_is_form_type_locked(self):
        locked = bool(self.env.context.get("default_form_type_id"))
        for rec in self:
            rec.is_form_type_locked = locked and not rec.id

    def _form_has_budget_type_code(self, code):
        self.ensure_one()
        if not self.form_type_id:
            return False
        return code in self.form_type_id.line_type_ids.mapped("line_type")

    def _form_has_line_type(self, *line_types):
        return any(self._form_has_budget_type_code(code) for code in line_types)

    @api.model
    def _supply_line_type_code(self, form_type):
        """Budget type code of product-based lines: ใช้สอย forms are kept apart from วัสดุ."""
        if form_type and form_type.has_section("service"):
            return "service_budget"
        return "supplies_budget"

    @api.model
    def _fiscal_year_to_be(self, fiscal_year):
        try:
            year = int(fiscal_year)
        except (TypeError, ValueError):
            return 0
        return year + 543 if year < 2400 else year

    @api.model
    def _fiscal_year_to_ce(self, fiscal_year):
        try:
            year = int(fiscal_year)
        except (TypeError, ValueError):
            return 0
        return year if year < 2400 else year - 543

    @api.constrains("fiscal_year")
    def _check_fiscal_year(self):
        for rec in self:
            ce_year = rec._fiscal_year_to_ce(rec.fiscal_year)
            if not ce_year or ce_year < 2000 or ce_year > 2100:
                raise ValidationError(
                    _(
                        "ปีงบประมาณไม่ถูกต้อง กรุณาระบุเป็น ค.ศ. (เช่น 2026) "
                        "หรือ พ.ศ. (เช่น 2569)"
                    )
                )

    @api.depends("fiscal_year")
    def _compute_usage_history_years(self):
        for rec in self:
            ce_current = rec._fiscal_year_to_ce(rec.fiscal_year)
            be_current = rec._fiscal_year_to_be(rec.fiscal_year)
            rec.usage_history_prior_year = str(ce_current - 1) if ce_current else ""
            rec.usage_history_year_y1 = str(ce_current - 1) if ce_current else ""
            rec.usage_history_year_y2 = str(ce_current - 2) if ce_current else ""
            rec.usage_history_year_y3 = str(ce_current - 3) if ce_current else ""
            rec.usage_history_be_y1 = str(be_current - 1) if be_current else ""
            rec.usage_history_be_y2 = str(be_current - 2) if be_current else ""
            rec.usage_history_be_y3 = str(be_current - 3) if be_current else ""
            rec.plan_year_be = str(be_current) if be_current else ""

    @api.model
    def _fiscal_period_from_be_year(self, be_year):
        try:
            be_year = int(be_year)
        except (TypeError, ValueError):
            return False, False
        if be_year < 2400:
            be_year = be_year + 543
        ce_end = be_year - 543
        ce_start = ce_end - 1
        return (
            fields.Date.from_string(f"{ce_start}-10-01"),
            fields.Date.from_string(f"{ce_end}-06-30"),
        )

    @api.model
    def _fiscal_period_from_ce_year(self, ce_year):
        try:
            ce_year = int(ce_year)
        except (TypeError, ValueError):
            return False, False
        ce_start = ce_year - 1
        return (
            fields.Date.from_string(f"{ce_start}-10-01"),
            fields.Date.from_string(f"{ce_year}-06-30"),
        )

    def _get_current_fiscal_period(self):
        self.ensure_one()
        return self._fiscal_period_from_be_year(self.fiscal_year)

    @api.depends("line_ids.material_sub_type_id", "line_ids.line_type")
    def _compute_material_sub_type_ids(self):
        for rec in self:
            material_types = rec.line_ids.filtered(
                lambda line: line.line_type in SUPPLY_LINE_TYPES
            ).mapped("material_sub_type_id")
            rec.material_sub_type_ids = material_types

    @api.depends("line_ids.budget_group_id", "line_ids.line_type")
    def _compute_budget_group_ids(self):
        for rec in self:
            budget_groups = rec.line_ids.filtered(
                lambda line: line.line_type in SUPPLY_LINE_TYPES
            ).mapped("budget_group_id")
            rec.budget_group_ids = budget_groups

    def _resolve_material_sub_type_from_budget_post(self, budget_post):
        """Match material subtype from post name like 'หมวดค่าวัสดุ - กลุ่ม - ประเภท'."""
        self.ensure_one()
        SubType = self.env["vpk.budget.material.sub.type"]
        if not budget_post:
            return SubType.browse()
        parts = [part.strip() for part in (budget_post.name or "").split(" - ") if part.strip()]
        subtype_name = parts[-1] if parts else False
        group_name = parts[-2] if len(parts) >= 2 else False
        if not subtype_name:
            return SubType.browse()
        domain = [("active", "=", True), ("name", "=", subtype_name)]
        if group_name:
            group = self.env["vpk.budget.group"].search(
                [("name", "=", group_name)], limit=1
            )
            if group:
                domain.append(("budget_group_id", "=", group.id))
        subtype = SubType.search(domain, limit=1)
        if subtype:
            return subtype
        return SubType.search(
            [("active", "=", True), ("name", "ilike", subtype_name)],
            limit=1,
        )

    def _product_categories_for_material_load(self, subtype, budget_post=None):
        """Budget post category only; without a post use the subtype, else its budget group."""
        self.ensure_one()
        if budget_post:
            return budget_post.product_categ_id
        if subtype.product_categ_id:
            return subtype.product_categ_id
        group = subtype.budget_group_id
        Category = self.env["product.category"]
        if not group:
            return Category.browse()
        root = group._material_product_root()
        needle = (subtype.name or "").strip()
        strip = group._strip_categ_prefix

        def _rank_matches(categs):
            exact = categs.filtered(
                lambda categ: strip(categ.name) == needle or categ.name == needle
            )
            if exact:
                return exact
            ends = categs.filtered(
                lambda categ: strip(categ.name).endswith(needle)
                or needle in strip(categ.name)
            )
            return ends or categs

        if root and needle:
            under_root = Category.search(
                [("id", "child_of", root.id), ("id", "!=", root.id)]
            )
            named = under_root.filtered(
                lambda categ: strip(categ.name) == needle
                or categ.name == needle
                or needle in strip(categ.name)
                or strip(categ.name) in needle
            )
            if named:
                return _rank_matches(named)

        main = group.product_categ_id or group._match_main_product_categ()
        if main and needle:
            matches = Category.search(
                [
                    ("id", "child_of", main.id),
                    ("id", "!=", main.id),
                    "|",
                    ("name", "ilike", needle),
                    ("complete_name", "ilike", needle),
                ]
            )
            if matches:
                return _rank_matches(matches)

        return group._get_filter_product_categories()

    def _ensure_material_overview_lines_from_details(self):
        """One overview line per material subtype used by the product detail lines."""
        self.ensure_one()
        existing = self.material_line_ids.mapped("material_sub_type_id")
        missing = self.material_detail_ids.filtered(
            lambda detail: detail.material_sub_type_id
            and detail.material_sub_type_id not in existing
        )
        if not missing or not self._form_has_line_type(*SUPPLY_LINE_TYPES):
            return
        request = self.with_context(
            skip_budget_request_lock=True, skip_material_detail_sync=True
        )
        for subtype in missing.mapped("material_sub_type_id"):
            post = missing.filtered(
                lambda detail: detail.material_sub_type_id == subtype
                and detail.budget_post_id
            )[:1].budget_post_id
            request._ensure_material_overview_line(subtype, post)
        self.invalidate_recordset(["material_line_ids"])

    def _remove_material_overview_lines_without_details(self):
        """Drop overview lines whose subtype no longer has product detail lines."""
        self.ensure_one()
        used = self.material_detail_ids.mapped("material_sub_type_id")
        stale = self.material_line_ids.filtered(
            lambda line: not line.material_sub_type_id
            or line.material_sub_type_id not in used
        )
        if stale:
            stale.with_context(
                skip_budget_request_lock=True, skip_material_detail_sync=True
            ).unlink()
            self.invalidate_recordset(["material_line_ids", "line_ids"])
        return len(stale)

    def _ensure_material_overview_line(self, subtype, budget_post):
        """Ensure overview material line exists for the loaded subtype."""
        self.ensure_one()
        existing = self.material_line_ids.filtered(
            lambda line: line.material_sub_type_id == subtype
        )[:1]
        if existing:
            vals = {}
            if budget_post and existing.budget_post_id != budget_post:
                vals["budget_post_id"] = budget_post.id
            if subtype.budget_group_id and existing.budget_group_id != subtype.budget_group_id:
                vals["budget_group_id"] = subtype.budget_group_id.id
            if vals:
                existing.with_context(skip_budget_request_lock=True).write(vals)
            return existing
        budget_type = self._budget_type_from_code(
            self._supply_line_type_code(self.form_type_id)
        )
        return self.env["departmental.budget.request.line"].create(
            {
                "request_id": self.id,
                "budget_type_id": budget_type.id if budget_type else False,
                "budget_post_id": budget_post.id if budget_post else False,
                "budget_group_id": subtype.budget_group_id.id,
                "material_sub_type_id": subtype.id,
                "requested_plan_amount": 0.0,
            }
        )

    @api.depends("load_budget_post_ids")
    def _compute_load_budget_post_id(self):
        for rec in self:
            posts = rec.load_budget_post_ids
            rec.load_budget_post_count = len(posts)
            rec.load_budget_post_id = posts if len(posts) == 1 else False

    @api.onchange("load_budget_post_ids")
    def _onchange_load_budget_post_ids(self):
        # Removing a category must keep the group and subtype the user already chose.
        if len(self.load_budget_post_ids) != 1:
            return
        subtype = self._resolve_material_sub_type_from_budget_post(
            self.load_budget_post_ids
        )
        if not subtype:
            return
        if not self.load_material_sub_type_id:
            self.load_material_sub_type_id = subtype
        if not self.load_budget_group_id:
            self.load_budget_group_id = subtype.budget_group_id

    @api.onchange("load_budget_group_id")
    def _onchange_load_budget_group_id(self):
        if (
            self.load_material_sub_type_id
            and self.load_material_sub_type_id.budget_group_id
            != self.load_budget_group_id
        ):
            self.load_material_sub_type_id = False

    @api.onchange("load_material_sub_type_id")
    def _onchange_load_material_sub_type_id(self):
        if self.load_material_sub_type_id:
            self.load_budget_group_id = self.load_material_sub_type_id.budget_group_id

    def _material_load_targets(self, posts=None):
        """Return (budget post, material subtype) for every selected category."""
        self.ensure_one()
        if self.state != "draft":
            raise ValidationError(_("ทำรายการนี้ได้เฉพาะคำของบสถานะแบบร่าง"))
        if not self.show_material_lines:
            raise ValidationError(_("ใช้ได้เฉพาะแบบฟอร์มคำของบวัสดุ"))
        if posts is None:
            posts = self.load_budget_post_ids
        if not posts:
            raise ValidationError(_("กรุณาเลือกหมวดงบประมาณก่อนโหลดรายการ"))
        targets = []
        missing = []
        for post in posts:
            subtype = self._resolve_material_sub_type_from_budget_post(post)
            if subtype:
                targets.append((post, subtype))
            else:
                missing.append(post.display_name)
        if missing:
            raise ValidationError(
                _("ไม่พบประเภทวัสดุของหมวด: %s") % ", ".join(missing)
            )
        return targets

    def _require_material_load_subtype(self):
        """Single selected category, kept for callers that load one subtype."""
        targets = self._material_load_targets()
        if len(targets) != 1:
            raise ValidationError(_("การทำงานนี้ใช้ได้เมื่อเลือกหมวดงบประมาณหมวดเดียว"))
        return targets[0][1]

    def action_open_load_wizard(self):
        self.ensure_one()
        if self.state != "draft":
            raise ValidationError(_("ทำรายการนี้ได้เฉพาะคำของบสถานะแบบร่าง"))
        if self.show_asset_lines:
            target = "asset"
        elif self.show_material_lines:
            target = "material"
        else:
            raise ValidationError(_("ใช้ได้เฉพาะแบบฟอร์มคำของบวัสดุหรือครุภัณฑ์"))
        title = _("โหลดรายการครุภัณฑ์") if target == "asset" else _("โหลดรายการวัสดุ")
        return {
            "name": title,
            "type": "ir.actions.act_window",
            "res_model": "vpk.budget.request.load.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_request_id": self.id,
                "default_target": target,
            },
        }

    def action_open_material_detail_import(self):
        self.ensure_one()
        if self.state != "draft":
            raise ValidationError(_("ทำรายการนี้ได้เฉพาะคำของบสถานะแบบร่าง"))
        return {
            "name": _("โหลดรายการจาก Excel"),
            "type": "ir.actions.act_window",
            "res_model": "vpk.budget.material.detail.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_request_id": self.id},
        }

    def _products_for_material_subtype(self, subtype, budget_post=None):
        self.ensure_one()
        categs = self._product_categories_for_material_load(subtype, budget_post)
        if not categs and budget_post:
            raise ValidationError(
                _("หมวดงบ \"%s\" ยังไม่ได้ระบุหมวดสินค้า (Product Category)")
                % (budget_post.display_name,)
            )
        if not categs:
            raise ValidationError(
                _("ไม่พบหมวดสินค้าสำหรับกลุ่มวัสดุ \"%s\"")
                % (subtype.budget_group_id.display_name,)
            )
        return self.env["product.product"].search(
            [
                ("purchase_ok", "=", True),
                ("active", "=", True),
                ("categ_id", "child_of", categs.ids),
            ],
            order="default_code, id",
        )

    def action_load_material_category_products(self, posts=None):
        """Create material detail lines for products in every selected category."""
        self.ensure_one()
        targets = self._material_load_targets(posts)
        existing_ids = set(self.material_detail_ids.mapped("product_id").ids)
        base_seq = max(self.material_detail_ids.mapped("sequence") or [0])
        vals_list = []
        loaded_targets = []
        for post, subtype in targets:
            products = self._products_for_material_subtype(subtype, post).filtered(
                lambda product: product.id not in existing_ids
            )
            if not products:
                continue
            loaded_targets.append((post, subtype))
            for product in products:
                existing_ids.add(product.id)
                base_seq += 10
                seed = product.id or base_seq
                vals_list.append(
                    {
                        "request_id": self.id,
                        "sequence": base_seq,
                        "product_id": product.id,
                        "name": product.display_name,
                        "material_sub_type_id": subtype.id,
                        "budget_post_id": post.id,
                        "product_uom_id": product.uom_id.id,
                        "unit_price": self._demo_material_detail_unit_price(seed, product),
                        "quantity": self._demo_material_detail_quantity(seed),
                    }
                )
        if self._remove_material_overview_lines_without_details():
            self._sync_header_totals()
        if not vals_list:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("โหลดรายการสินค้า"),
                    "message": _("รายการในหมวดที่เลือกถูกโหลดครบแล้ว"),
                    "type": "warning",
                    "next": {"type": "ir.actions.client", "tag": "reload"},
                },
            }
        self.env["departmental.budget.request.material.detail"].with_context(
            skip_budget_request_lock=True
        ).create(vals_list)
        for post, subtype in loaded_targets:
            self._ensure_material_overview_line(subtype, post)
        loaded_posts = self.env["account.budget.post"].browse(
            [post.id for post, _subtype in loaded_targets]
        )
        self._sync_material_amounts_from_details()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("โหลดรายการสินค้า"),
                "message": _("เพิ่ม %s รายการจาก %s หมวด: %s")
                % (
                    len(vals_list),
                    len(loaded_posts),
                    ", ".join(loaded_posts.mapped("display_name")),
                ),
                "type": "success",
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def action_load_asset_category_products(self, posts=None):
        """Create asset lines for products in every selected budget category."""
        self.ensure_one()
        if self.state != "draft":
            raise ValidationError(_("ทำรายการนี้ได้เฉพาะคำของบสถานะแบบร่าง"))
        if not self.show_asset_lines:
            raise ValidationError(_("ใช้ได้เฉพาะแบบฟอร์มคำของบครุภัณฑ์"))
        if posts is None:
            posts = self.load_budget_post_ids
        if not posts:
            raise ValidationError(_("กรุณาเลือกหมวดงบประมาณก่อนโหลดรายการ"))
        budget_type = self._budget_type_from_code("asset_budget")
        if not budget_type:
            raise ValidationError(_("ไม่พบประเภทงบครุภัณฑ์"))
        Line = self.env["departmental.budget.request.line"]
        Category = self.env["vpk.budget.asset.category"]
        existing_ids = set(self.asset_line_ids.mapped("asset_product_id").ids)
        base_seq = max(self.asset_line_ids.mapped("sequence") or [0])
        vals_list = []
        loaded_posts = self.env["account.budget.post"]
        missing = []
        for post in posts:
            probe = Line.new(
                {
                    "request_id": self.id,
                    "budget_post_id": post.id,
                    "budget_type_id": budget_type.id,
                }
            )
            categs = probe._asset_categories_for_budget_post()
            product_categs = post.product_categ_id
            if not product_categs:
                missing.append(post.display_name)
                continue
            products = self.env["product.template"].search(
                [
                    ("purchase_ok", "=", True),
                    ("active", "=", True),
                    ("categ_id", "child_of", product_categs.ids),
                ],
                order="default_code, id",
            )
            added = False
            for product in products:
                if product.id in existing_ids:
                    continue
                existing_ids.add(product.id)
                matched = Category._find_for_product_category(product.categ_id)
                if not categs:
                    asset_categ = matched
                else:
                    asset_categ = matched if matched in categs else categs[:1]
                base_seq += 10
                vals_list.append(
                    {
                        "request_id": self.id,
                        "sequence": base_seq,
                        "budget_type_id": budget_type.id,
                        "budget_post_id": post.id,
                        "asset_categ_id": asset_categ.id,
                        "asset_product_id": product.id,
                        "item_name": product.display_name,
                        "unit_price": Line._price_from_asset_product(product),
                        "qty_new_purchase": 0.0,
                    }
                )
                added = True
            if added:
                loaded_posts |= post
        if not vals_list:
            if missing and not loaded_posts:
                raise ValidationError(
                    _("หมวดงบยังไม่ได้ระบุหมวดสินค้า (Product Category): %s") % ", ".join(missing)
                )
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("โหลดรายการครุภัณฑ์"),
                    "message": _("รายการในหมวดที่เลือกถูกโหลดครบแล้ว"),
                    "type": "warning",
                },
            }
        Line.with_context(skip_budget_request_lock=True).create(vals_list)
        message = _("เพิ่ม %s รายการจาก %s หมวด: %s") % (
            len(vals_list),
            len(loaded_posts),
            ", ".join(loaded_posts.mapped("display_name")),
        )
        if missing:
            message = _("%s\nไม่พบกลุ่มครุภัณฑ์ของหมวด: %s") % (
                message,
                ", ".join(missing),
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("โหลดรายการครุภัณฑ์"),
                "message": message,
                "type": "success",
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    @api.model
    def _demo_material_detail_quantity(self, seed):
        seed = int(seed or 1)
        return float(1 + (seed % 48))

    @api.model
    def _demo_material_detail_unit_price(self, seed, product=None):
        if product:
            price = product.standard_price or product.lst_price or 0.0
            if price:
                return round(price, 2)
        seed = int(seed or 1)
        return round(25 + ((seed * 17) % 9750), 2)

    def action_fill_demo_material_detail_qty_price(self):
        """Fill sample quantity and unit price on loaded material detail lines."""
        self.ensure_one()
        if self.state != "draft":
            raise ValidationError(_("สร้างข้อมูลตัวอย่างได้เฉพาะคำของบสถานะ Draft"))
        if not self.show_material_lines:
            raise ValidationError(_("ใช้ได้เฉพาะแบบฟอร์มคำของบวัสดุ"))
        details = self.material_detail_ids
        if not details:
            raise ValidationError(_("ยังไม่มีรายการสินค้า ให้โหลดหมวดก่อน"))

        # Prefetch product prices once, then batch-SQL update for speed.
        details.mapped("product_id")
        rows = []
        for detail in details:
            seed = detail.product_id.id or detail.id
            qty = self._demo_material_detail_quantity(seed)
            price = self._demo_material_detail_unit_price(seed, detail.product_id)
            total = round(qty * price, 2)
            rows.append((detail.id, qty, price, total))

        cr = self.env.cr
        for start in range(0, len(rows), 200):
            chunk = rows[start : start + 200]
            for detail_id, qty, price, total in chunk:
                cr.execute(
                    """
                    UPDATE departmental_budget_request_material_detail
                       SET quantity = %s,
                           unit_price = %s,
                           total_amount = %s,
                           allocated_qty = %s,
                           allocated_amount = %s,
                           write_date = (now() at time zone 'UTC'),
                           write_uid = %s
                     WHERE id = %s
                    """,
                    (qty, price, total, qty, total, self.env.uid, detail_id),
                )
        details.invalidate_recordset(
            [
                "quantity",
                "unit_price",
                "total_amount",
                "allocated_qty",
                "allocated_amount",
                "write_date",
                "write_uid",
            ]
        )
        self._sync_material_amounts_from_details()
        self._sync_material_allocation_from_details()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("ข้อมูลตัวอย่างปริมาณ/ราคา"),
                "message": _(
                    "อัปเดตปริมาณ/ราคาที่ขอ และยอดจัดสรรให้เท่ากันแล้ว %s รายการ"
                )
                % len(rows),
                "type": "success",
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def action_open_material_allocation_wizard(self):
        self.ensure_one()
        target = self.env.context.get("allocation_target")
        if target not in ("material", "asset"):
            target = "asset" if self.show_asset_lines else "material"
        if target == "asset" and not self.asset_line_ids:
            raise UserError(_("ยังไม่มีรายการครุภัณฑ์"))
        if target == "material" and not self.material_detail_ids:
            raise UserError(_("ยังไม่มีรายการสินค้า"))
        if self.state != "draft" and not self.can_edit_allocation:
            raise ValidationError(_("ไม่สามารถระบุยอดจัดสรรในสถานะปัจจุบันได้"))
        return {
            "name": _("จัดสรรงบประมาณ"),
            "type": "ir.actions.act_window",
            "res_model": "vpk.budget.material.allocation.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_request_id": self.id,
                "default_target": target,
            },
        }

    def action_copy_material_request_to_allocation(self):
        """Set allocated qty/amount equal to requested qty/amount on detail lines."""
        self.ensure_one()
        if self.state != "draft" and not self.can_edit_allocation:
            raise ValidationError(_("ไม่สามารถระบุยอดจัดสรรในสถานะปัจจุบันได้"))
        details = self.material_detail_ids
        if not details:
            raise ValidationError(_("ยังไม่มีรายการสินค้า"))

        self.env.cr.execute(
            """
            UPDATE departmental_budget_request_material_detail
               SET allocated_qty = quantity,
                   allocated_amount = total_amount,
                   write_date = (now() at time zone 'UTC'),
                   write_uid = %s
             WHERE request_id = %s
            """,
            (self.env.uid, self.id),
        )
        details.invalidate_recordset(
            ["allocated_qty", "allocated_amount", "write_date", "write_uid"]
        )
        self._sync_material_allocation_from_details()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("ยอดจัดสรร"),
                "message": _(
                    "กำหนดปริมาณ/มูลค่าที่จัดสรรให้เท่ากับที่ขอแล้ว %s รายการ"
                )
                % len(details),
                "type": "success",
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def action_clear_material_detail_lines(self):
        """Remove loaded material product lines so the list can be loaded again."""
        self.ensure_one()
        if self.state != "draft":
            raise ValidationError(_("ล้างรายการได้เฉพาะคำของบสถานะแบบร่าง"))
        if not self.show_material_lines:
            raise ValidationError(_("ใช้ได้เฉพาะแบบฟอร์มคำของบวัสดุ"))
        details = self.material_detail_ids
        if not details and not self.material_line_ids:
            raise ValidationError(_("ไม่มีรายการสินค้าให้ล้าง"))
        count = len(details)
        details.with_context(
            skip_budget_request_lock=True,
            skip_material_amount_sync=True,
        ).unlink()
        overview_count = self._remove_material_overview_lines_without_details()
        self.with_context(skip_budget_request_lock=True).write(
            {
                "load_material_sub_type_id": False,
                "load_budget_group_id": False,
            }
        )
        if self.load_budget_post_ids:
            self.load_budget_post_ids = [fields.Command.clear()]
        self._sync_material_amounts_from_details()
        self._sync_material_allocation_from_details()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("ล้างรายการสินค้า"),
                "message": _("ล้างรายการแล้ว %(details)s รายการ และรายการแบบตั้งงบภาพรวม %(overview)s รายการ")
                % {"details": count, "overview": overview_count},
                "type": "success",
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def _sync_material_allocation_from_details(self):
        """Persist overview allocated amounts from material detail allocated totals."""
        Line = self.env["departmental.budget.request.line"]
        for rec in self:
            amounts = {}
            for detail in rec.material_detail_ids:
                subtype_id = detail.material_sub_type_id.id
                if not subtype_id:
                    continue
                amounts[subtype_id] = amounts.get(subtype_id, 0.0) + (
                    detail.allocated_amount or 0.0
                )
            for line in rec.material_line_ids:
                subtype_id = line.material_sub_type_id.id
                if not subtype_id:
                    continue
                amount = amounts.get(subtype_id, 0.0)
                if line.allocated_budget_amount != amount:
                    Line.browse(line.id).with_context(
                        skip_material_detail_sync=True,
                        skip_budget_request_lock=True,
                    ).write({"allocated_budget_amount": amount})
            rec._sync_header_totals()

    @api.depends(
        "asset_line_ids.asset_type_ids",
        "asset_line_ids.asset_categ_id",
        "line_ids.asset_type_ids",
        "line_ids.asset_categ_id",
        "line_ids.line_type",
    )
    def _compute_asset_header_fields(self):
        for rec in self:
            asset_lines = rec.line_ids.filtered(
                lambda line: line.section_key == "asset"
                or line.line_type == "asset_budget"
            )
            rec.asset_type_ids = asset_lines.mapped("asset_type_ids")
            rec.asset_category_ids = asset_lines.mapped("asset_categ_id")

    def _get_all_request_lines(self):
        """Collect lines from all section One2many fields (needed during onchange)."""
        self.ensure_one()
        return (
            self.line_ids
            | self.asset_line_ids
            | self.material_line_ids
            | self.construction_line_ids
            | self.project_line_ids
        )

    @api.depends(
        "material_detail_ids",
        "material_detail_ids.total_amount",
        "material_detail_ids.quantity",
        "material_detail_ids.unit_price",
    )
    def _compute_material_detail_totals(self):
        for rec in self:
            details = rec.material_detail_ids
            rec.has_material_details = bool(details)
            rec.material_detail_total = sum(details.mapped("total_amount"))

    def _material_detail_amounts_by_subtype(self):
        self.ensure_one()
        amounts = {}
        for detail in self.material_detail_ids:
            subtype_id = detail.material_sub_type_id.id
            if not subtype_id:
                continue
            amounts[subtype_id] = amounts.get(subtype_id, 0.0) + (
                detail.total_amount or 0.0
            )
        return amounts

    def _apply_material_detail_amounts_in_memory(self):
        """Update material line requested amounts from detail lines (UI onchange)."""
        for rec in self:
            if not rec.material_detail_ids:
                continue
            amounts = rec._material_detail_amounts_by_subtype()
            for line in rec.material_line_ids:
                subtype_id = line.material_sub_type_id.id
                if subtype_id and subtype_id in amounts:
                    line.requested_plan_amount = amounts[subtype_id]
                    line.total_amount = amounts[subtype_id]

    def _sync_material_amounts_from_details(self):
        """Persist material requested amounts from product detail lines."""
        Line = self.env["departmental.budget.request.line"]
        for rec in self:
            rec._ensure_material_overview_lines_from_details()
            amounts = rec._material_detail_amounts_by_subtype()
            for line in rec.material_line_ids:
                subtype_id = line.material_sub_type_id.id
                if not subtype_id:
                    continue
                amount = amounts.get(subtype_id, 0.0)
                if line.requested_plan_amount != amount:
                    Line.browse(line.id).with_context(
                        skip_material_detail_sync=True,
                        skip_budget_request_lock=True,
                    ).write({"requested_plan_amount": amount})
            rec._sync_header_totals()

    def _line_header_requested_amount(self, line):
        if line._is_asset_line():
            qty = line._get_asset_request_quantity() or line.requested_quantity or 0.0
            return qty * (line.unit_price or 0.0)
        if line.section_key in SUPPLY_SECTIONS or line.line_type in SUPPLY_LINE_TYPES:
            return line.requested_plan_amount or line.total_amount or 0.0
        return line.total_amount or 0.0

    def _line_header_received_amount(self, line):
        # ครุภัณฑ์: ไม่ดึงยอดคำขอตั้งงบไปเป็นงบที่ได้รับ — ใช้เฉพาะยอดที่ระบุใน allocated
        return line.allocated_budget_amount or 0.0

    def _calculate_header_totals(self):
        self.ensure_one()
        requested = 0.0
        received = 0.0
        for line in self._get_all_request_lines():
            requested += self._line_header_requested_amount(line)
            received += self._line_header_received_amount(line)
        return requested, received

    def _refresh_header_totals_from_lines(self):
        """Update header totals from in-memory lines (UI onchange)."""
        for rec in self:
            lines = rec._get_all_request_lines()
            requested = 0.0
            received = 0.0
            for line in lines:
                line_requested = rec._line_header_requested_amount(line)
                line_received = rec._line_header_received_amount(line)
                if line._is_asset_line():
                    line.requested_quantity = line._get_asset_request_quantity()
                    line.total_amount = line_requested
                    # ไม่คัดลอกคำขอตั้งงบไปใส่ allocated_budget_amount
                requested += line_requested
                received += line_received
            rec.total_amount = requested
            rec.total_received_budget_amount = received

    def _sync_header_totals(self):
        """Persist header totals from saved lines."""
        for rec in self:
            requested, received = rec._calculate_header_totals()
            if (
                rec.total_amount != requested
                or rec.total_received_budget_amount != received
            ):
                super(DepartmentalBudgetRequest, rec).write(
                    {
                        "total_amount": requested,
                        "total_received_budget_amount": received,
                    }
                )

    @api.onchange(
        "line_ids",
        "asset_line_ids",
        "material_line_ids",
        "construction_line_ids",
        "project_line_ids",
    )
    def _onchange_request_line_totals(self):
        self._refresh_header_totals_from_lines()

    @api.onchange("material_detail_ids")
    def _onchange_material_detail_ids(self):
        self._apply_material_detail_amounts_in_memory()
        self._refresh_header_totals_from_lines()

    def _get_material_print_fiscal_years(self):
        self.ensure_one()
        try:
            current_year = int(self.fiscal_year)
        except (TypeError, ValueError):
            current_year = 0
        prior_year = current_year - 1 if current_year else 0

        def fiscal_period(year):
            if not year:
                return ""
            short_year = year % 100
            return f"ต.ค.{short_year - 1:02d}- มิ.ย.{short_year:02d}"

        return {
            "current_year": current_year,
            "prior_year": prior_year,
            "current_period": fiscal_period(current_year),
            "prior_period": fiscal_period(prior_year),
        }

    def _get_material_print_lines(self):
        self.ensure_one()
        return self.material_line_ids.sorted(
            key=lambda line: (
                line.material_sub_type_id.sequence or 0,
                line.material_sub_type_id.id or 0,
                line.sequence,
                line.id,
            )
        )

    def _get_material_print_type_label(self):
        self.ensure_one()
        names = self.material_sub_type_ids.mapped("name")
        return " ".join(names) if names else "-"

    def action_print_material_budget(self):
        self.ensure_one()
        return self.env.ref(
            "vpk_budget.action_report_departmental_budget_material"
        ).report_action(self)

    def action_export_material_detail_excel(self):
        self.ensure_one()
        if not self.material_detail_ids:
            raise UserError(_("ไม่มีรายการวัสดุสำหรับส่งออก"))
        content = self._material_detail_xlsx()
        filename = "คำขอตั้งงบวัสดุ-%s.xlsx" % (self.name or self.id).replace("/", "-")
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "type": "binary",
                "datas": base64.b64encode(content),
                "mimetype": (
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                ),
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }

    def _material_detail_xlsx(self):
        try:
            import xlsxwriter
        except ImportError as error:
            raise UserError(
                _("ไม่พบไลบรารี xlsxwriter กรุณาติดตั้งแพ็กเกจ python xlsxwriter")
            ) from error

        self.ensure_one()
        years = self.env[
            "departmental.budget.request.material.detail"
        ]._get_usage_qty_year_labels(self.fiscal_year)
        qty_fmt = "#,##0.00"
        amount_fmt = "#,##0.00"

        columns = [
            ("ลำดับ", 8, None),
            ("หมวดงบประมาณ", 30, None),
            ("รหัสสินค้า", 14, "@"),
            ("รายการ", 48, None),
            ("หน่วยนับ", 12, None),
            ("ปริมาณใช้ปี %s" % years["y3"], 14, qty_fmt),
            ("ปริมาณใช้ปี %s" % years["y2"], 14, qty_fmt),
            ("ปริมาณใช้ปี %s" % years["y1"], 14, qty_fmt),
            ("ปริมาณคงเหลือยกมา", 14, qty_fmt),
            ("มูลค่าคงเหลือยกมา", 16, amount_fmt),
            ("ปริมาณที่ขอ", 14, qty_fmt),
            ("ราคาต่อหน่วย", 14, amount_fmt),
            ("มูลค่าที่ของบ", 18, amount_fmt),
            ("ปริมาณที่จัดสรร", 14, qty_fmt),
            ("มูลค่าที่จัดสรร", 18, amount_fmt),
            ("หมายเหตุ", 28, None),
        ]

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {"in_memory": True})
        title_fmt = workbook.add_format(
            {
                "font_name": "TH Sarabun New",
                "font_size": 16,
                "bold": True,
                "align": "center",
                "valign": "vcenter",
            }
        )
        type_fmt = workbook.add_format(
            {
                "font_name": "TH Sarabun New",
                "font_size": 15,
                "bold": True,
                "align": "left",
                "valign": "vcenter",
            }
        )
        header_fmt = workbook.add_format(
            {
                "font_name": "TH Sarabun New",
                "font_size": 14,
                "bold": True,
                "font_color": "white",
                "bg_color": "#0B6848",
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
                "border": 1,
            }
        )
        allocated_header_fmt = workbook.add_format(
            {
                "font_name": "TH Sarabun New",
                "font_size": 14,
                "bold": True,
                "font_color": "white",
                "bg_color": "#7A1F2B",
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
                "border": 1,
            }
        )
        text_fmt = workbook.add_format(
            {"font_name": "TH Sarabun New", "font_size": 14, "border": 1}
        )
        code_fmt = workbook.add_format(
            {
                "font_name": "TH Sarabun New",
                "font_size": 14,
                "border": 1,
                "num_format": "@",
            }
        )
        qty_format = workbook.add_format(
            {
                "font_name": "TH Sarabun New",
                "font_size": 14,
                "border": 1,
                "num_format": qty_fmt,
            }
        )
        amount_format = workbook.add_format(
            {
                "font_name": "TH Sarabun New",
                "font_size": 14,
                "border": 1,
                "num_format": amount_fmt,
            }
        )
        label_fmt = workbook.add_format(
            {"font_name": "TH Sarabun New", "font_size": 14, "bold": True}
        )
        value_fmt = workbook.add_format(
            {"font_name": "TH Sarabun New", "font_size": 14}
        )
        sum_fmt = workbook.add_format(
            {
                "font_name": "TH Sarabun New",
                "font_size": 14,
                "num_format": amount_fmt,
                "align": "right",
            }
        )
        column_formats = []
        for _title, _width, number_format in columns:
            if number_format == "@":
                column_formats.append(code_fmt)
            elif number_format == qty_fmt:
                column_formats.append(qty_format)
            elif number_format == amount_fmt:
                column_formats.append(amount_format)
            else:
                column_formats.append(text_fmt)

        sheet = workbook.add_worksheet("รายการวัสดุ")
        last_col = len(columns) - 1
        for col, (_title, width, _fmt) in enumerate(columns):
            sheet.set_column(col, col, width)

        fy = self._get_material_print_fiscal_years()
        fund_name = self.fund_source_id.name or "เงินบำรุง"
        titles = [
            "สรุปแผนการใช้%s หมวดค่าวัสดุ ปีงบประมาณ %s (%s) และ"
            % (fund_name, fy["prior_year"], fy["prior_period"]),
            "คำขอตั้งปรับแผน%s หมวดค่าวัสดุ ประจำปีงบประมาณ %s"
            % (fund_name, fy["current_year"]),
        ]
        for index, text in enumerate(titles):
            sheet.merge_range(index, 0, index, last_col, text, title_fmt)
            sheet.set_row(index, 24)
        sheet.merge_range(
            2,
            0,
            2,
            last_col,
            "ประเภทวัสดุ  %s" % self._get_material_print_type_label(),
            type_fmt,
        )
        sheet.set_row(2, 22)

        header_row = 3
        for col, (title, _width, _fmt) in enumerate(columns):
            fmt = allocated_header_fmt if title in ("ปริมาณที่จัดสรร", "มูลค่าที่จัดสรร") else header_fmt
            sheet.write(header_row, col, title, fmt)
        sheet.set_row(header_row, 42)

        formula_columns = {12, 14}
        for index, detail in enumerate(self.material_detail_ids, start=1):
            row = header_row + index
            excel_row = row + 1
            product = detail.product_id
            values = [
                index,
                detail.budget_post_id.display_name or "",
                product.default_code or "",
                product.name or detail.name or "",
                (detail.product_uom_id or product.uom_id).name or "",
                detail.usage_qty_y3 or 0.0,
                detail.usage_qty_y2 or 0.0,
                detail.usage_qty_y1 or 0.0,
                detail.opening_qty or 0.0,
                detail.opening_amount or 0.0,
                detail.quantity or 0.0,
                detail.unit_price or 0.0,
                "=K%s*L%s" % (excel_row, excel_row),
                detail.allocated_qty or 0.0,
                "=N%s*L%s" % (excel_row, excel_row),
                detail.note or "",
            ]
            for col, value in enumerate(values):
                fmt = column_formats[col]
                if col in formula_columns:
                    sheet.write_formula(row, col, value, fmt)
                elif col in (0, 5, 6, 7, 8, 9, 10, 11, 13):
                    sheet.write_number(row, col, value or 0.0, fmt)
                else:
                    sheet.write_string(row, col, value or "", fmt)
        last_excel_row = header_row + len(self.material_detail_ids) + 1
        sheet.freeze_panes(4, 0)
        sheet.autofilter(header_row, 0, last_excel_row - 1, last_col)
        sheet.set_landscape()
        sheet.set_paper(9)
        sheet.center_horizontally()
        sheet.repeat_rows(0, header_row)

        summary = workbook.add_worksheet("สรุป")
        summary.set_column(0, 0, 28)
        summary.set_column(1, 1, 48)
        first_data_row = header_row + 2
        info = [
            ("เลขที่คำขอ", self.name or "", value_fmt),
            ("หน่วยงาน", self.analytic_account_id.display_name or "", value_fmt),
            ("ปีงบประมาณ", years["current"] or self.fiscal_year or "", value_fmt),
            (
                "สถานะ",
                dict(self._fields["state"].selection).get(self.state, self.state),
                value_fmt,
            ),
            ("จำนวนรายการ", len(self.material_detail_ids), value_fmt),
            (
                "มูลค่าที่ของบรวม",
                "=SUM('รายการวัสดุ'!M%s:M%s)" % (first_data_row, last_excel_row),
                sum_fmt,
            ),
            (
                "มูลค่าที่จัดสรรรวม",
                "=SUM('รายการวัสดุ'!O%s:O%s)" % (first_data_row, last_excel_row),
                sum_fmt,
            ),
        ]
        for index, (label, value, fmt) in enumerate(info):
            summary.write(index, 0, label, label_fmt)
            if isinstance(value, str) and value.startswith("="):
                summary.write_formula(index, 1, value, fmt)
            elif isinstance(value, (int, float)):
                summary.write_number(index, 1, value, fmt)
            else:
                summary.write_string(index, 1, value or "", fmt)

        workbook.close()
        return output.getvalue()

    def action_apply_usage_history(self):
        self.line_ids.action_apply_usage_history_to_material_line()
        return True

    @api.model
    def _demo_seed_amount(self, seed):
        seed = seed or 1
        return round(800_000 + (seed * 47_500) % 28_000_000, 2)

    def _get_demo_budget_post(self):
        self.ensure_one()
        budget_post = self.line_ids.budget_post_id[:1]
        if not budget_post:
            budget_post = self.env["account.budget.post"].search(
                [
                    ("company_id", "in", [False, self.company_id.id]),
                    ("account_ids", "!=", False),
                ],
                limit=1,
            )
        if not budget_post or not budget_post.account_ids:
            raise ValidationError(_("ไม่พบหมวดงบประมาณที่มีบัญชี GL สำหรับสร้างข้อมูลตัวอย่าง"))
        return budget_post

    def _create_demo_analytic_lines_for_line(self, line, current_be, year_multipliers):
        general_account = line.budget_post_id.account_ids[:1]
        if not general_account:
            return 0

        seed = (
            line.material_sub_type_id.id
            if line.line_type in SUPPLY_LINE_TYPES and line.material_sub_type_id
            else line.id
        )
        base_amount = (
            line.prior_year_plan_amount
            or line.disbursed_amount
            or line.requested_plan_amount
            or line.total_amount
            or self._demo_seed_amount(seed)
        )
        base_amount = round(base_amount * (0.85 + (seed % 7) * 0.03), 2)

        analytic_line_model = self.env["account.analytic.line"].sudo()
        created = 0
        for year_offset, multiplier in year_multipliers:
            be_year = current_be - year_offset
            ce_year = be_year - 543
            date_from, date_to = self._fiscal_period_from_be_year(be_year)
            if not date_from or not date_to:
                continue
            demo_date = fields.Date.from_string(f"{ce_year}-03-15")
            amount = round(base_amount * multiplier, 2)
            subtype_id = (
                line.material_sub_type_id.id
                if line.line_type in SUPPLY_LINE_TYPES and line.material_sub_type_id
                else False
            )
            ref = (
                f"mst{subtype_id}"
                if subtype_id
                else f"line{line.id}"
            )
            analytic_line_model.create(
                {
                    "name": (
                        f"DEMO_USAGE:{self.name}:{ref}:FY{ce_year}"
                    ),
                    "date": demo_date,
                    "amount": amount,
                    "account_id": self.analytic_account_id.id,
                    "general_account_id": general_account.id,
                    "company_id": self.company_id.id,
                    "material_sub_type_id": subtype_id,
                }
            )
            created += 1
        return created

    def _run_demo_usage_history_seed(self):
        self.ensure_one()
        if not self.analytic_account_id:
            raise ValidationError(_("กรุณาระบุหน่วยงาน / ศูนย์ต้นทุนก่อนสร้างข้อมูลตัวอย่าง"))
        if not self.line_ids:
            raise ValidationError(_("กรุณาเพิ่มรายการคำของบก่อนสร้างข้อมูลตัวอย่าง"))

        current_be = self._fiscal_year_to_be(self.fiscal_year)
        if not current_be:
            raise ValidationError(_("กรุณาระบุปีงบประมาณเป็นตัวเลข"))

        analytic_line_model = self.env["account.analytic.line"].sudo()
        analytic_line_model.search(
            [
                ("account_id", "=", self.analytic_account_id.id),
                ("name", "like", "DEMO_USAGE:%"),
            ]
        ).unlink()

        year_multipliers = (
            (3, 0.65),
            (2, 0.82),
            (1, 1.0),
        )
        created = 0
        for line in self.line_ids:
            created += self._create_demo_analytic_lines_for_line(
                line, current_be, year_multipliers
            )
        return created

    def action_create_demo_usage_history(self):
        created = self._run_demo_usage_history_seed()
        return self._demo_notification(
            _("สร้างข้อมูลตัวอย่างสำเร็จ"),
            _("สร้างรายการบัญชีวิเคราะห์ตัวอย่าง %s รายการ") % created,
        )

    def _prepare_all_material_demo_lines(self):
        self.ensure_one()
        if not self._form_has_line_type("supplies_budget"):
            raise ValidationError(_("ใช้ได้เฉพาะคำของบที่กำหนด Line Type แบบตั้งงบวัสดุ"))
        if self.state != "draft":
            raise ValidationError(_("ใช้ได้เฉพาะคำของบสถานะ Draft"))
        if not self.analytic_account_id:
            raise ValidationError(_("กรุณาระบุหน่วยงาน / ศูนย์ต้นทุนก่อนสร้างข้อมูลตัวอย่าง"))

        budget_post = self._get_demo_budget_post()
        sub_types = self.env["vpk.budget.material.sub.type"].search(
            [("active", "=", True)],
            order="budget_group_id, sequence, id",
        )
        if not sub_types:
            raise ValidationError(_("ไม่พบประเภทวัสดุย่อยในระบบ"))

        self.material_line_ids.unlink()

        line_commands = []
        for index, sub_type in enumerate(sub_types, start=1):
            base_amount = self._demo_seed_amount(sub_type.id)
            line_commands.append(
                (
                    0,
                    0,
                    {
                        "sequence": index * 10,
                        "budget_type_id": self._budget_type_from_code("supplies_budget").id,
                        "budget_post_id": budget_post.id,
                        "budget_group_id": sub_type.budget_group_id.id,
                        "material_sub_type_id": sub_type.id,
                        "prior_year_plan_amount": round(base_amount * 1.1, 2),
                        "disbursed_amount": round(base_amount, 2),
                        "payable_amount": round(base_amount * 0.05, 2),
                        "committed_not_received_amount": round(base_amount * 0.03, 2),
                        "stock_amount": round(base_amount * 0.08, 2),
                        "requested_plan_amount": round(base_amount * 1.15, 2),
                    },
                )
            )
        self.write({"material_line_ids": line_commands})
        return len(sub_types)

    def action_create_demo_all_budget_groups(self):
        line_count = self._prepare_all_material_demo_lines()
        analytic_count = self._run_demo_usage_history_seed()
        return self._demo_notification(
            _("สร้างข้อมูลตัวอย่างครบทุกกลุ่มงบประมาณ"),
            _("สร้างรายการ %s ประเภท และบัญชีวิเคราะห์ %s รายการ") % (line_count, analytic_count),
        )

    @api.model
    def action_create_demo_budget_request_all_groups(self):
        form_type = self.env["vpk.budget.request.form.type"].search(
            [("code", "=", "material_budget")], limit=1
        )
        if not form_type:
            raise ValidationError(_("ไม่พบแบบฟอร์มคำของบแบบตั้งงบวัสดุ"))

        company = self.env.company
        analytic_account = self.env["account.analytic.account"].search(
            [
                "|",
                ("company_id", "=", False),
                ("company_id", "=", company.id),
            ],
            limit=1,
        )
        annual_budget = self.env["budget.budget"].search(
            [("company_id", "=", company.id)], limit=1
        )
        fund_source = self.env["vpk.budget.fund.source"].search([], limit=1)
        if not analytic_account or not annual_budget or not fund_source:
            raise ValidationError(
                _("กรุณาตั้งค่าหน่วยงาน แผนงบประมาณประจำปี และแหล่งเงินก่อนสร้างข้อมูลตัวอย่าง")
            )

        ce_year = fields.Date.context_today(self).year
        request = self.create(
            {
                "request_date": fields.Date.context_today(self),
                "fiscal_year": str(ce_year),
                "company_id": company.id,
                "requester_id": self.env.user.id,
                "analytic_account_id": analytic_account.id,
                "annual_budget_id": annual_budget.id,
                "form_type_id": form_type.id,
                "fund_source_id": fund_source.id,
                "request_justification": _("ข้อมูลตัวอย่างครบทุกกลุ่มงบประมาณสำหรับทดสอบระบบ"),
            }
        )
        request._prepare_all_material_demo_lines()
        request._run_demo_usage_history_seed()
        return {
            "type": "ir.actions.act_window",
            "res_model": "departmental.budget.request",
            "res_id": request.id,
            "view_mode": "form",
            "target": "current",
        }

    def _demo_notification(self, title, message):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    @api.depends("state")
    def _compute_edit_flags(self):
        is_budget_unit = self.env.user.has_group(
            "vpk_budget.group_budget_request_budget_unit"
        )
        for rec in self:
            rec.can_edit_request_content = rec.state == "draft"
            rec.can_edit_allocation = bool(
                is_budget_unit and rec.state in ("received", "review")
            )

    def _budget_request_lock_enabled(self):
        return not self.env.su and not self.env.context.get("skip_budget_request_lock")

    def _user_is_budget_unit(self):
        return self.env.user.has_group("vpk_budget.group_budget_request_budget_unit")

    @api.model
    def _user_sees_all_budget_requests(self):
        """Budget Unit, Budget Manager and executives see every department.

        BUD-OFF and BUD-MGR carry group_budget_request_budget_unit, ALL-EXE carries
        group_role_all_exe. Everyone else is limited to their own department.
        """
        user = self.env.user
        sees_all = user.has_group(
            "vpk_budget.group_vpk_budget_manager"
        ) or user.has_group("vpk_budget.group_budget_request_budget_unit")
        if not sees_all and self.env.ref(
            "vpk_access_role.group_role_all_exe", raise_if_not_found=False
        ):
            sees_all = user.has_group("vpk_access_role.group_role_all_exe")
        return sees_all

    def get_formview_id(self, access_uid=None):
        if len(self) == 1 and self.form_type_id:
            return self.form_type_id._get_request_form_view().id
        return super().get_formview_id(access_uid=access_uid)

    @api.model
    def action_open_budget_requests(self, form_type_id=False):
        """Open budget requests. Highest budget roles are not limited to their own."""
        domain = []
        context = {}
        name = "ทั้งหมด"
        if form_type_id:
            form_type = self.env["vpk.budget.request.form.type"].browse(form_type_id)
            domain.append(("form_type_id", "=", form_type.id))
            context["default_form_type_id"] = form_type.id
            section = form_type._get_primary_section()
            if section:
                context["vpk_budget_form_section"] = section
            name = form_type._get_request_menu_name() or name
        if not self._user_sees_all_budget_requests():
            domain.append(("requester_id", "=", self.env.uid))
            context["search_default_my_request"] = 1

        list_view = self.env.ref(
            "vpk_budget.view_departmental_budget_request_list_by_form_type",
            raise_if_not_found=False,
        ) or self.env.ref("vpk_budget.view_departmental_budget_request_list")
        form_view = self.env["vpk.budget.request.form.type"].browse(
            form_type_id or []
        )._get_request_form_view()
        search_view = self.env.ref("vpk_budget.view_departmental_budget_request_search")
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "departmental.budget.request",
            "view_mode": "list,form",
            "views": [(list_view.id, "list"), (form_view.id, "form")],
            "search_view_id": search_view.id,
            "domain": domain,
            "context": context,
        }

    def _check_header_write_allowed(self, vals):
        if not self._budget_request_lock_enabled():
            return
        ignored = {
            "message_ids",
            "message_follower_ids",
            "activity_ids",
            "total_amount",
            "total_received_budget_amount",
        }
        content_vals = {key: value for key, value in vals.items() if key not in ignored}
        if not content_vals:
            return
        is_budget_unit = self._user_is_budget_unit()
        workflow_fields = {
            "state",
            "submission_date",
            "approved_date",
            "budget_record_id",
            "review_note",
        }
        line_command_fields = {
            "line_ids",
            "asset_line_ids",
            "material_line_ids",
            "construction_line_ids",
            "project_line_ids",
            "material_detail_ids",
        }
        for rec in self:
            if rec.state == "draft":
                continue
            if not is_budget_unit:
                raise ValidationError(
                    _("ไม่สามารถแก้ไขคำของบหลังส่งเรื่องได้")
                )
            if rec.state in ("approved", "rejected"):
                if set(content_vals) - workflow_fields:
                    raise ValidationError(
                        _("คำของบที่อนุมัติหรือตีกลับแล้ว ไม่สามารถแก้ไขรายการได้")
                    )
                continue
            allowed = workflow_fields | line_command_fields | {"priority_level", "strategy_id"}
            extra = set(content_vals) - allowed
            if extra:
                raise ValidationError(
                    _("หน่วยงบประมาณสามารถระบุยอดจัดสรรและดำเนินการตามสถานะได้เท่านั้น")
                )

    @api.model
    def _check_child_mutation_allowed(self, requests, vals=None, creating=False, unlinking=False):
        if not self._budget_request_lock_enabled():
            return
        is_budget_unit = self._user_is_budget_unit()
        allocation_fields = {"allocated_budget_amount", "allocated_qty"}
        for request in requests:
            if not request or request.state == "draft":
                continue
            if creating or unlinking:
                raise ValidationError(_("ไม่สามารถเพิ่มหรือลบรายการหลังส่งคำของบได้"))
            if request.state in ("approved", "rejected"):
                raise ValidationError(
                    _("คำของบที่อนุมัติหรือตีกลับแล้ว ไม่สามารถแก้ไขรายการได้")
                )
            if not is_budget_unit:
                raise ValidationError(_("ไม่สามารถแก้ไขคำของบหลังส่งเรื่องได้"))
            extra = set(vals or ()) - allocation_fields
            if extra:
                raise ValidationError(_("หน่วยงบประมาณสามารถระบุยอดจัดสรรได้เท่านั้น"))

    def _fiscal_year_from_annual_budget(self, budget):
        """ปีงบประมาณ พ.ศ. จากช่วงวันที่ของแผนงบประมาณ."""
        if not budget or not budget.date_from or not budget.date_to:
            return False
        be_year = self._request_fiscal_year_be({"annual_budget_id": budget.id})
        return str(be_year) if be_year else False

    @api.onchange("annual_budget_id")
    def _onchange_annual_budget_id(self):
        year = self._fiscal_year_from_annual_budget(self.annual_budget_id)
        if year:
            self.fiscal_year = year

    @api.model
    def _request_fiscal_year_be(self, vals):
        budget = self.env["budget.budget"].browse(vals.get("annual_budget_id")).exists()
        if budget and budget.date_from and budget.date_to:
            middle = budget.date_from + (budget.date_to - budget.date_from) / 2
            ce_year = middle.year + 1 if middle.month >= 10 else middle.year
            return ce_year + 543
        year = self._fiscal_year_to_be(vals.get("fiscal_year") or self.default_get(["fiscal_year"]).get("fiscal_year"))
        return year or fields.Date.context_today(self).year + 543

    @api.model
    def _next_request_name(self, vals):
        be_year = self._request_fiscal_year_be(vals)
        code = "departmental.budget.request.%s" % be_year
        sequence_model = self.env["ir.sequence"].sudo()
        sequence = sequence_model.search([("code", "=", code)], limit=1)
        if not sequence:
            sequence = sequence_model.create({
                "name": "คำของบประมาณ ปีงบประมาณ %s" % be_year,
                "code": code,
                "prefix": "DBR/%s/" % be_year,
                "padding": 4,
                "implementation": "no_gap",
                "company_id": False,
            })
        return sequence.next_by_id()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._normalize_line_type_commands(vals)
            if vals.get("annual_budget_id") and not vals.get("fiscal_year"):
                budget = self.env["budget.budget"].browse(vals["annual_budget_id"])
                year = self._fiscal_year_from_annual_budget(budget)
                if year:
                    vals["fiscal_year"] = year
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self._next_request_name(vals)
        records = super().create(vals_list)
        records._sync_header_totals()
        return records

    def write(self, vals):
        if vals.get("annual_budget_id") and "fiscal_year" not in vals:
            budget = self.env["budget.budget"].browse(vals["annual_budget_id"])
            year = self._fiscal_year_from_annual_budget(budget)
            if year:
                vals = dict(vals, fiscal_year=year)
        self._normalize_line_type_commands(vals)
        self._check_header_write_allowed(vals)
        old_states = {rec.id: rec.state for rec in self} if "state" in vals else {}
        res = super().write(vals)
        if not self.env.context.get("skip_header_total_sync"):
            self._sync_header_totals()
        if old_states:
            changed = self.filtered(lambda rec: old_states.get(rec.id) != rec.state)
            for rec in changed:
                self.env["bus.bus"]._sendone(
                    (rec, "state"),
                    "vpk_budget_request_state",
                    {
                        "id": rec.id,
                        "state": rec.state,
                        "state_label": dict(
                            rec._fields["state"]._description_selection(self.env)
                        ).get(rec.state, rec.state),
                        "by": self.env.user.name,
                        "uid": self.env.uid,
                    },
                )
            list_group = self.env.ref(
                "vpk_budget.group_budget_request_department_user", raise_if_not_found=False
            )
            if changed and list_group:
                self.env["bus.bus"]._sendone(
                    list_group, "vpk_budget_request_list_changed", {"ids": changed.ids}
                )
            if not self.env.context.get("skip_budget_notify"):
                self.env["vpk.budget.notify.rule"]._run_for_requests(changed)
        return res

    def unlink(self):
        if self._budget_request_lock_enabled():
            if self.filtered(lambda rec: rec.state != "draft"):
                raise ValidationError(_("ไม่สามารถลบคำของบที่ไม่ใช่ร่างได้"))
            # Department users may only delete their own draft requests.
            # Budget Unit / Manager keep broader unlink rights via ACL.
            if (
                self.env.user.has_group(
                    "vpk_budget.group_budget_request_department_user"
                )
                and not self.env.user.has_group(
                    "vpk_budget.group_budget_request_budget_unit"
                )
                and not self.env.user.has_group(
                    "vpk_budget.group_vpk_budget_manager"
                )
            ):
                foreign = self.filtered(
                    lambda rec: rec.requester_id != self.env.user
                    and rec.create_uid != self.env.user
                )
                if foreign:
                    raise ValidationError(
                        _("คุณสามารถลบได้เฉพาะใบคำของบของตัวเองที่อยู่ในสถานะร่างเท่านั้น")
                    )
        return super().unlink()

    def action_submit(self):
        for rec in self:
            if not rec.request_justification:
                line_reasons = [
                    reason.strip()
                    for reason in rec.line_ids.mapped("reason")
                    if reason and reason.strip()
                ]
                if line_reasons:
                    rec.request_justification = "\n".join(dict.fromkeys(line_reasons))
                else:
                    raise ValidationError(
                        _("กรุณาระบุเหตุผลประกอบคำขอตั้งงบประมาณ หรือกรอกเหตุผลคำชี้แจงในรายการ")
                    )
            if not rec.line_ids:
                raise ValidationError(_("กรุณาเพิ่มรายการคำของบอย่างน้อย 1 รายการ"))
            rec._validate_material_details_for_submission()
            rec.line_ids._validate_for_submission()
            rec.write(
                {
                    "state": "submitted",
                    "submission_date": fields.Datetime.now(),
                }
            )

    def _validate_material_details_for_submission(self):
        self.ensure_one()
        if not self.show_material_lines or not self.material_detail_ids:
            return
        line_subtypes = self.material_line_ids.mapped("material_sub_type_id")
        missing = self.material_detail_ids.filtered(
            lambda detail: detail.material_sub_type_id
            and detail.material_sub_type_id not in line_subtypes
        )
        if missing:
            names = ", ".join(
                missing.mapped("material_sub_type_id").mapped("name")
            )
            raise ValidationError(
                _(
                    "พบรายละเอียดสินค้าที่ประเภทวัสดุยังไม่มีในแท็บแบบตั้งงบพัสดุ: %(names)s\n"
                    "กรุณาเพิ่มบรรทัดประเภทวัสดุให้ครบก่อนส่งใบคำขอ"
                )
                % {"names": names}
            )
        self._sync_material_amounts_from_details()

    def action_receive(self):
        self.write({"state": "received"})

    def action_start_review(self):
        self.write({"state": "review"})

    def _ensure_material_detail_allocations_on_approve(self):
        """Ensure material_detail_ids have allocated_amount populated when approved."""
        self.ensure_one()
        if not self.show_material_lines or not self.material_detail_ids:
            return
        for line in self.material_line_ids:
            if not line.material_sub_type_id or not line.allocated_budget_amount:
                continue
            details = self.material_detail_ids.filtered(
                lambda d: d.material_sub_type_id == line.material_sub_type_id
            )
            if not details:
                continue
            detail_allocated_sum = sum(details.mapped("allocated_amount"))
            if detail_allocated_sum > 1e-6:
                continue
            detail_requested_sum = sum(details.mapped("total_amount"))
            ratio = (
                (line.allocated_budget_amount / detail_requested_sum)
                if detail_requested_sum > 1e-6
                else 1.0
            )
            for detail in details:
                alloc_qty = round((detail.quantity or 0.0) * ratio, 2)
                detail.with_context(
                    skip_budget_request_lock=True,
                    skip_material_amount_sync=True,
                ).write({"allocated_qty": alloc_qty})

    @api.depends("multiyear_ids")
    def _compute_multiyear_count(self):
        for rec in self:
            rec.multiyear_count = len(rec.multiyear_ids)

    def action_view_multiyears(self):
        self.ensure_one()
        action = {
            "type": "ir.actions.act_window",
            "name": _("ทะเบียนงบผูกพันข้ามปี"),
            "res_model": "vpk.budget.multiyear",
            "view_mode": "list,form",
            "domain": [("request_id", "=", self.id)],
        }
        if len(self.multiyear_ids) == 1:
            action.update({"view_mode": "form", "res_id": self.multiyear_ids.id})
        return action

    def action_approve(self):
        for rec in self:
            rec.line_ids._validate_for_submission()
            budget = rec.annual_budget_id
            if not budget:
                raise ValidationError(_("Please specify annual budget plan."))
            missing_allocated = rec.line_ids.filtered(
                lambda line: not line.allocated_budget_amount
            )
            if missing_allocated:
                raise ValidationError(
                    _("กรุณาระบุงบประมาณที่จัดสรรให้ครบทุกรายการก่อนอนุมัติ")
                )
            rec._ensure_material_detail_allocations_on_approve()
            rec._sync_budget_lines_to_annual_plan()
            rec._sync_multiyear_from_approved_request()
            rec.write(
                {
                    "state": "approved",
                    "budget_record_id": budget.id,
                    "approved_date": fields.Datetime.now(),
                }
            )

    def action_reject(self):
        self.write({"state": "rejected"})

    def action_set_draft(self):
        for rec in self:
            # Guard: do not allow resetting to draft if a linked multi-year commitment
            # has already allocated Year 2+ tranches or created carry-overs.
            for my in rec.multiyear_ids:
                other_allocated = my.line_ids.filtered(
                    lambda l: l.budget_line_id and l.budget_line_id.request_id != rec
                )
                if other_allocated or my.carryover_ids:
                    raise ValidationError(
                        _(
                            "ไม่สามารถตั้งเป็นร่างได้ เนื่องจากทะเบียนงบผูกพันข้ามปี %s "
                            "มีการจัดสรรงวดปีถัดไปหรือมีเอกสารกันเงินเหลื่อมปีแล้ว"
                        )
                        % my.name
                    )
            budget_lines = self.env["budget.lines"].sudo().search(
                [("request_id", "=", rec.id)]
            )
            if budget_lines:
                # Detach Year 1 multi-year tranche pointer cleanly before unlinking budget_lines
                linked_tranches = budget_lines.mapped("multiyear_line_id")
                if linked_tranches:
                    linked_tranches.sudo().write({"budget_line_id": False, "state": "planned"})
                budget_lines.unlink()
        self.write({"state": "draft", "budget_record_id": False, "approved_date": False})

    def _sync_multiyear_from_approved_request(self):
        """Auto-create/sync vpk.budget.multiyear for approved construction lines marked multi-year.

        Year 1 tranche is linked directly to the Year 1 budget.lines created from this request
        (preventing duplicate budget.lines). Year 2..N tranches stay in 'planned' state so Budget
        Managers can allocate them directly into future annual budgets (Option A).
        """
        self.ensure_one()
        Multiyear = self.env["vpk.budget.multiyear"].sudo()
        BudgetLine = self.env["budget.lines"].sudo()
        start_be = self._fiscal_year_to_be(self.fiscal_year)
        if not start_be:
            start_be = fields.Date.context_today(self).year + 543

        multiyear_req_lines = self.line_ids.filtered(lambda l: l.is_multiyear)
        for req_line in multiyear_req_lines:
            years = max(int(req_line.multiyear_years or 2), 2)
            end_be = start_be + years - 1
            y1_amount = float(req_line.allocated_budget_amount or req_line.total_amount or 0.0)
            total_amount = max(float(req_line.multiyear_total_amount or 0.0), y1_amount)

            y1_bline = BudgetLine.search(
                [
                    ("request_id", "=", self.id),
                    ("request_line_id", "=", req_line.id),
                    ("budget_id", "=", self.annual_budget_id.id),
                ],
                limit=1,
            )

            my = req_line.multiyear_id
            if not my:
                # Split remaining (total - y1) across Year 2..N (editable later by Budget Manager)
                remaining = max(total_amount - y1_amount, 0.0)
                future_years = years - 1
                tranche_cmds = [
                    (
                        0,
                        0,
                        {
                            "sequence": 10,
                            "fiscal_year": str(start_be),
                            "annual_budget_id": self.annual_budget_id.id,
                            "planned_amount": y1_amount,
                            "budget_line_id": y1_bline.id if y1_bline else False,
                            "state": "allocated" if y1_bline else "planned",
                            "note": _("งวดปีที่ 1 (จัดสรรจากใบคำของบก่อสร้าง %s)") % self.name,
                        },
                    )
                ]
                base_future = round(remaining / future_years, 2) if future_years else 0.0
                running_future = 0.0
                for idx in range(1, years):
                    fy = start_be + idx
                    if idx == years - 1:
                        amt = round(max(remaining - running_future, 0.0), 2)
                    else:
                        amt = base_future
                        running_future += amt
                    if amt <= 0.0:
                        amt = 1.0
                    tranche_cmds.append(
                        (
                            0,
                            0,
                            {
                                "sequence": 10 * (idx + 1),
                                "fiscal_year": str(fy),
                                "planned_amount": amt,
                                "state": "planned",
                                "note": _(
                                    "งวดปีที่ %s (จัดสรรลงแผนงบประจำปี %s โดยตรงจากทะเบียนผูกพัน)"
                                )
                                % (idx + 1, fy),
                            },
                        )
                    )

                my = Multiyear.create(
                    {
                        "project_name": (req_line.item_name or self.name or "").strip(),
                        "company_id": self.company_id.id,
                        "requester_id": self.requester_id.id or self.env.user.id,
                        "analytic_account_id": self.analytic_account_id.id,
                        "fund_source_id": self.fund_source_id.id,
                        "general_budget_id": req_line.budget_post_id.id,
                        "budget_group_id": req_line.budget_group_id.id if req_line.budget_group_id else False,
                        "request_id": self.id,
                        "request_line_id": req_line.id,
                        "construction_location": req_line.construction_location or False,
                        "start_fiscal_year": str(start_be),
                        "end_fiscal_year": str(end_be),
                        "state": "active",
                        "approved_by_id": self.env.user.id,
                        "approved_date": fields.Datetime.now(),
                        "note": req_line.reason or False,
                        "line_ids": tranche_cmds,
                    }
                )
                req_line.sudo().write({"multiyear_id": my.id})
                y1_tranche = my.line_ids.filtered(lambda l: l.fiscal_year == str(start_be))[:1]
                if y1_bline and y1_tranche:
                    y1_bline.write(
                        {
                            "budget_nature": "multiyear",
                            "multiyear_line_id": y1_tranche.id,
                        }
                    )
                my.message_post(
                    body=_(
                        "สร้างทะเบียนงบผูกพันข้ามปีอัตโนมัติจากใบคำของบก่อสร้าง %s "
                        "(งวดปีที่ 1 พ.ศ. %s วงเงิน %s บาท เชื่อมโยงเข้าแผนงบแล้ว — ไม่สร้างรายการงบซ้ำ)"
                    )
                    % (self.name, start_be, f"{y1_amount:,.2f}")
                )
                self.message_post(
                    body=_(
                        "สร้างและอนุมัติทะเบียนงบผูกพันข้ามปี %s (%s ปีงบประมาณ พ.ศ. %s–%s วงเงินรวม %s บาท)"
                    )
                    % (my.name, years, start_be, end_be, f"{my.total_approved_amount:,.2f}")
                )
            else:
                # Re-sync Year 1 tranche to the newly created Year 1 budget.lines (no duplicates)
                y1_tranche = my.line_ids.filtered(lambda l: l.fiscal_year == str(start_be))[:1]
                if y1_tranche:
                    y1_tranche.write(
                        {
                            "annual_budget_id": self.annual_budget_id.id,
                            "planned_amount": y1_amount,
                            "budget_line_id": y1_bline.id if y1_bline else False,
                            "state": "allocated" if y1_bline else "planned",
                        }
                    )
                    if y1_bline:
                        y1_bline.write(
                            {
                                "budget_nature": "multiyear",
                                "multiyear_line_id": y1_tranche.id,
                            }
                        )

    @api.model
    def _budget_type_from_code(self, code):
        if not code:
            return self.env["vpk.budget.type"]
        return self.env["vpk.budget.type"].search([("code", "=", code)], limit=1)

    @api.model
    def _normalize_line_type_commands(self, vals):
        form_type = (
            self.env["vpk.budget.request.form.type"].browse(vals["form_type_id"])
            if vals.get("form_type_id")
            else self[:1].form_type_id
        )
        supply_code = self._supply_line_type_code(form_type)
        line_type_by_field = {
            "asset_line_ids": "asset_budget",
            "material_line_ids": supply_code,
            "construction_line_ids": "construction_budget",
            "project_line_ids": "project_budget",
        }
        for field_name, line_type_code in line_type_by_field.items():
            commands = vals.get(field_name)
            if not commands:
                continue
            normalized = []
            for command in commands:
                if (
                    isinstance(command, (list, tuple))
                    and len(command) >= 3
                    and command[0] == 0
                    and isinstance(command[2], dict)
                ):
                    command_vals = dict(command[2])
                    if not command_vals.get("budget_type_id"):
                        code = command_vals.get("line_type") or line_type_code
                        if field_name == "material_line_ids":
                            code = line_type_code
                        budget_type = self._budget_type_from_code(code)
                        if budget_type:
                            command_vals["budget_type_id"] = budget_type.id
                    command_vals.pop("line_type", None)
                    normalized.append((0, 0, command_vals))
                else:
                    normalized.append(command)
            vals[field_name] = normalized

    def _prepare_budget_line_vals(self, budget, line, planned_amount, requested_amount):
        """Build vals for one annual-plan budget.lines row."""
        self.ensure_one()
        return {
            "budget_id": budget.id,
            "analytic_account_id": self.analytic_account_id.id,
            "general_budget_id": line.budget_post_id.id,
            "date_from": budget.date_from,
            "date_to": budget.date_to,
            "planned_amount": planned_amount,
            "requested_amount": requested_amount,
            "fund_source_id": self.fund_source_id.id,
            "request_id": self.id,
            "request_line_id": line.id,
            "plan_type": self.plan_type or "in_plan",
            "budget_nature": "multiyear" if line.is_multiyear else "annual",
            "budget_group_id": line.budget_group_id.id,
            "material_sub_type_id": line.material_sub_type_id.id,
        }

    def _sync_budget_lines_to_annual_plan(self):
        self.ensure_one()
        if not self.line_ids:
            raise ValidationError(_("Please add at least one budget request line."))
        if not self.annual_budget_id:
            raise ValidationError(_("Please specify annual budget plan."))

        budget = self.annual_budget_id
        budget_line_model = self.env["budget.lines"].sudo()
        existing_lines = budget_line_model.search(
            [("request_id", "=", self.id), ("budget_id", "=", budget.id)]
        )
        if existing_lines:
            existing_lines.unlink()

        missing_allocated = self.line_ids.filtered(
            lambda line: not line.allocated_budget_amount
        )
        if missing_allocated:
            raise ValidationError(
                _("กรุณาระบุงบประมาณที่จัดสรรให้ครบทุกรายการก่อนสร้างรายการงบประมาณ")
            )

        line_vals_list = []
        asset_lines = self.line_ids.filtered(lambda line: line._is_asset_line())
        other_lines = self.line_ids - asset_lines

        # แบบอื่น: สร้างรายการ budgetary ทีละบรรทัดคำขอ
        for line in other_lines:
            line_vals_list.append(
                self._prepare_budget_line_vals(
                    budget,
                    line,
                    line.allocated_budget_amount,
                    line.total_amount,
                )
            )

        # แบบครุภัณฑ์: รวมยอดหลายรายการต่อหมวดงบประมาณ (Budgetary Position) เป็นยอดเดียว
        # ไม่ดึงยอดคำขอตั้งงบ (total_amount) จาก line item มาบันทึกใน requested_amount / request_line_id
        asset_groups = {}
        for line in asset_lines:
            key = line.budget_post_id.id
            group = asset_groups.get(key)
            if not group:
                asset_groups[key] = {
                    "lines": line,
                    "planned_amount": line.allocated_budget_amount or 0.0,
                }
            else:
                group["lines"] |= line
                group["planned_amount"] += line.allocated_budget_amount or 0.0

        for group in asset_groups.values():
            primary_line = group["lines"][:1]
            vals = self._prepare_budget_line_vals(
                budget,
                primary_line,
                group["planned_amount"],
                0.0,
            )
            vals["request_line_id"] = False
            line_vals_list.append(vals)

        budget_line_model.create(line_vals_list)


class DepartmentalBudgetRequestLine(models.Model):
    _name = "departmental.budget.request.line"
    _description = "Departmental Budget Request Line"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    request_id = fields.Many2one(
        comodel_name="departmental.budget.request",
        required=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(related="request_id.company_id", store=True, readonly=True)
    plan_type = fields.Selection(
        related="request_id.plan_type",
        string="ประเภทการตั้งงบประมาณ",
        store=True,
        readonly=True,
    )
    budget_type_id = fields.Many2one(
        comodel_name="vpk.budget.type",
        string="ประเภทงบประมาณ",
        required=True,
        ondelete="restrict",
    )
    line_type = fields.Char(
        related="budget_type_id.code",
        store=True,
        readonly=True,
    )
    section_key = fields.Selection(
        related="budget_type_id.section_key",
        store=True,
        readonly=True,
    )
    budget_post_id = fields.Many2one(
        comodel_name="account.budget.post",
        string="หมวดงบประมาณ",
        required=True,
        domain="[('company_id', '=', company_id), ('section_key', '=', section_key)]",
    )
    item_name = fields.Text(string="รายการ/ชื่อโครงการ")
    item_description = fields.Text(string="รายละเอียดค่าใช้จ่าย")
    unit_name = fields.Char(string="หน่วย")
    quantity = fields.Float(default=1.0)
    unit_price = fields.Float(string="ราคาต่อหน่วย", digits=0)
    total_amount = fields.Float(
        string="รวมเงิน",
        compute="_compute_total_amount",
        store=True,
        digits=0,
    )
    current_quantity = fields.Float(string="จำนวนปัจจุบัน (เครื่อง)")
    current_age_year = fields.Char(string="อายุการใช้งาน (ปี)")
    requested_quantity = fields.Float(
        string="จำนวนที่ขอตั้ง",
        compute="_compute_requested_quantity",
        inverse="_inverse_requested_quantity",
        store=True,
        readonly=False,
        default=1.0,
    )
    usage_area = fields.Char(string="พื้นที่ใช้งาน (ตร.ม.)")
    construction_location = fields.Char(string="สถานที่ก่อสร้าง")
    construction_request_improvement = fields.Boolean(string="ขอปรับปรุง")
    construction_request_expansion = fields.Boolean(
        string="ขอขยาย/ต่อเติม"
    )
    is_multiyear = fields.Boolean(
        string="ผูกพันข้ามปี",
        default=False,
        help="ติ๊กเลือกเมื่อเป็นโครงการก่อสร้างผูกพันงบประมาณต่อเนื่องมากกว่า 1 ปีงบประมาณ (งวดปีที่ 2 เป็นต้นไปจัดสรรลงแผนงบตรงจากทะเบียนผูกพัน)",
    )
    multiyear_years = fields.Integer(
        string="จำนวนปีผูกพัน",
        default=1,
        help="จำนวนปีงบประมาณที่ผูกพันทั้งหมด เช่น 3 ปี (2569–2571)",
    )
    multiyear_end_fiscal_year = fields.Char(
        string="ถึงปีงบ (พ.ศ.)",
        compute="_compute_multiyear_end_fiscal_year",
        store=True,
    )
    multiyear_total_amount = fields.Float(
        string="วงเงินผูกพันรวมทั้งโครงการ",
        digits=0,
        help="วงเงินโครงการรวมทุกปีงบประมาณ (ช่อง 'งบประมาณที่ขอ' คือยอดงวดปีที่ 1)",
    )
    multiyear_id = fields.Many2one(
        comodel_name="vpk.budget.multiyear",
        string="ทะเบียนงบผูกพันข้ามปี",
        readonly=True,
        copy=False,
        index=True,
    )
    target_group = fields.Text(string="กลุ่มเป้าหมาย")
    duration = fields.Char(string="ระยะเวลาดำเนินการ")
    objective = fields.Text(string="วัตถุประสงค์")
    expected_benefit = fields.Text(string="ประโยชน์ที่คาดว่าจะได้รับ")
    owner_name = fields.Char(string="ผู้รับผิดชอบ")
    request_kind = fields.Selection(
        selection=[
            ("replace", "ทดแทน"),
            ("adequacy", "ให้เพียงพอ"),
            ("expand", "ขยายบริการ"),
            ("new", "จัดใหม่"),
        ],
        string="ประเภทการขอ",
    )
    qty_new_purchase = fields.Float(string="ขอซื้อใหม่")
    qty_replacement = fields.Float(string="ขอทดแทน")
    qty_addition = fields.Float(string="ขอเพิ่ม")
    allowed_asset_categ_ids = fields.Many2many(
        comodel_name="vpk.budget.asset.category",
        compute="_compute_allowed_asset_categ_ids",
    )
    asset_categ_id = fields.Many2one(
        comodel_name="vpk.budget.asset.category",
        string="กลุ่มครุภัณฑ์",
        domain="[('id', 'in', allowed_asset_categ_ids)]",
        help="กลุ่มครุภัณฑ์ของโมดูลงบประมาณ (ผูกหมวดสินค้าได้ที่การกำหนดค่า)",
    )
    allowed_asset_product_ids = fields.Many2many(
        comodel_name="product.template",
        compute="_compute_allowed_asset_product_ids",
    )
    filter_asset_product_categ_id = fields.Many2one(
        comodel_name="product.category",
        compute="_compute_filter_asset_product_categ_id",
        help="หมวดสินค้าที่ใช้กรองรายการครุภัณฑ์ในแบบคำของบ",
    )
    asset_product_id = fields.Many2one(
        comodel_name="product.template",
        string="รายการ",
        domain=(
            "[('purchase_ok', '=', True),"
            " ('categ_id', 'child_of', filter_asset_product_categ_id)]"
        ),
        help="สินค้าในหมวดครุภัณฑ์เท่านั้น ไม่รวมวัสดุ",
    )
    asset_type_ids = fields.Many2many(
        comodel_name="vpk.budget.asset.type",
        relation="departmental_budget_request_line_asset_type_rel",
        column1="line_id",
        column2="asset_type_id",
        string="ประเภทครุภัณฑ์",
    )
    reason = fields.Text(string="เหตุผลคำชี้แจง")
    budget_group_id = fields.Many2one(
        comodel_name="vpk.budget.group",
        string="กลุ่มงบประมาณ",
    )
    allowed_material_sub_type_ids = fields.Many2many(
        comodel_name="vpk.budget.material.sub.type",
        compute="_compute_allowed_material_sub_type_ids",
    )
    material_sub_type_id = fields.Many2one(
        comodel_name="vpk.budget.material.sub.type",
        string="ประเภทวัสดุ",
        domain="[('id', 'in', allowed_material_sub_type_ids)]",
    )
    prior_year_plan_amount = fields.Float(string="แผนปีงบก่อนหน้า (บาท)", digits=0)
    disbursed_amount = fields.Float(string="เบิกจ่ายแล้ว (บาท)", digits=0)
    payable_amount = fields.Float(string="เจ้าหนี้คงค้าง (บาท)", digits=0)
    committed_not_received_amount = fields.Float(
        string="ก่อหนี้/ยังไม่ได้ตรวจรับ (บาท)", digits=0
    )
    remaining_amount = fields.Float(
        string="ยอดเงินคงเหลือ (บาท)",
        compute="_compute_material_remaining_amount",
        store=True,
        digits=0,
    )
    stock_amount = fields.Float(string="วัสดุคงคลัง (บาท)", digits=0)
    allocated_budget_amount = fields.Float(
        string="งบประมาณที่จัดสรร (บาท)",
        compute="_compute_allocated_budget_amount",
        inverse="_inverse_allocated_budget_amount",
        store=True,
        readonly=False,
        digits=0,
    )
    requested_plan_amount = fields.Float(string="คำขอตั้งแผนปีงบ (บาท)", digits=0)
    material_note = fields.Char(string="หมายเหตุ")
    usage_actual_y1 = fields.Float(
        string="การใช้ย้อนหลัง 1 ปี",
        compute="_compute_usage_history",
        digits=0,
    )
    usage_actual_y2 = fields.Float(
        string="การใช้ย้อนหลัง 2 ปี",
        compute="_compute_usage_history",
        digits=0,
    )
    usage_actual_y3 = fields.Float(
        string="การใช้ย้อนหลัง 3 ปี",
        compute="_compute_usage_history",
        digits=0,
    )
    usage_prior_plan_amount = fields.Float(
        string="แผนงบปีก่อน (บาท)",
        compute="_compute_usage_history",
        digits=0,
    )
    usage_prior_disbursed_amount = fields.Float(
        string="เบิกจ่ายปีก่อน (บาท)",
        compute="_compute_usage_history",
        digits=0,
    )
    usage_prior_remaining_amount = fields.Float(
        string="คงเหลือปีก่อน (บาท)",
        compute="_compute_usage_history",
        digits=0,
    )
    usage_prior_request_name = fields.Char(
        string="อ้างอิงคำของบปีก่อน",
        compute="_compute_usage_history",
    )
    usage_budget_type_name = fields.Char(
        string="ประเภทงบประมาณ",
        compute="_compute_usage_budget_type_name",
    )

    @api.depends("material_sub_type_id", "item_name", "line_type", "asset_categ_id", "asset_product_id")
    def _compute_usage_budget_type_name(self):
        line_type_labels = dict(
            self.env["vpk.budget.request.form.type.line"]._get_line_type_selection()
        )
        for line in self:
            if line.material_sub_type_id:
                line.usage_budget_type_name = line.material_sub_type_id.name
            elif line.asset_product_id:
                line.usage_budget_type_name = line.asset_product_id.display_name
            elif line.item_name:
                line.usage_budget_type_name = line.item_name
            elif line.asset_categ_id:
                line.usage_budget_type_name = line.asset_categ_id.name
            elif line.budget_type_id:
                line.usage_budget_type_name = line.budget_type_id.name
            else:
                line.usage_budget_type_name = line_type_labels.get(line.line_type, "")

    @api.depends()
    def _compute_allowed_asset_categ_ids(self):
        categs = self.env["vpk.budget.asset.category"].search([("active", "=", True)])
        for line in self:
            line.allowed_asset_categ_ids = categs

    @api.depends(
        "asset_categ_id",
        "asset_categ_id.product_categ_id",
        "budget_post_id",
        "budget_post_id.product_categ_id",
    )
    def _compute_allowed_asset_product_ids(self):
        Product = self.env["product.template"].with_context(active_test=True)
        for line in self:
            linked = line._asset_product_categ()
            if not linked:
                line.allowed_asset_product_ids = Product.browse()
                continue
            line.allowed_asset_product_ids = Product.search(
                [
                    ("purchase_ok", "=", True),
                    ("categ_id", "child_of", linked.id),
                ]
            )

    def _budget_post_from_asset_category(self, categ):
        """หมวดงบครุภัณฑ์ที่ชื่อตรงกับกลุ่มครุภัณฑ์ เช่น ครุภัณฑ์ไฟฟ้าและวิทยุ."""
        self.ensure_one()
        Post = self.env["account.budget.post"]
        if not categ or not categ.name:
            return Post.browse()
        domain = [("section_key", "=", "asset")]
        if self.company_id:
            domain.append(("company_id", "in", [False, self.company_id.id]))
        posts = Post.search(domain)
        name = categ.name.strip()
        exact = posts.filtered(
            lambda post: (post.name or "").split(" - ")[-1].strip() == name
        )
        if len(exact) == 1:
            return exact
        contains = posts.filtered(lambda post: name in (post.name or ""))
        if len(contains) == 1:
            return contains
        if "การแพทย์" in name:
            medical = posts.filtered(
                lambda post: "การแพทย์" in (post.name or "")
                or "วิทยาศาสตร์" in (post.name or "")
            )
            if len(medical) == 1:
                return medical
        if "ก่อสร้าง" in name:
            construction = posts.filtered(
                lambda post: "ครุภัณฑ์ก่อสร้าง" in (post.name or "")
            )
            if len(construction) == 1:
                return construction
        return Post.browse()

    def _asset_categories_for_budget_post(self):
        """Match กลุ่มครุภัณฑ์ from a budget post name such as 'หมวดครุภัณฑ์ - ครุภัณฑ์สำนักงาน'."""
        self.ensure_one()
        Category = self.env["vpk.budget.asset.category"]
        post = self.budget_post_id
        if not post or not self._is_asset_line():
            return Category.browse()
        if post.product_categ_id:
            linked = Category._find_for_product_category(post.product_categ_id)
            if linked:
                return linked
        name = (post.name or "").strip()
        tail = name.split(" - ")[-1].strip()
        tokens = set()
        for piece in tail.replace("และ", "\n").splitlines():
            piece = piece.strip(" /")
            if len(piece) >= 4 and piece != "ครุภัณฑ์":
                tokens.add(piece)
        active = Category.search([("active", "=", True)])
        matched = active.filtered(
            lambda categ: categ.name
            and (
                categ.name in name
                or any(token in categ.name or categ.name in token for token in tokens)
            )
        )
        if len(matched) > 1:
            names = set(matched.mapped("name"))
            matched = matched.filtered(
                lambda categ: not any(
                    other != categ.name and categ.name in other for other in names
                )
            )
        return matched

    @api.depends(
        "asset_categ_id",
        "asset_categ_id.product_categ_id",
        "budget_post_id",
        "budget_post_id.name",
        "budget_post_id.product_categ_id",
        "section_key",
        "line_type",
        "budget_type_id",
    )
    def _compute_filter_asset_product_categ_id(self):
        for line in self:
            line.filter_asset_product_categ_id = line._asset_product_categ()

    def _asset_product_categ(self):
        """หมวดสินค้าของหมวดงบเท่านั้น ถ้าไม่มีหมวดงบใช้กลุ่มครุภัณฑ์ที่เลือก ว่างทั้งคู่ใช้ครุภัณฑ์ทั้งหมด"""
        self.ensure_one()
        if self.budget_post_id:
            categ = self.budget_post_id.product_categ_id
        else:
            categ = self.asset_categ_id.product_categ_id
        if not categ and self._is_asset_line():
            categ = self.env["vpk.budget.asset.category"]._equipment_product_root()
        return categ

    @api.onchange("budget_post_id")
    def _onchange_budget_post_id_asset_category(self):
        if not self._is_asset_line():
            return
        matched = self._asset_categories_for_budget_post()
        if len(matched) == 1:
            self.asset_categ_id = matched
        elif matched and self.asset_categ_id and self.asset_categ_id not in matched:
            self.asset_categ_id = False

    @api.onchange("asset_categ_id")
    def _onchange_asset_categ_id(self):
        if (
            self.asset_product_id
            and self.allowed_asset_product_ids
            and self.asset_product_id not in self.allowed_asset_product_ids
        ):
            self.asset_product_id = False
            self.item_name = False
        if self._is_asset_line() and self.asset_categ_id and not self.budget_post_id:
            post = self._budget_post_from_asset_category(self.asset_categ_id)
            if post:
                self.budget_post_id = post

    @api.model
    def _price_from_asset_product(self, product):
        """Cost when it exists, otherwise the product sale price."""
        if not product:
            return 0.0
        sale_price = getattr(product, "lst_price", 0.0) or product.list_price or 0.0
        return product.standard_price or sale_price

    @api.onchange("asset_product_id")
    def _onchange_asset_product_id(self):
        if not self.asset_product_id:
            return
        # รายละเอียดเป็นข้อความที่หน่วยงานกรอกเอง ไม่ถูกทับเมื่อเปลี่ยนรหัสรายการ
        if not (self.item_name or "").strip():
            self.item_name = self.asset_product_id.display_name
        # ราคาที่กรอกหรือนำเข้าจากแบบฟอร์มไว้แล้ว ไม่ถูกทับด้วยราคามาตรฐานของรหัสสินค้า
        if not self.unit_price:
            self.unit_price = self._price_from_asset_product(self.asset_product_id)
        self._onchange_asset_request_quantities()
        if self.asset_product_id.categ_id:
            matched = self.env["vpk.budget.asset.category"]._find_for_product_category(
                self.asset_product_id.categ_id
            )
            if matched and not self.asset_categ_id:
                self.asset_categ_id = matched
            categ = matched or self.asset_categ_id
            if categ and not self.budget_post_id:
                post = self._budget_post_from_asset_category(categ)
                if post:
                    self.budget_post_id = post

    @api.depends("budget_group_id")
    def _compute_allowed_material_sub_type_ids(self):
        material_sub_type_model = self.env["vpk.budget.material.sub.type"]
        for line in self:
            if line.budget_group_id:
                line.allowed_material_sub_type_ids = material_sub_type_model.search(
                    [
                        ("budget_group_id", "=", line.budget_group_id.id),
                        ("active", "=", True),
                    ]
                )
            else:
                line.allowed_material_sub_type_ids = material_sub_type_model.browse()

    @api.onchange("material_sub_type_id")
    def _onchange_material_sub_type_id(self):
        if self.material_sub_type_id:
            self.budget_group_id = self.material_sub_type_id.budget_group_id

    @api.onchange("budget_group_id")
    def _onchange_budget_group_id(self):
        if (
            self.material_sub_type_id
            and self.material_sub_type_id.budget_group_id != self.budget_group_id
        ):
            self.material_sub_type_id = False
        elif self.budget_group_id and not self.material_sub_type_id:
            sub_types = self.env["vpk.budget.material.sub.type"].search(
                [
                    ("budget_group_id", "=", self.budget_group_id.id),
                    ("active", "=", True),
                ],
                limit=2,
            )
            if len(sub_types) == 1:
                self.material_sub_type_id = sub_types

    def _get_asset_request_quantity(self):
        self.ensure_one()
        return (
            (self.qty_new_purchase or 0.0)
            + (self.qty_replacement or 0.0)
            + (self.qty_addition or 0.0)
        )

    def _is_asset_line(self):
        self.ensure_one()
        if self.section_key == "asset":
            return True
        if self.line_type == "asset_budget":
            return True
        if self.budget_type_id and self.budget_type_id.section_key == "asset":
            return True
        return self.env.context.get("default_line_type") == "asset_budget"

    @api.depends(
        "section_key",
        "line_type",
        "budget_type_id",
        "qty_new_purchase",
        "qty_replacement",
        "qty_addition",
    )
    def _compute_requested_quantity(self):
        for rec in self:
            if rec._is_asset_line():
                rec.requested_quantity = rec._get_asset_request_quantity()
            else:
                origin = rec._origin
                rec.requested_quantity = (
                    origin.requested_quantity if origin else (rec.requested_quantity or 0.0)
                )

    def _inverse_requested_quantity(self):
        """Allow manual edit on non-asset lines."""
        return

    @api.onchange(
        "qty_new_purchase",
        "qty_replacement",
        "qty_addition",
        "unit_price",
        "requested_quantity",
    )
    def _onchange_asset_request_quantities(self):
        if self._is_asset_line():
            self.requested_quantity = self._get_asset_request_quantity()
            qty = self.requested_quantity or 0.0
            self.total_amount = qty * (self.unit_price or 0.0)
            # ไม่ดึงยอดคำขอตั้งงบไปใส่ allocated_budget_amount

    @api.depends(
        "budget_type_id",
        "section_key",
        "line_type",
        "quantity",
        "unit_price",
        "requested_quantity",
        "requested_plan_amount",
        "qty_new_purchase",
        "qty_replacement",
        "qty_addition",
    )
    def _compute_total_amount(self):
        for rec in self:
            if rec.section_key in SUPPLY_SECTIONS:
                rec.total_amount = rec.requested_plan_amount
            elif rec._is_asset_line():
                qty = rec._get_asset_request_quantity() or rec.requested_quantity or 0.0
                rec.total_amount = qty * (rec.unit_price or 0.0)
            else:
                qty = rec.quantity or rec.requested_quantity or 0.0
                rec.total_amount = qty * (rec.unit_price or 0.0)

    @api.depends(
        "section_key",
        "line_type",
        "budget_type_id",
    )
    def _compute_allocated_budget_amount(self):
        """Keep manually entered allocated amount; do not copy from request amount."""
        for rec in self:
            origin = rec._origin
            rec.allocated_budget_amount = (
                origin.allocated_budget_amount if origin else 0.0
            )

    def _inverse_allocated_budget_amount(self):
        """Allow manual edit of allocated amount."""
        return

    @api.constrains("budget_type_id", "request_id", "request_id.form_type_id")
    def _check_line_type_allowed(self):
        for line in self:
            request = line.request_id
            if not request or not request.form_type_id or not line.budget_type_id:
                continue
            allowed = request.form_type_id.line_type_ids.mapped("budget_type_id")
            if allowed and line.budget_type_id not in allowed:
                raise ValidationError(
                    _("ประเภทงบ '%(budget_type)s' ไม่ได้กำหนดไว้ในแบบฟอร์มคำของบ %(form_type)s")
                    % {
                        "budget_type": line.budget_type_id.name,
                        "form_type": request.form_type_id.name,
                    }
                )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if not res.get("budget_type_id"):
            budget_type = self.env["departmental.budget.request"]._budget_type_from_code(
                self.env.context.get("default_line_type")
            )
            if budget_type:
                res["budget_type_id"] = budget_type.id
        return res

    @api.model_create_multi
    def create(self, vals_list):
        Request = self.env["departmental.budget.request"]
        Request._check_child_mutation_allowed(
            Request.browse(
                [vals.get("request_id") for vals in vals_list if vals.get("request_id")]
            ),
            creating=True,
        )
        default_line_type = self.env.context.get("default_line_type")
        budget_type_model = self.env["vpk.budget.type"]
        for vals in vals_list:
            budget_type = budget_type_model.browse()
            if vals.get("budget_type_id"):
                budget_type = budget_type_model.browse(vals["budget_type_id"])
            elif default_line_type:
                budget_type = self.env["departmental.budget.request"]._budget_type_from_code(
                    default_line_type
                )
                if budget_type:
                    vals["budget_type_id"] = budget_type.id
            if budget_type and budget_type.section_key == "asset":
                asset_qty = (
                    (vals.get("qty_new_purchase") or 0.0)
                    + (vals.get("qty_replacement") or 0.0)
                    + (vals.get("qty_addition") or 0.0)
                )
                vals["requested_quantity"] = asset_qty
                if vals.get("asset_product_id") and not vals.get("unit_price"):
                    product = self.env["product.template"].browse(vals["asset_product_id"])
                    vals["unit_price"] = self._price_from_asset_product(product)
        lines = super().create(vals_list)
        lines.mapped("request_id")._sync_header_totals()
        return lines

    def write(self, vals):
        self.env["departmental.budget.request"]._check_child_mutation_allowed(
            self.mapped("request_id"), vals=vals
        )
        default_line_type = self.env.context.get("default_line_type")
        if default_line_type and not vals.get("budget_type_id"):
            budget_type = self.env["departmental.budget.request"]._budget_type_from_code(
                default_line_type
            )
            if budget_type:
                missing_type_lines = self.filtered(lambda line: not line.budget_type_id)
                if missing_type_lines:
                    missing_type_lines.with_context(default_line_type=False).write(
                        {"budget_type_id": budget_type.id}
                    )
        asset_qty_fields = {"qty_new_purchase", "qty_replacement", "qty_addition"}
        if asset_qty_fields.intersection(vals):
            result = True
            for line in self:
                line_vals = dict(vals)
                if line.section_key == "asset":
                    qty_new = line_vals.get("qty_new_purchase", line.qty_new_purchase)
                    qty_replace = line_vals.get("qty_replacement", line.qty_replacement)
                    qty_add = line_vals.get("qty_addition", line.qty_addition)
                    line_vals["requested_quantity"] = (
                        (qty_new or 0.0) + (qty_replace or 0.0) + (qty_add or 0.0)
                    )
                result = result and super(DepartmentalBudgetRequestLine, line).write(line_vals)
            self.mapped("request_id")._sync_header_totals()
            return result
        res = super().write(vals)
        amount_fields = {
            "unit_price",
            "quantity",
            "requested_quantity",
            "requested_plan_amount",
            "allocated_budget_amount",
            "total_amount",
            "qty_new_purchase",
            "qty_replacement",
            "qty_addition",
        }
        if amount_fields.intersection(vals):
            self.mapped("request_id")._sync_header_totals()
        return res

    def unlink(self):
        self.env["departmental.budget.request"]._check_child_mutation_allowed(
            self.mapped("request_id"), unlinking=True
        )
        return super().unlink()

    @api.depends(
        "prior_year_plan_amount",
        "disbursed_amount",
        "payable_amount",
        "committed_not_received_amount",
    )
    def _compute_material_remaining_amount(self):
        for rec in self:
            rec.remaining_amount = (
                rec.prior_year_plan_amount
                - rec.disbursed_amount
                - rec.payable_amount
                - rec.committed_not_received_amount
            )

    @api.depends(
        "request_id.fiscal_year",
        "request_id.analytic_account_id",
        "request_id.form_type_code",
        "budget_post_id",
        "budget_post_id.account_ids",
        "material_sub_type_id",
        "item_name",
        "budget_type_id",
        "section_key",
        "prior_year_plan_amount",
        "disbursed_amount",
        "remaining_amount",
    )
    def _compute_usage_history(self):
        request_model = self.env["departmental.budget.request"]
        for line in self:
            line.usage_actual_y1 = 0.0
            line.usage_actual_y2 = 0.0
            line.usage_actual_y3 = 0.0
            line.usage_prior_plan_amount = 0.0
            line.usage_prior_disbursed_amount = 0.0
            line.usage_prior_remaining_amount = 0.0
            line.usage_prior_request_name = False

            request = line.request_id
            if not request or not request.fiscal_year:
                continue

            current_be = request_model._fiscal_year_to_be(request.fiscal_year)
            if not current_be:
                continue

            for offset, field_name in (
                (1, "usage_actual_y1"),
                (2, "usage_actual_y2"),
                (3, "usage_actual_y3"),
            ):
                date_from, date_to = request_model._fiscal_period_from_be_year(
                    current_be - offset
                )
                if date_from and date_to:
                    line[field_name] = line._get_analytic_actual_amount(date_from, date_to)

            prior_line = line._find_prior_approved_request_line(current_be - 1)
            if prior_line:
                line.usage_prior_request_name = prior_line.request_id.name
                if prior_line.line_type in SUPPLY_LINE_TYPES:
                    line.usage_prior_plan_amount = prior_line.prior_year_plan_amount
                    line.usage_prior_disbursed_amount = prior_line.disbursed_amount
                    line.usage_prior_remaining_amount = prior_line.remaining_amount
                else:
                    line.usage_prior_plan_amount = prior_line.total_amount
                    line.usage_prior_disbursed_amount = line.usage_actual_y1
                    line.usage_prior_remaining_amount = (
                        prior_line.total_amount - line.usage_actual_y1
                    )
            elif line.line_type in SUPPLY_LINE_TYPES:
                line.usage_prior_plan_amount = line.prior_year_plan_amount
                line.usage_prior_disbursed_amount = line.disbursed_amount
                line.usage_prior_remaining_amount = line.remaining_amount

    def _get_analytic_actual_amount(self, date_from, date_to):
        self.ensure_one()
        analytic_account = self.request_id.analytic_account_id
        account_ids = self.budget_post_id.account_ids.ids
        if not analytic_account or not account_ids:
            return 0.0
        query = """
            SELECT COALESCE(SUM(amount), 0)
            FROM account_analytic_line
            WHERE account_id = %s
              AND date BETWEEN %s AND %s
              AND general_account_id = ANY(%s)
        """
        params = [
            analytic_account.id,
            date_from,
            date_to,
            "{" + ",".join(map(str, account_ids)) + "}",
        ]
        if self.line_type in SUPPLY_LINE_TYPES and self.material_sub_type_id:
            query += " AND material_sub_type_id = %s"
            params.append(self.material_sub_type_id.id)
        self.env.cr.execute(query, tuple(params))
        return self.env.cr.fetchone()[0] or 0.0

    def _find_prior_approved_request_line(self, prior_be_year):
        self.ensure_one()
        if not prior_be_year:
            return self.env["departmental.budget.request.line"]
        request_model = self.env["departmental.budget.request"]
        prior_ce_year = request_model._fiscal_year_to_ce(prior_be_year)
        fiscal_years = {str(prior_be_year)}
        if prior_ce_year:
            fiscal_years.add(str(prior_ce_year))
        domain = [
            ("request_id.analytic_account_id", "=", self.request_id.analytic_account_id.id),
            ("request_id.state", "=", "approved"),
            ("request_id.fiscal_year", "in", list(fiscal_years)),
            ("request_id.form_type_id", "=", self.request_id.form_type_id.id),
            ("budget_post_id", "=", self.budget_post_id.id),
            ("id", "!=", self.id),
        ]
        if self.line_type in SUPPLY_LINE_TYPES and self.material_sub_type_id:
            domain.append(("material_sub_type_id", "=", self.material_sub_type_id.id))
        elif self.item_name:
            domain.append(("item_name", "=", self.item_name))
        return self.env["departmental.budget.request.line"].search(domain, limit=1)

    def action_apply_usage_history_to_material_line(self):
        for line in self:
            if line.line_type not in SUPPLY_LINE_TYPES:
                continue
            vals = {}
            if line.usage_prior_plan_amount:
                vals["prior_year_plan_amount"] = line.usage_prior_plan_amount
            if line.usage_prior_disbursed_amount:
                vals["disbursed_amount"] = line.usage_prior_disbursed_amount
            if line.usage_actual_y1 and not line.usage_prior_disbursed_amount:
                vals["disbursed_amount"] = abs(line.usage_actual_y1)
            if vals:
                line.write(vals)

    @api.depends("is_multiyear", "multiyear_years", "request_id.fiscal_year")
    def _compute_multiyear_end_fiscal_year(self):
        for rec in self:
            if not rec.is_multiyear or not rec.request_id or not rec.request_id.fiscal_year:
                rec.multiyear_end_fiscal_year = False
                continue
            start_be = rec.request_id._fiscal_year_to_be(rec.request_id.fiscal_year)
            years = max(int(rec.multiyear_years or 2), 2)
            rec.multiyear_end_fiscal_year = str(start_be + years - 1) if start_be else False

    @api.onchange("is_multiyear")
    def _onchange_is_multiyear(self):
        for rec in self:
            if rec.is_multiyear:
                if (rec.multiyear_years or 0) < 2:
                    rec.multiyear_years = 3
                if (rec.multiyear_total_amount or 0.0) < (rec.total_amount or 0.0):
                    rec.multiyear_total_amount = rec.total_amount or 0.0
            else:
                rec.multiyear_years = 1
                rec.multiyear_total_amount = 0.0

    def _validate_for_submission(self):
        for rec in self:
            if not rec.budget_post_id:
                raise ValidationError(_("Please specify budget category."))
            if rec.line_type in SUPPLY_LINE_TYPES:
                if not rec.budget_group_id:
                    raise ValidationError(
                        _("Please specify budget group for material budget lines.")
                    )
                if not rec.material_sub_type_id:
                    raise ValidationError(
                        _("กรุณาระบุประเภทวัสดุสำหรับรายการแบบตั้งงบวัสดุ")
                    )
                continue
            if not rec.item_name:
                raise ValidationError(_("Please specify item name/project name."))
            if rec.is_multiyear:
                if (rec.multiyear_years or 0) < 2:
                    raise ValidationError(
                        _(
                            "รายการ '%s' ระบุเป็นงบผูกพันข้ามปี กรุณาระบุจำนวนปีผูกพันอย่างน้อย 2 ปี"
                        )
                        % (rec.item_name or "")
                    )
                if (rec.multiyear_total_amount or 0.0) < (rec.total_amount or 0.0):
                    raise ValidationError(
                        _(
                            "รายการ '%s' วงเงินผูกพันรวมทั้งโครงการ (%s บาท) "
                            "ต้องไม่น้อยกว่างบประมาณงวดปีที่ 1 (%s บาท)"
                        )
                        % (
                            rec.item_name or "",
                            f"{(rec.multiyear_total_amount or 0.0):,.2f}",
                            f"{(rec.total_amount or 0.0):,.2f}",
                        )
                    )
