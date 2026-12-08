/** @odoo-module **/

import { browser } from "@web/core/browser/browser";

const BODY_CLASS = "o_vpk_sidebar_menu";
const MOBILE_QUERY = "(max-width: 767.98px)";

function parsePx(value, fallback) {
    const parsed = parseFloat(String(value).trim());
    return Number.isFinite(parsed) ? parsed : fallback;
}

function getViewportWidth() {
    return document.documentElement.clientWidth || window.innerWidth;
}

function measureSidebarWidth(collapsed) {
    const el = document.querySelector(".o_vpk_sidebar_primary");
    if (el?.classList.contains("o_vpk_sidebar_hover_open")) {
        const rootStyle = getComputedStyle(document.documentElement);
        return parsePx(rootStyle.getPropertyValue("--vpk-sidebar-width-collapsed"), 80);
    }
    if (el) {
        return Math.round(el.getBoundingClientRect().width);
    }
    return collapsed ? 72 : 288;
}

let lastMainWidth = 0;
let lastForceBottom = null;

/** Odoo form sheet soft floor + side chatter + gutter must fit before aside layout. */
export const FORM_SHEET_SOFT_MIN = 900;
export const SIDE_CHATTER_GUTTER = 48;

export function getConfiguredChatterWidth() {
    const styles = getComputedStyle(document.documentElement);
    const live = parseFloat(styles.getPropertyValue("--vpk-chatter-width"));
    if (Number.isFinite(live) && live > 0) {
        return live;
    }
    const cfg = parseFloat(styles.getPropertyValue("--vpk-chatter-width-config"));
    return Number.isFinite(cfg) && cfg > 0 ? cfg : 420;
}

export function getSideChatterMinMainWidth(chatterWidth = getConfiguredChatterWidth()) {
    return FORM_SHEET_SOFT_MIN + chatterWidth + SIDE_CHATTER_GUTTER;
}

export function canUseSideChatter(mainWidth = null) {
    const width =
        mainWidth == null
            ? parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--vpk-main-width")) ||
              getViewportWidth()
            : mainWidth;
    return width >= getSideChatterMinMainWidth();
}

export function syncVpkViewportLayout() {
    const body = document.body;
    const root = document.documentElement;
    if (!body.classList.contains(BODY_CLASS)) {
        return;
    }

    const isMobile = window.matchMedia(MOBILE_QUERY).matches;
    const fullscreen = body.classList.contains("o_fullscreen");
    const collapsed = body.classList.contains("o_vpk_sidebar_collapsed");

    let sidebarOffset = 0;
    if (!fullscreen && !isMobile) {
        sidebarOffset = measureSidebarWidth(collapsed);
    }

    const viewportWidth = getViewportWidth();
    const mainWidth = Math.max(0, viewportWidth - sidebarOffset);

    root.style.setProperty("--vpk-viewport-width", `${viewportWidth}px`);
    root.style.setProperty("--vpk-main-offset", `${sidebarOffset}px`);
    root.style.setProperty("--vpk-main-width", `${mainWidth}px`);

    // Theme "chatter right" must fall back to bottom on notebook/usable-narrow widths.
    const forceBottom =
        body.classList.contains("vpk_chatter_bottom") || !canUseSideChatter(mainWidth);
    body.classList.toggle("vpk_chatter_force_bottom", forceBottom);
    root.style.setProperty(
        "--vpk-side-chatter-min-main",
        `${getSideChatterMinMainWidth()}px`
    );

    // Re-evaluate form chatter layout (mailLayout) when usable width / mode changes
    if (Math.abs(mainWidth - lastMainWidth) >= 1 || forceBottom !== lastForceBottom) {
        lastMainWidth = mainWidth;
        lastForceBottom = forceBottom;
        browser.dispatchEvent(new Event("resize"));
    }
    applyZoomToDom(readStoredUiZoom());
}

let resizeBound = false;
let wizardResizeBound = false;
let zoomObserverBound = false;
let rafId = 0;

