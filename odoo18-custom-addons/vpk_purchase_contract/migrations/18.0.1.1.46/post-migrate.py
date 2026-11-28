from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    requests = env["purchase.request"].search(
        [
            ("contract_id.quantity_policy", "=", "unlimited"),
            ("work_acceptance_committee_ids", "!=", False),
        ]
    )
    requests._sync_contract_committee_consent()
