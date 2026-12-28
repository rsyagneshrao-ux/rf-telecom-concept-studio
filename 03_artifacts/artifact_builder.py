"""Artifact packager building Markdown, Anki CSV, ReportLab PDF, and Word DOCX bundles."""

from __future__ import annotations

import argparse
import csv
import io
import shutil
import sys
from pathlib import Path
from typing import Any, Callable
from xml.sax.saxutils import escape as xml_escape

import docx
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
import matplotlib
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

try:
    from .math_renderer import render_latex_to_png
except ImportError:  # Allow running as a direct script (`python artifact_builder.py --self-test`)
    from math_renderer import render_latex_to_png

PROJECT_ROOT = Path(__file__).resolve().parent.parent
KEYFRAME_KEYS = ("frame_start", "frame_mid", "frame_peak")

# Palette constants
NAVY_HEX = "#0F2942"
TEAL_HEX = "#0D9488"
TEAL_DARK_HEX = "#0F766E"
SLATE_HEX = "#1E293B"
MUTED_HEX = "#475569"
BORDER_HEX = "#CBD5E1"
BG_SOFT_HEX = "#F8FAFC"
BG_ANALO_HEX = "#F0FDFA"
BG_STRIP_HEX = "#EFF6FF"
BG_EX_HEX = "#F1F5F9"

_PDF_FONTS_REGISTERED = False


def _esc(value: Any) -> str:
    """XML-escape arbitrary text safely for ReportLab Paragraph markup."""
    if value is None:
        return ""
    return xml_escape(str(value))


def _resolve_explainer_renderers() -> tuple[
    Callable[[dict[str, Any]], str],
    Callable[[dict[str, Any]], str],
]:
    """Delegate Markdown/CSV rendering to 01_explainer.explainer if available."""
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    try:
        explainer_mod = __import__("01_explainer.explainer", fromlist=[
            "render_explanation_markdown",
            "render_cue_cards_csv",
        ])
        md_fn = getattr(explainer_mod, "render_explanation_markdown", None)
        csv_fn = getattr(explainer_mod, "render_cue_cards_csv", None)
        if callable(md_fn) and callable(csv_fn):
            return md_fn, csv_fn
    except ImportError:
        pass
    return _fallback_render_explanation_markdown, _fallback_render_cue_cards_csv


