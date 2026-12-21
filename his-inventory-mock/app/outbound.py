"""Simulate HIS → ERP inventory events and optionally deliver them to an ERP URL."""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request

from . import db
from .protocol import ApiError
from .service import _adjust_stock, _require_item, _require_store

TOKEN_REFRESH_SKEW = 60

ERP_PATHS = {
    "TRANSFER": "/vpk/api/v2/his/inventory/transfer",
    "EXCHANGE": "/vpk/api/v2/his/inventory/exchange",
    "DISPOSAL": "/vpk/api/v2/his/inventory/disposal",
    "PATIENT_ISSUE": "/vpk/api/v2/his/inventory/patient-issue",
}


def _next_doc(prefix: str) -> str:
    key = f"seq_{prefix}"
    current = int(db.get_setting(key, "0") or 0)
    if current == 0:
        current = db.CONN.execute("SELECT COUNT(*) AS n FROM outbound_log").fetchone()["n"]
    current += 1
    db.set_setting(key, str(current))
    return f"{prefix}{current:04d}"


def erp_token_url() -> str:
    configured = (db.get_setting("erp_token_url") or "").strip()
    if configured:
        return configured
    base = (db.get_setting("erp_base_url") or "").rstrip("/")
    return f"{base}/vpk/api/v2/his/oauth/token" if base else ""


def erp_auth_check_url() -> str:
    base = (db.get_setting("erp_base_url") or "").rstrip("/")
    return f"{base}/vpk/api/v2/his/inventory/auth-check" if base else ""


def erp_oauth_configured() -> bool:
    return bool(
        erp_token_url()
        and (db.get_setting("erp_client_id") or "").strip()
        and (db.get_setting("erp_client_secret") or "").strip()
    )


def clear_erp_token() -> None:
    db.set_setting("erp_access_token", "")
    db.set_setting("erp_token_expires_at", "0")


