# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import json
import logging

from odoo import fields, http
from odoo.http import request

from odoo.addons.vpk_his_api.models.his_oauth import dump_log_json, envelope, lang_of

_logger = logging.getLogger(__name__)


class HisOauthController(http.Controller):
    """OAuth 2.0 Client Credentials for HIS Inventory (spec section 3.2)."""

    def _api_enabled(self):
        return (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param("vpk_his_api.enabled", "True")
            not in ("False", "0", "false", "")
        )

    def _json(self, data, status=200):
        return request.make_json_response(data, status=status)

    def _unauthorized(self):
        return self._json(
            {
                "error": "invalid_token",
                "error_description": "Token is missing, invalid or expired",
            },
            status=401,
        )

    def _lang(self):
        return lang_of(request.httprequest.headers.get("Accept-Language"))

    def _log(self, endpoint, http_status, status_code, response_body, request_body=None):
        success = http_status == 200 and status_code in (None, 1000)
        summary = False
        if isinstance(response_body, dict):
            data = response_body.get("data") if isinstance(response_body.get("data"), dict) else {}
            summary = (
                data.get("error")
                or response_body.get("error")
                or (response_body.get("status") or {}).get("description")
            )
        elif response_body:
            summary = str(response_body)
        request.env["vpk.his.api.log"].sudo().create(
            {
                "endpoint": endpoint,
                "http_method": request.httprequest.method,
                "remote_addr": request.httprequest.remote_addr,
                "request_body": dump_log_json(request_body),
                "response_body": dump_log_json(response_body),
                "state": "success" if success else "error",
                "action": "oauth" if success else "error",
                "http_status": http_status,
                "error_message": False if success else summary,
            }
        )

    def _extract_bearer(self):
        auth = (
            request.httprequest.headers.get("Authorization")
            or request.httprequest.headers.get("authorization")
            or ""
        )
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return ""

    def authenticate_bearer(self):
        if not self._api_enabled():
            return None, self._json(
                {"error": "temporarily_unavailable", "error_description": "HIS API is disabled"},
                status=503,
            )
        token = request.env["vpk.his.oauth.token"].validate_bearer(self._extract_bearer())
        if not token:
            return None, self._unauthorized()
        return token, None

    @http.route(
        "/vpk/api/v2/his/oauth/token",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
        website=False,
    )
    def oauth_token(self, **kwargs):
        lang = self._lang()
        if not self._api_enabled():
            return self._json(
                {
                    "error": "temporarily_unavailable",
                    "error_description": "HIS API is disabled",
                },
                status=503,
            )
        raw = request.httprequest.get_data(as_text=True) or ""
        try:
            payload = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        grant_type = payload.get("grant_type")
        authorization = (
            request.httprequest.headers.get("Authorization")
            or request.httprequest.headers.get("authorization")
            or ""
        )
        result = request.env["vpk.his.oauth.client"].sudo().issue_inbound_token(
            grant_type, authorization, lang=lang
        )
        status_code = result["status"]["code"]
        self._log(
            "/vpk/api/v2/his/oauth/token",
            200,
            status_code,
            result,
            request_body={"grant_type": grant_type},
        )
        return self._json(result, status=200)

    @http.route(
        "/vpk/api/v2/his/inventory/auth-check",
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
        save_session=False,
        website=False,
    )
    def inventory_auth_check(self, **kwargs):
        token, error = self.authenticate_bearer()
        if error:
            self._log(
                "/vpk/api/v2/his/inventory/auth-check",
                error.status_code,
                None,
                {
                    "error": "invalid_token",
                    "error_description": "Token is missing, invalid or expired",
                },
            )
            return error
        remaining = int((token.expires_at - fields.Datetime.now()).total_seconds())
        body = envelope(
            1000,
            {
                "authenticated": True,
                "client_id": token.client_id,
                "expires_in": max(remaining, 0),
            },
            self._lang(),
        )
        self._log(
            "/vpk/api/v2/his/inventory/auth-check",
            200,
            1000,
            body,
        )
        return self._json(body, status=200)
