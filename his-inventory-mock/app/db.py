"""SQLite persistence and seed data for the HIS inventory mock."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

BANGKOK = timezone(timedelta(hours=7))
DB_PATH = os.environ.get("HIS_MOCK_DB", "/data/his-mock.sqlite3")
_LOCK = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    item_code TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stores (
    store_code TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stock (
    store_code TEXT NOT NULL,
    item_code TEXT NOT NULL,
    batch_no TEXT NOT NULL,
    expiry_date TEXT,
    on_hand_qty REAL NOT NULL,
    reserved_qty REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (store_code, item_code, batch_no)
);
CREATE TABLE IF NOT EXISTS stock_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at TEXT NOT NULL,
    store_code TEXT NOT NULL,
    item_code TEXT NOT NULL,
    batch_no TEXT NOT NULL,
    expiry_date TEXT,
    qty_delta REAL NOT NULL,
    reason TEXT NOT NULL,
    ref TEXT
);
CREATE TABLE IF NOT EXISTS main_display (
    store_code TEXT NOT NULL,
    item_code TEXT NOT NULL,
    batch_no TEXT NOT NULL,
    qty REAL NOT NULL,
    PRIMARY KEY (store_code, item_code, batch_no)
);
CREATE TABLE IF NOT EXISTS transactions (
    transaction_id TEXT PRIMARY KEY,
    interface TEXT NOT NULL,
    document_no TEXT,
    payload_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    reference_no TEXT,
    error_code TEXT,
    message TEXT,
    errors TEXT,
    response_json TEXT NOT NULL,
    received_at TEXT NOT NULL,
    processed_at TEXT
);
CREATE TABLE IF NOT EXISTS exchanges (
    exchange_no TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    state TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS request_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    direction TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    http_status INTEGER,
    status_code INTEGER,
    summary TEXT
);
CREATE TABLE IF NOT EXISTS outbound_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    interface TEXT NOT NULL,
    transaction_id TEXT,
    target_url TEXT,
    request_json TEXT NOT NULL,
    response_text TEXT,
    state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tokens (
    token TEXT PRIMARY KEY,
    expires_at REAL NOT NULL
);
"""

SEED_DEPARTMENTS = ["PHA", "OPD", "IPD", "ER"]
SEED_STATIONS = ["OPD-PHARM", "IPD-WARD1", "ER-STORE"]
SEED_EMPLOYEES = ["EMP0001", "EMP0002", "EMP0003", "EMP0004"]
SEED_SPECIFIC_STOCK = ["PHARM", "SUPPLY"]


def now_bkk() -> datetime:
    return datetime.now(BANGKOK)


def iso_now() -> str:
    return now_bkk().replace(microsecond=0).isoformat()


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


CONN = connect()


def init_db() -> None:
    with _LOCK:
        CONN.executescript(SCHEMA)
        CONN.commit()
    if not get_setting("seeded"):
        seed()


def get_setting(key: str, default: str = "") -> str:
    row = CONN.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with _LOCK:
        CONN.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        CONN.commit()


def log_request(direction, method, path, http_status, status_code, summary) -> None:
    with _LOCK:
        CONN.execute(
            "INSERT INTO request_log(at, direction, method, path, http_status, status_code, summary) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (iso_now(), direction, method, path, http_status, status_code, summary),
        )
        CONN.commit()


def reset_all() -> None:
    with _LOCK:
        for table in (
            "items",
            "stores",
            "stock",
            "stock_ledger",
            "main_display",
            "transactions",
            "exchanges",
            "request_log",
            "outbound_log",
            "tokens",
        ):
            CONN.execute(f"DELETE FROM {table}")
        CONN.execute("DELETE FROM settings WHERE key = 'seeded'")
        CONN.commit()
    seed()


def _put_item(payload: dict) -> None:
    CONN.execute(
        "INSERT INTO items(item_code, payload, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(item_code) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at",
        (payload["item_code"], json.dumps(payload, ensure_ascii=False), payload.get("updated_at") or iso_now()),
    )


def _put_store(payload: dict) -> None:
    CONN.execute(
        "INSERT INTO stores(store_code, payload, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(store_code) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at",
        (payload["store_code"], json.dumps(payload, ensure_ascii=False), payload.get("updated_at") or iso_now()),
    )


