# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
import hashlib
import hmac
import json
import logging
import secrets
import urllib.error
import urllib.request
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

TOKEN_REFRESH_SKEW_SECONDS = 60
DEFAULT_TOKEN_TTL = 600
HIS_TOKEN_PATH = "/v2/integration/auth/oauth/token"
HIS_API_PREFIX = "/v2/integration/erp"
HTTP_TIMEOUT = 30

STATUS_TEXT = {
    1000: ("สำเร็จ", "การร้องขอสำเร็จ", "Success", "Request successful"),
    2001: (
        "ไม่ได้รับอนุญาต",
        "การร้องขอไม่ได้รับอนุญาต",
        "Unauthorized",
        "The request is unauthorized",
    ),
    2007: (
        "ไม่รองรับ",
        "ไม่รองรับ grant_type นี้",
        "Unsupported",
        "Unsupported grant_type",
    ),
}


def lang_of(header):
    if header and str(header).strip().upper().startswith("EN"):
        return "EN"
    return "TH"


def envelope(code, data, lang="TH"):
    th_header, th_desc, en_header, en_desc = STATUS_TEXT[code]
    header, description = (en_header, en_desc) if lang == "EN" else (th_header, th_desc)
    return {
        "status": {"code": code, "header": header, "description": description},
        "data": data,
    }


