from odoo import _, models

from .role_tools import check_role, has_role, must_check, role_error


class DepartmentalBudgetRequest(models.Model):
    _inherit = "departmental.budget.request"

    def action_receive(self):
        check_role(self.env, ("BUD-OFF", "BUD-MGR"), _("รับเรื่องคำของบ"))
        return super().action_receive()

    def action_start_review(self):
        check_role(self.env, ("BUD-OFF", "BUD-MGR"), _("เริ่มพิจารณาคำของบ"))
        return super().action_start_review()

    def action_approve(self):
        check_role(self.env, ("BUD-MGR",), _("อนุมัติคำของบ"))
        return super().action_approve()

    def action_reject(self):
        check_role(self.env, ("BUD-OFF", "BUD-MGR"), _("ตีกลับคำของบ"))
        return super().action_reject()


class BudgetBudget(models.Model):
    _inherit = "budget.budget"

    def action_budget_confirm(self):
        check_role(self.env, ("BUD-OFF", "BUD-MGR"), _("ยืนยันงบประมาณ"))
        return super().action_budget_confirm()

    def action_budget_validate(self):
        check_role(self.env, ("BUD-APP",), _("อนุมัติงบประมาณประจำปี"))
        return super().action_budget_validate()

    def action_budget_done(self):
        check_role(self.env, ("BUD-MGR",), _("ปิดงบประมาณ"))
        return super().action_budget_done()

    def action_budget_draft(self):
        check_role(self.env, ("BUD-MGR",), _("ตั้งงบประมาณกลับเป็นร่าง"))
        return super().action_budget_draft()

    def action_budget_cancel(self):
        check_role(self.env, ("BUD-MGR",), _("ยกเลิกงบประมาณ"))
        return super().action_budget_cancel()


class PurchaseRequest(models.Model):
    _inherit = "purchase.request"

    def action_send_to_procurement(self):
        if must_check(self.env):
            user = self.env.user
            if not has_role(user, "PUR-REQ", "PUR-HEAD", "PUR-MGR"):
                raise role_error(
                    ("PUR-REQ", "PUR-HEAD", "PUR-MGR"),
                    _("ส่งใบขอซื้อให้พัสดุ"),
                )
            # ผู้ขอที่มี PUR-REQ ส่งใบที่ตนเองเปิดได้ หัวหน้าหน่วยงานที่ไม่มี PUR-REQ ส่งใบตนเองไม่ได้
            if (
                not has_role(user, "PUR-REQ", "PUR-MGR")
                and user in self.requested_by
            ):
                raise role_error(
                    ("PUR-HEAD",),
                    _("ส่งใบขอซื้อที่ตนเองเป็นผู้ขอ (ให้หัวหน้าหน่วยงานคนอื่นเป็นผู้ส่ง)"),
                )
        return super().action_send_to_procurement()


class ProcurementAnnualPlan(models.Model):
    _inherit = "procurement.annual.plan"

    def action_approve(self):
        check_role(self.env, ("PUR-MGR",), _("อนุมัติแผนจัดซื้อจัดจ้าง"))
        return super().action_approve()

    def action_close(self):
        check_role(self.env, ("PUR-PLN", "PUR-MGR"), _("ปิดแผนจัดซื้อจัดจ้าง"))
        return super().action_close()

    def action_cancel(self):
        check_role(self.env, ("PUR-MGR",), _("ยกเลิกแผนจัดซื้อจัดจ้าง"))
        return super().action_cancel()

    def action_draft(self):
        check_role(self.env, ("PUR-PLN", "PUR-MGR"), _("ตั้งแผนจัดซื้อจัดจ้างกลับเป็นร่าง"))
        return super().action_draft()


class ProcurementPlanAmendment(models.Model):
    _inherit = "procurement.plan.amendment"

    def action_approve(self):
        check_role(self.env, ("PUR-MGR",), _("อนุมัติการแก้ไขแผน"))
        return super().action_approve()

    def action_reject(self):
        check_role(self.env, ("PUR-MGR",), _("ไม่อนุมัติการแก้ไขแผน"))
        return super().action_reject()


class ProcurementCommitteeAppointment(models.Model):
    _inherit = "procurement.committee.appointment"

    def action_approve(self):
        check_role(self.env, ("PUR-MGR",), _("อนุมัติคำสั่งแต่งตั้งคณะกรรมการ"))
        return super().action_approve()

    def action_cancel(self):
        check_role(self.env, ("PUR-BUY", "PUR-MGR"), _("ยกเลิกคำสั่งแต่งตั้งคณะกรรมการ"))
        return super().action_cancel()


class PurchaseContract(models.Model):
    _inherit = "purchase.contract"

    def action_confirm(self):
        check_role(self.env, ("PUR-BUY", "PUR-MGR"), _("ยืนยันสัญญา"))
        return super().action_confirm()

    def action_done(self):
        check_role(self.env, ("PUR-MGR",), _("ปิดสัญญา"))
        return super().action_done()

    def action_cancel(self):
        check_role(self.env, ("PUR-MGR",), _("ยกเลิกสัญญา"))
        return super().action_cancel()

    def action_draft(self):
        check_role(self.env, ("PUR-MGR",), _("ตั้งสัญญากลับเป็นร่าง"))
        return super().action_draft()


class VendorEvaluation(models.Model):
    _inherit = "vendor.evaluation"

    def action_confirm(self):
        check_role(self.env, ("PUR-BUY", "PUR-MGR"), _("ยืนยันผลประเมินผู้ขาย"))
        return super().action_confirm()

    def action_approve(self):
        check_role(self.env, ("PUR-MGR",), _("อนุมัติผลประเมินผู้ขาย"))
        return super().action_approve()

    def action_cancel(self):
        check_role(self.env, ("PUR-MGR",), _("ยกเลิกผลประเมินผู้ขาย"))
        return super().action_cancel()
