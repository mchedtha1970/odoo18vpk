# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
from datetime import date
from unittest.mock import patch

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import PDF_B64, WebPublishCase


@tagged("post_install", "-at_install")
class TestPayload(WebPublishCase):
    def test_payload_types(self):
        rec = self._make(announce_date=date(2026, 11, 28))
        payload = rec._prepare_payload()
        self.assertEqual(payload["announce_date"], "2026-11-28")
        self.assertEqual(payload["fiscal_year"], 2570)
        self.assertIsInstance(payload["fiscal_year"], int)
        self.assertEqual(payload["budget"], 1500000.5)
        self.assertIsInstance(payload["budget"], float)
        self.assertEqual(payload["department"], "กลุ่มงานพัสดุ")
        self.assertEqual(payload["attachments"][0]["name"], "invitation.pdf")
        self.assertEqual(payload["attachments"][0]["content_base64"], PDF_B64.decode())

    def test_attachment_policies(self):
        rec = self._make()
        rec.attachment_policy = "keep"
        self.assertNotIn("attachments", rec._prepare_payload())
        rec.attachment_policy = "clear"
        self.assertEqual(rec._prepare_payload()["attachments"], [])
        rec.write({"file_ids": [(0, 0, {"name": "tor.pdf", "datas": PDF_B64})]})
        self.assertEqual(rec.attachment_policy, "replace")
        self.assertEqual(len(rec._prepare_payload()["attachments"]), 2)

    def test_sanitize_ref(self):
        ref = self.Announcement._sanitize_ref("  PR 2570/00123 (แก้) ")
        self.assertEqual(ref, "PR-2570/00123")
        self.assertLessEqual(len(self.Announcement._sanitize_ref("A" * 200)), 64)
        with self.assertRaises(UserError):
            self.Announcement._sanitize_ref("ภาษาไทยล้วน")
        with self.assertRaises(ValidationError):
            self._make(erp_ref="bad ref")

    def test_ref_suffix_per_type(self):
        requisition = self.env["purchase.requisition"].new({"name": "PA00045"})
        self.assertEqual(self.Announcement._ref_for_requisition(requisition, "INV"), "PA00045-INV")
        self.assertEqual(self.Announcement._ref_for_requisition(requisition, "WIN"), "PA00045-WIN")
        long = self.env["purchase.requisition"].new({"name": "X" * 80})
        self.assertEqual(len(self.Announcement._ref_for_requisition(long, "TOR")), 64)

    def test_fiscal_year(self):
        self.assertEqual(self.Announcement._fiscal_year_from_date(date(2026, 9, 30)), 2569)
        self.assertEqual(self.Announcement._fiscal_year_from_date(date(2026, 10, 1)), 2570)

    def test_content_cleaned_and_default(self):
        rec = self._make(content="<p>ทดสอบ <strong>ไทย</strong></p>")
        rec.content = False
        payload = rec._prepare_payload()
        self.assertIn("เลขที่โครงการ e-GP: 69119012345", payload["content"])
        self.assertIn("1,500,000.50", payload["content"])
        self.assertIn("ประกวดราคาอิเล็กทรอนิกส์", payload["content"])
        cleaned = self.Announcement._clean_content(
            '<p onclick="x()">ok<script>alert(1)</script><!-- c --><span>t</span>'
            '<a href="javascript:x">j</a><a href="https://e.go.th">e</a></p><iframe src="x"></iframe>'
        )
        self.assertNotIn("script", cleaned)
        self.assertNotIn("onclick", cleaned)
        self.assertNotIn("iframe", cleaned)
        self.assertNotIn("<!--", cleaned)
        self.assertNotIn("<span", cleaned)
        self.assertNotIn("javascript", cleaned)
        self.assertIn('href="https://e.go.th"', cleaned)
        self.assertIn("ok", cleaned)

    def test_file_validation(self):
        rec = self._make()
        rec.action_queue()
        exe = self._make(
            erp_ref="PA00046-INV",
            file_ids=[(0, 0, {"name": "virus.exe", "datas": base64.b64encode(b"MZ")})],
        )
        with self.assertRaises(UserError):
            exe.action_queue()
        fake = self._make(
            erp_ref="PA00047-INV",
            file_ids=[(0, 0, {"name": "fake.pdf", "datas": base64.b64encode(b"<?php echo 1;")})],
        )
        with self.assertRaises(UserError):
            fake.action_queue()
        self.env["ir.config_parameter"].sudo().set_param("vpk_procurement_web.max_files", 1)
        many = self._make(
            erp_ref="PA00048-INV",
            file_ids=[(0, 0, {"name": "a.pdf", "datas": PDF_B64}), (0, 0, {"name": "b.pdf", "datas": PDF_B64})],
        )
        with self.assertRaises(UserError):
            many.action_queue()

    def test_file_names_from_source(self):
        commands = self.Announcement._file_commands(
            "draft_tor",
            [(PDF_B64, "ร่าง.pdf", "ร่างประกาศ"), (PDF_B64, "TOR.PDF", "TOR")],
        )
        names = [cmd[2]["name"] for cmd in commands[1:]]
        self.assertEqual(names, ["tor.pdf", "tor-2.pdf"])

    def test_winner_content_has_no_personal_data(self):
        partner = self.env["res.partner"].create(
            {
                "name": "บริษัท ทดสอบ จำกัด",
                "vat": "1234567890123",
                "phone": "0812345678",
                "email": "x@example.com",
            }
        )
        Winner = self.env["purchase.requisition.winner.announcement"]
        record = Winner.new({"subject": "ประกาศผู้ชนะ"})
        cls = type(record)
        with patch.object(cls, "winner_partner_id", new=property(lambda s: partner)), \
                patch.object(cls, "winner_amount", new=property(lambda s: 990000.0)):
            content = record._web_publish_content()
        self.assertIn("990,000.00", content)
        self.assertIn("บริษัท ทดสอบ จำกัด", content)
        for secret in ("1234567890123", "0812345678", "x@example.com"):
            self.assertNotIn(secret, content)