def _fallback_render_explanation_markdown(concept: dict[str, Any]) -> str:
    """Standalone schema-compliant 4-layer Markdown renderer."""
    lines: list[str] = []
    title = concept["topic_title"]
    domain = concept["domain_category"].replace("_", " ").title()
    difficulty = concept["difficulty_level"].title()
    keywords = ", ".join(concept.get("keywords", []))

    lines.append(f"# {title}")
    lines.append("")
    lines.append(f"**Domain:** {domain} | **Level:** {difficulty} | **Keywords:** {keywords}")
    lines.append("")

    # Layer 1: 30-Second Intuition & Physical Analogy
    intuition = concept["intuition"]
    lines.append("## 1. 30-Second Physical Intuition & Analogy")
    lines.append("")
    lines.append(intuition["summary_30s"])
    lines.append("")
    lines.append(f"> **Physical Analogy:** {intuition['physical_analogy']}")
    lines.append("")
    lines.append("### Key Takeaways")
    for item in intuition["key_takeaways"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("### Common Misconceptions")
    lines.append("")
    lines.append("| Common Misconception | Physical Reality & Correction |")
    lines.append("|---|---|")
    for misc in intuition["common_misconceptions"]:
        m_txt = misc["misconception"].replace("|", "\\|")
        c_txt = misc["correction"].replace("|", "\\|")
        lines.append(f"| {m_txt} | {c_txt} |")
    lines.append("")

    # Layer 2: Mathematical & Maxwell Derivation
    lines.append("## 2. Mathematical & Electromagnetic Derivation")
    lines.append("")
    equations = sorted(concept["equations"], key=lambda e: e["step_number"])
    for eq in equations:
        lines.append(f"### Step {eq['step_number']}: {eq['title']}")
        lines.append("")
        lines.append("$$")
        lines.append(eq["latex"].strip())
        lines.append("$$")
        lines.append("")
        lines.append(eq["derivation_notes"])
        lines.append("")
        lines.append("| Symbol | Meaning | Unit |")
        lines.append("|---|---|---|")
        for var in eq["variables"]:
            meaning_esc = var["meaning"].replace("|", "\\|")
            unit_esc = var["unit"].replace("|", "\\|")
            lines.append(f"| `{var['symbol']}` | {meaning_esc} | {unit_esc} |")
        lines.append("")
        lines.append(f"**Worked Numerical Example:** {eq['typical_value_example']}")
        lines.append("")

    # Engineering Summary & Physical Parameters
    summary = concept["summary_table"]
    lines.append(f"### Summary Table: {summary['caption']}")
    lines.append("")
    lines.append("| " + " | ".join(h.replace("|", "\\|") for h in summary["headers"]) + " |")
    lines.append("|" + "|".join("---" for _ in summary["headers"]) + "|")
    for row in summary["rows"]:
        lines.append("| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |")
    lines.append("")

    lines.append("### Physical Parameters & Interactive Controls")
    lines.append("")
    lines.append("| Parameter | Symbol | Default | Range | Unit | Description |")
    lines.append("|---|---|---|---|---|---|")
    for p in concept["physical_parameters"]:
        desc_esc = p["description"].replace("|", "\\|")
        lines.append(
            f"| {p['label']} | `{p['symbol']}` | {p['default']} | {p['min']} to {p['max']} | {p['unit']} | {desc_esc} |"
        )
    lines.append("")

    lines.append("### RF Units & Notation Glossary")
    lines.append("")
    lines.append("| Symbol | Name | Standard Convention |")
    lines.append("|---|---|---|")
    for u in concept["units_glossary"]:
        name_esc = u["name"].replace("|", "\\|")
        conv_esc = u["convention"].replace("|", "\\|")
        lines.append(f"| `{u['symbol']}` | {name_esc} | {conv_esc} |")
    lines.append("")

    # Layer 3: Practical Ansys HFSS, Hardware & VNA Lab Insights
    lab = concept["hfss_lab_insights"]
    lines.append("## 3. Ansys HFSS, Hardware & VNA Lab Insights")
    lines.append("")
    lines.append("### Ansys HFSS Simulation Setup")
    for tip in lab["ansys_hfss_setup"]:
        lines.append(f"- {tip}")
    lines.append("")
    lines.append("### Hardware & VNA Measurement Tips")
    for tip in lab["hardware_vna_tips"]:
        lines.append(f"- {tip}")
    lines.append("")
    lines.append("### Lab Debugging Checklist")
    lines.append("")
    lines.append("| Symptom | Likely Cause | Recommended Fix |")
    lines.append("|---|---|---|")
    for item in lab["debugging_checklist"]:
        symp_esc = item["symptom"].replace("|", "\\|")
        cause_esc = item["likely_cause"].replace("|", "\\|")
        fix_esc = item["fix"].replace("|", "\\|")
        lines.append(f"| {symp_esc} | {cause_esc} | {fix_esc} |")
    lines.append("")

    # Layer 4: Active-Recall Cue Questions
    lines.append("## 4. Active-Recall Cue Questions")
    lines.append("")
    for card in concept["cue_cards"]:
        tags_str = ", ".join(card["tags"])
        lines.append(f"### {card['id']} ({card['difficulty']}) — {card['question']}")
        lines.append("")
        lines.append(f"*Tags:* `{tags_str}`")
        lines.append("")
        lines.append("<details>")
        lines.append("<summary>Reveal Answer</summary>")
        lines.append("")
        lines.append(card["answer"])
        lines.append("")
        lines.append("</details>")
        lines.append("")

    return "\n".join(lines)


def _fallback_render_cue_cards_csv(concept: dict[str, Any]) -> str:
    """Standalone RFC-4180 UTF-8 Anki CSV renderer with Front,Back,Tags columns."""
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, dialect="excel", quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    writer.writerow(["Front", "Back", "Tags"])
    slug = concept["topic_slug"]
    for card in concept["cue_cards"]:
        tags = " ".join([slug, card["difficulty"], *card["tags"]])
        writer.writerow([card["question"], card["answer"], tags])
    return buf.getvalue()


def _resolve_keyframes(
    concept: dict[str, Any],
    output_dir: Path,
    keyframe_paths: dict[str, Path] | None,
) -> list[dict[str, Any]]:
    """Resolve keyframe PNG paths and storyboard metadata in canonical order."""
    kf_meta = concept["motion_storyboard"]["keyframe_timestamps"]
    resolved: list[dict[str, Any]] = []
    for idx, key in enumerate(KEYFRAME_KEYS, start=1):
        meta = kf_meta[key]
        candidate: Path | None = None
        if keyframe_paths:
            raw = keyframe_paths.get(key) or keyframe_paths.get(f"{key}.png")
            if raw is not None:
                candidate = Path(raw)
        if candidate is None:
            candidate = output_dir / "keyframes" / meta["filename"]
        exists = candidate.exists() and candidate.is_file()
        width_px = 0
        height_px = 0
        if exists:
            with PILImage.open(candidate) as img:
                width_px, height_px = img.size
        resolved.append(
            {
                "index": idx,
                "key": key,
                "path": candidate,
                "exists": exists,
                "width_px": width_px,
                "height_px": height_px,
                "t_norm": meta["t_norm"],
                "caption": meta["caption"],
                "annotation": meta["annotation"],
            }
        )
    return resolved


def _fit_dimensions(
    width_px: int,
    height_px: int,
    *,
    max_width: float,
    max_height: float,
    source_dpi: float = 260.0,
    fill_width: bool = False,
) -> tuple[float, float]:
    """Compute proportional (width, height) in inches without stretching or clipping."""
    if width_px <= 0 or height_px <= 0:
        return max_width, min(max_height, max_width * 0.5)
    aspect = height_px / width_px
    if fill_width:
        w = max_width
        h = w * aspect
        if h > max_height:
            h = max_height
            w = h / aspect
        return w, h

    nat_w = width_px / source_dpi
    nat_h = height_px / source_dpi
    scale = min(1.0, max_width / nat_w, max_height / nat_h)
    return nat_w * scale, nat_h * scale


def _pre_render_equations(concept: dict[str, Any], dpi: int = 260) -> dict[str, tuple[bytes, int, int]]:
    """Render all concept equations once into high-DPI PNG bytes for PDF and DOCX."""
    rendered: dict[str, tuple[bytes, int, int]] = {}
    equations = sorted(concept["equations"], key=lambda e: e["step_number"])
    for eq in equations:
        rendered[eq["id"]] = render_latex_to_png(
            eq["latex"],
            dpi=dpi,
            fontsize=16,
            color=NAVY_HEX,
            background="transparent",
        )
    return rendered


# ---------------------------------------------------------------------------
# ReportLab PDF Generation
# ---------------------------------------------------------------------------

def _register_pdf_fonts() -> None:
    """Register Matplotlib's bundled DejaVu TrueType fonts for full Unicode RF coverage."""
    global _PDF_FONTS_REGISTERED
    if _PDF_FONTS_REGISTERED:
        return

    font_dir = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    font_files = {
        "DejaVuSans": font_dir / "DejaVuSans.ttf",
        "DejaVuSans-Bold": font_dir / "DejaVuSans-Bold.ttf",
        "DejaVuSans-Oblique": font_dir / "DejaVuSans-Oblique.ttf",
        "DejaVuSans-BoldOblique": font_dir / "DejaVuSans-BoldOblique.ttf",
        "DejaVuSansMono": font_dir / "DejaVuSansMono.ttf",
        "DejaVuSansMono-Bold": font_dir / "DejaVuSansMono-Bold.ttf",
    }
    for font_name, font_path in font_files.items():
        if not font_path.exists():
            raise FileNotFoundError(f"Required Matplotlib Unicode font missing: {font_path}")
        pdfmetrics.registerFont(TTFont(font_name, str(font_path)))

    pdfmetrics.registerFontFamily(
        "DejaVuSans",
        normal="DejaVuSans",
        bold="DejaVuSans-Bold",
        italic="DejaVuSans-Oblique",
        boldItalic="DejaVuSans-BoldOblique",
    )
    pdfmetrics.registerFontFamily(
        "DejaVuSansMono",
        normal="DejaVuSansMono",
        bold="DejaVuSansMono-Bold",
    )
    _PDF_FONTS_REGISTERED = True


def _build_pdf_styles() -> dict[str, ParagraphStyle]:
    """Create ReportLab styles backed exclusively by DejaVuSans Unicode fonts."""
    base = getSampleStyleSheet()["Normal"]
    return {
        "cover_title": ParagraphStyle(
            "RF_CoverTitle",
            parent=base,
            fontName="DejaVuSans-Bold",
            fontSize=17.5,
            leading=22,
            textColor=colors.white,
            spaceAfter=4,
        ),
        "cover_meta": ParagraphStyle(
            "RF_CoverMeta",
            parent=base,
            fontName="DejaVuSans",
            fontSize=9.5,
            leading=13,
            textColor=colors.HexColor("#CBE7F5"),
        ),
        "keywords": ParagraphStyle(
            "RF_Keywords",
            parent=base,
            fontName="DejaVuSans",
            fontSize=8.8,
            leading=12,
            textColor=colors.HexColor("#1E3A5F"),
        ),
        "h1": ParagraphStyle(
            "RF_H1",
            parent=base,
            fontName="DejaVuSans-Bold",
            fontSize=13,
            leading=17,
            textColor=colors.HexColor(NAVY_HEX),
            spaceBefore=12,
            spaceAfter=6,
            keepWithNext=True,
        ),
        "h2": ParagraphStyle(
            "RF_H2",
            parent=base,
            fontName="DejaVuSans-Bold",
            fontSize=10.8,
            leading=14.5,
            textColor=colors.HexColor(TEAL_DARK_HEX),
            spaceBefore=8,
            spaceAfter=4,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "RF_Body",
            parent=base,
            fontName="DejaVuSans",
            fontSize=9.5,
            leading=13.5,
            textColor=colors.HexColor(SLATE_HEX),
            spaceAfter=5,
        ),
        "analogy_title": ParagraphStyle(
            "RF_AnalogyTitle",
            parent=base,
            fontName="DejaVuSans-Bold",
            fontSize=9.5,
            leading=13,
            textColor=colors.HexColor(TEAL_DARK_HEX),
            spaceAfter=2,
        ),
        "bullet": ParagraphStyle(
            "RF_Bullet",
            parent=base,
            fontName="DejaVuSans",
            fontSize=9.3,
            leading=13,
            leftIndent=14,
            firstLineIndent=-10,
            textColor=colors.HexColor(SLATE_HEX),
            spaceAfter=3.5,
        ),
        "step_title": ParagraphStyle(
            "RF_StepTitle",
            parent=base,
            fontName="DejaVuSans-Bold",
            fontSize=10.5,
            leading=14,
            textColor=colors.HexColor(NAVY_HEX),
            spaceBefore=4,
            spaceAfter=4,
            keepWithNext=True,
        ),
        "example": ParagraphStyle(
            "RF_Example",
            parent=base,
            fontName="DejaVuSans",
            fontSize=9.0,
            leading=12.5,
            textColor=colors.HexColor("#1E293B"),
        ),
        "caption": ParagraphStyle(
            "RF_Caption",
            parent=base,
            fontName="DejaVuSans-Oblique",
            fontSize=8.8,
            leading=12,
            textColor=colors.HexColor(MUTED_HEX),
            alignment=1,  # Center
            spaceBefore=3,
            spaceAfter=2,
        ),
        "annotation": ParagraphStyle(
            "RF_Annotation",
            parent=base,
            fontName="DejaVuSans",
            fontSize=8.5,
            leading=11.5,
            textColor=colors.HexColor(TEAL_DARK_HEX),
            alignment=1,
            spaceAfter=8,
        ),
        "th": ParagraphStyle(
            "RF_TH",
            parent=base,
            fontName="DejaVuSans-Bold",
            fontSize=8.6,
            leading=11.5,
            textColor=colors.white,
        ),
        "td": ParagraphStyle(
            "RF_TD",
            parent=base,
            fontName="DejaVuSans",
            fontSize=8.5,
            leading=11.5,
            textColor=colors.HexColor(SLATE_HEX),
        ),
        "td_mono": ParagraphStyle(
            "RF_TDMono",
            parent=base,
            fontName="DejaVuSansMono-Bold",
            fontSize=8.3,
            leading=11.5,
            textColor=colors.HexColor(NAVY_HEX),
        ),
        "card_hdr": ParagraphStyle(
            "RF_CardHdr",
            parent=base,
            fontName="DejaVuSans-Bold",
            fontSize=9.2,
            leading=12.5,
            textColor=colors.HexColor(NAVY_HEX),
        ),
        "card_tag": ParagraphStyle(
            "RF_CardTag",
            parent=base,
            fontName="DejaVuSans-Oblique",
            fontSize=8.2,
            leading=11,
            textColor=colors.HexColor(TEAL_DARK_HEX),
            alignment=2,  # Right
        ),
    }


def _pdf_section_header(title: str, usable_width: float, styles: dict[str, ParagraphStyle]) -> Table:
    """Section heading with crisp bottom teal rule."""
    tbl = Table([[Paragraph(_esc(title), styles["h1"])]], colWidths=[usable_width])
    tbl.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LINEBELOW", (0, 0), (-1, -1), 1.4, colors.HexColor(TEAL_HEX)),
            ]
        )
    )
    return tbl


def _pdf_styled_table(
    headers: list[str],
    rows: list[list[tuple[str, bool]]],
    col_widths: list[float],
    styles: dict[str, ParagraphStyle],
) -> Table:
    """Build a ReportLab Table where every cell is a wrapped Paragraph with navy header & striping."""
    table_data: list[list[Paragraph]] = [
        [Paragraph(_esc(h), styles["th"]) for h in headers]
    ]
    for row in rows:
        table_data.append(
            [
                Paragraph(_esc(text), styles["td_mono"] if is_mono else styles["td"])
                for text, is_mono in row
            ]
        )

    tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
    style_cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, colors.HexColor(TEAL_HEX)),
    ]
    for r_idx in range(1, len(table_data)):
        bg = colors.HexColor(BG_SOFT_HEX) if r_idx % 2 == 1 else colors.white
        style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), bg))

    tbl.setStyle(TableStyle(style_cmds))
    return tbl


