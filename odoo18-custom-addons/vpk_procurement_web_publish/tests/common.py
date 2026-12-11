# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
import json
from unittest.mock import MagicMock

from odoo.tests.common import TransactionCase

PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
)
PDF_B64 = base64.b64encode(PDF_BYTES)
API_KEY = "erp_test_secret_key_123"


def fake_response(status, body=None, headers=None):
    response = MagicMock()
    response.status_code = status
    response.headers = headers or {}
    response.text = json.dumps(body, ensure_ascii=False) if body is not None else ""
    if body is None:
        response.json.side_effect = ValueError("no json")
    else:
        response.json.return_value = body
    return response


class WebPublishCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        icp = cls.env["ir.config_parameter"].sudo()
        icp.set_param("vpk_procurement_web.enabled", "True")
        icp.set_param("vpk_procurement_web.base_url", "https://web.example.go.th/wp-json/erp/v1")
        icp.set_param("vpk_procurement_web.api_key", API_KEY)
        cls.Announcement = cls.env["procurement.web.announcement"]

    def _make(self, **vals):
        values = {
            "erp_ref": "PA00045-INV",
            "title": "ประกาศเชิญชวน ซื้อครุภัณฑ์คอมพิวเตอร์",
            "announce_type": "invitation",
            "method": "e-bidding",
            "budget": 1500000.5,
            "egp_project_no": "69119012345",
            "fiscal_year": 2570,
            "file_ids": [(0, 0, {"name": "invitation.pdf", "title": "ประกาศเชิญชวน", "datas": PDF_B64})],
        }
        values.update(vals)
        return self.Announcement.create(values)

    @staticmethod
    def created_body(**extra):
        body = {
            "success": True,
            "action": "created",
            "erp_ref": "PA00045-INV",
            "post_id": 4521,
            "status": "pending",
            "url": None,
            "attachments": [{"id": 12, "title": "ประกาศเชิญชวน", "url": "https://web.example.go.th/?erp_file=12"}],
            "synced_at": "2026-11-28 10:15:03",
            "withdrawn_at": None,
            "pending": None,
            "rejected_at": None,
        }
        body.update(extra)
        return body
