/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";
import { WebClient } from "@web/webclient/webclient";
import { registry } from "@web/core/registry";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { session } from "@web/session";
import { imageUrl } from "@web/core/utils/urls";
import { isMacOS } from "@web/core/browser/feature_detection";
import { rpc } from "@web/core/network/rpc";
import { _t } from "@web/core/l10n/translation";
import { onMounted, onWillUnmount, useEffect, useState } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { CheckBox } from "@web/core/checkbox/checkbox";
import { ThemeConfigPanel } from "./theme_config_panel";
import { applyThemeConfig, DEFAULT_THEME_CONFIG } from "./theme_utils";
import { getAppLineIcon } from "./line_icons";
import {
    UI_ZOOM_STEP,
    applyStoredChatterWidth,
    bindVpkChatterResize,
    bindVpkViewportLayout,
    bindVpkWizardResize,
    canZoomIn,
    canZoomOut,
    changeUiZoom,
    formatUiZoomPercent,
    initUiZoom,
    readStoredUiZoom,
    resetUiZoom,
    syncVpkViewportLayout,
} from "./layout_utils";
import { MessagingMenu } from "@mail/core/public_web/messaging_menu";
import "@vpk_sidebar_menu/js/text_field_patch";
import "@vpk_sidebar_menu/js/form_layout_patch";
import "@vpk_sidebar_menu/js/form_dropdown_patch";

const NOTIFY_ICON =
    "data:image/svg+xml," +
    encodeURIComponent(
        `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
            <rect width="64" height="64" rx="16" fill="#0B6848"/>
            <path fill="#ffffff" d="M32 10a7 7 0 0 0-7 7v2.1C18.6 21 14 27.2 14 34.4V42l-4 4v3h44v-3l-4-4v-7.6c0-7.2-4.6-13.4-11-15.3V17a7 7 0 0 0-7-7zm0 46a7 7 0 0 0 7-5H25a7 7 0 0 0 7 5z"/>
        </svg>`
    );

patch(MessagingMenu.prototype, {
    get notifyIcon() {
        return NOTIFY_ICON;
    },
    get consentNotifications() {
        const inbox = this.store.inbox;
        if (
            !inbox ||
            this.env.inDiscussApp ||
            this.store.discuss.activeTab !== "main" ||
            this.store.discuss.searchTerm
        ) {
            return [];
        }
        return [...inbox.messages]
            .filter((message) => message.needaction !== false)
            .reverse();
    },
    get hasPreviews() {
        const inboxWaiting =
            !this.env.inDiscussApp &&
            this.store.discuss.activeTab === "main" &&
            ((this.store.inbox?.counter || 0) > 0 || this.consentNotifications.length > 0);
        return super.hasPreviews || inboxWaiting;
    },
    openConsentNotification(message) {
        const thread = message.thread;
        if (thread?.model && thread.model !== "mail.box" && this.action) {
            this.action.doAction({
                type: "ir.actions.act_window",
                res_model: thread.model,
                res_id: thread.id,
                views: [[false, "form"]],
                target: "current",
            });
            this.dropdown?.close();
            return;
        }
        if (this.store.inbox) {
            this.openDiscussion(this.store.inbox);
        }
    },
});

const userMenuRegistry = registry.category("user_menuitems");
// เมนูผู้ใช้เหลือเฉพาะ คีย์ลัด, โปรไฟล์ของฉัน, การเริ่มงาน, ออกจากระบบ
const VISIBLE_USER_MENU_IDS = new Set(["shortcuts", "settings", "web_tour.tour_enabled", "logout"]);

const BODY_CLASS = "o_vpk_sidebar_menu";
const SIDEBAR_COLLAPSED_KEY = "vpk_sidebar_collapsed";
const SIDEBAR_HOVER_OPEN_DELAY = 150;
const SIDEBAR_HOVER_CLOSE_DELAY = 250;
const HIDDEN_SYSTRAY_KEYS = new Set(["web.user_menu", "burger_menu"]);

const SECONDARY_SYSTRAY_KEYS = [
    "web.debug_mode_menu",
    "mail.messaging_menu",
    "base_tier_validation.ReviewerMenu",
    "vpk.profile_edit",
    "mail.activity_menu",
];
const systrayRegistry = registry.category("systray");

function getGreeting() {
    const hour = new Date().getHours();
    if (hour < 12) {
        return "Good Morning";
    }
    if (hour < 17) {
        return "Good Afternoon";
    }
    return "Good Evening";
}

patch(NavBar, {
    components: {
        ...NavBar.components,
        ThemeConfigPanel,
        Dropdown,
        DropdownItem,
        CheckBox,
    },
});

