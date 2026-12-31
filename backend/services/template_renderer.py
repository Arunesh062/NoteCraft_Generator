"""
DOCX Template Rendering & Inspection Engine for NoteCraft AI.

Supports:
1. Rendering AI-generated Class Notes / Webinar Notes using any system default
   or user-customized template configuration (design, structure, formatting).
2. Rendering AI-generated notes INTO an uploaded custom .docx template while
   preserving page layout, margins, headers/footers, fonts, colors, tables,
   and paragraph/heading styles.
3. Inspecting an uploaded .docx file to extract real metadata for previews.
"""

import os
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


# ── Color & XML Helpers ────────────────────────────────────────
def _hex_clean(color: str, fallback: str = "1E293B") -> str:
    if not color or not isinstance(color, str):
        return fallback
    c = color.strip().lstrip("#")
    if re.fullmatch(r"[0-9A-Fa-f]{6}", c):
        return c.upper()
    if re.fullmatch(r"[0-9A-Fa-f]{3}", c):
        return "".join(ch * 2 for ch in c).upper()
    return fallback


def _rgb(color: str, fallback: str = "1E293B") -> RGBColor:
    c = _hex_clean(color, fallback)
    return RGBColor(int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def _set_cell_bg(cell, color: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    for existing in tc_pr.findall(qn("w:shd")):
        tc_pr.remove(existing)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), _hex_clean(color, "F2F2F2"))
    tc_pr.append(shd)


def _set_cell_margins(cell, top=80, bottom=80, left=120, right=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _set_para_shading(paragraph, color: str):
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), _hex_clean(color, "F1F5F9"))
    p_pr.append(shd)


def _set_para_left_border(paragraph, color: str, size: str = "18", space: str = "8"):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), size)
    left.set(qn("w:space"), space)
    left.set(qn("w:color"), _hex_clean(color, "3B82F6"))
    p_bdr.append(left)
    p_pr.append(p_bdr)


def _set_para_bottom_border(paragraph, color: str, size: str = "8", space: str = "3"):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), space)
    bottom.set(qn("w:color"), _hex_clean(color, "3B82F6"))
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _set_doc_background(doc: Document, hex_color: str):
    clean = _hex_clean(hex_color, "FFFFFF")
    if clean == "FFFFFF":
        return
    bg = OxmlElement("w:background")
    bg.set(qn("w:color"), clean)
    doc.element.insert(0, bg)
    settings = doc.settings.element
    disp_bg = OxmlElement("w:displayBackgroundShape")
    settings.append(disp_bg)


def _add_page_number_field(paragraph, font_name: str, font_size: int, color: str):
    def _field_run(instr_text: str):
        r1 = paragraph.add_run()
        r1.font.name = font_name
        r1.font.size = Pt(font_size)
        r1.font.color.rgb = _rgb(color)
        fb = OxmlElement("w:fldChar")
        fb.set(qn("w:fldCharType"), "begin")
        r1._r.append(fb)

        r2 = paragraph.add_run()
        r2.font.name = font_name
        r2.font.size = Pt(font_size)
        r2.font.color.rgb = _rgb(color)
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = instr_text
        r2._r.append(instr)

        r3 = paragraph.add_run()
        r3.font.name = font_name
        r3.font.size = Pt(font_size)
        r3.font.color.rgb = _rgb(color)
        fe = OxmlElement("w:fldChar")
        fe.set(qn("w:fldCharType"), "end")
        r3._r.append(fe)

    prefix = paragraph.add_run("Page ")
    prefix.font.name = font_name
    prefix.font.size = Pt(font_size)
    prefix.font.color.rgb = _rgb(color)
    _field_run("PAGE")
    mid = paragraph.add_run(" of ")
    mid.font.name = font_name
    mid.font.size = Pt(font_size)
    mid.font.color.rgb = _rgb(color)
    _field_run("NUMPAGES")


def _apply_table_borders(table, table_style: str, accent_color: str):
    tbl_pr = table._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(old)

    border_color = "CBD5E1" if table_style != "minimal" else "E2E8F0"
    if table_style == "minimal":
        borders = {
            "top": ("single", "6", accent_color),
            "bottom": ("single", "6", accent_color),
            "insideH": ("single", "4", border_color),
            "left": ("none", "0", "FFFFFF"),
            "right": ("none", "0", "FFFFFF"),
            "insideV": ("none", "0", "FFFFFF"),
        }
    else:
        borders = {
            "top": ("single", "6", border_color),
            "bottom": ("single", "6", border_color),
            "left": ("single", "4", border_color),
            "right": ("single", "4", border_color),
            "insideH": ("single", "4", border_color),
            "insideV": ("single", "4", border_color),
        }

    tbl_borders = OxmlElement("w:tblBorders")
    for side, (val, sz, col) in borders.items():
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), _hex_clean(col, "CBD5E1"))
        tbl_borders.append(el)
    tbl_pr.append(tbl_borders)