def _make_pdf_page_chrome(topic_title: str, meta_right: str, margin: float):
    """Return ReportLab onFirstPage and onLaterPages callbacks."""

    def _draw_footer(canvas_obj: Any, doc_obj: Any) -> None:
        page_w, _ = letter
        canvas_obj.saveState()
        canvas_obj.setStrokeColor(colors.HexColor(BORDER_HEX))
        canvas_obj.setLineWidth(0.6)
        footer_y = margin - 0.28 * inch
        canvas_obj.line(margin, footer_y + 11, page_w - margin, footer_y + 11)
        canvas_obj.setFont("DejaVuSans", 8.0)
        canvas_obj.setFillColor(colors.HexColor(MUTED_HEX))
        footer_text = f"RF & Telecom Concept Tutor — Study Guide | Page {canvas_obj.getPageNumber()}"
        canvas_obj.drawCentredString(page_w / 2.0, footer_y, footer_text)
        canvas_obj.restoreState()

    def on_first_page(canvas_obj: Any, doc_obj: Any) -> None:
        _draw_footer(canvas_obj, doc_obj)

    def on_later_pages(canvas_obj: Any, doc_obj: Any) -> None:
        page_w, page_h = letter
        canvas_obj.saveState()
        header_y = page_h - margin + 0.18 * inch
        canvas_obj.setFont("DejaVuSans-Bold", 8.2)
        canvas_obj.setFillColor(colors.HexColor(NAVY_HEX))
        canvas_obj.drawString(margin, header_y, topic_title[:75])
        canvas_obj.setFont("DejaVuSans", 8.0)
        canvas_obj.setFillColor(colors.HexColor(MUTED_HEX))
        canvas_obj.drawRightString(page_w - margin, header_y, meta_right)
        canvas_obj.setStrokeColor(colors.HexColor(BORDER_HEX))
        canvas_obj.setLineWidth(0.6)
        canvas_obj.line(margin, header_y - 4, page_w - margin, header_y - 4)
        canvas_obj.restoreState()
        _draw_footer(canvas_obj, doc_obj)

    return on_first_page, on_later_pages


