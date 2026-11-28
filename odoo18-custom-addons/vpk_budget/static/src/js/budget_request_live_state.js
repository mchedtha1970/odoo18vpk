/** @odoo-module **/

import { onWillUnmount, useEffect } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";

const MODEL = "departmental.budget.request";
const NOTIFICATION_TYPE = "vpk_budget_request_state";

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.props.resModel !== MODEL) {
            return;
        }
        this.vpkBus = useService("bus_service");
        this.vpkNotification = useService("notification");
        this.vpkOnStateChange = this.vpkOnStateChange.bind(this);
        this.vpkBus.subscribe(NOTIFICATION_TYPE, this.vpkOnStateChange);
        onWillUnmount(() => this.vpkBus.unsubscribe(NOTIFICATION_TYPE, this.vpkOnStateChange));
        useEffect(
            (resId) => {
                if (!resId) {
                    return;
                }
                const channel = `vpk_budget_request_${resId}`;
                this.vpkBus.addChannel(channel);
                return () => this.vpkBus.deleteChannel(channel);
            },
            () => [this.model.root.resId]
        );
    },

    async vpkOnStateChange(payload) {
        const record = this.model.root;
        if (payload.id !== record.resId || payload.state === record.data.state) {
            return;
        }
        const selection = record.fields.state?.selection || [];
        const label = selection.find(([value]) => value === payload.state)?.[1];
        payload = { ...payload, state_label: label || payload.state_label };
        if (await record.isDirty()) {
            this.vpkNotification.add(
                _t("%(by)s เปลี่ยนสถานะเป็น \"%(state)s\" แล้ว กรุณาบันทึกหรือทิ้งการแก้ไขก่อน แล้วโหลดหน้าใหม่", {
                    by: payload.by,
                    state: payload.state_label,
                }),
                { type: "warning", sticky: true }
            );
            return;
        }
        await record.load();
        if (payload.uid !== user.userId) {
            this.vpkNotification.add(
                _t("%(by)s เปลี่ยนสถานะเป็น \"%(state)s\"", {
                    by: payload.by,
                    state: payload.state_label,
                }),
                { type: "info" }
            );
        }
    },
});
