/** @odoo-module **/

import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

export const budgetRequestNotifyService = {
    dependencies: ["bus_service", "notification", "action"],
    start(env, { bus_service, notification, action }) {
        bus_service.subscribe("vpk_budget_request_notify", (payload) => {
            const close = notification.add(payload.message, {
                title: payload.title,
                type: payload.type || "info",
                sticky: true,
                buttons: [
                    {
                        name: _t("เปิดเอกสาร"),
                        primary: true,
                        onClick: () => {
                            close();
                            action.doAction({
                                type: "ir.actions.act_window",
                                res_model: payload.res_model,
                                res_id: payload.res_id,
                                views: [[false, "form"]],
                                target: "current",
                            });
                        },
                    },
                ],
            });
        });
        bus_service.start();
    },
};

registry.category("services").add("vpk_budget_request_notify", budgetRequestNotifyService);
