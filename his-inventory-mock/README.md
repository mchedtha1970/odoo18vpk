# HIS Inventory Mock

ระบบจำลองฝั่ง HIS สำหรับทดสอบ Inventory API ตาม `docs/HIS Interface/ERP-Inventory-API-TH-v1.0.0.md` แยกเป็น Docker ของตัวเอง ไม่ผูกกับ compose ของ Odoo

คู่มือฉบับเต็มอยู่ที่ `docs/HIS Interface/HIS-Inventory-Mock.md`

## เริ่มใช้งาน

```bash
cd /Users/mchedtha/odoo18vpk
docker compose -f his-inventory-mock/docker-compose.yml up -d --build
```

- หน้าจอทดสอบ: http://127.0.0.1:8090/
- Health: http://127.0.0.1:8090/health
- Base URL สำหรับ ERP: `http://127.0.0.1:8090/v2/integration/erp`

หยุดและลบข้อมูลทดสอบ:

```bash
docker compose -f his-inventory-mock/docker-compose.yml down -v
```

## ค่าเชื่อมต่อเริ่มต้น

| รายการ | ค่า |
|---|---|
| `x-api-key` | `his-mock-gateway-key` |
| `client_id` | `erp-client` |
| `client_secret` | `erp-secret` |
| Token อายุ | 600 วินาที |

ขอ token:

```bash
curl -s -X POST 'http://127.0.0.1:8090/v2/integration/auth/oauth/token' \
  --header 'x-api-key: his-mock-gateway-key' \
  --user 'erp-client:erp-secret' \
  --header 'Content-Type: application/json' \
  --data '{"grant_type":"client_credentials"}'
```

ทดสอบชุดสั้น:

```bash
his-inventory-mock/scripts/smoke.sh
```

## สิ่งที่จำลองแล้ว

ERP เรียก HIS ได้ตามหัวข้อ 4 ของสเปก:

- `PUT /item-master/{itemCode}` และ `PUT /store-master/{storeCode}`
- `POST /transfer-info`, `/exchange-info`, `/goods-receipt-info`
- `GET /stock-balance-info`, `/transaction-info/{transactionId}`

พฤติกรรมที่ใส่ไว้เพื่อทดสอบ:

- ตอบ HTTP 200 และตัดสินผลจาก `status.code`
- กันบันทึกซ้ำด้วย `transaction_id`
- คลังย่อย (`Sub`) มียอดใน HIS, คลังหลักและคลังทำลายไม่ถูกส่งใน stock balance
- หน้าจอจำลองเหตุการณ์ HIS → ERP ได้แก่ ขอสินค้า, โอนคลังย่อย, แลกเปลี่ยน, ทำลาย และจ่ายผู้ป่วย
- จำลอง `status.code = 1999`, HTTP 503 และหน่วงเวลา เพื่อทดสอบการส่งซ้ำ

## ข้อจำกัดของระบบจำลอง

- ใช้ HTTP สำหรับเครื่อง local แทน HTTPS
- รหัสแผนก หน่วยงาน พนักงาน และ `specific_stock` ใช้ชุดตัวอย่างในระบบ ได้แก่ `PHA`, `OPD-PHARM`, `EMP0001`–`EMP0004`, `PHARM`
- Path ที่ HIS เรียก ERP คือ `/vpk/api/v2/his/inventory/transfer`, `/exchange`, `/disposal` และ `/patient-issue`
- ถ้าตั้ง ERP Client ID / Secret ระบบจะขอ Token จาก `POST /vpk/api/v2/his/oauth/token` แล้วส่ง `Authorization: Bearer`
- หน้าจอมีส่วนทดสอบการยืนยันตัวตนกับ ERP ได้แก่ ขอ Token, Client ผิด, `grant_type` ผิด และ `auth-check`