def seed() -> None:
    stamp = "2026-12-01T09:00:00+07:00"
    items = [
        {
            "item_code": "DRG00001",
            "item_name": "Paracetamol 500 mg",
            "item_name_th": "พาราเซตามอล 500 มก.",
            "item_type": "MEDICINE",
            "item_category": "MEDICINE",
            "generic_name": "Paracetamol",
            "barcode": "8850000000011",
            "base_uom": "TAB",
            "purchase_uom": "BOX",
            "conversion_factor": 100,
            "standard_cost": 0.5,
            "tmt_code": 123456,
            "batch_controlled": True,
            "expiry_controlled": True,
            "specific_stock": "PHARM",
            "active": True,
            "updated_at": stamp,
        },
        {
            "item_code": "SUP00001",
            "item_name": "Syringe 5 ml",
            "item_name_th": "กระบอกฉีดยา 5 มล.",
            "item_type": "SUPPLY",
            "item_category": "SUPPLY",
            "base_uom": "PC",
            "batch_controlled": True,
            "expiry_controlled": False,
            "specific_stock": "SUPPLY",
            "active": True,
            "updated_at": stamp,
        },
    ]
    stores = [
        {
            "store_code": "MAIN01",
            "store_name": "คลังยาหลัก",
            "store_type": "Main",
            "stock_category": "MEDICINE",
            "hospital_code": "HOSP001",
            "active": True,
            "updated_at": stamp,
        },
        {
            "store_code": "PHARM01",
            "store_name": "ห้องยาผู้ป่วยนอก",
            "store_type": "Sub",
            "stock_category": "MEDICINE",
            "department_code": "PHA",
            "station_code": "OPD-PHARM",
            "cost_center_code": "CC1001",
            "hospital_code": "HOSP001",
            "active": True,
            "updated_at": stamp,
        },
        {
            "store_code": "WARD01",
            "store_name": "คลังยาหอผู้ป่วย 1",
            "store_type": "Sub",
            "stock_category": "MEDICINE",
            "department_code": "IPD",
            "station_code": "IPD-WARD1",
            "hospital_code": "HOSP001",
            "active": True,
            "updated_at": stamp,
        },
        {
            "store_code": "EXCH01",
            "store_name": "คลังพักแลกเปลี่ยน",
            "store_type": "Exchange",
            "stock_category": "MEDICINE",
            "hospital_code": "HOSP001",
            "active": True,
            "updated_at": stamp,
        },
        {
            "store_code": "DISP01",
            "store_name": "คลังทำลาย",
            "store_type": "Disposal",
            "stock_category": "MEDICINE",
            "hospital_code": "HOSP001",
            "active": True,
            "updated_at": stamp,
        },
    ]
    with _LOCK:
        for item in items:
            _put_item(item)
        for store in stores:
            _put_store(store)
        CONN.execute("DELETE FROM stock")
        CONN.execute("DELETE FROM stock_ledger")
        opening = "2026-12-01T09:00:00+07:00"
        rows = [
            ("PHARM01", "DRG00001", "BATCH001", "2028-06-30", 250, 10),
            ("PHARM01", "DRG00001", "BATCH-OLD", "2026-01-31", 20, 0),
            ("WARD01", "DRG00001", "BATCH001", "2028-06-30", 40, 0),
            ("PHARM01", "SUP00001", "SLOT001", None, 80, 0),
        ]
        for store, item, batch, expiry, qty, reserved in rows:
            CONN.execute(
                "INSERT INTO stock(store_code, item_code, batch_no, expiry_date, on_hand_qty, reserved_qty) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (store, item, batch, expiry, qty, reserved),
            )
            CONN.execute(
                "INSERT INTO stock_ledger(occurred_at, store_code, item_code, batch_no, expiry_date, qty_delta, reason, ref) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (opening, store, item, batch, expiry, qty, "OPENING", "SEED"),
            )
        CONN.execute(
            "INSERT INTO main_display(store_code, item_code, batch_no, qty) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(store_code, item_code, batch_no) DO UPDATE SET qty = excluded.qty",
            ("MAIN01", "DRG00001", "BATCH002", 1000),
        )
        CONN.commit()
    set_setting("departments", json.dumps(SEED_DEPARTMENTS))
    set_setting("stations", json.dumps(SEED_STATIONS))
    set_setting("employees", json.dumps(SEED_EMPLOYEES))
    set_setting("specific_stock", json.dumps(SEED_SPECIFIC_STOCK))
    set_setting("fault_mode", "none")
    set_setting("fault_delay_sec", "0")
    set_setting("seeded", "1")
