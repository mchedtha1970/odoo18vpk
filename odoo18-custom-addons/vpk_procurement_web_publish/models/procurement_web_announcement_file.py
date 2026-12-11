# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
import binascii
import os

from odoo import _, fields, models
from odoo.exceptions import UserError

ALLOWED_EXTENSIONS = {
    "pdf": (b"%PDF",),
    "png": (b"\x89PNG",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "zip": (b"PK",),
    "docx": (b"PK",),
    "xlsx": (b"PK",),
    "doc": (b"\xd0\xcf\x11\xe0",),
    "xls": (b"\xd0\xcf\x11\xe0",),
}


class ProcurementWebAnnouncementFile(models.Model):
    _name = "procurement.web.announcement.file"
    _description = "ไฟล์แนบประกาศเว็บไซต์"
    _order = "sequence, id"

    announcement_id = fields.Many2one(
        comodel_name="procurement.web.announcement",
        string="ประกาศ",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(
        string="ชื่อไฟล์",
        required=True,
        help="ชื่อไฟล์ภาษาอังกฤษพร้อมนามสกุล เช่น invitation.pdf",
    )
    title = fields.Char(string="ชื่อที่แสดงบนเว็บ")
    datas = fields.Binary(string="ไฟล์", attachment=True, required=True)
    website_file_id = fields.Integer(string="รหัสไฟล์บนเว็บ", readonly=True, copy=False)
    website_file_url = fields.Char(string="ลิงก์ไฟล์บนเว็บ", readonly=True, copy=False)

    def _raw_bytes(self):
        self.ensure_one()
        if not self.datas:
            return b""
        try:
            return base64.b64decode(self.datas, validate=False)
        except (binascii.Error, ValueError):
            return b""

    def _validate_for_upload(self, max_bytes):
        for rec in self:
            name = (rec.name or "").strip()
            ext = os.path.splitext(name)[1].lower().lstrip(".")
            if ext not in ALLOWED_EXTENSIONS:
                raise UserError(
                    _(
                        "ไฟล์ %(name)s นามสกุลไม่รองรับ ใช้ได้: %(exts)s",
                        name=name or "-",
                        exts=", ".join(sorted(ALLOWED_EXTENSIONS)),
                    )
                )
            if any(ch in name for ch in ("/", "\\")):
                raise UserError(_("ชื่อไฟล์ %s ต้องไม่มี / หรือ \\") % name)
            raw = rec._raw_bytes()
            if not raw:
                raise UserError(_("ไฟล์ %s ไม่มีเนื้อหา") % name)
            if len(raw) > max_bytes:
                raise UserError(
                    _(
                        "ไฟล์ %(name)s ขนาด %(size).2f MB เกินกำหนด %(limit).0f MB",
                        name=name,
                        size=len(raw) / 1048576,
                        limit=max_bytes / 1048576,
                    )
                )
            if not raw.startswith(ALLOWED_EXTENSIONS[ext]):
                raise UserError(
                    _("เนื้อไฟล์ %s ไม่ตรงกับนามสกุล กรุณาตรวจไฟล์") % name
                )
