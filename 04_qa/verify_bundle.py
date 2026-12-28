"""Exhaustive QA verification harness for RF & Telecom Concept Learning Bundles (04_qa).

Public API:
    verify_bundle(bundle_dir: Path) -> dict

CLI:
    python 04_qa/verify_bundle.py <bundle_dir> [--json]
    python 04_qa/verify_bundle.py --self-test
"""

from __future__ import annotations

import argparse
import csv
import importlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat
import docx
from docx.shared import Pt
from pypdf import PdfReader

# Ensure project root is on sys.path so digit-prefixed packages (00_spec, 01_explainer, etc.)
# can be imported cleanly via importlib regardless of current working directory.
QA_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = QA_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

NODE_FALLBACK_EXE = Path(r"C:\Program Files\nodejs\node.exe")

REQUIRED_SIX_FILES = (
    "explanation.md",
    "motion_interactive.html",
    "motion_clip.gif",
    "study_guide.pdf",
    "study_guide.docx",
    "cue_cards.csv",
)

REQUIRED_KEYFRAMES = (
    "frame_start.png",
    "frame_mid.png",
    "frame_peak.png",
)

NON_JS_SCRIPT_TYPES = frozenset(
    {
        "application/json",
        "application/ld+json",
        "importmap",
        "speculationrules",
        "text/plain",
        "text/template",
        "text/html",
    }
)


def _configure_utf8_stdio() -> None:
    """Ensure Unicode RF symbols (Ω, λ, Γ) print safely on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _make_check(name: str, passed: bool, details: str) -> dict[str, Any]:
    return {
        "name": name,
        "passed": bool(passed),
        "details": str(details),
    }


def _find_node_executable() -> str | None:
    """Locate Node.js executable via PATH with Windows default fallback."""
    node_path = shutil.which("node")
    if node_path:
        return node_path
    if NODE_FALLBACK_EXE.exists():
        return str(NODE_FALLBACK_EXE)
    return None


def _check_balanced_math_braces_and_parens(expr: str) -> list[str]:
    """Verify balanced curly braces `{}` and parentheses `()` inside a LaTeX math expression."""
    errors: list[str] = []
    depth_brace = 0
    depth_paren = 0
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch == "\\" and i + 1 < n:
            # Skip escaped single characters like \{, \}, \(, \), \\
            i += 2
            continue
        if ch == "{":
            depth_brace += 1
        elif ch == "}":
            depth_brace -= 1
            if depth_brace < 0:
                errors.append("unmatched closing '}'")
                break
        elif ch == "(":
            depth_paren += 1
        elif ch == ")":
            depth_paren -= 1
            if depth_paren < 0:
                errors.append("unmatched closing ')'")
                break
        i += 1
    if depth_brace > 0:
        errors.append(f"unclosed '{{' (delta={depth_brace})")
    if depth_paren > 0:
        errors.append(f"unclosed '(' (delta={depth_paren})")
    return errors


def _scan_markdown_math(md_text: str) -> tuple[list[str], list[str], list[str]]:
    """Scan Markdown for display `$$...$$` and inline `$...$` math blocks.

    Returns (display_exprs, inline_exprs, delimiter_errors).
    Ignores fenced code blocks, inline code spans, and escaped `\\$` signs.
    """
    # Strip fenced code blocks (``` ... ``` or ~~~ ... ~~~)
    cleaned = re.sub(r"(?m)^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$", "", md_text, flags=re.DOTALL)

    display_exprs: list[str] = []
    inline_exprs: list[str] = []
    errors: list[str] = []

    mode = "text"  # "text" | "display" | "inline"
    buf: list[str] = []
    i = 0
    n = len(cleaned)

    while i < n:
        ch = cleaned[i]
        if mode == "text":
            # Skip inline code spans (`...` or ``...``)
            if ch == "`":
                tick_len = 1
                while i + tick_len < n and cleaned[i + tick_len] == "`":
                    tick_len += 1
                closing = cleaned.find("`" * tick_len, i + tick_len)
                if closing != -1:
                    i = closing + tick_len
                    continue
                i += tick_len
                continue
            # Skip escaped characters such as \$
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == "$":
                if i + 1 < n and cleaned[i + 1] == "$":
                    mode = "display"
                    buf = []
                    i += 2
                    continue
                mode = "inline"
                buf = []
                i += 1
                continue
            i += 1
        elif mode == "display":
            if ch == "\\" and i + 1 < n:
                buf.append(cleaned[i : i + 2])
                i += 2
                continue
            if ch == "$" and i + 1 < n and cleaned[i + 1] == "$":
                display_exprs.append("".join(buf))
                buf = []
                mode = "text"
                i += 2
                continue
            buf.append(ch)
            i += 1
        else:  # mode == "inline"
            if ch == "\\" and i + 1 < n:
                buf.append(cleaned[i : i + 2])
                i += 2
                continue
            if ch == "$":
                if i + 1 < n and cleaned[i + 1] == "$":
                    errors.append("Encountered '$$' while inside an open inline '$...$' math span.")
                    mode = "text"
                    buf = []
                    i += 2
                    continue
                inline_exprs.append("".join(buf))
                buf = []
                mode = "text"
                i += 1
                continue
            buf.append(ch)
            i += 1

    if mode == "display":
        errors.append("Unbalanced '$$' display math delimiter (unclosed display block at EOF).")
    elif mode == "inline":
        errors.append("Unbalanced '$' inline math delimiter (unclosed inline span at EOF).")

    return display_exprs, inline_exprs, errors


class _InteractiveHTMLInspector(HTMLParser):
    """HTML5 inspector capturing CDN links, interactive controls, and inline scripts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.external_refs: list[str] = []
        self.has_canvas_or_svg = False
        self.range_inputs: list[dict[str, str]] = []
        self.buttons: list[dict[str, str]] = []
        self.labels_and_text: list[str] = []
        self.style_blocks: list[str] = []
        self.js_scripts: list[str] = []
        self.all_ids: set[str] = set()
        self.all_classes: set[str] = set()

        self._in_script = False
        self._script_is_js = False
        self._script_buf: list[str] = []
        self._in_style = False
        self._style_buf: list[str] = []
        self._in_button = False
        self._button_attrs: dict[str, str] = {}
        self._button_text: list[str] = []

    @staticmethod
    def _is_external_url(url: str) -> bool:
        val = url.strip()
        return bool(re.match(r"^(?:https?:)?//", val, flags=re.IGNORECASE))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if "id" in attr_map and attr_map["id"].strip():
            self.all_ids.add(attr_map["id"].strip())
        if "class" in attr_map and attr_map["class"].strip():
            self.all_classes.update(attr_map["class"].split())

        if t in ("canvas", "svg"):
            self.has_canvas_or_svg = True

        if t == "script":
            src = attr_map.get("src", "").strip()
            if src and self._is_external_url(src):
                self.external_refs.append(f"<script src='{src}'>")
            script_type = attr_map.get("type", "").strip().lower().split(";")[0].strip()
            self._in_script = True
            self._script_is_js = (not src) and (script_type not in NON_JS_SCRIPT_TYPES)
            self._script_buf = []

        elif t == "link":
            href = attr_map.get("href", "").strip()
            if href and self._is_external_url(href):
                self.external_refs.append(f"<link href='{href}'>")

        elif t == "style":
            self._in_style = True
            self._style_buf = []

        elif t == "input":
            if attr_map.get("type", "").strip().lower() == "range":
                self.range_inputs.append(attr_map)

        elif t == "button":
            self._in_button = True
            self._button_attrs = attr_map
            self._button_text = []

        # Inline style attribute url(...) check
        inline_style = attr_map.get("style", "")
        if inline_style:
            for m in re.finditer(r"url\(\s*['\"]?\s*(https?://[^)'\"\s]+)", inline_style, re.IGNORECASE):
                self.external_refs.append(f"style url('{m.group(1)}')")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "script" and self._in_script:
            code = "".join(self._script_buf)
            if self._script_is_js and code.strip():
                self.js_scripts.append(code)
            self._in_script = False
            self._script_is_js = False
            self._script_buf = []
        elif t == "style" and self._in_style:
            self.style_blocks.append("".join(self._style_buf))
            self._in_style = False
            self._style_buf = []
        elif t == "button" and self._in_button:
            entry = dict(self._button_attrs)
            entry["_text"] = "".join(self._button_text).strip()
            self.buttons.append(entry)
            self._in_button = False
            self._button_attrs = {}
            self._button_text = []

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._script_buf.append(data)
        elif self._in_style:
            self._style_buf.append(data)
        else:
            if self._in_button:
                self._button_text.append(data)
            if data.strip():
                self.labels_and_text.append(data.strip())