def _bullet_prefix(bullet_style: str) -> str:
    return {
        "disc": "• ",
        "circle": "◦ ",
        "square": "▪ ",
        "dash": "– ",
        "arrow": "▸ ",
    }.get(bullet_style, "• ")


def _apply_page_setup(section, design: dict):
    page_size = str(design.get("pageSize", "A4")).upper()
    orientation = str(design.get("orientation", "portrait")).lower()

    if page_size == "LETTER":
        width, height = Inches(8.5), Inches(11.0)
    elif page_size == "LEGAL":
        width, height = Inches(8.5), Inches(14.0)
    else:
        # A4
        width, height = Inches(8.27), Inches(11.69)

    if orientation == "landscape":
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width = height
        section.page_height = width
    else:
        section.orientation = WD_ORIENT.PORTRAIT
        section.page_width = width
        section.page_height = height

    margins = design.get("margins") or {}
    section.top_margin = Pt(max(18, min(120, float(margins.get("top", 48)))))
    section.bottom_margin = Pt(max(18, min(120, float(margins.get("bottom", 48)))))
    section.left_margin = Pt(max(18, min(120, float(margins.get("left", 50)))))
    section.right_margin = Pt(max(18, min(120, float(margins.get("right", 50)))))


# ── Content Extraction Helpers (No Fabrication) ────────────────
def _has_content(value) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(_has_content(item) for item in value)
    if isinstance(value, dict):
        return any(_has_content(v) for v in value.values())
    return True


def _get_section_data(data: dict, section_id: str):
    """Maps existing AI JSON fields cleanly to template section IDs."""
    mapping = {
        "overview": data.get("overview") or data.get("topic_overview") or data.get("webinar_overview"),
        "learning_objectives": data.get("learning_objectives"),
        "topics_covered": data.get("topics_covered"),
        "detailed_notes": data.get("detailed_notes") or data.get("main_discussion_points"),
        "important_concepts": data.get("important_concepts") or data.get("core_concepts"),
        "examples_demonstrations": data.get("examples_demonstrations") or data.get("examples") or data.get("speaker_highlights"),
        "code_technical_examples": data.get("code_technical_examples") or data.get("code_snippets"),
        "practical_tips": data.get("practical_tips") or data.get("important_points") or data.get("action_items"),
        "questions_and_answers": data.get("questions_and_answers") or data.get("doubts_and_clarifications"),
        "key_takeaways": data.get("key_takeaways"),
        "learning_resources": data.get("learning_resources") or data.get("references_and_resources"),
        "practice_questions": data.get("practice_questions"),
        "final_summary": data.get("final_summary") or data.get("session_summary"),
    }
    return mapping.get(section_id)


