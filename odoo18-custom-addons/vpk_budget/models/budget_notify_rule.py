from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

REQUEST_STATES = [
    ("draft", "กลับเป็นร่าง"),
    ("submitted", "ส่งหน่วยงบประมาณ"),
    ("received", "หน่วยงบรับเรื่อง"),
    ("review", "อยู่ระหว่างพิจารณา"),
    ("approved", "อนุมัติ"),
    ("rejected", "ไม่อนุมัติ"),
]

MESSAGE_PLACEHOLDERS = ("sender", "name", "dept", "amount", "requester", "state")


class _SafeDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


class VpkBudgetNotifyRule(models.Model):
    _name = "vpk.budget.notify.rule"
    _description = "กฎการแจ้งเตือนคำของบ"
    _order = "sequence, id"

    name = fields.Char(string="ชื่อกฎ", required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    state_to = fields.Selection(
        REQUEST_STATES,
        string="เมื่อเอกสารเปลี่ยนเป็น",
        required=True,
        help="กฎจะทำงานทันทีหลังปุ่มที่เปลี่ยนสถานะเอกสารเป็นค่านี้ถูกกด",
    )
    notify_requester = fields.Boolean(string="แจ้งผู้ขอ (ต้นทาง)")
    notify_budget_unit = fields.Boolean(string="แจ้งหน่วยงบประมาณ")
    group_ids = fields.Many2many(
        "res.groups",
        "vpk_budget_notify_rule_group_rel",
        "rule_id",
        "group_id",
        string="แจ้งกลุ่มผู้ใช้",
    )
    user_ids = fields.Many2many(
        "res.users",
        "vpk_budget_notify_rule_user_rel",
        "rule_id",
        "user_id",
        string="แจ้งผู้ใช้",
        domain=[("share", "=", False)],
    )
    exclude_sender = fields.Boolean(
        string="ไม่แจ้งคนที่กดปุ่ม",
        default=True,
    )
    title = fields.Char(string="หัวข้อการแจ้งเตือน", required=True)
    message = fields.Text(
        string="ข้อความ",
        required=True,
        help="ใช้ตัวแปรได้: {sender} คนที่กดปุ่ม, {name} เลขที่เอกสาร, {dept} หน่วยงาน, "
        "{amount} ยอดขอ, {requester} ผู้ขอ, {state} สถานะใหม่",
    )
    notification_type = fields.Selection(
        [
            ("info", "ข้อมูล (ฟ้า)"),
            ("success", "สำเร็จ (เขียว)"),
            ("warning", "เตือน (เหลือง)"),
            ("danger", "สำคัญ (แดง)"),
        ],
        string="สีการแจ้งเตือน",
        default="info",
        required=True,
    )
    create_activity = fields.Boolean(
        string="สร้างกิจกรรมค้างให้ผู้รับ",
        help="ผู้รับที่ไม่ได้ออนไลน์ตอนนั้นจะเห็นกิจกรรมค้างที่ไอคอนนาฬิกา",
    )
    close_activity_rule_ids = fields.Many2many(
        "vpk.budget.notify.rule",
        "vpk_budget_notify_rule_close_rel",
        "rule_id",
        "close_rule_id",
        string="ปิดกิจกรรมของกฎ",
        help="เมื่อกฎนี้ทำงาน ให้ปิดกิจกรรมค้างของเอกสารที่สร้างจากกฎที่เลือก",
    )

    @api.constrains("message", "title")
    def _check_placeholders(self):
        for rule in self:
            for text in (rule.title or "", rule.message or ""):
                try:
                    text.format_map(_SafeDict())
                except (ValueError, IndexError) as error:
                    raise ValidationError(
                        _("รูปแบบตัวแปรในข้อความไม่ถูกต้อง: %s") % error
                    ) from error

    def _recipients(self, request):
        self.ensure_one()
        users = self.env["res.users"]
        if self.notify_requester:
            users |= request.requester_id
        if self.notify_budget_unit:
            group = self.env.ref(
                "vpk_budget.group_budget_request_budget_unit", raise_if_not_found=False
            )
            if group:
                users |= group.sudo().users
        users |= self.sudo().group_ids.users
        users |= self.sudo().user_ids
        users = users.filtered(lambda user: user.active and not user.share)
        if self.exclude_sender:
            users -= self.env.user
        return users

    def _render(self, text, request):
        state_labels = dict(REQUEST_STATES)
        values = _SafeDict(
            sender=self.env.user.name,
            name=request.name or "",
            dept=request.analytic_account_id.display_name or "",
            amount="{:,.2f}".format(request.total_amount or 0.0),
            requester=request.requester_id.name or "",
            state=state_labels.get(request.state, request.state or ""),
        )
        return (text or "").format_map(values)

    def _apply(self, request):
        self.ensure_one()
        if self.close_activity_rule_ids:
            request.sudo().activity_ids.filtered(
                lambda act: act.vpk_budget_notify_rule_id in self.close_activity_rule_ids
            ).action_feedback(feedback=_("ดำเนินการโดย %s") % self.env.user.name)

        users = self._recipients(request)
        if not users:
            return
        title = self._render(self.title, request)
        message = self._render(self.message, request)
        for user in users:
            if self.create_activity:
                activity = request.sudo().with_context(
                    mail_activity_quick_update=True
                ).activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=title,
                    note=message,
                    user_id=user.id,
                )
                activity.vpk_budget_notify_rule_id = self.id
            user.sudo()._bus_send(
                "vpk_budget_request_notify",
                {
                    "title": title,
                    "message": message,
                    "type": self.notification_type,
                    "res_id": request.id,
                    "res_model": request._name,
                },
            )

    @api.model
    def _run_for_requests(self, requests):
        if not requests:
            return
        rules = self.sudo().search([("state_to", "in", list(set(requests.mapped("state"))))])
        for request in requests:
            for rule in rules.filtered(lambda r: r.state_to == request.state):
                rule._apply(request)


class MailActivity(models.Model):
    _inherit = "mail.activity"

    vpk_budget_notify_rule_id = fields.Many2one(
        "vpk.budget.notify.rule",
        string="กฎแจ้งเตือนคำของบ",
        index="btree_not_null",
        ondelete="set null",
    )
