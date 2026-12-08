# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
import io
import re
from string import ascii_uppercase

from markupsafe import Markup

from odoo import _, fields, models
from odoo.exceptions import UserError

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None

try:
    import xlsxwriter
except ImportError:  # pragma: no cover
    xlsxwriter = None

SHEET_NAME = "ราคาเสนอ"
META_SHEET = "_vpk"
HEADER_ROW = 4
COLUMNS = [
    ("รหัสบรรทัด (ห้ามแก้)", 12),
    ("ผู้เสนอราคา", 32),
    ("รหัสสินค้า", 14),
    ("สินค้า", 40),
    ("คำอธิบายรายการซื้อใน e-GP", 40),
    ("ปริมาณ", 12),
    ("หน่วย", 14),
    ("งบประมาณต่อหน่วย", 16),
    ("งบประมาณที่ตั้ง", 18),
    ("ราคาต่อหน่วยที่เสนอ", 18),
    ("ราคารวมที่เสนอ", 18),
]
COL_ID, COL_QTY, COL_UNIT_PRICE, COL_SUBTOTAL = 1, 6, 10, 11


def _col_letter(index):
    """1-based column index -> Excel letter (supports >26)."""
    result = []
    while index:
        index, rem = divmod(index - 1, 26)
        result.append(ascii_uppercase[rem])
    return "".join(reversed(result))


def _require_openpyxl():
    if openpyxl is None:
        raise UserError(_("เซิร์ฟเวอร์ยังไม่ได้ติดตั้ง openpyxl"))


def _require_xlsxwriter():
    if xlsxwriter is None:
        raise UserError(_("เซิร์ฟเวอร์ยังไม่ได้ติดตั้ง xlsxwriter"))


def _safe_xlsx_filename(name):
    """Replace characters illegal in download/file names (e.g. / in EGP/2026/0206)."""
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", (name or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip(" ._")
    return cleaned or "export"


class PurchaseRequisition(models.Model):
    _inherit = "purchase.requisition"

    def _egp_bid_excel_lines(self):
        self.ensure_one()
        return self.egp_bid_line_ids.sorted(
            lambda line: (line.partner_id.display_name or "", line.id)
        )

    def action_export_egp_bid_excel(self):
        self.ensure_one()
        # Use xlsxwriter: openpyxl 3.1 emits invalid OOXML that Excel for Mac repairs
        # (+00:00Z timestamps, absolute /xl/ rels, empty patternFill, empty formula <v>).
        _require_xlsxwriter()
        lines = self._egp_bid_excel_lines()
        if not lines:
            raise UserError(_("ยังไม่มีผู้เสนอราคาในตาราง กดเพิ่มผู้เสนอราคาก่อน"))

        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer, {"in_memory": True, "strings_to_urls": False})
        ws = workbook.add_worksheet(SHEET_NAME)
        meta = workbook.add_worksheet(META_SHEET)
        meta.hide()

        border = {"border": 1, "border_color": "#999999"}
        title_fmt = workbook.add_format({"bold": True, "font_size": 14})
        note_fmt = workbook.add_format({"text_wrap": True})
        header_fmt = workbook.add_format(
            {
                **border,
                "bold": True,
                "bg_color": "#D9E1F2",
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
            }
        )
        locked_fmt = workbook.add_format({**border, "bg_color": "#F2F2F2", "valign": "top"})
        locked_wrap_fmt = workbook.add_format(
            {**border, "bg_color": "#F2F2F2", "valign": "top", "text_wrap": True}
        )
        locked_qty_fmt = workbook.add_format(
            {**border, "bg_color": "#F2F2F2", "num_format": "#,##0.##"}
        )
        locked_money_fmt = workbook.add_format(
            {**border, "bg_color": "#F2F2F2", "num_format": "#,##0.00"}
        )
        input_fmt = workbook.add_format(
            {**border, "bg_color": "#FFF2CC", "num_format": "#,##0.00"}
        )

        ws.write(0, 0, _("ตารางราคาผู้เสนอราคา: %s") % (self.name or ""), title_fmt)
        ws.write(
            1,
            0,
            _(
                "กรอกราคาในช่องสีเหลือง (ราคาต่อหน่วย หรือราคารวม อย่างใดอย่างหนึ่ง) "
                "แล้วอัปโหลดกลับด้วยปุ่ม Upload ราคาจาก Excel ห้ามแก้รหัสบรรทัด"
            ),
            note_fmt,
        )
        for col, (title, width) in enumerate(COLUMNS):
            ws.write(HEADER_ROW - 1, col, title, header_fmt)
            ws.set_column(col, col, width)

        unit_col = _col_letter(COL_UNIT_PRICE)
        qty_col = _col_letter(COL_QTY)
        for row_idx, line in enumerate(lines):
            excel_row = HEADER_ROW + row_idx  # 0-based write row
            values = [
                line.id,
                line.partner_id.display_name or "",
                line.product_id.default_code or "",
                line.product_id.display_name or "",
                line.name or "",
                line.product_qty,
                line.product_uom_id.display_name or "",
                line.budget_unit_price,
                line.budget_amount,
                line.price_unit or None,
                f'=IF({unit_col}{excel_row + 1}="","",{qty_col}{excel_row + 1}*{unit_col}{excel_row + 1})',
            ]
            for col, value in enumerate(values):
                if col + 1 in (COL_UNIT_PRICE, COL_SUBTOTAL):
                    fmt = input_fmt
                elif col + 1 == COL_QTY:
                    fmt = locked_qty_fmt
                elif col + 1 in (8, 9):
                    fmt = locked_money_fmt
                elif col + 1 in (4, 5):
                    fmt = locked_wrap_fmt
                else:
                    fmt = locked_fmt
                if value is None:
                    ws.write_blank(excel_row, col, fmt)
                elif isinstance(value, str) and value.startswith("="):
                    ws.write_formula(excel_row, col, value, fmt)
                else:
                    ws.write(excel_row, col, value, fmt)

        ws.freeze_panes(HEADER_ROW, 2)
        meta.write(0, 0, "requisition_id")
        meta.write(0, 1, self.id)
        workbook.close()

        filename = "ราคาผู้เสนอราคา-%s.xlsx" % _safe_xlsx_filename(self.name or self.id)
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "datas": base64.b64encode(buffer.getvalue()),
                "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }

    def action_open_egp_bid_excel_import(self):
        self.ensure_one()
        if not self.egp_bid_line_ids:
            raise UserError(_("ยังไม่มีผู้เสนอราคาในตาราง กดเพิ่มผู้เสนอราคาก่อน"))
        return {
            "name": _("Upload ราคาจาก Excel"),
            "type": "ir.actions.act_window",
            "res_model": "purchase.requisition.egp.bid.excel.import",
            "view_mode": "form",
            "target": "new",
            "context": {"default_requisition_id": self.id},
        }


