{
    "name": "VPK Committee Appointment - แต่งตั้งคณะกรรมการซื้อจ้าง",
    "version": "18.0.1.4.5",
    "category": "Purchases",
    "summary": "เอกสารขออนุมัติแต่งตั้งคณะกรรมการกำหนดคุณลักษณะและราคากลาง / จัดซื้อจัดจ้าง / ตรวจรับ + อีเมลแจ้งเมื่ออนุมัติ",
    "depends": [
        "purchase_request",
        "l10n_th_gov_purchase_request",
        "mail",
        "bus",
        "hr",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/mail_template_data.xml",
        "views/committee_appointment_views.xml",
        "views/committee_select_wizard_views.xml",
        "views/committee_confirm_wizard_views.xml",
        "views/purchase_request_views.xml",
        "views/menu_views.xml",
        "report/committee_appointment_report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "vpk_committee_appointment/static/src/scss/committee_reply_only.scss",
            "vpk_committee_appointment/static/src/js/committee_confirm_live_state.js",
        ],
    },
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
