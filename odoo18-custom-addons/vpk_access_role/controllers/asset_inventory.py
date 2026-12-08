from urllib.parse import quote as url_quote

from odoo import http
from odoo.http import request

from odoo.addons.vpk_asset_inventory.controllers.portal import AssetInventoryPortal

from ..models.role_tools import roles_enforced


class AssetInventoryPortalRbac(AssetInventoryPortal):

    @http.route()
    def asset_inventory_qr_redirect(self, number, count_id=None, **kw):
        if roles_enforced(request.env) and request.env.user._is_public():
            return request.redirect(
                "/web/login?redirect=%s" % url_quote(request.httprequest.full_path)
            )
        return super().asset_inventory_qr_redirect(number, count_id=count_id, **kw)