class PurchaseRequisitionEgpBidExcelImport(models.TransientModel):
    _name = "purchase.requisition.egp.bid.excel.import"
    _description = "อัปโหลดราคาผู้เสนอราคาจาก Excel"

    requisition_id = fields.Many2one(
        comodel_name="purchase.requisition",
        string="กระบวนการ e-GP",
        required=True,
        readonly=True,
    )
    file = fields.Binary(string="ไฟล์ Excel", required=True)
    filename = fields.Char(string="ชื่อไฟล์")

    @staticmethod
    def _to_number(value, row, label):
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value).strip().replace(",", "")
        if not text or text.startswith("="):
            return None
        try:
            return float(text)
        except ValueError as error:
            raise UserError(
                _("แถว %(row)s: %(label)s ต้องเป็นตัวเลข (พบ \"%(value)s\")")
                % {"row": row, "label": label, "value": value}
            ) from error

    def _read_workbook(self):
        _require_openpyxl()
        try:
            return openpyxl.load_workbook(
                io.BytesIO(base64.b64decode(self.file)), data_only=False
            )
        except Exception as error:
            raise UserError(
                _("อ่านไฟล์ไม่ได้ ใช้ไฟล์ .xlsx ที่ได้จากปุ่ม Export Excel ใส่ราคา")
            ) from error

    def action_import(self):
        self.ensure_one()
        requisition = self.requisition_id
        wb = self._read_workbook()
        if SHEET_NAME not in wb.sheetnames:
            raise UserError(_("ไม่พบชีต \"%s\" ใช้ไฟล์ที่ได้จากปุ่ม Export Excel ใส่ราคา") % SHEET_NAME)
        if META_SHEET in wb.sheetnames:
            file_req_id = wb[META_SHEET]["B1"].value
            if file_req_id and int(file_req_id) != requisition.id:
                raise UserError(
                    _("ไฟล์นี้ export มาจากกระบวนการ e-GP อื่น กรุณาใช้ไฟล์ของเอกสารนี้")
                )

        ws = wb[SHEET_NAME]
        lines_by_id = {line.id: line for line in requisition.egp_bid_line_ids}
        updates = {}
        errors = []
        for row in range(HEADER_ROW + 1, ws.max_row + 1):
            raw_id = ws.cell(row=row, column=COL_ID).value
            if raw_id in (None, ""):
                continue
            try:
                line = lines_by_id.get(int(raw_id))
            except (TypeError, ValueError):
                line = None
            if not line:
                errors.append(_("แถว %s: ไม่พบรหัสบรรทัด %s ในเอกสารนี้") % (row, raw_id))
                continue
            try:
                unit = self._to_number(
                    ws.cell(row=row, column=COL_UNIT_PRICE).value, row, _("ราคาต่อหน่วย")
                )
                total = self._to_number(
                    ws.cell(row=row, column=COL_SUBTOTAL).value, row, _("ราคารวม")
                )
            except UserError as error:
                errors.append(str(error.args[0]))
                continue
            if unit is None and total is not None:
                unit = line._unit_from_subtotal(total, line.product_qty)
            if unit is None:
                continue
            if unit < 0:
                errors.append(_("แถว %s: ราคาต้องไม่ติดลบ") % row)
                continue
            updates[line] = unit
        if errors:
            raise UserError("\n".join(errors[:30]))
        if not updates:
            raise UserError(_("ไม่พบราคาในไฟล์ กรอกราคาในช่องสีเหลืองก่อนอัปโหลด"))

        changed = 0
        for line, unit in updates.items():
            if line.currency_id.compare_amounts(line.price_unit, unit) != 0:
                line.write({"price_unit": unit})
                changed += 1

        attachment = self.env["ir.attachment"].create(
            {
                "name": self.filename or "ราคาผู้เสนอราคา.xlsx",
                "datas": self.file,
                "res_model": requisition._name,
                "res_id": requisition.id,
            }
        )
        requisition.message_post(
            body=Markup(_("อัปโหลดราคาผู้เสนอราคาจาก Excel: อ่านได้ %(read)s บรรทัด เปลี่ยนราคา %(changed)s บรรทัด"))
            % {"read": len(updates), "changed": changed},
            attachment_ids=attachment.ids,
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("อัปโหลดราคาเรียบร้อย"),
                "message": _("อ่านได้ %(read)s บรรทัด เปลี่ยนราคา %(changed)s บรรทัด")
                % {"read": len(updates), "changed": changed},
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }
