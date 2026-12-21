"""HIS inventory behaviour for ERP → HIS calls."""
from __future__ import annotations

import json
from datetime import datetime

from . import db
from .protocol import (
    ApiError,
    optional_str,
    parse_date,
    parse_datetime,
    payload_hash,
    raise_if,
    require_bool,
    require_number,
    require_str,
)

STORE_TYPES = {"Main", "Sub", "Exchange", "Disposal"}
CATEGORIES = {"MEDICINE", "SUPPLY"}
ITEM_TYPES = {"MEDICINE", "SUPPLY"}
TRANSFER_TYPES = {"TRANSFERRED", "RECEIVED", "REJECTED"}
EXCHANGE_TYPES = {"RECEIVED", "REJECTED"}


def _json_list(key: str) -> list:
    raw = db.get_setting(key, "[]")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return []


def get_item(code: str) -> dict | None:
    row = db.CONN.execute("SELECT payload FROM items WHERE item_code = ?", (code,)).fetchone()
    return json.loads(row["payload"]) if row else None


def get_store(code: str) -> dict | None:
    row = db.CONN.execute("SELECT payload FROM stores WHERE store_code = ?", (code,)).fetchone()
    return json.loads(row["payload"]) if row else None


def list_items() -> list:
    rows = db.CONN.execute("SELECT payload FROM items ORDER BY item_code").fetchall()
    return [json.loads(r["payload"]) for r in rows]


def list_stores() -> list:
    rows = db.CONN.execute("SELECT payload FROM stores ORDER BY store_code").fetchall()
    return [json.loads(r["payload"]) for r in rows]


def _require_item(code: str, line_no=None) -> dict:
    item = get_item(code)
    if not item or not item.get("active", True):
        err = {"error_code": "INV-ERR-001", "message": f"Unknown item {code}"}
        if line_no is not None:
            err["line_no"] = line_no
        raise ApiError("INV-ERR-001", f"Unknown item {code}", [err])
    return item


def _require_store(code: str) -> dict:
    store = get_store(code)
    if not store or not store.get("active", True):
        raise ApiError("INV-ERR-002", f"Unknown store {code}", [{"error_code": "INV-ERR-002", "message": f"Unknown store {code}"}])
    return store


def _require_employee(code: str | None, field: str) -> None:
    if not code:
        return
    if code not in _json_list("employees"):
        raise ApiError(
            "INV-ERR-014",
            f"Unknown employee {code}",
            [{"field": field, "error_code": "INV-ERR-014", "message": f"Unknown employee {code}"}],
        )


def upsert_item(item_code: str, body: dict) -> dict:
    errors = []
    code = require_str(body, "item_code", 50, errors)
    require_str(body, "item_name", 255, errors)
    optional_str(body, "item_name_th", 255, errors)
    item_type = require_str(body, "item_type", 30, errors)
    require_str(body, "item_category", 50, errors)
    optional_str(body, "generic_name", 255, errors)
    optional_str(body, "barcode", 50, errors)
    require_str(body, "base_uom", 20, errors)
    purchase_uom = optional_str(body, "purchase_uom", 20, errors)
    if purchase_uom:
        require_number(body, "conversion_factor", errors, allow_zero=False)
    if "standard_cost" in body and body.get("standard_cost") is not None:
        require_number(body, "standard_cost", errors)
    batch_controlled = require_bool(body, "batch_controlled", errors)
    require_bool(body, "expiry_controlled", errors)
    specific = require_str(body, "specific_stock", 20, errors)
    require_bool(body, "active", errors)
    parse_datetime(body.get("updated_at"), "updated_at", errors)
    if item_type and item_type not in ITEM_TYPES:
        errors.append({"field": "item_type", "error_code": "INV-ERR-009", "message": "item_type must be MEDICINE or SUPPLY"})
    if "tmt_code" in body and body.get("tmt_code") is not None and not isinstance(body.get("tmt_code"), int):
        errors.append({"field": "tmt_code", "error_code": "INV-ERR-009", "message": "tmt_code must be an integer"})
    raise_if(errors)
    if code != item_code:
        raise ApiError("INV-ERR-009", "itemCode in path must match item_code")
    if specific not in _json_list("specific_stock"):
        raise ApiError("INV-ERR-009", f"Unknown specific_stock {specific}")
    existed = get_item(item_code) is not None
    stored = dict(body)
    stored["batch_controlled"] = bool(batch_controlled)
    with db._LOCK:
        db._put_item(stored)
        db.CONN.commit()
    return {"item_code": item_code, "action": "UPDATED" if existed else "CREATED"}


def upsert_store(store_code: str, body: dict) -> dict:
    errors = []
    code = require_str(body, "store_code", 50, errors)
    require_str(body, "store_name", 255, errors)
    store_type = require_str(body, "store_type", 30, errors)
    category = require_str(body, "stock_category", 50, errors)
    department = optional_str(body, "department_code", 50, errors)
    station = optional_str(body, "station_code", 50, errors)
    optional_str(body, "cost_center_code", 50, errors)
    require_str(body, "hospital_code", 50, errors)
    require_bool(body, "active", errors)
    parse_datetime(body.get("updated_at"), "updated_at", errors)
    if store_type and store_type not in STORE_TYPES:
        errors.append({"field": "store_type", "error_code": "INV-ERR-009", "message": "invalid store_type"})
    if category and category not in CATEGORIES:
        errors.append({"field": "stock_category", "error_code": "INV-ERR-009", "message": "invalid stock_category"})
    raise_if(errors)
    if code != store_code:
        raise ApiError("INV-ERR-009", "storeCode in path must match store_code")
    if department and department not in _json_list("departments"):
        raise ApiError("INV-ERR-014", f"Unknown department {department}")
    if station and station not in _json_list("stations"):
        raise ApiError("INV-ERR-014", f"Unknown station {station}")
    existed = get_store(store_code) is not None
    with db._LOCK:
        db._put_store(dict(body))
        db.CONN.commit()
    return {"store_code": store_code, "action": "UPDATED" if existed else "CREATED"}


def _stock_row(store, item, batch):
    return db.CONN.execute(
        "SELECT * FROM stock WHERE store_code = ? AND item_code = ? AND batch_no = ?",
        (store, item, batch),
    ).fetchone()


def _adjust_stock(store_code, item_code, batch_no, expiry, delta, reason, ref, occurred_at) -> None:
    row = _stock_row(store_code, item_code, batch_no)
    current = float(row["on_hand_qty"]) if row else 0.0
    new_qty = round(current + delta, 4)
    if new_qty < -0.0001:
        raise ApiError(
            "INV-ERR-003",
            "Insufficient stock balance",
            [{"error_code": "INV-ERR-003", "message": f"available {current}, requested {abs(delta)}"}],
        )
    if row:
        db.CONN.execute(
            "UPDATE stock SET on_hand_qty = ?, expiry_date = COALESCE(?, expiry_date) "
            "WHERE store_code = ? AND item_code = ? AND batch_no = ?",
            (new_qty, expiry, store_code, item_code, batch_no),
        )
    else:
        db.CONN.execute(
            "INSERT INTO stock(store_code, item_code, batch_no, expiry_date, on_hand_qty, reserved_qty) "
            "VALUES (?, ?, ?, ?, ?, 0)",
            (store_code, item_code, batch_no, expiry, new_qty),
        )
    db.CONN.execute(
        "INSERT INTO stock_ledger(occurred_at, store_code, item_code, batch_no, expiry_date, qty_delta, reason, ref) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (occurred_at, store_code, item_code, batch_no, expiry, delta, reason, ref),
    )


