# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import json
import logging
import re
import time
from urllib.parse import quote, urlencode

import requests

from odoo import _, api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

MAX_LOG_BODY = 20000
_BASE64_RE = re.compile(r'("content_base64"\s*:\s*")([^"]*)(")')


class ProcurementWebClient(models.AbstractModel):
    _name = "procurement.web.client"
    _description = "ERP Procurement API client (เว็บไซต์โรงพยาบาล)"

    @api.model
    def _config(self):
        icp = self.env["ir.config_parameter"].sudo()
        base_url = (icp.get_param("vpk_procurement_web.base_url") or "").strip().rstrip("/")
        api_key = (icp.get_param("vpk_procurement_web.api_key") or "").strip()
        timeout = max(int(icp.get_param("vpk_procurement_web.timeout", 120) or 120), 120)
        if not base_url:
            raise UserError(_("ยังไม่ได้ตั้ง Base URL ของเว็บไซต์โรงพยาบาล"))
        if not base_url.lower().startswith("https://"):
            raise UserError(_("Base URL ต้องขึ้นต้นด้วย https:// ระบบไม่ส่ง API key ผ่าน HTTP"))
        if not api_key:
            raise UserError(_("ยังไม่ได้ตั้ง API Key ของเว็บไซต์โรงพยาบาล"))
        return base_url, api_key, timeout

    @api.model
    def _build_url(self, base_url, path, query=None):
        query_string = urlencode(query or {}, quote_via=quote)
        if "rest_route=" in base_url:
            url = base_url + path
            return url + ("&" + query_string if query_string else "")
        return base_url + path + ("?" + query_string if query_string else "")

    @api.model
    def _mask_body(self, text):
        if not text:
            return text
        masked = _BASE64_RE.sub(
            lambda m: '%s<base64 %s chars>%s' % (m.group(1), len(m.group(2)), m.group(3)), text
        )
        return masked[:MAX_LOG_BODY]

    @api.model
    def _request(self, method, path, payload=None, query=None, announcement=None):
        base_url, api_key, timeout = self._config()
        url = self._build_url(base_url, path, query)
        headers = {
            "X-ERP-API-Key": api_key,
            "Accept": "application/json",
        }
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"

        started = time.monotonic()
        status = 0
        data = None
        response_text = ""
        try:
            response = requests.request(
                method,
                url,
                data=body,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
            )
            status = response.status_code
            response_text = response.text or ""
            try:
                data = response.json()
            except ValueError:
                data = None
            if 300 <= status < 400:
                data = {
                    "code": "redirect",
                    "message": _("เว็บตอบ redirect (%s) ระบบไม่ตาม redirect เพื่อกัน API key รั่ว")
                    % (response.headers.get("Location") or ""),
                }
                status = 400
        except requests.RequestException as error:
            status = 0
            data = {"code": "connection", "message": str(error)}
            response_text = str(error)
        duration = int((time.monotonic() - started) * 1000)

        self._write_log(method, path, query, body, status, data, response_text, duration, announcement)
        return status, data

    @api.model
    def _write_log(self, method, path, query, body, status, data, response_text, duration, announcement):
        data = data if isinstance(data, dict) else {}
        full_path = path + ("?" + urlencode(query or {}, quote_via=quote) if query else "")
        request_text = body.decode("utf-8") if body else ""
        self.env["procurement.web.announcement.log"].sudo().create(
            {
                "announcement_id": announcement.id if announcement else False,
                "erp_ref": announcement.erp_ref if announcement else False,
                "http_method": method,
                "path": full_path,
                "http_status": status,
                "action": data.get("action"),
                "error_code": data.get("code") if status >= 400 or status == 0 else False,
                "error_message": data.get("message") if status >= 400 or status == 0 else False,
                "request_body": self._mask_body(request_text),
                "response_body": self._mask_body(response_text),
                "duration_ms": duration,
                "user_id": self.env.user.id,
                "company_id": (announcement.company_id.id if announcement else self.env.company.id),
            }
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @api.model
    def ping(self):
        return self._request("GET", "/ping")

    @api.model
    def action_ping(self):
        status, data = self.ping()
        data = data if isinstance(data, dict) else {}
        if status == 200 and data.get("message") == "pong":
            message = _(
                "เชื่อมต่อได้ · site %(site)s · plugin %(plugin)s · เวลาเว็บ %(time)s · "
                "สถานะเริ่มต้น %(post_status)s",
                site=data.get("site") or "-",
                plugin=data.get("plugin") or "-",
                time=data.get("server_time") or "-",
                post_status=data.get("post_status") or "-",
            )
            kind = "success"
        else:
            message = self.env["procurement.web.announcement"]._error_text(status, data)
            kind = "danger"
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("ทดสอบการเชื่อมต่อเว็บไซต์โรงพยาบาล"),
                "message": message,
                "type": kind,
                "sticky": kind == "danger",
            },
        }

    @api.model
    def push(self, announcement):
        announcement.ensure_one()
        payload = announcement._prepare_payload()
        announcement.write({"sync_state": "sending"})
        status, data = self._request("POST", "/procurement", payload=payload, announcement=announcement)
        if status in (200, 201, 202):
            announcement._apply_push_success(status, data)
        else:
            announcement._apply_push_failure(status, data)
        return status, data

    @api.model
    def fetch(self, announcement):
        announcement.ensure_one()
        path = "/procurement/" + quote(announcement.erp_ref, safe="")
        status, data = self._request("GET", path, announcement=announcement)
        announcement._apply_fetch_result(status, data)
        return status, data

    @api.model
    def withdraw(self, announcement, reason):
        announcement.ensure_one()
        path = "/procurement/" + quote(announcement.erp_ref, safe="")
        query = {"reason": reason} if reason else None
        status, data = self._request("DELETE", path, query=query, announcement=announcement)
        error = announcement._apply_withdraw_result(status, data)
        return status, data, error
