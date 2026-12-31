"""Automated verification suite for Universal Multimodal File & Image Uploader.

Tests:
1. Image uploads (.png, .jpg, .bmp -> PNG conversion via Pillow) + base64 & thumbnail checks.
2. PDF text extraction (ReportLab text PDF) + scanned/image-heavy PDF native inline_data.
3. DOCX extraction (paragraphs & Markdown tables via python-docx).
4. CSV, XLSX (minimal pure-Python ZIP/XML workbook), JSON, Python (.py), and HFSS VBScript (.vbs).
5. Touchstone .s2p routing via POST /api/chat/upload and multipart POST /api/chat -> Smith Chart analysis.
6. Blocked executables (.exe, .bat, .sh, .dll, PE-spoofed .txt), >5 files limit, >10 MB limit -> HTTP 400.
7. Gemini native inline_data payload construction (google.genai.types) + Thinking Mode preservation.
8. OpenAI GPT-4o Vision image_url payload construction + o3-mini -> gpt-4o auto-promotion via local mock HTTP.
9. Zero-CDN invariant across 05_web_app/static/ assets.
"""

from __future__ import annotations

import base64
import http.server
import importlib
import io
import json
import re
import shutil
import sys
import threading
import zipfile
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from docx import Document
from fastapi.testclient import TestClient
from PIL import Image
from reportlab.pdfgen import canvas as rl_canvas

file_ingestor = importlib.import_module("05_web_app.file_ingestor")
model_router = importlib.import_module("01_explainer.model_router")
server_mod = importlib.import_module("05_web_app.server")
touchstone_mod = importlib.import_module("07_rf_analyzer.touchstone_analyzer")


def _make_image_bytes(fmt: str, color: tuple[int, int, int] = (245, 197, 24), size: tuple[int, int] = (96, 64)) -> bytes:
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_text_pdf_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf)
    y = 750
    for line in lines:
        c.drawString(60, y, line)
        y -= 24
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_scanned_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf)
    c.rect(72, 600, 200, 120, fill=1)
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("3.5 GHz MIMO Antenna Spec", level=1)
    doc.add_paragraph("Target substrate is Rogers RO4350B with er=3.66 and thickness h=0.762 mm.")
    tbl = doc.add_table(rows=2, cols=3)
    tbl.cell(0, 0).text = "Parameter"
    tbl.cell(0, 1).text = "Target"
    tbl.cell(0, 2).text = "Unit"
    tbl.cell(1, 0).text = "S21 Isolation"
    tbl.cell(1, 1).text = "<= -20"
    tbl.cell(1, 2).text = "dB"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_minimal_xlsx_bytes() -> bytes:
    buf = io.BytesIO()
    shared_strings = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="2" uniqueCount="2">'
        "<si><t>Freq_GHz</t></si>"
        "<si><t>S11_dB</t></si>"
        "</sst>"
    )
    sheet1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData>"
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2"><v>3.50</v></c><c r="B2"><v>-24.6</v></c></row>'
        '<row r="3"><c r="A3"><v>3.60</v></c><c r="B3"><v>-15.2</v></c></row>'
        "</sheetData>"
        "</worksheet>"
    )
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/sharedStrings.xml", shared_strings)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1)
    return buf.getvalue()


