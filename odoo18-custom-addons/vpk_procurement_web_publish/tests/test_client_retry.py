# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from unittest.mock import patch

import requests

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import API_KEY, PDF_B64, WebPublishCase, fake_response

REQUEST = "odoo.addons.vpk_procurement_web_publish.models.procurement_web_client.requests.request"


@tagged("post_install", "-at_install")
class TestClientRetry(WebPublishCase):
    def _push(self, rec, response):
        with patch(REQUEST, return_value=response) as mocked:
            self.env["procurement.web.client"].push(rec)
        return mocked

    def test_requires_https(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "vpk_procurement_web.base_url", "http://web.example.go.th/wp-json/erp/v1"
        )
        rec = self._make()
        with patch(REQUEST) as mocked, self.assertRaises(UserError):
            self.env["procurement.web.client"].push(rec)
        mocked.assert_not_called()

    def test_request_shape(self):
        rec = self._make(erp_ref="PR-2570/001-INV")
        mocked = self._push(rec, fake_response(201, self.created_body(erp_ref=rec.erp_ref)))
        args, kwargs = mocked.call_args
        self.assertEqual(args[0], "POST")
        self.assertEqual(args[1], "https://web.example.go.th/wp-json/erp/v1/procurement")
        self.assertEqual(kwargs["headers"]["X-ERP-API-Key"], API_KEY)
        self.assertEqual(kwargs["headers"]["Content-Type"], "application/json; charset=utf-8")
        self.assertFalse(kwargs["allow_redirects"])
        self.assertGreaterEqual(kwargs["timeout"], 120)
        self.assertIn("ประกาศเชิญชวน".encode(), kwargs["data"])
        with patch(REQUEST, return_value=fake_response(200, self.created_body(action="found"))) as get:
            self.env["procurement.web.client"].fetch(rec)
        self.assertTrue(get.call_args[0][1].endswith("/procurement/PR-2570%2F001-INV"))

    def test_created_pending(self):
        rec = self._make()
        self._push(rec, fake_response(201, self.created_body()))
        self.assertEqual(rec.sync_state, "synced")
        self.assertEqual(rec.post_id, 4521)
        self.assertEqual(rec.website_status, "pending")
        self.assertEqual(rec.display_state, "awaiting_review")
        self.assertFalse(rec.public_url)
        self.assertEqual(rec.attachment_policy, "keep")
        self.assertEqual(rec.file_ids.website_file_url, "https://web.example.go.th/?erp_file=12")

    def test_pending_approval_is_not_published(self):
        rec = self._make()
        body = self.created_body(
            action="pending_approval",
            status="publish",
            url="https://web.example.go.th/news/4521",
            pending={"received_at": "2026-11-29 09:00:00", "title": "ฉบับแก้ไข", "attachments": []},
        )
        self._push(rec, fake_response(202, body))
        self.assertEqual(rec.website_status, "publish")
        self.assertEqual(rec.display_state, "pending_approval")
        self.assertEqual(rec.pending_title, "ฉบับแก้ไข")
        self.assertTrue(rec.pending_received_at)

    def test_rejected_after_fetch(self):
        rec = self._make()
        self._push(rec, fake_response(202, self.created_body(
            action="pending_approval", status="publish",
            pending={"received_at": "2026-11-29 09:00:00", "title": "x", "attachments": []},
        )))
        body = self.created_body(action="found", status="publish", rejected_at="2026-11-29 10:00:00")
        with patch(REQUEST, return_value=fake_response(200, body)):
            self.env["procurement.web.client"].fetch(rec)
        self.assertEqual(rec.display_state, "rejected")
        self.assertFalse(rec.pending_received_at)

    def test_unchanged_keeps_single_record(self):
        rec = self._make()
        self._push(rec, fake_response(201, self.created_body()))
        rec.action_queue()
        self._push(rec, fake_response(200, self.created_body(action="unchanged")))
        self.assertEqual(self.Announcement.search_count([("erp_ref", "=", "PA00045-INV")]), 1)
        self.assertEqual(rec.last_action, "unchanged")

    def test_trashed_no_retry(self):
        rec = self._make()
        self._push(rec, fake_response(409, {"code": "erp_trashed", "message": "trashed", "data": {"status": 409}}))
        self.assertEqual(rec.sync_state, "trashed")
        self.assertFalse(rec.next_retry_at)
        with self.assertRaises(UserError):
            rec.action_queue()

    def test_busy_and_rate_limit_requeue(self):
        rec = self._make()
        self._push(rec, fake_response(409, {"code": "erp_busy", "message": "busy"}))
        self.assertEqual(rec.sync_state, "queued")
        self.assertTrue(rec.next_retry_at)
        self.assertEqual(rec.retry_count, 0)
        self._push(rec, fake_response(429, {"code": "erp_rate_limited", "message": "slow"}))
        self.assertEqual(rec.sync_state, "queued")
        self._push(rec, fake_response(429, {"code": "erp_locked", "message": "locked"}))
        self.assertEqual(rec.sync_state, "failed")

    def test_server_error_backoff_then_failed(self):
        rec = self._make()
        for attempt in range(1, 5):
            self._push(rec, fake_response(500, None))
            self.assertEqual(rec.sync_state, "queued")
            self.assertEqual(rec.retry_count, attempt)
        self._push(rec, fake_response(502, None))
        self.assertEqual(rec.sync_state, "failed")
        self.assertEqual(rec.retry_count, 5)

    def test_connection_error_counts_as_retry(self):
        rec = self._make()
        with patch(REQUEST, side_effect=requests.ConnectionError("boom")):
            self.env["procurement.web.client"].push(rec)
        self.assertEqual(rec.sync_state, "queued")
        self.assertEqual(rec.retry_count, 1)

    def test_validation_error_failed_with_fields(self):
        rec = self._make()
        body = {
            "code": "erp_validation",
            "message": "ข้อมูลไม่ถูกต้อง",
            "data": {"status": 422, "errors": {"announce_date": "รูปแบบ YYYY-MM-DD"}},
        }
        self._push(rec, fake_response(422, body))
        self.assertEqual(rec.sync_state, "failed")
        self.assertIn("announce_date", rec.last_error)

    def test_redirect_not_followed(self):
        rec = self._make()
        self._push(rec, fake_response(301, None, headers={"Location": "http://x"}))
        self.assertEqual(rec.sync_state, "failed")

    def test_log_masks_secrets(self):
        rec = self._make(file_ids=[(0, 0, {"name": "big.pdf", "datas": PDF_B64 * 1})])
        self._push(rec, fake_response(201, self.created_body()))
        log = rec.log_ids[:1]
        self.assertEqual(log.http_status, 201)
        self.assertEqual(log.action, "created")
        everything = " ".join(filter(None, [log.request_body, log.response_body, log.path]))
        self.assertNotIn(API_KEY, everything)
        self.assertNotIn(PDF_B64.decode()[:40], log.request_body)
        self.assertIn("<base64", log.request_body)
        for message in rec.message_ids:
            self.assertNotIn(API_KEY, message.body or "")

    def test_withdraw(self):
        rec = self._make()
        self._push(rec, fake_response(201, self.created_body()))
        body = self.created_body(action="withdrawn", status="draft", withdrawn_at="2026-11-30 08:00:00")
        with patch(REQUEST, return_value=fake_response(200, body)) as mocked:
            _status, _data, error = self.env["procurement.web.client"].withdraw(rec, "ลงข้อมูลผิดโครงการ")
        self.assertFalse(error)
        self.assertEqual(mocked.call_args[0][0], "DELETE")
        self.assertIn("reason=", mocked.call_args[0][1])
        self.assertEqual(rec.display_state, "withdrawn")