def _check_line_master(item: dict, line: dict, line_no: int, qty_field: str, require_batch: bool) -> float:
    errors = []
    if line.get("item_code") != item["item_code"]:
        pass
    uom = line.get("uom")
    if uom != item.get("base_uom"):
        raise ApiError(
            "INV-ERR-004",
            "Invalid unit",
            [{"line_no": line_no, "error_code": "INV-ERR-004", "message": f"uom must be {item.get('base_uom')}"}],
        )
    qty = require_number(line, qty_field, errors, allow_zero=False)
    batch_no = line.get("batch_no")
    expiry = line.get("expiry_date")
    if require_batch and item.get("batch_controlled") and not batch_no:
        errors.append({"line_no": line_no, "field": "batch_no", "error_code": "INV-ERR-009", "message": "batch_no is required"})
    if require_batch and item.get("expiry_controlled") and not expiry:
        errors.append({"line_no": line_no, "field": "expiry_date", "error_code": "INV-ERR-009", "message": "expiry_date is required"})
    if expiry:
        parse_date(expiry, "expiry_date", errors)
    raise_if(errors)
    if expiry:
        exp = datetime.strptime(expiry, "%Y-%m-%d").date()
        if exp < db.now_bkk().date():
            raise ApiError(
                "INV-ERR-006",
                "Item expired",
                [{"line_no": line_no, "error_code": "INV-ERR-006", "message": f"batch {batch_no} expired on {expiry}"}],
            )
    return qty or 0.0


def _existing_txn(transaction_id: str, body: dict):
    row = db.CONN.execute(
        "SELECT * FROM transactions WHERE transaction_id = ?", (transaction_id,)
    ).fetchone()
    if not row:
        return None
    if row["payload_hash"] != payload_hash(body):
        raise ApiError(
            "INV-ERR-007",
            "transaction_id already used with a different payload",
            transaction_id=transaction_id,
        )
    return json.loads(row["response_json"])


def _save_txn(transaction_id, interface, document_no, body, response, status, reference_no, error_code, message, errors):
    now = db.iso_now()
    db.CONN.execute(
        "INSERT INTO transactions(transaction_id, interface, document_no, payload_hash, status, reference_no, "
        "error_code, message, errors, response_json, received_at, processed_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            transaction_id,
            interface,
            document_no,
            payload_hash(body),
            status,
            reference_no,
            error_code,
            message,
            json.dumps(errors or [], ensure_ascii=False),
            json.dumps(response, ensure_ascii=False),
            now,
            now,
        ),
    )


def _next_ref(prefix: str) -> str:
    row = db.CONN.execute("SELECT COUNT(*) AS n FROM transactions").fetchone()
    return f"{prefix}-{(row['n'] or 0) + 1:06d}"


def post_transfer(body: dict) -> dict:
    errors = []
    txn = require_str(body, "transaction_id", 50, errors)
    typ = require_str(body, "type", 30, errors)
    transfer_no = require_str(body, "transfer_no", 50, errors)
    parse_datetime(body.get("transfer_date"), "transfer_date", errors)
    source = require_str(body, "source_store_code", 50, errors)
    dest = require_str(body, "destination_store_code", 50, errors)
    requested_by = require_str(body, "requested_by", 50, errors)
    approved_by = optional_str(body, "approved_by", 50, errors)
    items = body.get("items")
    if not isinstance(items, list) or not items:
        errors.append({"field": "items", "error_code": "INV-ERR-009", "message": "items must contain at least 1 line"})
    if typ and typ not in TRANSFER_TYPES:
        errors.append({"field": "type", "error_code": "INV-ERR-009", "message": "invalid type"})
    if typ == "TRANSFERRED" and not approved_by:
        errors.append({"field": "approved_by", "error_code": "INV-ERR-009", "message": "approved_by is required when type is TRANSFERRED"})
    raise_if(errors, txn)
    replay = _existing_txn(txn, body)
    if replay is not None:
        return replay

    src = _require_store(source)
    dst = _require_store(dest)
    _require_employee(requested_by, "requested_by")
    _require_employee(approved_by, "approved_by")

    line_errors = []
    prepared = []
    for line in items:
        line_no = line.get("line_no")
        try:
            if not isinstance(line_no, int):
                raise ApiError("INV-ERR-009", "line_no is required", [{"field": "line_no", "error_code": "INV-ERR-009", "message": "line_no is required"}])
            item = _require_item(line.get("item_code"), line_no)
            qty_errors = []
            require_number(line, "requested_qty", qty_errors, allow_zero=False)
            raise_if(qty_errors)
            qty_field = {"TRANSFERRED": "transferred_qty", "RECEIVED": "received_qty"}.get(typ)
            if qty_field and line.get(qty_field) is None:
                raise ApiError("INV-ERR-009", f"{qty_field} is required", [{"line_no": line_no, "error_code": "INV-ERR-009", "message": f"{qty_field} is required"}])
            qty = _check_line_master(item, line, line_no, qty_field or "requested_qty", require_batch=(typ != "REJECTED"))
            prepared.append((item, line, qty))
        except ApiError as err:
            if err.errors:
                line_errors.extend(err.errors)
            else:
                line_errors.append({"line_no": line_no, "error_code": err.error_code, "message": err.message})
            last_code = err.error_code
    if line_errors:
        raise ApiError(line_errors[0]["error_code"], "Transfer validation failed", line_errors, txn)

    occurred = db.iso_now()
    reference = _next_ref("HIS-TRF")
    with db._LOCK:
        if typ == "TRANSFERRED":
            for item, line, qty in prepared:
                batch = line.get("batch_no") or "-"
                expiry = line.get("expiry_date")
                if src["store_type"] == "Sub":
                    _adjust_stock(source, item["item_code"], batch, expiry, -qty, "TRANSFER_OUT", transfer_no, occurred)
                if dst["store_type"] == "Sub":
                    _adjust_stock(dest, item["item_code"], batch, expiry, qty, "TRANSFER_IN", transfer_no, occurred)
        response = {
            "transaction_id": txn,
            "reference_no": reference,
            "status": "POSTED",
            "message": "Transaction posted successfully",
        }
        _save_txn(txn, "TRANSFER", transfer_no, body, response, "POSTED", reference, None, response["message"], [])
        db.CONN.commit()
    return response