patch(WebClient.prototype, {
    setup() {
        super.setup(...arguments);
        this.ui = useService("ui");
        onMounted(async () => {
            document.body.classList.add(BODY_CLASS);
            bindVpkViewportLayout();
            bindVpkWizardResize();
            bindVpkChatterResize();
            try {
                initUiZoom();
            } catch (e) {
                console.error("VPK UI zoom: failed to apply on startup", e);
            }
            applyThemeConfig(DEFAULT_THEME_CONFIG);
            try {
                const config = await rpc("/vpk/theme/config", {});
                applyThemeConfig(config);
                applyStoredChatterWidth();
            } catch (e) {
                console.error("VPK Theme: failed to load config on startup", e);
            }
        });
        onWillUnmount(() => {
            document.body.classList.remove(BODY_CLASS);
        });
        useEffect(
            () => {
                syncVpkViewportLayout();
            },
            () => [this.ui.size]
        );
    },
});

patch(NavBar.prototype, {
    setup() {
        super.setup(...arguments);
        this.companyService = useService("company");
        this.sidebarState = useState({
            mobileOpen: false,
            collapsed: browser.localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === "1",
            hoverOpen: false,
            expandedMenus: {},
            themePanelOpen: false,
            themePanelTab: "general",
            uiZoom: readStoredUiZoom(),
        });
        this.canEditTheme = user.isSystem;
        this.commandService = useService("command");
        this.commandPaletteShortcut = isMacOS() ? "⌘K" : "Ctrl K";
        this.userName = user.name;
        const { partnerId, writeDate } = user;
        this.userAvatar = imageUrl("res.partner", partnerId, "avatar_128", {
            unique: writeDate,
        });
        this.greeting = getGreeting();
        this.userDepartments = (session.vpk_department_names || []).join(", ");
        onWillUnmount(() => browser.clearTimeout(this.sidebarHoverTimer));

        useEffect(
            () => {
                document.body.classList.toggle(
                    "o_vpk_sidebar_collapsed",
                    this.sidebarState.collapsed && !this.ui.isSmall
                );
                syncVpkViewportLayout();
                const currentApp = this.menuService.getCurrentApp();
                if (currentApp) {
                    this.sidebarState.expandedMenus = {
                        ...this.sidebarState.expandedMenus,
                        [currentApp.id]: true,
                    };
                }
            },
            () => [
                this.sidebarState.collapsed,
                this.ui.isSmall,
                this.currentApp?.id,
            ]
        );
    },

    get currentCompany() {
        return this.companyService.currentCompany;
    },

    set currentCompany(_) {},

    get companyLogoUrl() {
        const company = this.currentCompany;
        return company ? `/web/image/res.company/${company.id}/logo` : false;
    },

    get apps() {
        return this.menuService.getApps();
    },

    getUserMenuElements() {
        return userMenuRegistry
            .getAll()
            .map((element) => element(this.env))
            .filter((element) => VISIBLE_USER_MENU_IDS.has(element.id))
            .filter((element) => (element.show ? element.show() : true))
            .sort((x, y) => (x.sequence || 100) - (y.sequence || 100));
    },

    get userMenuResourcesTitle() {
        return _t("Supporting Documents");
    },

    getSystrayItemByKey(key) {
        const item = systrayRegistry.get(key, false);
        if (!item) {
            return null;
        }
        const entry = { key, ...item };
        if ("isDisplayed" in entry && !entry.isDisplayed(this.env)) {
            return null;
        }
        return entry;
    },

    get systrayItems() {
        return systrayRegistry
            .getEntries()
            .map(([key, value]) => ({ key, ...value }))
            .filter((item) =>
                ("isDisplayed" in item ? item.isDisplayed(this.env) : true)
            )
            .filter((item) => !HIDDEN_SYSTRAY_KEYS.has(item.key))
            .reverse();
    },

    set systrayItems(_) {},

    get secondarySystraySlots() {
        const slots = [];
        for (const key of SECONDARY_SYSTRAY_KEYS) {
            if (key === "vpk.profile_edit") {
                slots.push({ key, isEdit: true });
                continue;
            }
            const item = this.getSystrayItemByKey(key);
            if (item) {
                slots.push(item);
            } else if (key === "web.debug_mode_menu" && this.canEditTheme) {
                slots.push({ key: "vpk.debug_placeholder", empty: true });
            }
        }
        return slots;
    },

    isAppActive(app) {
        const current = this.menuService.getCurrentApp();
        return current && current.id === app.id;
    },

    appHasSubMenus(app) {
        const tree = this.menuService.getMenuAsTree(app.id);
        return tree.childrenTree && tree.childrenTree.length > 0;
    },

    getAppLineIcon(app) {
        return getAppLineIcon(app);
    },

    getAppChildren(app) {
        return this.menuService.getMenuAsTree(app.id).childrenTree || [];
    },

    isMenuExpanded(menuId) {
        return !!this.sidebarState.expandedMenus[menuId];
    },

    toggleMenuExpand(menuId) {
        const next = { ...this.sidebarState.expandedMenus };
        if (next[menuId]) {
            delete next[menuId];
        } else {
            next[menuId] = true;
        }
        this.sidebarState.expandedMenus = next;
    },

    onRootAppClick(app, ev) {
        ev.preventDefault();
        if (this.appHasSubMenus(app)) {
            const wasExpanded = this.isMenuExpanded(app.id);
            if (wasExpanded) {
                const next = { ...this.sidebarState.expandedMenus };
                delete next[app.id];
                this.sidebarState.expandedMenus = next;
            } else {
                this.sidebarState.expandedMenus = { [app.id]: true };
                this.menuService.setCurrentMenu(app);
                if (app.actionID) {
                    this.onNavBarDropdownItemSelection(app);
                }
            }
        } else if (app.actionID) {
            this.sidebarState.expandedMenus = {};
            this.onNavBarDropdownItemSelection(app);
        } else {
            this.menuService.setCurrentMenu(app);
        }
        if (this.ui.isSmall) {
            this.sidebarState.mobileOpen = false;
        }
    },

    onSubMenuToggle(menu, ev) {
        ev.preventDefault();
        ev.stopPropagation();
        this.toggleMenuExpand(menu.id);
    },

    onSubMenuClick(menu, ev) {
        ev.preventDefault();
        ev.stopPropagation();
        if (menu.actionID) {
            this.onNavBarDropdownItemSelection(menu);
        }
        if (this.ui.isSmall) {
            this.sidebarState.mobileOpen = false;
        }
    },

    toggleSidebarCollapse(ev) {
        if (ev) {
            ev.preventDefault();
        }
        this.sidebarState.collapsed = !this.sidebarState.collapsed;
        this.sidebarState.hoverOpen = false;
        browser.localStorage.setItem(SIDEBAR_COLLAPSED_KEY, this.sidebarState.collapsed ? "1" : "0");
    },

    onSidebarMouseEnter() {
        browser.clearTimeout(this.sidebarHoverTimer);
        if (!this.sidebarState.collapsed || this.ui.isSmall) {
            return;
        }
        this.sidebarHoverTimer = browser.setTimeout(() => {
            this.sidebarState.hoverOpen = true;
        }, SIDEBAR_HOVER_OPEN_DELAY);
    },

    onSidebarMouseLeave(ev) {
        browser.clearTimeout(this.sidebarHoverTimer);
        // Leaving into a dropdown opened from the sidebar (rendered in the overlay container)
        if (ev.relatedTarget?.closest?.(".o-overlay-container")) {
            return;
        }
        this.sidebarHoverTimer = browser.setTimeout(() => {
            this.sidebarState.hoverOpen = false;
        }, SIDEBAR_HOVER_CLOSE_DELAY);
    },

    toggleMobileSidebar(ev) {
        ev.preventDefault();
        this.sidebarState.mobileOpen = !this.sidebarState.mobileOpen;
    },

    closeMobileSidebar() {
        this.sidebarState.mobileOpen = false;
    },

    openCommandPalette() {
        this.sidebarState.mobileOpen = false;
        this.commandService.openMainPalette({ searchValue: "/" });
    },

    openThemePanel(ev, tabId = "general") {
        if (ev) {
            ev.preventDefault();
        }
        if (!this.canEditTheme) {
            return;
        }
        this.sidebarState.themePanelTab = tabId || "general";
        this.sidebarState.themePanelOpen = true;
    },

    openSidebarSizePanel(ev) {
        this.openThemePanel(ev, "sidebar_size");
    },

    closeThemePanel() {
        this.sidebarState.themePanelOpen = false;
        this.sidebarState.themePanelTab = "general";
    },

    onQuickDebug(ev) {
        ev.preventDefault();
        const debugBtn = document.querySelector(
            ".o_vpk_systray_secondary .o_debug_manager button, .o_vpk_systray_secondary .o_debug_manager .dropdown-toggle"
        );
        if (debugBtn) {
            debugBtn.click();
        }
    },

    onQuickEdit(ev) {
        ev.preventDefault();
        this.actionService.doAction("base.action_res_users_my");
    },

    onQuickNotes(ev) {
        ev.preventDefault();
        this.actionService.doAction("mail.action_discuss");
    },

    uiZoomLabel() {
        return formatUiZoomPercent(this.sidebarState.uiZoom);
    },

    uiZoomCanIncrease() {
        return canZoomIn(this.sidebarState.uiZoom);
    },

    uiZoomCanDecrease() {
        return canZoomOut(this.sidebarState.uiZoom);
    },

    uiZoomOutTitle() {
        return `${_t("Zoom out")} (${this.uiZoomLabel()})`;
    },

    uiZoomInTitle() {
        return `${_t("Zoom in")} (${this.uiZoomLabel()})`;
    },

    uiZoomResetTitle() {
        return `${_t("Reset zoom to 100%")} (${this.uiZoomLabel()})`;
    },

    onUiZoomIn(ev) {
        ev.preventDefault();
        if (!this.uiZoomCanIncrease()) {
            return;
        }
        this.sidebarState.uiZoom = changeUiZoom(UI_ZOOM_STEP, this.sidebarState.uiZoom);
    },

    onUiZoomOut(ev) {
        ev.preventDefault();
        if (!this.uiZoomCanDecrease()) {
            return;
        }
        this.sidebarState.uiZoom = changeUiZoom(-UI_ZOOM_STEP, this.sidebarState.uiZoom);
    },

    onUiZoomReset(ev) {
        ev.preventDefault();
        this.sidebarState.uiZoom = resetUiZoom();
    },

});
