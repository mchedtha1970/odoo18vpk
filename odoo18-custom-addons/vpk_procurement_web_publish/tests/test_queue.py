# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import WebPublishCase, fake_response

REQUEST = "odoo.addons.vpk_procurement_web_publish.models.procurement_web_client.requests.request"


@tagged("post_install", "-at_install")
class TestQueue(WebPublishCase):
    def test_disabled_blocks_queue(self):
        self.env["ir.config_parameter"].sudo().set_param("vpk_procurement_web.enabled", "False")
        rec = self._make()
        with self.assertRaises(UserError):
            rec.action_queue()
        self.assertEqual(rec.sync_state, "draft")

    def test_cron_sends_due_only(self):
        due = self._make()
        later = self._make(erp_ref="PA00099-INV")
        due.action_queue()
        later.action_queue()
        later.next_retry_at = fields.Datetime.now() + timedelta(minutes=10)
        with patch(REQUEST, return_value=fake_response(201, self.created_body())) as mocked:
            self.Announcement._cron_push_queue()
        self.assertEqual(mocked.call_count, 1)
        self.assertEqual(due.sync_state, "synced")
        self.assertEqual(later.sync_state, "queued")

    def test_stale_sending_requeued(self):
        rec = self._make()
        rec.sync_state = "sending"
        rec.flush_recordset()
        self.env.cr.execute(
            "UPDATE procurement_web_announcement SET write_date = %s WHERE id = %s",
            (fields.Datetime.now() - timedelta(minutes=5), rec.id),
        )
        rec.invalidate_recordset()
        with patch(REQUEST, return_value=fake_response(201, self.created_body())):
            self.Announcement._cron_push_queue()
        self.assertEqual(rec.sync_state, "synced")

    def test_refresh_publishes(self):
        rec = self._make()
        with patch(REQUEST, return_value=fake_response(201, self.created_body())):
            self.env["procurement.web.client"].push(rec)
        body = self.created_body(action="found", status="publish", url="https://web.example.go.th/news/4521")
        with patch(REQUEST, return_value=fake_response(200, body)):
            self.Announcement._cron_refresh_status()
        self.assertEqual(rec.display_state, "published")
        self.assertEqual(rec.public_url, "https://web.example.go.th/news/4521")

    def test_cron_survives_misconfiguration(self):
        rec = self._make()
        rec.action_queue()
        self.env["ir.config_parameter"].sudo().set_param("vpk_procurement_web.api_key", "")
        with patch(REQUEST) as mocked:
            self.Announcement._cron_push_queue()
        mocked.assert_not_called()
        self.assertEqual(rec.sync_state, "queued")
        self.assertEqual(rec.retry_count, 1)
        self.assertIn("API Key", rec.last_error)

    def test_unlink_rules(self):
        rec = self._make()
        with patch(REQUEST, return_value=fake_response(201, self.created_body())):
            self.env["procurement.web.client"].push(rec)
        with self.assertRaises(UserError):
            rec.unlink()
        draft = self._make(erp_ref="PA00100-INV")
        draft.unlink()
        self.assertFalse(draft.exists())
