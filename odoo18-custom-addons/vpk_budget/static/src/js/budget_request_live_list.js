/** @odoo-module **/

import { onWillUnmount } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { ListController } from "@web/views/list/list_controller";

const MODEL = "departmental.budget.request";
const NOTIFICATION_TYPE = "vpk_budget_request_list_changed";
const RELOAD_DELAY_MS = 800;
const BUSY_RETRY_MS = 5000;

patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.props.resModel !== MODEL) {
            return;
        }
        this.vpkListBus = useService("bus_service");
        this.vpkOnListChanged = this.vpkOnListChanged.bind(this);
        this.vpkListBus.subscribe(NOTIFICATION_TYPE, this.vpkOnListChanged);
        onWillUnmount(() => {
            clearTimeout(this.vpkListTimer);
            this.vpkListBus.unsubscribe(NOTIFICATION_TYPE, this.vpkOnListChanged);
        });
    },

    vpkOnListChanged() {
        clearTimeout(this.vpkListTimer);
        this.vpkListTimer = setTimeout(() => this.vpkReloadList(), RELOAD_DELAY_MS);
    },

    async vpkReloadList() {
        const root = this.model.root;
        // Reloading would drop an in-progress inline edit or the user's row selection.
        if (root.editedRecord || root.selection.length) {
            this.vpkListTimer = setTimeout(() => this.vpkReloadList(), BUSY_RETRY_MS);
            return;
        }
        await root.load();
    },
});
