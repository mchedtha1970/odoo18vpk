/** @odoo-module **/

import { onWillUnmount, useEffect } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";

const MODEL = "purchase.request";
const NOTIFICATION_TYPE = "vpk_committee_confirm_state";

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.props.resModel !== MODEL) {
            return;
        }
        this.vpkCommitteeBus = useService("bus_service");
        this.vpkCommitteeNotification = useService("notification");
        this.vpkOnCommitteeConfirm = this.vpkOnCommitteeConfirm.bind(this);
        this.vpkCommitteeBus.subscribe(NOTIFICATION_TYPE, this.vpkOnCommitteeConfirm);
        onWillUnmount(() => {
            clearTimeout(this.vpkCommitteeTimer);
            this.vpkCommitteeBus.unsubscribe(NOTIFICATION_TYPE, this.vpkOnCommitteeConfirm);
        });
        useEffect(
            (resId) => {
                if (!resId) {
                    return;
                }
                const channel = `vpk_purchase_request_${resId}`;
                this.vpkCommitteeBus.addChannel(channel);
                return () => this.vpkCommitteeBus.deleteChannel(channel);
            },
            () => [this.model.root.resId]
        );
        useEffect(
            (replyOnly) => {
                if (!replyOnly) {
                    return;
                }
                this.canEdit = false;
                const root = this.model.root;
                if (root.isInEdition && !root.isNew) {
                    root.switchMode("readonly");
                }
            },
            () => [this.model.root.data.committee_reply_only]
        );
    },

    get className() {
        const result = super.className;
        if (
            this.props.resModel === MODEL &&
            this.model.root.data.committee_reply_only
        ) {
            result.o_vpk_committee_reply_only = true;
        }
        return result;
    },

    vpkOnCommitteeConfirm(payload) {
        if (payload.request_id !== this.model.root.resId) {
            return;
        }
        // Sending a request writes one batch per member; show them as one update.
        this.vpkCommitteePending = [...(this.vpkCommitteePending || []), payload];
        clearTimeout(this.vpkCommitteeTimer);
        this.vpkCommitteeTimer = setTimeout(() => this.vpkApplyCommitteeConfirm(), 600);
    },

    async vpkApplyCommitteeConfirm() {
        const payloads = this.vpkCommitteePending || [];
        this.vpkCommitteePending = [];
        const record = this.model.root;
        if (!payloads.length || payloads[0].request_id !== record.resId) {
            return;
        }
        const summary = payloads
            .flatMap((payload) => payload.changes || [])
            .map((change) => `${change.member}: ${change.state_label}`)
            .join(", ");
        if (await record.isDirty()) {
            this.vpkCommitteeNotification.add(
                _t("สถานะยินยอมกรรมการเปลี่ยน (%(summary)s) กรุณาบันทึกหรือทิ้งการแก้ไขก่อน แล้วโหลดหน้าใหม่", {
                    summary,
                }),
                { type: "warning", sticky: true }
            );
            return;
        }
        await record.load();
        if (payloads.some((payload) => payload.uid !== user.userId)) {
            this.vpkCommitteeNotification.add(summary, {
                title: _t("สถานะยินยอมกรรมการ"),
                type: "info",
            });
        }
    },
});
