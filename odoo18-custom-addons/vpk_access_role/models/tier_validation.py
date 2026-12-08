from odoo import _, models
from odoo.exceptions import AccessError, UserError

from .constants import ROLE_NAMES
from .role_tools import has_role, must_check

# Who may sit in an approval chain, by document model (role-design.md section 5).
APPROVER_ROLES = {
    "purchase.request": ("PUR-HEAD", "PUR-MGR"),
    "purchase.order": ("PUR-MGR", "ALL-EXE"),
    "account.move": ("AP-SUP", "ACC-SUP", "ACC-MGR"),
    "account.payment": ("FIN-SUP", "FIN-SIGN"),
    "vpk.asset.transfer": ("AST-SUP", "ALL-EXE"),
    "vpk.asset.disposal": ("AST-SUP", "ACC-MGR", "ALL-EXE"),
}
# Official / Document Studio documents are signed by whoever prepares them (e.g. the inspection
# committee chairman prepares and signs the inspection report).
SELF_APPROVAL_ALLOWED = ("vpk.official.document", "vpk.document.studio.document")


def _roles_text(codes):
    return ", ".join(f"{code} {ROLE_NAMES.get(code, '')}" for code in codes)


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    def _vpk_check_approver_eligibility(self):
        if not must_check(self.env):
            return
        for rec in self:
            lines = rec.vpk_approver_line_ids.filtered("user_id")
            codes = APPROVER_ROLES.get(rec._name)
            for line in lines:
                approver = line.user_id
                if rec._name not in SELF_APPROVAL_ALLOWED and approver == rec.create_uid:
                    raise UserError(
                        _("%(user)s เป็นผู้จัดทำ %(doc)s จึงเป็นผู้อนุมัติเอกสารของตนเองไม่ได้",
                          user=approver.name, doc=rec.display_name)
                    )
                if codes and not has_role(approver, *codes, "SYS-SUPER"):
                    raise UserError(
                        _("%(user)s ไม่มีบทบาทที่อนุมัติ %(doc)s ได้ ต้องมีบทบาท: %(roles)s",
                          user=approver.name, doc=rec.display_name, roles=_roles_text(codes))
                    )

    def _vpk_check_approver_table(self):
        res = super()._vpk_check_approver_table()
        self._vpk_check_approver_eligibility()
        return res

    def _vpk_check_reviewer(self):
        if not must_check(self.env):
            return
        user = self.env.user
        for rec in self:
            if rec._name not in SELF_APPROVAL_ALLOWED and rec.create_uid == user:
                raise AccessError(
                    _("ผู้จัดทำเอกสาร %s อนุมัติหรือไม่อนุมัติเอกสารของตนเองไม่ได้") % rec.display_name
                )
            codes = APPROVER_ROLES.get(rec._name)
            if codes and not has_role(user, *codes):
                raise AccessError(
                    _("อนุมัติ %(doc)s ได้เฉพาะผู้มีบทบาท: %(roles)s",
                      doc=rec.display_name, roles=_roles_text(codes))
                )

    def validate_tier(self):
        self._vpk_check_reviewer()
        return super().validate_tier()

    def reject_tier(self):
        self._vpk_check_reviewer()
        return super().reject_tier()
