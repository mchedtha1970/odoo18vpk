from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    posts = env["account.budget.post"].with_context(active_test=False).search(
        [("product_categ_id", "=", False), ("section_key", "in", ("material", "asset"))]
    )
    posts._vpk_fill_product_categ_from_suggestion()
