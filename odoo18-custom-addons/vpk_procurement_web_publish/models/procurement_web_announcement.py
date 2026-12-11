# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import logging
import re
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from lxml import etree, html as lxml_html
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round

from .procurement_web_method_map import API_METHOD_LABELS, API_METHODS

_logger = logging.getLogger(__name__)

ICT = ZoneInfo("Asia/Bangkok")
ERP_REF_RE = re.compile(r"^[A-Za-z0-9._\-/]{1,64}$")
EGP_NO_RE = re.compile(r"^[A-Za-z0-9._\-/]{1,30}$")

ANNOUNCE_TYPES = [
    ("plan", "ประกาศเผยแพร่แผนการจัดซื้อจัดจ้าง"),
    ("draft_tor", "ร่างประกาศและร่างเอกสารประกวดราคา"),
    ("invitation", "ประกาศเชิญชวน"),
    ("winner", "ประกาศผู้ชนะการเสนอราคา"),
    ("cancel", "ประกาศยกเลิก"),
    ("summary", "สรุปผลการจัดซื้อจัดจ้าง (สขร.1)"),
    ("price", "ราคากลาง"),
    ("other", "อื่น ๆ"),
]

REF_SUFFIX = {
    "draft_tor": "TOR",
    "invitation": "INV",
    "winner": "WIN",
    "cancel": "CAN",
    "summary": "SUM",
    "price": "PRC",
    "other": "OTH",
}

FILE_BASENAME = {
    "plan": "plan",
    "draft_tor": "tor",
    "invitation": "invitation",
    "winner": "winner",
}

ALLOWED_TAGS = {
    "p", "br", "strong", "em", "ul", "ol", "li", "table", "thead", "tbody",
    "tr", "th", "td", "a", "h2", "h3", "h4",
}
DROP_WITH_CONTENT = {"script", "iframe", "style", "object", "embed", "noscript"}
USER_FIELDS = ("title", "content", "department", "external_url")

RETRY_DELAYS_MIN = (1, 5, 15, 15)
MAX_RETRIES = 5
STALE_SENDING = timedelta(minutes=3)


