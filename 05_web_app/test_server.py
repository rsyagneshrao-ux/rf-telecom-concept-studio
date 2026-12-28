#!/usr/bin/env python3
"""End-to-end verification suite for the RF & Telecom Concept Studio FastAPI server.

Verifies:
1. Core static routes (zero-CDN), /api/health, /api/status (google-genai SDK installed).
2. Existing Standing Waves bundle routes (/api/topics, /api/topic/{slug}, /api/motion/{slug},
   all 5 /api/download/{slug}/{fmt} with Content-Disposition: attachment, equations, keyframes).
3. Fast-chat-first guarantee: POST /api/generate creates concept.json + motion_interactive.html
   and does NOT create study_guide.pdf, study_guide.docx, motion_clip.gif, or cue_cards.csv.
4. Multi-turn POST /api/chat follow-up + chat-triggered single-format export ("create Anki cards").
5. On-demand POST /api/export/{slug}/pdf builds ONLY the PDF, then GET /api/download/{slug}/pdf
   returns HTTP 200 with application/pdf, Content-Disposition: attachment, and %PDF bytes.
6. Clean temporary-bundle cleanup and clean server shutdown.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

WEB_APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = WEB_APP_DIR.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
LAUNCHER_SCRIPT = PROJECT_ROOT / "start_dashboard.py"

BASE_URL = "http://127.0.0.1:8000"
EXISTING_SLUG = "standing_waves_reflection_coefficient_and_vswr_on_a_transmission_line"
TEMP_TOPIC = "Quarter Wave Transformer Test"
TEMP_SLUG = "quarter_wave_transformer_test"

EXPECTED_PRESETS = (
    "TE10 Waveguide",
    "Smith Chart Stub Matching",
    "5G MIMO DGS Isolation",
    "Phased Array Beam Steering",
    "GPR Gaussian Monocycle",
)


def _configure_utf8() -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _http_request(
    method: str,
    path: str,
    json_body: dict | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, str], bytes]:
    url = f"{BASE_URL}{path}"
    data = None
    headers: dict[str, str] = {}
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, resp.read()
    except urllib.error.HTTPError as err:
        resp_headers = {k.lower(): v for k, v in err.headers.items()}
        return err.code, resp_headers, err.read()


def _http_get(path: str, timeout: float = 15.0) -> tuple[int, dict[str, str], bytes]:
    return _http_request("GET", path, None, timeout=timeout)


def _http_post(path: str, payload: dict | None = None, timeout: float = 45.0) -> tuple[int, dict[str, str], bytes]:
    return _http_request("POST", path, payload, timeout=timeout)


def _wait_for_health(proc: subprocess.Popen[str], timeout_sec: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_sec
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            output = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(
                f"Dashboard server exited prematurely with code {proc.returncode}:\n{output}"
            )
        try:
            status, _, body = _http_get("/api/health", timeout=2.0)
            if status == 200 and json.loads(body.decode("utf-8")).get("status") == "ok":
                return
        except Exception as exc:
            last_err = exc
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for /api/health after {timeout_sec}s (last_err={last_err})")


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_checks() -> int:
    _configure_utf8()

    temp_bundle_dir = OUTPUTS_DIR / TEMP_SLUG
    if temp_bundle_dir.exists():
        shutil.rmtree(temp_bundle_dir, ignore_errors=True)

    proc = subprocess.Popen(
        [sys.executable, str(LAUNCHER_SCRIPT), "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    passed: list[str] = []
    try:
        _wait_for_health(proc, timeout_sec=15.0)
        passed.append("GET /api/health -> 200 OK")

        # 1. GET /api/status
        status, _, body = _http_get("/api/status")
        _assert(status == 200, f"GET /api/status returned {status}")
        status_data = json.loads(body.decode("utf-8"))
        _assert(status_data.get("sdk_installed") is True, f"google-genai SDK not detected: {status_data}")
        passed.append(
            f"GET /api/status -> 200 OK (sdk_installed=True, configured={status_data.get('configured')}, model={status_data.get('model')})"
        )

        # 2. GET / and static assets (zero external URLs)
        status, _, body = _http_get("/")
        html_text = body.decode("utf-8")
        _assert(status == 200, f"GET / returned {status}")
        _assert("RF &amp; Telecom" in html_text or "RF & Telecom" in html_text, "GET / missing title")
        _assert("motionFrame" in html_text, "GET / missing motionFrame iframe")
        _assert("http://" not in html_text and "https://" not in html_text, "GET / must have zero external CDNs")
        passed.append(f"GET / -> 200 OK ({len(body)} bytes, zero-CDN)")

        for asset in ("/static/styles.css", "/static/app.js"):
            st, _, content = _http_get(asset)
            _assert(st == 200 and len(content) > 500, f"GET {asset} failed ({st})")
            text = content.decode("utf-8")
            _assert("https://" not in text and "http://" not in text, f"{asset} must have zero external URLs")
            passed.append(f"GET {asset} -> 200 OK ({len(content)} bytes)")

        # 3. GET /api/topics & /api/topic/{slug} & /api/motion/{slug}
        status, _, body = _http_get("/api/topics")
        _assert(status == 200, f"GET /api/topics returned {status}")
        topics_payload = json.loads(body.decode("utf-8"))
        saved_slugs = [t["slug"] for t in topics_payload.get("topics", [])]
        preset_labels = [p["label"] for p in topics_payload.get("presets", [])]
        _assert(EXISTING_SLUG in saved_slugs, f"Existing bundle {EXISTING_SLUG!r} missing")
        for label in EXPECTED_PRESETS:
            _assert(label in preset_labels, f"Preset chip {label!r} missing")
        passed.append(f"GET /api/topics -> 200 OK ({len(saved_slugs)} saved, {len(preset_labels)} presets)")

        status, _, body = _http_get(f"/api/topic/{EXISTING_SLUG}")
        _assert(status == 200, f"GET /api/topic/{EXISTING_SLUG} returned {status}")
        detail = json.loads(body.decode("utf-8"))
        _assert(detail.get("slug") == EXISTING_SLUG, "Topic detail slug mismatch")
        _assert("markdown_text" in detail and "chat_history" in detail, "Topic detail missing upgraded fields")
        passed.append(f"GET /api/topic/{EXISTING_SLUG} -> 200 OK (concept + chat_history + markdown_text)")

        status, _, body = _http_get(f"/api/motion/{EXISTING_SLUG}")
        _assert(status == 200 and "<canvas" in body.decode("utf-8"), "Motion HTML check failed")
        passed.append(f"GET /api/motion/{EXISTING_SLUG} -> 200 OK ({len(body)} bytes)")

        # 4. All 5 /api/download/{slug}/{format} routes for existing Standing Waves bundle
        download_checks = [
            ("pdf", "application/pdf", lambda b: b.startswith(b"%PDF")),
            ("docx", "wordprocessingml.document", lambda b: b.startswith(b"PK")),
            ("gif", "image/gif", lambda b: b.startswith(b"GIF8")),
            ("md", "text/markdown", lambda b: len(b.decode("utf-8").strip()) > 200),
            ("csv", "text/csv", lambda b: "Front" in b.decode("utf-8-sig") and "Back" in b.decode("utf-8-sig")),
        ]
        for fmt, expected_ct, validator in download_checks:
            st, hdrs, body = _http_get(f"/api/download/{EXISTING_SLUG}/{fmt}")
            _assert(st == 200, f"GET /api/download/{EXISTING_SLUG}/{fmt} returned {st}")
            _assert(expected_ct in hdrs.get("content-type", ""), f"Unexpected content-type for {fmt}: {hdrs}")
            _assert("attachment" in hdrs.get("content-disposition", "").lower(), f"Missing attachment header for {fmt}")
            _assert(validator(body), f"Invalid payload bytes for {fmt}")
            passed.append(f"GET /api/download/{EXISTING_SLUG}/{fmt} -> 200 OK ({len(body)}B, attachment)")

        # 5. Equation & keyframe PNGs + 404 guards
        for theme in ("light", "dark"):
            st, _, body = _http_get(f"/api/equation/{EXISTING_SLUG}/eq1.png?theme={theme}")
            _assert(st == 200 and body.startswith(b"\x89PNG"), f"Equation PNG ({theme}) failed")
        passed.append("GET /api/equation/.../eq1.png (light & dark) -> 200 OK (PNG)")

        for bad_path in ("/api/download/..%2F..%2F/pdf", "/api/motion/nonexistent_slug"):
            st, _, _ = _http_get(bad_path)
            _assert(st == 404, f"Expected 404 for {bad_path}, got {st}")
        passed.append("Security & 404 guards -> 404 Not Found")

        # 6. FAST CHAT FIRST: POST /api/generate must NOT create PDF, DOCX, GIF, or CSV
        st, _, body = _http_post("/api/generate", {"topic": TEMP_TOPIC})
        _assert(st == 200, f"POST /api/generate returned {st}: {body.decode('utf-8', 'replace')}")
        gen_data = json.loads(body.decode("utf-8"))
        _assert(gen_data.get("slug") == TEMP_SLUG, f"Unexpected slug: {gen_data.get('slug')}")
        _assert((temp_bundle_dir / "concept.json").is_file(), "concept.json was not created")
        _assert((temp_bundle_dir / "motion_interactive.html").is_file(), "motion_interactive.html was not created")
        for forbidden in ("study_guide.pdf", "study_guide.docx", "motion_clip.gif", "cue_cards.csv"):
            _assert(
                not (temp_bundle_dir / forbidden).exists(),
                f"Fast-chat violation: POST /api/generate unexpectedly created {forbidden}!",
            )
        passed.append(
            f"POST /api/generate ({TEMP_SLUG}) -> 200 OK (concept + motion HTML only; NO PDF/DOCX/GIF/CSV built)"
        )

        # 7. MULTI-TURN FOLLOW-UP: POST /api/chat must reply with thinking_summary and STILL not create PDF
        st, _, body = _http_post(
            "/api/chat",
            {"slug": TEMP_SLUG, "message": "What is the impedance matching formula?"},
        )
        _assert(st == 200, f"POST /api/chat follow-up returned {st}: {body.decode('utf-8', 'replace')}")
        chat_data = json.loads(body.decode("utf-8"))
        aturn = chat_data.get("assistant_turn") or {}
        _assert(bool(aturn.get("thinking_summary")), "Follow-up missing thinking_summary")
        _assert(bool(aturn.get("text")), "Follow-up missing assistant reply text")
        _assert(not (temp_bundle_dir / "study_guide.pdf").exists(), "Follow-up chat unexpectedly created PDF!")
        passed.append("POST /api/chat (multi-turn follow-up) -> 200 OK (thinking_summary + answer; still NO PDF)")

        # 8. CHAT-TRIGGERED SINGLE EXPORT: "create Anki cards" builds ONLY cue_cards.csv
        st, _, body = _http_post(
            "/api/chat",
            {"slug": TEMP_SLUG, "message": "create Anki cards"},
        )
        _assert(st == 200, f"POST /api/chat export request returned {st}")
        exp_chat = json.loads(body.decode("utf-8"))
        gen_dls = exp_chat.get("generated_downloads") or []
        _assert(any(d.get("format") == "csv" for d in gen_dls), f"Expected csv download card, got {gen_dls}")
        _assert((temp_bundle_dir / "cue_cards.csv").is_file(), "cue_cards.csv was not built on chat request")
        _assert(not (temp_bundle_dir / "study_guide.pdf").exists(), "Anki request unexpectedly built PDF!")
        _assert(not (temp_bundle_dir / "study_guide.docx").exists(), "Anki request unexpectedly built DOCX!")
        passed.append("POST /api/chat ('create Anki cards') -> 200 OK (built ONLY cue_cards.csv)")

        # 9. ON-DEMAND PDF EXPORT + ATTACHMENT DOWNLOAD
        st, _, body = _http_post(f"/api/export/{TEMP_SLUG}/pdf")
        _assert(st == 200, f"POST /api/export/{TEMP_SLUG}/pdf returned {st}: {body.decode('utf-8', 'replace')}")
        pdf_exp = json.loads(body.decode("utf-8"))
        _assert(pdf_exp.get("built") is True, f"Expected built=True on first PDF export, got {pdf_exp}")
        _assert(pdf_exp.get("download_url") == f"/api/download/{TEMP_SLUG}/pdf", "Unexpected download_url")
        _assert(not (temp_bundle_dir / "study_guide.docx").exists(), "PDF export unexpectedly built DOCX!")
        _assert(not (temp_bundle_dir / "motion_clip.gif").exists(), "PDF export unexpectedly built GIF!")

        # Download the on-demand built PDF and verify headers + magic bytes
        st, hdrs, pdf_bytes = _http_get(f"/api/download/{TEMP_SLUG}/pdf")
        _assert(st == 200, f"GET /api/download/{TEMP_SLUG}/pdf returned {st}")
        _assert("application/pdf" in hdrs.get("content-type", ""), f"Bad content-type: {hdrs}")
        _assert("attachment" in hdrs.get("content-disposition", "").lower(), f"Missing Content-Disposition attachment: {hdrs}")
        _assert(pdf_bytes.startswith(b"%PDF"), "Downloaded on-demand PDF does not start with %PDF")
        passed.append(
            f"POST /api/export/{TEMP_SLUG}/pdf + GET /api/download/{TEMP_SLUG}/pdf -> 200 OK "
            f"({len(pdf_bytes)}B, application/pdf, Content-Disposition: attachment)"
        )

        # Second export call returns instant cached result (built=False)
        st, _, body = _http_post(f"/api/export/{TEMP_SLUG}/pdf")
        _assert(st == 200 and json.loads(body.decode("utf-8")).get("built") is False, "Second PDF export should hit cache")
        passed.append(f"POST /api/export/{TEMP_SLUG}/pdf (cached) -> 200 OK (built=False)")

        print("=" * 78)
        print("RF & Telecom Concept Studio Verification: ALL CHECKS PASSED")
        print("=" * 78)
        for line in passed:
            print(f"  [PASS] {line}")
        print("=" * 78)
        return 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        if proc.stdout is not None:
            proc.stdout.close()
        if temp_bundle_dir.exists():
            shutil.rmtree(temp_bundle_dir, ignore_errors=True)
        print(f"Test server shut down cleanly (exit code={proc.returncode}); temp bundle cleaned.")


if __name__ == "__main__":
    raise SystemExit(run_checks())
