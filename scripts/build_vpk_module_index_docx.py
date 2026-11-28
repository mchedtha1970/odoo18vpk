#!/usr/bin/env python3
"""Build Word doc from .cursor/rules/vpk-module-index.mdc"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
sys.path.insert(0, str(DOCS))

from docx_vpk_style import finalize_docx, fs, set_run_font  # noqa: E402

MDC = ROOT / ".cursor" / "rules" / "vpk-module-index.mdc"
OUT = DOCS / "ดัชนีโมดูล-VPK-vpk-module-index.docx"


def add_heading(doc: Document, text: str, level: int):
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        set_run_font(run, size=fs(20 if level == 1 else 16), bold=True)
    return p


def add_body(doc: Document, text: str):
    p = doc.add_paragraph(text)
    p.paragraph_format.space_after = Pt(6)
    for run in p.runs:
        set_run_font(run, size=fs(16))
    return p


def parse_modules(line: str) -> list[tuple[str, str]]:
    """Parse 'cat: `mod` desc · `mod2` desc2' -> list of (technical_name, description)."""
    if ":" not in line:
        return []
    _, rest = line.split(":", 1)
    parts = [p.strip() for p in rest.split("·") if p.strip()]
    out = []
    for part in parts:
        m = re.match(r"`([^`]+)`\s*(.*)", part)
        if m:
            out.append((m.group(1).strip(), m.group(2).strip()))
    return out


def add_module_table(doc: Document, category: str, rows: list[tuple[str, str]]):
    add_heading(doc, category, level=2)
    table = doc.add_table(rows=1 + len(rows), cols=2)
    table.style = "Table Grid"
    table.autofit = False
    table.columns[0].width = Cm(6.5)
    table.columns[1].width = Cm(10.5)

    hdr = table.rows[0].cells
    for i, label in enumerate(("ชื่อโมดูล (technical name)", "คำอธิบายสั้น")):
        p = hdr[i].paragraphs[0]
        run = p.add_run(label)
        set_run_font(run, size=fs(15), bold=True)

    for ri, (mod, desc) in enumerate(rows, start=1):
        c0, c1 = table.rows[ri].cells
        r0 = c0.paragraphs[0].add_run(mod)
        r0.font.name = "Consolas"
        r0.font.size = Pt(fs(14))
        r0.font.color.rgb = RGBColor(0x1A, 0x56, 0x8E)
        r1 = c1.paragraphs[0].add_run(desc)
        set_run_font(r1, size=fs(15))

    doc.add_paragraph()


def main():
    text = MDC.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.find("---", 3)
        if end != -1:
            text = text[end + 3 :].lstrip()

    lines = text.splitlines()
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = title.add_run("ดัชนีโมดูล VPK (Odoo 18 Custom Addons)")
    set_run_font(tr, size=fs(22), bold=True)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sr = sub.add_run("อ้างอิงจาก .cursor/rules/vpk-module-index.mdc")
    set_run_font(sr, size=fs(14), italic=True)
    doc.add_paragraph()

    in_index = False
    scope_paras: list[str] = []
    categories: list[tuple[str, list[tuple[str, str]]]] = []

    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            if "ดัชนี" in line:
                in_index = True
            continue
        if line.startswith("ห้าม") or line.startswith("แก้เฉพาะ") or line.startswith("`.cursorignore`"):
            scope_paras.append(line.replace("`", ""))
            continue
        if in_index and ":" in line and line.startswith(
            ("งบ", "จัดซื้อ", "การเงิน", "คลัง", "ครุ", "เอกสาร", "ข้อมูล")
        ):
            cat, _, _ = line.partition(":")
            modules = parse_modules(line)
            if modules:
                categories.append((cat.strip(), modules))

    add_heading(doc, "ขอบเขตและแนวทางเมื่อแก้โค้ด vpk_*", level=1)
    for para in scope_paras:
        add_body(doc, para)

    add_heading(doc, "ดัชนีโมดูลตามกลุ่มงาน", level=1)
    add_body(
        doc,
        "ตารางด้านล่างสรุปชื่อโมดูลทางเทคนิคและความหมายใช้งานสั้น ๆ "
        "ใช้เป็นแผนที่อ้างอิงเมื่อค้นหาโมดูลที่เกี่ยวข้องกับงานแต่ละด้าน",
    )

    for cat, mods in categories:
        add_module_table(doc, cat, mods)

    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    mr = meta.add_run(
        f"สร้างอัตโนมัติจาก {MDC.relative_to(ROOT)} · "
        f"โฟลเดอร์โมดูล: odoo18-custom-addons/vpk_*/"
    )
    set_run_font(mr, size=fs(12), italic=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    finalize_docx(OUT)
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()