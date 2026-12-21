#!/usr/bin/env bash
# Smoke test for the HIS inventory mock. Usage: ./scripts/smoke.sh [base_url]
set -euo pipefail
BASE="${1:-http://127.0.0.1:8090}"
KEY="${HIS_MOCK_API_KEY:-his-mock-gateway-key}"
AUTH=$(printf 'erp-client:erp-secret' | base64)

echo "== token =="
TOKEN_JSON=$(curl -s -X POST "$BASE/v2/integration/auth/oauth/token" \
  -H "x-api-key: $KEY" \
  -H "Authorization: Basic $AUTH" \
  -H "Content-Type: application/json" \
  -d '{"grant_type":"client_credentials"}')
echo "$TOKEN_JSON"
TOKEN=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["access_token"])' <<<"$TOKEN_JSON")

api() {
  local method="$1" path="$2" data="${3:-}"
  if [[ -n "$data" ]]; then
    curl -s -X "$method" "$BASE$path" \
      -H "x-api-key: $KEY" -H "Authorization: Bearer $TOKEN" \
      -H "Content-Type: application/json" -d "$data"
  else
    curl -s -X "$method" "$BASE$path" \
      -H "x-api-key: $KEY" -H "Authorization: Bearer $TOKEN"
  fi
  echo
}

echo "== item master =="
api PUT "/v2/integration/erp/item-master/DRG00001" '{
  "item_code":"DRG00001","item_name":"Paracetamol 500 mg","item_type":"MEDICINE",
  "item_category":"MEDICINE","tmt_code":123456,"base_uom":"TAB","purchase_uom":"BOX",
  "conversion_factor":100,"batch_controlled":true,"expiry_controlled":true,
  "specific_stock":"PHARM","active":true,"updated_at":"2026-12-01T09:00:00+07:00"}'

echo "== transfer =="
api POST "/v2/integration/erp/transfer-info" '{
  "transaction_id":"ERP-TRF-SMOKE-1","type":"TRANSFERRED","transfer_no":"TRF-SMOKE-1",
  "transfer_date":"2026-12-16T10:00:00+07:00","source_store_code":"MAIN01",
  "destination_store_code":"PHARM01","requested_by":"EMP0001","approved_by":"EMP0002",
  "items":[{"line_no":1,"item_code":"DRG00001","batch_no":"BATCH001","expiry_date":"2028-06-30",
    "requested_qty":10,"transferred_qty":10,"uom":"TAB"}]}'

echo "== replay same transaction =="
api POST "/v2/integration/erp/transfer-info" '{
  "transaction_id":"ERP-TRF-SMOKE-1","type":"TRANSFERRED","transfer_no":"TRF-SMOKE-1",
  "transfer_date":"2026-12-16T10:00:00+07:00","source_store_code":"MAIN01",
  "destination_store_code":"PHARM01","requested_by":"EMP0001","approved_by":"EMP0002",
  "items":[{"line_no":1,"item_code":"DRG00001","batch_no":"BATCH001","expiry_date":"2028-06-30",
    "requested_qty":10,"transferred_qty":10,"uom":"TAB"}]}'

echo "== stock balance =="
api GET "/v2/integration/erp/stock-balance-info?store_code=PHARM01&item_code=DRG00001&page=1&page_size=100"

echo "== transaction status =="
api GET "/v2/integration/erp/transaction-info/ERP-TRF-SMOKE-1"

echo "== missing transaction =="
api GET "/v2/integration/erp/transaction-info/DOES-NOT-EXIST"