def _build_study_guide_pdf(
    concept: dict[str, Any],
    pdf_path: Path,
    rendered_equations: dict[str, tuple[bytes, int, int]],
    keyframes: list[dict[str, Any]],
) -> None:
    """Build publication-grade Unicode-safe ReportLab PDF study guide."""
    _register_pdf_fonts()
    styles = _build_pdf_styles()

    margin = 0.68 * inch
    page_w, _ = letter
    usable_w = page_w - 2 * margin

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=letter,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=0.76 * inch,
        bottomMargin=0.76 * inch,
        title=concept["topic_title"],
        author="RF & Telecom Concept Tutor",
    )

    story: list[Any] = []
    domain_label = concept["domain_category"].replace("_", " ").upper()
    diff_label = concept["difficulty_level"].upper()
    keywords_str = "  •  ".join(concept.get("keywords", []))

    # Cover / Header Banner
    banner = Table(
        [
            [Paragraph(_esc(concept["topic_title"]), styles["cover_title"])],
            [
                Paragraph(
                    f"<b>DOMAIN:</b> {_esc(domain_label)}   |   <b>LEVEL:</b> {_esc(diff_label)}   |   <b>SCHEMA:</b> v{_esc(concept['schema_version'])}",
                    styles["cover_meta"],
                )
            ],
        ],
        colWidths=[usable_w],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(NAVY_HEX)),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (0, 0), 12),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                ("TOPPADDING", (0, 1), (0, 1), 2),
                ("BOTTOMPADDING", (0, 1), (0, 1), 12),
                ("LINEBELOW", (0, -1), (-1, -1), 3.0, colors.HexColor(TEAL_HEX)),
            ]
        )
    )
    story.append(banner)

    kw_strip = Table(
        [[Paragraph(f"<b>Key Concepts:</b> {_esc(keywords_str)}", styles["keywords"])]],
        colWidths=[usable_w],
    )
    kw_strip.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(BG_STRIP_HEX)),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
            ]
        )
    )
    story.append(kw_strip)
    story.append(Spacer(1, 8))

    # Section 1: 30-Second Physical Intuition & Analogy
    intuition = concept["intuition"]
    story.append(_pdf_section_header("1. Physical Intuition & Mental Model", usable_w, styles))
    story.append(Spacer(1, 6))
    story.append(Paragraph(_esc(intuition["summary_30s"]), styles["body"]))
    story.append(Spacer(1, 4))

    analogy_box = Table(
        [
            [Paragraph("Physical Analogy", styles["analogy_title"])],
            [Paragraph(_esc(intuition["physical_analogy"]), styles["body"])],
        ],
        colWidths=[usable_w],
    )
    analogy_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(BG_ANALO_HEX)),
                ("LINEBEFORE", (0, 0), (0, -1), 3.5, colors.HexColor(TEAL_HEX)),
                ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#99F6E4")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (0, 0), 7),
                ("BOTTOMPADDING", (0, 0), (0, 0), 1),
                ("TOPPADDING", (0, 1), (0, 1), 1),
                ("BOTTOMPADDING", (0, 1), (0, 1), 7),
            ]
        )
    )
    story.append(analogy_box)
    story.append(Spacer(1, 6))

    story.append(Paragraph("Key Takeaways", styles["h2"]))
    for item in intuition["key_takeaways"]:
        story.append(Paragraph(f"<font color='{TEAL_HEX}'>▪</font>  {_esc(item)}", styles["bullet"]))
    story.append(Spacer(1, 4))

    story.append(Paragraph("Common Misconceptions", styles["h2"]))
    misc_rows = [
        [(m["misconception"], False), (m["correction"], False)]
        for m in intuition["common_misconceptions"]
    ]
    story.append(
        _pdf_styled_table(
            ["Common Misconception", "Physical Reality & Correction"],
            misc_rows,
            [usable_w * 0.42, usable_w * 0.58],
            styles,
        )
    )
    story.append(Spacer(1, 10))

    # Section 2: Step-by-Step Mathematical & RF Derivation
    story.append(_pdf_section_header("2. Step-by-Step Mathematical & RF Derivation", usable_w, styles))
    story.append(Spacer(1, 6))

    equations = sorted(concept["equations"], key=lambda e: e["step_number"])
    for eq in equations:
        step_flow: list[Any] = []
        step_flow.append(
            Paragraph(
                f"Step {eq['step_number']}: {_esc(eq['title'])}",
                styles["step_title"],
            )
        )

        png_bytes, px_w, px_h = rendered_equations[eq["id"]]
        eq_w_in, eq_h_in = _fit_dimensions(
            px_w,
            px_h,
            max_width=(usable_w / inch) - 0.5,
            max_height=1.7,
            source_dpi=260.0,
            fill_width=False,
        )
        eq_img = RLImage(io.BytesIO(png_bytes), width=eq_w_in * inch, height=eq_h_in * inch, mask="auto")
        eq_img.hAlign = "CENTER"

        eq_box = Table([[eq_img]], colWidths=[usable_w])
        eq_box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(BG_SOFT_HEX)),
                    ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor(BORDER_HEX)),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        step_flow.append(eq_box)
        step_flow.append(Spacer(1, 5))
        step_flow.append(Paragraph(_esc(eq["derivation_notes"]), styles["body"]))

        var_rows = [
            [(v["symbol"], True), (v["meaning"], False), (v["unit"], True)]
            for v in eq["variables"]
        ]
        step_flow.append(
            _pdf_styled_table(
                ["Symbol", "Physical Meaning", "Unit"],
                var_rows,
                [usable_w * 0.16, usable_w * 0.64, usable_w * 0.20],
                styles,
            )
        )
        step_flow.append(Spacer(1, 4))

        ex_box = Table(
            [
                [
                    Paragraph(
                        f"<b>Worked Numerical Example:</b> {_esc(eq['typical_value_example'])}",
                        styles["example"],
                    )
                ]
            ],
            colWidths=[usable_w],
        )
        ex_box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(BG_EX_HEX)),
                    ("LINEBEFORE", (0, 0), (0, -1), 2.5, colors.HexColor(NAVY_HEX)),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        step_flow.append(ex_box)
        step_flow.append(Spacer(1, 10))
        story.append(KeepTogether(step_flow))

    # Section 3: Motion Study Keyframes
    story.append(_pdf_section_header("3. Electromagnetic Motion Study Keyframes", usable_w, styles))
    story.append(Spacer(1, 4))
    sb = concept["motion_storyboard"]
    story.append(
        Paragraph(
            f"<b>{_esc(sb['title'])}</b> — {_esc(sb['subtitle'])} "
            f"({sb['duration_sec']:.1f} s @ {sb['fps']} fps, {sb['total_frames']} frames)",
            styles["body"],
        )
    )
    story.append(Spacer(1, 4))

    for kf in keyframes:
        kf_flow: list[Any] = []
        if kf["exists"]:
            kf_w_in, kf_h_in = _fit_dimensions(
                kf["width_px"],
                kf["height_px"],
                max_width=min(6.2, usable_w / inch - 0.2),
                max_height=3.9,
                fill_width=True,
            )
            with kf["path"].open("rb") as fh:
                kf_bytes = fh.read()
            kf_img = RLImage(io.BytesIO(kf_bytes), width=kf_w_in * inch, height=kf_h_in * inch)
            kf_img.hAlign = "CENTER"
            kf_frame = Table([[kf_img]], colWidths=[usable_w])
            kf_frame.setStyle(
                TableStyle(
                    [
                        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor(BORDER_HEX)),
                        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            kf_flow.append(kf_frame)
        else:
            kf_flow.append(
                Paragraph(
                    f"<i>[Keyframe image unavailable at {_esc(kf['path'])}]</i>",
                    styles["caption"],
                )
            )

        kf_flow.append(
            Paragraph(
                f"<b>Figure {kf['index']} (t_norm = {kf['t_norm']:.2f}):</b> {_esc(kf['caption'])}",
                styles["caption"],
            )
        )
        kf_flow.append(
            Paragraph(
                f"<b>RF Observation:</b> {_esc(kf['annotation'])}",
                styles["annotation"],
            )
        )
        story.append(KeepTogether(kf_flow))

    # Section 4: Engineering Summary, Parameters & RF Notation Glossary
    story.append(
        _pdf_section_header("4. Engineering Summary, Parameters & RF Glossary", usable_w, styles)
    )
    story.append(Spacer(1, 5))

    sum_tbl_data = concept["summary_table"]
    story.append(Paragraph(f"Engineering Summary: {_esc(sum_tbl_data['caption'])}", styles["h2"]))
    n_cols = len(sum_tbl_data["headers"])
    col_w = usable_w / n_cols
    sum_rows = [[(cell, False) for cell in row] for row in sum_tbl_data["rows"]]
    story.append(_pdf_styled_table(sum_tbl_data["headers"], sum_rows, [col_w] * n_cols, styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Interactive Physical Parameters", styles["h2"]))
    param_rows = [
        [
            (p["label"], False),
            (p["symbol"], True),
            (f"{p['default']} ({p['min']}–{p['max']})", False),
            (p["unit"], True),
            (p["description"], False),
        ]
        for p in concept["physical_parameters"]
    ]
    story.append(
        _pdf_styled_table(
            ["Parameter", "Sym", "Default (Range)", "Unit", "Physical Role"],
            param_rows,
            [usable_w * 0.20, usable_w * 0.10, usable_w * 0.18, usable_w * 0.11, usable_w * 0.41],
            styles,
        )
    )
    story.append(Spacer(1, 8))

    story.append(Paragraph("RF Units & Notation Glossary", styles["h2"]))
    glossary_rows = [
        [(u["symbol"], True), (u["name"], False), (u["convention"], False)]
        for u in concept["units_glossary"]
    ]
    story.append(
        _pdf_styled_table(
            ["Symbol", "Quantity / Unit", "Standard RF Convention"],
            glossary_rows,
            [usable_w * 0.15, usable_w * 0.28, usable_w * 0.57],
            styles,
        )
    )
    story.append(Spacer(1, 10))

    # Section 5: Practical Ansys HFSS, Hardware & VNA Lab Debugging Insights
    story.append(
        _pdf_section_header("5. Ansys HFSS, Hardware & VNA Lab Debugging Insights", usable_w, styles)
    )
    story.append(Spacer(1, 4))
    lab = concept["hfss_lab_insights"]

    story.append(Paragraph("Ansys HFSS Simulation Setup", styles["h2"]))
    for tip in lab["ansys_hfss_setup"]:
        story.append(Paragraph(f"<font color='{TEAL_HEX}'>▪</font>  {_esc(tip)}", styles["bullet"]))

    story.append(Paragraph("Hardware & VNA Measurement Tips", styles["h2"]))
    for tip in lab["hardware_vna_tips"]:
        story.append(Paragraph(f"<font color='{TEAL_HEX}'>▪</font>  {_esc(tip)}", styles["bullet"]))
    story.append(Spacer(1, 4))

    story.append(Paragraph("Lab Debugging Checklist", styles["h2"]))
    dbg_rows = [
        [(d["symptom"], False), (d["likely_cause"], False), (d["fix"], False)]
        for d in lab["debugging_checklist"]
    ]
    story.append(
        _pdf_styled_table(
            ["Observed Symptom", "Likely Root Cause", "Recommended Fix"],
            dbg_rows,
            [usable_w * 0.30, usable_w * 0.35, usable_w * 0.35],
            styles,
        )
    )
    story.append(Spacer(1, 10))

    # Section 6: Active-Recall Cue Cards
    story.append(_pdf_section_header("6. Active-Recall Cue Cards", usable_w, styles))
    story.append(Spacer(1, 6))

    for card in concept["cue_cards"]:
        tags_text = f"[{card['difficulty']}]  " + ", ".join(card["tags"])
        card_tbl = Table(
            [
                [
                    Paragraph(f"<b>{_esc(card['id'])}</b>", styles["card_hdr"]),
                    Paragraph(_esc(tags_text), styles["card_tag"]),
                ],
                [
                    Paragraph(f"<b>Q:</b> {_esc(card['question'])}", styles["body"]),
                    "",
                ],
                [
                    Paragraph(f"<b>A:</b> {_esc(card['answer'])}", styles["body"]),
                    "",
                ],
            ],
            colWidths=[usable_w * 0.55, usable_w * 0.45],
        )
        card_tbl.setStyle(
            TableStyle(
                [
                    ("SPAN", (0, 1), (1, 1)),
                    ("SPAN", (0, 2), (1, 2)),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(BG_STRIP_HEX)),
                    ("BACKGROUND", (0, 1), (-1, 1), colors.white),
                    ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor(BG_SOFT_HEX)),
                    ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor(BORDER_HEX)),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(BORDER_HEX)),
                    ("LINEBEFORE", (0, 0), (0, -1), 2.8, colors.HexColor(TEAL_HEX)),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        story.append(KeepTogether([card_tbl, Spacer(1, 7)]))

    on_first, on_later = _make_pdf_page_chrome(
        concept["topic_title"],
        f"{domain_label} | {diff_label}",
        margin,
    )
    doc.build(story, onFirstPage=on_first, onLaterPages=on_later)


# ---------------------------------------------------------------------------
# python-docx Word Document Generation
# ---------------------------------------------------------------------------

def _docx_set_cell_shading(cell: Any, fill_hex: str) -> None:
    """Apply OOXML w:shd background fill to a table cell."""
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex.lstrip("#")}"/>')
    cell._tc.get_or_add_tcPr().append(shd)


def _docx_set_cell_margins(cell: Any, top: int = 80, bottom: int = 80, left: int = 120, right: int = 120) -> None:
    """Set explicit cell padding in dxa (twips)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _docx_set_table_borders(table: Any, border_hex: str = "CBD5E1") -> None:
    """Apply clean subtle borders around all cells of a Word table."""
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _docx_set_row_options(row: Any, *, is_header: bool = False, cant_split: bool = True) -> None:
    """Configure row cantSplit and optional repeat-header (tblHeader)."""
    tr_pr = row._tr.get_or_add_trPr()
    if cant_split:
        tr_pr.append(OxmlElement("w:cantSplit"))
    if is_header:
        tr_pr.append(OxmlElement("w:tblHeader"))


def _docx_add_bottom_border(paragraph: Any, color_hex: str = "0D9488", sz: str = "12") -> None:
    """Add a crisp bottom accent rule to a Word paragraph."""
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color_hex.lstrip("#")}"/>'
        f"</w:pBdr>"
    )
    p_pr.append(p_bdr)


def _docx_add_page_number_field(run: Any) -> None:
    """Insert an automatic Word PAGE field into a run."""
    fld_begin = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instr = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fld_sep = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fld_end = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def _docx_configure_styles(doc: docx.Document) -> None:
    """Configure 11pt Normal body style and navy/teal Heading 1 & Heading 2 styles."""
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15
    r_pr = normal.element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        r_fonts.set(qn(attr), "Calibri")

    h1 = doc.styles["Heading 1"]
    h1.font.name = "Calibri"
    h1.font.size = Pt(14.5)
    h1.font.bold = True
    h1.font.color.rgb = RGBColor(0x0F, 0x29, 0x42)
    h1.paragraph_format.space_before = Pt(14)
    h1.paragraph_format.space_after = Pt(6)
    h1.paragraph_format.keep_with_next = True

    h2 = doc.styles["Heading 2"]
    h2.font.name = "Calibri"
    h2.font.size = Pt(12)
    h2.font.bold = True
    h2.font.color.rgb = RGBColor(0x0F, 0x76, 0x6E)
    h2.paragraph_format.space_before = Pt(10)
    h2.paragraph_format.space_after = Pt(4)
    h2.paragraph_format.keep_with_next = True


def _docx_add_heading1(doc: docx.Document, text: str) -> Any:
    p = doc.add_heading(text, level=1)
    _docx_add_bottom_border(p, TEAL_HEX, sz="10")
    return p


def _docx_add_body(doc: docx.Document, text: str, *, bold_prefix: str | None = None) -> Any:
    """Add an 11pt body paragraph cleanly inheriting Normal style."""
    p = doc.add_paragraph(style="Normal")
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.bold = True
        r_pre.font.size = Pt(11)
        r_pre.font.color.rgb = RGBColor(0x0F, 0x29, 0x42)
    r_txt = p.add_run(text)
    r_txt.font.size = Pt(11)
    return p


def _docx_add_bullet(doc: docx.Document, text: str) -> Any:
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.left_indent = Inches(0.25)
    p.paragraph_format.first_line_indent = Inches(-0.15)
    p.paragraph_format.space_after = Pt(4)
    bullet_run = p.add_run("▪  ")
    bullet_run.font.size = Pt(11)
    bullet_run.font.color.rgb = RGBColor(0x0D, 0x94, 0x88)
    body_run = p.add_run(text)
    body_run.font.size = Pt(11)
    return p


def _docx_add_styled_table(
    doc: docx.Document,
    headers: list[str],
    rows: list[list[str]],
    col_widths_in: list[float],
) -> Any:
    """Create a styled navy-header, alternating-row-shaded Word table with explicit widths."""
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    _docx_set_table_borders(tbl)

    # Header row
    hdr_row = tbl.rows[0]
    _docx_set_row_options(hdr_row, is_header=True, cant_split=True)
    for c_idx, h_text in enumerate(headers):
        cell = hdr_row.cells[c_idx]
        cell.width = Inches(col_widths_in[c_idx])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _docx_set_cell_shading(cell, NAVY_HEX)
        _docx_set_cell_margins(cell, top=90, bottom=90, left=110, right=110)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(h_text)
        run.bold = True
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    # Data rows
    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[r_idx + 1]
        _docx_set_row_options(row, is_header=False, cant_split=True)
        bg_hex = BG_SOFT_HEX if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row_vals):
            cell = row.cells[c_idx]
            cell.width = Inches(col_widths_in[c_idx])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            _docx_set_cell_shading(cell, bg_hex)
            _docx_set_cell_margins(cell, top=75, bottom=75, left=110, right=110)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.12
            run = p.add_run(str(val))
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    spacer = doc.add_paragraph(style="Normal")
    spacer.paragraph_format.space_after = Pt(4)
    return tbl


def _docx_add_callout_box(
    doc: docx.Document,
    title: str,
    body: str,
    *,
    fill_hex: str,
    accent_hex: str,
    total_width_in: float = 7.0,
) -> None:
    """Add a single-cell shaded callout box with a thick left accent border."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    cell = tbl.rows[0].cells[0]
    cell.width = Inches(total_width_in)
    _docx_set_row_options(tbl.rows[0], cant_split=True)
    _docx_set_cell_shading(cell, fill_hex)
    _docx_set_cell_margins(cell, top=100, bottom=100, left=160, right=140)
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{accent_hex.lstrip("#")}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f"</w:tcBorders>"
    )
    tc_pr.append(borders)

    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    r_title = p.add_run(title)
    r_title.bold = True
    r_title.font.size = Pt(11)
    r_title.font.color.rgb = RGBColor(0x0F, 0x76, 0x6E)

    p2 = cell.add_paragraph(style="Normal")
    p2.paragraph_format.space_after = Pt(0)
    r_body = p2.add_run(body)
    r_body.font.size = Pt(11)

    sp = doc.add_paragraph(style="Normal")
    sp.paragraph_format.space_after = Pt(4)


def _build_study_guide_docx(
    concept: dict[str, Any],
    docx_path: Path,
    rendered_equations: dict[str, tuple[bytes, int, int]],
    keyframes: list[dict[str, Any]],
) -> None:
    """Build editable 11pt Word document with styled tables and embedded high-DPI PNGs."""
    doc = docx.Document()
    _docx_configure_styles(doc)

    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11.0)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    usable_w_in = 7.0

    # Header & Footer
    section.different_first_page_header_footer = False
    hdr_p = section.header.paragraphs[0]
    hdr_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hdr_run = hdr_p.add_run(concept["topic_title"])
    hdr_run.font.size = Pt(9)
    hdr_run.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    ftr_p = section.footer.paragraphs[0]
    ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ftr_run = ftr_p.add_run("RF & Telecom Concept Tutor — Study Guide  |  Page ")
    ftr_run.font.size = Pt(9)
    ftr_run.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
    pg_run = ftr_p.add_run()
    pg_run.font.size = Pt(9)
    pg_run.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
    _docx_add_page_number_field(pg_run)

    # Styled Navy Title Banner Block
    domain_label = concept["domain_category"].replace("_", " ").upper()
    diff_label = concept["difficulty_level"].upper()
    keywords_str = "  •  ".join(concept.get("keywords", []))

    banner_tbl = doc.add_table(rows=2, cols=1)
    banner_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    banner_tbl.autofit = False

    c0 = banner_tbl.rows[0].cells[0]
    c0.width = Inches(usable_w_in)
    _docx_set_cell_shading(c0, NAVY_HEX)
    _docx_set_cell_margins(c0, top=160, bottom=140, left=180, right=180)
    p_title = c0.paragraphs[0]
    p_title.paragraph_format.space_after = Pt(4)
    r_title = p_title.add_run(concept["topic_title"])
    r_title.bold = True
    r_title.font.size = Pt(18)
    r_title.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    p_meta = c0.add_paragraph()
    p_meta.paragraph_format.space_after = Pt(0)
    r_meta = p_meta.add_run(
        f"DOMAIN: {domain_label}   |   LEVEL: {diff_label}   |   SCHEMA: v{concept['schema_version']}"
    )
    r_meta.font.size = Pt(9.5)
    r_meta.font.color.rgb = RGBColor(0xCB, 0xE7, 0xF5)

    c1 = banner_tbl.rows[1].cells[0]
    c1.width = Inches(usable_w_in)
    _docx_set_cell_shading(c1, BG_STRIP_HEX)
    _docx_set_cell_margins(c1, top=80, bottom=80, left=180, right=180)
    p_kw = c1.paragraphs[0]
    p_kw.paragraph_format.space_after = Pt(0)
    r_kw_lbl = p_kw.add_run("Key Concepts: ")
    r_kw_lbl.bold = True
    r_kw_lbl.font.size = Pt(9.5)
    r_kw_lbl.font.color.rgb = RGBColor(0x0F, 0x29, 0x42)
    r_kw_val = p_kw.add_run(keywords_str)
    r_kw_val.font.size = Pt(9.5)
    r_kw_val.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)

    # Section 1: Physical Intuition
    intuition = concept["intuition"]
    _docx_add_heading1(doc, "1. Physical Intuition & Mental Model")
    _docx_add_body(doc, intuition["summary_30s"])
    _docx_add_callout_box(
        doc,
        "Physical Analogy",
        intuition["physical_analogy"],
        fill_hex=BG_ANALO_HEX,
        accent_hex=TEAL_HEX,
        total_width_in=usable_w_in,
    )

    doc.add_heading("Key Takeaways", level=2)
    for item in intuition["key_takeaways"]:
        _docx_add_bullet(doc, item)

    doc.add_heading("Common Misconceptions", level=2)
    _docx_add_styled_table(
        doc,
        ["Common Misconception", "Physical Reality & Correction"],
        [[m["misconception"], m["correction"]] for m in intuition["common_misconceptions"]],
        [usable_w_in * 0.42, usable_w_in * 0.58],
    )

    # Section 2: Mathematical & RF Derivation
    _docx_add_heading1(doc, "2. Step-by-Step Mathematical & RF Derivation")
    equations = sorted(concept["equations"], key=lambda e: e["step_number"])
    for eq in equations:
        doc.add_heading(f"Step {eq['step_number']}: {eq['title']}", level=2)

        # Framed equation PNG box
        png_bytes, px_w, px_h = rendered_equations[eq["id"]]
        eq_w_in, eq_h_in = _fit_dimensions(
            px_w,
            px_h,
            max_width=usable_w_in - 0.6,
            max_height=1.7,
            source_dpi=260.0,
            fill_width=False,
        )
        eq_box = doc.add_table(rows=1, cols=1)
        eq_box.alignment = WD_TABLE_ALIGNMENT.CENTER
        eq_box.autofit = False
        _docx_set_table_borders(eq_box)
        _docx_set_row_options(eq_box.rows[0], cant_split=True)
        eq_cell = eq_box.rows[0].cells[0]
        eq_cell.width = Inches(usable_w_in)
        _docx_set_cell_shading(eq_cell, BG_SOFT_HEX)
        _docx_set_cell_margins(eq_cell, top=100, bottom=100, left=120, right=120)
        eq_p = eq_cell.paragraphs[0]
        eq_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        eq_p.paragraph_format.space_after = Pt(0)
        eq_p.add_run().add_picture(io.BytesIO(png_bytes), width=Inches(eq_w_in), height=Inches(eq_h_in))

        sp = doc.add_paragraph(style="Normal")
        sp.paragraph_format.space_after = Pt(3)
        _docx_add_body(doc, eq["derivation_notes"])

        _docx_add_styled_table(
            doc,
            ["Symbol", "Physical Meaning", "Unit"],
            [[v["symbol"], v["meaning"], v["unit"]] for v in eq["variables"]],
            [usable_w_in * 0.16, usable_w_in * 0.64, usable_w_in * 0.20],
        )

        _docx_add_body(doc, eq["typical_value_example"], bold_prefix="Worked Numerical Example: ")

    # Section 3: Motion Study Keyframes
    _docx_add_heading1(doc, "3. Electromagnetic Motion Study Keyframes")
    sb = concept["motion_storyboard"]
    _docx_add_body(
        doc,
        f"{sb['subtitle']} ({sb['duration_sec']:.1f} s @ {sb['fps']} fps, {sb['total_frames']} frames)",
        bold_prefix=f"{sb['title']}: ",
    )

    for kf in keyframes:
        if kf["exists"]:
            kf_w_in, kf_h_in = _fit_dimensions(
                kf["width_px"],
                kf["height_px"],
                max_width=6.0,
                max_height=4.0,
                fill_width=True,
            )
            img_p = doc.add_paragraph(style="Normal")
            img_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            img_p.paragraph_format.keep_with_next = True
            img_p.paragraph_format.space_after = Pt(3)
            with kf["path"].open("rb") as fh:
                img_p.add_run().add_picture(fh, width=Inches(kf_w_in), height=Inches(kf_h_in))
        else:
            miss_p = doc.add_paragraph(style="Normal")
            miss_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            miss_run = miss_p.add_run(f"[Keyframe image unavailable at {kf['path']}]")
            miss_run.italic = True

        cap_p = doc.add_paragraph(style="Normal")
        cap_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap_p.paragraph_format.keep_with_next = True
        cap_p.paragraph_format.space_after = Pt(2)
        cap_r = cap_p.add_run(
            f"Figure {kf['index']} (t_norm = {kf['t_norm']:.2f}): {kf['caption']}"
        )
        cap_r.italic = True
        cap_r.font.size = Pt(9.5)
        cap_r.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

        ann_p = doc.add_paragraph(style="Normal")
        ann_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        ann_p.paragraph_format.space_after = Pt(8)
        ann_r = ann_p.add_run(f"RF Observation: {kf['annotation']}")
        ann_r.font.size = Pt(9.5)
        ann_r.font.color.rgb = RGBColor(0x0F, 0x76, 0x6E)

    # Section 4: Engineering Summary, Parameters & Glossary
    _docx_add_heading1(doc, "4. Engineering Summary, Parameters & RF Glossary")
    sum_tbl_data = concept["summary_table"]
    doc.add_heading(f"Engineering Summary: {sum_tbl_data['caption']}", level=2)
    n_cols = len(sum_tbl_data["headers"])
    _docx_add_styled_table(
        doc,
        sum_tbl_data["headers"],
        [[str(c) for c in row] for row in sum_tbl_data["rows"]],
        [usable_w_in / n_cols] * n_cols,
    )

    doc.add_heading("Interactive Physical Parameters", level=2)
    _docx_add_styled_table(
        doc,
        ["Parameter", "Sym", "Default (Range)", "Unit", "Physical Role"],
        [
            [
                p["label"],
                p["symbol"],
                f"{p['default']} ({p['min']}–{p['max']})",
                p["unit"],
                p["description"],
            ]
            for p in concept["physical_parameters"]
        ],
        [usable_w_in * 0.20, usable_w_in * 0.10, usable_w_in * 0.18, usable_w_in * 0.11, usable_w_in * 0.41],
    )

    doc.add_heading("RF Units & Notation Glossary", level=2)
    _docx_add_styled_table(
        doc,
        ["Symbol", "Quantity / Unit", "Standard RF Convention"],
        [[u["symbol"], u["name"], u["convention"]] for u in concept["units_glossary"]],
        [usable_w_in * 0.15, usable_w_in * 0.28, usable_w_in * 0.57],
    )

    # Section 5: Practical Ansys HFSS & VNA Lab Insights
    _docx_add_heading1(doc, "5. Ansys HFSS, Hardware & VNA Lab Debugging Insights")
    lab = concept["hfss_lab_insights"]

    doc.add_heading("Ansys HFSS Simulation Setup", level=2)
    for tip in lab["ansys_hfss_setup"]:
        _docx_add_bullet(doc, tip)

    doc.add_heading("Hardware & VNA Measurement Tips", level=2)
    for tip in lab["hardware_vna_tips"]:
        _docx_add_bullet(doc, tip)

    doc.add_heading("Lab Debugging Checklist", level=2)
    _docx_add_styled_table(
        doc,
        ["Observed Symptom", "Likely Root Cause", "Recommended Fix"],
        [[d["symptom"], d["likely_cause"], d["fix"]] for d in lab["debugging_checklist"]],
        [usable_w_in * 0.30, usable_w_in * 0.35, usable_w_in * 0.35],
    )

    # Section 6: Active-Recall Cue Cards
    _docx_add_heading1(doc, "6. Active-Recall Cue Cards")
    _docx_add_styled_table(
        doc,
        ["ID", "Question", "Answer", "Tags & Level"],
        [
            [
                c["id"],
                c["question"],
                c["answer"],
                f"[{c['difficulty']}] " + ", ".join(c["tags"]),
            ]
            for c in concept["cue_cards"]
        ],
        [usable_w_in * 0.08, usable_w_in * 0.34, usable_w_in * 0.42, usable_w_in * 0.16],
    )

    doc.save(str(docx_path))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_artifacts(
    concept: dict[str, Any],
    output_dir: Path,
    keyframe_paths: dict[str, Path] | None = None,
) -> dict[str, Path]:
    """Generate explanation.md, cue_cards.csv, study_guide.pdf, and study_guide.docx."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    md_renderer, csv_renderer = _resolve_explainer_renderers()
    explanation_md_path = out_dir / "explanation.md"
    cue_cards_csv_path = out_dir / "cue_cards.csv"
    study_guide_pdf_path = out_dir / "study_guide.pdf"
    study_guide_docx_path = out_dir / "study_guide.docx"

    explanation_md_path.write_text(md_renderer(concept), encoding="utf-8")
    cue_cards_csv_path.write_text(csv_renderer(concept), encoding="utf-8", newline="")

    rendered_equations = _pre_render_equations(concept, dpi=260)
    keyframes = _resolve_keyframes(concept, out_dir, keyframe_paths)

    _build_study_guide_pdf(concept, study_guide_pdf_path, rendered_equations, keyframes)
    _build_study_guide_docx(concept, study_guide_docx_path, rendered_equations, keyframes)

    return {
        "explanation_md": explanation_md_path,
        "cue_cards_csv": cue_cards_csv_path,
        "study_guide_pdf": study_guide_pdf_path,
        "study_guide_docx": study_guide_docx_path,
    }


# ---------------------------------------------------------------------------
# Self-Test Suite
# ---------------------------------------------------------------------------

def _build_selftest_concept() -> dict[str, Any]:
    """Build a schema-valid RF concept with Unicode RF symbols and XML chars (<, >, &)."""
    return {
        "schema_version": "1.0.0",
        "topic_title": "Quarter-Wave Transformer & Standing-Wave Impedance Matching",
        "topic_slug": "quarter_wave_transformer_matching",
        "domain_category": "impedance_matching",
        "difficulty_level": "undergraduate",
        "keywords": [
            "quarter-wave transformer",
            "reflection coefficient Γ",
            "VSWR",
            "characteristic impedance Z₀",
            "Smith chart",
        ],
        "intuition": {
            "summary_30s": (
                "A quarter-wave (λ/4) transmission line transforms a real load impedance R_L into "
                "a matched input impedance Z_0 by using controlled partial reflections. Because a "
                "round-trip path of 2 × (λ/4) = λ/2 introduces a 180° phase shift, the reflection "
                "from the load interface cancels the reflection from the input junction when Z_T = √(Z_0 · R_L) "
                "and return loss stays below −20 dB (|Γ| ≤ 0.1)."
            ),
            "physical_analogy": (
                "Think of an anti-reflective coating on camera glass: light reflects off both the air-coating "
                "and coating-glass interfaces. Choosing a coating thickness of λ/4 and an intermediate refractive "
                "index makes those two reflected waves equal in amplitude and 180° out of phase, so they cancel."
            ),
            "key_takeaways": [
                "A lossless λ/4 section acts as an impedance inverter: Z_in = Z_T² / Z_L.",
                "Exact matching at f_0 requires Z_T = √(Z_0 · R_L) for real load R_L > 0 & Z_0 > 0.",
                "Bandwidth narrows as the impedance step ratio R_L / Z_0 increases; multi-section transformers widen bandwidth.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "A quarter-wave transformer eliminates standing waves inside the λ/4 section itself.",
                    "correction": "Standing waves still exist inside the λ/4 section (VSWR > 1 between the two junctions); cancellation occurs at the input port looking in.",
                },
                {
                    "misconception": "The λ/4 section works directly for complex reactive loads Z_L = R_L + jX_L without modification.",
                    "correction": "For complex loads, you must first shift the reference plane by Δl to reach a real impedance (R_max or R_min) or cancel jX_L before inserting the λ/4 transformer.",
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Lossless Transmission-Line Input Impedance",
                "latex": r"Z_{\mathrm{in}}(l) = Z_T \frac{Z_L + j Z_T \tan(\beta l)}{Z_T + j Z_L \tan(\beta l)}",
                "derivation_notes": (
                    "Solving the telegrapher's equations on a lossless line of characteristic impedance Z_T "
                    "and propagation constant β = 2π / λ yields the general impedance transformation along length l."
                ),
                "variables": [
                    {"symbol": "Z_in", "meaning": "Input impedance looking toward the load", "unit": "Ω"},
                    {"symbol": "Z_T", "meaning": "Transformer section characteristic impedance", "unit": "Ω"},
                    {"symbol": "β", "meaning": "Phase constant (2π / λ)", "unit": "rad/m"},
                    {"symbol": "l", "meaning": "Physical length of transformer section", "unit": "m"},
                ],
                "typical_value_example": "At f = 2.4 GHz on Rogers RO4350B (ε_eff ≈ 2.75), λ_g ≈ 75.3 mm and β ≈ 83.4 rad/m.",
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Quarter-Wave Impedance Inversion (l = λ/4)",
                "latex": r"Z_{\mathrm{in}}(\lambda/4) = \frac{Z_T^2}{Z_L} \Rightarrow Z_T = \sqrt{Z_0 R_L}",
                "derivation_notes": (
                    "Setting electrical length θ = βl = (2π/λ)(λ/4) = π/2 causes tan(θ) → ∞, simplifying the "
                    "rational expression to Z_in = Z_T² / Z_L. Setting Z_in = Z_0 for real load R_L gives Z_T = √(Z_0 R_L)."
                ),
                "variables": [
                    {"symbol": "θ", "meaning": "Electrical length βl at design frequency f_0", "unit": "rad"},
                    {"symbol": "Z_0", "meaning": "System feed line impedance", "unit": "Ω"},
                    {"symbol": "R_L", "meaning": "Real load resistance", "unit": "Ω"},
                ],
                "typical_value_example": "Matching R_L = 100 Ω to Z_0 = 50 Ω requires Z_T = √(50 × 100) ≈ 70.71 Ω.",
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Input Reflection Coefficient & Return Loss",
                "latex": r"\Gamma_{\mathrm{in}} = \frac{Z_{\mathrm{in}} - Z_0}{Z_{\mathrm{in}} + Z_0}, \quad \mathrm{RL} = -20\log_{10}|\Gamma_{\mathrm{in}}|",
                "derivation_notes": (
                    "The complex voltage reflection coefficient Γ measures the ratio of reflected to incident wave "
                    "amplitude at the input reference plane; |Γ| < 0.1 corresponds to RL > 20 dB & VSWR < 1.22."
                ),
                "variables": [
                    {"symbol": "Γ_in", "meaning": "Input voltage reflection coefficient", "unit": "unitless"},
                    {"symbol": "RL", "meaning": "Return loss (positive convention)", "unit": "dB"},
                ],
                "typical_value_example": "For |Γ_in| = 0.05 at 2.35 GHz, RL = 26.0 dB and VSWR = 1.11.",
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Fractional Bandwidth for Maximum Tolerable |Γ_m|",
                "latex": r"\frac{\Delta f}{f_0} = 2 - \frac{4}{\pi}\cos^{-1}\!\left(\frac{\Gamma_m}{\sqrt{1 - \Gamma_m^2}} \frac{2\sqrt{Z_0 R_L}}{|R_L - Z_0|}\right)",
                "derivation_notes": (
                    "Away from center frequency f_0, θ = (π/2)(f/f_0) shifts away from 90°, introducing residual "
                    "reactive mismatch and bounding the usable fractional bandwidth Δf / f_0."
                ),
                "variables": [
                    {"symbol": "Δf/f_0", "meaning": "Fractional bandwidth around center frequency", "unit": "unitless"},
                    {"symbol": "Γ_m", "meaning": "Maximum acceptable reflection magnitude", "unit": "unitless"},
                ],
                "typical_value_example": "For Z_0 = 50 Ω, R_L = 100 Ω, and Γ_m = 0.2 (VSWR ≤ 1.5), Δf / f_0 ≈ 36% (±18%).",
            },
        ],
        "physical_parameters": [
            {
                "name": "freq_ghz",
                "label": "Operating Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": 1.0,
                "max": 6.0,
                "default": 2.4,
                "step": 0.05,
                "description": "Sweep frequency to observe θ = (π/2)(f/f_0) detuning and Γ_in notch shift.",
                "interactive_slider": True,
            },
            {
                "name": "r_load_ohm",
                "label": "Load Resistance",
                "symbol": "R_L",
                "unit": "Ω",
                "min": 15.0,
                "max": 200.0,
                "default": 100.0,
                "step": 1.0,
                "description": "Real antenna or PA load impedance connected at the output of the λ/4 section.",
                "interactive_slider": True,
            },
            {
                "name": "eps_eff",
                "label": "Effective Permittivity",
                "symbol": "ε_eff",
                "unit": "unitless",
                "min": 1.0,
                "max": 10.0,
                "default": 2.75,
                "step": 0.05,
                "description": "Microstrip effective dielectric constant shortening guided wavelength λ_g = λ_0 / √ε_eff.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "System Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25.0,
                "max": 100.0,
                "default": 50.0,
                "step": 5.0,
                "description": "Reference VNA and feed transmission-line characteristic impedance.",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "Quarter-Wave Transformer Design Regimes & Performance Benchmarks",
            "headers": ["Ratio R_L / Z_0", "Required Z_T (Ω)", "Max |Γ| (VSWR ≤ 1.5)", "Approx. Bandwidth"],
            "rows": [
                ["2.0 (100 Ω / 50 Ω)", "70.7 Ω", "0.20", "~36%"],
                ["4.0 (200 Ω / 50 Ω)", "100.0 Ω", "0.20", "~18%"],
                ["0.5 (25 Ω / 50 Ω)", "35.4 Ω", "0.20", "~36%"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Use Driven Modal waveports at both 50 Ω feed and 100 Ω load planes, and de-embed feed extensions so θ is measured at the true step junction.",
                "Model step-width discontinuities explicitly: fringing capacitance at a 50 Ω ↔ 70.7 Ω microstrip step shortens the effective λ/4 length by ~0.1–0.3 mm.",
                "Enable adaptive meshing at f_max with ΔS ≤ 0.01 and at least 3 passes to capture current crowding at the step corners.",
            ],
            "hardware_vna_tips": [
                "Perform a full 2-port SOLT or TRL calibration at the SMA launch reference plane before measuring S11 and S21.",
                "Use time-domain gating (TDR/TDT) on the VNA to separate connector launch reflections from the λ/4 transformer step response.",
                "Account for FR4/RO4350B copper roughness and solder-mask ε_r shift (~1–3% downward frequency shift in f_0).",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Return loss notch occurs lower than f_0 (e.g., 2.28 GHz instead of 2.40 GHz)",
                    "likely_cause": "Step fringing capacitance & solder-mask loading increased electrical length θ > 90°.",
                    "fix": "Trim the λ/4 trace length by 2–4% in layout or strip solder mask over the high-impedance trace.",
                },
                {
                    "symptom": "S11 notch depth is shallow (> −12 dB) despite correct center frequency",
                    "likely_cause": "Over-etching narrowed Z_T trace (higher Z_T) or load R_L differs from nominal 100 Ω.",
                    "fix": "Measure trace width with a microscope and verify load impedance with a 1-port Smith chart sweep.",
                },
                {
                    "symptom": "Ripples in |S11| across frequency on the VNA",
                    "likely_cause": "Uncalibrated SMA coax-to-microstrip launch mismatch beating with the λ/4 section.",
                    "fix": "Re-seat SMA launch pins, tighten torque to 8 in-lb, and apply TRL or port-extension de-embedding.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "standing_wave_tline",
            "render_mode": "canvas_2d",
            "title": "Quarter-Wave Transformer Standing-Wave Cancellation",
            "subtitle": "Incident, reflected, and total voltage envelope across Z_0, Z_T (λ/4), and R_L",
            "duration_sec": 4.0,
            "fps": 50,
            "total_frames": 200,
            "visual_elements": [
                {"id": "v_inc", "label": "Forward Wave V+", "color_hex": "#0EA5E9", "description": "Incident traveling voltage wave from source."},
                {"id": "v_ref", "label": "Reflected Wave V-", "color_hex": "#F43F5E", "description": "Net reflected wave cancelling behind input junction."},
                {"id": "v_env", "label": "Standing-Wave Envelope |V(z)|", "color_hex": "#10B981", "description": "Flat matched envelope in Z_0 vs standing wave inside Z_T."},
            ],
            "readout_metrics": [
                {"key": "gamma_in", "label": "|Γ_in|", "unit": "unitless", "formula_note": "|(Z_in - Z_0)/(Z_in + Z_0)|"},
                {"key": "vswr", "label": "VSWR", "unit": "ratio", "formula_note": "(1 + |Γ_in|)/(1 - |Γ_in|)"},
                {"key": "rl_db", "label": "Return Loss", "unit": "dB", "formula_note": "-20 log10(|Γ_in|)"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "Initial wave launch entering the 50 Ω feed toward the λ/4 transformer.",
                    "annotation": "Forward wave V+ approaches the Z_0 → Z_T step at z = 0.",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.5,
                    "caption": "Partial reflections at both junctions interfere destructively at f_0.",
                    "annotation": "180° round-trip phase inside λ/4 cancels V- in the 50 Ω feed.",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.85,
                    "caption": "Steady-state envelope: flat traveling wave (VSWR ≈ 1.0) in feed & standing wave in λ/4.",
                    "annotation": "Peak |V(z)| occurs inside Z_T while input port achieves |Γ_in| ≤ 0.05.",
                },
            },
            "beats": [
                {"t_start": 0.0, "t_end": 0.3, "narration": "Incident wave enters Z_0 feed line toward Z_T.", "highlight": "v_inc"},
                {"t_start": 0.3, "t_end": 0.7, "narration": "Reflections from Z_T and R_L arrive 180° out of phase.", "highlight": "v_ref"},
                {"t_start": 0.7, "t_end": 1.0, "narration": "Steady-state flat envelope shows matched power transfer.", "highlight": "v_env"},
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "What characteristic impedance Z_T matches a 50 Ω line to a 200 Ω load at f_0?",
                "answer": "Z_T = √(50 Ω × 200 Ω) = 100 Ω.",
                "tags": ["impedance_matching", "design"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "Why does a λ/4 transformer cancel reflections at the input port?",
                "answer": "The round-trip path 2 × (λ/4) = λ/2 adds 180° phase shift, so equal-amplitude reflections from the two junctions cancel destructively.",
                "tags": ["phase", "interference"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "Is the VSWR equal to 1.0 inside the quarter-wave section itself?",
                "answer": "No; standing waves exist inside the λ/4 section because Z_T ≠ R_L. Only the 50 Ω input line sees VSWR ≈ 1.0.",
                "tags": ["vswr", "misconception"],
                "difficulty": "applied",
            },
            {
                "id": "Q4",
                "question": "How do you adapt a λ/4 transformer when the load is complex (Z_L = R_L + jX_L)?",
                "answer": "Shift the reference plane along the feed line to a voltage maximum or minimum where Z_in is purely real, or resonate out jX_L first.",
                "tags": ["smith_chart", "complex_load"],
                "difficulty": "applied",
            },
            {
                "id": "Q5",
                "question": "Why does an HFSS microstrip λ/4 transformer often resonate slightly below f_0 on PCB hardware?",
                "answer": "Step-width fringing capacitance and solder-mask dielectric loading increase effective electrical length θ > 90°, shifting the notch downward.",
                "tags": ["hfss", "vna", "pcb"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "Ω", "name": "Ohm", "convention": "SI unit of impedance Z = R + jX."},
            {"symbol": "λ", "name": "Guided Wavelength", "convention": "λ_g = c / (f √ε_eff) in meters or millimeters."},
            {"symbol": "Γ", "name": "Reflection Coefficient", "convention": "Complex ratio V−/V+, magnitude 0 ≤ |Γ| ≤ 1."},
            {"symbol": "β", "name": "Phase Constant", "convention": "2π / λ_g in rad/m."},
            {"symbol": "dB", "name": "Decibel", "convention": "Return loss RL = −20 log10|Γ| (positive dB value)."},
        ],
    }


def _generate_synthetic_keyframes(kf_dir: Path) -> dict[str, Path]:
    """Generate 3 high-DPI (240 DPI) synthetic PNG keyframes for standalone self-test."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    import numpy as np

    kf_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    z = np.linspace(0, 1.5, 400)
    phases = {"frame_start": 0.0, "frame_mid": np.pi * 0.75, "frame_peak": np.pi * 1.4}

    for key, phase in phases.items():
        fig = Figure(figsize=(6.0, 3.2), dpi=240)
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_subplot(111)
        ax.plot(z, np.cos(2 * np.pi * z - phase), color="#0EA5E9", lw=2.0, label="Incident V+")
        ax.plot(z, 0.35 * np.cos(2 * np.pi * z + phase), color="#F43F5E", lw=1.6, ls="--", label="Reflected V-")
        ax.axvspan(0.5, 0.75, color="#CCFBF1", alpha=0.55, label="λ/4 Section")
        ax.set_title(f"Synthetic Keyframe: {key}", fontsize=11, color="#0F2942")
        ax.set_xlabel("Normalized Position z / λ")
        ax.set_ylabel("Normalized Voltage")
        ax.set_ylim(-1.4, 1.4)
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper right", fontsize=8)
        fig.tight_layout()
        out_path = kf_dir / f"{key}.png"
        canvas.draw()
        fig.savefig(out_path, dpi=240)
        paths[key] = out_path
    return paths