def post_exchange(body: dict) -> dict:
    errors = []
    txn = require_str(body, "transaction_id", 50, errors)
    typ = require_str(body, "type", 30, errors)
    exchange_no = require_str(body, "exchange_no", 50, errors)
    parse_datetime(body.get("received_date"), "received_date", errors)
    received_by = optional_str(body, "received_by", 50, errors)
    reason = optional_str(body, "reason", 255, errors)
    if typ and typ not in EXCHANGE_TYPES:
        errors.append({"field": "type", "error_code": "INV-ERR-009", "message": "type must be RECEIVED or REJECTED"})
    if typ == "REJECTED" and not reason:
        errors.append({"field": "reason", "error_code": "INV-ERR-009", "message": "reason is required when type is REJECTED"})
    raise_if(errors, txn)
    replay = _existing_txn(txn, body)
    if replay is not None:
        return replay
    _require_employee(received_by, "received_by")
    row = db.CONN.execute("SELECT * FROM exchanges WHERE exchange_no = ?", (exchange_no,)).fetchone()
    if not row:
        raise ApiError("INV-ERR-008", f"Unknown exchange_no {exchange_no}", transaction_id=txn)
    reference = _next_ref("HIS-EXC")
    response = {
        "transaction_id": txn,
        "reference_no": reference,
        "status": "POSTED",
        "message": "Transaction posted successfully",
    }
    with db._LOCK:
        db.CONN.execute("UPDATE exchanges SET state = ? WHERE exchange_no = ?", (typ, exchange_no))
        _save_txn(txn, "EXCHANGE", exchange_no, body, response, "POSTED", reference, None, response["message"], [])
        db.CONN.commit()
    return response


