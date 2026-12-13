/** @odoo-module **/

import { CheckBox } from "@web/core/checkbox/checkbox";
import { registry } from "@web/core/registry";
import { useState } from "@odoo/owl";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";

export class VpkMenuTreeField extends X2ManyField {
    static template = "vpk_access_role.MenuTreeField";
    static components = { CheckBox };

    setup() {
        super.setup();
        this.treeState = useState({ collapsed: {} });
    }

    get lines() {
        return this.list.records
            .map((record) => {
                const menu = record.data.menu_id;
                const parent = record.data.parent_menu_id;
                return {
                    record,
                    id: menu && menu[0],
                    parentId: parent && parent[0],
                    level: record.data.level || 0,
                    name: record.data.menu_name || (menu && menu[1]) || "",
                    hasChildren: record.data.has_children,
                    selected: record.data.selected,
                };
            })
            .filter((line) => line.id)
            .sort((left, right) => (left.record.data.sequence || 0) - (right.record.data.sequence || 0));
    }

    get visibleLines() {
        const hidden = new Set();
        const collapsed = this.treeState.collapsed;
        const lines = this.lines;
        for (const line of lines) {
            if (line.parentId && (collapsed[line.parentId] || hidden.has(line.parentId))) {
                hidden.add(line.id);
            }
        }
        return lines.filter((line) => !hidden.has(line.id));
    }

    toggleCollapse(line) {
        this.treeState.collapsed[line.id] = !this.treeState.collapsed[line.id];
    }

    async onToggleSelected(line, checked) {
        await line.record.update({ selected: checked });
    }
}

registry.category("fields").add("vpk_menu_tree", {
    ...x2ManyField,
    component: VpkMenuTreeField,
});
