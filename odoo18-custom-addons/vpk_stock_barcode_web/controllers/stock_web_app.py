# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import os

from odoo import http
from odoo.http import request

WEB_APP_DIR = "vpk_stock_barcode_web/static/stock_app"


class StockBarcodeWebAppController(http.Controller):
    @http.route(
        ["/stock-app", "/stock-app/", "/stock-app/<path:subpath>"],
        type="http",
        auth="none",
        methods=["GET", "HEAD"],
        csrf=False,
        sitemap=False,
    )
    def stock_web_app(self, subpath="", **kwargs):
        if request.httprequest.path == "/stock-app":
            return request.redirect("/stock-app/", code=301, local=True)
        is_index = not subpath or not os.path.splitext(subpath)[1]
        rel = "index.html" if is_index else os.path.normpath(subpath)
        if rel.startswith("..") or os.path.isabs(rel):
            raise request.not_found()
        try:
            stream = http.Stream.from_path(f"{WEB_APP_DIR}/{rel}")
        except (FileNotFoundError, ValueError):
            raise request.not_found() from None
        if rel.endswith(".wasm"):
            stream.mimetype = "application/wasm"
        if is_index:
            stream.max_age = 0
        elif subpath.startswith("_expo/") or subpath.startswith("assets/"):
            stream.immutable = True
        return stream.get_response(content_security_policy=None)
