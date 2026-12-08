import logging

from odoo import _
from odoo.exceptions import AccessError
from odoo.tools import str2bool

from .constants import ENFORCE_PARAM, ROLE_NAMES

_logger = logging.getLogger(__name__)


def roles_enforced(env):
    return str2bool(env["ir.config_parameter"].sudo().get_param(ENFORCE_PARAM, "False"))


def user_role_codes(user):
    return set(user.sudo().groups_id.filtered("vpk_role_code").mapped("vpk_role_code"))


def has_role(user, *codes):
    return bool(user_role_codes(user) & set(codes))


def must_check(env):
    """Guards apply to real users only; sudo, crons running as __system__ and break-glass SYS-SUPER pass."""
    if env.is_superuser() or not roles_enforced(env):
        return False
    if has_role(env.user, "SYS-SUPER"):
        _logger.info("vpk_access_role: SYS-SUPER %s bypassed a role check", env.user.login)
        return False
    return True


def role_error(codes, action):
    names = ", ".join(f"{code} {ROLE_NAMES.get(code, '')}".strip() for code in codes)
    return AccessError(_("ไม่มีสิทธิ์%(action)s ต้องมีบทบาท: %(roles)s", action=action, roles=names))


def check_role(env, codes, action):
    if must_check(env) and not has_role(env.user, *codes):
        raise role_error(codes, action)