def request_erp_token(force: bool = False) -> dict:
    if not erp_oauth_configured():
        raise ApiError("INV-ERR-010", "ยังไม่ได้ตั้งค่า Client ID / Secret ของ ERP")
    cached = (db.get_setting("erp_access_token") or "").strip()
    expires_at = float(db.get_setting("erp_token_expires_at", "0") or 0)
    if not force and cached and expires_at - TOKEN_REFRESH_SKEW > time.time():
        return {
            "access_token": cached,
            "token_type": "Bearer",
            "expires_in": max(int(expires_at - time.time()), 0),
            "cached": True,
        }
    client_id = db.get_setting("erp_client_id").strip()
    client_secret = db.get_setting("erp_client_secret").strip()
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    body = json.dumps({"grant_type": "client_credentials"}).encode("utf-8")
    req = urllib.request.Request(
        erp_token_url(),
        data=body,
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            parsed = json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
            http_status = resp.status
    except urllib.error.HTTPError as err:
        parsed = {"raw": err.read().decode("utf-8", errors="replace")[:2000]}
        http_status = err.code
    except Exception as err:  # noqa: BLE001
        raise ApiError("INV-ERR-011", f"ขอ Token จาก ERP ไม่สำเร็จ: {err}") from err
    status_code = (parsed.get("status") or {}).get("code")
    data = parsed.get("data") or {}
    if http_status != 200 or status_code != 1000 or not data.get("access_token"):
        raise ApiError(
            "INV-ERR-010",
            f"ERP ไม่ออก Token (HTTP {http_status}, status.code {status_code})",
        )
    expires_in = int(data.get("expires_in") or 600)
    db.set_setting("erp_access_token", data["access_token"])
    db.set_setting("erp_token_expires_at", str(time.time() + expires_in))
    db.log_request("HIS→ERP", "POST", "/oauth/token", 200, 1000, "erp token issued")
    return {
        "access_token": data["access_token"],
        "token_type": data.get("token_type") or "Bearer",
        "expires_in": expires_in,
        "cached": False,
    }


def _http_json(method: str, url: str, headers: dict, payload: dict | None = None) -> tuple[int | None, dict, str]:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            http_status = resp.status
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        http_status = err.code
    except Exception as err:  # noqa: BLE001
        return None, {}, str(err)
    try:
        parsed = json.loads(raw) if raw.strip() else {}
        if not isinstance(parsed, dict):
            parsed = {"raw": raw[:500]}
    except json.JSONDecodeError:
        parsed = {"raw": raw[:500]}
    return http_status, parsed, raw[:500]


def _require_erp_auth_target() -> None:
    if not erp_token_url():
        raise ApiError("INV-ERR-010", "ยังไม่ได้ตั้ง ERP Base URL หรือ ERP Token URL")
    if not (db.get_setting("erp_client_id") or "").strip() or not (db.get_setting("erp_client_secret") or "").strip():
        raise ApiError("INV-ERR-010", "ยังไม่ได้ตั้งค่า Client ID / Secret ของ ERP")
    if not erp_auth_check_url():
        raise ApiError("INV-ERR-010", "ยังไม่ได้ตั้ง ERP Base URL")


def _call_erp_token(client_id: str, client_secret: str, grant_type: str) -> dict:
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    http_status, parsed, raw = _http_json(
        "POST",
        erp_token_url(),
        {
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
        },
        {"grant_type": grant_type},
    )
    status_code = (parsed.get("status") or {}).get("code")
    data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
    summary = "erp token issued" if http_status == 200 and status_code == 1000 else (data.get("error") or parsed.get("error") or raw or "token failed")
    db.log_request("HIS→ERP", "POST", "/oauth/token", http_status, status_code, str(summary)[:200])
    return {
        "http_status": http_status,
        "status_code": status_code,
        "error": data.get("error") or parsed.get("error"),
        "has_token": bool(data.get("access_token")),
        "expires_in": data.get("expires_in"),
        "access_token": data.get("access_token"),
        "detail": None if http_status is not None else raw,
    }


def _call_erp_auth_check(token: str | None) -> dict:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    http_status, parsed, raw = _http_json("GET", erp_auth_check_url(), headers)
    status_code = (parsed.get("status") or {}).get("code")
    data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
    summary = "authenticated" if http_status == 200 and status_code == 1000 else (parsed.get("error") or raw or "auth-check failed")
    db.log_request("HIS→ERP", "GET", "/inventory/auth-check", http_status, status_code, str(summary)[:200])
    return {
        "http_status": http_status,
        "status_code": status_code,
        "authenticated": data.get("authenticated"),
        "client_id": data.get("client_id"),
        "expires_in": data.get("expires_in"),
        "error": parsed.get("error"),
        "detail": None if http_status is not None else raw,
    }


def _auth_result(case: str, title: str, expected: str, actual: str, passed: bool) -> dict:
    return {
        "case": case,
        "title": title,
        "expected": expected,
        "actual": actual,
        "passed": passed,
    }


def _fmt_token(result: dict) -> str:
    if result.get("http_status") is None:
        return result.get("detail") or "เรียก ERP ไม่ได้"
    parts = [f"HTTP {result['http_status']}"]
    if result.get("status_code") is not None:
        parts.append(f"status.code {result['status_code']}")
    if result.get("error"):
        parts.append(str(result["error"]))
    return ", ".join(parts)


def _fmt_auth_check(result: dict) -> str:
    if result.get("http_status") is None:
        return result.get("detail") or "เรียก ERP ไม่ได้"
    parts = [f"HTTP {result['http_status']}"]
    if result.get("status_code") is not None:
        parts.append(f"status.code {result['status_code']}")
    if result.get("authenticated") is True:
        parts.append("authenticated")
    if result.get("error"):
        parts.append(str(result["error"]))
    return ", ".join(parts)


AUTH_CASES = (
    "token_ok",
    "token_invalid_client",
    "token_bad_grant",
    "auth_check_ok",
    "auth_check_missing",
    "auth_check_invalid",
)


def run_erp_auth_test(case: str) -> dict:
    _require_erp_auth_target()
    client_id = db.get_setting("erp_client_id").strip()
    client_secret = db.get_setting("erp_client_secret").strip()

    if case == "token_ok":
        result = _call_erp_token(client_id, client_secret, "client_credentials")
        passed = result["http_status"] == 200 and result["status_code"] == 1000 and result["has_token"]
        if passed:
            expires_in = int(result.get("expires_in") or 600)
            db.set_setting("erp_access_token", result["access_token"])
            db.set_setting("erp_token_expires_at", str(time.time() + expires_in))
        return _auth_result(case, "ขอ Token ด้วย Client ที่ถูกต้อง", "HTTP 200, status.code 1000", _fmt_token(result), passed)

    if case == "token_invalid_client":
        result = _call_erp_token(client_id, "wrong-secret", "client_credentials")
        passed = result["http_status"] == 200 and result["status_code"] == 2001
        return _auth_result(case, "Client Secret ผิด", "HTTP 200, status.code 2001", _fmt_token(result), passed)

    if case == "token_bad_grant":
        result = _call_erp_token(client_id, client_secret, "password")
        passed = result["http_status"] == 200 and result["status_code"] == 2007
        return _auth_result(case, "grant_type ผิด", "HTTP 200, status.code 2007", _fmt_token(result), passed)

    if case == "auth_check_ok":
        token = request_erp_token(force=True)["access_token"]
        result = _call_erp_auth_check(token)
        passed = result["http_status"] == 200 and result["status_code"] == 1000 and result.get("authenticated") is True
        return _auth_result(case, "ตรวจ Token ที่ถูกต้อง", "HTTP 200, status.code 1000", _fmt_auth_check(result), passed)

    if case == "auth_check_missing":
        result = _call_erp_auth_check(None)
        passed = result["http_status"] == 401
        return _auth_result(case, "เรียกโดยไม่มี Token", "HTTP 401", _fmt_auth_check(result), passed)

    if case == "auth_check_invalid":
        result = _call_erp_auth_check("invalid-token")
        passed = result["http_status"] == 401
        return _auth_result(case, "เรียกด้วย Token ผิด", "HTTP 401", _fmt_auth_check(result), passed)

    raise ApiError("INV-ERR-009", "ไม่รู้จักรายการทดสอบ Auth")


def run_erp_auth_tests(case: str = "all") -> dict:
    cases = AUTH_CASES if case == "all" else (case,)
    results = [run_erp_auth_test(item) for item in cases]
    return {
        "ok": all(item["passed"] for item in results),
        "passed": sum(1 for item in results if item["passed"]),
        "total": len(results),
        "token_url": erp_token_url(),
        "auth_check_url": erp_auth_check_url(),
        "results": results,
    }


def _erp_headers(force_token: bool = False) -> dict:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if erp_oauth_configured():
        token = request_erp_token(force=force_token)
        headers["Authorization"] = f"Bearer {token['access_token']}"
    return headers


def _post_erp(target: str, payload: dict, force_token: bool = False) -> tuple[int, str]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        target,
        data=data,
        headers=_erp_headers(force_token=force_token),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")[:2000]
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", errors="replace")[:2000]


def _deliver(interface: str, payload: dict) -> dict:
    base = (db.get_setting("erp_base_url") or "").rstrip("/")
    target = f"{base}{ERP_PATHS[interface]}" if base else ""
    response_text = ""
    state = "queued"
    if target:
        try:
            http_status, response_text = _post_erp(target, payload)
            if http_status == 401 and erp_oauth_configured():
                clear_erp_token()
                http_status, response_text = _post_erp(target, payload, force_token=True)
            state = "sent" if 200 <= http_status < 300 else "error"
        except ApiError as err:
            response_text = err.message
            state = "error"
        except Exception as err:  # noqa: BLE001
            response_text = str(err)
            state = "error"
    with db._LOCK:
        db.CONN.execute(
            "INSERT INTO outbound_log(at, interface, transaction_id, target_url, request_json, response_text, state) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                db.iso_now(),
                interface,
                payload.get("transaction_id") or (payload.get("records") or [{}])[0].get("transaction_id"),
                target or None,
                json.dumps(payload, ensure_ascii=False),
                response_text,
                state,
            ),
        )
        db.CONN.commit()
    return {"state": state, "target_url": target or None, "payload": payload, "response": response_text}