def post_goods_receipt(body: dict) -> dict:
    errors = []
    txn = require_str(body, "transaction_id", 50, errors)
    typ = require_str(body, "type", 30, errors)
    gr_no = require_str(body, "goods_receipt_no", 50, errors)
    po = optional_str(body, "purchase_order_no", 50, errors)
    exchange_no = optional_str(body, "exchange_no", 50, errors)
    parse_datetime(body.get("receipt_date"), "receipt_date", errors)
    supplier = optional_str(body, "supplier_code", 50, errors)
    store_code = require_str(body, "store_code", 50, errors)
    optional_str(body, "invoice_no", 50, errors)
    items = body.get("items")
    if typ and typ != "RECEIVED":
        errors.append({"field": "type", "error_code": "INV-ERR-009", "message": "type must be RECEIVED"})
    if not po and not exchange_no:
        errors.append({"field": "purchase_order_no", "error_code": "INV-ERR-009", "message": "purchase_order_no is required when receiving against a PO"})
    if po and not supplier:
        errors.append({"field": "supplier_code", "error_code": "INV-ERR-009", "message": "supplier_code is required when receiving from a supplier"})
    if not isinstance(items, list) or not items:
        errors.append({"field": "items", "error_code": "INV-ERR-009", "message": "items must contain at least 1 line"})
    raise_if(errors, txn)
    replay = _existing_txn(txn, body)
    if replay is not None:
        return replay
    store = _require_store(store_code)
    if exchange_no:
        found = db.CONN.execute("SELECT 1 FROM exchanges WHERE exchange_no = ?", (exchange_no,)).fetchone()
        if not found:
            raise ApiError("INV-ERR-008", f"Unknown exchange_no {exchange_no}", transaction_id=txn)

    prepared = []
    line_errors = []
    for line in items:
        line_no = line.get("line_no")
        try:
            item = _require_item(line.get("item_code"), line_no)
            qty = _check_line_master(item, line, line_no, "received_qty", require_batch=True)
            prepared.append((item, line, qty))
        except ApiError as err:
            line_errors.extend(err.errors or [{"line_no": line_no, "error_code": err.error_code, "message": err.message}])
    if line_errors:
        raise ApiError(line_errors[0]["error_code"], "Goods receipt validation failed", line_errors, txn)

    occurred = db.iso_now()
    reference = _next_ref("HIS-GR")
    with db._LOCK:
        for item, line, qty in prepared:
            batch = line.get("batch_no") or "-"
            if store["store_type"] == "Main":
                db.CONN.execute(
                    "INSERT INTO main_display(store_code, item_code, batch_no, qty) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(store_code, item_code, batch_no) DO UPDATE SET qty = qty + excluded.qty",
                    (store_code, item["item_code"], batch, qty),
                )
            elif store["store_type"] == "Sub":
                _adjust_stock(store_code, item["item_code"], batch, line.get("expiry_date"), qty, "GOODS_RECEIPT", gr_no, occurred)
        response = {
            "transaction_id": txn,
            "reference_no": reference,
            "status": "POSTED",
            "message": "Transaction posted successfully",
        }
        _save_txn(txn, "GOODS_RECEIPT", gr_no, body, response, "POSTED", reference, None, response["message"], [])
        db.CONN.commit()
    return response


def stock_balance(params: dict) -> dict:
    errors = []
    as_of_raw = params.get("as_of")
    if as_of_raw:
        as_of = parse_datetime(as_of_raw, "as_of", errors)
        raise_if(errors)
        if as_of > db.now_bkk():
            raise ApiError("INV-ERR-009", "as_of must not be in the future")
        as_of_text = as_of.astimezone(db.BANGKOK).replace(microsecond=0).isoformat()
    else:
        as_of = db.now_bkk()
        as_of_text = as_of.replace(microsecond=0).isoformat()

    try:
        page = int(params.get("page") or 1)
        page_size = int(params.get("page_size") or 100)
    except ValueError as exc:
        raise ApiError("INV-ERR-009", "page and page_size must be integers") from exc
    if page < 1 or page_size < 1 or page_size > 500:
        raise ApiError("INV-ERR-009", "page must be >= 1 and page_size must be between 1 and 500")

    store_code = params.get("store_code") or None
    item_code = params.get("item_code") or None
    batch_no = params.get("batch_no") or None
    if store_code:
        store = _require_store(store_code)
        if store["store_type"] in ("Main", "Disposal"):
            rows = []
        else:
            rows = _balance_rows(as_of_text, store_code, item_code, batch_no)
    else:
        rows = _balance_rows(as_of_text, None, item_code, batch_no)

    total = len(rows)
    start = (page - 1) * page_size
    page_rows = rows[start : start + page_size]
    total_pages = (total + page_size - 1) // page_size if total else 0
    return {
        "as_of": as_of_text,
        "items": page_rows,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
        },
    }


