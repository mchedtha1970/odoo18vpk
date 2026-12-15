# -*- coding: utf-8 -*-
"""สูตรยาโรงพยาบาล จาก docs/BoM vpk/formularส่งERP(1).docx
ชื่อส่วนประกอบยังไม่ผูกสินค้า ต้องจับคู่ก่อนสร้าง BoM
"""

FORMULAS = [
    {
        "name": "Methadone syrup",
        "subtitle": "",
        "code": "Mtd",
        "formula_type": "preparation",
        "standard_qty": 15.0,
        "uom_code": "ml",
        "shelf_life_value": 0,
        "shelf_life_unit": "",
        "instruction": "1. ตวง Methadone syrup จำนวน ................ml. ใส่ในกระบอกตวง แล้วปรับปริมาตรด้วย Base syrup จนครบ .........................ml.\n2. บรรจุ ยาเตรียมลงในภาชนะที่เตรียมไว้ ขวดละ 15 ml. พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Methadone syrup(10 mg/ml.)",
                "master_qty": 0.0,
                "uom_code": "",
                "qty_mode": "manual",
                "note": "ตามขนาด mg/day ต่อขวด 15 ml"
            },
            {
                "ingredient_name": "Base syrup",
                "master_qty": 15.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Paraben Conc.",
        "subtitle": "",
        "code": "PRB",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Methyl Paraben ทีละน้อย ใน Propylene Glycol 60 ml โดยใช้ความร้อนจาก hot plate ช่วยใ นการ\nคนจนได้สารละลายใส\n2. ค่อยๆเติมย Propyl Paraben ทีละน้อยในสารละลายจากข้อ 1.(ใช้ความร้อนจาก hot plate ช่วย)\n3. เทสารจากข้อ 2 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย Propylene Glycol จนครบ 100 ml. คนให้เข้ากัน\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Methyl Paraben",
                "master_qty": 10.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Propyl Paraben",
                "master_qty": 2.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Propylene Glycol",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Base Syrup",
        "subtitle": "",
        "code": "BS",
        "formula_type": "preparation",
        "standard_qty": 200.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. ผสม 70% Sorbitol , 95% Alcohol และ Syrup ในบีกเกอร์ คนให้เข้ากัน\n2. เติม Paraben Conc , SALA Essence,สีเหลือง ลงในสารละลายจากข้อ 1. คนให้เข้ากัน\n3. เทสารจากข้อ 2 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย DI water จนครบ 200 ml. คนให้เข้ากัน\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "70% Sorbitol",
                "master_qty": 40.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "95% Alcohol",
                "master_qty": 4.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Paraben Conc.",
                "master_qty": 2.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "SALA Essence",
                "master_qty": 0.2,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "สีเหลือง",
                "master_qty": 0.1,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Syrup",
                "master_qty": 80.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 200.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Chloral Hydrate Syrup",
        "subtitle": "",
        "code": "Cho",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 2,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Chloral Hydrate powder ใน DI water 10 ml.\n2. เติม Paraben Conc , Orange Essence และ Color Orange ลงในสารละลายจากข้อ 1. คนให้เข้ากัน\n3. เทสารจากข้อ 2 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย Syrup จนครบ 100 ml. คนให้เข้ากัน\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Chloral Hydrate powder",
                "master_qty": 10.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 10.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Paraben Conc.",
                "master_qty": 1.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Orange Essence",
                "master_qty": 0.3,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Color Orange",
                "master_qty": 0.4,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Syrup",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Lugol Solution",
        "subtitle": "(Free iodine 50 mg/ml , Total iodine 130 mg/ml)",
        "code": "LG",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Potassium Iodide ใน DI water 60 ml\n2. เติม Iodine Powder ทีละน้อยในสารละลายจากข้อ 1. คนจน Iodine powder ละลายหมด\n3. เทสารจากข้อ 2 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย DI water จนครบ 100 ml. คนให้เข้ากัน\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Iodine Powder",
                "master_qty": 5.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Potassium Iodide",
                "master_qty": 10.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "CMC mucilage",
        "subtitle": "",
        "code": "CMC",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. เติม CMC 1500 powder ทีละน้อยใน DI water 80 ml ค่อย ๆคนจนละลายโดยใช้ความร้อนจาก hot plate\nช่วยใ นการละลาย\n2. เติม Paraben Conc ลงในสารละลายจากข้อ 1. คนให้เข้ากัน\n3. ปรับปริมาตร ด้วย DI water จนครบ 100 ml. คนให้เข้ากัน\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "CMC 1500 Powder",
                "master_qty": 1.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Paraben Conc.",
                "master_qty": 1.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Vehicle type I",
        "subtitle": "",
        "code": "V1",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 3,
        "shelf_life_unit": "month",
        "instruction": "1. ผสม CMC Mucilage , 70% Sorbitol และ DI water ในบีกเกอร์ คนให้เข้ากัน\n2. เติม Paraben conc ลงในสารละลายจากข้อ 1. คนให้เข้ากัน\n3. ปรับปริมาตร ด้วย Syrup จนครบ 100 ml. คนให้เข้ากัน\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "CMC Mucilage",
                "master_qty": 14.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "70% Sorbitol",
                "master_qty": 20.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 5.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Paraben Conc.",
                "master_qty": 0.8,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Syrup",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Vehicle type II (2)",
        "subtitle": "",
        "code": "V2",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 3,
        "shelf_life_unit": "month",
        "instruction": "1. ผสม CMC Mucilage , 70% Sorbitol , Glycerine และ DI water 40 ml. ในบีกเกอร์ คนให้เข้ากัน\n2. เติม Paraben conc ลงในสารละลายจากข้อ 1. คนให้เข้ากัน\n3. ปรับปริมาตร ด้วย DI water จนครบ 100 ml.\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "CMC Mucilage",
                "master_qty": 14.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "70% Sorbitol",
                "master_qty": 20.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Glycerine",
                "master_qty": 1.5,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Paraben Conc.",
                "master_qty": 0.8,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Vehicle type III (3)",
        "subtitle": "",
        "code": "V3",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 3,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Citric Acid ใน DI water 2 ml.\n2. ปรับปริมาตร ด้วย Vehicle type IV จนครบ 100 ml. คนให้เข้ากัน\n3. บรรจุสารจากข้อ 2 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "DI water",
                "master_qty": 2.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Citric Acid",
                "master_qty": 0.1,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Vehicle type IV",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Vehicle type IV (4)",
        "subtitle": "",
        "code": "V4",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 3,
        "shelf_life_unit": "month",
        "instruction": "1. บด Sodium Benzoate ให้เป็นผงละเอียดในโกร่ง\n2. บดผสมผงยาด้วย Syrup จำนวนเล็กน้อยจนได้สารเนื้อเดียวกัน\n3. เจือจางสารจากข้อ 2 ด้วย Syrup ทีละน้อย และบดผสมให้เข้ากันทุกครั้ง\n4. เทสารที่ได้จากข้อ 3 ลงในกระบอกตวง แล้วปรับปริมาตรด้วย Syrup จนครบ 100 ml. คนให้เข้ากัน\n5. บรรจุสารจากข้อ 4 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Sodium Benzoate",
                "master_qty": 0.1,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Syrup",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Joulie’s Solution",
        "subtitle": "",
        "code": "JLS",
        "formula_type": "preparation",
        "standard_qty": 1000.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. ในการเตรียม 1 ลิตร ให้ละลาย sodium phosphate ด้วยน้ำ 600 ml\n2. ละลาย saccharin ด้วย DI 100 ml คนจนละลายหมด\n3. เติม Ortro-phophoric acid ลงในสารละลายข้อที่ 1ตามด้วย สารละลาย saccharin คนให้เข้ากัน\n4. เจือจาง paraben ด้วย DI 100 ml จากนั้นผสมลงในสารละลายข้อที่ 3คนให้เร็วและแรงป้องกันการตกตะกอน\n5. เติมสี และ Syrup ปรับปริมาตร จนครบ (เติม syrup หลังจากเติม paraben)\n6. บรรจุสารจากข้อ 5 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Sodium Phosphate Dibasic",
                "master_qty": 77.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Ortro-phosphoric acid",
                "master_qty": 34.69,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Paraben Conc.",
                "master_qty": 10.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Saccharin Sodium",
                "master_qty": 0.4,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Tartrazine Sol.",
                "master_qty": 0.35,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Simple Syrup",
                "master_qty": 90.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Distilled water",
                "master_qty": 1000.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Dobell solution",
        "subtitle": "",
        "code": "SMW",
        "formula_type": "preparation",
        "standard_qty": 40000.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Menthol ใน 95% Alcohol 160 ml\n2. ค่อยๆเติม Dettol ลงใน DI water 35000 ml. พร้อมทั้งคนให้เข้ากัน\n3. ค่อยๆเติม สารละลายในข้อที่ 1 คนให้เข้ากัน\n4. ปรับปริมาตรด้วย DI water จนครบ 40000 ml. คนให้เข้ากัน\n5. บรรจุสารจากข้อ 4 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Menthol",
                "master_qty": 4.8,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "95% Alcohol",
                "master_qty": 160.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Dettol Solution",
                "master_qty": 80.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 40000.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "2% Amitriptylline in cream base",
        "subtitle": "",
        "code": "2amtcb",
        "formula_type": "preparation",
        "standard_qty": 10.0,
        "uom_code": "g",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. นำเม็ดยา Amitriptylline ขนาด 25 mg จำนวน 8 เม็ด(ใช้ DI เล็กน้อยละลายเปลือก) แล้วนำโกร่งพร้อมยา ชั่ง\nน้ำหนัก ก่อนบดให้เป็นผงละเอียดในโกร่ง\n2. บดผสมผงยาด้วย cream base จำนวนเล็กน้อย อย่างช้าๆ จนได้สารเป็นเนื้อเดียวกัน\n3. บดผสมต่อด้วย cream base จนครบ 10 g แล้วบรรจุใส่ภาชนะ พร้อมปิดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Amitriptylline 25 mg",
                "master_qty": 8.0,
                "uom_code": "unit",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Cream, base",
                "master_qty": 10.0,
                "uom_code": "g",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "5% LCD in TA1",
        "subtitle": "",
        "code": "5LA1",
        "formula_type": "preparation",
        "standard_qty": 0.0,
        "uom_code": "",
        "shelf_life_value": 1,
        "shelf_life_unit": "year",
        "instruction": "1. แบ่ง Triamcinolone 0.1% cream จำนวนเล็กน้อย ลงในโกร่ง ค่อยๆ เติม Coal Tar Solution ทีละน้อย และบดผสมให้เข้ากันทุกครั้ง\n2. เติม Glycerin ทีละน้อย และบดผสมให้เข้ากันทุกครั้ง\n3. บดผสม Triamcinolone 0.1% cream ที่เหลือ โดยเติมทีละน้อย จนครบ 500 g.\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Coal Tar Solution",
                "master_qty": 27.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Glycerin",
                "master_qty": 11.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Triamcinolone 0.1% cream (T.O.)",
                "master_qty": 500.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "10% Urea in TA2",
        "subtitle": "",
        "code": "10UA2",
        "formula_type": "preparation",
        "standard_qty": 500.0,
        "uom_code": "g",
        "shelf_life_value": 1,
        "shelf_life_unit": "year",
        "instruction": "1. บด Urea powder ในโกร่งจนเป็นผงละเอียด\n2. บดผสมผง Urea ด้วย Triamcinolone 0.02% cream จำนวนเล็กน้อยจนได้สารเนื้อเดียวกัน\n3. เติม Triamcinolone 0.02% cream ทีละน้อย และบดผสมให้เข้ากันทุกครั้ง จนครบ 450 g.\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Urea powder",
                "master_qty": 50.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Triamcinolone 0.02% cream",
                "master_qty": 450.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "20% Urea in TA2",
        "subtitle": "",
        "code": "20UA2",
        "formula_type": "preparation",
        "standard_qty": 500.0,
        "uom_code": "g",
        "shelf_life_value": 1,
        "shelf_life_unit": "year",
        "instruction": "1. บด Urea powder ในโกร่งจนเป็นผงละเอียด\n2. บดผสมผง Urea ด้วย Triamcinolone 0.02% cream จำนวนเล็กน้อยจนได้สารเนื้อเดียวกัน\n3. เติม Triamcinolone 0.02% cream ทีละน้อย และบดผสมให้เข้ากันทุกครั้ง จนครบ 400 g.\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Urea powder",
                "master_qty": 100.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Triamcinolone 0.02% cream",
                "master_qty": 400.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "3% Salicylic Acid in TA1",
        "subtitle": "",
        "code": "3SA1",
        "formula_type": "preparation",
        "standard_qty": 0.0,
        "uom_code": "",
        "shelf_life_value": 1,
        "shelf_life_unit": "year",
        "instruction": "1. บด Salicylic Acid Powder ในโกร่งจนเป็นผงละเอียด\n2. บดผสมผงยาด้วย Liquid Paraffin ทีละน้อยและบดผสมจนได้สารเนื้อเดียวกัน\n3. เติม Triamcinolone 0.1% cream ทีละน้อย และบดผสมให้เข้ากันทุกครั้ง จนครบ 484.5 g.\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Salicylic Acid Powder",
                "master_qty": 15.5,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Liquid Paraffin",
                "master_qty": 7.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Triamcinolone 0.1% cream (poly-pharm)",
                "master_qty": 484.5,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "5% Salicylic Acid in TA1",
        "subtitle": "",
        "code": "5SA1",
        "formula_type": "preparation",
        "standard_qty": 0.0,
        "uom_code": "",
        "shelf_life_value": 1,
        "shelf_life_unit": "year",
        "instruction": "1. บด Salicylic Acid Powder ในโกร่งจนเป็นผงละเอียด\n2. บดผสมผงยาด้วย Liquid Paraffin ทีละน้อยและบดผสมจนได้สารเนื้อเดียวกัน\n3. เติม Triamcinolone 0.1% cream ทีละน้อย และบดผสมให้เข้ากันทุกครั้ง จนครบ 473.7 g.\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Salicylic Acid Powder",
                "master_qty": 26.3,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Liquid Paraffin",
                "master_qty": 11.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Triamcinolone 0.1% cream (poly-pharm)",
                "master_qty": 473.7,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "0.25% Ephedrine Solution",
        "subtitle": "",
        "code": "0.25E",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 2,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Ephedrine powder ใน NSS Irrigate 70 ml. คนจนผงยาละลายหมด\n2. เทสารจากข้อ 1 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย NSS Irrigate จนครบ 100 ml. คนให้เข้ากัน\n3. บรรจุยาเตรียมในขวดแก้วสีชา พร้อมติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Ephedrine powder",
                "master_qty": 0.25,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "NSS Irrigate",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "1 % Ephedrine Solution",
        "subtitle": "",
        "code": "1E",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 2,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Ephedrine powder ใน NSS Irrigate 70 ml. คนจนผงยาละลายหมด\n2. เทสารจากข้อ 1 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย NSS Irrigate จนครบ 100 ml. คนให้เข้ากัน\n3. บรรจุยาเตรียมในขวดแก้วสีชา พร้อมติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Ephedrine powder",
                "master_qty": 1.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "NSS Irrigate",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "2 % Ephedrine Solution",
        "subtitle": "",
        "code": "2E",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 2,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Ephedrine powder ใน NSS Irrigate 70 ml. คนจนผงยาละลายหมด\n2. เทสารจากข้อ 1 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย NSS Irrigate จนครบ 100 ml. คนให้เข้ากัน\n3. บรรจุยาเตรียมในขวดแก้วสีชา พร้อมติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Ephedrine powder",
                "master_qty": 2.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "NSS Irrigate",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "3 % Ephedrine Solution",
        "subtitle": "",
        "code": "3E",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 2,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Ephedrine powder ใน NSS Irrigate 70 ml. คนจนผงยาละลายหมด\n2. เทสารจากข้อ 1 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย NSS Irrigate จนครบ 100 ml. คนให้เข้ากัน\n3. บรรจุยาเตรียมในขวดแก้วสีชา พร้อมติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Ephedrine powder",
                "master_qty": 3.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "NSS Irrigate",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "10 % Magnesium Chloride Solution",
        "subtitle": "",
        "code": "10MgCl",
        "formula_type": "preparation",
        "standard_qty": 5000.0,
        "uom_code": "ml",
        "shelf_life_value": 3,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Magnesium Chloride powder ใน DI water 50 ml. คนจนผงยาละลายหมด\n2.ละลาย Paraben concentrate ใน DI water 40 ml\n3. ผสมสารละลาย ใน ข้อที่ 1 และ 2 เข้าด้วยกัน แล้วกรองผ่าน sterile gauze จากนั้นปรับปริมาตร ด้วย DI water\nจนครบ 100 ml. คนให้เข้ากัน\n3. บรรจุยาเตรียมในขวดที่เตรียมไว้ พร้อมติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Magnesium Chloride powder",
                "master_qty": 500.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Paraben concentration",
                "master_qty": 50.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 5000.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "50 % Silver Nitrate Solution",
        "subtitle": "",
        "code": "50SV",
        "formula_type": "preparation",
        "standard_qty": 50.0,
        "uom_code": "ml",
        "shelf_life_value": 3,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Silver nitrate powder ใน DI water 30 ml. คนจนผงยาละลายหมด\n2. เทสารจากข้อ 1 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย DI water จนครบ 50 ml. คนให้เข้ากัน\n3. บรรจุยาเตรียมในขวดแก้วสีชา พร้อมติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Silver nitrate powder",
                "master_qty": 25.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 50.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "0.5 % Silver Nitrate Solution",
        "subtitle": "",
        "code": "0.5SV",
        "formula_type": "preparation",
        "standard_qty": 40.0,
        "uom_code": "ml",
        "shelf_life_value": 3,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Silver nitrate powder ใน DI water 25 ml. คนจนผงยาละลายหมด\n2. เทสารจากข้อ 1 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย DI water จนครบ 40 ml. คนให้เข้ากัน\n3. บรรจุยาเตรียมในขวดแก้วสีชา พร้อมติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Silver nitrate powder",
                "master_qty": 0.2,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 40.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Sodium bicarbonate Ear Drops",
        "subtitle": "",
        "code": "SB",
        "formula_type": "preparation",
        "standard_qty": 6.0,
        "uom_code": "ml",
        "shelf_life_value": 90,
        "shelf_life_unit": "day",
        "instruction": "1. ดูด SWFI 100 ml. ใส่กลับใน ขวดเดิม\n2. ดูด Sodiumbicarbonate inj. 50 ml. ใส่ ในขวด SWFI 100 ml.\nผสมสารละลายให้เข้ากัน\n3. กลั้ว ตัวกรอง 0.22 ไมครอนด้วย SWFI\n4. บรรจุยาเตรียมข้อ 2 ปริมาตร 5 ml. ลงในขวดยาหยอดตา ผ่านตัวกรอง พร้อมติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Sodiumbicarbonate Inj",
                "master_qty": 2.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "SWFI",
                "master_qty": 4.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "90 % Trichloroacetic acid Solution",
        "subtitle": "",
        "code": "90tca",
        "formula_type": "preparation",
        "standard_qty": 10.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. ละลาย Trichloroacetic acid powder ทั้งหมด ใน DI water 6 ml. คนจนผงยาละลายหมด\n2. เทสารจากข้อ 1 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย DI water จนครบ 10 ml. คนให้เข้ากัน\n3. บรรจุยาเตรียมในขวดแก้วสีชา พร้อมติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Trichloroacetic acid powder",
                "master_qty": 9.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 10.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "70% Alcohol",
        "subtitle": "",
        "code": "70Alc",
        "formula_type": "preparation",
        "standard_qty": 22800.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. เท 95% Alcohol ลงในถังผสมที่ผ่านการ autoclave แล้ว\n2. เติม DI water และคนให้เข้ากันทุกครั้ง แล้วปรับปริมาตรจนครบ 22,800 ml.\n3. บรรจุสารจากข้อ 2 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "95% Alcohol",
                "master_qty": 16800.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": "GPO"
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 6000.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": "Otsuka"
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Water less",
        "subtitle": "",
        "code": "WTL",
        "formula_type": "preparation",
        "standard_qty": 1000.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. ผสม Glycerin , 5% Hibitane และ 70% Alcohol 900 ml. ในขวดพลาสติกขนาด 1000 ml\n2. ปรับปริมาตรด้วย 70% Alcohol จนครบ 1000 ml ผสมให้เข้ากัน\n3. ติดฉลากยาระบุชื่อ วันผลิต วันหมดอายุ วันที่เปิดใช้และวันหมดอายุหลังเปิดใช้",
        "line_ids": [
            {
                "ingredient_name": "Glycerin",
                "master_qty": 10.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "5% Hibitane",
                "master_qty": 5.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": "Polipharm"
            },
            {
                "ingredient_name": "70% Alcohol",
                "master_qty": 1000.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": "VCR"
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Hibitane in water Solution",
        "subtitle": "",
        "code": "HBW",
        "formula_type": "preparation",
        "standard_qty": 1000.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. ริน 5% Hibitane 100 มล.ใส่ลงในภาชนะ\n2. เติม DI water ให้ครบ 1,000 มล.และคนให้เข้ากัน พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Hibitane 5%",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": "Polipharm"
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 1000.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": "Otsuka"
            }
        ],
        "pack_ids": []
    },
    {
        "name": "SHOHOL’s SOLUTION",
        "subtitle": "",
        "code": "SHOHL",
        "formula_type": "preparation",
        "standard_qty": 240.0,
        "uom_code": "ml",
        "shelf_life_value": 1,
        "shelf_life_unit": "month",
        "instruction": "1. ละลายสาร Sodium citrate ทีละน้อย ใน Water Sterride 100 ml คนจนได้สารละลายใส\n2. ค่อยๆเติมสาร Citric acid ทีละน้อยในสารละลายจากข้อ 1. จนหมดและคนให้ละลายเข้ากัน\n3. เทสารจากข้อ 2 ลงในกระบอกตวง แล้วปรับปริมาตร ด้วย Water sterride จนครบ 240 ml. คนให้เข้ากัน\n4. บรรจุสารจากข้อ 3 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Sodium citrate",
                "master_qty": 24.0,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Citric acid",
                "master_qty": 33.6,
                "uom_code": "g",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Water steride. ( DI )",
                "master_qty": 240.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "50% Alcohol",
        "subtitle": "",
        "code": "Alc",
        "formula_type": "preparation",
        "standard_qty": 1000.0,
        "uom_code": "ml",
        "shelf_life_value": 6,
        "shelf_life_unit": "month",
        "instruction": "1. ตวง95% Alcohol ปริมาตร 526 ml แล้วเทลงในบีกเกอร์\n2. เท DI water ลงในบีกเกอร์และคนให้เข้ากันทุกครั้ง แล้วปรับปริมาตรจนครบ 1000 ml.\n3. บรรจุสารจากข้อ 2 ลงในภาชนะที่เตรียมไว้ พร้อมระบุรายละเอียดในฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "95% Alcohol",
                "master_qty": 526.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": "GPO"
            },
            {
                "ingredient_name": "DI water",
                "master_qty": 1000.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": "Otsuka"
            }
        ],
        "pack_ids": []
    },
    {
        "name": "5% Amitriptylline in cream base",
        "subtitle": "",
        "code": "5amtcb",
        "formula_type": "preparation",
        "standard_qty": 10.0,
        "uom_code": "g",
        "shelf_life_value": 3,
        "shelf_life_unit": "month",
        "instruction": "1. นำเม็ดยา Amitriptylline ขนาด 25 mg จำนวน20 เม็ด(ใช้ DI เล็กน้อยละลายเปลือก) แล้วนำโกร่งพร้อมยา ชั่ง\nน้ำหนัก ก่อนบดให้เป็นผงละเอียดในโกร่ง\n2. บดผสมผงยาด้วย cream base จำนวนเล็กน้อย อย่างช้าๆ จนได้สารเป็นเนื้อเดียวกัน\n3. บดผสมต่อด้วย cream base จนครบ 10 g แล้วบรรจุใส่ภาชนะ พร้อมปิดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "Amitriptylline 25 mg",
                "master_qty": 20.0,
                "uom_code": "unit",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Cream, base",
                "master_qty": 10.0,
                "uom_code": "g",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "24% Sucrose",
        "subtitle": "",
        "code": "24sc",
        "formula_type": "preparation",
        "standard_qty": 100.0,
        "uom_code": "ml",
        "shelf_life_value": 0,
        "shelf_life_unit": "",
        "instruction": "1. ใช้ syring ขนาด 50 ml ดูด 85%Simple Syrup ปริมาตร 28.2 ml\n2. ใช้ syring ขนาด 50 ml ดูด Water for injection ปริมาตร 28.2 ml ออกจากbag\n3. Add 85%Simple Syrup ปริมาตร 28.2 ml ลงใน bag WFI ในข้อ 2. กลับขวดไปมาเพื่อผสมให้เข้ากัน\n4. ใช้ syring ขนาด 5 ml ดูดสารละลายที่ได้ในข้อ 3. ปริมาตร 3 ml . จากนั้นผ่านแผ่นกรอง 0.22 ไมครอน ลงในขวดยาหยอดตา\n5. ปิดภาชนะบรรจุ ติดฉลากยา",
        "line_ids": [
            {
                "ingredient_name": "85%Simple Syrup",
                "master_qty": 28.2,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Water for injection",
                "master_qty": 100.0,
                "uom_code": "ml",
                "qty_mode": "qs",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Heparin 50 U/ ml",
        "subtitle": "",
        "code": "50hep",
        "formula_type": "preparation",
        "standard_qty": 50.5,
        "uom_code": "ml",
        "shelf_life_value": 21,
        "shelf_life_unit": "day",
        "instruction": "1. ใช้ syring ขนาด 50 ml ดูด NSS ปริมาตร 25 ml ออกจาก bag ขนาด 50ml\n2. ใช้ syring ขนาด 50 ml ดูด Water for injection ปริมาตร 25 ml Add ลงในข้อ 1. โดยผ่านแผ่นกรอง 0.22 ไมครอน กลับขวดไปมาเพื่อผสมให้เข้ากัน\n3. ใช้ syring ขนาด 3 ml ดูด Heparin 5000 u/ml ปริมาตร 0p.5 ml Add ลงในข้อ 1. โดยผ่านแผ่นกรอง 0.22 ไมครอน กลับขวดไปมาเพื่อผสมให้เข้ากัน\n4. ติดฉลากยาผู้เตรียม....................................",
        "line_ids": [
            {
                "ingredient_name": "Heparin 5000 u/ml",
                "master_qty": 0.5,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "NSS",
                "master_qty": 25.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Water for injection",
                "master_qty": 25.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            }
        ],
        "pack_ids": []
    },
    {
        "name": "Heparin 0.5 U/ ml (25 U/50 ml)",
        "subtitle": "",
        "code": "0.5hep",
        "formula_type": "preparation",
        "standard_qty": 50.5,
        "uom_code": "ml",
        "shelf_life_value": 21,
        "shelf_life_unit": "day",
        "instruction": "1. ใช้ syring ขนาด 50 ml ดูด NSS ปริมาตร 25 ml ออกจาก bag ขนาด 50ml\n2. ใช้ syring ขนาด 50 ml ดูด Water for injection ปริมาตร 25 ml Add ลงในข้อ 1. โดยผ่านแผ่นกรอง 0.22 ไมครอน กลับขวดไปมาเพื่อผสมให้เข้ากัน\n3. ใช้ syring ขนาด 3 ml ดูด Heparin 50 u/ml ปริมาตร 0.5 ml Add ลงในข้อ 1. โดยผ่านแผ่นกรอง 0.22 ไมครอน กลับขวดไปมาเพื่อผสมให้เข้ากัน\n4. ปิดภาชนะบรรจุ ติดฉลากยา ใส่ซองซิบสีแดงผู้เตรียม....................................",
        "line_ids": [
            {
                "ingredient_name": "Heparin 50 u/ml",
                "master_qty": 0.5,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "NSS",
                "master_qty": 25.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            },
            {
                "ingredient_name": "Water for injection",
                "master_qty": 25.0,
                "uom_code": "ml",
                "qty_mode": "fixed",
                "note": ""
            }
        ],
        "pack_ids": []
    }
]
