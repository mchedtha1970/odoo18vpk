# -*- coding: utf-8 -*-
{
    "name": "VPK สูตรยาโรงพยาบาล",
    "version": "18.0.1.1.0",
    "category": "Manufacturing",
    "summary": "เก็บสูตรเตรียมยาของโรงพยาบาล และสร้าง BoM เพื่อผลิต",
    "author": "VPK",
    "license": "LGPL-3",
    "depends": ["mrp", "mail"],
    "data": [
        "security/drug_formula_security.xml",
        "security/ir.model.access.csv",
        "data/load_formulas.xml",
        "views/drug_formula_views.xml",
        "views/mrp_bom_views.xml",
    ],
    "installable": True,
    "application": False,
}
