# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import json
import logging

from odoo import http
from odoo.http import request

from odoo.addons.vpk_his_api.controllers.his_oauth import HisOauthController
from odoo.addons.vpk_his_api.models.his_inventory_common import (
    InventoryError,
    dump_json,
    failed_response,
)
from odoo.addons.vpk_his_api.models.his_oauth import dump_log_json

_logger = logging.getLogger(__name__)


class HisInventoryController(HisOauthController):
    def _parse_json(self):
        raw = request.httprequest.get_data(as_text=True) or ""
        if not raw.strip():
            raise InventoryError("INV-ERR-009", "Empty request body")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as err:
            raise InventoryError("INV-ERR-009", "Invalid JSON body") from err
        if not isinstance(payload, dict):
            raise InventoryError("INV-ERR-009", "JSON body must be an object")
        return payload

    def _log_inventory(
        self, endpoint, payload, body, http_status, transaction_id=None, direction="inbound"
    ):
        success = http_status < 400 and (
            not isinstance(body, dict) or body.get("status") != "FAILED"
        )
        request.env["vpk.his.api.log"].sudo().create(
            {
                "endpoint": endpoint,
                "http_method": request.httprequest.method,
                "remote_addr": request.httprequest.remote_addr,
                "request_body": dump_log_json(payload),
                "response_body": dump_log_json(body),
                "state": "success" if success else "error",
                "action": "ingested" if success else "error",
                "http_status": http_status,
                "external_id": transaction_id,
                "transaction_id": transaction_id,
                "inventory_direction": direction,
                "source_system": "HIS",
                "error_message": False
                if success
                else (body.get("message") if isinstance(body, dict) else dump_json(body)),
            }
        )

    def _auth_or_error(self, endpoint):
        token, error = self.authenticate_bearer()
        if error:
            body = {
                "transaction_id": None,
                "reference_no": None,
                "status": "FAILED",
                "error_code": "INV-ERR-010" if error.status_code == 401 else "INV-ERR-012",
                "message": "Token is missing, invalid or expired"
                if error.status_code == 401
                else "HIS API is disabled",
                "errors": [],
            }
            self._log_inventory(endpoint, None, body, error.status_code)
            return None, self._json(body, status=error.status_code)
        return token, None

    def _handle_post(self, endpoint, handler):
        _token, error = self._auth_or_error(endpoint)
        if error:
            return error
        payload = None
        try:
            payload = self._parse_json()
            body, status = handler(payload)
        except InventoryError as err:
            body, status = failed_response(
                (payload or {}).get("transaction_id") if payload else None, err
            )
        except Exception:  # noqa: BLE001
            _logger.exception("HIS inventory endpoint failed")
            body, status = failed_response(
                (payload or {}).get("transaction_id") if payload else None,
                InventoryError("INV-ERR-011"),
            )
        transaction_id = None
        if isinstance(payload, dict):
            transaction_id = payload.get("transaction_id")
            if not transaction_id and payload.get("records"):
                first = payload["records"][0] if payload["records"] else {}
                transaction_id = first.get("transaction_id") if isinstance(first, dict) else None
        self._log_inventory(endpoint, payload, body, status, transaction_id)
        return self._json(body, status=status)

    @http.route(
        "/vpk/api/v2/his/inventory/transfer",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
        website=False,
    )
    def inventory_transfer(self, **kwargs):
        inbound = request.env["vpk.his.inventory.inbound"].sudo()
        return self._handle_post(
            "/vpk/api/v2/his/inventory/transfer", inbound.handle_transfer
        )

    @http.route(
        "/vpk/api/v2/his/inventory/exchange",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
        website=False,
    )
    def inventory_exchange(self, **kwargs):
        inbound = request.env["vpk.his.inventory.inbound"].sudo()
        return self._handle_post(
            "/vpk/api/v2/his/inventory/exchange", inbound.handle_exchange
        )

    @http.route(
        "/vpk/api/v2/his/inventory/disposal",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
        website=False,
    )
    def inventory_disposal(self, **kwargs):
        inbound = request.env["vpk.his.inventory.inbound"].sudo()
        return self._handle_post(
            "/vpk/api/v2/his/inventory/disposal", inbound.handle_disposal
        )

    @http.route(
        "/vpk/api/v2/his/inventory/patient-issue",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
        website=False,
    )
    def inventory_patient_issue(self, **kwargs):
        inbound = request.env["vpk.his.inventory.inbound"].sudo()
        return self._handle_post(
            "/vpk/api/v2/his/inventory/patient-issue", inbound.handle_patient_issue
        )

    @http.route(
        "/vpk/api/v2/his/inventory/transaction-info/<string:transaction_id>",
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
        save_session=False,
        website=False,
    )
    def inventory_transaction_info(self, transaction_id, **kwargs):
        endpoint = "/vpk/api/v2/his/inventory/transaction-info/%s" % transaction_id
        _token, error = self._auth_or_error(endpoint)
        if error:
            return error
        body, status = (
            request.env["vpk.his.inventory.inbound"]
            .sudo()
            .handle_transaction_info(transaction_id)
        )
        self._log_inventory(endpoint, None, body, status, transaction_id)
        return self._json(body, status=status)