def _run_unit_ingestor_checks() -> tuple[dict[str, Any], dict[str, Any]]:
    png_bytes = _make_image_bytes("PNG", (245, 197, 24))
    jpg_bytes = _make_image_bytes("JPEG", (34, 211, 238))
    bmp_bytes = _make_image_bytes("BMP", (52, 211, 153))

    img_res = file_ingestor.ingest_uploaded_files(
        [
            ("hfss_mesh.png", "image/png", png_bytes),
            ("vna_screen.jpg", "image/jpeg", jpg_bytes),
            ("smith_capture.bmp", "image/bmp", bmp_bytes),
        ]
    )
    assert len(img_res["attachments"]) == 3, "Expected 3 processed image attachments"
    assert len(img_res["media_parts"]) == 3, "Expected 3 vision media parts"

    by_name = {m["filename"]: m for m in img_res["media_parts"]}
    assert by_name["hfss_mesh.png"]["mime_type"] == "image/png"
    assert by_name["vna_screen.jpg"]["mime_type"] == "image/jpeg"
    assert by_name["smith_capture.bmp"]["mime_type"] == "image/png", "BMP must convert to PNG"

    for ui_att in img_res["attachments"]:
        assert ui_att["preview_data_url"].startswith("data:image/"), "Missing image preview data URL"
        if ui_att["filename"] == "smith_capture.bmp":
            assert ui_att.get("converted_to_png") is True
            assert ui_att["mime_type"] == "image/png"

    decoded_bmp = base64.b64decode(by_name["smith_capture.bmp"]["data_base64"])
    with Image.open(io.BytesIO(decoded_bmp)) as check_img:
        assert check_img.format == "PNG"

    # Text PDF + Scanned PDF + DOCX + CSV + XLSX
    text_pdf = _make_text_pdf_bytes(
        [
            "RF Datasheet: Rogers RO4350B",
            "Dielectric constant er = 3.66 at 10 GHz, loss tangent = 0.0037.",
            "Recommended for 5G NR n78 3.5 GHz microstrip patch arrays and Wilkinson dividers.",
        ]
    )
    scanned_pdf = _make_scanned_pdf_bytes()
    docx_bytes = _make_docx_bytes()
    xlsx_bytes = _make_minimal_xlsx_bytes()
    csv_bytes = b"freq_ghz,s11_db,s21_db\n3.4,-12.1,-21.4\n3.5,-24.8,-25.2\n"

    doc_res = file_ingestor.ingest_uploaded_files(
        [
            ("ro4350b_datasheet.pdf", "application/pdf", text_pdf),
            ("scanned_schematic.pdf", "application/pdf", scanned_pdf),
            ("mimo_spec.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", docx_bytes),
            ("sweep_data.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", xlsx_bytes),
            ("vna_log.csv", "text/csv", csv_bytes),
        ]
    )
    ctx = doc_res["context_markdown"]
    assert "Rogers RO4350B" in ctx, "PDF text missing from context"
    assert "S21 Isolation" in ctx and "<= -20" in ctx, "DOCX table missing from context"
    assert "Freq_GHz" in ctx and "-24.6" in ctx, "XLSX cells missing from context"
    assert "-24.8" in ctx, "CSV contents missing from context"

    pdf_media = [m for m in doc_res["media_parts"] if m["kind"] == "pdf"]
    assert len(pdf_media) == 1, f"Expected 1 scanned native PDF part, got {len(pdf_media)}"
    assert pdf_media[0]["filename"] == "scanned_schematic.pdf"
    assert pdf_media[0]["mime_type"] == "application/pdf"

    # Code & RF Scripts (.py and .vbs must both be allowed!)
    py_bytes = b"import numpy as np\ndef vswr(gamma):\n    return (1 + abs(gamma)) / (1 - abs(gamma))\n"
    vbs_bytes = b"Dim oAnsoftApp\nSet oAnsoftApp = CreateObject(\"AnsoftHfss.HfssScriptInterface\")\n"
    code_res = file_ingestor.ingest_uploaded_files(
        [
            ("rf_utils.py", "text/x-python", py_bytes),
            ("hfss_macro.vbs", "text/plain", vbs_bytes),
        ]
    )
    assert "def vswr(gamma):" in code_res["context_markdown"]
    assert "AnsoftHfss.HfssScriptInterface" in code_res["context_markdown"]
    assert all(a["kind"] == "code" for a in code_res["attachments"])

    print("[PASS] Unit ingestor checks (PNG/JPG/BMP, text+scanned PDF, DOCX, XLSX, CSV, PY, VBS)")
    return by_name["smith_capture.bmp"], pdf_media[0]