const WIZARD_MODAL_SELECTOR = ".o_dialog > .modal.o_technical_modal:not(.o_modal_full)";
const WIZARD_RESIZE_HANDLE_PX = 18;
const WIZARD_MIN_WIDTH = 360;
const WIZARD_MIN_HEIGHT = 200;

function wizardResizeEdges(ev, contentEl) {
    const rect = contentEl.getBoundingClientRect();
    const margin = WIZARD_RESIZE_HANDLE_PX;
    return {
        right: ev.clientX >= rect.right - margin,
        bottom: ev.clientY >= rect.bottom - margin,
    };
}

function lockWizardPixelSize(modalEl, dialogEl, contentEl) {
    const width = contentEl.offsetWidth;
    const height = contentEl.offsetHeight;
    modalEl.classList.add("vpk-wizard-resize-active");
    contentEl.style.width = `${width}px`;
    contentEl.style.height = `${height}px`;
    contentEl.style.maxWidth = "95vw";
    contentEl.style.maxHeight = "90vh";
    dialogEl.style.width = `${width}px`;
    dialogEl.style.maxWidth = "95vw";
    dialogEl.style.height = "auto";
    return { width, height };
}

function applyWizardSize(dialogEl, contentEl, width, height) {
    const maxW = Math.min(window.innerWidth * 0.95, window.innerWidth - 16);
    const maxH = Math.min(window.innerHeight * 0.9, window.innerHeight - 16);
    const nextW = Math.min(maxW, Math.max(WIZARD_MIN_WIDTH, width));
    const nextH = Math.min(maxH, Math.max(WIZARD_MIN_HEIGHT, height));
    contentEl.style.width = `${nextW}px`;
    contentEl.style.height = `${nextH}px`;
    dialogEl.style.width = `${nextW}px`;
}

function onWizardResizePointerDown(ev) {
    if (ev.button !== 0) {
        return;
    }
    if (ev.target.closest("button, a, input, select, textarea, .btn-close, .o_field_widget")) {
        return;
    }
    const contentEl = ev.target.closest(`${WIZARD_MODAL_SELECTOR} .modal-content`);
    if (!contentEl) {
        return;
    }
    const edges = wizardResizeEdges(ev, contentEl);
    if (!edges.right && !edges.bottom) {
        return;
    }
    const modalEl = contentEl.closest(WIZARD_MODAL_SELECTOR);
    const dialogEl = modalEl?.querySelector(":scope > .modal-dialog");
    if (!modalEl || !dialogEl) {
        return;
    }

    ev.preventDefault();
    ev.stopPropagation();

    const startX = ev.clientX;
    const startY = ev.clientY;
    const { width: startW, height: startH } = lockWizardPixelSize(modalEl, dialogEl, contentEl);
    const resizeX = edges.right;
    const resizeY = edges.bottom;

    const onMove = (moveEv) => {
        const nextW = resizeX ? startW + (moveEv.clientX - startX) : startW;
        const nextH = resizeY ? startH + (moveEv.clientY - startY) : startH;
        applyWizardSize(dialogEl, contentEl, nextW, nextH);
    };
    const onUp = () => {
        document.removeEventListener("pointermove", onMove, true);
        document.removeEventListener("pointerup", onUp, true);
        document.body.classList.remove("vpk-wizard-resizing");
    };
    document.body.classList.add("vpk-wizard-resizing");
    document.addEventListener("pointermove", onMove, true);
    document.addEventListener("pointerup", onUp, true);
}

export function bindVpkWizardResize() {
    if (wizardResizeBound) {
        return;
    }
    wizardResizeBound = true;
    document.addEventListener("pointerdown", onWizardResizePointerDown, true);
}

function scheduleSyncVpkViewportLayout() {
    if (rafId) {
        return;
    }
    rafId = browser.requestAnimationFrame(() => {
        rafId = 0;
        syncVpkViewportLayout();
    });
}

