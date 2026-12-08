from odoo import _, models

from .role_tools import check_role, has_role, must_check, role_error

PICKING_ROLES = ("INV-CLK", "INV-SUP", "INV-NARC", "INV-HIS")


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _vpk_check_validate_role(self):
        if not must_check(self.env):
            return
        user = self.env.user
        if has_role(user, *PICKING_ROLES):
            return
        if has_role(user, "INV-REQ"):
            own = self.env["stock.location"].search(
                [("id", "child_of", user.vpk_stock_location_ids.ids)]
            )
            if all(
                picking.picking_type_code == "internal" and picking.location_dest_id in own
                for picking in self
            ):
                return
        raise role_error(PICKING_ROLES, _("ยืนยันการรับ/จ่ายสินค้า"))

    def button_validate(self):
        self._vpk_check_validate_role()
        return super().button_validate()

    def action_cancel(self):
        check_role(self.env, ("INV-SUP",), _("ยกเลิกใบโอนสินค้า"))
        return super().action_cancel()


class StockQuant(models.Model):
    _inherit = "stock.quant"

    def action_apply_inventory(self):
        check_role(self.env, ("INV-SUP",), _("นำผลตรวจนับไปปรับยอดคงคลัง"))
        return super().action_apply_inventory()


class StockQuantCountSheet(models.Model):
    _inherit = "stock.quant.count.sheet"

    def action_close(self):
        check_role(self.env, ("INV-CNT", "INV-SUP"), _("ปิดใบนับสต็อก"))
        return super().action_close()


class VpkHisBatch(models.Model):
    _inherit = "vpk.his.batch"

    def action_cancel(self):
        check_role(self.env, ("INV-SUP", "ACC-SUP", "ACC-MGR"), _("ยกเลิกชุดรายการ HIS"))
        return super().action_cancel()
