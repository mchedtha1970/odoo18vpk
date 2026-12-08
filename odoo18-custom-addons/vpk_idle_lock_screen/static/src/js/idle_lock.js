/** @odoo-module **/

import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { session } from "@web/session";

const ACTIVITY_EVENTS = ["mousemove", "mousedown", "keydown", "wheel", "touchstart", "scroll"];
const CHECK_INTERVAL_MS = 5000;
const ACTIVITY_WRITE_THROTTLE_MS = 2000;

async function jsonRpc(route, params = {}) {
    const response = await fetch(route, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", method: "call", params, id: Date.now() }),
    });
    const data = await response.json();
    if (data.error) {
        const error = new Error((data.error.data && data.error.data.message) || data.error.message);
        error.odooName = data.error.data && data.error.data.name;
        throw error;
    }
    return data.result;
}

class IdleLockScreen {
    constructor(config, user) {
        this.timeoutMs = config.minutes * 60 * 1000;
        this.minutes = config.minutes;
        this.login = config.login || user.login || "";
        this.userId = user.userId;
        this.userName = user.name || "";
        this.activityKey = `vpk_idle_lock.${this.userId}.last_activity`;
        this.lockedKey = `vpk_idle_lock.${this.userId}.locked`;
        this.locked = false;
        this.lastWrite = 0;
        this.overlay = null;
        this.initiallyLocked = Boolean(config.locked);
    }

    start() {
        if (this.initiallyLocked) {
            this.lock({ notifyServer: true });
        } else {
            localStorage.setItem(this.lockedKey, "0");
            this.recordActivity(true);
        }
        const onActivity = () => {
            if (!this.locked) {
                this.recordActivity();
            }
        };
        for (const type of ACTIVITY_EVENTS) {
            window.addEventListener(type, onActivity, { capture: true, passive: true });
        }
        window.addEventListener("keydown", (ev) => this.onKeydownCapture(ev), true);
        window.addEventListener("storage", (ev) => this.onStorage(ev));
        document.addEventListener("visibilitychange", () => this.check());
        setInterval(() => this.check(), CHECK_INTERVAL_MS);
    }

    lastActivity() {
        const shared = parseInt(localStorage.getItem(this.activityKey) || "0", 10);
        return Math.max(shared, this.lastWrite);
    }

    recordActivity(force = false) {
        const now = Date.now();
        if (force || now - this.lastWrite >= ACTIVITY_WRITE_THROTTLE_MS) {
            this.lastWrite = now;
            localStorage.setItem(this.activityKey, String(now));
        }
    }

    check() {
        if (this.locked) {
            return;
        }
        if (localStorage.getItem(this.lockedKey) === "1") {
            this.lock({ notifyServer: false });
            return;
        }
        if (Date.now() - this.lastActivity() >= this.timeoutMs) {
            this.lock({ notifyServer: true });
        }
    }

    onStorage(ev) {
        if (ev.key !== this.lockedKey) {
            return;
        }
        if (ev.newValue === "logout") {
            window.location = "/web/login";
        } else if (ev.newValue === "1" && !this.locked) {
            this.lock({ notifyServer: false });
        } else if (ev.newValue !== "1" && this.locked) {
            this.hide();
        }
    }

    onKeydownCapture(ev) {
        if (!this.locked) {
            return;
        }
        ev.stopImmediatePropagation();
        if (!this.overlay || !this.overlay.contains(ev.target)) {
            ev.preventDefault();
            if (this.passwordInput) {
                this.passwordInput.focus();
            }
        }
    }

    lock({ notifyServer }) {
        if (this.locked) {
            return;
        }
        this.locked = true;
        localStorage.setItem(this.lockedKey, "1");
        this.show();
        if (notifyServer) {
            jsonRpc("/vpk_idle_lock/lock").catch((error) => this.handleRpcError(error));
        }
    }

    hide() {
        this.locked = false;
        if (this.overlay) {
            this.overlay.remove();
            this.overlay = null;
            this.passwordInput = null;
        }
        document.body.classList.remove("o_vpk_idle_locked");
        this.recordActivity(true);
    }

    clearAutofill() {
        if (this.passwordInput && !this.passwordTyped) {
            this.passwordInput.value = "";
        }
    }

    unlockAllTabs() {
        localStorage.setItem(this.lockedKey, "0");
        this.hide();
    }

    handleRpcError(error) {
        if (error && error.odooName === "odoo.http.SessionExpiredException") {
            window.location = "/web/login";
            return true;
        }
        return false;
    }