export function bindVpkViewportLayout() {
    syncVpkViewportLayout();
    if (resizeBound) {
        return;
    }
    resizeBound = true;

    browser.addEventListener("resize", scheduleSyncVpkViewportLayout);
    browser.addEventListener("orientationchange", scheduleSyncVpkViewportLayout);

    if (window.visualViewport) {
        window.visualViewport.addEventListener("resize", scheduleSyncVpkViewportLayout);
    }

    const sidebar = document.querySelector(".o_vpk_sidebar_primary");
    if (sidebar && typeof ResizeObserver !== "undefined") {
        const ro = new ResizeObserver(scheduleSyncVpkViewportLayout);
        ro.observe(sidebar);
    }

    if (typeof ResizeObserver !== "undefined") {
        const ro = new ResizeObserver(scheduleSyncVpkViewportLayout);
        ro.observe(document.documentElement);
    }

    const body = document.body;
    if (body && typeof MutationObserver !== "undefined") {
        const observer = new MutationObserver((mutations) => {
            for (const mutation of mutations) {
                if (mutation.type === "attributes" && mutation.attributeName === "class") {
                    scheduleSyncVpkViewportLayout();
                    break;
                }
            }
        });
        observer.observe(body, { attributes: true, attributeFilter: ["class"] });
    }

    if (!zoomObserverBound && typeof MutationObserver !== "undefined") {
        zoomObserverBound = true;
        let zoomRaf = 0;
        const scheduleZoom = () => {
            if (zoomRaf) {
                return;
            }
            zoomRaf = browser.requestAnimationFrame(() => {
                zoomRaf = 0;
                applyZoomToDom(readStoredUiZoom());
            });
        };
        const zoomMo = new MutationObserver((records) => {
            for (const record of records) {
                for (const node of record.addedNodes) {
                    if (node.nodeType !== 1) {
                        continue;
                    }
                    if (
                        node.classList?.contains("o_action_manager") ||
                        node.classList?.contains("o_action") ||
                        node.querySelector?.(".o_action_manager, .o_action")
                    ) {
                        scheduleZoom();
                        return;
                    }
                }
            }
        });
        zoomMo.observe(document.body, { childList: true, subtree: true });
    }

    bindZoomedPopperFix();
}

// Odoo วาง dropdown ด้วย position:fixed + top/left เป็นพิกัดจอ แต่ใน element ที่มี CSS zoom
// บาง browser (Chrome 128+) คูณ top/left ด้วย zoom ซ้ำ ทำให้ dropdown หลุดจาก field
const ZOOMED_POPPER_SELECTOR = ".o-autocomplete--dropdown-menu, .o-dropdown--menu, .o_popover";
let popperFixBound = false;
const watchedPoppers = new WeakSet();

function correctZoomedPopper(el) {
    if (el.style.position !== "fixed" || !el.closest(UI_ZOOM_TARGETS)) {
        return;
    }
    const top = parseFloat(el.style.top);
    const left = parseFloat(el.style.left);
    if (!Number.isFinite(top) || !Number.isFinite(left)) {
        return;
    }
    if (el.dataset.vpkZoomPos === `${el.style.top},${el.style.left}`) {
        return;
    }
    el.style.top = "0px";
    el.style.left = "0px";
    const origin = el.getBoundingClientRect();
    el.style.top = "100px";
    el.style.left = "100px";
    const probe = el.getBoundingClientRect();
    const ky = (probe.top - origin.top) / 100;
    const kx = (probe.left - origin.left) / 100;
    const newTop = ky > 0 ? (top - origin.top) / ky : top;
    const newLeft = kx > 0 ? (left - origin.left) / kx : left;
    el.style.top = `${Math.round(newTop * 100) / 100}px`;
    el.style.left = `${Math.round(newLeft * 100) / 100}px`;
    el.dataset.vpkZoomPos = `${el.style.top},${el.style.left}`;
}

function watchZoomedPopper(el) {
    if (watchedPoppers.has(el)) {
        return;
    }
    watchedPoppers.add(el);
    new MutationObserver(() => correctZoomedPopper(el)).observe(el, {
        attributes: true,
        attributeFilter: ["style"],
    });
    correctZoomedPopper(el);
}

