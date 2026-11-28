# การมอบกลุ่ม ขอบเขตข้อมูล และการนำไปใช้

บทบาทและรหัสอ้างอิงอยู่ที่ [README.md](README.md)
สิทธิ์รายฟังก์ชันอยู่ที่ [matrix.md](matrix.md)

## 1. การมอบกลุ่มที่มีอยู่แล้ว

มอบเฉพาะ Group บทบาท ผู้ใช้ไม่ต้องถูกใส่กลุ่มเทคนิคทีละรายการ
เมื่อสร้าง Group บทบาท ให้สืบทอดกลุ่มด้านล่างเท่าที่ตรงหน้าที่

| บทบาท | กลุ่มที่มีในระบบวันนี้ที่ควรสืบทอด | ข้อจำกัด |
|---|---|---|
| DEP | `vpk_budget.group_budget_request_department_user`, `purchase_request.group_purchase_request_user`, `vpk_asset_inventory.group_asset_inventory_user`, `vpk_asset_transfer.group_asset_transfer_user`, `vpk_asset_transfer.group_asset_transfer_receiver` | ต้องมี record rule รายหน่วยงาน กลุ่มใบขอซื้อและกลุ่มโอนวันนี้ยังเห็นกว้างกว่าหน่วยงานตนเอง และกลุ่มโอนสืบทอดสิทธิ์บัญชีซึ่งห้ามลอกมาทั้งก้อน |
| BUD | `vpk_budget.group_budget_request_budget_unit`, `vpk_budget.group_vpk_budget_user` | ไม่สืบทอด `group_vpk_budget_manager` ทั้งก้อน เพราะกลุ่มนั้นดึงสิทธิ์บัญชีไปด้วย |
| PUR | `vpk_tier_validation.group_vpk_procurement_officer`, `purchase.group_purchase_user`, `vpk_vendor_security.group_vendor_editor` | ไม่ให้ `purchase.group_purchase_manager` เป็นค่าเริ่มต้นของเจ้าหน้าที่ทุกคน และไม่สืบทอด `stock.group_stock_user` |
| WH | `stock.group_stock_user`, `vpk_stock_qc.group_qc_user`, `vpk_maintenance.group_stock_receipt_validator` | `group_stock_receipt_canceller` ให้เฉพาะหัวหน้าคลัง ผู้จัดการคลัง (`stock.group_stock_manager`) ให้เฉพาะคนที่ตั้งค่าคลังและตำแหน่งที่เก็บ |
| AST | `vpk_asset_inventory.group_asset_inventory_officer`, `vpk_asset_transfer.group_asset_transfer_user`, `vpk_asset_disposal.group_asset_disposal_user` | กลุ่มโอนและจำหน่ายวันนี้สืบทอด `account.group_account_user` ซึ่งกว้างกว่างานทรัพย์สิน ตอนสร้างบทบาทใหม่อย่าลอกการสืบทอดนี้ |
| MNT | สิทธิ์งานซ่อมและเบิกอะไหล่ของ `vpk_maintenance` | ไม่ใส่ `group_stock_receipt_canceller` ให้ช่างทุกคน สิทธิ์ยกเลิกการรับสินค้าอยู่ที่หัวหน้าคลัง |
| AP | `account.group_account_invoice` เฉพาะเมนูเจ้าหนี้และตั้งหนี้ | วันนี้กลุ่มนี้เปิดเมนูการเงินและบัญชีบางส่วนร่วมกัน เมทริกซ์นี้คือเป้าหมายที่จะแยกเมนูภายหลัง |
| FIN | `vpk_disbursement_form.group_disbursement_form_user`, `vpk_gfmis.group_gfmis_user` | ผู้จัดการใบขอเบิก (`group_disbursement_form_manager`) ให้เฉพาะหัวหน้าการเงิน |
| ACC | `account.group_account_user`, `vpk_hr_payroll_api.group_hr_payroll_accountant`, `vpk_his_api.group_his_accountant` | `account.group_account_manager` ให้เฉพาะหัวหน้าบัญชีที่ปิดงวดและแก้ผังบัญชี |

กลุ่มต่อไปนี้เป็นกลุ่มเทคนิคหรือกลุ่มผู้อนุมัติรายเอกสาร **ไม่มอบเป็นบทบาทหน่วยงาน**

