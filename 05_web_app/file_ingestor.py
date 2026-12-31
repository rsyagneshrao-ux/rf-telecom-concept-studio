"""Universal Multimodal File & Image Ingestor for RF & Telecom Concept Studio.

Handles multipart parsing (stdlib ``email.parser``, zero ``python-multipart`` dependency),
security blocking for executables (``.exe``, ``.bat``, ``.sh``, ``.dll``, etc.), and safe
extraction/conversion for:
- Images (``.png``, ``.jpg``, ``.jpeg``, ``.webp``, ``.gif``, ``.bmp``) -> Pillow validation,
  BMP/GIF conversion to PNG, base64 encoding for Gemini/OpenAI Vision + compact UI thumbnails.
- PDFs (``.pdf``) -> ``pypdf`` text extraction + native PDF ``inline_data`` for scanned PDFs.
- Word Documents (``.docx``) -> ``python-docx`` paragraphs & Markdown tables.
- Spreadsheets (``.xlsx``) -> ``openpyxl`` when installed, else pure-Python ZIP/XML sheet reader.
- Text, Data & Code (``.txt``, ``.md``, ``.csv``, ``.json``, ``.py``, ``.m``, ``.c``, ``.cpp``,
  ``.h``, ``.v``, ``.sv``, ``.vbs``, ``.yaml``, ``.yml``) -> UTF-8 decoding with safe truncation.
- RF Touchstone (``.s1p``, ``.s2p``, ``.s4p``) -> automatic ``07_rf_analyzer.touchstone_analyzer``
  analysis, injecting RF metrics into AI context and returning live Smith Chart payloads.
"""

from __future__ import annotations

import base64
import email.parser
import email.policy
import importlib
import io
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

MAX_FILES_PER_MESSAGE = 5
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB per file
MAX_TOTAL_UPLOAD_BYTES = 52 * 1024 * 1024  # 5 files * 10 MB + multipart overhead
MAX_EXTRACTED_CHARS_PER_FILE = 12000
MAX_TOTAL_EXTRACTED_CHARS = 32000
MAX_IMAGE_DIM_PX = 2048
THUMBNAIL_MAX_PX = 320
SCANNED_PDF_MIN_CHARS = 120

BLOCKED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".exe",
        ".bat",
        ".cmd",
        ".sh",
        ".dll",
        ".msi",
        ".com",
        ".scr",
        ".ps1",
        ".so",
        ".dylib",
        ".apk",
        ".app",
        ".jar",
    }
)

IMAGE_EXTENSIONS: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}

DOC_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pdf",
        ".docx",
        ".txt",
        ".md",
        ".csv",
        ".xlsx",
        ".json",
    }
)

CODE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".m",
        ".c",
        ".cpp",
        ".h",
        ".v",
        ".sv",
        ".vbs",
        ".yaml",
        ".yml",
    }
)

TOUCHSTONE_EXTENSIONS: frozenset[str] = frozenset({".s1p", ".s2p", ".s4p"})

ALL_ALLOWED_EXTENSIONS: frozenset[str] = (
    frozenset(IMAGE_EXTENSIONS.keys()) | DOC_EXTENSIONS | CODE_EXTENSIONS | TOUCHSTONE_EXTENSIONS
)

_LANG_BY_EXT: dict[str, str] = {
    ".py": "python",
    ".m": "matlab",
    ".c": "c",
    ".cpp": "cpp",
    ".h": "c",
    ".v": "verilog",
    ".sv": "systemverilog",
    ".vbs": "vbscript",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".csv": "csv",
    ".md": "markdown",
    ".txt": "text",
}

_BINARY_EXEC_MAGICS: tuple[bytes, ...] = (
    b"\x7fELF",
    b"\xcf\xfa\xed\xfe",
    b"\xfe\xed\xfa\xcf",
    b"\xca\xfe\xba\xbe",
)