def _run_self_test() -> None:
    """Execute end-to-end artifact generation & pypdf/python-docx verification in _selftest_tmp."""
    from pypdf import PdfReader

    selftest_dir = Path(__file__).resolve().parent / "_selftest_tmp"
    if selftest_dir.exists():
        shutil.rmtree(selftest_dir)

    try:
        selftest_dir.mkdir(parents=True, exist_ok=True)
        concept = _build_selftest_concept()

        # Validate sample concept against 00_spec/schema_utils.py if present
        if str(PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(PROJECT_ROOT))
        try:
            schema_utils = __import__("00_spec.schema_utils", fromlist=["validate_concept"])
            errs = schema_utils.validate_concept(concept)
            assert not errs, f"Sample concept failed schema validation: {errs}"
        except ImportError:
            pass

        kf_paths = _generate_synthetic_keyframes(selftest_dir / "keyframes")
        outputs = build_artifacts(concept, selftest_dir, keyframe_paths=kf_paths)

        # 1. File existence checks
        expected_keys = ("explanation_md", "cue_cards_csv", "study_guide_pdf", "study_guide_docx")
        for k in expected_keys:
            p = outputs[k]
            assert p.exists() and p.stat().st_size > 0, f"Missing or empty output {k}: {p}"

        # 2. Validate explanation.md
        md_text = outputs["explanation_md"].read_text(encoding="utf-8")
        assert "$$" in md_text and md_text.count("$$") % 2 == 0, "Unbalanced $$ blocks in explanation.md"
        assert "<details>" in md_text and "<summary>Reveal Answer</summary>" in md_text, "Missing <details> cue answers"

        # 3. Validate cue_cards.csv
        with outputs["cue_cards_csv"].open("r", encoding="utf-8", newline="") as fh:
            csv_rows = list(csv.reader(fh))
        assert csv_rows[0] == ["Front", "Back", "Tags"], f"Unexpected CSV header: {csv_rows[0]}"
        assert len(csv_rows) >= 6, f"Expected >= 5 cue cards + header, got {len(csv_rows)}"

        # 4. Validate study_guide.pdf with pypdf
        reader = PdfReader(str(outputs["study_guide_pdf"]))
        assert len(reader.pages) >= 2, f"Expected >= 2 PDF pages, got {len(reader.pages)}"
        extracted_text = "\n".join(page.extract_text() or "" for page in reader.pages)
        assert "Quarter-Wave Transformer" in extracted_text, "PDF missing topic title"
        for sym in ("Ω", "λ", "Γ"):
            assert sym in extracted_text, f"PDF missing Unicode RF symbol {sym!r}"
        total_pdf_images = sum(len(page.images) for page in reader.pages)
        expected_min_images = len(concept["equations"]) + 3
        assert total_pdf_images >= expected_min_images, (
            f"Expected >= {expected_min_images} PDF images, got {total_pdf_images}"
        )

        # 5. Validate study_guide.docx with python-docx
        word_doc = docx.Document(str(outputs["study_guide_docx"]))
        normal_size = word_doc.styles["Normal"].font.size
        assert normal_size == Pt(11), f"Expected Normal font size Pt(11), got {normal_size}"
        assert len(word_doc.tables) >= 6, f"Expected >= 6 DOCX tables, got {len(word_doc.tables)}"
        assert len(word_doc.inline_shapes) >= expected_min_images, (
            f"Expected >= {expected_min_images} DOCX inline shapes, got {len(word_doc.inline_shapes)}"
        )

        print(
            "[SELF-TEST PASS] "
            f"PDF pages={len(reader.pages)}, PDF images={total_pdf_images}, "
            f"DOCX tables={len(word_doc.tables)}, DOCX shapes={len(word_doc.inline_shapes)}, "
            f"Normal font=11pt, CSV cards={len(csv_rows) - 1}"
        )
    finally:
        if selftest_dir.exists():
            shutil.rmtree(selftest_dir, ignore_errors=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RF & Telecom Artifact Packager")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run end-to-end self-test in 03_artifacts/_selftest_tmp and clean up.",
    )
    args = parser.parse_args()
    if args.self_test:
        _run_self_test()
    else:
        parser.print_help()
