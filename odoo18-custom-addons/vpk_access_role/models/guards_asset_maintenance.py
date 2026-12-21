from odoo import _, models

from .role_tools import check_role, has_role, must_check, role_error

TECH_STATES = {"assessed", "repairing", "waiting_parts", "repaired"}
DISPATCH_STATES = {"waiting_disposal", "new_request"}
SIGNATURE_ROLES = {
    "chief_signature": ("MNT-DSP", "MNT-MGR"),
    "assignee_signature": ("MNT-TEC", "MNT-DSP"),
    "chief_comment_signature": ("MNT-DSP", "MNT-MGR"),
    "technician_signature": ("MNT-TEC", "MNT-DSP"),
    "repair_done_signature": ("MNT-TEC", "MNT-DSP"),
    "deputy_signature": ("MNT-MGR", "ALL-EXE"),
    "director_signature": ("MNT-MGR", "ALL-EXE"),
    "issuer_signature": ("INV-CLK", "INV-SUP"),
}


class VpkAssetTransfer(models.Model):
    _inherit = "vpk.asset.transfer"

    def action_request(self):
        check_role(self.env, ("AST-CUS", "AST-CLK", "AST-SUP"), _("ส่งขออนุมัติโอนครุภัณฑ์"))
        return super().action_request()

    def action_cancel(self):
        check_role(self.env, ("AST-CUS", "AST-CLK", "AST-SUP"), _("ยกเลิกใบโอนครุภัณฑ์"))
        return super().action_cancel()


class VpkAssetDisposal(models.Model):
    _inherit = "vpk.asset.disposal"

    def action_request(self):
        check_role(self.env, ("AST-CLK", "AST-SUP"), _("ส่งขออนุมัติจำหน่ายครุภัณฑ์"))
        return super().action_request()

    def action_done(self):
        check_role(self.env, ("AST-SUP",), _("ตัดจำหน่ายครุภัณฑ์และบันทึกบัญชี"))
        user = self.env.user
        if (
            not self.env.is_superuser()
            and has_role(user, "AST-SUP")
            and not user.has_group("account.group_account_user")
        ):
            # AST-SUP no longer carries accounting rights, but the removal wizard needs them.
            return super(VpkAssetDisposal, self.sudo()).action_done()
        return super().action_done()

    def action_cancel(self):
        check_role(self.env, ("AST-SUP",), _("ยกเลิกใบจำหน่ายครุภัณฑ์"))
        return super().action_cancel()


class VpkAssetInventoryCount(models.Model):
    _inherit = "vpk.asset.inventory.count"

    def action_open(self):
        check_role(self.env, ("AST-CLK", "AST-SUP"), _("เปิดรอบตรวจนับครุภัณฑ์"))
        return super().action_open()

    def action_done(self):
        check_role(self.env, ("AST-SUP",), _("ปิดรอบตรวจนับครุภัณฑ์"))
        return super().action_done()

    def action_cancel(self):
        check_role(self.env, ("AST-SUP",), _("ยกเลิกรอบตรวจนับครุภัณฑ์"))
        return super().action_cancel()


class MaintenanceRequest(models.Model):
    _inherit = "maintenance.request"

    def _vpk_check_maintenance_write(self, vals):
        if not must_check(self.env):
            return
        user = self.env.user
        state = vals.get("sub_state")
        returning = (
            state == "repairing"
            and self
            and all(req.sub_state == "repaired" and not req.handover_accepted for req in self)
        )
        if returning:
            pass
        elif state in TECH_STATES or ("stage_id" in vals and not state):
            codes = ("MNT-TEC", "MNT-DSP", "MNT-MGR", "MNT-PLN")
            allowed = has_role(user, *codes)
            if (
                not allowed
                and self.env.context.get("vpk_maintenance_app")
                and user.has_group("maintenance.group_equipment_manager")
            ):
                allowed = True
            if not allowed:
                raise role_error(codes, _("เปลี่ยนสถานะงานซ่อม"))
        elif state in DISPATCH_STATES and any(
            req.create_uid != user and req.sub_state != state for req in self
        ):
            codes = ("MNT-DSP", "MNT-MGR")
            if not has_role(user, *codes):
                raise role_error(codes, _("เปลี่ยนสถานะงานซ่อม"))
        for field_name, codes in SIGNATURE_ROLES.items():
            if vals.get(field_name) and not has_role(user, *codes):
                label = self._fields[field_name].string
                raise role_error(codes, _("ลง%s", label))

    def write(self, vals):
        self._vpk_check_maintenance_write(vals)
        return super().write(vals)

    def action_create_parts_issue(self):
        check_role(self.env, ("MNT-TEC", "MNT-DSP"), _("เบิกอะไหล่"))
        return super().action_create_parts_issue()

    def action_create_outsource_pr(self):
        check_role(self.env, ("MNT-DSP", "MNT-MGR"), _("เปิดใบขอจ้างซ่อมภายนอก"))
        return super().action_create_outsource_pr()

    def action_open_asset_dispose(self):
        check_role(self.env, ("MNT-DSP", "MNT-MGR"), _("แจ้งรอจำหน่ายครุภัณฑ์"))
        return super().action_open_asset_dispose()