def sanitize_filename(raw_name: str) -> str:
    """Return a safe basename without path traversal or null bytes."""
    if not raw_name or "\x00" in raw_name:
        raise ValueError("Invalid filename.")
    cleaned = Path(raw_name.replace("\\", "/").strip()).name.strip()
    cleaned = re.sub(r"[\r\n\t]+", " ", cleaned)
    if not cleaned or cleaned in (".", ".."):
        raise ValueError(f"Invalid filename: {raw_name!r}")
    return cleaned[:180]


def _truncate_text(text: str, limit: int) -> tuple[str, bool]:
    cleaned = (text or "").replace("\x00", "").strip()
    if len(cleaned) <= limit:
        return cleaned, False
    return cleaned[:limit].rstrip() + f"\n... [truncated at {limit} characters]", True


def parse_chat_multipart(
    content_type: str,
    body: bytes,
) -> tuple[dict[str, str], list[tuple[str, str, bytes]]]:
    """Parse ``multipart/form-data`` chat fields and multiple file uploads using stdlib only."""
    if "multipart/form-data" not in (content_type or "").lower():
        raise ValueError("Expected multipart/form-data request.")

    raw_msg = (
        b"Content-Type: "
        + content_type.encode("latin-1", errors="ignore")
        + b"\r\nMIME-Version: 1.0\r\n\r\n"
        + body
    )
    msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(raw_msg)
    if not msg.is_multipart():
        raise ValueError("Malformed multipart/form-data body.")

    fields: dict[str, str] = {}
    files: list[tuple[str, str, bytes]] = []

    for part in msg.iter_parts():
        name = (part.get_param("name", header="content-disposition") or "").strip()
        part_fn = part.get_filename()
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        if part_fn is not None or name in ("files", "file", "attachments", "attachment"):
            fname = part_fn or f"upload_{len(files) + 1}.bin"
            part_ct = (part.get_content_type() or "application/octet-stream").strip().lower()
            files.append((fname, part_ct, payload))
        elif name:
            fields[name] = payload.decode("utf-8", errors="replace").strip()

    return fields, files