def send_request(body: dict) -> dict:
    """Sub store requests stock from the main store. No stock movement yet."""
    source = body.get("source_store_code") or "MAIN01"
    dest = body.get("destination_store_code") or "PHARM01"
    _require_store(source)
    _require_store(dest)
    item = _require_item(body.get("item_code") or "DRG00001")
    qty = float(body.get("qty") or 10)
    transfer_no = body.get("transfer_no") or _next_doc("REQ")
    payload = {
        "transaction_id": body.get("transaction_id") or f"HIS-REQ-{transfer_no}",
        "type": "REQUESTED",
        "transfer_no": transfer_no,
        "transfer_date": db.iso_now(),
        "source_store_code": source,
        "destination_store_code": dest,
        "requested_by": body.get("requested_by") or "EMP0001",
        "items": [
            {
                "line_no": 1,
                "item_code": item["item_code"],
                "requested_qty": qty,
                "uom": item["base_uom"],
            }
        ],
    }
    return _deliver("TRANSFER", payload)


def send_sub_transfer(body: dict) -> dict:
    source = body.get("source_store_code") or "PHARM01"
    dest = body.get("destination_store_code") or "WARD01"
    src = _require_store(source)
    dst = _require_store(dest)
    if src["store_type"] != "Sub" or dst["store_type"] != "Sub":
        raise ApiError("INV-ERR-008", "Sub-store transfer requires two Sub stores")
    item = _require_item(body.get("item_code") or "DRG00001")
    batch = body.get("batch_no") or "BATCH001"
    qty = float(body.get("qty") or 5)
    transfer_no = body.get("transfer_no") or _next_doc("TRF")
    occurred = db.iso_now()
    with db._LOCK:
        _adjust_stock(source, item["item_code"], batch, body.get("expiry_date") or "2028-06-30", -qty, "HIS_TRANSFER_OUT", transfer_no, occurred)
        _adjust_stock(dest, item["item_code"], batch, body.get("expiry_date") or "2028-06-30", qty, "HIS_TRANSFER_IN", transfer_no, occurred)
        db.CONN.commit()
    payload = {
        "transaction_id": body.get("transaction_id") or f"HIS-TRF-{transfer_no}",
        "type": "TRANSFERRED",
        "transfer_no": transfer_no,
        "transfer_date": occurred,
        "source_store_code": source,
        "destination_store_code": dest,
        "requested_by": "EMP0001",
        "approved_by": "EMP0002",
        "items": [
            {
                "line_no": 1,
                "item_code": item["item_code"],
                "batch_no": batch,
                "expiry_date": body.get("expiry_date") or "2028-06-30",
                "requested_qty": qty,
                "transferred_qty": qty,
                "uom": item["base_uom"],
            }
        ],
    }
    return _deliver("TRANSFER", payload)