# ---------------------------------------------------------------------------
# Individual Check Implementations
# ---------------------------------------------------------------------------

def _check_required_files(bundle_dir: Path) -> dict[str, Any]:
    missing: list[str] = []
    empty: list[str] = []

    expected_paths: list[tuple[str, Path]] = [
        ("concept.json", bundle_dir / "concept.json"),
        *((fn, bundle_dir / fn) for fn in REQUIRED_SIX_FILES),
        *((f"keyframes/{kf}", bundle_dir / "keyframes" / kf) for kf in REQUIRED_KEYFRAMES),
    ]

    for rel_name, fpath in expected_paths:
        if not fpath.exists() or not fpath.is_file():
            missing.append(rel_name)
        elif fpath.stat().st_size == 0:
            empty.append(rel_name)

    ffmpeg_bin = shutil.which("ffmpeg")
    mp4_path = bundle_dir / "motion_clip.mp4"
    mp4_note = ""
    if ffmpeg_bin:
        if not mp4_path.exists() or not mp4_path.is_file():
            missing.append("motion_clip.mp4 (required because ffmpeg is available)")
        elif mp4_path.stat().st_size == 0:
            empty.append("motion_clip.mp4")
        else:
            mp4_note = f"; motion_clip.mp4 present ({mp4_path.stat().st_size // 1024} KB, ffmpeg detected)"
    else:
        if mp4_path.exists() and mp4_path.stat().st_size > 0:
            mp4_note = f"; motion_clip.mp4 present ({mp4_path.stat().st_size // 1024} KB, ffmpeg absent)"
        else:
            mp4_note = "; ffmpeg not on PATH (optional motion_clip.mp4 skipped)"

    if missing or empty:
        parts: list[str] = []
        if missing:
            parts.append(f"Missing: {', '.join(missing)}")
        if empty:
            parts.append(f"Empty (0 bytes): {', '.join(empty)}")
        return _make_check("required_files_present", False, " | ".join(parts))

    return _make_check(
        "required_files_present",
        True,
        f"All 6 output files, concept.json, and 3 keyframes exist and are non-empty{mp4_note}.",
    )


