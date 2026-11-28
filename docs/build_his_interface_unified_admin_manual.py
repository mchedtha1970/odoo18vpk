#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""รวมเอกสาร HIS Interface เป็นเล่มเดียวสำหรับผู้ดูแลระบบ

ลำดับ:
  ภาคที่ 1 การออกแบบ     ← เอกสารออกแบบ-HIS-Interface-ERP-VPK
  ภาคที่ 2 การกำหนด Spec ← REV-001, STK-001, STK-002
  ภาคที่ 3 การใช้งาน     ← คู่มือตั้งค่าเชื่อมต่อ HIS Interface

รัน: python3 docs/build_his_interface_unified_admin_manual.py
"""
from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_BREAK, WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
sys.path.insert(0, str(DOCS))
SPEC_DIR = ROOT / "odoo18-custom-addons" / "vpk_his_api" / "doc"
OUT_DIR = DOCS / "คู่มือการใช้งาน-ตามผังภาพรวม"
LATEST_DIR = OUT_DIR / "ล่าสุด"
STEM = "HIS-Interface-คู่มือผู้ดูแลระบบ"

_THAI_MONTHS = (
    "", "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม",
)


def thai_date(d: date | None = None) -> str:
    d = d or date.today()
    return f"{d.day} {_THAI_MONTHS[d.month]} พ.ศ. {d.year + 543}"


def next_rev(stem: str) -> tuple[int, Path]:
    rev_re = re.compile(rf"^{re.escape(stem)}-ver\.(\d+)\.docx$")
    existing = []
    for path in DOCS.glob(f"{stem}-ver.*.docx"):
        if path.name.startswith("~$"):
            continue
        m = rev_re.match(path.name)
        if m:
            existing.append(int(m.group(1)))
    rev = (max(existing) + 1) if existing else 1
    out = DOCS / f"{stem}-ver.{rev}.docx"
    if out.exists():
        raise FileExistsError(out)
    return rev, out


def ensure_docxcompose():
    try:
        from docxcompose.composer import Composer  # noqa: F401
    except ImportError:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "docxcompose", "-q"],
        )
    from docxcompose.composer import Composer

    return Composer


def trim_before_content(doc: Document) -> None:
    """ตัดหน้าปก/สารบัญของเล่มย่อย — เริ่มที่ Heading 1 หรือ บทที่ 1"""
    body = doc.element.body
    children = list(body)
    start_idx = None
    for i, el in enumerate(children):
        if el.tag == qn("w:sectPr"):
            continue
        if el.tag != qn("w:p"):
            continue
        p_pr = el.find(qn("w:pPr"))
        style_val = ""
        if p_pr is not None:
            p_style = p_pr.find(qn("w:pStyle"))
            if p_style is not None:
                style_val = p_style.get(qn("w:val")) or ""
        texts = [t.text for t in el.iter(qn("w:t")) if t.text]
        joined = "".join(texts).strip()
        if style_val.startswith("Heading1"):
            start_idx = i
            break
        if joined.startswith("บทที่ 1"):
            start_idx = i
            break
        if re.match(r"^1\.\s", joined):
            start_idx = i
            break
    if start_idx is None:
        return
    for el in children[:start_idx]:
        if el.tag != qn("w:sectPr"):
            body.remove(el)


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def generate_sources() -> dict[str, Path]:
    design = load_module(DOCS / "build_his_interface_design_docx.py", "his_design")
    design.build()
    revenue = load_module(SPEC_DIR / "build_revenue_spec.py", "his_rev")
    revenue.build()
    stock = load_module(SPEC_DIR / "build_stock_spec.py", "his_stk")
    stock.build()
    req = load_module(SPEC_DIR / "build_requisition_spec.py", "his_req")
    req.build()
    setup = load_module(DOCS / "build_his_interface_setup_manual.py", "his_setup")
    setup.build()

    setup_paths = sorted(
        OUT_DIR.glob("10-คู่มือการใช้งาน-การตั้งค่าเชื่อมต่อ-HIS-Interface-ver.*.docx"),
        key=lambda p: int(re.search(r"ver\.(\d+)", p.name).group(1)),
    )
    return {
        "design": DOCS / "เอกสารออกแบบ-HIS-Interface-ERP-VPK.docx",
        "rev": SPEC_DIR / "VPK-HIS-SPEC-REV-001-การรับข้อมูลรายได้.docx",
        "stk1": SPEC_DIR / "VPK-HIS-SPEC-STK-001-การตัดจ่ายยาจากการให้บริการ.docx",
        "stk2": SPEC_DIR / "VPK-HIS-SPEC-STK-002-การเบิกเติมคลัง.docx",
        "setup": setup_paths[-1],
    }


def add_part_banner(doc: Document, part_no: int, title: str, subtitle: str):
    doc.add_page_break()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(24)
    r = p.add_run(f"ภาคที่ {part_no}")
    r.bold = True
    r.font.size = Pt(22)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run(title)
    r2.bold = True
    r2.font.size = Pt(20)
    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r3 = p3.add_run(subtitle)
    r3.font.size = Pt(13)
    p4 = doc.add_paragraph()
    p4.add_run().add_break(WD_BREAK.PAGE)


def build_unified_cover(doc: Document, rev: int):
    from build_his_interface_design_docx import NAVY, TEAL, set_run_font
    paras = [
        ("โรงพยาบาลวชิระภูเก็ต", 20, True, NAVY),
        ("ระบบ ERP (Odoo 18) — HIS Interface", 15, False, TEAL),
        ("คู่มือผู้ดูแลระบบ", 26, True, NAVY),
        ("ติดตั้ง · กำหนดค่า · ทำความเข้าใจ Interface HIS", 16, False, TEAL),
    ]
    for text, size, bold, color in paras:
        para = doc.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = para.add_run(text)
        set_run_font(run, size=size, bold=bold, color=color)

    tbl = doc.add_table(rows=6, cols=2)
    rows = [
        ("รหัสเอกสาร", "VPK-HIS-ADMIN-001"),
        ("เวอร์ชันเอกสาร", f"{rev}.0"),
        ("วันที่จัดทำ", thai_date()),
        ("ผู้ใช้เอกสาร", "ผู้ดูแลระบบ / IT — ต้องเข้าใจการออกแบบ ติดตั้ง และกำหนดค่า"),
        (
            "โครงสร้างเล่ม",
            "ภาคที่ 1 การออกแบบ · ภาคที่ 2 การกำหนด Spec · ภาคที่ 3 การใช้งาน",
        ),
        (
            "แหล่งรวม",
            "VPK-HIS-IF-DD · SPEC REV/STK · คู่มือตั้งค่า HIS Interface",
        ),
    ]
    for i, (k, v) in enumerate(rows):
        tbl.rows[i].cells[0].text = k
        tbl.rows[i].cells[1].text = v

    intro = doc.add_paragraph()
    intro.paragraph_format.space_before = Pt(12)
    run = intro.add_run(
        "เล่มนี้รวมเอกสารที่เคยแยกไว้ให้อยู่ลำดับเดียวกัน: อ่านภาคที่ 1 เพื่อเข้าใจภาพรวม "
        "ภาคที่ 2 สำหรับรายละเอียด payload และกฎที่ HIS ต้องส่ง "
        "ภาคที่ 3 สำหรับเปิด API ให้สิทธิ์ จับคู่ข้อมูล และทดสอบบน ERP"
    )
    set_run_font(run, size=14)

    doc.add_page_break()
    toc_title = doc.add_paragraph()
    toc_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = toc_title.add_run("สารบัญ")
    set_run_font(tr, size=18, bold=True, color=NAVY)
    for line in [
        "ภาคที่ 1  การออกแบบ Interface (HIS ↔ ERP)",
        "ภาคที่ 2.1  VPK-HIS-SPEC-REV-001  รายได้และมัดจำ",
        "ภาคที่ 2.2  VPK-HIS-SPEC-STK-001  ตัดจ่ายยา/เวชภัณฑ์",
        "ภาคที่ 2.3  VPK-HIS-SPEC-STK-002  เบิกเติมคลัง",
        "ภาคที่ 3  การตั้งค่าและใช้งานบน ERP",
    ]:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.5)
        run = p.add_run(line)
        set_run_font(run, size=14)


# late import for Cm, Pt
from docx.shared import Cm, Pt  # noqa: E402


def compose_unified(sources: dict[str, Path], out: Path, rev: int):
    Composer = ensure_docxcompose()
    master = Document()
    build_unified_cover(master, rev)

    composer = Composer(master)

    parts = [
        (1, "การออกแบบ", "เอกสารออกแบบ HIS → ERP", ["design"]),
        (
            2,
            "การกำหนด Spec",
            "ข้อกำหนด payload สำหรับทีม HIS",
            ["rev", "stk1", "stk2"],
        ),
        (3, "การใช้งาน", "ติดตั้งและกำหนดค่าบน ERP", ["setup"]),
    ]

    for part_no, title, subtitle, keys in parts:
        add_part_banner(master, part_no, title, subtitle)
        for key in keys:
            path = sources[key]
            if not path.is_file():
                raise FileNotFoundError(path)
            sub = Document(str(path))
            trim_before_content(sub)
            composer.append(sub)

    composer.save(str(out))
    design = load_module(DOCS / "build_his_interface_design_docx.py", "his_design2")
    design.embed_prompt_fonts(out)
    return out


def build():
    sources = generate_sources()
    rev, out = next_rev(STEM)
    compose_unified(sources, out, rev)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    latest = LATEST_DIR / out.name
    LATEST_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out, latest)
    print(out)
    print(f"copied → {latest}")
    print("sources:")
    for k, v in sources.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    build()