function bindZoomedPopperFix() {
    if (popperFixBound || typeof MutationObserver === "undefined") {
        return;
    }
    popperFixBound = true;
    new MutationObserver((records) => {
        for (const record of records) {
            for (const node of record.addedNodes) {
                if (node.nodeType !== 1) {
                    continue;
                }
                if (node.matches(ZOOMED_POPPER_SELECTOR)) {
                    watchZoomedPopper(node);
                }
                for (const el of node.querySelectorAll(ZOOMED_POPPER_SELECTOR)) {
                    watchZoomedPopper(el);
                }
            }
        }
    }).observe(document.body, { childList: true, subtree: true });
}

// --- UI zoom (พื้นที่ทำงานหลัก) ---------------------------------------------
export const UI_ZOOM_STORAGE_KEY = "vpk_ui_zoom";
export const UI_ZOOM_STEP = 0.05;
export const UI_ZOOM_MIN = 0.75;
export const UI_ZOOM_MAX = 1.5;
export const UI_ZOOM_DEFAULT = 1;

export function readStoredUiZoom() {
    const raw = browser.localStorage.getItem(UI_ZOOM_STORAGE_KEY);
    const value = raw ? parseFloat(raw) : UI_ZOOM_DEFAULT;
    if (!Number.isFinite(value)) {
        return UI_ZOOM_DEFAULT;
    }
    return Math.min(UI_ZOOM_MAX, Math.max(UI_ZOOM_MIN, value));
}

export function formatUiZoomPercent(level) {
    return `${Math.round(level * 100)}%`;
}

const UI_ZOOM_TARGETS = ".o_vpk_sidebar_primary, .o_action_manager";

function applyZoomToDom(level) {
    const body = document.body;
    if (!body?.classList.contains(BODY_CLASS) || body.classList.contains("o_fullscreen")) {
        return;
    }
    const reset = Math.abs(level - UI_ZOOM_DEFAULT) < 0.001;
    for (const el of document.querySelectorAll(UI_ZOOM_TARGETS)) {
        if (reset) {
            el.style.removeProperty("zoom");
        } else {
            el.style.setProperty("zoom", String(level));
        }
    }
}

export function applyUiZoom(level) {
    const clamped = Math.min(
        UI_ZOOM_MAX,
        Math.max(UI_ZOOM_MIN, Math.round(level * 100) / 100)
    );
    document.documentElement.style.setProperty("--vpk-ui-zoom", String(clamped));
    document.body.classList.toggle(
        "o_vpk_ui_zoom_active",
        Math.abs(clamped - UI_ZOOM_DEFAULT) > 0.001
    );
    browser.localStorage.setItem(UI_ZOOM_STORAGE_KEY, String(clamped));
    applyZoomToDom(clamped);
    syncVpkViewportLayout();
    return clamped;
}

export function initUiZoom() {
    return applyUiZoom(readStoredUiZoom());
}

export function changeUiZoom(delta, currentLevel) {
    const base =
        typeof currentLevel === "number" && Number.isFinite(currentLevel)
            ? currentLevel
            : readStoredUiZoom();
    const next = applyUiZoom(base + delta);
    browser.dispatchEvent(new Event("resize"));
    return next;
}

export function resetUiZoom() {
    const next = applyUiZoom(UI_ZOOM_DEFAULT);
    browser.dispatchEvent(new Event("resize"));
    return next;
}

export function canZoomIn(level = readStoredUiZoom()) {
    return level + UI_ZOOM_STEP <= UI_ZOOM_MAX + 0.001;
}

export function canZoomOut(level = readStoredUiZoom()) {
    return level - UI_ZOOM_STEP >= UI_ZOOM_MIN - 0.001;
}

// --- Side chatter width ------------------------------------------------------
export const CHATTER_WIDTH_STORAGE_KEY = "vpk_chatter_aside_width";
const CHATTER_WIDTH_MIN = 280;
const CHATTER_WIDTH_MAX = 800;
const CHATTER_ASIDE_SELECTOR =
    ".o-mail-Form-chatter.o-aside, .o-mail-ChatterContainer.o-aside";