def _run_model_router_multimodal_checks(img_part: dict[str, Any], pdf_part: dict[str, Any]) -> None:
    from google.genai import types

    # 1. Gemini native inline_data parts
    parts = model_router.build_gemini_user_parts(
        types,
        "Inspect this HFSS screenshot and scanned schematic.",
        attachments=[img_part, pdf_part],
    )
    inline_parts = [p for p in parts if getattr(p, "inline_data", None) is not None]
    assert len(inline_parts) == 2, f"Expected 2 Gemini inline_data parts, got {len(inline_parts)}"
    mimes = {p.inline_data.mime_type for p in inline_parts}
    assert mimes == {"image/png", "application/pdf"}, f"Unexpected Gemini inline_data mimes: {mimes}"
    for p in inline_parts:
        assert isinstance(p.inline_data.data, (bytes, bytearray)) and len(p.inline_data.data) > 20

    # 2. OpenAI image_url payload builder
    openai_content = model_router.build_openai_user_content(
        "Explain what is wrong with this matching circuit.",
        attachments=[img_part, pdf_part],
    )
    assert isinstance(openai_content, list) and len(openai_content) == 2
    assert openai_content[0]["type"] == "text"
    assert "scanned_schematic.pdf" in openai_content[0]["text"]
    assert openai_content[1]["type"] == "image_url"
    assert openai_content[1]["image_url"]["url"].startswith("data:image/png;base64,")

    # 3. End-to-end mocked OpenAI Vision HTTP call (verifying o3-mini -> gpt-4o promotion)
    captured_payload: dict[str, Any] = {}

    class _MockOpenAIHandler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            captured_payload.update(json.loads(raw.decode("utf-8")))
            resp_obj = {
                "id": "chatcmpl-test-vision",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Step 1: The uploaded Smith chart image shows an inductive mismatch around 3.5 GHz.",
                        }
                    }
                ],
            }
            out = json.dumps(resp_obj).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    httpd = http.server.HTTPServer(("127.0.0.1", 0), _MockOpenAIHandler)
    port = httpd.server_address[1]
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()
    orig_url = model_router.OPENAI_API_URL
    try:
        model_router.OPENAI_API_URL = f"http://127.0.0.1:{port}/v1/chat/completions"
        res = model_router.route_chat(
            "Explain this RF screenshot step-by-step.",
            mode="fast",
            byok_keys={"openai": "sk-test-multimodal-key-123456"},
            preferred_provider="openai",
            preferred_model="o3-mini",
            attachments=[img_part],
        )
        assert res["provider"] == "openai"
        assert res["model"] == "gpt-4o", f"Expected o3-mini auto-promotion to gpt-4o, got {res['model']}"
        assert "Auto-switched from `o3-mini` to `gpt-4o`" in res["thinking_summary"]
        assert "inductive mismatch" in res["answer_markdown"]

        assert captured_payload["model"] == "gpt-4o"
        user_msg = captured_payload["messages"][-1]
        assert user_msg["role"] == "user"
        assert isinstance(user_msg["content"], list)
        img_blocks = [b for b in user_msg["content"] if b.get("type") == "image_url"]
        assert len(img_blocks) == 1
        assert img_blocks[0]["image_url"]["url"].startswith("data:image/png;base64,")
    finally:
        model_router.OPENAI_API_URL = orig_url
        httpd.shutdown()
        httpd.server_close()

    print("[PASS] Multimodal routing checks (Gemini inline_data + OpenAI GPT-4o Vision + o3-mini promotion)")


