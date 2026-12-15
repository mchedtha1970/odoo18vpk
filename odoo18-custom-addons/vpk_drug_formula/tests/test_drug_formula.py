from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestDrugFormula(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Formula = cls.env["vpk.drug.formula"]
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")
        cls.finished = cls.env["product.product"].create(
            {"name": "ยาน้ำทดสอบ", "type": "consu", "is_storable": True}
        )
        cls.raw = cls.env["product.product"].create(
            {"name": "วัตถุดิบทดสอบ", "type": "consu", "is_storable": True}
        )

    def test_hospital_formulas_are_loaded_once(self):
        self.assertEqual(self.Formula.search_count([("code", "=", "PRB")]), 1)
        self.assertEqual(self.Formula.search_count([]), 36)
        self.Formula._load_hospital_formulas()
        self.assertEqual(self.Formula.search_count([("code", "=", "PRB")]), 1)
        base = self.Formula.search([("code", "=", "BS")])
        paraben = base.line_ids.filtered(lambda line: "Paraben" in line.ingredient_name)
        self.assertEqual(paraben.component_formula_id.code, "PRB")
        self.assertEqual(paraben.qty_mode, "fixed")
        water = base.line_ids.filtered(lambda line: line.qty_mode == "qs")
        self.assertTrue(water)

    def test_create_bom_keeps_only_fixed_components(self):
        formula = self.Formula.create(
            {
                "name": "ยาน้ำทดสอบ",
                "code": "TEST-SYR",
                "product_id": self.finished.id,
                "standard_qty": 100,
                "uom_id": self.uom_unit.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "ingredient_name": "วัตถุดิบ",
                            "product_id": self.raw.id,
                            "master_qty": 10,
                            "uom_id": self.uom_unit.id,
                            "qty_mode": "fixed",
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "ingredient_name": "น้ำ",
                            "product_id": self.raw.id,
                            "master_qty": 100,
                            "uom_id": self.uom_unit.id,
                            "qty_mode": "qs",
                        },
                    ),
                ],
            }
        )
        with self.assertRaises(UserError):
            formula.action_create_bom()
        formula.action_approve()
        formula.action_create_bom()
        self.assertEqual(len(formula.bom_id.bom_line_ids), 1)
        self.assertEqual(formula.bom_id.bom_line_ids.product_id, self.raw)
        self.assertEqual(formula.bom_id.bom_line_ids.product_qty, 10)
        self.assertEqual(formula.bom_id.product_qty, 100)
        self.assertIn("น้ำ", formula.bom_id.vpk_qs_component_note)
        formula.action_create_bom()
        self.assertEqual(self.env["mrp.bom"].search_count([("vpk_drug_formula_id", "=", formula.id)]), 1)
