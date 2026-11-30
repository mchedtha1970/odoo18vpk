# ใช้ใน odoo shell บน production:
#   ... odoo-bin shell -d VPK-S1 --no-http < scripts/odoo_shell/set_egp_consideration_line.py
NAME = "EGP/2026/0154"
rec = env["purchase.requisition"].search([("name", "=", NAME)], limit=1)
if not rec:
    raise SystemExit(f"not found: {NAME}")
rec.write({"egp_consideration_type": "line"})
rec._vpk_fill_missing_egp_bid_lines()
rec._summarize_offered_totals()
env.cr.commit()
print(NAME, "consideration=", rec.egp_consideration_type, "bid_lines=", len(rec.egp_bid_line_ids))