    async onSubmit(ev) {
        ev.preventDefault();
        const password = this.passwordInput.value;
        if (!password || !this.passwordTyped) {
            this.passwordInput.value = "";
            this.errorEl.textContent = "กรุณาพิมพ์รหัสผ่าน";
            this.passwordInput.focus();
            return;
        }
        this.submitButton.disabled = true;
        this.errorEl.textContent = "";
        try {
            const result = await jsonRpc("/vpk_idle_lock/unlock", { password });
            if (result.ok) {
                this.unlockAllTabs();
                return;
            }
            if (result.logout) {
                localStorage.setItem(this.lockedKey, "logout");
                window.location = "/web/login";
                return;
            }
            this.errorEl.textContent = `รหัสผ่านไม่ถูกต้อง (ลองได้อีก ${result.remaining} ครั้ง)`;
            this.passwordInput.value = "";
            this.passwordTyped = false;
            this.passwordInput.focus();
        } catch (error) {
            if (!this.handleRpcError(error)) {
                this.errorEl.textContent = error.message || "ไม่สามารถติดต่อเซิร์ฟเวอร์ได้ กรุณาลองใหม่";
            }
        } finally {
            if (this.submitButton) {
                this.submitButton.disabled = false;
            }
        }
    }

    el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) {
            node.className = className;
        }
        if (text) {
            node.textContent = text;
        }
        return node;
    }

    show() {
        if (this.overlay) {
            return;
        }
        const overlay = this.el("div", "o_vpk_idle_lock");
        overlay.setAttribute("role", "dialog");
        overlay.setAttribute("aria-modal", "true");

        const form = this.el("form", "o_vpk_idle_lock_card");
        form.setAttribute("autocomplete", "off");

        const icon = this.el("div", "o_vpk_idle_lock_icon");
        icon.appendChild(this.el("i", "fa fa-lock"));
        form.appendChild(icon);

        const avatar = this.el("img", "o_vpk_idle_lock_avatar");
        avatar.src = `/web/image/res.users/${this.userId}/avatar_128`;
        avatar.alt = "";
        form.appendChild(avatar);

        form.appendChild(this.el("div", "o_vpk_idle_lock_name", this.userName));
        form.appendChild(this.el("div", "o_vpk_idle_lock_login", this.login));
        form.appendChild(
            this.el(
                "div",
                "o_vpk_idle_lock_message",
                `หน้าจอถูกล็อก เนื่องจากไม่มีการใช้งานเกิน ${this.minutes} นาที กรุณาใส่รหัสผ่านเพื่อกลับไปทำงานต่อ`
            )
        );

        const password = this.el("input", "form-control o_vpk_idle_lock_password");
        password.type = "password";
        password.name = `vpk_idle_lock_${Date.now()}`;
        password.autocomplete = "new-password";
        password.placeholder = "รหัสผ่าน";
        password.setAttribute("data-lpignore", "true");
        password.setAttribute("data-1p-ignore", "true");
        password.setAttribute("data-form-type", "other");
        password.addEventListener("input", (ev) => {
            const typed = ["insertText", "insertCompositionText", "insertFromPaste"].includes(ev.inputType);
            if (ev.isTrusted && typed) {
                this.passwordTyped = true;
            }
        });
        form.appendChild(password);
        this.passwordTyped = false;
        for (const delay of [50, 300, 1000, 2000]) {
            setTimeout(() => this.clearAutofill(), delay);
        }

        const errorEl = this.el("div", "o_vpk_idle_lock_error");
        form.appendChild(errorEl);

        const button = this.el("button", "btn btn-primary o_vpk_idle_lock_submit", "ปลดล็อก");
        button.type = "submit";
        form.appendChild(button);

        const logout = this.el("a", "o_vpk_idle_lock_logout", "ออกจากระบบ / เข้าสู่ระบบด้วยผู้ใช้อื่น");
        logout.href = "/web/session/logout";
        logout.addEventListener("click", () => localStorage.setItem(this.lockedKey, "logout"));
        form.appendChild(logout);

        form.addEventListener("submit", (ev) => this.onSubmit(ev));
        overlay.appendChild(form);

        this.overlay = overlay;
        this.passwordInput = password;
        this.submitButton = button;
        this.errorEl = errorEl;
        document.body.appendChild(overlay);
        document.body.classList.add("o_vpk_idle_locked");
        if (document.activeElement && document.activeElement.blur) {
            document.activeElement.blur();
        }
        password.focus();
    }
}

export const idleLockService = {
    start() {
        const config = session.vpk_idle_lock;
        if (!config || !user.userId || !(config.minutes > 0)) {
            return;
        }
        new IdleLockScreen(config, user).start();
    },
};

registry.category("services").add("vpk_idle_lock", idleLockService);
