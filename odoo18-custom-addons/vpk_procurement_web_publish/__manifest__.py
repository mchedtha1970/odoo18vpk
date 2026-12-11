# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

{
    "name": "VPK Procurement Web Publish",
    "version": "18.0.1.0.0",
    "category": "Purchases",
    "summary": "ส่งประกาศจัดซื้อจัดจ้างจาก ERP ขึ้นเว็บไซต์โรงพยาบาล (ERP Procurement API 1.1)",
    "author": "VPK",
    "license": "LGPL-3",
    "depends": [
        "mail",
        "vpk_purchase_agreement_egp",
        "vpk_ebidding",
    ],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/procurement_web_security.xml",
        "security/ir.model.access.csv",
        "data/ir_config_parameter_data.xml",
        "data/ir_cron_data.xml",
        "data/procurement_web_method_map_data.xml",
        "wizard/procurement_web_withdraw_views.xml",
        "views/procurement_web_announcement_views.xml",
        "views/procurement_web_method_map_views.xml",
        "views/procurement_web_log_views.xml",
        "views/res_config_settings_views.xml",
        "views/purchase_requisition_views.xml",
        "views/winner_announcement_views.xml",
        "views/ebidding_plan_line_views.xml",
        "views/menu_views.xml",
    ],
    "installable": True,
    "application": False,
}
