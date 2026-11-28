#!/usr/bin/env python3
"""สไตล์กลางเอกสาร Word โปรเจกต์ VPK — ฟอนต์ Prompt + ฝังฟอนต์ใน .docx"""
from __future__ import annotations

import uuid
import zipfile
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from docx.oxml.ns import qn
from docx.shared import Pt

DOCS = Path(__file__).resolve().parent
FONT = "Prompt"
FONT_DIR = DOCS / "fonts" / "Prompt"
# Prompt ใหญ่กว่า TH Sarabun — แปลงขนาดที่ออกแบบไว้แบบ Sarabun
SCALE = 0.7

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
FONT_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/font"
ODTTF_CT = "application/vnd.openxmlformats-officedocument.obfuscatedFont"


def fs(sarabun_size: float) -> float:
    """ขนาด pt สำหรับ Prompt เมื่อเดิมออกแบบด้วยขนาด TH Sarabun."""
    return max(7.0, round(sarabun_size * SCALE * 2) / 2)


def set_run_font(run, size=16, bold=False, italic=False, color=None, font=FONT):
    run.font.name = font
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rFonts.set(qn(attr), font)


def _obfuscate_font(ttf_bytes, guid):
    key = guid.bytes_le
    out = bytearray(ttf_bytes)
    for i in range(min(32, len(out))):
        out[i] ^= key[i % 16]
    return bytes(out)


def embed_prompt_fonts(docx_path: str | Path) -> None:
    """ฝัง Prompt Regular/Bold ในไฟล์ .docx ที่บันทึกแล้ว (เปิดได้แม้เครื่องไม่มีฟอนต์)."""
    faces = (
        ("embedRegular", FONT_DIR / "Prompt-Regular.ttf", "promptRegular.odttf"),
        ("embedBold", FONT_DIR / "Prompt-Bold.ttf", "promptBold.odttf"),
    )
    if not all(ttf.is_file() for _t, ttf, _n in faces):
        return

    docx_path = Path(docx_path)
    ET.register_namespace("w", W_NS)
    ET.register_namespace("r", R_NS)
    ET.register_namespace("", CT_NS)

    with zipfile.ZipFile(docx_path, "r") as src:
        parts = {info.filename: src.read(info.filename) for info in src.infolist()}

    font_files = {}
    embed_meta = []
    for i, (tag, ttf, name) in enumerate(faces, 1):
        guid = uuid.uuid4()
        font_key = "{" + str(guid).upper() + "}"
        rid = f"rIdFont{i}"
        font_files[f"word/fonts/{name}"] = _obfuscate_font(ttf.read_bytes(), guid)
        embed_meta.append((tag, rid, font_key, name))

    font_table = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:fonts xmlns:w="{W_NS}" xmlns:r="{R_NS}">'
        f'<w:font w:name="{FONT}">'
        f'<w:charset w:val="00"/>'
        f'<w:family w:val="swiss"/>'
        f'<w:pitch w:val="variable"/>'
    )
    for tag, rid, font_key, _name in embed_meta:
        font_table += f'<w:{tag} r:id="{rid}" w:fontKey="{font_key}"/>'
    font_table += "</w:font></w:fonts>"
    parts["word/fontTable.xml"] = font_table.encode("utf-8")

    rels = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{PKG_REL_NS}">'
    )
    for _tag, rid, _key, name in embed_meta:
        rels += (
            f'<Relationship Id="{rid}" Type="{FONT_REL_TYPE}" '
            f'Target="fonts/{name}"/>'
        )
    rels += "</Relationships>"
    parts["word/_rels/fontTable.xml.rels"] = rels.encode("utf-8")

    ct_root = ET.fromstring(parts["[Content_Types].xml"])
    if not any(el.get("Extension") == "odttf" for el in ct_root.findall(f"{{{CT_NS}}}Default")):
        default = ET.SubElement(ct_root, f"{{{CT_NS}}}Default")
        default.set("Extension", "odttf")
        default.set("ContentType", ODTTF_CT)
    parts["[Content_Types].xml"] = ET.tostring(
        ct_root, encoding="utf-8", xml_declaration=True
    )

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
        for name, data in parts.items():
            dst.writestr(name, data)
        for name, data in font_files.items():
            dst.writestr(name, data)
    docx_path.write_bytes(buf.getvalue())


def finalize_docx(path: str | Path) -> Path:
    """เรียกหลัง Document.save — ฝังฟอนต์ Prompt."""
    path = Path(path)
    embed_prompt_fonts(path)
    return path