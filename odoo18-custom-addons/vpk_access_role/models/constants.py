BOOTSTRAP_PARAM = "vpk_access_role.bootstrap_all_roles"
ENFORCE_PARAM = "vpk_access_role.enforce_roles"
SOD_PARAM = "vpk_access_role.sod_mode"

# (code, name, category) — category keys match ir.module.category ids in rbac_groups.xml
ROLES = (
    ("BUD-REQ", "ผู้จัดทำคำของบหน่วยงาน", "bud"),
    ("BUD-OFF", "เจ้าหน้าที่งบประมาณ", "bud"),
    ("BUD-MGR", "หัวหน้างานงบประมาณ", "bud"),
    ("BUD-APP", "ผู้อนุมัติงบประมาณประจำปี", "bud"),
    ("BUD-VIEW", "ผู้ดูงบประมาณ", "bud"),
    ("PUR-REQ", "ผู้ขอซื้อ/ขอจ้าง", "pur"),
    ("PUR-HEAD", "หัวหน้าหน่วยงานผู้ขอ", "pur"),
    ("PUR-PLN", "เจ้าหน้าที่แผนจัดซื้อจัดจ้าง", "pur"),
    ("PUR-BUY", "เจ้าหน้าที่จัดซื้อ", "pur"),
    ("PUR-ADM", "เจ้าหน้าที่ admin จัดซื้อ", "pur"),
    ("PUR-VND", "ผู้ดูแลทะเบียนผู้ขาย", "pur"),
    ("PUR-MGR", "หัวหน้าเจ้าหน้าที่", "pur"),
    ("PUR-INSP", "คณะกรรมการตรวจรับ", "pur"),
    ("INV-REQ", "ผู้เบิก/คลังย่อยหน่วยงาน", "inv"),
    ("INV-CLK", "เจ้าหน้าที่คลัง", "inv"),
    ("INV-QC", "ผู้ตรวจคุณภาพสินค้ารับเข้า", "inv"),
    ("INV-CNT", "ผู้ตรวจนับสต็อก", "inv"),
    ("INV-SUP", "หัวหน้าคลัง", "inv"),
    ("INV-MST", "ผู้ดูแลข้อมูลสินค้า", "inv"),
    ("INV-NARC", "ผู้ดูแลคลังยาเสพติด/ยาความเสี่ยงสูง", "inv"),
    ("INV-HIS", "เภสัชกรผ่านรายการ HIS", "inv"),
    ("AP-CLK", "เจ้าหน้าที่เจ้าหนี้", "ap"),
    ("AP-SUP", "หัวหน้างานเจ้าหนี้", "ap"),
    ("AP-VIEW", "ผู้ดูข้อมูลเจ้าหนี้", "ap"),
    ("FIN-RCV", "เจ้าหน้าที่รับเงินและนำส่งเงิน", "fin"),
    ("FIN-CLK", "เจ้าหน้าที่การเงิน (จ่าย)", "fin"),
    ("FIN-SUP", "หัวหน้างานการเงิน", "fin"),
    ("FIN-SIGN", "ผู้มีอำนาจลงนามจ่าย", "fin"),
    ("FIN-VIEW", "ผู้ดูข้อมูลการเงิน", "fin"),
    ("ACC-CLK", "เจ้าหน้าที่บัญชี", "acc"),
    ("ACC-TAX", "เจ้าหน้าที่ภาษี", "acc"),
    ("ACC-SUP", "หัวหน้างานบัญชี", "acc"),
    ("ACC-MGR", "หัวหน้ากลุ่มงานบัญชี", "acc"),
    ("ACC-VIEW", "ผู้ดูข้อมูลบัญชี", "acc"),
    ("AST-CUS", "ผู้ครอบครองครุภัณฑ์ (หน่วยงาน)", "ast"),
    ("AST-CLK", "เจ้าหน้าที่ทะเบียนทรัพย์สิน", "ast"),
    ("AST-SUP", "หัวหน้างานทรัพย์สิน", "ast"),
    ("MNT-REQ", "ผู้แจ้งซ่อม", "mnt"),
    ("MNT-TEC", "ช่างซ่อมบำรุง", "mnt"),
    ("MNT-DSP", "หัวหน้าหน่วยช่าง (ผู้จ่ายงาน)", "mnt"),
    ("MNT-PLN", "ผู้ดูแลทะเบียนเครื่องมือและแผน PM", "mnt"),
    ("MNT-MGR", "ผู้อนุมัติงานซ่อม (รองผู้อำนวยการ)", "mnt"),
    ("SYS-ADM", "ผู้ดูแลบัญชีผู้ใช้", "sys"),
    ("SYS-SEC", "ผู้ดูแลสิทธิ์", "sys"),
    ("SYS-CFG", "ผู้ตั้งค่าระบบ", "sys"),
    ("SYS-INT", "ผู้ดูแลการเชื่อมต่อระบบ", "sys"),
    ("SYS-AUD", "ผู้ตรวจ Log", "sys"),
    ("SYS-SUPER", "Super Admin", "sys"),
    ("ALL-EXE", "ผู้บริหาร", "all"),
    ("ALL-SCR", "เลขานุการผู้อำนวยการ", "all"),
    ("ALL-AUD", "ผู้ตรวจสอบภายใน", "all"),
)

