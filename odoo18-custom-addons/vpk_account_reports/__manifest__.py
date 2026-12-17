# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
{
    "name": "VPK รายงานบัญชี",
    "version": "18.0.1.0.1",
    "category": "Accounting/Accounting",
    "summary": "รวบรวมแบบพิมพ์รายงานบัญชีของโรงพยาบาล เช่น ใบสำคัญการลงบัญชี",
    "description": """
รายงานบัญชี VPK
================
โมดูลรวมแบบพิมพ์ทางบัญชีของโรงพยาบาลวชิระภูเก็ต

* ใบสำคัญการลงบัญชี จากหน้ารายการสมุดรายวัน และจากบิลเจ้าหนี้/ใบลดหนี้
    """,
    "author": "VPK",
    "license": "LGPL-3",
    "depends": ["account"],
    "data": [
        "report/journal_voucher_report.xml",
        "views/account_move_views.xml",
    ],
    "installable": True,
    "application": False,
}