def send_exchange(body: dict) -> dict:
    source = body.get("source_store_code") or "PHARM01"
    dest = body.get("destination_store_code") or "EXCH01"
    src = _require_store(source)
    dst = _require_store(dest)
    if dst["store_type"] != "Exchange":
        raise ApiError("INV-ERR-008", "destination_store_code must be an Exchange store")
    item = _require_item(body.get("item_code") or "DRG00001")
    batch = body.get("batch_no") or "BATCH001"
    qty = float(body.get("qty") or 5)
    exchange_no = body.get("exchange_no") or _next_doc("EXC")
    occurred = db.iso_now()
    with db._LOCK:
        if src["store_type"] == "Sub":
            _adjust_stock(source, item["item_code"], batch, "2028-06-30", -qty, "EXCHANGE_OUT", exchange_no, occurred)
        payload = {
            "transaction_id": body.get("transaction_id") or f"HIS-EXC-{exchange_no}",
            "type": "CONFIRMED",
            "exchange_no": exchange_no,
            "exchange_date": occurred,
            "source_store_code": source,
            "destination_store_code": dest,
            "exchange_reason": body.get("exchange_reason") or "ใกล้หมดอายุ ขอเปลี่ยน lot ใหม่",
            "items": [
                {
                    "line_no": 1,
                    "item_code": item["item_code"],
                    "batch_no": batch,
                    "expiry_date": "2028-06-30",
                    "qty": qty,
                    "uom": item["base_uom"],
                }
            ],
        }
        db.CONN.execute(
            "INSERT INTO exchanges(exchange_no, payload, state, created_at) VALUES (?, ?, ?, ?)",
            (exchange_no, json.dumps(payload, ensure_ascii=False), "CONFIRMED", occurred),
        )
        db.CONN.commit()
    return _deliver("EXCHANGE", payload)