export function clampChatterWidth(px, parentWidth) {
    const maxByParent = parentWidth
        ? Math.max(CHATTER_WIDTH_MIN, parentWidth * 0.72)
        : CHATTER_WIDTH_MAX;
    const max = Math.min(CHATTER_WIDTH_MAX, maxByParent);
    const value = Number(px);
    if (!Number.isFinite(value)) {
        return 420;
    }
    return Math.round(Math.min(max, Math.max(CHATTER_WIDTH_MIN, value)));
}

export function readStoredChatterWidth() {
    const raw = browser.localStorage.getItem(CHATTER_WIDTH_STORAGE_KEY);
    if (!raw) {
        return null;
    }
    const value = Number(raw);
    return Number.isFinite(value) ? clampChatterWidth(value) : null;
}

export function applyChatterWidth(px, { persist = false, parentWidth } = {}) {
    const width = clampChatterWidth(px, parentWidth);
    document.documentElement.style.setProperty("--vpk-chatter-width", `${width}px`);
    if (persist) {
        browser.localStorage.setItem(CHATTER_WIDTH_STORAGE_KEY, String(width));
    }
    return width;
}

export function applyStoredChatterWidth() {
    const stored = readStoredChatterWidth();
    if (stored) {
        document.documentElement.style.setProperty("--vpk-chatter-width", `${stored}px`);
    }
    return stored;
}

export function clearStoredChatterWidth() {
    browser.localStorage.removeItem(CHATTER_WIDTH_STORAGE_KEY);
    const config = getComputedStyle(document.documentElement)
        .getPropertyValue("--vpk-chatter-width-config")
        .trim();
    const width = clampChatterWidth(parseFloat(config) || 420);
    document.documentElement.style.setProperty("--vpk-chatter-width", `${width}px`);
    return width;
}

function ensureChatterHandles() {
    for (const chatter of document.querySelectorAll(CHATTER_ASIDE_SELECTOR)) {
        if (chatter.querySelector(":scope > .o_vpk_chatter_resizer")) {
            continue;
        }
        const handle = document.createElement("div");
        handle.className = "o_vpk_chatter_resizer";
        handle.title = "ลากเพื่อปรับความกว้าง ดับเบิลคลิกเพื่อคืนค่าที่ตั้งไว้";
        chatter.appendChild(handle);
    }
}

let chatterResizeBound = false;

export function bindVpkChatterResize() {
    if (chatterResizeBound) {
        return;
    }
    chatterResizeBound = true;
    ensureChatterHandles();
    let handleRaf = 0;
    new MutationObserver(() => {
        if (handleRaf) {
            return;
        }
        handleRaf = requestAnimationFrame(() => {
            handleRaf = 0;
            ensureChatterHandles();
        });
    }).observe(document.body, { childList: true, subtree: true });

    document.addEventListener("pointerdown", (ev) => {
        const handle = ev.target.closest?.(".o_vpk_chatter_resizer");
        if (!handle || ev.button !== 0) {
            return;
        }
        ev.preventDefault();
        const chatter = handle.parentElement;
        const parentWidth = chatter.parentElement?.getBoundingClientRect().width;
        const startX = ev.clientX;
        const startWidth = chatter.getBoundingClientRect().width;
        handle.classList.add("o_dragging");
        document.body.classList.add("o_vpk_chatter_resizing");
        const onMove = (moveEv) => {
            applyChatterWidth(startWidth + (startX - moveEv.clientX), { parentWidth });
        };
        const onUp = (upEv) => {
            handle.classList.remove("o_dragging");
            document.body.classList.remove("o_vpk_chatter_resizing");
            document.removeEventListener("pointermove", onMove);
            document.removeEventListener("pointerup", onUp);
            applyChatterWidth(startWidth + (startX - upEv.clientX), {
                persist: true,
                parentWidth,
            });
        };
        document.addEventListener("pointermove", onMove);
        document.addEventListener("pointerup", onUp);
    });

    document.addEventListener("dblclick", (ev) => {
        if (!ev.target.closest?.(".o_vpk_chatter_resizer")) {
            return;
        }
        ev.preventDefault();
        clearStoredChatterWidth();
    });
}