# ── Section Body Renderer ──────────────────────────────────────
def _render_section_content(
    doc: Document,
    section_id: str,
    raw_content,
    design: dict,
    formatting: dict,
):
    font_name = design.get("fontFamily", "Calibri")
    font_size = int(design.get("fontSize", 10))
    font_color = design.get("fontColor", "#1E293B")
    heading_color = design.get("headingColor", "#1E3A8A")
    accent_color = design.get("accentColor", "#3B82F6")
    callout_bg = design.get("calloutBg", "#F8FAFC")
    code_bg = design.get("codeBg", "#F1F5F9")
    line_spacing = float(design.get("lineSpacing", 1.15))
    para_spacing = int(design.get("paragraphSpacing", 6))

    bullet_style = formatting.get("bulletStyle", "disc")
    highlight_important = bool(formatting.get("highlightImportant", True))
    key_takeaways_style = formatting.get("keyTakeawaysStyle", "callout")
    code_style = formatting.get("codeStyle", "boxed")
    bullet = _bullet_prefix(bullet_style)

    def _style_para(p, after: Optional[int] = None):
        p.paragraph_format.line_spacing = line_spacing
        p.paragraph_format.space_after = Pt(para_spacing if after is None else after)
        return p

    def _add_run(p, text: str, bold=False, italic=False, color=None, size=None, name=None):
        r = p.add_run(str(text))
        r.bold = bold
        r.italic = italic
        r.font.name = name or font_name
        r.font.size = Pt(size if size is not None else font_size)
        r.font.color.rgb = _rgb(color or font_color)
        return r

    # 1. Plain string sections (overview, final_summary)
    if isinstance(raw_content, str):
        p = _style_para(doc.add_paragraph())
        if section_id == "final_summary" and highlight_important:
            _set_para_shading(p, callout_bg)
            _set_para_left_border(p, accent_color)
            p.paragraph_format.left_indent = Pt(8)
        _add_run(p, raw_content.strip())
        return

    if not isinstance(raw_content, list):
        return

    # 2. Key Takeaways (styled per formatting preference)
    if section_id == "key_takeaways":
        for item in raw_content:
            txt = str(item).strip()
            if not txt:
                continue
            p = _style_para(doc.add_paragraph(), after=4)
            if key_takeaways_style in ("callout", "highlight"):
                _set_para_shading(p, callout_bg)
                _set_para_left_border(p, accent_color, size="16", space="6")
                p.paragraph_format.left_indent = Pt(8)
            _add_run(p, f"{bullet}", bold=True, color=accent_color)
            _add_run(p, txt, bold=(key_takeaways_style == "highlight"))
        return

    # 3. Important / Practical Tips
    if section_id == "practical_tips":
        for item in raw_content:
            txt = str(item).strip()
            if not txt:
                continue
            p = _style_para(doc.add_paragraph(), after=4)
            if highlight_important:
                _set_para_shading(p, callout_bg)
                _set_para_left_border(p, accent_color, size="12", space="6")
                p.paragraph_format.left_indent = Pt(8)
            _add_run(p, f"{bullet}", bold=True, color=accent_color)
            _add_run(p, txt)
        return

    # 4. Detailed Notes
    if section_id == "detailed_notes":
        for idx, item in enumerate(raw_content, start=1):
            if isinstance(item, dict):
                title = item.get("topic_title") or item.get("topic_name") or f"Topic {idx}"
                expl = item.get("explanation") or item.get("summary") or ""
                kps = item.get("key_points") or []
                p_sub = _style_para(doc.add_paragraph(), after=2)
                p_sub.paragraph_format.space_before = Pt(5)
                _add_run(p_sub, f"{idx}. {title}", bold=True, color=heading_color, size=font_size + 1)
                if expl and str(expl).strip():
                    p_exp = _style_para(doc.add_paragraph(), after=3)
                    _add_run(p_exp, str(expl).strip())
                if isinstance(kps, str):
                    kps = [kps]
                for kp in kps:
                    if kp and str(kp).strip():
                        p_kp = _style_para(doc.add_paragraph(), after=2)
                        p_kp.paragraph_format.left_indent = Pt(14)
                        _add_run(p_kp, bullet, bold=True, color=accent_color)
                        _add_run(p_kp, str(kp).strip())
            elif isinstance(item, str) and item.strip():
                p = _style_para(doc.add_paragraph(), after=3)
                p.paragraph_format.left_indent = Pt(10)
                _add_run(p, bullet, bold=True, color=accent_color)
                _add_run(p, item.strip())
        return

    # 5. Important Concepts (Term + Definition)
    if section_id == "important_concepts":
        for item in raw_content:
            if isinstance(item, dict):
                term = item.get("term_or_concept") or item.get("term") or ""
                defn = item.get("definition_or_explanation") or item.get("explanation") or ""
                p = _style_para(doc.add_paragraph(), after=3)
                p.paragraph_format.left_indent = Pt(10)
                _add_run(p, bullet, bold=True, color=accent_color)
                if term:
                    _add_run(p, f"{term}: ", bold=True, color=heading_color)
                _add_run(p, str(defn).strip())
            elif isinstance(item, str) and item.strip():
                p = _style_para(doc.add_paragraph(), after=3)
                p.paragraph_format.left_indent = Pt(10)
                _add_run(p, bullet, bold=True, color=accent_color)
                _add_run(p, item.strip())
        return

    # 6. Code / Technical Examples
    if section_id == "code_technical_examples":
        is_dark = code_style == "dark"
        bg_hex = code_bg if is_dark else (code_bg if _hex_clean(code_bg) != "0F172A" else "F1F5F9")
        text_hex = "#F8FAFC" if is_dark else "#0F172A"
        for item in raw_content:
            if isinstance(item, dict):
                lang = item.get("language_or_context") or "Code"
                code = item.get("code_snippet") or ""
                expl = item.get("explanation") or ""
                p_lang = _style_para(doc.add_paragraph(), after=2)
                p_lang.paragraph_format.space_before = Pt(4)
                _add_run(p_lang, f"{lang}", bold=True, color=accent_color, size=max(9, font_size - 0.5))
                if code:
                    p_code = _style_para(doc.add_paragraph(), after=3)
                    p_code.paragraph_format.left_indent = Pt(10)
                    p_code.paragraph_format.right_indent = Pt(10)
                    if code_style in ("boxed", "dark"):
                        _set_para_shading(p_code, bg_hex)
                        _set_para_left_border(p_code, accent_color, size="12", space="6")
                    _add_run(p_code, code, color=text_hex, size=max(8.5, font_size - 0.5), name="Consolas")
                if expl and str(expl).strip():
                    p_exp = _style_para(doc.add_paragraph(), after=4)
                    _add_run(p_exp, f"Explanation: ", bold=True, size=max(9, font_size - 0.5))
                    _add_run(p_exp, str(expl).strip(), italic=True, size=max(9, font_size - 0.5))
            elif isinstance(item, str) and item.strip():
                p = _style_para(doc.add_paragraph(), after=3)
                _add_run(p, item.strip(), name="Consolas", size=max(8.5, font_size - 0.5))
        return

    # 7. Questions & Answers
    if section_id == "questions_and_answers":
        for item in raw_content:
            if isinstance(item, dict):
                q = item.get("question") or ""
                a = item.get("answer") or ""
                p_qa = _style_para(doc.add_paragraph(), after=5)
                if highlight_important:
                    _set_para_shading(p_qa, callout_bg)
                    p_qa.paragraph_format.left_indent = Pt(8)
                _add_run(p_qa, "Q: ", bold=True, color=heading_color)
                _add_run(p_qa, f"{q}\n", bold=True)
                _add_run(p_qa, "A: ", bold=True, color=accent_color)
                _add_run(p_qa, str(a))
            elif isinstance(item, str) and item.strip():
                p = _style_para(doc.add_paragraph(), after=3)
                _add_run(p, item.strip())
        return

    # 8. Generic list (topics_covered, examples, learning_objectives, resources, practice_questions)
    numbered = section_id in ("practice_questions", "learning_objectives")
    for idx, item in enumerate(raw_content, start=1):
        txt = str(item).strip() if not isinstance(item, dict) else (item.get("title") or item.get("text") or str(item))
        if not txt:
            continue
        p = _style_para(doc.add_paragraph(), after=2)
        p.paragraph_format.left_indent = Pt(12)
        prefix = f"{idx}. " if numbered else bullet
        _add_run(p, prefix, bold=True, color=accent_color)
        _add_run(p, txt)