def send_disposal(body: dict) -> dict:
    source = body.get("source_store_code") or "PHARM01"
    dest = body.get("destination_store_code") or "DISP01"
    src = _require_store(source)
    dst = _require_store(dest)
    if dst["store_type"] != "Disposal":
        raise ApiError("INV-ERR-008", "destination_store_code must be a Disposal store")
    item = _require_item(body.get("item_code") or "DRG00001")
    batch = body.get("batch_no") or "BATCH-OLD"
    qty = float(body.get("qty") or 2)
    disposal_no = body.get("disposal_no") or _next_doc("DSP")
    occurred = db.iso_now()
    with db._LOCK:
        if src["store_type"] == "Sub":
            _adjust_stock(source, item["item_code"], batch, None, -qty, "DISPOSAL", disposal_no, occurred)
        db.CONN.commit()
    payload = {
        "transaction_id": body.get("transaction_id") or f"HIS-DSP-{disposal_no}",
        "type": "CONFIRMED",
        "disposal_no": disposal_no,
        "disposal_date": occurred,
        "source_store_code": source,
        "destination_store_code": dest,
        "approved_by": "EMP0002",
        "items": [
            {
                "line_no": 1,
                "item_code": item["item_code"],
                "batch_no": batch,
                "expiry_date": "2026-01-31",
                "disposal_qty": qty,
                "uom": item["base_uom"],
                "disposal_reason_code": body.get("disposal_reason_code") or "EXP",
            }
        ],
    }
    return _deliver("DISPOSAL", payload)


def send_patient_issue(body: dict) -> dict:
    store = body.get("store_code") or "PHARM01"
    src = _require_store(store)
    item = _require_item(body.get("item_code") or "DRG00001")
    batch = body.get("batch_no") or "BATCH001"
    qty = float(body.get("qty") or 10)
    issue_no = body.get("issue_no") or _next_doc("ISS")
    occurred = db.iso_now()
    with db._LOCK:
        if src["store_type"] == "Sub":
            _adjust_stock(store, item["item_code"], batch, "2028-06-30", -qty, "PATIENT_ISSUE", issue_no, occurred)
        db.CONN.commit()
    payload = {
        "records": [
            {
                "transaction_id": body.get("transaction_id") or f"HIS-ISS-{issue_no}",
                "type": "CONFIRMED",
                "issue_no": issue_no,
                "issue_date": occurred,
                "hospital_code": "HOSP001",
                "patient_type": body.get("patient_type") or "OPD",
                "patient_hn": body.get("patient_hn") or "6500123",
                "visit_no": body.get("visit_no") or "6808250001",
                "department_code": "OPD",
                "store_code": store,
                "issued_by": "EMP0003",
                "items": [
                    {
                        "line_no": 1,
                        "item_code": item["item_code"],
                        "batch_no": batch,
                        "expiry_date": "2028-06-30",
                        "issue_qty": qty,
                        "uom": item["base_uom"],
                    }
                ],
            }
        ]
    }
    return _deliver("PATIENT_ISSUE", payload)