def _balance_rows(as_of_text, store_code, item_code, batch_no) -> list:
    sql = (
        "SELECT l.store_code, l.item_code, l.batch_no, SUM(l.qty_delta) AS qty "
        "FROM stock_ledger l JOIN stores s ON s.store_code = l.store_code "
        "WHERE l.occurred_at <= ? AND json_extract(s.payload, '$.store_type') = 'Sub' "
        "AND json_extract(s.payload, '$.active') = 1"
    )
    args = [as_of_text]
    if store_code:
        sql += " AND l.store_code = ?"
        args.append(store_code)
    if item_code:
        sql += " AND l.item_code = ?"
        args.append(item_code)
    if batch_no:
        sql += " AND l.batch_no = ?"
        args.append(batch_no)
    sql += " GROUP BY l.store_code, l.item_code, l.batch_no HAVING SUM(l.qty_delta) <> 0 ORDER BY l.store_code, l.item_code, l.batch_no"
    out = []
    for row in db.CONN.execute(sql, args).fetchall():
        item = get_item(row["item_code"]) or {}
        stock = _stock_row(row["store_code"], row["item_code"], row["batch_no"])
        reserved = float(stock["reserved_qty"]) if stock else 0.0
        on_hand = round(float(row["qty"]), 4)
        # Reservation is current-state only; historical as_of still reports current reserved qty.
        available = round(max(on_hand - reserved, 0), 4)
        out.append(
            {
                "store_code": row["store_code"],
                "item_code": row["item_code"],
                "batch_no": None if row["batch_no"] == "-" else row["batch_no"],
                "base_uom": item.get("base_uom"),
                "on_hand_qty": on_hand,
                "available_qty": available,
            }
        )
    return out


def transaction_status(transaction_id: str) -> dict:
    row = db.CONN.execute(
        "SELECT * FROM transactions WHERE transaction_id = ?", (transaction_id,)
    ).fetchone()
    if not row:
        raise ApiError("INV-ERR-015", f"transaction_id {transaction_id} not found", transaction_id=transaction_id)
    data = {
        "transaction_id": row["transaction_id"],
        "interface": row["interface"],
        "document_no": row["document_no"],
        "status": row["status"],
        "message": row["message"],
        "received_at": row["received_at"],
        "processed_at": row["processed_at"],
    }
    if row["status"] == "POSTED":
        data["reference_no"] = row["reference_no"]
    if row["status"] == "FAILED":
        data["error_code"] = row["error_code"]
        data["errors"] = json.loads(row["errors"] or "[]")
    return data


def snapshot() -> dict:
    stock = [
        dict(r)
        for r in db.CONN.execute(
            "SELECT store_code, item_code, batch_no, expiry_date, on_hand_qty, reserved_qty FROM stock ORDER BY store_code, item_code, batch_no"
        ).fetchall()
    ]
    main = [dict(r) for r in db.CONN.execute("SELECT * FROM main_display ORDER BY store_code, item_code").fetchall()]
    txns = [
        dict(r)
        for r in db.CONN.execute(
            "SELECT transaction_id, interface, document_no, status, reference_no, received_at FROM transactions ORDER BY received_at DESC LIMIT 50"
        ).fetchall()
    ]
    logs = [
        dict(r)
        for r in db.CONN.execute(
            "SELECT at, direction, method, path, http_status, status_code, summary FROM request_log ORDER BY id DESC LIMIT 40"
        ).fetchall()
    ]
    outbound = [
        dict(r)
        for r in db.CONN.execute(
            "SELECT at, interface, transaction_id, target_url, state, response_text FROM outbound_log ORDER BY id DESC LIMIT 30"
        ).fetchall()
    ]
    exchanges = [dict(r) for r in db.CONN.execute("SELECT exchange_no, state, created_at FROM exchanges ORDER BY created_at DESC").fetchall()]
    return {
        "items": list_items(),
        "stores": list_stores(),
        "stock": stock,
        "main_display": main,
        "transactions": txns,
        "logs": logs,
        "outbound": outbound,
        "exchanges": exchanges,
        "fault_mode": db.get_setting("fault_mode", "none"),
        "fault_delay_sec": db.get_setting("fault_delay_sec", "0"),
        "erp_base_url": db.get_setting("erp_base_url", ""),
        "erp_token_url": db.get_setting("erp_token_url", ""),
        "erp_client_id": db.get_setting("erp_client_id", ""),
        "erp_oauth_configured": bool(
            (db.get_setting("erp_client_id") or "").strip()
            and (db.get_setting("erp_client_secret") or "").strip()
        ),
    }