# ── Main Structured Template Renderer ──────────────────────────
def render_notes_with_settings(data: dict, settings: dict, output_path: str):
    """
    Renders Class Notes or Webinar Notes JSON into a richly styled DOCX
    matching the provided customizationSettings (from a default or
    user-customized template).
    """
    design = settings.get("design") or {}
    structure = settings.get("structure") or {}
    formatting = settings.get("formatting") or {}

    font_name = design.get("fontFamily", "Calibri")
    font_size = int(design.get("fontSize", 10))
    font_color = design.get("fontColor", "#1E293B")
    heading_color = design.get("headingColor", "#1E3A8A")
    accent_color = design.get("accentColor", "#3B82F6")
    bg_color = design.get("backgroundColor", "#FFFFFF")
    table_header_bg = design.get("tableHeaderBg", "#EFF6FF")
    table_style = formatting.get("tableStyle", "grid")
    layout_variant = structure.get("layoutVariant", "standard")

    doc = Document()
    _set_doc_background(doc, bg_color)

    # Normal style defaults
    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(font_size)
    normal_style.font.color.rgb = _rgb(font_color)

    section = doc.sections[0]
    _apply_page_setup(section, design)

    # Header
    if structure.get("showHeader", True):
        header_text = structure.get("headerText") or ""
        inst_name = structure.get("institutionName") or ""
        full_hdr = " | ".join(part for part in [inst_name, header_text] if part.strip())
        if full_hdr:
            hdr_p = section.header.paragraphs[0]
            hdr_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            hr = hdr_p.add_run(full_hdr)
            hr.font.name = font_name
            hr.font.size = Pt(8.5)
            hr.font.color.rgb = _rgb(accent_color)

    # Footer
    if structure.get("showFooter", True) or structure.get("showPageNumbers", True):
        ftr_p = section.footer.paragraphs[0]
        ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer_text = structure.get("footerText") or ""
        if structure.get("showFooter", True) and footer_text:
            fr = ftr_p.add_run(footer_text + ("   •   " if structure.get("showPageNumbers", True) else ""))
            fr.font.name = font_name
            fr.font.size = Pt(8.5)
            fr.font.color.rgb = _rgb("64748B")
        if structure.get("showPageNumbers", True):
            _add_page_number_field(ftr_p, font_name, 8.5, "64748B")

    # Institution Banner (if provided)
    inst_name = (structure.get("institutionName") or "").strip()
    if inst_name:
        p_inst = doc.add_paragraph()
        p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_inst.paragraph_format.space_after = Pt(2)
        ri = p_inst.add_run(inst_name.upper())
        ri.bold = True
        ri.font.name = font_name
        ri.font.size = Pt(9.5)
        ri.font.color.rgb = _rgb(accent_color)

    # Document Title & Subtitle
    doc_title = structure.get("documentTitle") or "SESSION NOTES"
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(3)
    rt = p_title.add_run(doc_title)
    rt.bold = True
    rt.font.name = font_name
    rt.font.size = Pt(font_size + 7)
    rt.font.color.rgb = _rgb(heading_color)

    subtitle = (structure.get("subtitle") or "").strip()
    if subtitle:
        p_sub = doc.add_paragraph()
        p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_sub.paragraph_format.space_after = Pt(8)
        rs = p_sub.add_run(subtitle)
        rs.italic = True
        rs.font.name = font_name
        rs.font.size = Pt(font_size + 0.5)
        rs.font.color.rgb = _rgb("475569")

    # Divider under title
    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_after = Pt(8)
    _set_para_bottom_border(p_div, accent_color, size="12", space="2")

    # Metadata Table
    session_title = data.get("session_title") or data.get("title") or "Session Notes"
    date_val = data.get("date") or datetime.now().strftime("%Y-%m-%d")
    speaker = data.get("speaker_instructor") or data.get("instructor") or "Speaker / Instructor"
    session_type = data.get("session_type") or "Class / Webinar"
    subject = data.get("subject")

    meta_rows = [
        ("Title", str(session_title)),
        ("Date", str(date_val)),
        ("Speaker / Instructor", str(speaker)),
        ("Session Type", str(session_type)),
    ]
    if subject:
        meta_rows.insert(1, ("Subject", str(subject)))

    meta_table = doc.add_table(rows=len(meta_rows), cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _apply_table_borders(meta_table, table_style, accent_color)

    for idx, (label, val) in enumerate(meta_rows):
        cells = meta_table.rows[idx].cells
        cells[0].text = label
        cells[1].text = val
        _set_cell_bg(cells[0], table_header_bg)
        if table_style == "striped" and idx % 2 == 1:
            _set_cell_bg(cells[1], "F8FAFC")
        _set_cell_margins(cells[0], 70, 70, 120, 120)
        _set_cell_margins(cells[1], 70, 70, 120, 120)

        p0 = cells[0].paragraphs[0]
        p0.runs[0].bold = True
        p0.runs[0].font.name = font_name
        p0.runs[0].font.size = Pt(font_size - 0.5)
        p0.runs[0].font.color.rgb = _rgb(heading_color)

        p1 = cells[1].paragraphs[0]
        p1.runs[0].font.name = font_name
        p1.runs[0].font.size = Pt(font_size - 0.5)
        p1.runs[0].font.color.rgb = _rgb(font_color)

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # Ordered & visible sections
    sections_cfg = sorted(
        (structure.get("sections") or []),
        key=lambda s: s.get("order", 999),
    )

    # Special Cornell two-column rendering
    if layout_variant == "cornell":
        _render_cornell_layout(doc, data, sections_cfg, design, formatting)
    else:
        sec_num = 1
        for sec in sections_cfg:
            if not sec.get("visible", True):
                continue
            sid = sec.get("id")
            content = _get_section_data(data, sid)
            if not _has_content(content):
                continue

            label = sec.get("label") or sid.replace("_", " ").title()
            p_hdr = doc.add_paragraph()
            p_hdr.paragraph_format.space_before = Pt(10)
            p_hdr.paragraph_format.space_after = Pt(4)
            _set_para_bottom_border(p_hdr, accent_color, size="6", space="2")
            rh = p_hdr.add_run(f"{sec_num}. {label}")
            rh.bold = True
            rh.font.name = font_name
            rh.font.size = Pt(font_size + 2.5)
            rh.font.color.rgb = _rgb(heading_color)

            _render_section_content(doc, sid, content, design, formatting)
            sec_num += 1

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path)
    print(f"[TEMPLATE_RENDERER] Saved styled DOCX: {output_path}")