class ProcurementWebAnnouncement(models.Model):
    _name = "procurement.web.announcement"
    _description = "ประกาศจัดซื้อจัดจ้างบนเว็บไซต์โรงพยาบาล"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _rec_name = "title"

    erp_ref = fields.Char(
        string="ERP Ref",
        size=64,
        required=True,
        copy=False,
        index=True,
        tracking=True,
        help="รหัสอ้างอิงที่ส่งเว็บไซต์ ส่งรหัสเดิมซ้ำ = อัปเดตข่าวเดิม แยกตัวพิมพ์เล็ก/ใหญ่",
    )
    announce_type = fields.Selection(
        selection=ANNOUNCE_TYPES,
        string="ประเภทประกาศ",
        required=True,
        tracking=True,
    )
    method = fields.Selection(selection=API_METHODS, string="วิธีจัดหา")
    title = fields.Char(string="หัวข้อประกาศ", size=300, required=True, tracking=True)
    content = fields.Html(string="เนื้อหา", sanitize=True)
    excerpt = fields.Char(string="ข้อความย่อ", size=300)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="บริษัท",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    budget = fields.Float(string="วงเงินงบประมาณ (บาท)", digits=(16, 2))
    egp_project_no = fields.Char(string="เลขที่โครงการ e-GP", size=30)
    announce_date = fields.Date(string="วันที่ประกาศ")
    fiscal_year = fields.Integer(string="ปีงบประมาณ (พ.ศ.)")
    department = fields.Char(
        string="หน่วยงาน",
        size=200,
        default=lambda self: self._default_department(),
    )
    external_url = fields.Char(string="ลิงก์ภายนอก (e-GP)")
    attachment_policy = fields.Selection(
        selection=[
            ("keep", "คงไฟล์เดิมบนเว็บ"),
            ("replace", "แทนที่ด้วยไฟล์ชุดนี้"),
            ("clear", "ลบไฟล์แนบทั้งหมด"),
        ],
        string="ไฟล์แนบในการส่งครั้งถัดไป",
        required=True,
        default="replace",
    )
    file_ids = fields.One2many(
        comodel_name="procurement.web.announcement.file",
        inverse_name="announcement_id",
        string="ไฟล์แนบ",
        copy=False,
    )
    requisition_id = fields.Many2one(
        comodel_name="purchase.requisition",
        string="โครงการ (กระบวนการ e-GP)",
        ondelete="set null",
        index=True,
    )
    source_model = fields.Char(string="โมเดลต้นทาง", readonly=True, copy=False)
    source_res_id = fields.Integer(string="รหัสต้นทาง", readonly=True, copy=False)

    sync_state = fields.Selection(
        selection=[
            ("draft", "ยังไม่ส่ง"),
            ("queued", "รอส่ง"),
            ("sending", "กำลังส่ง"),
            ("synced", "ส่งแล้ว"),
            ("failed", "ส่งไม่ผ่าน"),
            ("trashed", "อยู่ในถังขยะบนเว็บ"),
        ],
        string="สถานะคิว",
        required=True,
        default="draft",
        copy=False,
        tracking=True,
    )
    website_status = fields.Selection(
        selection=[
            ("pending", "รอเจ้าหน้าที่เว็บตรวจ"),
            ("publish", "เผยแพร่แล้ว"),
            ("draft", "ซ่อน/ถอนแล้ว"),
        ],
        string="สถานะบนเว็บ",
        readonly=True,
        copy=False,
    )
    last_action = fields.Char(string="ผลล่าสุดจากเว็บ", readonly=True, copy=False)
    post_id = fields.Integer(string="Post ID", readonly=True, copy=False)
    public_url = fields.Char(string="ลิงก์ข่าวบนเว็บ", readonly=True, copy=False)
    pending_title = fields.Char(string="หัวข้อฉบับรออนุมัติ", readonly=True, copy=False)
    pending_received_at = fields.Datetime(string="ส่งฉบับแก้ไขเมื่อ", readonly=True, copy=False)
    rejected_at = fields.Datetime(string="เว็บไม่อนุมัติเมื่อ", readonly=True, copy=False)
    withdrawn_at = fields.Datetime(string="ถอนเมื่อ", readonly=True, copy=False)
    synced_at = fields.Datetime(string="ซิงก์ล่าสุด", readonly=True, copy=False)
    next_retry_at = fields.Datetime(string="ส่งใหม่เวลา", readonly=True, copy=False)
    retry_count = fields.Integer(string="ลองใหม่ (ครั้ง)", readonly=True, copy=False)
    last_error = fields.Text(string="ข้อผิดพลาดล่าสุด", readonly=True, copy=False)
    display_state = fields.Selection(
        selection=[
            ("draft", "ยังไม่ส่ง"),
            ("queued", "รอส่ง"),
            ("awaiting_review", "รอเจ้าหน้าที่เว็บตรวจ"),
            ("pending_approval", "รออนุมัติการแก้ไข"),
            ("rejected", "เว็บไม่อนุมัติการแก้ไข"),
            ("published", "เผยแพร่แล้ว"),
            ("withdrawn", "ถอนแล้ว"),
            ("failed", "ส่งไม่ผ่าน"),
            ("trashed", "อยู่ในถังขยะบนเว็บ"),
        ],
        string="สถานะ",
        compute="_compute_display_state",
        store=True,
    )
    log_ids = fields.One2many(
        comodel_name="procurement.web.announcement.log",
        inverse_name="announcement_id",
        string="ประวัติการส่ง",
        readonly=True,
    )
    log_count = fields.Integer(compute="_compute_log_count")
    has_source = fields.Boolean(compute="_compute_has_source")

    _sql_constraints = [
        (
            "procurement_web_erp_ref_uniq",
            "unique(erp_ref)",
            "ERP Ref นี้มีประกาศอยู่แล้ว",
        ),
    ]

    # ------------------------------------------------------------------
    # Defaults / computes / constraints
    # ------------------------------------------------------------------
    @api.model
    def _default_department(self):
        return (
            self.env["ir.config_parameter"].sudo().get_param(
                "vpk_procurement_web.department", "กลุ่มงานพัสดุ"
            )
            or "กลุ่มงานพัสดุ"
        )

    @api.depends(
        "sync_state",
        "pending_received_at",
        "rejected_at",
        "website_status",
        "last_action",
    )
    def _compute_display_state(self):
        for rec in self:
            if rec.sync_state == "failed":
                state = "failed"
            elif rec.sync_state == "trashed":
                state = "trashed"
            elif rec.sync_state in ("queued", "sending"):
                state = "queued"
            elif rec.pending_received_at:
                state = "pending_approval"
            elif rec.rejected_at:
                state = "rejected"
            elif rec.website_status == "publish":
                state = "published"
            elif rec.website_status == "pending":
                state = "awaiting_review"
            elif rec.website_status == "draft" and rec.last_action == "withdrawn":
                state = "withdrawn"
            else:
                state = "draft"
            rec.display_state = state

    def _compute_log_count(self):
        groups = self.env["procurement.web.announcement.log"]._read_group(
            [("announcement_id", "in", self.ids)], ["announcement_id"], ["__count"]
        )
        counts = {announcement.id: count for announcement, count in groups}
        for rec in self:
            rec.log_count = counts.get(rec.id, 0)

    def _compute_has_source(self):
        for rec in self:
            rec.has_source = bool(rec.source_model and rec.source_res_id)

    @api.constrains("erp_ref")
    def _check_erp_ref(self):
        for rec in self:
            if not ERP_REF_RE.match(rec.erp_ref or ""):
                raise ValidationError(
                    _(
                        "ERP Ref %s ไม่ถูกต้อง ใช้ได้ A-Z a-z 0-9 . _ - / "
                        "ยาวไม่เกิน 64 ตัว"
                    )
                    % (rec.erp_ref or "")
                )

    @api.constrains("fiscal_year", "egp_project_no", "external_url")
    def _check_values(self):
        for rec in self:
            if rec.fiscal_year and not 2500 <= rec.fiscal_year <= 2700:
                raise ValidationError(_("ปีงบประมาณต้องเป็น พ.ศ. เช่น 2570"))
            if rec.egp_project_no and not EGP_NO_RE.match(rec.egp_project_no):
                raise ValidationError(
                    _("เลขที่โครงการ e-GP ใช้ได้ตัวเลข/ตัวอักษร . _ - / ไม่เกิน 30 ตัว")
                )
            url = rec.external_url or ""
            if url and (
                not url.lower().startswith(("http://", "https://")) or " " in url
            ):
                raise ValidationError(_("ลิงก์ภายนอกต้องขึ้นต้น http:// หรือ https://"))

    @api.constrains("source_model", "source_res_id", "announce_type")
    def _check_source_unique(self):
        for rec in self:
            if not rec.source_model or not rec.source_res_id:
                continue
            duplicate = self.search_count(
                [
                    ("id", "!=", rec.id),
                    ("source_model", "=", rec.source_model),
                    ("source_res_id", "=", rec.source_res_id),
                    ("announce_type", "=", rec.announce_type),
                ]
            )
            if duplicate:
                raise ValidationError(_("เอกสารต้นทางนี้มีประกาศประเภทเดียวกันอยู่แล้ว"))

    # ------------------------------------------------------------------
    # ORM
    # ------------------------------------------------------------------
    def write(self, vals):
        if "file_ids" in vals and "attachment_policy" not in vals:
            vals = dict(vals, attachment_policy="replace")
        return super().write(vals)

    def unlink(self):
        if not self.env.su and not self.env.user.has_group("purchase.group_purchase_manager"):
            raise UserError(_("เฉพาะผู้จัดการจัดซื้อลบประกาศได้"))
        for rec in self:
            if rec.post_id or rec.sync_state != "draft":
                raise UserError(
                    _("ประกาศ %s ส่งขึ้นเว็บแล้ว ลบไม่ได้ ให้ใช้ปุ่มถอนประกาศแทน")
                    % rec.erp_ref
                )
        return super().unlink()

    @api.onchange("requisition_id", "announce_type")
    def _onchange_suggest_ref(self):
        if self.erp_ref or not self.requisition_id or not self.announce_type:
            return
        suffix = REF_SUFFIX.get(self.announce_type)
        if suffix:
            self.erp_ref = self._ref_for_requisition(self.requisition_id, suffix)
        requisition = self.requisition_id
        if not self.egp_project_no and requisition.egp_reference:
            no = requisition.egp_reference.strip()
            self.egp_project_no = no if EGP_NO_RE.match(no) else False
        if not self.budget:
            self.budget = requisition.purchase_request_amount_total
        if not self.method and requisition.procurement_method_id:
            self.method = self.env["procurement.web.method.map"]._resolve(
                requisition.procurement_method_id
            )
        if not self.title:
            label = dict(ANNOUNCE_TYPES).get(self.announce_type, "")
            self.title = ("%s %s" % (label, requisition.egp_project_name or requisition.name))[:300]

    # ------------------------------------------------------------------
    # Helpers used by source documents
    # ------------------------------------------------------------------
    @api.model
    def _sanitize_ref(self, raw, max_len=64):
        value = re.sub(r"[^A-Za-z0-9._\-/]", "-", (raw or "").strip())
        value = re.sub(r"-{2,}", "-", value).strip("-")
        value = value[:max_len].rstrip("-")
        if not value:
            raise UserError(_("สร้าง ERP Ref ไม่ได้ เพราะเลขเอกสารต้นทางว่าง"))
        return value

    @api.model
    def _ref_for_requisition(self, requisition, suffix):
        suffix = "-" + suffix
        base = self._sanitize_ref(requisition.name, max_len=64 - len(suffix))
        return base + suffix

    @api.model
    def _fiscal_year_from_date(self, value):
        value = value or fields.Date.context_today(self)
        year = value.year + 1 if value.month >= 10 else value.year
        return year + 543

    @api.model
    def _egp_no(self, value):
        value = (value or "").strip()
        return value if EGP_NO_RE.match(value) else False

    @api.model
    def _file_commands(self, announce_type, files):
        """files: list of (binary_b64, original_filename, display_title)."""
        base = FILE_BASENAME.get(announce_type, "attachment")
        commands = [(5, 0, 0)]
        used = set()
        for index, (datas, filename, title) in enumerate(files, start=1):
            ext = (filename or "").rsplit(".", 1)[-1].lower() if "." in (filename or "") else "pdf"
            name = "%s.%s" % (base, ext)
            counter = 2
            while name in used:
                name = "%s-%s.%s" % (base, counter, ext)
                counter += 1
            used.add(name)
            commands.append(
                (0, 0, {"sequence": index * 10, "name": name, "title": title, "datas": datas})
            )
        return commands

    @api.model
    def _get_or_create_from_source(self, source, announce_type, vals, files):
        domain = [
            ("source_model", "=", source._name),
            ("source_res_id", "=", source.id),
            ("announce_type", "=", announce_type),
        ]
        record = self.search(domain, limit=1)
        if not record:
            record = self.search([("erp_ref", "=", vals["erp_ref"])], limit=1)
        values = dict(vals)
        values.update(
            {
                "announce_type": announce_type,
                "source_model": source._name,
                "source_res_id": source.id,
                "file_ids": self._file_commands(announce_type, files),
                "attachment_policy": "replace",
            }
        )
        if record:
            for field_name in USER_FIELDS:
                if record[field_name]:
                    values.pop(field_name, None)
            if record.post_id or record.sync_state != "draft":
                values.pop("erp_ref", None)
            record.write(values)
        else:
            record = self.create(values)
        return record

    def _open_form(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("ประกาศเว็บไซต์โรงพยาบาล"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    # ------------------------------------------------------------------
    # Payload
    # ------------------------------------------------------------------
    @api.model
    def _clean_content(self, value):
        if not value:
            return ""
        try:
            fragments = lxml_html.fragments_fromstring(str(value))
        except (etree.ParserError, ValueError):
            return str(escape(str(value)))
        wrapper = lxml_html.Element("div")
        for fragment in fragments:
            if isinstance(fragment, str):
                if len(wrapper):
                    wrapper[-1].tail = (wrapper[-1].tail or "") + fragment
                else:
                    wrapper.text = (wrapper.text or "") + fragment
            else:
                wrapper.append(fragment)
        for node in list(wrapper.iter()):
            if node is wrapper:
                continue
            if isinstance(node, etree._Comment) or isinstance(node, etree._ProcessingInstruction):
                node.drop_tree()
                continue
            tag = node.tag.lower() if isinstance(node.tag, str) else ""
            if tag in DROP_WITH_CONTENT:
                node.drop_tree()
                continue
            if tag not in ALLOWED_TAGS:
                node.drop_tag()
                continue
            href = node.get("href") if tag == "a" else None
            for attr in list(node.attrib):
                del node.attrib[attr]
            if href and href.strip().lower().startswith(("http://", "https://", "mailto:")):
                node.set("href", href.strip())
        result = (wrapper.text and escape(wrapper.text)) or ""
        return str(result) + "".join(
            etree.tostring(child, encoding="unicode", method="html") for child in wrapper
        )

    def _default_content_html(self):
        self.ensure_one()
        parts = [Markup("<p><strong>%s</strong></p>") % self.title]
        if self.egp_project_no:
            parts.append(Markup("<p>เลขที่โครงการ e-GP: %s</p>") % self.egp_project_no)
        if self.budget:
            parts.append(Markup("<p>วงเงินงบประมาณ: %s บาท</p>") % "{:,.2f}".format(self.budget))
        if self.method:
            parts.append(Markup("<p>วิธีจัดหา: %s</p>") % API_METHOD_LABELS[self.method])
        return str(Markup("").join(parts))

    def _prepare_payload(self):
        self.ensure_one()
        payload = {
            "erp_ref": self.erp_ref,
            "title": (self.title or "")[:300],
            "announce_type": self.announce_type,
        }
        if self.method:
            payload["method"] = self.method
        if self.budget:
            payload["budget"] = float_round(self.budget, precision_digits=2)
        if self.egp_project_no:
            payload["egp_project_no"] = self.egp_project_no
        if self.announce_date:
            payload["announce_date"] = self.announce_date.strftime("%Y-%m-%d")
        if self.fiscal_year:
            payload["fiscal_year"] = int(self.fiscal_year)
        if self.department:
            payload["department"] = self.department[:200]
        if self.external_url:
            payload["external_url"] = self.external_url
        content = self._clean_content(self.content) if self.content else ""
        if not re.sub(r"<[^>]+>|\s", "", content):
            content = self._default_content_html()
        payload["content"] = content
        if self.excerpt:
            payload["excerpt"] = self.excerpt[:300]
        if self.attachment_policy == "clear":
            payload["attachments"] = []
        elif self.attachment_policy == "replace":
            payload["attachments"] = [
                {
                    "name": file.name,
                    "title": file.title or file.name,
                    "content_base64": (
                        file.datas.decode() if isinstance(file.datas, bytes) else file.datas
                    ).replace("\n", ""),
                }
                for file in self.file_ids
            ]
        return payload

    def _check_ready_to_queue(self):
        icp = self.env["ir.config_parameter"].sudo()
        max_mb = int(icp.get_param("vpk_procurement_web.max_file_mb", 10) or 10)
        max_files = int(icp.get_param("vpk_procurement_web.max_files", 20) or 20)
        for rec in self:
            if rec.sync_state in ("sending", "trashed"):
                raise UserError(
                    _("ประกาศ %s อยู่ในสถานะที่ส่งไม่ได้ (%s)")
                    % (rec.erp_ref, dict(rec._fields["sync_state"].selection)[rec.sync_state])
                )
            if rec.attachment_policy == "replace":
                if len(rec.file_ids) > max_files:
                    raise UserError(
                        _("ประกาศ %(ref)s มีไฟล์ %(count)s ไฟล์ เกินกำหนด %(max)s ไฟล์",
                          ref=rec.erp_ref, count=len(rec.file_ids), max=max_files)
                    )
                rec.file_ids._validate_for_upload(max_mb * 1048576)

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------
    @api.model
    def _is_enabled(self):
        icp = self.env["ir.config_parameter"].sudo()
        return icp.get_param("vpk_procurement_web.enabled") in ("True", "1", "true")

    def action_queue(self):
        if not self._is_enabled():
            raise UserError(
                _("ยังปิดการเชื่อมต่อเว็บไซต์โรงพยาบาลอยู่ ให้ผู้ดูแลระบบเปิดที่ ตั้งค่า > จัดซื้อ")
            )
        self._check_ready_to_queue()
        self.write(
            {
                "sync_state": "queued",
                "next_retry_at": False,
                "retry_count": 0,
                "last_error": False,
            }
        )
        cron = self.env.ref(
            "vpk_procurement_web_publish.ir_cron_procurement_web_push", raise_if_not_found=False
        )
        if cron:
            cron.sudo()._trigger()
        return True

    def action_refresh_status(self):
        client = self.env["procurement.web.client"]
        for rec in self:
            if not rec.post_id and rec.sync_state not in ("synced", "trashed"):
                raise UserError(_("ประกาศ %s ยังไม่เคยส่งขึ้นเว็บ") % rec.erp_ref)
            client.fetch(rec)
        return True

    def action_open_withdraw_wizard(self):
        self.ensure_one()
        if not self.env.user.has_group("purchase.group_purchase_manager"):
            raise UserError(_("เฉพาะผู้จัดการจัดซื้อถอนประกาศได้"))
        if not self.post_id:
            raise UserError(_("ประกาศนี้ยังไม่อยู่บนเว็บ"))
        if self.sync_state == "trashed":
            raise UserError(_("ข่าวอยู่ในถังขยะบนเว็บ ให้เจ้าหน้าที่เว็บกู้คืนก่อน"))
        return {
            "type": "ir.actions.act_window",
            "name": _("ถอนประกาศจากเว็บไซต์"),
            "res_model": "procurement.web.withdraw.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_announcement_id": self.id},
        }

    def action_reset_draft(self):
        for rec in self:
            if rec.sync_state not in ("failed", "queued"):
                raise UserError(_("กลับเป็นยังไม่ส่งได้เฉพาะรายการที่รอส่งหรือส่งไม่ผ่าน"))
        self.write({"sync_state": "draft", "next_retry_at": False})
        return True

    def action_open_source(self):
        self.ensure_one()
        if not self.has_source:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": self.source_model,
            "res_id": self.source_res_id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    def action_open_public_url(self):
        self.ensure_one()
        if not self.public_url:
            raise UserError(_("ข่าวยังไม่เผยแพร่บนเว็บ"))
        return {"type": "ir.actions.act_url", "url": self.public_url, "target": "new"}

    def action_view_logs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("ประวัติการส่ง"),
            "res_model": "procurement.web.announcement.log",
            "view_mode": "list,form",
            "domain": [("announcement_id", "=", self.id)],
        }

    # ------------------------------------------------------------------
    # Response handling
    # ------------------------------------------------------------------
    @api.model
    def _parse_remote_datetime(self, value):
        if not value or not isinstance(value, str):
            return False
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return False
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ICT)
        return parsed.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

    def _apply_remote_state(self, data, http_status=None):
        """Store the announcement state returned by POST / GET / DELETE."""
        self.ensure_one()
        data = data or {}
        pending = data.get("pending") if isinstance(data.get("pending"), dict) else None
        vals = {
            "post_id": data.get("post_id") or self.post_id,
            "website_status": data.get("status")
            if data.get("status") in ("pending", "publish", "draft")
            else self.website_status,
            "last_action": data.get("action") or self.last_action,
            "public_url": data.get("url") or False,
            "synced_at": self._parse_remote_datetime(data.get("synced_at"))
            or fields.Datetime.now(),
            "withdrawn_at": self._parse_remote_datetime(data.get("withdrawn_at")),
            "rejected_at": self._parse_remote_datetime(data.get("rejected_at")),
            "pending_title": pending.get("title") if pending else False,
            "pending_received_at": (
                self._parse_remote_datetime(pending.get("received_at"))
                or fields.Datetime.now()
            )
            if pending
            else False,
        }
        self.write(vals)
        files_by_order = list(self.file_ids)
        remote_files = data.get("attachments") or []
        if self.attachment_policy != "keep" and len(remote_files) == len(files_by_order):
            for local, remote in zip(files_by_order, remote_files):
                local.write(
                    {
                        "website_file_id": remote.get("id") or 0,
                        "website_file_url": remote.get("url") or False,
                    }
                )

    def _apply_push_success(self, http_status, data):
        self.ensure_one()
        before = (self.display_state, self.public_url)
        self._apply_remote_state(data, http_status)
        self.write(
            {
                "sync_state": "synced",
                "retry_count": 0,
                "next_retry_at": False,
                "last_error": False,
                "attachment_policy": "keep",
            }
        )
        action = (data or {}).get("action")
        if http_status == 202 or action == "pending_approval":
            self.message_post(
                body=_(
                    "เว็บรับฉบับแก้ไขแล้ว แต่ข่าวบนเว็บยังเป็นฉบับเดิม "
                    "จนกว่าเจ้าหน้าที่เว็บจะอนุมัติ"
                )
            )
        elif action == "created":
            self.message_post(body=_("ส่งประกาศขึ้นเว็บไซต์แล้ว (Post ID %s)") % self.post_id)
        elif action == "updated":
            self.message_post(body=_("อัปเดตประกาศบนเว็บไซต์แล้ว"))
        if before != (self.display_state, self.public_url) and self.public_url:
            self.message_post(body=Markup(_("ข่าวเผยแพร่บนเว็บแล้ว: <a href='%s' target='_blank'>%s</a>")) % (self.public_url, self.public_url))

    def _apply_fetch_result(self, http_status, data):
        self.ensure_one()
        before_state = self.display_state
        if http_status == 200:
            self._apply_remote_state(data, http_status)
            if self.sync_state == "trashed":
                self.sync_state = "synced"
            self.last_error = False
            if before_state != self.display_state:
                if self.display_state == "rejected":
                    self.message_post(body=_("เจ้าหน้าที่เว็บไม่อนุมัติฉบับแก้ไขล่าสุด ข่าวบนเว็บยังเป็นฉบับเดิม"))
                elif self.display_state == "published" and self.public_url:
                    self.message_post(
                        body=Markup(_("ข่าวเผยแพร่บนเว็บแล้ว: <a href='%s' target='_blank'>%s</a>"))
                        % (self.public_url, self.public_url)
                    )
            return
        code = self._error_code(data)
        if http_status == 409 and code == "erp_trashed":
            self._mark_trashed()
            return
        self.last_error = self._error_text(http_status, data)

    def _apply_withdraw_result(self, http_status, data):
        self.ensure_one()
        if http_status == 200:
            self._apply_remote_state(data, http_status)
            self.write(
                {
                    "sync_state": "synced",
                    "last_action": "withdrawn",
                    "website_status": "draft",
                    "withdrawn_at": self.withdrawn_at or fields.Datetime.now(),
                    "last_error": False,
                }
            )
            self.message_post(body=_("ถอนประกาศจากเว็บไซต์แล้ว"))
            return False
        code = self._error_code(data)
        if http_status == 409 and code == "erp_trashed":
            self._mark_trashed()
        message = self._error_text(http_status, data)
        self.last_error = message
        return message

    def _mark_trashed(self):
        self.write(
            {
                "sync_state": "trashed",
                "next_retry_at": False,
                "last_error": _("เจ้าหน้าที่เว็บย้ายข่าวลงถังขยะ ให้เจ้าหน้าที่เว็บกู้คืนก่อนส่งใหม่"),
            }
        )
        self.message_post(body=_("ข่าวนี้อยู่ในถังขยะบนเว็บไซต์ ส่งซ้ำหรือถอนไม่ได้จนกว่าเจ้าหน้าที่เว็บจะกู้คืน"))

    @api.model
    def _error_code(self, data):
        return (data or {}).get("code") if isinstance(data, dict) else None

    @api.model
    def _error_text(self, http_status, data):
        code = self._error_code(data) or ""
        messages = {
            "erp_https_required": _("เรียกผ่าน HTTP ให้แจ้งโรงพยาบาลออก API key ใหม่"),
            "erp_ip_forbidden": _("IP เซิร์ฟเวอร์ ERP ไม่อยู่ในรายการที่เว็บอนุญาต"),
            "erp_unauthorized": _("API key ไม่ถูกต้อง"),
            "erp_locked": _("API key ผิดบ่อยจนถูกล็อก ให้ตรวจ API key"),
            "erp_disabled": _("โรงพยาบาลปิด API ชั่วคราว"),
            "erp_not_found": _("ไม่พบประกาศนี้บนเว็บ"),
        }
        data = data if isinstance(data, dict) else {}
        if http_status == 0:
            text = _("เชื่อมต่อเว็บไซต์ไม่ได้: %s") % (data.get("message") or "")
        elif http_status == 403 and code == "erp_attachment":
            text = _("เว็บไม่รับไฟล์แนบแบบ URL ตรวจ payload ไฟล์แนบ")
        else:
            text = messages.get(code) or data.get("message") or _("เว็บตอบ HTTP %s") % http_status
        detail = data.get("data") if isinstance(data.get("data"), dict) else {}
        errors = detail.get("errors")
        head = "HTTP %s %s" % (http_status, code) if code else "HTTP %s" % http_status
        lines = ["%s: %s" % (head, text)]
        if isinstance(errors, dict):
            lines += ["- %s: %s" % (key, value) for key, value in errors.items()]
        return "\n".join(lines)

    def _apply_push_failure(self, http_status, data):
        self.ensure_one()
        code = self._error_code(data)
        now = fields.Datetime.now()
        text = self._error_text(http_status, data)
        if http_status == 409 and code == "erp_trashed":
            self._mark_trashed()
            return
        if http_status == 409:
            self.write({"sync_state": "queued", "next_retry_at": now + timedelta(seconds=10), "last_error": text})
            return
        if http_status == 429 and code == "erp_locked":
            self.write({"sync_state": "failed", "next_retry_at": False, "last_error": text})
            self.message_post(body=text)
            return
        if http_status == 429:
            self.write({"sync_state": "queued", "next_retry_at": now + timedelta(seconds=60), "last_error": text})
            return
        if http_status == 503:
            self.write({"sync_state": "queued", "next_retry_at": now + timedelta(minutes=15), "last_error": text})
            return
        if http_status in (0, 500, 502) or http_status > 503:
            count = self.retry_count + 1
            if count >= MAX_RETRIES:
                self.write({"sync_state": "failed", "retry_count": count, "next_retry_at": False, "last_error": text})
                self.message_post(body=_("ส่งประกาศขึ้นเว็บไม่สำเร็จครบ %s ครั้ง แจ้งผู้ดูแลระบบ\n%s") % (count, text))
                return
            delay = RETRY_DELAYS_MIN[min(count, len(RETRY_DELAYS_MIN)) - 1]
            self.write(
                {
                    "sync_state": "queued",
                    "retry_count": count,
                    "next_retry_at": now + timedelta(minutes=delay),
                    "last_error": text,
                }
            )
            return
        self.write({"sync_state": "failed", "next_retry_at": False, "last_error": text})
        self.message_post(body=_("ส่งประกาศไม่ผ่าน ไม่ส่งซ้ำอัตโนมัติ\n%s") % text)

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------
    @api.model
    def _commit_if_allowed(self):
        if not getattr(threading.current_thread(), "testing", False):
            self.env.cr.commit()  # pylint: disable=invalid-commit

    @api.model
    def _cron_push_queue(self, limit=20):
        if not self._is_enabled():
            return
        stale = fields.Datetime.now() - STALE_SENDING
        self.search([("sync_state", "=", "sending"), ("write_date", "<", stale)]).write(
            {"sync_state": "queued"}
        )
        now = fields.Datetime.now()
        self.flush_model(["sync_state", "next_retry_at"])
        self.env.cr.execute(
            """
            SELECT id FROM procurement_web_announcement
             WHERE sync_state = 'queued'
               AND (next_retry_at IS NULL OR next_retry_at <= %s)
             ORDER BY id
             LIMIT %s
             FOR UPDATE SKIP LOCKED
            """,
            (now, limit),
        )
        ids = [row[0] for row in self.env.cr.fetchall()]
        client = self.env["procurement.web.client"]
        for rec in self.browse(ids):
            try:
                with self.env.cr.savepoint():
                    client.push(rec)
            except UserError as error:
                _logger.warning("Web publish push skipped for %s: %s", rec.erp_ref, error)
                rec.invalidate_recordset()
                rec._apply_push_failure(0, {"message": str(error)})
            except Exception as error:  # noqa: BLE001
                _logger.exception("Web publish push failed for %s", rec.erp_ref)
                rec.invalidate_recordset()
                rec._apply_push_failure(0, {"message": str(error)})
            self._commit_if_allowed()

    @api.model
    def _cron_refresh_status(self, limit=50):
        if self._is_enabled():
            records = self.search(
                [
                    ("sync_state", "=", "synced"),
                    "|",
                    ("website_status", "=", "pending"),
                    ("pending_received_at", "!=", False),
                ],
                limit=limit,
                order="synced_at asc, id",
            )
            client = self.env["procurement.web.client"]
            for rec in records:
                try:
                    with self.env.cr.savepoint():
                        client.fetch(rec)
                except Exception:  # noqa: BLE001
                    _logger.exception("Web publish status refresh failed for %s", rec.erp_ref)
                    rec.invalidate_recordset()
                self._commit_if_allowed()
        self.env["procurement.web.announcement.log"]._gc_old_logs()
