"""HIS inventory mock API and test console."""
from __future__ import annotations

import base64
import os
import secrets
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from . import db, outbound, service
from .protocol import ApiError, envelope, fail, lang_of, ok

API_KEY = os.environ.get("HIS_MOCK_API_KEY", "his-mock-gateway-key")
CLIENT_ID = os.environ.get("HIS_MOCK_CLIENT_ID", "erp-client")
CLIENT_SECRET = os.environ.get("HIS_MOCK_CLIENT_SECRET", "erp-secret")
TOKEN_TTL = int(os.environ.get("HIS_MOCK_TOKEN_TTL", "600"))
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="HIS Inventory Mock", docs_url=None, redoc_url=None)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()


def _lang(request: Request) -> str:
    return lang_of(request.headers.get("accept-language"))


def _unauthorized() -> JSONResponse:
    return JSONResponse({"error": "invalid_token", "error_description": "Token is missing, invalid or expired"}, status_code=401)


def _check_api_key(request: Request) -> JSONResponse | None:
    if request.headers.get("x-api-key") != API_KEY:
        return _unauthorized()
    return None


def _check_bearer(request: Request) -> JSONResponse | None:
    denied = _check_api_key(request)
    if denied:
        return denied
    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        return _unauthorized()
    token = auth[7:].strip()
    row = db.CONN.execute("SELECT expires_at FROM tokens WHERE token = ?", (token,)).fetchone()
    if not row or row["expires_at"] < time.time():
        return _unauthorized()
    return None


def _fault_response(lang: str):
    mode = db.get_setting("fault_mode", "none")
    delay = float(db.get_setting("fault_delay_sec", "0") or 0)
    if delay > 0:
        time.sleep(min(delay, 35))
    if mode == "503":
        return JSONResponse({"error": "service_unavailable"}, status_code=503)
    if mode == "1999":
        return JSONResponse(envelope(1999, {"status": "FAILED", "error_code": "INV-ERR-011", "message": "Temporary system error"}, lang))
    return None


async def _read_json(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception as exc:  # noqa: BLE001
        raise ApiError("INV-ERR-009", "Invalid JSON body") from exc
    if not isinstance(body, dict):
        raise ApiError("INV-ERR-009", "JSON body must be an object")
    return body


def _handle(request: Request, path: str, runner):
    lang = _lang(request)
    denied = _check_bearer(request)
    if denied:
        db.log_request("ERP→HIS", request.method, path, 401, None, "unauthorized")
        return denied
    fault = _fault_response(lang)
    if fault is not None:
        db.log_request("ERP→HIS", request.method, path, fault.status_code, 1999 if fault.status_code == 200 else None, "fault injection")
        return fault
    try:
        data = runner()
        db.log_request("ERP→HIS", request.method, path, 200, 1000, "ok")
        return JSONResponse(ok(data, lang))
    except ApiError as err:
        db.log_request("ERP→HIS", request.method, path, 200, err.status_code, err.error_code)
        return JSONResponse(fail(err, lang))
    except Exception as err:  # noqa: BLE001
        db.log_request("ERP→HIS", request.method, path, 200, 1999, str(err))
        return JSONResponse(envelope(1999, {"status": "FAILED", "error_code": "INV-ERR-011", "message": "Internal error"}, lang))


@app.get("/")
def console():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"ok": True, "service": "his-inventory-mock"}


@app.post("/v2/integration/auth/oauth/token")
async def token(request: Request):
    lang = _lang(request)
    if request.headers.get("x-api-key") != API_KEY:
        db.log_request("ERP→HIS", "POST", "/oauth/token", 401, None, "invalid x-api-key")
        return _unauthorized()
    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("basic "):
        db.log_request("ERP→HIS", "POST", "/oauth/token", 200, 2001, "invalid_client")
        return JSONResponse(envelope(2001, {"error": "invalid_client", "error_description": "Missing or invalid Authorization header"}, lang))
    try:
        decoded = base64.b64decode(auth[6:].strip()).decode("utf-8")
        client_id, client_secret = decoded.split(":", 1)
    except Exception:  # noqa: BLE001
        return JSONResponse(envelope(2001, {"error": "invalid_client", "error_description": "Missing or invalid Authorization header"}, lang))
    if client_id != CLIENT_ID or client_secret != CLIENT_SECRET:
        db.log_request("ERP→HIS", "POST", "/oauth/token", 200, 2001, "invalid_client")
        return JSONResponse(envelope(2001, {"error": "invalid_client", "error_description": "Invalid client credentials"}, lang))
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    if not isinstance(body, dict) or body.get("grant_type") != "client_credentials":
        db.log_request("ERP→HIS", "POST", "/oauth/token", 200, 2007, "unsupported_grant_type")
        return JSONResponse(envelope(2007, {"error": "unsupported_grant_type", "error_description": "grant_type must be client_credentials"}, lang))
    access = secrets.token_urlsafe(32)
    with db._LOCK:
        db.CONN.execute("INSERT INTO tokens(token, expires_at) VALUES (?, ?)", (access, time.time() + TOKEN_TTL))
        db.CONN.commit()
    db.log_request("ERP→HIS", "POST", "/oauth/token", 200, 1000, "token issued")
    return JSONResponse(ok({"access_token": access, "token_type": "Bearer", "expires_in": TOKEN_TTL}, lang))