def _process_image(filename: str, ext: str, raw_bytes: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate and normalize an image for Gemini + OpenAI Vision, converting BMP/GIF to PNG."""
    from PIL import Image

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.load()
            orig_fmt = (img.format or "").upper()
            width, height = img.size

            needs_convert = (
                ext in (".bmp", ".gif")
                or orig_fmt not in ("PNG", "JPEG", "WEBP")
                or img.mode not in ("RGB", "RGBA")
                or max(width, height) > MAX_IMAGE_DIM_PX
            )

            if needs_convert:
                work = img.copy()
                if max(work.size) > MAX_IMAGE_DIM_PX:
                    work.thumbnail((MAX_IMAGE_DIM_PX, MAX_IMAGE_DIM_PX), Image.Resampling.LANCZOS)
                if work.mode not in ("RGB", "RGBA"):
                    work = work.convert("RGBA" if "A" in work.getbands() else "RGB")
                buf = io.BytesIO()
                work.save(buf, format="PNG", optimize=True)
                out_bytes = buf.getvalue()
                out_mime = "image/png"
                width, height = work.size
            else:
                out_bytes = raw_bytes
                out_mime = {
                    "PNG": "image/png",
                    "JPEG": "image/jpeg",
                    "WEBP": "image/webp",
                }[orig_fmt]

            # Build compact preview thumbnail for chat bubbles & chat_history.json
            thumb = img.copy()
            thumb.thumbnail((THUMBNAIL_MAX_PX, THUMBNAIL_MAX_PX), Image.Resampling.LANCZOS)
            if thumb.mode not in ("RGB", "RGBA"):
                thumb = thumb.convert("RGB")
            tbuf = io.BytesIO()
            if thumb.mode == "RGBA":
                thumb.save(tbuf, format="PNG", optimize=True)
                thumb_mime = "image/png"
            else:
                thumb.save(tbuf, format="JPEG", quality=78, optimize=True)
                thumb_mime = "image/jpeg"
            thumb_b64 = base64.b64encode(tbuf.getvalue()).decode("ascii")
    except Exception as exc:
        raise ValueError(f"Uploaded image '{filename}' could not be decoded as a valid image: {exc}") from exc

    full_b64 = base64.b64encode(out_bytes).decode("ascii")
    media_part = {
        "kind": "image",
        "filename": filename,
        "mime_type": out_mime,
        "data_base64": full_b64,
        "width": int(width),
        "height": int(height),
        "size_bytes": len(out_bytes),
    }
    ui_meta = {
        "filename": filename,
        "kind": "image",
        "mime_type": out_mime,
        "size_bytes": len(raw_bytes),
        "width": int(width),
        "height": int(height),
        "preview_data_url": f"data:{thumb_mime};base64,{thumb_b64}",
        "converted_to_png": bool(ext in (".bmp", ".gif")),
    }
    return media_part, ui_meta


def _extract_pdf(filename: str, raw_bytes: bytes) -> tuple[str, dict[str, Any] | None, int]:
    """Extract PDF text via pypdf; emit native PDF media_part if scanned/image-heavy."""
    from pypdf import PdfReader

    if not raw_bytes.startswith(b"%PDF"):
        raise ValueError(f"Uploaded file '{filename}' is not a valid PDF document.")

    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
        page_count = len(reader.pages)
        page_blocks: list[str] = []
        for idx, page in enumerate(reader.pages[:30], start=1):
            page_txt = (page.extract_text() or "").strip()
            if page_txt:
                page_blocks.append(f"--- Page {idx} ---\n{page_txt}")
        extracted = "\n\n".join(page_blocks).strip()
    except Exception as exc:
        raise ValueError(f"Could not read PDF '{filename}': {exc}") from exc

    non_ws_len = len(re.sub(r"\s+", "", extracted))
    native_pdf_part: dict[str, Any] | None = None
    if non_ws_len < SCANNED_PDF_MIN_CHARS:
        native_pdf_part = {
            "kind": "pdf",
            "filename": filename,
            "mime_type": "application/pdf",
            "data_base64": base64.b64encode(raw_bytes).decode("ascii"),
            "page_count": page_count,
            "size_bytes": len(raw_bytes),
        }

    return extracted, native_pdf_part, page_count


def _extract_docx(filename: str, raw_bytes: bytes) -> str:
    """Extract paragraphs and tables from a .docx file via python-docx."""
    import docx

    try:
        document = docx.Document(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise ValueError(f"Could not read DOCX '{filename}': {exc}") from exc

    sections: list[str] = []
    for para in document.paragraphs:
        txt = (para.text or "").strip()
        if txt:
            sections.append(txt)

    for tbl_idx, table in enumerate(document.tables, start=1):
        rows_md: list[str] = []
        for row_idx, row in enumerate(table.rows):
            cells = [re.sub(r"\s+", " ", (cell.text or "").strip()).replace("|", "/") for cell in row.cells]
            if not any(cells):
                continue
            rows_md.append("| " + " | ".join(cells) + " |")
            if row_idx == 0:
                rows_md.append("| " + " | ".join("---" for _ in cells) + " |")
        if rows_md:
            sections.append(f"Table {tbl_idx}:\n" + "\n".join(rows_md))

    return "\n\n".join(sections).strip()


def _extract_xlsx_via_xml(raw_bytes: bytes) -> str:
    """Zero-dependency pure-Python .xlsx sheet extractor using zipfile + ElementTree."""
    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
        names = set(zf.namelist())
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.iter():
                if si.tag.endswith("}si") or si.tag == "si":
                    chunks = [t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"]
                    shared_strings.append("".join(chunks))

        sheet_files = sorted(
            n for n in names if re.match(r"^xl/worksheets/sheet\d+\.xml$", n)
        )
        if not sheet_files:
            return ""

        out_sheets: list[str] = []
        for s_idx, sheet_path in enumerate(sheet_files[:6], start=1):
            root = ET.fromstring(zf.read(sheet_path))
            row_lines: list[str] = []
            for row in root.iter():
                if not (row.tag.endswith("}row") or row.tag == "row"):
                    continue
                vals: list[str] = []
                for cell in row:
                    if not (cell.tag.endswith("}c") or cell.tag == "c"):
                        continue
                    ctype = cell.attrib.get("t", "")
                    val_text = ""
                    if ctype == "inlineStr":
                        chunks = [t.text or "" for t in cell.iter() if t.tag.endswith("}t") or t.tag == "t"]
                        val_text = "".join(chunks)
                    else:
                        v_el = next((ch for ch in cell if ch.tag.endswith("}v") or ch.tag == "v"), None)
                        raw_v = (v_el.text or "").strip() if v_el is not None else ""
                        if ctype == "s" and raw_v.isdigit():
                            s_pos = int(raw_v)
                            val_text = shared_strings[s_pos] if 0 <= s_pos < len(shared_strings) else raw_v
                        else:
                            val_text = raw_v
                    vals.append(val_text.replace("\n", " ").strip())
                if any(vals):
                    row_lines.append(", ".join(vals))
                if len(row_lines) >= 200:
                    row_lines.append("... [sheet row preview limit reached]")
                    break
            if row_lines:
                out_sheets.append(f"Sheet {s_idx}:\n" + "\n".join(row_lines))

        return "\n\n".join(out_sheets).strip()


def _extract_xlsx(filename: str, raw_bytes: bytes) -> str:
    """Extract spreadsheet sheets using openpyxl if installed, else pure-Python ZIP/XML fallback."""
    try:
        import openpyxl  # type: ignore

        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        sheets_out: list[str] = []
        for sheet_name in wb.sheetnames[:6]:
            ws = wb[sheet_name]
            lines: list[str] = []
            for r_idx, row in enumerate(ws.iter_rows(values_only=True)):
                if r_idx >= 200:
                    lines.append("... [sheet row preview limit reached]")
                    break
                cells = ["" if v is None else str(v).replace("\n", " ").strip() for v in row]
                if any(cells):
                    lines.append(", ".join(cells))
            if lines:
                sheets_out.append(f"Sheet '{sheet_name}':\n" + "\n".join(lines))
        wb.close()
        return "\n\n".join(sheets_out).strip()
    except ImportError:
        pass
    except Exception as exc:
        raise ValueError(f"Could not read XLSX '{filename}': {exc}") from exc

    try:
        return _extract_xlsx_via_xml(raw_bytes)
    except Exception as exc:
        raise ValueError(f"Could not read XLSX '{filename}': {exc}") from exc


def _decode_text_bytes(raw_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw_bytes.decode(enc)
        except Exception:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _default_touchstone_analyzer(text: str, filename: str) -> dict[str, Any]:
    mod = importlib.import_module("07_rf_analyzer.touchstone_analyzer")
    return mod.analyze_touchstone(text, filename)


def ingest_uploaded_files(
    files: list[tuple[str, str, bytes]],
    *,
    analyze_touchstone_fn: Callable[[str, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate, extract, and normalize up to 5 uploaded files for multimodal AI + RF Canvas.

    Raises ``ValueError`` (mapped to HTTP 400 by the FastAPI route) on blocked executables,
    unsupported types, oversize payloads, corrupt binaries, or exceeding the 5-file limit.
    """
    if not files:
        return {
            "attachments": [],
            "media_parts": [],
            "context_markdown": "",
            "touchstone_analyses": [],
            "summary_label": "",
        }

    if len(files) > MAX_FILES_PER_MESSAGE:
        raise ValueError(f"Too many files attached ({len(files)}). Maximum is {MAX_FILES_PER_MESSAGE} files per message.")

    ts_analyzer = analyze_touchstone_fn or _default_touchstone_analyzer

    ui_attachments: list[dict[str, Any]] = []
    media_parts: list[dict[str, Any]] = []
    context_blocks: list[str] = []
    touchstone_analyses: list[dict[str, Any]] = []

    for raw_name, _part_ct, raw_bytes in files:
        filename = sanitize_filename(raw_name)
        ext = Path(filename).suffix.lower()

        if ext in BLOCKED_EXTENSIONS:
            raise ValueError(
                f"Blocked executable file '{filename}' ({ext}). Executable files (.exe, .bat, .sh, .dll) are not allowed."
            )
        if ext not in ALL_ALLOWED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file type '{ext or 'unknown'}' for '{filename}'. "
                "Supported: images (.png/.jpg/.webp/.gif/.bmp), docs (.pdf/.docx/.txt/.md/.csv/.xlsx/.json), "
                "code/RF scripts (.py/.m/.c/.cpp/.h/.v/.sv/.vbs/.yaml/.yml), and Touchstone (.s1p/.s2p/.s4p)."
            )
        if not raw_bytes:
            raise ValueError(f"Uploaded file '{filename}' is empty.")
        if len(raw_bytes) > MAX_FILE_SIZE_BYTES:
            size_mb = len(raw_bytes) / (1024 * 1024)
            raise ValueError(f"File '{filename}' ({size_mb:.1f} MB) exceeds the 10 MB per-file limit.")

        if any(raw_bytes.startswith(sig) for sig in _BINARY_EXEC_MAGICS):
            raise ValueError(f"File '{filename}' appears to be a compiled binary executable and is blocked.")
        if raw_bytes.startswith(b"MZ") and ext not in IMAGE_EXTENSIONS:
            raise ValueError(f"File '{filename}' appears to be a Windows PE executable and is blocked.")

        if ext in IMAGE_EXTENSIONS:
            media_part, ui_meta = _process_image(filename, ext, raw_bytes)
            media_parts.append(media_part)
            ui_attachments.append(ui_meta)
            context_blocks.append(
                f"### Attached Image: `{filename}` ({media_part['width']}x{media_part['height']} px, `{media_part['mime_type']}`)\n"
                "Inspect this uploaded image carefully (e.g., schematic, HFSS setup/plot, VNA screen, equation, or circuit diagram)."
            )
        elif ext == ".pdf":
            extracted_txt, native_pdf_part, page_count = _extract_pdf(filename, raw_bytes)
            if native_pdf_part is not None:
                media_parts.append(native_pdf_part)
            trimmed, was_trunc = _truncate_text(extracted_txt, MAX_EXTRACTED_CHARS_PER_FILE)
            ui_attachments.append(
                {
                    "filename": filename,
                    "kind": "pdf",
                    "mime_type": "application/pdf",
                    "size_bytes": len(raw_bytes),
                    "page_count": page_count,
                    "scanned_native_pdf": native_pdf_part is not None,
                    "truncated": was_trunc,
                }
            )
            if trimmed:
                context_blocks.append(
                    f"### Attached PDF Document: `{filename}` ({page_count} page(s))\n{trimmed}"
                )
            else:
                context_blocks.append(
                    f"### Attached Scanned PDF Document: `{filename}` ({page_count} page(s))\n"
                    "Minimal selectable text was detected; native PDF pages have been attached for multimodal inspection."
                )
        elif ext == ".docx":
            doc_txt = _extract_docx(filename, raw_bytes)
            trimmed, was_trunc = _truncate_text(doc_txt, MAX_EXTRACTED_CHARS_PER_FILE)
            ui_attachments.append(
                {
                    "filename": filename,
                    "kind": "document",
                    "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "size_bytes": len(raw_bytes),
                    "truncated": was_trunc,
                }
            )
            context_blocks.append(
                f"### Attached Word Document: `{filename}`\n{trimmed or '(Document contained no extractable text.)'}"
            )
        elif ext == ".xlsx":
            xlsx_txt = _extract_xlsx(filename, raw_bytes)
            trimmed, was_trunc = _truncate_text(xlsx_txt, MAX_EXTRACTED_CHARS_PER_FILE)
            ui_attachments.append(
                {
                    "filename": filename,
                    "kind": "spreadsheet",
                    "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "size_bytes": len(raw_bytes),
                    "truncated": was_trunc,
                }
            )
            context_blocks.append(
                f"### Attached Excel Spreadsheet: `{filename}`\n```csv\n{trimmed or '(No non-empty cells found.)'}\n```"
            )
        elif ext in TOUCHSTONE_EXTENSIONS:
            ts_text = _decode_text_bytes(raw_bytes)
            try:
                analysis = ts_analyzer(ts_text, filename)
            except Exception as exc:
                raise ValueError(f"Touchstone file '{filename}' could not be parsed: {exc}") from exc
            touchstone_analyses.append(analysis)
            kpis = analysis.get("kpis") or {}
            ui_attachments.append(
                {
                    "filename": filename,
                    "kind": "touchstone",
                    "mime_type": "text/plain",
                    "size_bytes": len(raw_bytes),
                    "n_ports": analysis.get("n_ports"),
                    "f0_ghz": kpis.get("f0_ghz"),
                    "min_s11_db": kpis.get("min_s11_db"),
                    "analysis_id": analysis.get("analysis_id"),
                }
            )
            advice_bullets = "\n".join(f"- {line}" for line in (analysis.get("matching_advice") or []))
            summary_md = analysis.get("summary_markdown") or ""
            context_blocks.append(
                f"### Attached RF Touchstone Measurement: `{filename}` ({analysis.get('n_ports', 1)}-port)\n"
                f"{summary_md}\n\n"
                f"**Engineering Matching Advice:**\n{advice_bullets}"
            )
        else:
            raw_txt = _decode_text_bytes(raw_bytes)
            trimmed, was_trunc = _truncate_text(raw_txt, MAX_EXTRACTED_CHARS_PER_FILE)
            lang = _LANG_BY_EXT.get(ext, "text")
            kind = "code" if ext in CODE_EXTENSIONS else "document"
            ui_attachments.append(
                {
                    "filename": filename,
                    "kind": kind,
                    "mime_type": "text/plain",
                    "size_bytes": len(raw_bytes),
                    "language": lang,
                    "truncated": was_trunc,
                }
            )
            context_blocks.append(
                f"### Attached File: `{filename}`\n```{lang}\n{trimmed}\n```"
            )

    combined_context, _ = _truncate_text("\n\n".join(context_blocks), MAX_TOTAL_EXTRACTED_CHARS)
    names_preview = ", ".join(att["filename"] for att in ui_attachments)
    summary_label = f"{len(ui_attachments)} attachment(s): {names_preview}"

    return {
        "attachments": ui_attachments,
        "media_parts": media_parts,
        "context_markdown": combined_context,
        "touchstone_analyses": touchstone_analyses,
        "summary_label": summary_label,
    }


__all__ = [
    "ALL_ALLOWED_EXTENSIONS",
    "BLOCKED_EXTENSIONS",
    "CODE_EXTENSIONS",
    "DOC_EXTENSIONS",
    "IMAGE_EXTENSIONS",
    "MAX_FILES_PER_MESSAGE",
    "MAX_FILE_SIZE_BYTES",
    "MAX_TOTAL_UPLOAD_BYTES",
    "TOUCHSTONE_EXTENSIONS",
    "ingest_uploaded_files",
    "parse_chat_multipart",
    "sanitize_filename",
]
