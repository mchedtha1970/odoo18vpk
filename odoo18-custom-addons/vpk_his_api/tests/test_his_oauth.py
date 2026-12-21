# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
import json
from datetime import timedelta
from unittest.mock import patch

from odoo import SUPERUSER_ID, api, fields
from odoo.tests import tagged
from odoo.tests.common import HttpCase, TransactionCase


def _basic(client_id, client_secret):
    raw = ("%s:%s" % (client_id, client_secret)).encode("utf-8")
    return "Basic %s" % base64.b64encode(raw).decode("ascii")


@tagged("post_install", "-at_install")
class TestHisOauthService(TransactionCase):
    def setUp(self):
        super().setUp()
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("vpk_his_api.enabled", "True")
        icp.set_param("vpk_his_api.oauth_inbound_client_id", "his-client")
        icp.set_param("vpk_his_api.oauth_inbound_client_secret", "his-secret")
        icp.set_param("vpk_his_api.oauth_token_ttl", "600")
        icp.set_param("vpk_his_api.oauth_his_base_url", "http://his.example")
        icp.set_param("vpk_his_api.oauth_his_api_key", "gateway-key")
        icp.set_param("vpk_his_api.oauth_his_client_id", "erp-client")
        icp.set_param("vpk_his_api.oauth_his_client_secret", "erp-secret")
        self.client = self.env["vpk.his.oauth.client"]
        self.client.clear_outbound_session()

    def test_issue_token_success(self):
        result = self.client.issue_inbound_token(
            "client_credentials", _basic("his-client", "his-secret")
        )
        self.assertEqual(result["status"]["code"], 1000)
        self.assertEqual(result["data"]["token_type"], "Bearer")
        self.assertEqual(result["data"]["expires_in"], 600)
        token = self.env["vpk.his.oauth.token"].validate_bearer(
            result["data"]["access_token"]
        )
        self.assertTrue(token)

    def test_issue_token_invalid_client(self):
        result = self.client.issue_inbound_token(
            "client_credentials", _basic("his-client", "wrong")
        )
        self.assertEqual(result["status"]["code"], 2001)
        self.assertEqual(result["data"]["error"], "invalid_client")

    def test_issue_token_missing_basic(self):
        result = self.client.issue_inbound_token("client_credentials", "")
        self.assertEqual(result["status"]["code"], 2001)

    def test_issue_token_unsupported_grant(self):
        result = self.client.issue_inbound_token(
            "password", _basic("his-client", "his-secret")
        )
        self.assertEqual(result["status"]["code"], 2007)
        self.assertEqual(result["data"]["error"], "unsupported_grant_type")

    def test_expired_token_is_rejected(self):
        result = self.client.issue_inbound_token(
            "client_credentials", _basic("his-client", "his-secret")
        )
        token = self.env["vpk.his.oauth.token"].validate_bearer(
            result["data"]["access_token"]
        )
        token.expires_at = fields.Datetime.now() - timedelta(seconds=1)
        self.assertFalse(
            self.env["vpk.his.oauth.token"].validate_bearer(
                result["data"]["access_token"]
            )
        )

    def test_request_his_token_and_cache(self):
        responses = [
            (
                200,
                json.dumps(
                    {
                        "status": {"code": 1000},
                        "data": {
                            "access_token": "tok-1",
                            "token_type": "Bearer",
                            "expires_in": 600,
                        },
                    }
                ),
            )
        ]

        def fake_http(method, url, headers, payload=None):
            self.assertEqual(method, "POST")
            self.assertTrue(url.endswith("/v2/integration/auth/oauth/token"))
            self.assertEqual(headers["x-api-key"], "gateway-key")
            self.assertTrue(headers["Authorization"].startswith("Basic "))
            self.assertEqual(payload, {"grant_type": "client_credentials"})
            return responses.pop(0)

        with patch.object(type(self.client), "_http_json", side_effect=fake_http):
            first = self.client.request_his_token()
            second = self.client.request_his_token()
        self.assertEqual(first["access_token"], "tok-1")
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(second["access_token"], "tok-1")

    def test_call_his_retries_once_on_401(self):
        calls = []

        def fake_http(method, url, headers, payload=None):
            calls.append((method, url, headers.get("Authorization")))
            if url.endswith("/oauth/token"):
                token = "tok-%s" % len([c for c in calls if c[1].endswith("/oauth/token")])
                return 200, json.dumps(
                    {
                        "status": {"code": 1000},
                        "data": {
                            "access_token": token,
                            "token_type": "Bearer",
                            "expires_in": 600,
                        },
                    }
                )
            if headers.get("Authorization") == "Bearer tok-1":
                return 401, json.dumps({"error": "invalid_token"})
            return 200, json.dumps({"status": {"code": 1000}, "data": {"ok": True}})

        with patch.object(type(self.client), "_http_json", side_effect=fake_http):
            status, body = self.client.call_his(
                "GET", "/stock-balance-info", query={"store_code": "PHARM01"}
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["status"]["code"], 1000)
        api_calls = [c for c in calls if "/stock-balance-info" in c[1]]
        self.assertEqual(len(api_calls), 2)
        self.assertEqual(api_calls[0][2], "Bearer tok-1")
        self.assertEqual(api_calls[1][2], "Bearer tok-2")


@tagged("post_install", "-at_install")
class TestHisOauthHttp(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with cls.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            icp = env["ir.config_parameter"].sudo()
            icp.set_param("vpk_his_api.enabled", "True")
            icp.set_param("vpk_his_api.oauth_inbound_client_id", "his-client")
            icp.set_param("vpk_his_api.oauth_inbound_client_secret", "his-secret")
            icp.set_param("vpk_his_api.oauth_token_ttl", "600")
            cr.commit()

    def _token(self, secret="his-secret", grant="client_credentials"):
        return self.url_open(
            "/vpk/api/v2/his/oauth/token",
            data=json.dumps({"grant_type": grant}),
            headers={
                "Content-Type": "application/json",
                "Authorization": _basic("his-client", secret),
            },
        )

    def test_token_success_and_auth_check(self):
        response = self._token()
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"]["code"], 1000)
        access = body["data"]["access_token"]
        check = self.url_open(
            "/vpk/api/v2/his/inventory/auth-check",
            headers={"Authorization": "Bearer %s" % access},
        )
        self.assertEqual(check.status_code, 200)
        self.assertTrue(check.json()["data"]["authenticated"])

    def test_token_invalid_client_http_200(self):
        response = self._token(secret="wrong")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"]["code"], 2001)

    def test_token_unsupported_grant_http_200(self):
        response = self._token(grant="password")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"]["code"], 2007)

    def test_auth_check_requires_bearer(self):
        response = self.url_open("/vpk/api/v2/his/inventory/auth-check")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"], "invalid_token")

    def test_legacy_revenue_still_requires_api_key(self):
        response = self.url_open(
            "/vpk/api/v1/his/revenue",
            data='{"external_id": "X"}',
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 401)