def _render_cornell_layout(doc: Document, data: dict, sections_cfg: List[dict], design: dict, formatting: dict):
    font_name = design.get("fontFamily", "Calibri")
    font_size = int(design.get("fontSize", 10))
    font_color = design.get("fontColor", "#1E293B")
    heading_color = design.get("headingColor", "#6D28D9")
    accent_color = design.get("accentColor", "#7C3AED")
    table_header_bg = design.get("tableHeaderBg", "#EDE9FE")
    callout_bg = design.get("calloutBg", "#F5F3FF")

    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _apply_table_borders(table, "grid", accent_color)

    hdr = table.rows[0].cells
    hdr[0].width = Inches(2.1)
    hdr[1].width = Inches(4.7)
    hdr[0].text = "CUES / KEYWORDS"
    hdr[1].text = "NOTES"
    for c in hdr:
        _set_cell_bg(c, table_header_bg)
        _set_cell_margins(c, 80, 80, 100, 100)
        r = c.paragraphs[0].runs[0]
        r.bold = True
        r.font.name = font_name
        r.font.size = Pt(font_size)
        r.font.color.rgb = _rgb(heading_color)

    summary_content = None
    for sec in sections_cfg:
        if not sec.get("visible", True):
            continue
        sid = sec.get("id")
        content = _get_section_data(data, sid)
        if not _has_content(content):
            continue
        if sid == "final_summary":
            summary_content = content
            continue

        row = table.add_row().cells
        row[0].width = Inches(2.1)
        row[1].width = Inches(4.7)
        _set_cell_margins(row[0], 70, 70, 100, 100)
        _set_cell_margins(row[1], 70, 70, 100, 100)
        _set_cell_bg(row[0], callout_bg)

        p_cue = row[0].paragraphs[0]
        rc = p_cue.add_run(sec.get("label") or sid.replace("_", " ").title())
        rc.bold = True
        rc.font.name = font_name
        rc.font.size = Pt(font_size)
        rc.font.color.rgb = _rgb(heading_color)

        p_note = row[1].paragraphs[0]
        text_lines = _flatten_content_lines(content)
        for i, line in enumerate(text_lines):
            if i > 0:
                p_note.add_run("\n")
            rn = p_note.add_run(line)
            rn.font.name = font_name
            rn.font.size = Pt(font_size - 0.5)
            rn.font.color.rgb = _rgb(font_color)

    if _has_content(summary_content):
        doc.add_paragraph().paragraph_format.space_after = Pt(6)
        p_sum_hdr = doc.add_paragraph()
        p_sum_hdr.paragraph_format.space_before = Pt(4)
        p_sum_hdr.paragraph_format.space_after = Pt(3)
        rs = p_sum_hdr.add_run("CORNELL SUMMARY")
        rs.bold = True
        rs.font.name = font_name
        rs.font.size = Pt(font_size + 1.5)
        rs.font.color.rgb = _rgb(heading_color)

        p_sum = doc.add_paragraph()
        _set_para_shading(p_sum, callout_bg)
        _set_para_left_border(p_sum, accent_color)
        p_sum.paragraph_format.left_indent = Pt(8)
        rs_txt = p_sum.add_run(str(summary_content).strip())
        rs_txt.font.name = font_name
        rs_txt.font.size = Pt(font_size)
        rs_txt.font.color.rgb = _rgb(font_color)


