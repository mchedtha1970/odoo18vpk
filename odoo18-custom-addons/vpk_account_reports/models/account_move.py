# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
from pathlib import Path

from markupsafe import Markup

from odoo import _, models
from odoo.tools import formatLang, html2plaintext

_REPORT_FONT_CSS = None
_THAI_MONTHS = (
    "",
    "ม.ค.",
    "ก.พ.",
    "มี.ค.",
    "เม.ย.",
    "พ.ค.",
    "มิ.ย.",
    "ก.ค.",
    "ส.ค.",
    "ก.ย.",
    "ต.ค.",
    "พ.ย.",
    "ธ.ค.",
)
_MIN_VOUCHER_ROWS = 12
_PAGE_ROW_UNITS = 41
_LAST_PAGE_ROW_UNITS = 24
_LABEL_CHARS_PER_LINE = 52
_THAI_ZERO_WIDTH = set("\u0e31\u0e34\u0e35\u0e36\u0e37\u0e38\u0e39\u0e3a\u0e47\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e4d\u0e4e")
_THAI_DIGITS = ("", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า")
_THAI_PLACES = ("", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน")


def _thai_number_text(number):
    if not number:
        return ""
    millions, rest = divmod(number, 1000000)
    text = _thai_number_text(millions) + "ล้าน" if millions else ""
    digits = str(rest)
    size = len(digits)
    for index, char in enumerate(digits):
        digit = int(char)
        place = size - index - 1
        if not digit:
            continue
        if place == 0 and digit == 1 and (size > 1 or millions):
            text += "เอ็ด"
        elif place == 1 and digit == 1:
            text += "สิบ"
        elif place == 1 and digit == 2:
            text += "ยี่สิบ"
        else:
            text += _THAI_DIGITS[digit] + _THAI_PLACES[place]
    return text


def _vpk_row_units(row):
    width = sum(1 for char in row["label"] if char not in _THAI_ZERO_WIDTH)
    units = max(1, -(-width // _LABEL_CHARS_PER_LINE))
    if row["cheque"]:
        units += row["cheque"].count("\n") + 1
    return units


def thai_baht_text(amount):
    satang_total = int(round(abs(amount) * 100))
    baht, satang = divmod(satang_total, 100)
    if not baht and not satang:
        return "ศูนย์บาทถ้วน"
    text = _thai_number_text(baht) + "บาท" if baht else ""
    if satang:
        text += _thai_number_text(satang) + "สตางค์"
    else:
        text += "ถ้วน"
    return text


class AccountMove(models.Model):
    _inherit = "account.move"

    def action_print_journal_voucher(self):
        """พิมพ์ใบสำคัญการลงบัญชีจากสมุดรายวัน หรือการลงบัญชีของบิล."""
        self.ensure_one()
        if self.move_type not in ("entry", "in_invoice", "in_refund"):
            return False
        report = self.env.ref("vpk_account_reports.action_report_journal_voucher")
        return report.report_action(self)

    def _report_font_css(self):
        global _REPORT_FONT_CSS
        if _REPORT_FONT_CSS is None:
            path = (
                Path(__file__).resolve().parents[2]
                / "vpk_tier_validation"
                / "static/src/scss/thai_fonts_embedded.scss"
            )
            _REPORT_FONT_CSS = (
                Markup(path.read_text(encoding="utf-8")) if path.is_file() else Markup("")
            )
        return _REPORT_FONT_CSS

    def _vpk_voucher_number(self):
        self.ensure_one()
        if self.name and self.name != "/":
            return self.name
        return _("ร่าง #%s") % self.id

    def _vpk_voucher_date_text(self):
        self.ensure_one()
        value = self.date
        if not value:
            return ""
        return "%s %s %02d" % (value.day, _THAI_MONTHS[value.month], (value.year + 543) % 100)

    def _vpk_voucher_agency(self):
        self.ensure_one()
        company = self.company_id
        agency = getattr(company, "official_doc_agency", False)
        return agency or company.name or ""

    def _vpk_voucher_note(self):
        self.ensure_one()
        text = html2plaintext(self.narration or "").strip()
        if text:
            return text
        return (self.ref or "").strip()

    def _vpk_voucher_approver(self):
        self.ensure_one()
        company = self.company_id
        name = getattr(company, "official_doc_signer_name", "") or ""
        position = getattr(company, "official_doc_signer_position", "") or ""
        return name, position

    def _vpk_voucher_move_lines(self):
        self.ensure_one()
        return self.line_ids.filtered(
            lambda line: line.account_id
            and line.display_type not in ("line_section", "line_note")
            and (line.debit or line.credit)
        )

    def _vpk_voucher_side(self):
        """เลือกตามประเภทสมุดรายวัน; สมุดธนาคาร/เงินสดดูทิศทางเงิน."""
        self.ensure_one()
        journal_type = self.journal_id.type
        if journal_type == "sale":
            return "in"
        if journal_type == "purchase":
            return "out"
        if journal_type not in ("bank", "cash"):
            return "general"
        cash = self._vpk_voucher_move_lines().filtered(
            lambda line: line.account_id.account_type == "asset_cash"
        )
        debit = sum(cash.mapped("debit"))
        credit = sum(cash.mapped("credit"))
        if credit > debit:
            return "out"
        if debit > credit:
            return "in"
        return "general"

    def _vpk_account_code(self, account, company):
        account = account.with_company(company)
        code = account.code or ""
        if code:
            return code
        store = account.code_store or {}
        if isinstance(store, dict):
            return store.get(str(company.id), "") or ""
        return ""

    def _vpk_format_amount(self, amount):
        if not amount:
            return ""
        return formatLang(self.env, amount, digits=2)

    def _vpk_voucher_cheque_text(self):
        self.ensure_one()
        if "vpk.bank.cheque.leaf" not in self.env:
            return ""
        Leaf = self.env["vpk.bank.cheque.leaf"].sudo()
        leaves = Leaf.search(
            [("move_id", "=", self.id), ("state", "!=", "cancelled")]
        )
        Payment = self.env.get("account.payment")
        if Payment is not None and "move_id" in Payment._fields:
            payments = Payment.sudo().search([("move_id", "=", self.id)])
            if payments:
                leaves |= Leaf.search(
                    [
                        ("payment_id", "in", payments.ids),
                        ("state", "!=", "cancelled"),
                    ]
                )
        notes = []
        for leaf in leaves.sorted("cheque_number"):
            parts = [_("เช็ค %s") % leaf.cheque_number]
            if leaf.issue_date:
                issued = leaf.issue_date
                parts.append(
                    "%02d/%02d/%02d"
                    % (issued.day, issued.month, (issued.year + 543) % 100)
                )
            if leaf.amount:
                parts.append(self._vpk_format_amount(leaf.amount))
            bank = self.journal_id.name or ""
            if bank:
                parts.append(bank)
            notes.append("  ".join(parts))
        return "\n".join(notes)

    def _vpk_voucher_lines(self):
        """บรรทัดเดบิตก่อน แล้วตามด้วยเครดิต ให้หน้าตาตรงแบบราชการ."""
        self.ensure_one()
        lines = self._vpk_voucher_move_lines().sorted(
            key=lambda line: (0 if line.debit else 1, line.sequence, line.id)
        )
        cash_line = lines.filtered(
            lambda line: line.account_id.account_type == "asset_cash"
        )[:1]
        cheque = self._vpk_voucher_cheque_text()
        rows = []
        for line in lines:
            label = (line.name or "").strip() or line.account_id.name or ""
            code = self._vpk_account_code(line.account_id, line.company_id)
            rows.append(
                {
                    "label": label,
                    "code": code,
                    "debit": self._vpk_format_amount(line.debit),
                    "credit": self._vpk_format_amount(line.credit),
                    "cheque": cheque if line == cash_line else "",
                }
            )
        return rows

    def _vpk_voucher_pages(self):
        """แบ่งบรรทัดเป็นหน้าเอง ไม่ให้ wkhtmltopdf ตัดตารางกลางหน้าแล้วเว้นช่องว่าง."""
        self.ensure_one()
        empty = {"label": "", "code": "", "debit": "", "credit": "", "cheque": ""}
        pages = []
        current = []
        used = 0
        for row in self._vpk_voucher_lines():
            units = _vpk_row_units(row)
            if current and used + units > _PAGE_ROW_UNITS:
                pages.append(current)
                current = []
                used = 0
            current.append(row)
            used += units
        tail = []
        while current and used > _LAST_PAGE_ROW_UNITS:
            row = current.pop()
            used -= _vpk_row_units(row)
            tail.insert(0, row)
        if tail:
            pages.append(current)
            current = tail
            used = sum(_vpk_row_units(row) for row in current)
        while used < _MIN_VOUCHER_ROWS:
            current.append(dict(empty))
            used += 1
        pages.append(current)
        return pages

    def _vpk_voucher_totals(self):
        self.ensure_one()
        lines = self._vpk_voucher_move_lines()
        debit = sum(lines.mapped("debit"))
        return {
            "debit": self._vpk_format_amount(debit),
            "credit": self._vpk_format_amount(sum(lines.mapped("credit"))),
            "text": "(%s)" % thai_baht_text(debit),
        }
