# Copyright 2026 VPK
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields, models


class DocumentStudioSendWizard(models.TransientModel):
    _name = "vpk.document.studio.send.wizard"
    _description = "ส่งเอกสารเพื่อลงนาม"

    document_id = fields.Many2one(
        comodel_name="vpk.document.studio.document",
        string="เอกสาร",
        required=True,
        readonly=True,
    )
    sign_method = fields.Selection(
        selection=[
            ("system", "ลงนามในระบบ (ส่งเข้ากล่องผู้อนุมัติ)"),
            ("paper", "ลงนามบนเอกสารกระดาษ"),
        ],
        string="วิธีลงนาม",
        default="system",
        required=True,
    )

    def action_confirm(self):
        self.ensure_one()
        if self.sign_method == "paper":
            self.document_id.action_send_for_paper_signature()
        else:
            self.document_id.action_send_for_signature()
        return {"type": "ir.actions.act_window_close"}


class DocumentStudioPaperSignWizard(models.TransientModel):
    _name = "vpk.document.studio.paper.sign.wizard"
    _description = "บันทึกว่าลงนามบนเอกสารกระดาษแล้ว"

    document_id = fields.Many2one(
        comodel_name="vpk.document.studio.document",
        string="เอกสาร",
        required=True,
        readonly=True,
    )
    signed_file = fields.Binary(string="ไฟล์สแกนที่ลงนามแล้ว (PDF)", required=True)
    signed_filename = fields.Char(string="ชื่อไฟล์")
    note = fields.Char(string="หมายเหตุ")

    def action_confirm(self):
        self.ensure_one()
        self.document_id.action_mark_paper_signed(
            self.signed_file, self.signed_filename, self.note
        )
        return {"type": "ir.actions.act_window_close"}