def _flatten_content_lines(content) -> List[str]:
    lines: List[str] = []
    if isinstance(content, str):
        return [content.strip()]
    if isinstance(content, list):
        for item in content:
            if isinstance(item, str) and item.strip():
                lines.append(f"• {item.strip()}")
            elif isinstance(item, dict):
                if "topic_title" in item or "topic_name" in item:
                    t = item.get("topic_title") or item.get("topic_name")
                    lines.append(f"▸ {t}")
                    if item.get("explanation"):
                        lines.append(f"  {item['explanation']}")
                    for kp in item.get("key_points") or []:
                        lines.append(f"  • {kp}")
                elif "term_or_concept" in item or "term" in item:
                    term = item.get("term_or_concept") or item.get("term")
                    defn = item.get("definition_or_explanation") or item.get("explanation") or ""
                    lines.append(f"• {term}: {defn}")
                elif "question" in item:
                    lines.append(f"Q: {item.get('question', '')}")
                    lines.append(f"A: {item.get('answer', '')}")
                elif "code_snippet" in item:
                    lines.append(f"[{item.get('language_or_context', 'Code')}]")
                    lines.append(item.get("code_snippet", ""))
                    if item.get("explanation"):
                        lines.append(f"  {item['explanation']}")
                else:
                    lines.append(f"• {str(item)}")
    return lines or [""]


# ── Uploaded Custom .DOCX Template Renderer ────────────────────
def _replace_placeholders_in_para(paragraph, replacements: Dict[str, str]):
    full_text = paragraph.text
    if "{{" not in full_text:
        return
    new_text = full_text
    for key, val in replacements.items():
        if key in new_text:
            new_text = new_text.replace(key, val)
    if new_text != full_text:
        # Preserve first run's formatting
        if paragraph.runs:
            first_run = paragraph.runs[0]
            first_run.text = new_text
            for r in paragraph.runs[1:]:
                r.text = ""
        else:
            paragraph.text = new_text


def _find_style(doc: Document, candidates: List[str]) -> Optional[str]:
    existing = {s.name for s in doc.styles}
    for name in candidates:
        if name in existing:
            return name
    return None


def _get_doc_primary_font(doc: Document) -> Tuple[str, float]:
    try:
        normal = doc.styles["Normal"]
        name = normal.font.name or "Calibri"
        size = normal.font.size.pt if normal.font.size else 10.5
        return name, float(size)
    except Exception:
        return "Calibri", 10.5