@app.put("/v2/integration/erp/item-master/{item_code}")
async def item_master(item_code: str, request: Request):
    body = None

    def run():
        nonlocal body
        return service.upsert_item(item_code, body)

    denied = _check_bearer(request)
    if denied:
        return denied
    try:
        body = await _read_json(request)
    except ApiError as err:
        return JSONResponse(fail(err, _lang(request)))
    return _handle(request, f"/item-master/{item_code}", run)


@app.put("/v2/integration/erp/store-master/{store_code}")
async def store_master(store_code: str, request: Request):
    denied = _check_bearer(request)
    if denied:
        return denied
    try:
        body = await _read_json(request)
    except ApiError as err:
        return JSONResponse(fail(err, _lang(request)))
    return _handle(request, f"/store-master/{store_code}", lambda: service.upsert_store(store_code, body))


@app.post("/v2/integration/erp/transfer-info")
async def transfer_info(request: Request):
    denied = _check_bearer(request)
    if denied:
        return denied
    try:
        body = await _read_json(request)
    except ApiError as err:
        return JSONResponse(fail(err, _lang(request)))
    return _handle(request, "/transfer-info", lambda: service.post_transfer(body))


@app.post("/v2/integration/erp/exchange-info")
async def exchange_info(request: Request):
    denied = _check_bearer(request)
    if denied:
        return denied
    try:
        body = await _read_json(request)
    except ApiError as err:
        return JSONResponse(fail(err, _lang(request)))
    return _handle(request, "/exchange-info", lambda: service.post_exchange(body))


@app.post("/v2/integration/erp/goods-receipt-info")
async def goods_receipt(request: Request):
    denied = _check_bearer(request)
    if denied:
        return denied
    try:
        body = await _read_json(request)
    except ApiError as err:
        return JSONResponse(fail(err, _lang(request)))
    return _handle(request, "/goods-receipt-info", lambda: service.post_goods_receipt(body))


@app.get("/v2/integration/erp/stock-balance-info")
def stock_balance(request: Request):
    params = dict(request.query_params)
    return _handle(request, "/stock-balance-info", lambda: service.stock_balance(params))


@app.get("/v2/integration/erp/transaction-info/{transaction_id}")
def transaction_info(transaction_id: str, request: Request):
    return _handle(request, f"/transaction-info/{transaction_id}", lambda: service.transaction_status(transaction_id))


@app.get("/admin/api/state")
def admin_state():
    return service.snapshot()


@app.post("/admin/api/reset")
def admin_reset():
    db.reset_all()
    return {"ok": True}


@app.post("/admin/api/fault")
async def admin_fault(request: Request):
    body = await request.json()
    db.set_setting("fault_mode", str(body.get("fault_mode") or "none"))
    db.set_setting("fault_delay_sec", str(body.get("fault_delay_sec") or 0))
    if "erp_base_url" in body:
        db.set_setting("erp_base_url", str(body.get("erp_base_url") or ""))
    if "erp_token_url" in body:
        db.set_setting("erp_token_url", str(body.get("erp_token_url") or ""))
    if "erp_client_id" in body:
        db.set_setting("erp_client_id", str(body.get("erp_client_id") or ""))
    if str(body.get("erp_client_secret") or "").strip():
        db.set_setting("erp_client_secret", str(body.get("erp_client_secret")).strip())
        outbound.clear_erp_token()
    return {
        "ok": True,
        "fault_mode": db.get_setting("fault_mode"),
        "erp_base_url": db.get_setting("erp_base_url"),
        "erp_token_url": outbound.erp_token_url(),
        "erp_client_id": db.get_setting("erp_client_id"),
    }


@app.post("/admin/api/erp-token")
def admin_erp_token():
    try:
        token = outbound.request_erp_token(force=True)
        return {
            "ok": True,
            "expires_in": token["expires_in"],
            "token_type": token["token_type"],
        }
    except ApiError as err:
        return JSONResponse({"ok": False, "error_code": err.error_code, "error": err.message}, status_code=400)


@app.post("/admin/api/erp-auth-test")
async def admin_erp_auth_test(request: Request):
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    if not isinstance(body, dict):
        body = {}
    case = str(body.get("case") or "all")
    try:
        return outbound.run_erp_auth_tests(case)
    except ApiError as err:
        return JSONResponse({"ok": False, "error_code": err.error_code, "error": err.message}, status_code=400)
    except Exception as err:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": str(err)}, status_code=500)


@app.post("/admin/api/outbound/{kind}")
async def admin_outbound(kind: str, request: Request):
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    if not isinstance(body, dict):
        body = {}
    actions = {
        "request": outbound.send_request,
        "sub-transfer": outbound.send_sub_transfer,
        "exchange": outbound.send_exchange,
        "disposal": outbound.send_disposal,
        "patient-issue": outbound.send_patient_issue,
    }
    action = actions.get(kind)
    if not action:
        return JSONResponse({"ok": False, "error": "unknown outbound kind"}, status_code=400)
    try:
        return {"ok": True, **action(body)}
    except ApiError as err:
        return JSONResponse({"ok": False, "error_code": err.error_code, "error": err.message}, status_code=400)
    except Exception as err:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": str(err)}, status_code=500)
