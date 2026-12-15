{
    "name": "VPK Product",
    "version": "18.0.1.5.1",
    "category": "Inventory",
    "summary": "ข้อมูลยา/เวชภัณฑ์ตาม TOR, แถบหมวดหมู่, เปลี่ยนหน่วยวัด, ชื่อซื้อ e-GP",
    "author": "VPK",
    "license": "LGPL-3",
    "depends": [
        "product",
        "stock",
        "stock_account",
        "sale_stock",
        "purchase_stock",
        "purchase_request",
        "purchase_requisition",
    ],
    "data": [
        "data/ir_config_parameter_data.xml",
        "security/ir.model.access.csv",
        "wizard/product_uom_change_wizard_views.xml",
        "views/product_template_views.xml",
        "views/product_category_views.xml",
        "views/purchase_request_views.xml",
        "views/purchase_order_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "vpk_product/static/src/scss/product_category_form.scss",
        ],
    },
    "installable": True,
    "application": False,
}
