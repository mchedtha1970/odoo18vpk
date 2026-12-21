# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import hashlib
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from odoo import fields

ICT = ZoneInfo("Asia/Bangkok")
UTC = ZoneInfo("UTC")

HIS_STATUS = (
    "PENDING",
    "PROCESSING",
    "POSTED",
    "FAILED",
    "RETRYING",
    "CANCELLED",
)

INV_ERRORS = {
    "INV-ERR-001": (422, "Item code not found"),
    "INV-ERR-002": (422, "Store code not found"),
    "INV-ERR-003": (422, "Insufficient stock balance"),
    "INV-ERR-004": (422, "UoM does not match base_uom"),
    "INV-ERR-005": (422, "Batch not found"),
    "INV-ERR-006": (422, "Batch expired"),
    "INV-ERR-007": (409, "transaction_id reused with a different payload"),
    "INV-ERR-008": (422, "Invalid transaction state"),
    "INV-ERR-009": (400, "Required field missing or invalid"),
    "INV-ERR-010": (401, "Missing or invalid token"),
    "INV-ERR-011": (500, "Internal ERP error"),
    "INV-ERR-012": (503, "ERP is not ready"),
    "INV-ERR-013": (422, "Accounting period is closed"),
    "INV-ERR-014": (422, "Department or station code not found"),
    "INV-ERR-015": (404, "transaction_id not found"),
}

RETRYABLE_HIS_HTTP = {502, 503, 504}
DATA_ERROR_STATUS_CODES = {1799, 1899}


class InventoryError(Exception):
    def __init__(self, error_code, message=None, errors=None, http_status=None):
        self.error_code = error_code
        default_http, default_message = INV_ERRORS.get(
            error_code, (500, "Internal ERP error")
        )
        self.http_status = http_status or default_http
        self.message = message or default_message
        self.errors = errors or []
        super().__init__(self.message)


def payload_hash(payload):
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def dump_json(payload):
    if payload in (None, False):
        return False
    if isinstance(payload, str):
        return payload
    return json.dumps(payload, ensure_ascii=False, indent=2, default=str)


def load_json(raw, default=None):
    if not raw:
        return default if default is not None else {}
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return default if default is not None else {}


def to_his_datetime(value):
    if not value:
        value = fields.Datetime.now()
    if isinstance(value, str):
        value = parse_his_datetime(value) or fields.Datetime.now()
    if getattr(value, "tzinfo", None) is None:
        value = value.replace(tzinfo=UTC)
    local = value.astimezone(ICT)
    return local.strftime("%Y-%m-%dT%H:%M:%S+07:00")


def to_his_date(value):
    if not value:
        return None
    if isinstance(value, str):
        return value[:10]
    return fields.Date.to_string(value)


def parse_his_datetime(value):
    if not value:
        return False
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        try:
            parsed = datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            try:
                parsed = datetime.strptime(text[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
            except ValueError:
                return False
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ICT)
    return parsed.astimezone(UTC).replace(tzinfo=None)


def parse_his_date(value):
    if not value:
        return False
    text = str(value).strip()[:10]
    try:
        return fields.Date.to_date(text)
    except Exception:  # noqa: BLE001
        return False


def event_response(
    transaction_id,
    status,
    reference_no=None,
    error_code=None,
    message=None,
    errors=None,
    request_no=None,
):
    body = {
        "transaction_id": transaction_id,
        "reference_no": reference_no,
        "status": status,
        "error_code": error_code,
        "message": message
        or (
            "Transaction posted successfully"
            if status == "POSTED"
            else "Transaction failed"
        ),
        "errors": errors or [],
    }
    if request_no:
        body["request_no"] = request_no
    return body


def failed_response(transaction_id, error, request_no=None):
    if isinstance(error, InventoryError):
        return event_response(
            transaction_id,
            "FAILED",
            error_code=error.error_code,
            message=error.message,
            errors=error.errors,
            request_no=request_no,
        ), error.http_status
    wrapped = InventoryError("INV-ERR-011", str(error))
    return failed_response(transaction_id, wrapped, request_no=request_no)


def http_for_error(error_code):
    return INV_ERRORS.get(error_code, (500, ""))[0]


def require_fields(payload, names):
    missing = [name for name in names if payload.get(name) in (None, "", [])]
    if missing:
        raise InventoryError(
            "INV-ERR-009",
            "Missing required fields: %s" % ", ".join(missing),
        )


def as_list(value):
    return value if isinstance(value, list) else []


def clean_str(value):
    if value in (None, False):
        return ""
    return str(value).strip()


def to_float(value, field_name="qty"):
    try:
        return float(value)
    except (TypeError, ValueError) as err:
        raise InventoryError(
            "INV-ERR-009", "%s must be a number" % field_name
        ) from err