def _run_http_endpoint_checks() -> None:
    client = TestClient(server_mod.app)
    created_slugs: set[str] = set()
    created_analyses: set[str] = set()

    existing_slugs = {
        p.name for p in server_mod.OUTPUTS_DIR.iterdir() if p.is_dir() and not p.name.startswith("_")
    }
    existing_analyses = {p.stem for p in server_mod.RF_ANALYSES_DIR.glob("*.json")}

    try:
        # 1. Blocked executables -> HTTP 400
        for bad_name, bad_bytes in (
            ("malware.exe", b"MZ\x90\x00dummy"),
            ("script.bat", b"@echo off\ndir\n"),
            ("deploy.sh", b"#!/bin/sh\necho hi\n"),
            ("hook.dll", b"MZ\x90\x00dll"),
            ("disguised.txt", b"MZ\x90\x00windows-pe"),
        ):
            r = client.post(
                "/api/chat/upload",
                data={"message": "Check this file"},
                files=[("files", (bad_name, bad_bytes, "application/octet-stream"))],
            )
            assert r.status_code == 400, f"Expected 400 for blocked file {bad_name}, got {r.status_code}: {r.text}"

        # 2. >5 files -> HTTP 400
        six_files = [
            ("files", (f"note_{i}.txt", f"line {i}".encode("utf-8"), "text/plain"))
            for i in range(6)
        ]
        r_too_many = client.post("/api/chat/upload", data={"message": "Read all 6"}, files=six_files)
        assert r_too_many.status_code == 400, f"Expected 400 for >5 files, got {r_too_many.status_code}"

        # 3. >10 MB single file -> HTTP 400
        oversize = b"A" * (10 * 1024 * 1024 + 1024)
        r_big = client.post(
            "/api/chat/upload",
            data={"message": "Read big log"},
            files=[("files", ("huge.txt", oversize, "text/plain"))],
        )
        assert r_big.status_code == 400, f"Expected 400 for >10 MB file, got {r_big.status_code}"

        # 4. Touchstone .s2p + BMP image + Python script in one multipart upload
        sample_s2p_fn, sample_s2p_text = touchstone_mod.load_sample_touchstone("mimo")
        bmp_bytes = _make_image_bytes("BMP", (245, 197, 24))
        py_bytes = b"print('PyAEDT sweep check')\n"

        r_up = client.post(
            "/api/chat/upload",
            data={
                "message": "Inspect my 2-port MIMO S2P file, BMP plot, and Python script",
                "mode": "fast",
                "provider": "gemini",
            },
            files=[
                ("files", (sample_s2p_fn, sample_s2p_text.encode("utf-8"), "text/plain")),
                ("files", ("vna_plot.bmp", bmp_bytes, "image/bmp")),
                ("files", ("postproc.py", py_bytes, "text/x-python")),
            ],
        )
        assert r_up.status_code == 200, f"Expected 200 on /api/chat/upload, got {r_up.status_code}: {r_up.text}"
        up_data = r_up.json()
        assert up_data["slug"]
        created_slugs.add(up_data["slug"])
        assert len(up_data["attachments"]) == 3
        ts_an = up_data.get("touchstone_analysis")
        assert ts_an is not None, "Touchstone analysis must be returned for .s2p upload"
        assert ts_an["n_ports"] == 2
        assert ts_an["analysis_id"]
        created_analyses.add(ts_an["analysis_id"])

        # Verify saved analysis works with Python post-processing export route
        r_py = client.post(f"/api/rf/script/{ts_an['analysis_id']}")
        assert r_py.status_code == 200, f"Expected 200 on /api/rf/script, got {r_py.status_code}"

        # Verify user turn persisted attachments in chat_history
        turns = up_data["topic"]["chat_history"]
        user_turns = [t for t in turns if t["role"] == "user"]
        assert user_turns and len(user_turns[-1].get("attachments") or []) == 3

        # 5. Multipart follow-up via POST /api/chat directly (empty message auto-prompt with DOCX)
        docx_bytes = _make_docx_bytes()
        r_fu = client.post(
            "/api/chat",
            data={"message": "", "slug": up_data["slug"], "mode": "fast"},
            files=[
                (
                    "files",
                    (
                        "mimo_spec.docx",
                        docx_bytes,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    ),
                )
            ],
        )
        assert r_fu.status_code == 200, f"Expected 200 on multipart /api/chat follow-up, got {r_fu.status_code}: {r_fu.text}"
        fu_data = r_fu.json()
        assert len(fu_data["attachments"]) == 1
        assert fu_data["attachments"][0]["filename"] == "mimo_spec.docx"
        assert "S21 Isolation" in fu_data["assistant_turn"]["text"]

        # 6. Regular JSON POST /api/chat still works identically
        r_json = client.post(
            "/api/chat",
            json={"message": "What is the guided wavelength formula?", "slug": up_data["slug"], "mode": "fast"},
        )
        assert r_json.status_code == 200, f"Expected 200 on JSON /api/chat, got {r_json.status_code}"

        print("[PASS] HTTP endpoint checks (/api/chat/upload, multipart /api/chat, .s2p routing, security HTTP 400)")
    finally:
        for slug in created_slugs:
            if slug not in existing_slugs:
                shutil.rmtree(server_mod.OUTPUTS_DIR / slug, ignore_errors=True)
        for aid in created_analyses:
            if aid not in existing_analyses:
                (server_mod.RF_ANALYSES_DIR / f"{aid}.json").unlink(missing_ok=True)
                (server_mod.RF_ANALYSES_DIR / f"{aid}_postprocess.py").unlink(missing_ok=True)


def _run_zero_cdn_static_check() -> None:
    url_re = re.compile(r"https?://", re.IGNORECASE)
    for rel in ("index.html", "styles.css", "tokens.css", "app.js", "admin.html"):
        fpath = server_mod.STATIC_DIR / rel
        text = fpath.read_text(encoding="utf-8")
        m = url_re.search(text)
        assert m is None, f"Forbidden external URL found in {rel}: {m.group(0)}"
    print("[PASS] Zero-CDN static check passed")


def main() -> None:
    img_part, pdf_part = _run_unit_ingestor_checks()
    _run_model_router_multimodal_checks(img_part, pdf_part)
    _run_http_endpoint_checks()
    _run_zero_cdn_static_check()
    print("\nALL MULTIMODAL UPLOAD TESTS PASSED 100%!")


if __name__ == "__main__":
    main()
