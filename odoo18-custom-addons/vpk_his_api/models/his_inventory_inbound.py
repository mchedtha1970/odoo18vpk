# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare

from .his_inventory_common import (
    InventoryError,
    as_list,
    clean_str,
    dump_json,
    event_response,
    failed_response,
    parse_his_date,
    payload_hash,
    require_fields,
    to_float,
)


DISPOSAL_REASONS = {"EXP", "DMG", "LOS", "OBS", "REC", "OTH"}


class HisInventoryInbound(models.AbstractModel):
    _name = "vpk.his.inventory.inbound"
    _description = "HIS Inventory Inbound Service"

    @api.model
    def handle_transfer(self, payload):
        return self._handle_single(payload, "TRANSFER")

    @api.model
    def handle_exchange(self, payload):
        return self._handle_single(payload, "EXCHANGE")

    @api.model
    def handle_disposal(self, payload):
        return self._handle_single(payload, "DISPOSAL")

    @api.model
    def handle_patient_issue(self, payload):
        records = payload.get("records") if isinstance(payload, dict) else None
        if not isinstance(records, list):
            body, status = failed_response(
                None, InventoryError("INV-ERR-009", "records must be a list")
            )
            return {"results": [body]}, 400
        if len(records) > 20:
            body, status = failed_response(
                None,
                InventoryError("INV-ERR-009", "INV-008 accepts at most 20 records"),
            )
            return {"results": [], "status": "FAILED", "error_code": "INV-ERR-009",
                    "message": "INV-008 accepts at most 20 records", "errors": []}, 400
        results = []
        for record in records:
            if not isinstance(record, dict):
                body, _status = failed_response(
                    None, InventoryError("INV-ERR-009", "Each record must be an object")
                )
                results.append(body)
                continue
            body, _status = self._handle_single(record, "PATIENT_ISSUE", batch=True)
            results.append(body)
        return {"results": results}, 200

    @api.model
    def handle_transaction_info(self, transaction_id):
        txn = self.env["vpk.his.inventory.txn"].find(transaction_id)
        if not txn:
            error = InventoryError("INV-ERR-015")
            body, status = failed_response(transaction_id, error)
            return body, status
        return txn.to_inv011(), 200

    @api.model
    def _handle_single(self, payload, interface, batch=False):
        transaction_id = clean_str(payload.get("transaction_id")) if isinstance(payload, dict) else ""
        try:
            if not isinstance(payload, dict):
                raise InventoryError("INV-ERR-009", "Payload must be an object")
            self._validate_payload(payload, interface)
            existing = self.env["vpk.his.inventory.txn"].find(transaction_id)
            digest = payload_hash(payload)
            if existing:
                if existing.payload_hash == digest:
                    return existing.stored_response()
                body, http_status = failed_response(
                    transaction_id, InventoryError("INV-ERR-007")
                )
                return body, http_status
            queue = self._create_queue(payload, interface, digest)
            txn = self.env["vpk.his.inventory.txn"].create_inbound(
                transaction_id,
                interface,
                queue.document_no,
                payload,
                queue=queue,
            )
            queue.txn_id = txn.id
            txn.mark_status("PROCESSING")
            queue.his_status = "PROCESSING"
            body, http_status = self.process_queue(queue)
            txn.remember_response(body, http_status)
            return body, http_status
        except InventoryError as err:
            body, http_status = failed_response(
                transaction_id or None,
                err,
                request_no=payload.get("transfer_no")
                if isinstance(payload, dict) and payload.get("type") == "REQUESTED"
                else None,
            )
            if transaction_id and err.error_code != "INV-ERR-007":
                txn = self.env["vpk.his.inventory.txn"].find(transaction_id)
                if txn and txn.his_status not in ("POSTED",):
                    txn.mark_status(
                        "FAILED",
                        error_code=err.error_code,
                        message=err.message,
                        errors_json=dump_json(err.errors),
                    )
                    txn.remember_response(body, http_status)
            return body, http_status
        except Exception as err:  # noqa: BLE001
            wrapped = self._wrap_internal(err)
            body, http_status = failed_response(transaction_id or None, wrapped)
            return body, http_status

    @api.model
    def process_queue(self, queue):
        queue.ensure_one()
        if queue.picking_ids.filtered(lambda p: p.state != "cancel"):
            body = event_response(
                queue.transaction_id,
                "POSTED",
                reference_no=queue.reference_no,
                request_no=queue.request_no,
            )
            return body, 200
        try:
            picking, waiting = self._create_picking_for_queue(queue)
            queue.write(
                {
                    "picking_ids": [(4, picking.id)],
                    "reference_no": picking.name,
                    "state": "waiting_confirm" if waiting else "picking_created",
                    "his_status": "PROCESSING" if waiting else "POSTED",
                    "error_code": False,
                    "error_message": False,
                    "errors_json": False,
                }
            )
            if queue.txn_id:
                queue.txn_id.mark_status(
                    "PROCESSING" if waiting else "POSTED",
                    reference_no=picking.name,
                    error_code=False,
                    message="Transaction posted successfully",
                    errors_json=False,
                )
            if queue.interface == "EXCHANGE" and not waiting and picking.state == "done":
                self.env["vpk.his.inventory.outbound"].send_exchange_received(queue)
            if picking.state == "done":
                queue.state = "done"
            body = event_response(
                queue.transaction_id,
                "POSTED",
                reference_no=picking.name,
                request_no=queue.request_no,
            )
            if queue.txn_id:
                queue.txn_id.remember_response(body, 200)
            return body, 200
        except InventoryError as err:
            queue.mark_failed(err)
            body, http_status = failed_response(
                queue.transaction_id, err, request_no=queue.request_no
            )
            if queue.txn_id:
                queue.txn_id.remember_response(body, http_status)
            return body, http_status
        except Exception as err:  # noqa: BLE001
            wrapped = self._wrap_internal(err)
            queue.mark_failed(wrapped)
            body, http_status = failed_response(queue.transaction_id, wrapped)
            if queue.txn_id:
                queue.txn_id.remember_response(body, http_status)
            return body, http_status

    @api.model
    def confirm_waiting_queue(self, queue):
        queue.ensure_one()
        picking = queue.picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))[:1]
        if not picking:
            raise UserError(_("ไม่พบใบที่รอยืนยัน"))
        self._validate_picking(picking, allow_backorder=True)
        queue.write({"state": "done" if picking.state == "done" else "picking_created",
                     "his_status": "POSTED"})
        if queue.txn_id:
            queue.txn_id.mark_status("POSTED", reference_no=picking.name)
        if queue.interface == "EXCHANGE" and picking.state == "done":
            self.env["vpk.his.inventory.outbound"].send_exchange_received(queue)
        return True

    @api.model
    def apply_exchange_vendor_result(self, queue):
        queue.ensure_one()
        if queue.interface != "EXCHANGE":
            raise InventoryError("INV-ERR-008", "Queue is not an exchange")
        exchange_map = self.env["vpk.his.store.map"].find_by_his_code(
            queue.dest_store_code, queue.company_id
        )
        consumption = self._consumption_location()
        lines = queue.line_ids.filtered("exchangeable")
        if not lines:
            queue.message_post(body=_("ไม่มีบรรทัดที่เปลี่ยนได้ ของทั้งหมดยังค้างในคลังแลกเปลี่ยน"))
            return True
        picking = self._build_picking(
            queue,
            exchange_map.warehouse_id,
            exchange_map.stock_location(),
            consumption,
            lines,
            outgoing=True,
            skip_outbound=True,
        )
        self._assign_specified_lots(picking, queue, lines, exchange_map.stock_location())
        self._validate_picking(picking, allow_backorder=False)
        queue.picking_ids = [(4, picking.id)]
        queue.message_post(body=_("ตัดของที่เปลี่ยนได้ออกจากคลังแลกเปลี่ยนแล้ว"))
        return True

    def _validate_payload(self, payload, interface):
        require_fields(payload, ["transaction_id", "type"])
        event_type = clean_str(payload.get("type"))
        if interface == "TRANSFER":
            require_fields(
                payload,
                [
                    "transfer_no",
                    "transfer_date",
                    "source_store_code",
                    "destination_store_code",
                    "requested_by",
                    "items",
                ],
            )
            if event_type not in ("REQUESTED", "TRANSFERRED"):
                raise InventoryError("INV-ERR-009", "type must be REQUESTED or TRANSFERRED")
            if event_type == "TRANSFERRED":
                require_fields(payload, ["approved_by"])
        elif interface == "EXCHANGE":
            require_fields(
                payload,
                [
                    "exchange_no",
                    "exchange_date",
                    "source_store_code",
                    "destination_store_code",
                    "exchange_reason",
                    "items",
                ],
            )
            if event_type != "CONFIRMED":
                raise InventoryError("INV-ERR-009", "type must be CONFIRMED")
        elif interface == "DISPOSAL":
            require_fields(
                payload,
                [
                    "disposal_no",
                    "disposal_date",
                    "source_store_code",
                    "destination_store_code",
                    "items",
                ],
            )
            if event_type != "CONFIRMED":
                raise InventoryError("INV-ERR-009", "type must be CONFIRMED")
        elif interface == "PATIENT_ISSUE":
            require_fields(
                payload,
                [
                    "issue_no",
                    "issue_date",
                    "hospital_code",
                    "patient_type",
                    "department_code",
                    "store_code",
                    "items",
                ],
            )
            if event_type != "CONFIRMED":
                raise InventoryError("INV-ERR-009", "type must be CONFIRMED")
            hn = clean_str(payload.get("patient_hn") or payload.get("hn") or payload.get("HN"))
            visit = self._visit_no(payload)
            if not hn or not visit:
                raise InventoryError(
                    "INV-ERR-009",
                    "patient_hn and visit number are required",
                )
        items = as_list(payload.get("items"))
        if not items:
            raise InventoryError("INV-ERR-009", "items must contain at least one line")
        for item in items:
            if not isinstance(item, dict):
                raise InventoryError("INV-ERR-009", "Each item must be an object")
            require_fields(item, ["line_no", "item_code", "uom"])
            if interface == "DISPOSAL":
                require_fields(item, ["disposal_qty", "disposal_reason_code"])
                reason = clean_str(item.get("disposal_reason_code"))
                if reason not in DISPOSAL_REASONS:
                    raise InventoryError("INV-ERR-009", "Invalid disposal_reason_code")
                if reason == "OTH" and not clean_str(item.get("disposal_reason")):
                    raise InventoryError(
                        "INV-ERR-009", "disposal_reason is required when code is OTH"
                    )
            elif interface == "EXCHANGE":
                require_fields(item, ["qty"])
            elif interface == "PATIENT_ISSUE":
                require_fields(item, ["issue_qty"])
            elif event_type == "REQUESTED":
                require_fields(item, ["requested_qty"])
            else:
                require_fields(item, ["requested_qty", "transferred_qty"])
        self._check_department_station(payload)

    def _visit_no(self, payload):
        return clean_str(
            payload.get("visit_no")
            or payload.get("visit_id")
            or payload.get("visit_number")
            or payload.get("vn")
            or payload.get("VN")
        )

    def _check_department_station(self, payload):
        Analytic = self.env["account.analytic.account"]
        department = clean_str(payload.get("department_code"))
        station = clean_str(payload.get("station_code"))
        if department and not Analytic.vpk_his_find_department(department):
            raise InventoryError(
                "INV-ERR-014", "Department code %s not found" % department
            )
        if station and not Analytic.vpk_his_find_station(station):
            raise InventoryError("INV-ERR-014", "Station code %s not found" % station)

    def _create_queue(self, payload, interface, digest):
        event_type = clean_str(payload.get("type"))
        document_no = (
            payload.get("transfer_no")
            or payload.get("exchange_no")
            or payload.get("disposal_no")
            or payload.get("issue_no")
        )
        employee = ",".join(
            part
            for part in [
                clean_str(payload.get("requested_by")),
                clean_str(payload.get("approved_by")),
                clean_str(payload.get("issued_by")),
            ]
            if part
        )
        source = payload.get("source_store_code") or payload.get("store_code")
        dest = payload.get("destination_store_code")
        queue = self.env["vpk.his.inventory.queue"].sudo().create(
            {
                "transaction_id": payload.get("transaction_id"),
                "interface": interface,
                "event_type": event_type,
                "document_no": document_no,
                "request_no": payload.get("transfer_no") if event_type == "REQUESTED" else False,
                "payload_json": dump_json(payload),
                "payload_hash": digest,
                "state": "queued",
                "his_status": "PENDING",
                "source_store_code": source,
                "dest_store_code": dest,
                "employee_ref": employee or False,
                "company_id": self.env.company.id,
            }
        )
        Line = self.env["vpk.his.inventory.queue.line"].sudo()
        hn = clean_str(payload.get("patient_hn") or payload.get("hn"))
        visit = self._visit_no(payload)
        for item in as_list(payload.get("items")):
            qty = (
                item.get("transferred_qty")
                or item.get("qty")
                or item.get("disposal_qty")
                or item.get("issue_qty")
                or item.get("requested_qty")
                or 0
            )
            Line.create(
                {
                    "queue_id": queue.id,
                    "line_no": item.get("line_no"),
                    "item_code": item.get("item_code"),
                    "batch_no": item.get("batch_no"),
                    "expiry_date": parse_his_date(item.get("expiry_date")),
                    "qty": to_float(qty, "qty"),
                    "requested_qty": to_float(item.get("requested_qty") or qty, "requested_qty"),
                    "transferred_qty": to_float(
                        item.get("transferred_qty") or 0, "transferred_qty"
                    ),
                    "uom": item.get("uom"),
                    "disposal_reason_code": item.get("disposal_reason_code"),
                    "disposal_reason": item.get("disposal_reason"),
                    "patient_hn": hn or False,
                    "visit_no": visit or False,
                    "patient_type": payload.get("patient_type"),
                }
            )
        return queue

    def _create_picking_for_queue(self, queue):
        self._resolve_lines(queue)
        payload = queue.payload()
        if queue.interface == "TRANSFER":
            source = self.env["vpk.his.store.map"].find_by_his_code(
                queue.source_store_code, queue.company_id
            )
            dest = self.env["vpk.his.store.map"].find_by_his_code(
                queue.dest_store_code, queue.company_id
            )
            picking = self._build_picking(
                queue,
                source.warehouse_id,
                source.stock_location(),
                dest.stock_location(),
                queue.line_ids,
                skip_outbound=queue.event_type != "REQUESTED",
            )
            waiting = self._assign_transfer_lots(picking, queue, source.stock_location())
            if queue.event_type == "TRANSFERRED" and not waiting:
                self._validate_picking(picking, allow_backorder=False)
            return picking, waiting
        if queue.interface == "EXCHANGE":
            self.env["vpk.his.store.map"].require_store_type("Exchange", queue.company_id)
            source = self.env["vpk.his.store.map"].find_by_his_code(
                queue.source_store_code, queue.company_id
            )
            dest = self.env["vpk.his.store.map"].find_by_his_code(
                queue.dest_store_code, queue.company_id
            )
            if dest.store_type != "Exchange":
                raise InventoryError("INV-ERR-008", "destination_store_code must be Exchange")
            picking = self._build_picking(
                queue,
                source.warehouse_id,
                source.stock_location(),
                dest.stock_location(),
                queue.line_ids,
                skip_outbound=True,
                exchange_no=payload.get("exchange_no"),
            )
            waiting = self._assign_specified_lots(
                picking, queue, queue.line_ids, source.stock_location(), require_batch=True
            )
            if not waiting:
                self._validate_picking(picking, allow_backorder=False)
            return picking, waiting
        if queue.interface == "DISPOSAL":
            self.env["vpk.his.store.map"].require_store_type("Disposal", queue.company_id)
            source = self.env["vpk.his.store.map"].find_by_his_code(
                queue.source_store_code, queue.company_id
            )
            dest = self.env["vpk.his.store.map"].find_by_his_code(
                queue.dest_store_code, queue.company_id
            )
            if dest.store_type != "Disposal":
                raise InventoryError("INV-ERR-008", "destination_store_code must be Disposal")
            picking = self._build_picking(
                queue,
                source.warehouse_id,
                source.stock_location(),
                dest.stock_location(),
                queue.line_ids,
                skip_outbound=True,
            )
            waiting = self._assign_specified_lots(
                picking, queue, queue.line_ids, source.stock_location(), require_batch=True
            )
            if not waiting:
                self._validate_picking(picking, allow_backorder=False)
            return picking, waiting
        source = self.env["vpk.his.store.map"].find_by_his_code(
            queue.source_store_code, queue.company_id
        )
        consumption = self._consumption_location()
        picking = self._build_picking(
            queue,
            source.warehouse_id,
            source.stock_location(),
            consumption,
            queue.line_ids,
            outgoing=True,
            skip_outbound=True,
        )
        waiting = self._assign_specified_lots(
            picking, queue, queue.line_ids, source.stock_location(), require_batch=True
        )
        if not waiting:
            self._validate_picking(picking, allow_backorder=False)
        return picking, waiting

    def _resolve_lines(self, queue):
        Product = self.env["product.product"].sudo().with_context(active_test=False)
        Lot = self.env["stock.lot"].sudo()
        for line in queue.line_ids:
            product = Product.search([("default_code", "=", line.item_code)], limit=1)
            if not product:
                raise InventoryError(
                    "INV-ERR-001",
                    "Item code %s not found" % line.item_code,
                    errors=[{"line_no": line.line_no, "error_code": "INV-ERR-001",
                             "message": "Item code not found"}],
                )
            self._check_fifo(product)
            base_uom = product.uom_id.name
            if clean_str(line.uom) != clean_str(base_uom):
                raise InventoryError(
                    "INV-ERR-004",
                    "UoM %s does not match base_uom %s" % (line.uom, base_uom),
                    errors=[{"line_no": line.line_no, "error_code": "INV-ERR-004",
                             "message": "UoM mismatch"}],
                )
            lot = False
            tracked = product.tracking != "none"
            require_batch = queue.event_type != "REQUESTED" and tracked
            if require_batch and not clean_str(line.batch_no):
                raise InventoryError("INV-ERR-009", "batch_no is required")
            if clean_str(line.batch_no):
                lot = Lot.search(
                    [
                        ("name", "=", line.batch_no),
                        ("product_id", "=", product.id),
                    ],
                    limit=1,
                )
                if tracked and not lot:
                    raise InventoryError(
                        "INV-ERR-005",
                        "Batch %s not found" % line.batch_no,
                        errors=[{"line_no": line.line_no, "error_code": "INV-ERR-005",
                                 "message": "Batch not found"}],
                    )
                if (
                    lot
                    and product.product_tmpl_id.use_expiration_date
                    and lot.expiration_date
                    and lot.expiration_date < fields.Datetime.now()
                    and queue.interface != "DISPOSAL"
                ):
                    raise InventoryError("INV-ERR-006", "Batch %s expired" % line.batch_no)
            line.write({"product_id": product.id, "lot_id": lot.id if lot else False})

    def _check_fifo(self, product):
        if not product.product_tmpl_id.vpk_his_connect:
            return
        categ = product.categ_id.with_company(self.env.company)
        method = getattr(categ, "property_cost_method", False)
        if method and method != "fifo":
            raise InventoryError(
                "INV-ERR-008",
                "หมวดสินค้า %s ต้องตั้งต้นทุนเป็น FIFO ก่อนส่งรายการเคลื่อนไหว"
                % categ.display_name,
            )

    def _build_picking(
        self,
        queue,
        warehouse,
        source_location,
        dest_location,
        lines,
        outgoing=False,
        skip_outbound=False,
        exchange_no=None,
    ):
        picking_type = (
            warehouse.out_type_id if outgoing else warehouse.int_type_id
        )
        if not picking_type:
            raise InventoryError("INV-ERR-011", "Picking type is missing")
        try:
            picking = self.env["stock.picking"].sudo().create(
                {
                    "picking_type_id": picking_type.id,
                    "location_id": source_location.id,
                    "location_dest_id": dest_location.id,
                    "origin": queue.document_no or queue.name,
                    "company_id": queue.company_id.id,
                    "vpk_his_inventory_queue_id": queue.id,
                    "vpk_his_transaction_id": queue.transaction_id,
                    "vpk_his_request_no": queue.request_no,
                    "vpk_his_exchange_no": exchange_no or queue.payload().get("exchange_no"),
                    "vpk_his_skip_outbound": skip_outbound,
                }
            )
            Move = self.env["stock.move"].sudo()
            for line in lines:
                Move.create(
                    {
                        "name": line.product_id.display_name,
                        "product_id": line.product_id.id,
                        "product_uom_qty": line.qty,
                        "product_uom": line.product_id.uom_id.id,
                        "picking_id": picking.id,
                        "location_id": source_location.id,
                        "location_dest_id": dest_location.id,
                        "company_id": queue.company_id.id,
                    }
                )
            picking.action_confirm()
            return picking
        except UserError as err:
            raise self._wrap_internal(err) from err

    def _assign_transfer_lots(self, picking, queue, source_location):
        if queue.event_type == "REQUESTED":
            self._assign_fefo_or_specified(picking, queue, source_location)
            return False
        return self._assign_specified_lots(
            picking, queue, queue.line_ids, source_location, require_batch=True
        )

    def _assign_fefo_or_specified(self, picking, queue, source_location):
        picking.move_line_ids.unlink()
        for line in queue.line_ids:
            move = picking.move_ids.filtered(lambda m: m.product_id == line.product_id)[:1]
            if not move:
                continue
            if line.lot_id:
                self._create_move_line(move, picking, line, line.qty, line.lot_id, source_location)
                continue
            if line.product_id.tracking == "none":
                continue
            remaining = line.qty
            quants = self.env["stock.quant"].sudo().search(
                [
                    ("product_id", "=", line.product_id.id),
                    ("location_id", "child_of", source_location.id),
                    ("quantity", ">", 0),
                    ("lot_id", "!=", False),
                ]
            )
            if "expiration_date" in self.env["stock.lot"]._fields:
                quants = quants.sorted(
                    lambda q: q.lot_id.expiration_date or fields.Date.to_date("2099-12-31")
                )
            for quant in quants:
                if float_compare(remaining, 0.0, precision_digits=4) <= 0:
                    break
                take = min(remaining, quant.quantity)
                self._create_move_line(move, picking, line, take, quant.lot_id, quant.location_id)
                remaining -= take
            if float_compare(remaining, 0.0, precision_digits=4) > 0:
                raise InventoryError("INV-ERR-003", "Insufficient stock balance")

    def _assign_specified_lots(
        self, picking, queue, lines, source_location, require_batch=False
    ):
        picking.move_line_ids.unlink()
        waiting = False
        for line in lines:
            move = picking.move_ids.filtered(lambda m: m.product_id == line.product_id)[:1]
            if not move:
                continue
            available_total = self._available_qty(line.product_id, source_location)
            if float_compare(available_total, line.qty, precision_digits=4) < 0:
                raise InventoryError(
                    "INV-ERR-003",
                    "Insufficient stock balance",
                    errors=[{"line_no": line.line_no, "error_code": "INV-ERR-003",
                             "message": "requested %s, available %s" % (line.qty, available_total)}],
                )
            if line.product_id.tracking == "none":
                continue
            if require_batch and not line.lot_id:
                raise InventoryError("INV-ERR-005", "Batch not found")
            lot_qty = self._available_qty(line.product_id, source_location, line.lot_id)
            assign_qty = min(line.qty, lot_qty)
            if float_compare(assign_qty, 0.0, precision_digits=4) > 0:
                self._create_move_line(
                    move, picking, line, assign_qty, line.lot_id, source_location
                )
            if float_compare(lot_qty, line.qty, precision_digits=4) < 0:
                waiting = True
        return waiting

    def _available_qty(self, product, location, lot=None):
        domain = [
            ("product_id", "=", product.id),
            ("location_id", "child_of", location.id),
        ]
        if lot:
            domain.append(("lot_id", "=", lot.id))
        quants = self.env["stock.quant"].sudo().search(domain)
        return sum(quants.mapped("quantity"))

    def _create_move_line(self, move, picking, line, qty, lot, location):
        self.env["stock.move.line"].sudo().create(
            {
                "move_id": move.id,
                "product_id": line.product_id.id,
                "product_uom_id": line.product_id.uom_id.id,
                "quantity": qty,
                "location_id": location.id,
                "location_dest_id": picking.location_dest_id.id,
                "lot_id": lot.id if lot else False,
                "picking_id": picking.id,
                "company_id": picking.company_id.id,
            }
        )

    def _validate_picking(self, picking, allow_backorder=False):
        for move in picking.move_ids:
            if move.move_line_ids:
                move.quantity = sum(move.move_line_ids.mapped("quantity"))
            move.picked = True
        ctx = {"skip_sms": True, "skip_immediate": True}
        if not allow_backorder:
            ctx["skip_backorder"] = True
        queue = picking.vpk_his_inventory_queue_id
        if queue and queue.interface == "DISPOSAL":
            ctx["skip_expired"] = True
        try:
            result = picking.with_context(**ctx).button_validate()
        except UserError as err:
            raise self._wrap_internal(err) from err
        if (
            queue
            and queue.interface == "DISPOSAL"
            and isinstance(result, dict)
            and result.get("res_model") == "expiry.picking.confirmation"
        ):
            wizard = (
                self.env["expiry.picking.confirmation"]
                .sudo()
                .with_context(**result.get("context", {}), skip_expired=True)
                .create(
                    {
                        "picking_ids": [(6, 0, picking.ids)],
                        "lot_ids": [
                            (
                                6,
                                0,
                                picking.move_line_ids.filtered(
                                    lambda ml: ml.lot_id.product_expiry_alert
                                ).lot_id.ids,
                            )
                        ],
                    }
                )
            )
            wizard.with_context(
                button_validate_picking_ids=picking.ids, skip_expired=True
            ).process()
        if allow_backorder and isinstance(result, dict) and result.get("res_model") == "stock.backorder.confirmation":
            wizard = (
                self.env["stock.backorder.confirmation"]
                .sudo()
                .with_context(**result.get("context", {}))
                .create({"pick_ids": [(4, picking.id)]})
            )
            wizard.process()

    def _consumption_location(self):
        location = self.env.ref(
            "vpk_his_api.stock_location_his_consumption", raise_if_not_found=False
        )
        if not location:
            location = self.env["stock.location"].sudo().search(
                [("name", "=", "HIS Consumption"), ("usage", "=", "inventory")],
                limit=1,
            )
        if not location:
            raise InventoryError("INV-ERR-011", "HIS Consumption location is missing")
        return location

    def _wrap_internal(self, err):
        text = str(err)
        lowered = text.lower()
        if "lock" in lowered or "period" in lowered or "ปิดงวด" in text:
            return InventoryError("INV-ERR-013", text)
        return InventoryError("INV-ERR-011", text)
