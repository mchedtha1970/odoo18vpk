"""Response envelope, validation helpers and error codes from the HIS inventory spec."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

BANGKOK = timezone(timedelta(hours=7))

STATUS_TEXT = {
    1000: ("สำเร็จ", "การร้องขอสำเร็จ", "Success", "Request successful"),
    1799: ("ข้อมูลไม่ถูกต้อง", "ข้อมูลนำเข้าไม่ถูกต้อง", "Invalid input", "Invalid input data"),
    1899: (
        "ไม่สามารถดำเนินการต่อได้",
        "ขออภัยระบบไม่สามารถทำรายการได้ในขณะนี้",
        "Unable to proceed",
        "The transaction cannot be processed",
    ),
    1999: ("ระบบขัดข้อง", "ระบบขัดข้องชั่วคราว", "Temporary error", "Temporary system error"),
    2001: ("ไม่ได้รับอนุญาต", "การร้องขอไม่ได้รับอนุญาต", "Unauthorized", "The request is unauthorized"),
    2007: ("ไม่รองรับ", "ไม่รองรับ grant_type นี้", "Unsupported", "Unsupported grant_type"),
}

ERROR_STATUS = {
    "INV-ERR-001": 1899,
    "INV-ERR-002": 1899,
    "INV-ERR-003": 1899,
    "INV-ERR-004": 1899,
    "INV-ERR-005": 1899,
    "INV-ERR-006": 1899,
    "INV-ERR-007": 1899,
    "INV-ERR-008": 1899,
    "INV-ERR-009": 1799,
    "INV-ERR-013": 1899,
    "INV-ERR-014": 1899,
    "INV-ERR-015": 1899,
}

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DT_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)


class ApiError(Exception):
    def __init__(self, error_code: str, message: str, errors=None, transaction_id=None):
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.errors = errors or []
        self.transaction_id = transaction_id
        self.status_code = ERROR_STATUS.get(error_code, 1899)


def lang_of(header: str | None) -> str:
    if header and header.strip().upper().startswith("EN"):
        return "EN"
    return "TH"


def envelope(code: int, data, lang: str = "TH") -> dict:
    th_h, th_d, en_h, en_d = STATUS_TEXT[code]
    header, description = (en_h, en_d) if lang == "EN" else (th_h, th_d)
    return {"status": {"code": code, "header": header, "description": description}, "data": data}


def ok(data, lang: str = "TH") -> dict:
    return envelope(1000, data, lang)


def fail(err: ApiError, lang: str = "TH") -> dict:
    data = {
        "status": "FAILED",
        "error_code": err.error_code,
        "message": err.message,
        "errors": err.errors,
    }
    if err.transaction_id:
        data["transaction_id"] = err.transaction_id
    return envelope(err.status_code, data, lang)


def payload_hash(payload) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def require_str(payload: dict, field: str, maxlen: int, errors: list) -> str | None:
    value = payload.get(field)
    if value is None or value == "":
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} is required"})
        return None
    if not isinstance(value, str):
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} must be a string"})
        return None
    if len(value) > maxlen:
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} exceeds {maxlen}"})
        return None
    return value


def optional_str(payload: dict, field: str, maxlen: int, errors: list) -> str | None:
    if field not in payload or payload.get(field) is None:
        return None
    return require_str(payload, field, maxlen, errors)


def require_bool(payload: dict, field: str, errors: list) -> bool | None:
    if field not in payload or not isinstance(payload.get(field), bool):
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} must be boolean"})
        return None
    return payload[field]


def require_number(payload: dict, field: str, errors: list, allow_zero: bool = True) -> float | None:
    value = payload.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} must be a number"})
        return None
    number = float(value)
    if number < 0 or (not allow_zero and number == 0):
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} must be greater than 0"})
        return None
    return round(number, 4)


def parse_datetime(value, field: str, errors: list) -> datetime | None:
    if not isinstance(value, str) or not DT_RE.match(value):
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} must be ISO 8601 with offset"})
        return None
    text = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} is not a valid datetime"})
        return None


def parse_date(value, field: str, errors: list):
    if not isinstance(value, str) or not DATE_RE.match(value):
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} must be YYYY-MM-DD"})
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        errors.append({"field": field, "error_code": "INV-ERR-009", "message": f"{field} is not a valid date"})
        return None


def raise_if(errors: list, transaction_id=None) -> None:
    if errors:
        raise ApiError("INV-ERR-009", "Invalid or incomplete input", errors, transaction_id)