def render_notes_with_uploaded_docx(data: dict, template_path: str, output_path: str, category: str = "class_notes"):
    """
    Opens an uploaded .docx template file, preserves its layout, margins,
    headers/footers, styles, colors, tables, and fonts, replaces any
    {{PLACEHOLDER}} tokens found, and inserts the generated AI notes using
    the uploaded template's native styles.
    """
    if not os.path.exists(template_path):
        raise FileNotFoundError(f"Uploaded template file not found: {template_path}")

    doc = Document(template_path)
    primary_font, primary_size = _get_doc_primary_font(doc)

    title = str(data.get("session_title") or data.get("title") or "Session Notes")
    date_val = str(data.get("date") or datetime.now().strftime("%Y-%m-%d"))
    speaker = str(data.get("speaker_instructor") or data.get("instructor") or "Speaker / Instructor")
    session_type = str(data.get("session_type") or ("Webinar" if category == "webinar_notes" else "Class"))
    overview = str(data.get("overview") or "")
    summary = str(data.get("final_summary") or data.get("session_summary") or "")

    replacements = {
        "{{TITLE}}": title,
        "{{SESSION_TITLE}}": title,
        "{{DATE}}": date_val,
        "{{SPEAKER}}": speaker,
        "{{INSTRUCTOR}}": speaker,
        "{{SESSION_TYPE}}": session_type,
        "{{SUBJECT}}": str(data.get("subject") or session_type),
        "{{OVERVIEW}}": overview,
        "{{SUMMARY}}": summary,
    }

    # Replace placeholders across body paragraphs, tables, headers & footers
    for p in doc.paragraphs:
        _replace_placeholders_in_para(p, replacements)
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    _replace_placeholders_in_para(p, replacements)
    for sec in doc.sections:
        for p in sec.header.paragraphs:
            _replace_placeholders_in_para(p, replacements)
        for p in sec.footer.paragraphs:
            _replace_placeholders_in_para(p, replacements)

    # Detect existing styles from the uploaded document
    h1_style = _find_style(doc, ["Heading 1", "Title"])
    h2_style = _find_style(doc, ["Heading 2", "Subtitle"])
    bullet_style = _find_style(doc, ["List Bullet", "List Paragraph"])

    # Determine heading color from the uploaded template if present
    heading_color_hex = "1E3A8A"
    if h1_style:
        try:
            rgb = doc.styles[h1_style].font.color.rgb
            if rgb:
                heading_color_hex = str(rgb)
        except Exception:
            pass

    # Append a subtle separator if template already had content
    has_existing_body = any(p.text.strip() for p in doc.paragraphs)
    if has_existing_body:
        sep = doc.add_paragraph()
        sep.paragraph_format.space_before = Pt(8)
        sep.paragraph_format.space_after = Pt(6)
        _set_para_bottom_border(sep, heading_color_hex, size="6", space="2")

    # Document title & metadata header (if placeholders weren't replaced)
    already_has_title = any(title.lower() in p.text.lower() for p in doc.paragraphs if p.text.strip())
    if not already_has_title:
        p_title = doc.add_paragraph(style=h1_style) if h1_style else doc.add_paragraph()
        r = p_title.add_run(title)
        if not h1_style:
            r.bold = True
            r.font.name = primary_font
            r.font.size = Pt(primary_size + 6)
            r.font.color.rgb = _rgb(heading_color_hex)
        p_title.paragraph_format.space_after = Pt(6)

        p_meta = doc.add_paragraph()
        rm = p_meta.add_run(f"Date: {date_val}   |   Speaker / Instructor: {speaker}   |   Type: {session_type}")
        rm.font.name = primary_font
        rm.font.size = Pt(max(9, primary_size - 1))
        rm.italic = True
        p_meta.paragraph_format.space_after = Pt(8)

    # Render all populated sections using uploaded template styles
    ordered_sections = [
        ("overview", "Overview"),
        ("learning_objectives", "Learning Objectives"),
        ("topics_covered", "Topics Covered"),
        ("detailed_notes", "Detailed Notes"),
        ("important_concepts", "Important Concepts & Definitions"),
        ("examples_demonstrations", "Examples & Demonstrations"),
        ("code_technical_examples", "Code & Technical Examples"),
        ("practical_tips", "Important Points & Practical Tips"),
        ("questions_and_answers", "Questions & Answers"),
        ("key_takeaways", "Key Takeaways"),
        ("learning_resources", "Resources & References"),
        ("practice_questions", "Practice Questions"),
        ("final_summary", "Final Summary"),
    ]

    design_inherit = {
        "fontFamily": primary_font,
        "fontSize": int(round(primary_size)),
        "fontColor": "#1E293B",
        "headingColor": f"#{_hex_clean(heading_color_hex, '1E3A8A')}",
        "accentColor": f"#{_hex_clean(heading_color_hex, '1E3A8A')}",
        "calloutBg": "#F8FAFC",
        "codeBg": "#F1F5F9",
        "lineSpacing": 1.15,
        "paragraphSpacing": 5,
    }
    formatting_inherit = {
        "bulletStyle": "disc",
        "highlightImportant": True,
        "keyTakeawaysStyle": "callout",
        "codeStyle": "boxed",
    }

    sec_num = 1
    for sid, label in ordered_sections:
        content = _get_section_data(data, sid)
        if not _has_content(content):
            continue

        style_to_use = h2_style or h1_style
        p_hdr = doc.add_paragraph(style=style_to_use) if style_to_use else doc.add_paragraph()
        p_hdr.paragraph_format.space_before = Pt(10)
        p_hdr.paragraph_format.space_after = Pt(4)
        rh = p_hdr.add_run(f"{sec_num}. {label}")
        if not style_to_use:
            rh.bold = True
            rh.font.name = primary_font
            rh.font.size = Pt(primary_size + 2.5)
            rh.font.color.rgb = _rgb(heading_color_hex)

        _render_section_content(doc, sid, content, design_inherit, formatting_inherit)
        sec_num += 1

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path)
    print(f"[TEMPLATE_RENDERER] Saved DOCX rendered from uploaded template: {output_path}")


