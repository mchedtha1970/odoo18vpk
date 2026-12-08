import logging

from odoo import http
from odoo.exceptions import AccessDenied
from odoo.http import request

_logger = logging.getLogger(__name__)

MAX_FAILED_ATTEMPTS = 5


class IdleLockController(http.Controller):
    @http.route("/vpk_idle_lock/lock", type="json", auth="user")
    def lock(self):
        request.session["vpk_idle_locked"] = True
        return True

    @http.route("/vpk_idle_lock/unlock", type="json", auth="user")
    def unlock(self, password=None):
        user = request.env.user
        credential = {"type": "password", "password": password or "", "login": user.login}
        try:
            with user._assert_can_auth(user=user.login):
                user._check_credentials(credential, {"interactive": True})
        except AccessDenied:
            failed = request.session.get("vpk_idle_lock_failed", 0) + 1
            request.session["vpk_idle_lock_failed"] = failed
            _logger.warning(
                "Idle lock: wrong password for %s (%s/%s)",
                user.login,
                failed,
                MAX_FAILED_ATTEMPTS,
            )
            if failed >= MAX_FAILED_ATTEMPTS:
                request.session.logout(keep_db=True)
                return {"ok": False, "logout": True}
            return {"ok": False, "remaining": MAX_FAILED_ATTEMPTS - failed}
        request.session["vpk_idle_locked"] = False
        request.session["vpk_idle_lock_failed"] = 0
        return {"ok": True}
