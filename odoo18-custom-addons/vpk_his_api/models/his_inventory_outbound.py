# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import json
import logging
from urllib.parse import quote

from odoo import api, fields, models
from odoo.exceptions import UserError

from .his_inventory_common import (
    DATA_ERROR_STATUS_CODES,
    RETRYABLE_HIS_HTTP,
    InventoryError,
    clean_str,
    dump_json,
    load_json,
    payload_hash,
    to_his_date,
    to_his_datetime,
)

_logger = logging.getLogger(__name__)

MAX_RETRY = 3


class HisInventoryOutbound(models.AbstractModel):
    _name = "vpk.his.inventory.outbound"
    _description = "HIS Inventory Outbound Service"

    @api.model
    def send_item_master(self, template):
        template.ensure_one()
        products = template.product_variant_ids.filtered("default_code")
        if not products:
            self._fail_item(template, "สินค้าเชื่อม HIS ต้องมีรหัส default_code")
            return False
        ok = True
        for product in products:
            if not self._send_item_product(template, product):
                ok = False
        return ok

    @api.model
    def send_store_master(self, store_map):
        store_map.ensure_one()
        analytic = store_map.analytic_account_id
        hospital = clean_str(analytic.vpk_his_hospital_code)
        if not hospital:
            message = "บัญชีวิเคราะห์ที่ map กับคลังยังไม่มี hospital_code"
            store_map.with_context(skip_his_inventory_sync=True).write(
                {"sync_message": message}
            )
            self._record_master_fail("STORE_MASTER", store_map.his_store_code, message)
            return False
        payload = {
            "store_code": store_map.his_store_code,
            "store_name": store_map.store_name(),
            "store_type": store_map.store_type,
            "stock_category": store_map.stock_category,
            "hospital_code": hospital,
            "active": bool(store_map.active),
            "updated_at": to_his_datetime(store_map.write_date or fields.Datetime.now()),
        }
        if analytic.vpk_his_department_code:
            payload["department_code"] = analytic.vpk_his_department_code
        if analytic.vpk_his_station_code:
            payload["station_code"] = analytic.vpk_his_station_code
        if analytic.code:
            payload["cost_center_code"] = analytic.code
        path = "/store-master/%s" % quote(store_map.his_store_code, safe="")
        txn = self._upsert_master_txn("STORE_MASTER", store_map.his_store_code, payload)
        if txn.his_status == "POSTED" and txn.payload_hash == payload_hash(payload):
            store_map.with_context(skip_his_inventory_sync=True).write(
                {"sync_message": False}
            )
            return True
        success = self._deliver(txn, "PUT", path, payload)
        store_map.with_context(skip_his_inventory_sync=True).write(
            {
                "sync_message": False
                if success
                else (txn.message or "ส่ง INV-002 ไม่สำเร็จ")
            }
        )
        return success

    @api.model
    def send_transfer_done(self, picking):
        picking.ensure_one()
        if picking.vpk_his_skip_outbound:
            return False
        source = self.env["vpk.his.store.map"].find_by_location(
            picking.location_id, picking.company_id
        )
        dest = self.env["vpk.his.store.map"].find_by_location(
            picking.location_dest_id, picking.company_id
        )
        if not source or not dest:
            return False
        items = self._picking_items(picking, transferred=True)
        if not items:
            return False
        requested_by, approved_by = self._employee_refs(picking)
        transaction_id = self._next_txn_id("TRF")
        payload = {
            "transaction_id": transaction_id,
            "type": "TRANSFERRED",
            "transfer_no": picking.name,
            "transfer_date": to_his_datetime(picking.date_done or fields.Datetime.now()),
            "source_store_code": source.his_store_code,
            "destination_store_code": dest.his_store_code,
            "requested_by": requested_by,
            "approved_by": approved_by,
            "items": items,
        }
        if picking.vpk_his_request_no:
            payload["request_no"] = picking.vpk_his_request_no
        txn = self.env["vpk.his.inventory.txn"].create_outbound(
            transaction_id, "TRANSFER", picking.name, payload
        )
        return self._deliver(txn, "POST", "/transfer-info", payload)

    @api.model
    def send_exchange_received(self, queue):
        queue.ensure_one()
        exchange_no = queue.document_no
        if not exchange_no:
            return False
        existing = self.env["vpk.his.inventory.txn"].sudo().search(
            [
                ("interface", "=", "EXCHANGE"),
                ("document_no", "=", exchange_no),
                ("direction", "=", "outbound"),
                ("his_status", "=", "POSTED"),
            ],
            limit=1,
        )
        if existing:
            return True
        transaction_id = self._next_txn_id("EXC")
        payload = {
            "transaction_id": transaction_id,
            "type": "RECEIVED",
            "exchange_no": exchange_no,
            "received_date": to_his_datetime(fields.Datetime.now()),
        }
        employee = (queue.employee_ref or "").split(",")[-1].strip()
        if employee:
            payload["received_by"] = employee
        txn = self.env["vpk.his.inventory.txn"].create_outbound(
            transaction_id, "EXCHANGE", exchange_no, payload
        )
        txn.queue_id = queue.id
        return self._deliver(txn, "POST", "/exchange-info", payload)

    @api.model
    def send_goods_receipt(self, picking):
        picking.ensure_one()
        store = self.env["vpk.his.store.map"].find_by_location(
            picking.location_dest_id, picking.company_id
        )
        if not store:
            return False
        items = self._picking_items(picking, received=True)
        if not items:
            return False
        transaction_id = self._next_txn_id("GR")
        payload = {
            "transaction_id": transaction_id,
            "type": "RECEIVED",
            "goods_receipt_no": picking.name,
            "receipt_date": to_his_datetime(picking.date_done or fields.Datetime.now()),
            "store_code": store.his_store_code,
            "items": items,
        }
        purchase_name = False
        if "purchase_id" in picking._fields and picking.purchase_id:
            purchase_name = picking.purchase_id.name
        if picking.vpk_his_exchange_no:
            payload["exchange_no"] = picking.vpk_his_exchange_no
        elif purchase_name:
            payload["purchase_order_no"] = purchase_name
        partner = picking.partner_id
        if partner:
            payload["supplier_code"] = partner.ref or partner.name
        elif not picking.vpk_his_exchange_no:
            payload["supplier_code"] = "UNKNOWN"
        txn = self.env["vpk.his.inventory.txn"].create_outbound(
            transaction_id, "GOODS_RECEIPT", picking.name, payload
        )
        return self._deliver(txn, "POST", "/goods-receipt-info", payload)

    @api.model
    def fetch_stock_balance(self, as_of=None, store_code=None, item_code=None, batch_no=None):
        query = {"page": 1, "page_size": 100}
        if store_code:
            query["store_code"] = store_code
        if item_code:
            query["item_code"] = item_code
        if batch_no:
            query["batch_no"] = batch_no
        if as_of:
            query["as_of"] = as_of
        items = []
        used_as_of = as_of
        page = 1
        total_pages = 1
        while page <= total_pages:
            query["page"] = page
            if used_as_of:
                query["as_of"] = used_as_of
            http_status, parsed = self._call_his("GET", "/stock-balance-info", query=query)
            data = self._his_data(http_status, parsed)
            used_as_of = data.get("as_of") or used_as_of
            items.extend(data.get("items") or [])
            pagination = data.get("pagination") or {}
            total_pages = int(pagination.get("total_pages") or 1)
            page += 1
        sub_codes = set(
            self.env["vpk.his.store.map"]
            .sudo()
            .search([("store_type", "=", "Sub"), ("active", "=", True)])
            .mapped("his_store_code")
        )
        filtered = [
            row
            for row in items
            if not sub_codes or row.get("store_code") in sub_codes
        ]
        return {"as_of": used_as_of, "items": filtered}

    @api.model
    def _cron_retry_outbound(self):
        txns = self.env["vpk.his.inventory.txn"].sudo().search(
            [
                ("direction", "=", "outbound"),
                ("his_status", "=", "RETRYING"),
                ("retry_count", "<", MAX_RETRY),
            ]
        )
        for txn in txns:
            payload = load_json(txn.last_payload_json, default={})
            method, path = self._path_for_txn(txn)
            if not path:
                continue
            self._deliver(txn, method, path, payload, retrying=True)

    def _send_item_product(self, template, product):
        try:
            payload = self._item_payload(template, product)
        except InventoryError as err:
            self._fail_item(template, err.message)
            self._record_master_fail("ITEM_MASTER", product.default_code, err.message)
            return False
        path = "/item-master/%s" % quote(product.default_code, safe="")
        txn = self._upsert_master_txn("ITEM_MASTER", product.default_code, payload)
        if txn.his_status == "POSTED" and txn.payload_hash == payload_hash(payload):
            template.with_context(skip_his_inventory_sync=True).write(
                {"vpk_his_sync_message": False}
            )
            return True
        success = self._deliver(txn, "PUT", path, payload)
        template.with_context(skip_his_inventory_sync=True).write(
            {
                "vpk_his_sync_message": False
                if success
                else (txn.message or "ส่ง INV-001 ไม่สำเร็จ")
            }
        )
        return success

    def _item_payload(self, template, product):
        if not template.vpk_his_item_kind:
            raise InventoryError("INV-ERR-009", "ต้องระบุประเภทสินค้า medical หรือ supply")
        if not product.default_code:
            raise InventoryError("INV-ERR-009", "สินค้าเชื่อม HIS ต้องมีรหัส")
        if not template.uom_id:
            raise InventoryError("INV-ERR-009", "ต้องระบุหน่วย base_uom")
        analytic = template.vpk_his_analytic_id
        specific = clean_str(analytic.vpk_his_specific_stock) if analytic else ""
        if not specific:
            raise InventoryError(
                "INV-ERR-009", "ต้องผูกบัญชีวิเคราะห์ที่มี specific_stock"
            )
        payload = {
            "item_code": product.default_code,
            "item_name": product.name or template.name,
            "item_type": "MEDICINE" if template.vpk_his_item_kind == "medical" else "SUPPLY",
            "item_category": template.categ_id.name or "",
            "base_uom": template.uom_id.name,
            "batch_controlled": template.tracking in ("lot", "serial"),
            "expiry_controlled": bool(
                getattr(template, "use_expiration_date", False)
            ),
            "specific_stock": specific,
            "active": bool(template.active and product.active),
            "updated_at": to_his_datetime(template.write_date or fields.Datetime.now()),
        }
        if getattr(template, "generic_name", False):
            payload["generic_name"] = template.generic_name
        tmt = clean_str(getattr(template, "tmt_tpu", "") or "")
        if tmt.isdigit():
            payload["tmt_code"] = int(tmt)
        if product.barcode:
            payload["barcode"] = product.barcode
        if template.standard_price:
            payload["standard_cost"] = template.standard_price
        purchase_uom = template.uom_po_id
        if purchase_uom and purchase_uom != template.uom_id:
            payload["purchase_uom"] = purchase_uom.name
            payload["conversion_factor"] = purchase_uom._compute_quantity(
                1.0, template.uom_id
            )
        return payload

    def _picking_items(self, picking, transferred=False, received=False):
        items = []
        line_no = 1
        for move in picking.move_ids.filtered(lambda m: m.state != "cancel"):
            product = move.product_id
            if not product.default_code:
                continue
            mls = move.move_line_ids or [False]
            if move.move_line_ids:
                for ml in move.move_line_ids:
                    items.append(
                        self._item_from_move_line(
                            line_no, product, ml, move, transferred, received
                        )
                    )
                    line_no += 1
            else:
                qty = move.quantity or move.product_uom_qty
                row = {
                    "line_no": line_no,
                    "item_code": product.default_code,
                    "uom": product.uom_id.name,
                }
                if transferred:
                    row["requested_qty"] = move.product_uom_qty
                    row["transferred_qty"] = qty
                if received:
                    row["received_qty"] = qty
                    row["unit_cost"] = product.standard_price
                    row["total_cost"] = product.standard_price * qty
                items.append(row)
                line_no += 1
        return items

    def _item_from_move_line(self, line_no, product, ml, move, transferred, received):
        qty = ml.quantity
        row = {
            "line_no": line_no,
            "item_code": product.default_code,
            "uom": product.uom_id.name,
        }
        if ml.lot_id:
            row["batch_no"] = ml.lot_id.name
            if ml.lot_id.expiration_date:
                row["expiry_date"] = to_his_date(ml.lot_id.expiration_date)
        if transferred:
            row["requested_qty"] = move.product_uom_qty
            row["transferred_qty"] = qty
        if received:
            row["received_qty"] = qty
            row["unit_cost"] = product.standard_price
            row["total_cost"] = product.standard_price * qty
        return row

    def _employee_refs(self, picking):
        queue = picking.vpk_his_inventory_queue_id
        requested = approved = ""
        if queue and queue.employee_ref:
            parts = [p.strip() for p in queue.employee_ref.split(",") if p.strip()]
            requested = parts[0] if parts else ""
            approved = parts[1] if len(parts) > 1 else requested
        if not requested:
            requested = picking.user_id.login or picking.create_uid.login or "ERP"
        if not approved:
            approved = picking.user_id.login or requested
        return requested, approved

    def _deliver(self, txn, method, path, payload, query=None, retrying=False):
        txn.mark_status("RETRYING" if retrying else "PROCESSING")
        last_error = None
        attempts = txn.retry_count
        while attempts < MAX_RETRY:
            try:
                http_status, parsed, timed_out = self._call_his_raw(
                    method, path, payload=payload if method != "GET" else None, query=query
                )
            except Exception as err:  # noqa: BLE001
                timed_out = True
                http_status, parsed = 0, {"error": str(err)}
            if timed_out:
                decision = self._after_timeout(txn)
                if decision == "posted":
                    return True
                if decision == "failed":
                    return False
                attempts += 1
                txn.retry_count = attempts
                txn.his_status = "RETRYING"
                continue
            if http_status == 401:
                attempts += 1
                txn.retry_count = attempts
                continue
            if http_status in RETRYABLE_HIS_HTTP:
                attempts += 1
                txn.retry_count = attempts
                txn.his_status = "RETRYING"
                last_error = "HIS HTTP %s" % http_status
                continue
            status_code = (parsed.get("status") or {}).get("code")
            data = parsed.get("data") if isinstance(parsed.get("data"), dict) else parsed
            if http_status == 200 and status_code == 1000:
                txn.mark_status(
                    "POSTED",
                    reference_no=(data or {}).get("reference_no")
                    or (data or {}).get("item_code")
                    or (data or {}).get("store_code")
                    or txn.document_no,
                    message=(data or {}).get("message") or "Success",
                    retry_count=attempts,
                )
                return True
            if status_code in DATA_ERROR_STATUS_CODES or (
                http_status and 400 <= http_status < 500
            ):
                txn.mark_status(
                    "FAILED",
                    error_code=(data or {}).get("error_code"),
                    message=(data or {}).get("message")
                    or parsed.get("status", {}).get("description")
                    or "HIS rejected the payload",
                    errors_json=dump_json((data or {}).get("errors") or []),
                    retry_count=attempts,
                )
                return False
            if status_code == 1999:
                attempts += 1
                txn.retry_count = attempts
                txn.his_status = "RETRYING"
                last_error = "HIS status.code 1999"
                continue
            txn.mark_status(
                "FAILED",
                message="Unexpected HIS response HTTP %s" % http_status,
                retry_count=attempts,
            )
            return False
        txn.mark_status(
            "FAILED",
            message=last_error or "Retry limit reached",
            retry_count=attempts,
        )
        return False

    def _after_timeout(self, txn):
        if not txn.transaction_id:
            return "retry"
        try:
            http_status, parsed, _timed_out = self._call_his_raw(
                "GET", "/transaction-info/%s" % quote(txn.transaction_id, safe="")
            )
        except Exception:  # noqa: BLE001
            return "retry"
        data = parsed.get("data") if isinstance(parsed.get("data"), dict) else parsed
        error_code = (data or {}).get("error_code")
        status = (data or {}).get("status")
        if http_status == 200 and status == "POSTED":
            txn.mark_status(
                "POSTED",
                reference_no=(data or {}).get("reference_no"),
                message=(data or {}).get("message") or "POSTED",
            )
            return "posted"
        if error_code == "INV-ERR-015" or http_status == 404:
            return "retry"
        if status == "FAILED":
            txn.mark_status(
                "FAILED",
                error_code=error_code,
                message=(data or {}).get("message") or "FAILED",
            )
            return "failed"
        return "retry"

    def _call_his(self, method, path, payload=None, query=None):
        http_status, parsed, timed_out = self._call_his_raw(
            method, path, payload=payload, query=query
        )
        if timed_out:
            raise UserError("เรียก HIS ไม่สำเร็จ: timeout")
        return http_status, parsed

    def _call_his_raw(self, method, path, payload=None, query=None):
        client = self.env["vpk.his.oauth.client"]
        try:
            http_status, parsed = client.call_his(
                method, path, payload=payload, query=query
            )
            return http_status, parsed, False
        except UserError as err:
            text = str(err).lower()
            timed_out = "timed out" in text or "timeout" in text or "time out" in text
            if timed_out:
                return 0, {"error": str(err)}, True
            raise

    def _his_data(self, http_status, parsed):
        if http_status != 200:
            raise UserError("เรียก HIS ได้ HTTP %s" % http_status)
        status_code = (parsed.get("status") or {}).get("code")
        if status_code != 1000:
            data = parsed.get("data") or {}
            raise UserError(
                data.get("message")
                or parsed.get("status", {}).get("description")
                or "HIS ตอบไม่สำเร็จ"
            )
        return parsed.get("data") or {}

    def _upsert_master_txn(self, interface, document_no, payload):
        Txn = self.env["vpk.his.inventory.txn"].sudo()
        txn = Txn.search(
            [
                ("interface", "=", interface),
                ("document_no", "=", document_no),
                ("direction", "=", "outbound"),
                ("company_id", "=", self.env.company.id),
            ],
            limit=1,
            order="id desc",
        )
        digest = payload_hash(payload)
        if txn and txn.payload_hash == digest and txn.his_status == "POSTED":
            return txn
        transaction_id = (txn.transaction_id if txn and txn.his_status == "RETRYING" else self._next_txn_id("MST"))
        if txn and txn.his_status == "RETRYING":
            txn.write({"last_payload_json": dump_json(payload), "payload_hash": digest})
            return txn
        return Txn.create_outbound(transaction_id, interface, document_no, payload)

    def _record_master_fail(self, interface, document_no, message):
        txn = self.env["vpk.his.inventory.txn"].create_outbound(
            self._next_txn_id("MST"), interface, document_no, {"document_no": document_no}
        )
        txn.mark_status("FAILED", error_code="INV-ERR-009", message=message)

    def _fail_item(self, template, message):
        template.with_context(skip_his_inventory_sync=True).write(
            {"vpk_his_sync_message": message}
        )

    def _next_txn_id(self, prefix):
        seq = self.env["ir.sequence"].next_by_code("vpk.his.inventory.txn") or "0"
        return "ERP-%s-%s" % (prefix, seq)

    def _path_for_txn(self, txn):
        mapping = {
            "TRANSFER": ("POST", "/transfer-info"),
            "EXCHANGE": ("POST", "/exchange-info"),
            "GOODS_RECEIPT": ("POST", "/goods-receipt-info"),
            "ITEM_MASTER": (
                "PUT",
                "/item-master/%s" % quote(txn.document_no or "", safe=""),
            ),
            "STORE_MASTER": (
                "PUT",
                "/store-master/%s" % quote(txn.document_no or "", safe=""),
            ),
        }
        return mapping.get(txn.interface, (None, None))