- `vpk_tier_validation.group_vpk_pr_confirm` ระบบใช้เมื่อใบขอซื้ออนุมัติครบ
- `vpk_asset_transfer.group_asset_transfer_approver` และ `vpk_asset_disposal.group_asset_disposal_approver` ใส่เฉพาะคนที่อยู่ในลำดับอนุมัติ
- `vpk_vendor_security.group_vendor_admin` ลบผู้ขายได้ ใช้เฉพาะผู้ดูแลข้อมูลหลัก
- `base.group_system` ผู้ดูแลระบบ

## 2. ขอบเขตข้อมูล

| บทบาท | กฎข้อมูล |
|---|---|
| DEP | เห็นคำของบ ใบขอซื้อ ครุภัณฑ์ ใบแจ้งซ่อม และการรับโอนสินค้าที่หน่วยงานหรือบัญชีวิเคราะห์ตรงกับหน่วยงานของตน |
| BUD, PUR, WH, AST, MNT, AP, FIN, ACC | เห็นเอกสารทั้งองค์กรในโมดูลของตน |
| ทุกบทบาท | จำกัดบริษัทตามบริษัทที่ผู้ใช้มีสิทธิ์อยู่แล้ว |

การสังกัดหน่วยงานอยู่ที่ข้อมูลผู้ใช้หรือพนักงาน ไม่ได้อยู่ที่ Group
ย้ายหน่วยงานแล้วไม่ต้องเปลี่ยน Group ถ้าหน้าที่ยังเหมือนเดิม

## 3. การแบ่งหน้าที่ที่ต้องคงไว้

- คนเปิดใบขอซื้อ ไม่ใช่คนออกใบสั่งซื้อ
- คนออกใบสั่งซื้อ (PUR) ไม่ใช่คนรับสินค้าเข้าคลัง (WH)
- คนจัดสรรงบ ไม่ใช่คนตั้งหนี้หรือคนจ่ายเงิน
- คนตั้งหนี้ (AP) ไม่ใช่คนจ่ายเงิน (FIN)
- คนจ่ายเงิน (FIN) ไม่ใช่คนลงบัญชีและคนอนุมัติใบตั้งหนี้ (ACC)
- คนจัดทำใบจำหน่ายสินทรัพย์ ไม่ใช่คนอนุมัติใบจำหน่าย
- หัวหน้าบัญชีเท่านั้นที่ปิดงวดและแก้ผังบัญชี
- หัวหน้าคลังเท่านั้นที่ยกเลิกการรับสินค้า

## 4. สิ่งที่อยู่นอกเมทริกซ์ชุดนี้

- ผู้ขายภายนอกใช้พอร์ทัล (`base.group_portal`) ไม่ใช้เก้าบทบาทนี้
- เภสัชที่ผ่านรายการตัดสต็อกจาก HIS ใช้ `vpk_his_api.group_his_pharmacist` เป็นบทบาทเฉพาะ
- โลเคชันยาเสพติดใช้ `vpk_stock_location.group_narcotic_location` เพิ่มจากบทบาทคลังสินค้าเมื่อได้รับมอบหมาย
- คณะกรรมการตรวจรับเป็นผู้ใช้ที่ถูกระบุในเอกสาร ไม่ใช่ Group ประจำหน่วยงาน

## 5. ลำดับนำไปใช้

1. ใช้เก้า Group ในโมดูล `vpk_access_role` เป็นชุดที่เลือกให้ผู้ใช้ หัวหน้าคลัง หัวหน้าการเงิน และหัวหน้าบัญชีเป็นกลุ่มเพิ่มเฉพาะคนที่ได้รับมอบหมาย
2. ผูกเมนูและ access right เข้ากับ Group บทบาท ไม่ผูกเพิ่มที่ผู้ใช้รายคน
3. record rule ของ DEP สำหรับคำของบและใบขอซื้ออยู่ใน `vpk_access_role` แล้ว ขอบเขตโอนสินค้า งานซ่อม และครุภัณฑ์ยังต้องผูกเมนูก่อนเปิดใช้กับหน่วยงานจริง
4. ค่อยแยกเมนูที่วันนี้ยังใช้ `account.group_account_invoice` ร่วมกัน ให้ตรงคอลัมน์ AP, FIN และ ACC ใน [matrix.md](matrix.md)
5. ย้ายเมนูคลังที่วันนี้ผูกกับ `stock.group_stock_user` ไปที่กลุ่มคลังสินค้า และไม่มอบกลุ่มนี้ให้พัสดุและจัดซื้อ