ROLE_NAMES = {code: name for code, name, _cat in ROLES}

# Pairs one user may not hold together (role-design.md section 6).
SOD_PAIRS = (
    ("PUR-BUY", "PUR-VND", "แก้บัญชีธนาคารผู้ขายแล้วออกใบสั่งซื้อให้เอง"),
    ("PUR-BUY", "INV-CLK", "สั่งซื้อและรับของเข้าคลังเอง"),
    ("PUR-BUY", "AP-CLK", "สั่งซื้อและตั้งหนี้เอง"),
    ("PUR-VND", "FIN-CLK", "แก้บัญชีธนาคารผู้ขายแล้วโอนเงินเอง"),
    ("AP-CLK", "FIN-CLK", "ตั้งหนี้และจ่ายเงินเอง"),
    ("FIN-CLK", "ACC-CLK", "ทำจ่ายแล้วบันทึกบัญชีจ่ายเอง"),
    ("FIN-RCV", "FIN-SUP", "รับเงินและตรวจบัญชีคุมเงินฝากเอง"),
    ("INV-CLK", "INV-QC", "รับสินค้าและตรวจคุณภาพของตนเอง"),
    ("INV-CLK", "INV-CNT", "จ่ายของแล้วตรวจนับเอง"),
    ("MNT-TEC", "INV-CLK", "เบิกอะไหล่แล้วจ่ายอะไหล่ให้ตนเอง"),
    ("AST-CLK", "AST-SUP", "จัดทำใบจำหน่ายแล้วอนุมัติและตัดจำหน่ายเอง"),
    ("ACC-CLK", "ACC-SUP", "บันทึกและผ่านรายการสมุดรายวันเอง"),
    ("BUD-OFF", "BUD-MGR", "รับเรื่อง จัดสรร และอนุมัติคำของบเอง"),
    ("BUD-OFF", "AP-CLK", "จัดสรรงบแล้วตั้งหนี้เอง"),
    ("BUD-OFF", "FIN-CLK", "จัดสรรงบแล้วจ่ายเงินเอง"),
    ("SYS-ADM", "SYS-SEC", "สร้างผู้ใช้และให้สิทธิ์เอง"),
)

# SYS-CFG and SYS-SUPER may not hold any of these (SoD rule 19).
SOD_SYSTEM_ROLES = ("SYS-CFG", "SYS-SUPER")
SOD_NON_TRANSACTION = ("BUD-VIEW", "AP-VIEW", "FIN-VIEW", "ACC-VIEW", "MNT-REQ")


def role_xmlid(code):
    return "vpk_access_role.group_role_" + code.lower().replace("-", "_")
