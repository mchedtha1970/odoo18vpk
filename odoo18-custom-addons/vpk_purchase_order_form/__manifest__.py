{
    "name": "VPK Purchase Order Form (ใบสั่งซื้อ/สั่งจ้าง)",
    "version": "18.0.1.2.2",
    "category": "Purchases",
    "summary": "QWeb ใบสั่งซื้อ/สั่งจ้าง ตามแบบใบ_PO_VPK",
    "description": """
พิมพ์ใบสั่งซื้อ/สั่งจ้าง ตามรูปแบบเอกสารราชการโรงพยาบาลวชิระภูเก็ต
(ต้นแบบ docs/ใบ_PO_VPK.png)
    """,
    "author": "VPK",
    "license": "LGPL-3",
    "depends": [
        "purchase",
        "purchase_stock",
        "purchase_requisition",
        "purchase_exception",
        "purchase_cancel_reason",
        "purchase_work_acceptance",
        "purchase_request",
        "vpk_purchase_moq",
        "vpk_document_studio_procurement",
        "l10n_th_base_utils",
        "l10n_th_amount_to_text",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/report_paperformat.xml",
        "data/studio_document_type_data.xml",
        "report/purchase_order_form_report.xml",
        "report/purchase_order_form_templates.xml",
        "views/purchase_order_views.xml",
        "views/purchase_request_views.xml",
        "views/res_company_views.xml",
    ],
    "assets": {
        "web.report_assets_common": [
            "vpk_purchase_order_form/static/src/css/po_form_layout.css",
        ],
    },
    "installable": True,
    "application": False,
}
