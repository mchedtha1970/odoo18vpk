from odoo import _, models
from odoo.exceptions import AccessError

from .role_tools import check_role, must_check


class AccountMove(models.Model):
    _inherit = "account.move"

    def _vpk_check_own_review(self):
        # The dashboard otherwise approves on behalf of whoever is pending.
        if must_check(self.env) and not self.can_review:
            raise AccessError(
                _("ท่านไม่ใช่ผู้อนุมัติในลำดับปัจจุบันของ %s จึงอนุมัติหรือไม่อนุมัติแทนไม่ได้")
                % self.display_name
            )

    def action_accounting_approve_bill(self):
        check_role(self.env, ("AP-SUP", "ACC-SUP", "ACC-MGR"), _("อนุมัติตั้งเจ้าหนี้"))
        self._vpk_check_own_review()
        return super().action_accounting_approve_bill()

    def action_accounting_reject_bill(self):
        check_role(self.env, ("AP-SUP", "ACC-SUP", "ACC-MGR"), _("ไม่อนุมัติตั้งเจ้าหนี้"))
        self._vpk_check_own_review()
        return super().action_accounting_reject_bill()

    def action_accounting_post_bill(self):
        check_role(self.env, ("AP-SUP", "ACC-SUP", "ACC-MGR"), _("POST ตั้งเจ้าหนี้"))
        return super().action_accounting_post_bill()


class AccountPayment(models.Model):
    _inherit = "account.payment"

    def action_accounting_post_payment(self):
        check_role(self.env, ("ACC-CLK", "ACC-SUP", "FIN-SUP"), _("บันทึกบัญชีรายการจ่ายชำระ"))
        return super().action_accounting_post_payment()


class VpkPaymentVoucher(models.Model):
    _inherit = "vpk.payment.voucher"

    def action_submit(self):
        check_role(self.env, ("FIN-CLK", "AP-CLK", "FIN-SUP"), _("ส่งใบสำคัญจ่าย"))
        return super().action_submit()

    def action_approve(self):
        check_role(self.env, ("FIN-SUP", "FIN-SIGN"), _("อนุมัติใบสำคัญจ่าย"))
        return super().action_approve()

    def action_draft(self):
        check_role(self.env, ("FIN-SUP",), _("ตั้งใบสำคัญจ่ายกลับเป็นร่าง"))
        return super().action_draft()

    def action_cancel(self):
        check_role(self.env, ("FIN-SUP",), _("ยกเลิกใบสำคัญจ่าย"))
        return super().action_cancel()


class GfmisDocument(models.Model):
    _inherit = "gfmis.document"

    def action_approve_request(self):
        check_role(self.env, ("FIN-SUP",), _("อนุมัติขอเบิกและ POST ใบตั้งหนี้ (GFMIS)"))
        return super().action_approve_request()

    def action_approve_pay(self):
        check_role(self.env, ("FIN-SUP", "FIN-SIGN"), _("อนุมัติจ่าย (GFMIS)"))
        return super().action_approve_pay()

    def action_cancel(self):
        check_role(self.env, ("FIN-SUP",), _("ยกเลิกเอกสาร GFMIS"))
        return super().action_cancel()


class VpkBankChequeLeaf(models.Model):
    _inherit = "vpk.bank.cheque.leaf"

    def action_print(self):
        check_role(self.env, ("FIN-CLK", "FIN-SUP"), _("พิมพ์เช็ค"))
        return super().action_print()

    def action_cancel(self):
        check_role(self.env, ("FIN-SUP",), _("ยกเลิกเช็ค"))
        return super().action_cancel()


class VpkDisbursementForm(models.Model):
    _inherit = "vpk.disbursement.form"

    def action_cancel(self):
        check_role(self.env, ("FIN-SUP",), _("ยกเลิกแบบขอเบิก"))
        return super().action_cancel()