# ── Real Uploaded .DOCX Template Inspector (for Preview) ───────
def inspect_docx_template(file_path: str) -> dict:
    """
    Inspects an uploaded .docx file and extracts real formatting metadata
    and content structure so the frontend can display an accurate preview.
    """
    doc = Document(file_path)
    section = doc.sections[0]

    width_in = round(section.page_width.inches, 2) if section.page_width else 8.27
    height_in = round(section.page_height.inches, 2) if section.page_height else 11.69
    orientation = "landscape" if width_in > height_in else "portrait"

    if abs(width_in - 8.5) < 0.2 and abs(height_in - 11.0) < 0.2:
        page_size = "Letter"
    elif abs(width_in - 8.5) < 0.2 and abs(height_in - 14.0) < 0.2:
        page_size = "Legal"
    else:
        page_size = "A4"

    margins = {
        "top": round(section.top_margin.pt, 1) if section.top_margin else 72,
        "bottom": round(section.bottom_margin.pt, 1) if section.bottom_margin else 72,
        "left": round(section.left_margin.pt, 1) if section.left_margin else 72,
        "right": round(section.right_margin.pt, 1) if section.right_margin else 72,
    }

    headers = [p.text.strip() for p in section.header.paragraphs if p.text.strip()]
    footers = [p.text.strip() for p in section.footer.paragraphs if p.text.strip()]

    fonts = set()
    colors = set()
    headings = []
    sample_paragraphs = []
    placeholders = set()
    placeholder_re = re.compile(r"\{\{[A-Z0-9_]+\}\}")

    primary_font, primary_size = _get_doc_primary_font(doc)
    if primary_font:
        fonts.add(primary_font)

    for p in doc.paragraphs:
        txt = p.text.strip()
        if not txt:
            continue
        for match in placeholder_re.findall(txt):
            placeholders.add(match)
        style_name = p.style.name if p.style else "Normal"
        if style_name.startswith("Heading") or style_name == "Title":
            if len(headings) < 12:
                headings.append({"text": txt[:80], "style": style_name})
        elif len(sample_paragraphs) < 8:
            sample_paragraphs.append(txt[:160])

        for r in p.runs:
            if r.font.name:
                fonts.add(r.font.name)
            try:
                if r.font.color and r.font.color.rgb:
                    colors.add(f"#{str(r.font.color.rgb)}")
            except Exception:
                pass

    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for match in placeholder_re.findall(cell.text):
                    placeholders.add(match)

    return {
        "pageSize": page_size,
        "orientation": orientation,
        "widthInches": width_in,
        "heightInches": height_in,
        "margins": margins,
        "primaryFont": primary_font,
        "primaryFontSize": round(primary_size, 1),
        "fonts": sorted(list(fonts))[:8],
        "colors": sorted(list(colors))[:8],
        "headers": headers[:3],
        "footers": footers[:3],
        "hasHeader": bool(headers),
        "hasFooter": bool(footers),
        "tableCount": len(doc.tables),
        "paragraphCount": len([p for p in doc.paragraphs if p.text.strip()]),
        "headings": headings,
        "sampleParagraphs": sample_paragraphs,
        "placeholders": sorted(list(placeholders)),
    }