def _check_concept_schema_and_rf_lint(bundle_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    concept_path = bundle_dir / "concept.json"
    if not concept_path.exists():
        return (
            [
                _make_check("concept_json_schema", False, "concept.json is missing."),
                _make_check("concept_rf_notation_and_mathtext", False, "Skipped: concept.json is missing."),
            ],
            None,
        )

    try:
        concept = json.loads(concept_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return (
            [
                _make_check("concept_json_schema", False, f"Failed to parse concept.json: {exc}"),
                _make_check("concept_rf_notation_and_mathtext", False, "Skipped: invalid JSON."),
            ],
            None,
        )

    if not isinstance(concept, dict):
        return (
            [
                _make_check("concept_json_schema", False, "concept.json root must be a JSON object."),
                _make_check("concept_rf_notation_and_mathtext", False, "Skipped: root is not an object."),
            ],
            None,
        )

    checks: list[dict[str, Any]] = []

    # 2a. Schema validation via 00_spec/schema_utils.py
    try:
        schema_utils = importlib.import_module("00_spec.schema_utils")
        schema_errors = schema_utils.validate_concept(concept)
        if schema_errors:
            checks.append(
                _make_check(
                    "concept_json_schema",
                    False,
                    f"{len(schema_errors)} validation error(s): " + "; ".join(schema_errors[:5]),
                )
            )
        else:
            checks.append(
                _make_check(
                    "concept_json_schema",
                    True,
                    f"Valid against concept_schema.json (topic='{concept.get('topic_title')}', "
                    f"engine='{concept.get('motion_storyboard', {}).get('engine_type')}').",
                )
            )
    except Exception as exc:
        checks.append(_make_check("concept_json_schema", False, f"Schema validator error: {exc}"))

    # 2b. RF unit/notation & Matplotlib mathtext lint via 01_explainer/explainer.py
    try:
        explainer_mod = importlib.import_module("01_explainer.explainer")
        lint_errors = explainer_mod.lint_rf_units_and_notation(concept)
        if lint_errors:
            checks.append(
                _make_check(
                    "concept_rf_notation_and_mathtext",
                    False,
                    f"{len(lint_errors)} RF lint error(s): " + "; ".join(lint_errors[:5]),
                )
            )
        else:
            eq_count = len(concept.get("equations", []))
            checks.append(
                _make_check(
                    "concept_rf_notation_and_mathtext",
                    True,
                    f"Passed strict RF unit/notation lint and Matplotlib mathtext parse on all {eq_count} equations.",
                )
            )
    except Exception as exc:
        checks.append(
            _make_check("concept_rf_notation_and_mathtext", False, f"Explainer lint invocation failed: {exc}")
        )

    return checks, concept


def _check_markdown(bundle_dir: Path) -> list[dict[str, Any]]:
    md_path = bundle_dir / "explanation.md"
    if not md_path.exists():
        return [
            _make_check("markdown_four_layers", False, "explanation.md is missing."),
            _make_check("markdown_balanced_equations", False, "explanation.md is missing."),
        ]

    try:
        md_text = md_path.read_text(encoding="utf-8")
    except Exception as exc:
        return [
            _make_check("markdown_four_layers", False, f"Failed to read explanation.md: {exc}"),
            _make_check("markdown_balanced_equations", False, f"Failed to read explanation.md: {exc}"),
        ]

    checks: list[dict[str, Any]] = []

    # 3a. 4-layer presence checks
    layer_failures: list[str] = []

    has_intuition = bool(re.search(r"(?im)^##\s+.*(intuition|mental\s+model)", md_text))
    has_analogy = bool(re.search(r"(?i)analogy", md_text))
    if not (has_intuition and has_analogy):
        layer_failures.append("Layer 1 (intuition & analogy) incomplete or missing.")

    has_math_section = bool(re.search(r"(?im)^##\s+.*(math|derivation|electromagnetic|maxwell|rf\s+derivation)", md_text))
    has_units_markers = bool(re.search(r"(?i)\bunit\b", md_text)) and bool(
        re.search(r"(?:GHz|MHz|kHz|dB|dBi|Ω|λ|rad|m/s|V/m|A/m)", md_text)
    )
    if not (has_math_section and has_units_markers):
        layer_failures.append("Layer 2 (math/derivation with RF units) incomplete or missing.")

    has_hfss = bool(re.search(r"(?i)ansys\s+hfss|\bhfss\b", md_text))
    has_lab_vna = bool(re.search(r"(?i)\bvna\b|hardware|debugging|lab\b", md_text))
    if not (has_hfss and has_lab_vna):
        layer_failures.append("Layer 3 (Ansys HFSS / hardware / lab insights) incomplete or missing.")

    details_blocks = re.findall(r"<details\b[^>]*>([\s\S]*?)</details>", md_text, flags=re.IGNORECASE)
    open_details_count = len(re.findall(r"<details\b[^>]*>", md_text, flags=re.IGNORECASE))
    close_details_count = len(re.findall(r"</details>", md_text, flags=re.IGNORECASE))
    nonempty_answers = 0
    for blk in details_blocks:
        # Remove <summary>...</summary> and verify hidden answer body is non-empty
        body = re.sub(r"<summary\b[^>]*>[\s\S]*?</summary>", "", blk, flags=re.IGNORECASE).strip()
        if len(body) >= 10:
            nonempty_answers += 1

    if open_details_count != close_details_count:
        layer_failures.append(
            f"Unbalanced <details> tags ({open_details_count} open vs {close_details_count} close)."
        )
    if len(details_blocks) < 5 or nonempty_answers < 5:
        layer_failures.append(
            f"Layer 4 requires >= 5 active-recall <details> hidden answers; found {len(details_blocks)} blocks ({nonempty_answers} non-empty)."
        )

    if layer_failures:
        checks.append(_make_check("markdown_four_layers", False, " | ".join(layer_failures)))
    else:
        checks.append(
            _make_check(
                "markdown_four_layers",
                True,
                f"All 4 RF layers verified (intuition/analogy, math+units, Ansys HFSS/VNA lab insights, "
                f"{len(details_blocks)} <details> active-recall answers).",
            )
        )

    # 3b. Balanced $$...$$, inline $...$, and {}/() inside every math expression
    display_exprs, inline_exprs, delim_errors = _scan_markdown_math(md_text)
    math_errors: list[str] = list(delim_errors)

    if len(display_exprs) < 4:
        math_errors.append(f"Expected >= 4 display equations ($$...$$), found {len(display_exprs)}.")

    for idx, expr in enumerate(display_exprs, start=1):
        if not expr.strip():
            math_errors.append(f"Display equation #{idx} is empty.")
            continue
        for err in _check_balanced_math_braces_and_parens(expr):
            math_errors.append(f"Display equation #{idx} has {err}.")

    for idx, expr in enumerate(inline_exprs, start=1):
        if not expr.strip():
            math_errors.append(f"Inline equation #{idx} is empty.")
            continue
        for err in _check_balanced_math_braces_and_parens(expr):
            math_errors.append(f"Inline equation #{idx} has {err}.")

    if math_errors:
        checks.append(
            _make_check(
                "markdown_balanced_equations",
                False,
                f"{len(math_errors)} math delimiter/balance issue(s): " + "; ".join(math_errors[:6]),
            )
        )
    else:
        checks.append(
            _make_check(
                "markdown_balanced_equations",
                True,
                f"Balanced delimiters & braces/parens across {len(display_exprs)} display and {len(inline_exprs)} inline math expressions.",
            )
        )

    return checks


def _count_pdf_images(reader: PdfReader) -> int:
    """Count embedded raster images across all PDF pages (using pypdf API + XObject fallback)."""
    total = 0
    for page in reader.pages:
        try:
            page_imgs = list(page.images)
            total += len(page_imgs)
        except Exception:
            # Fallback to direct XObject inspection if a page image stream has unusual metadata
            resources = page.get("/Resources")
            if resources and "/XObject" in resources:
                xobj = resources["/XObject"].get_object()
                for obj in xobj.values():
                    resolved = obj.get_object()
                    if resolved.get("/Subtype") == "/Image":
                        total += 1
    return total


def _check_pdf(bundle_dir: Path, concept: dict[str, Any] | None) -> dict[str, Any]:
    pdf_path = bundle_dir / "study_guide.pdf"
    if not pdf_path.exists():
        return _make_check("pdf_integrity_and_content", False, "study_guide.pdf is missing.")

    try:
        reader = PdfReader(str(pdf_path))
        num_pages = len(reader.pages)
        page_texts = [(p.extract_text() or "") for p in reader.pages]
        full_text = "\n".join(page_texts)
        image_count = _count_pdf_images(reader)
    except Exception as exc:
        return _make_check("pdf_integrity_and_content", False, f"Failed to parse study_guide.pdf: {exc}")

    failures: list[str] = []
    if num_pages < 2:
        failures.append(f"Expected >= 2 pages, found {num_pages}.")

    stripped_len = len(full_text.strip())
    if stripped_len < 500:
        failures.append(f"Extracted PDF text is too short ({stripped_len} chars < 500).")

    # Verify topic title (normalized whitespace) or core words appear in extracted text
    norm_text = re.sub(r"\s+", " ", full_text).lower()
    if concept and concept.get("topic_title"):
        title_words = [w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", concept["topic_title"])]
        if title_words:
            matched_words = sum(1 for w in title_words if w in norm_text)
            if matched_words < max(1, (len(title_words) + 1) // 2):
                failures.append(
                    f"Topic title '{concept['topic_title']}' not reflected in extracted PDF text."
                )

    rf_unit_hits = re.findall(r"(?:GHz|MHz|kHz|dB|dBi|Ω|λ|VSWR|HFSS|VNA|S11|S21|rad)", full_text)
    if len(rf_unit_hits) < 3:
        failures.append(f"Too few RF terms/units found in PDF text ({len(rf_unit_hits)} < 3).")

    if image_count < 3:
        failures.append(f"Expected >= 3 embedded images (keyframes + equations), found {image_count}.")

    if failures:
        return _make_check("pdf_integrity_and_content", False, " | ".join(failures))

    return _make_check(
        "pdf_integrity_and_content",
        True,
        f"Valid PDF: {num_pages} pages, {stripped_len} extracted chars, {image_count} embedded images.",
    )


def _check_docx(bundle_dir: Path) -> dict[str, Any]:
    docx_path = bundle_dir / "study_guide.docx"
    if not docx_path.exists():
        return _make_check("docx_integrity_and_formatting", False, "study_guide.docx is missing.")

    try:
        doc = docx.Document(str(docx_path))
    except Exception as exc:
        return _make_check("docx_integrity_and_formatting", False, f"Failed to parse study_guide.docx: {exc}")

    failures: list[str] = []

    # Check Normal style font size == 11pt
    try:
        normal_size = doc.styles["Normal"].font.size
        if normal_size != Pt(11):
            pt_val = f"{normal_size.pt:.1f}pt" if normal_size is not None else "None"
            failures.append(f"Normal style font size is {pt_val}, expected 11.0pt (Pt(11)).")
    except Exception as exc:
        failures.append(f"Could not inspect Normal style font size: {exc}")

    non_empty_paras = [p for p in doc.paragraphs if p.text.strip()]
    if len(non_empty_paras) < 5:
        failures.append(f"Expected >= 5 non-empty paragraphs, found {len(non_empty_paras)}.")

    table_count = len(doc.tables)
    if table_count < 2:
        failures.append(f"Expected >= 2 styled tables, found {table_count}.")

    inline_shape_count = len(doc.inline_shapes)
    if inline_shape_count < 3:
        failures.append(f"Expected >= 3 embedded inline_shapes (keyframes + equations), found {inline_shape_count}.")

    if failures:
        return _make_check("docx_integrity_and_formatting", False, " | ".join(failures))

    return _make_check(
        "docx_integrity_and_formatting",
        True,
        f"Valid DOCX: Normal=11pt, {len(non_empty_paras)} non-empty paragraphs, "
        f"{table_count} tables, {inline_shape_count} embedded inline shapes.",
    )


def _check_anki_csv(bundle_dir: Path) -> dict[str, Any]:
    csv_path = bundle_dir / "cue_cards.csv"
    if not csv_path.exists():
        return _make_check("anki_csv_integrity", False, "cue_cards.csv is missing.")

    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            headers = reader.fieldnames or []
            rows = list(reader)
    except Exception as exc:
        return _make_check("anki_csv_integrity", False, f"Failed to parse cue_cards.csv: {exc}")

    failures: list[str] = []
    if "Front" not in headers or "Back" not in headers:
        failures.append(f"Missing required headers 'Front'/'Back'; got {headers}.")

    if len(rows) < 5:
        failures.append(f"Expected >= 5 cue card rows, found {len(rows)}.")

    empty_front = 0
    empty_back = 0
    malformed_rows = 0
    for row in rows:
        if None in row:
            malformed_rows += 1
        if not (row.get("Front") or "").strip():
            empty_front += 1
        if not (row.get("Back") or "").strip():
            empty_back += 1

    if empty_front:
        failures.append(f"{empty_front} row(s) have empty 'Front'.")
    if empty_back:
        failures.append(f"{empty_back} row(s) have empty 'Back'.")
    if malformed_rows:
        failures.append(f"{malformed_rows} row(s) have extra unmapped columns.")

    if failures:
        return _make_check("anki_csv_integrity", False, " | ".join(failures))

    return _make_check(
        "anki_csv_integrity",
        True,
        f"Valid Anki CSV: headers={headers}, {len(rows)} complete non-empty cards.",
    )


def _check_gif_mp4_and_keyframes(bundle_dir: Path) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []

    # 7a. Animated GIF check
    gif_path = bundle_dir / "motion_clip.gif"
    if not gif_path.exists():
        checks.append(_make_check("gif_animation_integrity", False, "motion_clip.gif is missing."))
    else:
        try:
            with Image.open(gif_path) as img:
                is_animated = bool(getattr(img, "is_animated", False))
                n_frames = int(getattr(img, "n_frames", 1))
                w, h = img.size
                duration_ms = img.info.get("duration")

                gif_failures: list[str] = []
                if not is_animated:
                    gif_failures.append("GIF is not animated (is_animated=False).")
                if n_frames < 24:
                    gif_failures.append(f"GIF has only {n_frames} frame(s), expected >= 24.")
                if w <= 0 or h <= 0:
                    gif_failures.append(f"Invalid GIF dimensions: {w}x{h}.")
                if duration_ms is None or not (15 <= float(duration_ms) <= 26):
                    gif_failures.append(
                        f"GIF frame duration={duration_ms} ms outside 40–60 fps range [15, 26] ms."
                    )

                # Seek and decode first, middle, and last frames to verify integrity
                probe_indices = sorted({0, n_frames // 2, max(0, n_frames - 1)})
                for f_idx in probe_indices:
                    img.seek(f_idx)
                    frame_rgb = img.convert("RGB")
                    if frame_rgb.size != (w, h):
                        gif_failures.append(f"Frame {f_idx} size mismatch: {frame_rgb.size} != {(w, h)}.")

                if gif_failures:
                    checks.append(_make_check("gif_animation_integrity", False, " | ".join(gif_failures)))
                else:
                    approx_fps = 1000.0 / float(duration_ms)
                    checks.append(
                        _make_check(
                            "gif_animation_integrity",
                            True,
                            f"Valid animated GIF: {n_frames} frames, {w}x{h}px, "
                            f"duration={duration_ms}ms (~{approx_fps:.1f} fps), seek verified on frames {probe_indices}.",
                        )
                    )
        except Exception as exc:
            checks.append(_make_check("gif_animation_integrity", False, f"Corrupt or unreadable GIF: {exc}"))

    # 7b. 3 High-DPI PNG keyframes
    kf_dir = bundle_dir / "keyframes"
    kf_failures: list[str] = []
    kf_summaries: list[str] = []
    for kf_name in REQUIRED_KEYFRAMES:
        kf_path = kf_dir / kf_name
        if not kf_path.exists():
            kf_failures.append(f"{kf_name}: missing")
            continue
        try:
            with Image.open(kf_path) as img:
                fmt = img.format
                w, h = img.size
                rgb = img.convert("RGB")
                stat = ImageStat.Stat(rgb)
                max_stddev = max(stat.stddev)
                if fmt != "PNG":
                    kf_failures.append(f"{kf_name}: format={fmt} (expected PNG)")
                if w < 1000 or h < 600:
                    kf_failures.append(f"{kf_name}: resolution {w}x{h} < 1000x600")
                if max_stddev <= 5.0:
                    kf_failures.append(f"{kf_name}: appears blank/flat (max_stddev={max_stddev:.2f})")
                kf_summaries.append(f"{kf_name}({w}x{h}, std={max_stddev:.1f})")
        except Exception as exc:
            kf_failures.append(f"{kf_name}: unreadable ({exc})")

    if kf_failures:
        checks.append(_make_check("keyframes_high_dpi_integrity", False, " | ".join(kf_failures)))
    else:
        checks.append(
            _make_check(
                "keyframes_high_dpi_integrity",
                True,
                "All 3 high-DPI PNG keyframes verified: " + ", ".join(kf_summaries),
            )
        )

    # 7c. MP4 verification (when present or when ffmpeg is available)
    mp4_path = bundle_dir / "motion_clip.mp4"
    ffmpeg_bin = shutil.which("ffmpeg")
    if mp4_path.exists():
        try:
            size_bytes = mp4_path.stat().st_size
            with mp4_path.open("rb") as fh:
                header = fh.read(32)
            mp4_failures: list[str] = []
            if size_bytes <= 10 * 1024:
                mp4_failures.append(f"size {size_bytes} bytes <= 10 KB")
            if b"ftyp" not in header:
                mp4_failures.append("missing ISO BMFF 'ftyp' box in first 32 bytes")
            if mp4_failures:
                checks.append(_make_check("mp4_video_integrity", False, " | ".join(mp4_failures)))
            else:
                checks.append(
                    _make_check(
                        "mp4_video_integrity",
                        True,
                        f"Valid MP4 ('ftyp' header verified, {size_bytes // 1024} KB).",
                    )
                )
        except Exception as exc:
            checks.append(_make_check("mp4_video_integrity", False, f"Failed to read motion_clip.mp4: {exc}"))
    else:
        if ffmpeg_bin:
            checks.append(
                _make_check(
                    "mp4_video_integrity",
                    False,
                    f"motion_clip.mp4 is missing even though ffmpeg is available at {ffmpeg_bin}.",
                )
            )
        else:
            checks.append(
                _make_check(
                    "mp4_video_integrity",
                    True,
                    "ffmpeg is not available on PATH; optional motion_clip.mp4 skipped cleanly.",
                )
            )

    return checks


def _check_html_and_js(bundle_dir: Path) -> list[dict[str, Any]]:
    html_path = bundle_dir / "motion_interactive.html"
    if not html_path.exists():
        return [
            _make_check("html_zero_cdn_and_controls", False, "motion_interactive.html is missing."),
            _make_check("html_js_syntax_node_check", False, "motion_interactive.html is missing."),
        ]

    try:
        html_text = html_path.read_text(encoding="utf-8")
    except Exception as exc:
        return [
            _make_check("html_zero_cdn_and_controls", False, f"Failed to read HTML: {exc}"),
            _make_check("html_js_syntax_node_check", False, f"Failed to read HTML: {exc}"),
        ]

    inspector = _InteractiveHTMLInspector()
    try:
        inspector.feed(html_text)
        inspector.close()
    except Exception as exc:
        return [
            _make_check("html_zero_cdn_and_controls", False, f"HTML parse error: {exc}"),
            _make_check("html_js_syntax_node_check", False, f"Skipped due to HTML parse error: {exc}"),
        ]

    checks: list[dict[str, Any]] = []
    ui_failures: list[str] = []

    # 8a. Zero external CDN dependencies
    external_refs = list(inspector.external_refs)
    for css in inspector.style_blocks:
        for m in re.finditer(r"@import\s+(?:url\(\s*)?['\"]?\s*((?:https?:)?//[^)'\"\s;]+)", css, re.IGNORECASE):
            external_refs.append(f"@import '{m.group(1)}'")
        for m in re.finditer(r"url\(\s*['\"]?\s*((?:https?:)?//[^)'\"\s]+)", css, re.IGNORECASE):
            external_refs.append(f"CSS url('{m.group(1)}')")

    # Also apply regex backup across raw HTML for <script src=...>, <link href=...>, @import, url(...)
    raw_patterns = (
        (r"""<script\b[^>]*\bsrc\s*=\s*['"]?\s*(https?://[^'">\s]+)""", "script src"),
        (r"""<link\b[^>]*\bhref\s*=\s*['"]?\s*(https?://[^'">\s]+)""", "link href"),
        (r"""@import\s+(?:url\(\s*)?['"]?\s*(https?://[^)'"\s;]+)""", "@import"),
        (r"""url\(\s*['"]?\s*(https?://[^)'"\s]+)""", "url()"),
    )
    for pat, label in raw_patterns:
        for m in re.finditer(pat, html_text, flags=re.IGNORECASE):
            ref = f"{label}: {m.group(1)}"
            if ref not in external_refs:
                external_refs.append(ref)

    if external_refs:
        ui_failures.append(f"External CDN reference(s) detected: {', '.join(external_refs[:5])}")

    # 8b. Canvas or SVG
    if not inspector.has_canvas_or_svg:
        ui_failures.append("Missing <canvas> or <svg> rendering element.")

    # 8c. Play/pause control
    has_play_pause = any(
        re.search(r"play|pause", f"{b.get('id', '')} {b.get('aria-label', '')} {b.get('_text', '')}", re.IGNORECASE)
        for b in inspector.buttons
    ) or bool(re.search(r"playPause|play[-_]?pause", html_text, re.IGNORECASE))
    if not has_play_pause:
        ui_failures.append("Missing play/pause control.")

    # 8d. Speed control
    has_speed = any(
        re.search(r"speed", f"{inp.get('id', '')} {inp.get('name', '')} {inp.get('aria-label', '')}", re.IGNORECASE)
        for inp in inspector.range_inputs
    ) or bool(re.search(r"speedSlider|speed[-_]?control|\bSpeed\b", html_text, re.IGNORECASE))
    if not has_speed:
        ui_failures.append("Missing playback speed control.")

    # 8e. >= 2 <input type="range"> sliders
    static_sliders = len(inspector.range_inputs)
    has_dynamic_sliders = bool(re.search(r"""\.type\s*=\s*['"]range['"]""", "\n".join(inspector.js_scripts)))
    if static_sliders < 2:
        ui_failures.append(f"Expected >= 2 static <input type='range'> sliders, found {static_sliders}.")

    # 8f. Dark/light theme support
    has_theme = (
        "prefers-color-scheme" in html_text.lower()
        or "data-theme" in html_text.lower()
        or any(
            re.search(r"theme|dark|light", f"{b.get('id', '')} {b.get('_text', '')}", re.IGNORECASE)
            for b in inspector.buttons
        )
    )
    if not has_theme:
        ui_failures.append("Missing dark/light theme support (prefers-color-scheme or theme toggle).")

    if ui_failures:
        checks.append(_make_check("html_zero_cdn_and_controls", False, " | ".join(ui_failures)))
    else:
        dyn_note = " + dynamic parameter sliders" if has_dynamic_sliders else ""
        checks.append(
            _make_check(
                "html_zero_cdn_and_controls",
                True,
                f"Offline-safe (0 external CDN refs), canvas/svg present, play/pause & speed controls, "
                f"{static_sliders} range inputs{dyn_note}, dark/light theme support verified.",
            )
        )

    # 8g. Node.js syntax check on ALL extracted JS <script> blocks
    node_exe = _find_node_executable()
    if not node_exe:
        checks.append(
            _make_check(
                "html_js_syntax_node_check",
                False,
                f"Node.js executable not found on PATH or at {NODE_FALLBACK_EXE}.",
            )
        )
        return checks

    if not inspector.js_scripts:
        checks.append(
            _make_check(
                "html_js_syntax_node_check",
                False,
                "No executable inline <script> blocks found in motion_interactive.html.",
            )
        )
        return checks

    syntax_errors: list[str] = []
    for idx, js_code in enumerate(inspector.js_scripts, start=1):
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=f"_block{idx}.js",
                encoding="utf-8",
                delete=False,
            ) as tmp_fh:
                tmp_fh.write(js_code)
                tmp_path = Path(tmp_fh.name)

            proc = subprocess.run(
                [node_exe, "--check", str(tmp_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if proc.returncode != 0:
                err_msg = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
                first_lines = " | ".join(line.strip() for line in err_msg.splitlines()[:4] if line.strip())
                syntax_errors.append(f"script block #{idx}: {first_lines}")
        except Exception as exc:
            syntax_errors.append(f"script block #{idx}: subprocess error ({exc})")
        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    if syntax_errors:
        checks.append(
            _make_check(
                "html_js_syntax_node_check",
                False,
                f"JavaScript syntax error(s) via node --check: " + "; ".join(syntax_errors),
            )
        )
    else:
        total_bytes = sum(len(s.encode("utf-8")) for s in inspector.js_scripts)
        checks.append(
            _make_check(
                "html_js_syntax_node_check",
                True,
                f"ZERO JS syntax errors across {len(inspector.js_scripts)} <script> block(s) "
                f"({total_bytes} bytes) verified via `node --check`.",
            )
        )

    return checks


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def verify_bundle(bundle_dir: Path | str) -> dict[str, Any]:
    """Run the exhaustive QA checklist on a generated RF learning bundle.

    Parameters
    ----------
    bundle_dir:
        Path to a bundle directory (e.g. ``outputs/<topic_slug>``).

    Returns
    -------
    dict
        JSON-serializable verification report with keys:
        ``bundle_dir``, ``passed``, ``total_checks``, ``passed_checks``,
        ``failed_checks``, and ``checks``.
    """
    bundle_path = Path(bundle_dir).resolve()
    checks: list[dict[str, Any]] = []

    if not bundle_path.exists() or not bundle_path.is_dir():
        checks.append(
            _make_check(
                "bundle_dir_exists",
                False,
                f"Bundle directory does not exist or is not a directory: {bundle_path}",
            )
        )
        return {
            "bundle_dir": str(bundle_path),
            "passed": False,
            "total_checks": len(checks),
            "passed_checks": 0,
            "failed_checks": len(checks),
            "checks": checks,
        }

    checks.append(_check_required_files(bundle_path))

    concept_checks, concept = _check_concept_schema_and_rf_lint(bundle_path)
    checks.extend(concept_checks)

    checks.extend(_check_markdown(bundle_path))
    checks.append(_check_pdf(bundle_path, concept))
    checks.append(_check_docx(bundle_path))
    checks.append(_check_anki_csv(bundle_path))
    checks.extend(_check_gif_mp4_and_keyframes(bundle_path))
    checks.extend(_check_html_and_js(bundle_path))

    total_checks = len(checks)
    passed_checks = sum(1 for c in checks if c["passed"])
    failed_checks = total_checks - passed_checks

    return {
        "bundle_dir": str(bundle_path),
        "passed": failed_checks == 0,
        "total_checks": total_checks,
        "passed_checks": passed_checks,
        "failed_checks": failed_checks,
        "checks": checks,
    }


def _format_human_report(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("=" * 78)
    lines.append(f"QA VERIFICATION REPORT: {report['bundle_dir']}")
    lines.append("=" * 78)
    for idx, chk in enumerate(report["checks"], start=1):
        badge = "PASS" if chk["passed"] else "FAIL"
        lines.append(f"[{idx:02d}] [{badge}] {chk['name']}")
        lines.append(f"          {chk['details']}")
    lines.append("-" * 78)
    verdict = "ALL CHECKS PASSED" if report["passed"] else "VERIFICATION FAILED"
    lines.append(
        f"SUMMARY: {verdict} ({report['passed_checks']}/{report['total_checks']} passed, "
        f"{report['failed_checks']} failed)"
    )
    lines.append("=" * 78)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Self-Test Suite (Positive Full Bundle + Negative Fault-Injection Cases)
# ---------------------------------------------------------------------------

def _build_valid_selftest_bundle(bundle_dir: Path) -> None:
    """Generate a genuine complete RF learning bundle via 01_explainer + 02_motion + 03_artifacts."""
    explainer_mod = importlib.import_module("01_explainer.explainer")
    motion_mod = importlib.import_module("02_motion.motion_engine")
    artifacts_mod = importlib.import_module("03_artifacts.artifact_builder")

    bundle_dir.mkdir(parents=True, exist_ok=True)
    concept = explainer_mod.generate_concept(
        "Standing Waves, Reflection Coefficient, and VSWR on a Transmission Line"
    )
    (bundle_dir / "concept.json").write_text(
        json.dumps(concept, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    motion_res = motion_mod.build_motion_assets(
        concept=concept,
        output_dir=bundle_dir,
        generate_mp4=bool(shutil.which("ffmpeg")),
    )
    artifacts_mod.build_artifacts(
        concept=concept,
        output_dir=bundle_dir,
        keyframe_paths=motion_res["keyframes"],
    )


def _find_check(report: dict[str, Any], name: str) -> dict[str, Any]:
    for chk in report["checks"]:
        if chk["name"] == name:
            return chk
    raise KeyError(f"Check '{name}' not found in report.")


def run_self_test() -> int:
    """Test verify_bundle against a real valid bundle plus 5 negative fault-injection scenarios."""
    tmp_root = QA_DIR / "_selftest_tmp"
    all_ok = True

    try:
        if tmp_root.exists():
            shutil.rmtree(tmp_root)
        tmp_root.mkdir(parents=True, exist_ok=True)

        print("=" * 78)
        print("04_qa SELF-TEST: Positive Bundle + Negative Fault Injection")
        print("=" * 78)

        # 1. Positive case: real end-to-end bundle
        valid_dir = tmp_root / "valid_bundle"
        _build_valid_selftest_bundle(valid_dir)
        valid_report = verify_bundle(valid_dir)
        if valid_report["passed"] and valid_report["failed_checks"] == 0:
            print(
                f"[PASS] Positive valid bundle: {valid_report['passed_checks']}/{valid_report['total_checks']} checks passed."
            )
        else:
            all_ok = False
            print("[FAIL] Positive valid bundle unexpectedly failed:")
            print(_format_human_report(valid_report))

        # 2. Negative Case A: Corrupted JS syntax
        case_js = tmp_root / "fault_corrupted_js"
        shutil.copytree(valid_dir, case_js)
        html_p = case_js / "motion_interactive.html"
        html_p.write_text(
            html_p.read_text(encoding="utf-8").replace("</script>", "\nconst broken = { syntax error ((\n</script>", 1),
            encoding="utf-8",
        )
        rep_js = verify_bundle(case_js)
        chk_js = _find_check(rep_js, "html_js_syntax_node_check")
        if (not rep_js["passed"]) and (not chk_js["passed"]):
            print(f"[PASS] Fault-injection (corrupted JS syntax): caught -> {chk_js['details']}")
        else:
            all_ok = False
            print("[FAIL] Fault-injection (corrupted JS syntax) was NOT caught!")

        # 3. Negative Case B: Unbalanced $$ display math delimiter
        case_md = tmp_root / "fault_unbalanced_math"
        shutil.copytree(valid_dir, case_md)
        md_p = case_md / "explanation.md"
        md_p.write_text(md_p.read_text(encoding="utf-8") + "\n$$\n\\Gamma = \\frac{Z_L - Z_0}{Z_L + Z_0}\n", encoding="utf-8")
        rep_md = verify_bundle(case_md)
        chk_md = _find_check(rep_md, "markdown_balanced_equations")
        if (not rep_md["passed"]) and (not chk_md["passed"]):
            print(f"[PASS] Fault-injection (unbalanced $$): caught -> {chk_md['details']}")
        else:
            all_ok = False
            print("[FAIL] Fault-injection (unbalanced $$) was NOT caught!")

        # 4. Negative Case C: < 24 GIF frames
        case_gif = tmp_root / "fault_short_gif"
        shutil.copytree(valid_dir, case_gif)
        gif_p = case_gif / "motion_clip.gif"
        short_frames = [Image.new("RGB", (120, 80), (i * 40, 20, 100)) for i in range(5)]
        short_frames[0].save(
            gif_p,
            save_all=True,
            append_images=short_frames[1:],
            duration=20,
            loop=0,
        )
        rep_gif = verify_bundle(case_gif)
        chk_gif = _find_check(rep_gif, "gif_animation_integrity")
        if (not rep_gif["passed"]) and (not chk_gif["passed"]):
            print(f"[PASS] Fault-injection (< 24 GIF frames): caught -> {chk_gif['details']}")
        else:
            all_ok = False
            print("[FAIL] Fault-injection (< 24 GIF frames) was NOT caught!")

        # 5. Negative Case D: Missing required file
        case_missing = tmp_root / "fault_missing_file"
        shutil.copytree(valid_dir, case_missing)
        (case_missing / "cue_cards.csv").unlink()
        rep_missing = verify_bundle(case_missing)
        chk_req = _find_check(rep_missing, "required_files_present")
        chk_csv = _find_check(rep_missing, "anki_csv_integrity")
        if (not rep_missing["passed"]) and (not chk_req["passed"]) and (not chk_csv["passed"]):
            print(f"[PASS] Fault-injection (missing cue_cards.csv): caught -> {chk_req['details']}")
        else:
            all_ok = False
            print("[FAIL] Fault-injection (missing cue_cards.csv) was NOT caught!")

        # 6. Negative Case E: External CDN script URL injected
        case_cdn = tmp_root / "fault_external_cdn"
        shutil.copytree(valid_dir, case_cdn)
        html_cdn = case_cdn / "motion_interactive.html"
        html_cdn.write_text(
            html_cdn.read_text(encoding="utf-8").replace(
                "</head>",
                '<script src="https://cdn.example.com/plotly.min.js"></script>\n</head>',
                1,
            ),
            encoding="utf-8",
        )
        rep_cdn = verify_bundle(case_cdn)
        chk_cdn = _find_check(rep_cdn, "html_zero_cdn_and_controls")
        if (not rep_cdn["passed"]) and (not chk_cdn["passed"]):
            print(f"[PASS] Fault-injection (external CDN URL): caught -> {chk_cdn['details']}")
        else:
            all_ok = False
            print("[FAIL] Fault-injection (external CDN URL) was NOT caught!")

        print("=" * 78)
        print("SELF-TEST RESULT:", "ALL 6 CASES PASSED" if all_ok else "FAILED")
        print("=" * 78)
        return 0 if all_ok else 1
    finally:
        if tmp_root.exists():
            shutil.rmtree(tmp_root, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Exhaustive QA verifier for RF & Telecom Concept Learning Bundles."
    )
    parser.add_argument(
        "bundle_dir",
        nargs="?",
        type=str,
        help="Path to the generated learning bundle directory (e.g. outputs/<topic_slug>).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output the structured verification report as JSON.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run built-in positive bundle + negative fault-injection self-test suite.",
    )

    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    if not args.bundle_dir:
        parser.error("Provide <bundle_dir> or run with --self-test.")

    report = verify_bundle(Path(args.bundle_dir))
    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(_format_human_report(report))

    return 0 if report["passed"] and report["failed_checks"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
