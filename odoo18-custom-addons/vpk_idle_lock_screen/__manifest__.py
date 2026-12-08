{
    "name": "VPK Idle Lock Screen",
    "version": "18.0.1.0.5",
    "category": "Hidden/Tools",
    "summary": "ล็อกหน้าจอหลังไม่ใช้งาน และปลดล็อกด้วยรหัสผ่านเพื่อกลับหน้าเดิม",
    "author": "VPK",
    "license": "LGPL-3",
    "depends": ["web", "base_setup"],
    "data": [
        "data/ir_config_parameter.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "vpk_idle_lock_screen/static/src/scss/idle_lock.scss",
            "vpk_idle_lock_screen/static/src/js/idle_lock.js",
        ],
    },
    "installable": True,
    "application": False,
}