def hash_token(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def parse_basic_auth(header):
    if not header or not header.lower().startswith("basic "):
        return None, None
    try:
        decoded = base64.b64decode(header[6:].strip()).decode("utf-8")
        client_id, client_secret = decoded.split(":", 1)
    except Exception:  # noqa: BLE001
        return None, None
    return client_id, client_secret


def mask_access_token(value):
    text = "" if value is None else str(value)
    if not text or text.endswith("..."):
        return text
    keep = 12 if len(text) > 12 else max(1, min(4, len(text)))
    return text[:keep] + "..."


def redact_secrets(payload):
    if isinstance(payload, dict):
        redacted = {}
        for key, value in payload.items():
            lowered = str(key).lower()
            if lowered == "access_token":
                redacted[key] = mask_access_token(value)
            elif lowered in {
                "client_secret",
                "authorization",
                "x-api-key",
            }:
                redacted[key] = "***"
            else:
                redacted[key] = redact_secrets(value)
        return redacted
    if isinstance(payload, list):
        return [redact_secrets(item) for item in payload]
    return payload


def dump_log_json(payload):
    if payload is None or payload is False:
        return False
    if isinstance(payload, str):
        return payload
    return json.dumps(redact_secrets(payload), ensure_ascii=False, indent=2)


class HisOauthToken(models.Model):
    _name = "vpk.his.oauth.token"
    _description = "HIS OAuth Access Token"
    _order = "id desc"

    token_hash = fields.Char(required=True, index=True, copy=False)
    client_id = fields.Char(required=True, index=True)
    issued_at = fields.Datetime(required=True, default=fields.Datetime.now)
    expires_at = fields.Datetime(required=True, index=True)
    revoked = fields.Boolean(default=False, index=True)
    last_used_at = fields.Datetime()

    @api.model
    def _cron_purge_expired(self):
        cutoff = fields.Datetime.now() - timedelta(days=1)
        expired = self.sudo().search(
            ["|", ("expires_at", "<", cutoff), ("revoked", "=", True)]
        )
        expired.unlink()

    @api.model
    def issue_token(self, client_id, ttl):
        raw = secrets.token_urlsafe(32)
        now = fields.Datetime.now()
        self.sudo().create(
            {
                "token_hash": hash_token(raw),
                "client_id": client_id,
                "issued_at": now,
                "expires_at": now + timedelta(seconds=int(ttl)),
            }
        )
        return raw

    @api.model
    def validate_bearer(self, raw_token):
        if not raw_token:
            return self.browse()
        token = self.sudo().search(
            [
                ("token_hash", "=", hash_token(raw_token)),
                ("revoked", "=", False),
            ],
            limit=1,
        )
        if not token or token.expires_at <= fields.Datetime.now():
            return self.browse()
        token.last_used_at = fields.Datetime.now()
        return token

    @api.model
    def revoke_all(self):
        self.sudo().search([("revoked", "=", False)]).write({"revoked": True})


class HisOauthSession(models.Model):
    _name = "vpk.his.oauth.session"
    _description = "Cached HIS Access Token"

    access_token = fields.Char(required=True)
    token_type = fields.Char(default="Bearer", required=True)
    expires_at = fields.Datetime(required=True)
    obtained_at = fields.Datetime(required=True, default=fields.Datetime.now)


class HisOauthClient(models.AbstractModel):
    _name = "vpk.his.oauth.client"
    _description = "HIS OAuth Client"

    @api.model
    def _icp(self):
        return self.env["ir.config_parameter"].sudo()

    @api.model
    def _param(self, key, default=""):
        return (self._icp().get_param(key, default) or default).strip()

    @api.model
    def inbound_client_id(self):
        return self._param("vpk_his_api.oauth_inbound_client_id")

    @api.model
    def inbound_client_secret(self):
        return self._param("vpk_his_api.oauth_inbound_client_secret")

    @api.model
    def inbound_token_ttl(self):
        raw = self._param("vpk_his_api.oauth_token_ttl", str(DEFAULT_TOKEN_TTL))
        try:
            ttl = int(raw)
        except (TypeError, ValueError):
            ttl = DEFAULT_TOKEN_TTL
        return ttl if ttl >= 120 else DEFAULT_TOKEN_TTL

    @api.model
    def his_base_url(self):
        return self._param("vpk_his_api.oauth_his_base_url").rstrip("/")

    @api.model
    def his_api_key(self):
        return self._param("vpk_his_api.oauth_his_api_key")

    @api.model
    def his_client_id(self):
        return self._param("vpk_his_api.oauth_his_client_id")

    @api.model
    def his_client_secret(self):
        return self._param("vpk_his_api.oauth_his_client_secret")

    @api.model
    def inbound_configured(self):
        return bool(self.inbound_client_id() and self.inbound_client_secret())

    @api.model
    def outbound_configured(self):
        return bool(
            self.his_base_url()
            and self.his_api_key()
            and self.his_client_id()
            and self.his_client_secret()
        )

    @api.model
    def ensure_inbound_credentials(self):
        icp = self._icp()
        if not self.inbound_client_id():
            icp.set_param("vpk_his_api.oauth_inbound_client_id", "his-client")
        if not self.inbound_client_secret():
            icp.set_param(
                "vpk_his_api.oauth_inbound_client_secret",
                secrets.token_urlsafe(24),
            )
        if not self._param("vpk_his_api.oauth_token_ttl"):
            icp.set_param("vpk_his_api.oauth_token_ttl", str(DEFAULT_TOKEN_TTL))

    @api.model
    def authenticate_inbound_client(self, client_id, client_secret):
        expected_id = self.inbound_client_id()
        expected_secret = self.inbound_client_secret()
        if not expected_id or not expected_secret or not client_id or client_secret is None:
            return False
        id_ok = hmac.compare_digest(client_id, expected_id)
        try:
            secret_ok = hmac.compare_digest(client_secret, expected_secret)
        except (TypeError, ValueError):
            secret_ok = False
        return id_ok and secret_ok

    @api.model
    def issue_inbound_token(self, grant_type, authorization_header, lang="TH"):
        client_id, client_secret = parse_basic_auth(authorization_header)
        if client_id is None:
            return envelope(
                2001,
                {
                    "error": "invalid_client",
                    "error_description": "Missing or invalid Authorization header",
                },
                lang,
            )
        if not self.authenticate_inbound_client(client_id, client_secret):
            return envelope(
                2001,
                {
                    "error": "invalid_client",
                    "error_description": "Invalid client credentials",
                },
                lang,
            )
        if grant_type != "client_credentials":
            return envelope(
                2007,
                {
                    "error": "unsupported_grant_type",
                    "error_description": "grant_type must be client_credentials",
                },
                lang,
            )
        ttl = self.inbound_token_ttl()
        access_token = self.env["vpk.his.oauth.token"].issue_token(client_id, ttl)
        return envelope(
            1000,
            {
                "access_token": access_token,
                "token_type": "Bearer",
                "expires_in": ttl,
            },
            lang,
        )

    @api.model
    def _log(self, endpoint, method, request_body, response_body, http_status, error=None):
        self.env["vpk.his.api.log"].sudo().create(
            {
                "endpoint": endpoint,
                "http_method": method,
                "request_body": dump_log_json(request_body),
                "response_body": dump_log_json(response_body),
                "state": "error" if error else "success",
                "action": "error" if error else "oauth",
                "http_status": http_status or 0,
                "error_message": error,
            }
        )

    @api.model
    def _http_json(self, method, url, headers, payload=None):
        data = None
        req_headers = dict(headers)
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json; charset=utf-8")
        request = urllib.request.Request(
            url, data=data, headers=req_headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
                body = response.read().decode("utf-8", errors="replace")
                return response.status, body
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", errors="replace")
            return err.code, body

    @api.model
    def _parse_json(self, body):
        if not body:
            return {}
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            return {"raw": body}
        return parsed if isinstance(parsed, dict) else {"raw": parsed}

    @api.model
    def _cached_session(self):
        session = self.env["vpk.his.oauth.session"].sudo().search([], limit=1)
        if not session:
            return self.env["vpk.his.oauth.session"]
        refresh_at = session.expires_at - timedelta(seconds=TOKEN_REFRESH_SKEW_SECONDS)
        if refresh_at <= fields.Datetime.now():
            return self.env["vpk.his.oauth.session"]
        return session

    @api.model
    def clear_outbound_session(self):
        self.env["vpk.his.oauth.session"].sudo().search([]).unlink()

    @api.model
    def request_his_token(self, force=False):
        if not self.outbound_configured():
            raise UserError(
                "ยังตั้งค่า HIS Base URL, API Key, Client ID หรือ Client Secret ไม่ครบ"
            )
        if not force:
            cached = self._cached_session()
            if cached:
                remaining = int(
                    (cached.expires_at - fields.Datetime.now()).total_seconds()
                )
                return {
                    "access_token": cached.access_token,
                    "token_type": cached.token_type or "Bearer",
                    "expires_in": max(remaining, 0),
                    "cached": True,
                }
        token_url = self.his_base_url() + HIS_TOKEN_PATH
        basic = base64.b64encode(
            ("%s:%s" % (self.his_client_id(), self.his_client_secret())).encode("utf-8")
        ).decode("ascii")
        headers = {
            "x-api-key": self.his_api_key(),
            "Authorization": "Basic %s" % basic,
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
        }
        payload = {"grant_type": "client_credentials"}
        try:
            http_status, body = self._http_json("POST", token_url, headers, payload)
        except Exception as err:  # noqa: BLE001
            self._log(token_url, "POST", payload, None, 0, error=str(err))
            raise UserError("ขอ Token จาก HIS ไม่สำเร็จ: %s" % err) from err
        parsed = self._parse_json(body)
        status_code = (parsed.get("status") or {}).get("code")
        data = parsed.get("data") or {}
        if http_status != 200 or status_code != 1000 or not data.get("access_token"):
            error = "HIS token request failed (HTTP %s, status.code %s)" % (
                http_status,
                status_code,
            )
            self._log(token_url, "POST", payload, parsed, http_status, error=error)
            raise UserError(error)
        expires_in = int(data.get("expires_in") or DEFAULT_TOKEN_TTL)
        now = fields.Datetime.now()
        self.clear_outbound_session()
        self.env["vpk.his.oauth.session"].sudo().create(
            {
                "access_token": data["access_token"],
                "token_type": data.get("token_type") or "Bearer",
                "expires_at": now + timedelta(seconds=expires_in),
                "obtained_at": now,
            }
        )
        self._log(token_url, "POST", payload, parsed, http_status)
        return {
            "access_token": data["access_token"],
            "token_type": data.get("token_type") or "Bearer",
            "expires_in": expires_in,
            "cached": False,
        }

    @api.model
    def his_headers(self, force_token=False):
        token = self.request_his_token(force=force_token)
        return {
            "x-api-key": self.his_api_key(),
            "Authorization": "Bearer %s" % token["access_token"],
            "Accept": "application/json",
        }

    @api.model
    def call_his(self, method, path, payload=None, query=None):
        if not self.outbound_configured():
            raise UserError("ยังตั้งค่าการเชื่อมต่อ HIS ไม่ครบ")
        if not path.startswith("/"):
            path = "/" + path
        url = self.his_base_url() + HIS_API_PREFIX + path
        if query:
            from urllib.parse import urlencode

            url = "%s?%s" % (url, urlencode(query))
        headers = self.his_headers()
        if payload is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
        try:
            http_status, body = self._http_json(method, url, headers, payload)
        except Exception as err:  # noqa: BLE001
            self._log(url, method, payload, None, 0, error=str(err))
            raise UserError("เรียก HIS ไม่สำเร็จ: %s" % err) from err
        if http_status == 401:
            self.clear_outbound_session()
            headers = self.his_headers(force_token=True)
            if payload is not None:
                headers["Content-Type"] = "application/json; charset=utf-8"
            http_status, body = self._http_json(method, url, headers, payload)
        parsed = self._parse_json(body)
        error = None if http_status == 200 else "HIS HTTP %s" % http_status
        self._log(url, method, payload or query, parsed, http_status, error=error)
        return http_status, parsed
