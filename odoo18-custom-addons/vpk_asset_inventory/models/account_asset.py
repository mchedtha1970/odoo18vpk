# -*- coding: utf-8 -*-
from urllib.parse import quote

from dateutil.relativedelta import relativedelta

from odoo import fields, models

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


class AccountAsset(models.Model):
    _inherit = "account.asset"

    def get_inventory_qr_value(self):
        """Absolute /ai/<number> URL so phone camera opens inventory count."""
        self.ensure_one()
        number = (self.number or "").strip()
        if not number:
            return ""
        base = self.get_base_url().rstrip("/")
        return f"{base}/ai/{quote(number, safe='')}"

    def _vpk_inventory_life_text(self):
        number = self.method_number or 0
        if not number:
            return ""
        if self.method_time == "year":
            return "%s ปี" % number
        if self.method_time != "number":
            return ""
        months = number * {"month": 1, "quarter": 3, "year": 12}.get(self.method_period, 1)
        years, rest = divmod(months, 12)
        if years and rest:
            return "%s ปี %s เดือน" % (years, rest)
        if years:
            return "%s ปี" % years
        return "%s เดือน" % rest

    def _vpk_inventory_info(self):
        """ข้อมูลที่แสดงเมื่อสแกน QR ป้ายทรัพย์สิน."""
        self.ensure_one()
        start = self.date_start
        start_text = ""
        age_text = ""
        if start:
            start_text = "%s %s %s" % (start.day, _THAI_MONTHS[start.month], start.year + 543)
            age = relativedelta(fields.Date.context_today(self), start)
            if age.years < 0 or age.months < 0 or age.days < 0:
                age_text = "ยังไม่ถึงวันเริ่มใช้งาน"
            elif age.years:
                age_text = "%s ปี %s เดือน" % (age.years, age.months) if age.months else "%s ปี" % age.years
            elif age.months:
                age_text = "%s เดือน" % age.months
            else:
                age_text = "น้อยกว่า 1 เดือน"
        life_text = self._vpk_inventory_life_text()
        state_labels = {
            "draft": "ร่าง (ยังไม่เริ่มคิดค่าเสื่อม)",
            "open": "ใช้งาน",
            "close": "คิดค่าเสื่อมครบแล้ว",
            "removed": "จำหน่ายแล้ว",
        }
        return {
            "name": self.name or "",
            "number": self.number or self.code or "",
            "profile": self.profile_id.name or "",
            "department": self.owning_analytic_account_id.display_name or "",
            "start": start_text,
            "age": age_text,
            "life": life_text,
            "state": state_labels.get(self.state, ""),
        }
