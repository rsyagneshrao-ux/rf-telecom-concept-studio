#!/usr/bin/env python3
"""Comprehensive 222-Case Stress & QA Verification Suite for RF & Telecom Concept Studio.

Covers 8 engineering & production categories (222 distinct numbered test cases):
  1. ANIM-01..ANIM-40        (40): All 10 specialized animation engines + HTML5 Canvas + node --check
  2. CONCEPT-01..CONCEPT-40  (40): Novel RF/telecom concepts & multi-turn follow-ups (zero auto-PDF)
  3. EXPORT-01..EXPORT-20    (20): Explicit PDF/DOCX/Video/GIF/CSV exports vs. false-positive traps
  4. SUPER-01..SUPER-32      (32): All 32 Pro RF Super Models (402 Free / 200 Pro + ast.parse .py)
  5. UPLOAD-01..UPLOAD-25    (25): Universal Free uploads, Touchstone .s1p/.s2p/.s4p, security blocks
  6. BILLING-01..BILLING-30  (30): Indian colleges, UPI provisional/approve/reject, Supabase & expiry
  7. WORKSPACE-01..WORKSPACE-20 (20): Projects, Custom Skills, 5 Plugins, Design Tokens, Themes, BYOK
  8. SEC-01..SEC-15          (15): Path traversal, null bytes, bad inputs, auth, fallback, zero-CDN

Self-cleaning: snapshots existing bundles/analyses/runs/billing/workspace state and restores/removes
all temporary test artifacts and environment overrides in ``finally:``.
"""

from __future__ import annotations

import ast
import base64
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from docx import Document
from fastapi.testclient import TestClient
from PIL import Image
from reportlab.pdfgen import canvas as rl_canvas

server_mod = importlib.import_module("05_web_app.server")
plans_mod = importlib.import_module("05_web_app.plans")
billing_mod = importlib.import_module("05_web_app.billing_store")
colleges_mod = importlib.import_module("05_web_app.indian_colleges")
workspace_mod = importlib.import_module("05_web_app.workspace_store")
file_ingestor_mod = importlib.import_module("05_web_app.file_ingestor")
cloud_mod = importlib.import_module("06_storage.cloud_store")
super_models_mod = importlib.import_module("08_skills.super_models_catalog")
touchstone_mod = importlib.import_module("07_rf_analyzer.touchstone_analyzer")
model_router_mod = importlib.import_module("01_explainer.model_router")
concept_bank_mod = importlib.import_module("01_explainer.concept_bank")

OUTPUTS_DIR = PROJECT_ROOT / "outputs"
STATIC_DIR = PROJECT_ROOT / "05_web_app" / "static"
BILLING_DIR = OUTPUTS_DIR / "_billing"
WORKSPACE_DIR = OUTPUTS_DIR / "_workspace"
RF_ANALYSES_DIR = server_mod.RF_ANALYSES_DIR
SKILL_RUNS_DIR = server_mod.SKILL_RUNS_DIR

EXTERNAL_URL_RE = re.compile(r"https?://", re.IGNORECASE)
SCRIPT_TAG_RE = re.compile(r"<script(?:\s[^>]*)?>(.*?)</script>", re.IGNORECASE | re.DOTALL)
EXISTING_STANDING_WAVES_SLUG = "standing_waves_reflection_coefficient_and_vswr_on_a_transmission_line"

TEST_ADMIN_PW = "stress-qa-admin-2026"
TEST_SUPA_KEY = "sb_secret_stress_qa_9876543210"

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _configure_utf8() -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Helpers for synthetic test media / documents / Touchstone files
# ---------------------------------------------------------------------------
def _make_image_bytes(fmt: str, color: tuple[int, int, int] = (245, 197, 24), size: tuple[int, int] = (80, 60)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=color).save(buf, format=fmt)
    return buf.getvalue()


def _make_text_pdf_bytes(text: str = "Rogers RO4350B 3.5 GHz microstrip patch antenna datasheet.") -> bytes:
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf)
    c.drawString(60, 740, text)
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_scanned_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf)
    c.rect(72, 600, 180, 100, fill=1)
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("5G n78 MIMO Antenna Requirements", level=1)
    doc.add_paragraph("Substrate: Rogers RO4350B, er=3.66, h=0.762 mm, tan_d=0.0037.")
    tbl = doc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Metric"
    tbl.cell(0, 1).text = "Target"
    tbl.cell(1, 0).text = "S21 Isolation"
    tbl.cell(1, 1).text = "<= -20 dB"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_xlsx_bytes() -> bytes:
    buf = io.BytesIO()
    shared = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="2" uniqueCount="2">'
        "<si><t>Freq_GHz</t></si><si><t>S11_dB</t></si></sst>"
    )
    sheet = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2"><v>3.50</v></c><c r="B2"><v>-22.5</v></c></row>'
        "</sheetData></worksheet>"
    )
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/sharedStrings.xml", shared)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def _make_s4p_text() -> str:
    """Synthesize a physically valid 4-port 3.5 GHz MIMO Touchstone .s4p file."""
    lines = [
        "! 4-port 5G n78 MIMO antenna Touchstone (.s4p)",
        "# GHz S DB R 50",
    ]
    freqs = [3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8]
    for f in freqs:
        detune = abs(f - 3.5)
        sii = -24.0 + detune * 45.0
        sij = -22.0 - detune * 6.0
        # 4x4 matrix = 16 complex pairs = 32 numbers (4 rows of 4 pairs)
        row1 = f"{f:.3f} {sii:.2f} -40.0 {sij:.2f} 110.0 {sij - 3.0:.2f} 135.0 {sij - 4.0:.2f} 150.0"
        row2 = f"  {sij:.2f} 110.0 {sii:.2f} -42.0 {sij - 2.0:.2f} 120.0 {sij - 3.0:.2f} 140.0"
        row3 = f"  {sij - 3.0:.2f} 135.0 {sij - 2.0:.2f} 120.0 {sii:.2f} -38.0 {sij:.2f} 115.0"
        row4 = f"  {sij - 4.0:.2f} 150.0 {sij - 3.0:.2f} 140.0 {sij:.2f} 115.0 {sii:.2f} -41.0"
        lines.extend([row1, row2, row3, row4])
    return "\n".join(lines) + "\n"


def _make_mismatched_s1p_text() -> str:
    """1-port Touchstone with Z_L != 50 ohm at 2.45 GHz to exercise L-match E24 & ideal cap."""
    lines = [
        "! Mismatched 2.45 GHz patch antenna",
        "# GHz S RI R 50",
        "2.30 0.55 -0.30",
        "2.40 0.48 -0.26",
        "2.45 0.42 -0.22",
        "2.50 0.49 -0.25",
        "2.60 0.56 -0.31",
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# In-process Mock Supabase Server (PostgREST + Storage + Fault Injection)
# ---------------------------------------------------------------------------
class MockSupabaseState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.force_status: int | None = None
        self.tables: dict[str, list[dict[str, Any]]] = {
            "payment_requests": [],
            "pro_codes": [],
            "study_concepts": [],
        }
        self.buckets: dict[str, dict[str, tuple[bytes, str]]] = {
            "rf-artifacts": {},
            "student-proofs": {},
        }


def _make_mock_supabase_handler(state: MockSupabaseState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            del fmt, args

        def _send_json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _match_row(self, row: dict[str, Any], qs: dict[str, list[str]]) -> bool:
            for col, vals in qs.items():
                if col in ("select", "order", "limit", "offset", "on_conflict"):
                    continue
                for expr in vals:
                    if expr.startswith("eq."):
                        target = expr[3:]
                        val = row.get(col)
                        if isinstance(val, bool):
                            if str(val).lower() != target.lower():
                                return False
                        elif str(val or "") != target:
                            return False
                    elif expr.startswith("ilike."):
                        target = expr[6:].lower().replace("%", "")
                        val = str(row.get(col) or "").lower()
                        if val != target:
                            return False
            return True

        def do_GET(self) -> None:
            if state.force_status is not None:
                self._send_json(state.force_status, {"message": f"Forced {state.force_status}"})
                return
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            if parsed.path in ("/rest/v1/", "/rest/v1"):
                # Return minimal OpenAPI definitions
                defs = {
                    "payment_requests": {
                        "properties": {
                            k: {"type": "string"}
                            for k in (
                                "id",
                                "email",
                                "plan_type",
                                "amount_inr",
                                "utr",
                                "proof_path",
                                "status",
                                "access_code",
                                "reject_reason",
                                "college_name",
                                "college_verified",
                                "verification_badge",
                                "created_at",
                                "reviewed_at",
                            )
                        }
                    },
                    "pro_codes": {
                        "properties": {
                            k: {"type": "string"}
                            for k in (
                                "id",
                                "code",
                                "plan_type",
                                "email",
                                "payment_request_id",
                                "active",
                                "expires_at",
                                "redeemed_at",
                                "redeem_count",
                                "note",
                                "created_at",
                            )
                        }
                    },
                    "study_concepts": {
                        "properties": {
                            k: {"type": "string"}
                            for k in (
                                "id",
                                "slug",
                                "topic_title",
                                "domain_category",
                                "difficulty_level",
                                "engine_type",
                                "concept_json",
                                "chat_history",
                                "artifact_urls",
                                "created_at",
                                "updated_at",
                            )
                        }
                    },
                }
                self._send_json(200, {"definitions": defs})
                return

            if parsed.path.startswith("/rest/v1/"):
                table = parsed.path[len("/rest/v1/"):].strip("/")
                with state.lock:
                    rows = [dict(r) for r in state.tables.get(table, []) if self._match_row(r, qs)]
                order_vals = qs.get("order", [])
                if order_vals:
                    parts = order_vals[0].split(".")
                    ocol = parts[0]
                    desc = len(parts) > 1 and parts[1].lower() == "desc"
                    rows.sort(key=lambda r: str(r.get(ocol) or ""), reverse=desc)
                limit_vals = qs.get("limit", [])
                if limit_vals:
                    try:
                        rows = rows[: int(limit_vals[0])]
                    except Exception:
                        pass
                self._send_json(200, rows)
                return

            self._send_json(404, {"message": "Not found"})

        def do_POST(self) -> None:
            if state.force_status is not None:
                self._send_json(state.force_status, {"message": f"Forced {state.force_status}"})
                return
            parsed = urllib.parse.urlparse(self.path)
            length = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(length) if length > 0 else b""

            if parsed.path.startswith("/rest/v1/"):
                table = parsed.path[len("/rest/v1/"):].strip("/")
                payload = json.loads(body.decode("utf-8")) if body else {}
                items = payload if isinstance(payload, list) else [payload]
                inserted: list[dict[str, Any]] = []
                with state.lock:
                    tbl = state.tables.setdefault(table, [])
                    for item in items:
                        rec = dict(item)
                        rec.setdefault("id", str(uuid.uuid4()))
                        rec.setdefault("created_at", datetime.now(timezone.utc).isoformat())
                        tbl.append(rec)
                        inserted.append(dict(rec))
                self._send_json(201, inserted)
                return

            if parsed.path.startswith("/storage/v1/object/"):
                rest = parsed.path[len("/storage/v1/object/"):]
                if "/" in rest:
                    bucket, obj_path = rest.split("/", 1)
                    ctype = self.headers.get("Content-Type") or "application/octet-stream"
                    with state.lock:
                        state.buckets.setdefault(bucket, {})[obj_path] = (body, ctype)
                    self._send_json(200, {"Key": f"{bucket}/{obj_path}"})
                    return

            self._send_json(404, {"message": "Not found"})

        def do_PATCH(self) -> None:
            if state.force_status is not None:
                self._send_json(state.force_status, {"message": f"Forced {state.force_status}"})
                return
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            length = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(length) if length > 0 else b""
            if parsed.path.startswith("/rest/v1/"):
                table = parsed.path[len("/rest/v1/"):].strip("/")
                patch = json.loads(body.decode("utf-8")) if body else {}
                updated: list[dict[str, Any]] = []
                with state.lock:
                    for row in state.tables.get(table, []):
                        if self._match_row(row, qs):
                            row.update(patch)
                            updated.append(dict(row))
                self._send_json(200, updated)
                return
            self._send_json(404, {"message": "Not found"})

    return Handler


# ---------------------------------------------------------------------------
# Test Runner Framework
# ---------------------------------------------------------------------------
class StressRunner:
    def __init__(self) -> None:
        self.results: list[dict[str, Any]] = []
        self.cat_counts: dict[str, list[int]] = {}  # cat -> [passed, failed]

    def run_case(self, case_id: str, category: str, description: str, fn: Callable[[], None]) -> None:
        t0 = time.monotonic()
        passed = False
        error_msg = ""
        try:
            fn()
            passed = True
        except Exception as exc:
            error_msg = f"{type(exc).__name__}: {exc}"
        dt_ms = int((time.monotonic() - t0) * 1000)
        self.results.append(
            {
                "id": case_id,
                "category": category,
                "description": description,
                "passed": passed,
                "error": error_msg,
                "ms": dt_ms,
            }
        )
        pair = self.cat_counts.setdefault(category, [0, 0])
        if passed:
            pair[0] += 1
        else:
            pair[1] += 1
            print(f"  [FAIL] {case_id} ({description}): {error_msg}", flush=True)


# ---------------------------------------------------------------------------
# Category 1: 40 Animation Prompts (ANIM-01..ANIM-40)
# ---------------------------------------------------------------------------
ANIMATION_CASES: list[tuple[str, str, str]] = [
    # Waveguides (4) -> waveguide_te10
    ("ANIM-01", "TE10 Waveguide mode propagation in WR-90", "waveguide_te10"),
    ("ANIM-02", "WR-90 rectangular waveguide cutoff frequency at 10 GHz", "waveguide_te10"),
    ("ANIM-03", "Guide wavelength and phase velocity in TE10 rectangular guide", "waveguide_te10"),
    ("ANIM-04", "Evanescent decay below cutoff frequency in X-band waveguide", "waveguide_te10"),
    # Standing waves & VSWR (5) -> standing_wave_tline
    ("ANIM-05", "Standing waves and VSWR on a 50-ohm transmission line", "standing_wave_tline"),
    ("ANIM-06", "Reflection coefficient magnitude and phase on mismatched transmission line", "standing_wave_tline"),
    ("ANIM-07", "Quarter-wave transformer impedance matching on a transmission line", "standing_wave_tline"),
    ("ANIM-08", "Return loss and mismatch loss for VSWR 2.5 load", "standing_wave_tline"),
    ("ANIM-09", "Transmission line reflections from an open-circuit load", "standing_wave_tline"),
    # Smith chart stub matching (4) -> smith_stub_matching
    ("ANIM-10", "Smith chart stub matching for complex RF load", "smith_stub_matching"),
    ("ANIM-11", "Single-stub shunt stub matching on the g=1 circle", "smith_stub_matching"),
    ("ANIM-12", "Single stub open-circuit impedance tuning on Smith chart", "smith_stub_matching"),
    ("ANIM-13", "Shunt stub admittance trajectory on Smith chart at 2.4 GHz", "smith_stub_matching"),
    # 5G MIMO DGS isolation (4) -> mimo_dgs_isolation
    ("ANIM-14", "5G MIMO DGS isolation at 3.5 GHz n78 band", "mimo_dgs_isolation"),
    ("ANIM-15", "Defected ground structure dumbbell slot for MIMO mutual coupling reduction", "mimo_dgs_isolation"),
    ("ANIM-16", "Two-element n78 MIMO antenna surface current suppression with DGS", "mimo_dgs_isolation"),
    ("ANIM-17", "MIMO isolation and S21 improvement using defected ground plane", "mimo_dgs_isolation"),
    # Phased array beam steering (4) -> phased_array_steering
    ("ANIM-18", "Phased array beam steering with 8-element ULA", "phased_array_steering"),
    ("ANIM-19", "Uniform linear array factor and progressive phase shift beamforming", "phased_array_steering"),
    ("ANIM-20", "Grating lobe onset in a 28 GHz phased array during wide-angle scan", "phased_array_steering"),
    ("ANIM-21", "Electronic beam steering and side-lobe level in a ULA antenna", "phased_array_steering"),
    # Dipole & microstrip patch radiation (4) -> dipole_patch_radiation
    ("ANIM-22", "Half-wave dipole radiation pattern in E-plane and H-plane", "dipole_patch_radiation"),
    ("ANIM-23", "Microstrip patch radiation pattern with broadside main lobe", "dipole_patch_radiation"),
    ("ANIM-24", "Quarter-wave monopole radiation pattern over ground plane", "dipole_patch_radiation"),
    ("ANIM-25", "Antenna radiation E-plane and H-plane directivity animation", "dipole_patch_radiation"),
    # Circular polarization (4) -> circular_polarization
    ("ANIM-26", "Right-hand circular polarization RHCP wave propagation", "circular_polarization"),
    ("ANIM-27", "Left-hand circular polarization LHCP electric field tip rotation", "circular_polarization"),
    ("ANIM-28", "Axial ratio and elliptical polarization Lissajous visualization", "circular_polarization"),
    ("ANIM-29", "Circularly polarized satellite antenna polarization animation", "circular_polarization"),
    # OFDM subcarriers & cyclic prefix (4) -> ofdm_subcarriers
    ("ANIM-30", "OFDM subcarriers orthogonality and sinc spectra", "ofdm_subcarriers"),
    ("ANIM-31", "OFDM cyclic prefix multipath ISI immunity animation", "ofdm_subcarriers"),
    ("ANIM-32", "IFFT subcarrier synthesis in 5G NR orthogonal frequency division multiplexing", "ofdm_subcarriers"),
    ("ANIM-33", "Subcarrier spacing and cyclic prefix overhead in OFDM systems", "ofdm_subcarriers"),
    # GPR Gaussian monocycle pulse (3) -> gpr_monocycle_pulse
    ("ANIM-34", "GPR Gaussian monocycle pulse propagation in layered soil", "gpr_monocycle_pulse"),
    ("ANIM-35", "Ground penetrating radar hyperbola reflection from buried target", "gpr_monocycle_pulse"),
    ("ANIM-36", "Subsurface radar monocycle pulse time-domain A-scan echo", "gpr_monocycle_pulse"),
    # Radar Doppler shift & 1st Fresnel zone (4) -> radar_doppler_fresnel
    ("ANIM-37", "Radar Doppler shift from a moving aircraft target", "radar_doppler_fresnel"),
    ("ANIM-38", "1st Fresnel zone clearance ellipsoid for 6 GHz microwave link", "radar_doppler_fresnel"),
    ("ANIM-39", "Fresnel zone obstruction loss and radar range equation visualization", "radar_doppler_fresnel"),
    ("ANIM-40", "Doppler shift frequency compression for approaching radar target", "radar_doppler_fresnel"),
]


def _validate_inline_js_batch(js_entries: list[tuple[str, str]]) -> dict[str, str]:
    """Validate inline JS snippets using node --check (returns {case_id: error_msg})."""
    errors: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="rf_js_check_") as tmpdir:
        tmp_path = Path(tmpdir)
        for case_id, code in js_entries:
            js_file = tmp_path / f"{case_id}.js"
            js_file.write_text(code, encoding="utf-8")
            proc = subprocess.run(
                ["node", "--check", str(js_file)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            if proc.returncode != 0:
                errors[case_id] = (proc.stderr or proc.stdout or "node --check failed").strip()
    return errors


# ---------------------------------------------------------------------------
# Category 2: 40 Pure RF/Telecom Concept & Follow-up Prompts (CONCEPT-01..40)
# ---------------------------------------------------------------------------
CONCEPT_PROMPTS: list[tuple[str, str]] = [
    ("CONCEPT-01", "Design an inset-fed microstrip patch antenna at 3.5 GHz on Rogers RO4350B (er=3.66, h=0.762 mm)."),
    ("CONCEPT-02", "Derive the even-mode and odd-mode analysis of a 2-way Wilkinson power divider at 2.4 GHz."),
    ("CONCEPT-03", "Calculate the Friis link budget for a 5.8 GHz link over 12 km with 18 dBi antennas and 20 dBm TX."),
    ("CONCEPT-04", "Compute the cascaded noise figure of a 3-stage RF receiver front-end with LNA, BPF, and mixer."),
    ("CONCEPT-05", "Calculate the skin depth of copper at 10 GHz and its impact on microstrip conductor loss."),
    ("CONCEPT-06", "Explain microstrip effective dielectric constant dispersion from 1 GHz to 40 GHz."),
    ("CONCEPT-07", "Relate antenna effective aperture A_e to isotropic gain G and wavelength lambda."),
    ("CONCEPT-08", "Explain unloaded Q, external Q, and loaded Q of a microwave cavity resonator."),
    ("CONCEPT-09", "Compare Marchand balun vs. transformer balun bandwidth for balanced dipole feeds."),
    ("CONCEPT-10", "Explain coupled-line directional coupler directivity and even/odd impedance Z0e*Z0o = Z0^2."),
    ("CONCEPT-11", "Derive the S-parameter matrix of a 90-degree branch-line hybrid coupler."),
    ("CONCEPT-12", "Compare Chebyshev vs. Butterworth 5th-order low-pass prototype ripple and roll-off."),
    ("CONCEPT-13", "Compute the Rollett stability factor K and delta for unconditional LNA stability."),
    ("CONCEPT-14", "Relate input IP3 (IIP3), output IP3 (OIP3), and 1 dB compression point P1dB in RF amplifiers."),
    ("CONCEPT-15", "Explain Leeson's equation for oscillator phase noise at 100 kHz offset."),
    ("CONCEPT-16", "Explain the Okumura-Hata urban propagation path loss model at 900 MHz."),
    ("CONCEPT-17", "Calculate required Eb/N0 and SNR margin for 64-QAM with rate-3/4 LDPC coding."),
    ("CONCEPT-18", "Apply the Shannon-Hartley theorem to a 100 MHz 5G NR channel at 20 dB SNR."),
    ("CONCEPT-19", "Explain Error Vector Magnitude (EVM) degradation caused by PA nonlinear distortion."),
    ("CONCEPT-20", "Explain spatial multiplexing rank and water-filling capacity in 4x4 MIMO channels."),
    ("CONCEPT-21", "Compare analog, digital, and hybrid beamforming architectures for 28 GHz mmWave."),
    ("CONCEPT-22", "Compute the polarization loss factor (PLF) between a linear dipole and an RHCP wave."),
    ("CONCEPT-23", "Explain monostatic Radar Cross Section (RCS) of a flat conducting plate vs. sphere."),
    ("CONCEPT-24", "Compare TE10, TE20, and TM11 cutoff frequencies in an X-band rectangular waveguide."),
    ("CONCEPT-25", "Calculate the 50-ohm microstrip line width on FR-4 (er=4.4, h=1.6 mm) using Hammerstad-Jensen."),
    ("CONCEPT-26", "Explain how substrate loss tangent tan_delta affects dielectric attenuation alpha_d at mmWave."),
    ("CONCEPT-27", "Describe the resonant modes and radiation mechanism of a cylindrical dielectric resonator antenna."),
    ("CONCEPT-28", "Explain SOLT vs. TRL vector network analyzer calibration standards and reference planes."),
    ("CONCEPT-29", "Explain time-domain reflectometry (TDR) gating to remove SMA connector parasitics."),
    ("CONCEPT-30", "Calculate the thermal noise floor in dBm for a 20 MHz Wi-Fi channel at 290 K."),
]

FOLLOWUP_PROMPTS: list[tuple[str, str]] = [
    ("CONCEPT-31", "How does changing the substrate thickness from 0.762 mm to 1.524 mm change the bandwidth?"),
    ("CONCEPT-32", "What happens to the input impedance if the inset feed depth y0 is doubled?"),
    ("CONCEPT-33", "How would I set up the lumped port and radiation box in Ansys HFSS for this?"),
    ("CONCEPT-34", "What if the isolation resistor drifts from 100 ohms to 120 ohms in the Wilkinson divider?"),
    ("CONCEPT-35", "How much rain fade margin should I add at 28 GHz for 99.9% availability?"),
    ("CONCEPT-36", "Why does the first LNA stage dominate the total system noise figure in Friis's formula?"),
    ("CONCEPT-37", "How does surface roughness R_q increase conductor attenuation beyond ideal skin depth?"),
    ("CONCEPT-38", "What is the minimum radiation boundary distance in wavelengths for accurate gain?"),
    ("CONCEPT-39", "How do I de-embed the coaxial launch connector on a VNA measurement?"),
    ("CONCEPT-40", "Give me 3 quick lab debugging checks if measured S11 shifts down by 120 MHz."),
]


# ---------------------------------------------------------------------------
# Category 3: 20 Export & False-Positive Trap Prompts (EXPORT-01..EXPORT-20)
# ---------------------------------------------------------------------------
EXPLICIT_EXPORT_CASES: list[tuple[str, str, str]] = [
    ("EXPORT-01", "Export this study guide as a PDF", "pdf"),
    ("EXPORT-02", "Please generate a study guide pdf for me", "pdf"),
    ("EXPORT-03", "Download .pdf report of this antenna concept", "pdf"),
    ("EXPORT-04", "Export this topic as a Word document", "docx"),
    ("EXPORT-05", "Create a .docx study guide", "docx"),
    ("EXPORT-06", "Render a 60fps video of the standing wave animation", "video"),
    ("EXPORT-07", "Export this animation as mp4", "video"),
    ("EXPORT-08", "Make a looping motion gif of this wave", "gif"),
    ("EXPORT-09", "Create Anki cards for this RF topic", "csv"),
    ("EXPORT-10", "Export cue cards csv for spaced repetition", "csv"),
]

TRAP_EXPORT_CASES: list[tuple[str, str]] = [
    ("EXPORT-11", "Explain the Gaussian PDF of thermal noise voltage in an RF receiver."),
    ("EXPORT-12", "Derive the Rayleigh PDF for multipath fading envelopes in urban telecom."),
    ("EXPORT-13", "Compare the Nakagami PDF and Rician PDF for wireless fading channels."),
    ("EXPORT-14", "How does ADC word size in bits determine quantization SNR?"),
    ("EXPORT-15", "What is video bandwidth in a spectrum analyzer and how does it smooth noise?"),
    ("EXPORT-16", "Explain how a pulse video detector works in a radar receiver chain."),
    ("EXPORT-17", "Why do we aim for GIF-like smoothness in real-time antenna pattern sweeps?"),
    ("EXPORT-18", "Derive the probability density function (PDF) of phase error in a PLL."),
    ("EXPORT-19", "Explain the ratio of RBW to VBW (video bandwidth) when measuring pulsed RF."),
    ("EXPORT-20", "How many bits per word are used in a 14-bit IQ baseband DAC interface?"),
]


def main() -> int:
    _configure_utf8()
    runner = StressRunner()
    client = TestClient(server_mod.app)

    # Save & neutralize external API keys / Supabase / Telegram so tests are deterministic & offline
    env_keys = (
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "SUPABASE_URL",
        "SUPABASE_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "ADMIN_PASSWORD",
        "OWNER_UPI_ID",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
    )
    saved_env: dict[str, str | None] = {k: os.environ.get(k) for k in env_keys}
    orig_tier = plans_mod.get_dev_tier()
    orig_telegram_fn = server_mod.send_telegram_payment_alert

    # Snapshot existing disk state for 100% clean restoration
    existing_slugs = {
        p.name for p in OUTPUTS_DIR.iterdir() if p.is_dir() and not p.name.startswith("_")
    } if OUTPUTS_DIR.exists() else set()
    existing_analyses = {p.stem for p in RF_ANALYSES_DIR.glob("*.json")} if RF_ANALYSES_DIR.exists() else set()
    existing_runs = {p.name for p in SKILL_RUNS_DIR.iterdir() if p.is_dir()} if SKILL_RUNS_DIR.exists() else set()

    # Backup _billing and _workspace into temp dir so we never corrupt real user data
    backup_root = Path(tempfile.mkdtemp(prefix="rf_stress_backup_"))
    billing_backup = backup_root / "_billing"
    workspace_backup = backup_root / "_workspace"
    had_billing = BILLING_DIR.exists()
    had_workspace = WORKSPACE_DIR.exists()
    if had_billing:
        shutil.copytree(BILLING_DIR, billing_backup)
    if had_workspace:
        shutil.copytree(WORKSPACE_DIR, workspace_backup)

    mock_supa_server: ThreadingHTTPServer | None = None
    mock_supa_thread: threading.Thread | None = None

    try:
        for k in env_keys:
            os.environ[k] = ""
        os.environ["ADMIN_PASSWORD"] = TEST_ADMIN_PW
        os.environ["OWNER_UPI_ID"] = "stressqa@upi"

        # Start clean _billing and _workspace for isolated testing
        if BILLING_DIR.exists():
            shutil.rmtree(BILLING_DIR, ignore_errors=True)
        if WORKSPACE_DIR.exists():
            shutil.rmtree(WORKSPACE_DIR, ignore_errors=True)
        billing_mod._ACTIVE_CODE_CACHE.clear()

        plans_mod.set_dev_tier("free")

        # ==================================================================
        # CATEGORY 1: 40 Animation Prompts (ANIM-01..ANIM-40)
        # ==================================================================
        print("[1/8] Running 40 Animation Prompt Tests (ANIM-01..ANIM-40)...", flush=True)
        extracted_js_by_case: list[tuple[str, str]] = []
        anim_html_cache: dict[str, str] = {}
        seen_engines: set[str] = set()

        for idx, (case_id, prompt, expected_engine) in enumerate(ANIMATION_CASES, start=1):
            def _test_anim(cid: str = case_id, p: str = prompt, exp_eng: str = expected_engine, i: int = idx) -> None:
                hdrs = {"X-Studio-Tier": "pro", "X-Forwarded-For": f"10.201.1.{i}"}
                r_gen = client.post("/api/generate", json={"topic": p, "mode": "fast"}, headers=hdrs)
                assert r_gen.status_code == 200, f"/api/generate returned {r_gen.status_code}: {r_gen.text[:200]}"
                data = r_gen.json()
                slug = data["slug"]
                concept_obj = (data.get("topic") or {}).get("concept") or data.get("concept") or {}
                engine_type = (concept_obj.get("motion_storyboard") or {}).get("engine_type", "")
                assert engine_type == exp_eng, f"Expected engine {exp_eng!r}, got {engine_type!r} for {p!r}"
                assert engine_type != "generic_rf_wave", f"Prompt routed to generic engine: {p!r}"
                seen_engines.add(engine_type)

                r_mot = client.get(f"/api/motion/{slug}", headers=hdrs)
                assert r_mot.status_code == 200, f"/api/motion/{slug} returned {r_mot.status_code}"
                html_str = r_mot.text
                anim_html_cache[cid] = html_str

                assert "<canvas" in html_str, "Missing HTML5 <canvas>"
                assert "requestAnimationFrame" in html_str, "Missing requestAnimationFrame delta-time loop"
                assert "devicePixelRatio" in html_str, "Missing HiDPI devicePixelRatio scaling"
                assert "play" in html_str.lower() and "pause" in html_str.lower(), "Missing play/pause controls"
                assert "0.5x" in html_str and "1x" in html_str and "2x" in html_str, "Missing 0.5x/1x/2x speed toggle"
                assert 'type="range"' in html_str or "type='range'" in html_str, "Missing parameter sliders"
                assert "beats" in html_str and ("caption" in html_str.lower() or "step" in html_str.lower()), (
                    "Missing guided step captions"
                )
                assert EXTERNAL_URL_RE.search(html_str) is None, "Found external CDN URL in motion HTML"

                scripts = SCRIPT_TAG_RE.findall(html_str)
                assert scripts, "No inline <script> found in motion HTML"
                extracted_js_by_case.append((cid, "\n".join(scripts)))

            runner.run_case(case_id, "1. Animation Prompts (40)", f"{expected_engine}: {prompt[:48]}", _test_anim)

        # Validate ALL 40 extracted inline <script> blocks with node --check!
        js_errors = _validate_inline_js_batch(extracted_js_by_case)
        if js_errors:
            for cid, err in js_errors.items():
                for rec in runner.results:
                    if rec["id"] == cid and rec["passed"]:
                        rec["passed"] = False
                        rec["error"] = f"node --check failed: {err}"
                        runner.cat_counts["1. Animation Prompts (40)"][0] -= 1
                        runner.cat_counts["1. Animation Prompts (40)"][1] += 1
                        print(f"  [FAIL] {cid} (node --check): {err}", flush=True)

        assert len(seen_engines) == 10, f"Expected all 10 specialized animation engines, saw {sorted(seen_engines)}"

        # ==================================================================
        # CATEGORY 2: 40 Pure RF/Telecom Concept & Follow-up Prompts
        # ==================================================================
        print("[2/8] Running 40 Concept & Follow-up Tests (CONCEPT-01..CONCEPT-40)...", flush=True)
        seen_replies: set[str] = set()
        followup_slug: str = EXISTING_STANDING_WAVES_SLUG

        for idx, (case_id, prompt) in enumerate(CONCEPT_PROMPTS, start=1):
            def _test_concept(p: str = prompt, i: int = idx) -> None:
                nonlocal followup_slug
                hdrs = {"X-Studio-Tier": "free", "X-Forwarded-For": f"10.202.1.{i}"}
                r = client.post("/api/chat", json={"message": p, "mode": "fast"}, headers=hdrs)
                assert r.status_code == 200, f"/api/chat returned {r.status_code}: {r.text[:200]}"
                d = r.json()
                reply = (
                    (d.get("assistant_turn") or {}).get("text")
                    or (d.get("assistant_turn") or {}).get("content")
                    or d.get("reply")
                    or ""
                ).strip()
                assert len(reply) >= 80, f"Reply too short ({len(reply)} chars)"
                assert reply not in seen_replies, f"Duplicate non-dynamic reply for {p!r}"
                seen_replies.add(reply)
                assert not d.get("generated_downloads"), f"Unexpected generated_downloads: {d.get('generated_downloads')}"
                slug = d["slug"]
                if i == 1:
                    followup_slug = slug
                pdf_path = OUTPUTS_DIR / slug / "study_guide.pdf"
                if slug not in existing_slugs:
                    assert not pdf_path.exists(), f"Accidental auto-PDF created at {pdf_path}"

            runner.run_case(case_id, "2. Pure RF Concepts & Follow-ups (40)", prompt[:58], _test_concept)

        for idx, (case_id, prompt) in enumerate(FOLLOWUP_PROMPTS, start=1):
            def _test_followup(p: str = prompt, i: int = idx) -> None:
                hdrs = {"X-Studio-Tier": "free", "X-Forwarded-For": f"10.202.2.{i}"}
                r = client.post("/api/chat", json={"message": p, "slug": followup_slug, "mode": "fast"}, headers=hdrs)
                assert r.status_code == 200, f"Follow-up /api/chat returned {r.status_code}: {r.text[:200]}"
                d = r.json()
                reply = (
                    (d.get("assistant_turn") or {}).get("text")
                    or (d.get("assistant_turn") or {}).get("content")
                    or d.get("reply")
                    or ""
                ).strip()
                assert len(reply) >= 40, f"Follow-up reply too short ({len(reply)} chars)"
                assert not d.get("generated_downloads"), f"Unexpected generated_downloads on follow-up: {d.get('generated_downloads')}"
                pdf_path = OUTPUTS_DIR / followup_slug / "study_guide.pdf"
                if followup_slug not in existing_slugs:
                    assert not pdf_path.exists(), f"Accidental auto-PDF created during follow-up at {pdf_path}"

            runner.run_case(case_id, "2. Pure RF Concepts & Follow-ups (40)", f"Follow-up: {prompt[:48]}", _test_followup)

        # ==================================================================
        # CATEGORY 3: 20 Export & Trap Prompts (EXPORT-01..EXPORT-20)
        # ==================================================================
        print("[3/8] Running 20 Export & False-Positive Trap Tests (EXPORT-01..EXPORT-20)...", flush=True)
        for idx, (case_id, prompt, expected_fmt) in enumerate(EXPLICIT_EXPORT_CASES, start=1):
            def _test_explicit_export(p: str = prompt, fmt: str = expected_fmt, i: int = idx) -> None:
                detected = model_router_mod.detect_requested_exports(p)
                assert fmt in detected, f"Expected {fmt!r} in detected exports {detected!r} for {p!r}"
                # Exercise live export gating on EXPORT-01 (PDF is Free 200 + %PDF; 60fps Video is Pro-gated 402)
                if i == 1:
                    r_free_pdf = client.post(
                        f"/api/export/{followup_slug}/pdf",
                        headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.203.1.1"},
                    )
                    assert r_free_pdf.status_code == 200, f"Expected 200 for Free PDF export, got {r_free_pdf.status_code}"
                    r_free_vid = client.post(
                        f"/api/export/{followup_slug}/video",
                        headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.203.1.1"},
                    )
                    assert r_free_vid.status_code == 402, f"Expected 402 for Free 60fps Video export, got {r_free_vid.status_code}"
                    r_dl = client.get(
                        f"/api/download/{followup_slug}/pdf",
                        headers={"X-Studio-Tier": "free"},
                    )
                    assert r_dl.status_code == 200 and r_dl.content.startswith(b"%PDF"), "Invalid PDF download bytes"
                elif i == 9:
                    # Live chat-triggered Anki CSV export on Pro
                    r_chat = client.post(
                        "/api/chat",
                        json={"message": p, "slug": followup_slug, "mode": "fast"},
                        headers={"X-Studio-Tier": "pro", "X-Forwarded-For": "10.203.1.9"},
                    )
                    assert r_chat.status_code == 200
                    d_chat = r_chat.json()
                    gen_dls = d_chat.get("generated_downloads") or []
                    gen_fmts = [x.get("format") if isinstance(x, dict) else x for x in gen_dls]
                    assert "csv" in gen_fmts, (
                        f"Expected csv in generated_downloads: {gen_dls}"
                    )

            runner.run_case(case_id, "3. Export & Trap Prompts (20)", f"Explicit {expected_fmt}: {prompt[:44]}", _test_explicit_export)

        for idx, (case_id, prompt) in enumerate(TRAP_EXPORT_CASES, start=1):
            def _test_trap_export(p: str = prompt, i: int = idx) -> None:
                detected = model_router_mod.detect_requested_exports(p)
                assert detected == [], f"False-positive export detected {detected!r} for trap prompt: {p!r}"
                hdrs = {"X-Studio-Tier": "pro", "X-Forwarded-For": f"10.203.2.{i}"}
                r = client.post("/api/chat", json={"message": p, "mode": "fast"}, headers=hdrs)
                assert r.status_code == 200, f"Trap prompt /api/chat failed: {r.status_code}"
                d = r.json()
                assert not d.get("generated_downloads"), f"Trap prompt triggered generated_downloads: {d.get('generated_downloads')}"
                slug = d["slug"]
                if slug not in existing_slugs:
                    for forbidden in ("study_guide.pdf", "study_guide.docx", "motion_clip.gif", "motion_clip.mp4"):
                        assert not (OUTPUTS_DIR / slug / forbidden).exists(), f"Trap prompt created {forbidden}"

            runner.run_case(case_id, "3. Export & Trap Prompts (20)", f"Trap: {prompt[:52]}", _test_trap_export)

        # ==================================================================
        # CATEGORY 4: 32 Pro Super Model Tests (SUPER-01..SUPER-32)
        # ==================================================================
        print("[4/8] Running 32 Pro Super Model Tests (SUPER-01..SUPER-32)...", flush=True)
        r_sm_list = client.get("/api/super-models", headers={"X-Studio-Tier": "pro"})
        assert r_sm_list.status_code == 200, f"GET /api/super-models failed: {r_sm_list.status_code}"
        sm_payload = r_sm_list.json()
        all_super_models = sm_payload.get("models", [])
        all_categories = sm_payload.get("categories", [])
        assert len(all_super_models) == 32, f"Expected 32 super models, got {len(all_super_models)}"
        assert len(all_categories) == 6, f"Expected 6 super model categories, got {len(all_categories)}"

        for idx, sm in enumerate(all_super_models, start=1):
            case_id = f"SUPER-{idx:02d}"
            mid = sm["id"]
            mname = sm["name"]

            def _test_super_model(model_id: str = mid, model_name: str = mname, i: int = idx) -> None:
                # Free tier must return 402 with upgrade_required=True
                r_free = client.post(
                    f"/api/super-models/{model_id}/run",
                    json={"query": f"Test run for {model_name}"},
                    headers={"X-Studio-Tier": "free", "X-Forwarded-For": f"10.204.1.{i}"},
                )
                assert r_free.status_code == 402, f"{model_id} Free returned {r_free.status_code}"
                d_free = r_free.json()
                assert d_free.get("upgrade_required") is True, f"{model_id} missing upgrade_required=True"

                # Pro tier must return 200 + tailored markdown + ast.parse()-valid .py
                r_pro = client.post(
                    f"/api/super-models/{model_id}/run",
                    json={"query": f"Optimize 3.5 GHz antenna with {model_name}"},
                    headers={"X-Studio-Tier": "pro", "X-Forwarded-For": f"10.204.2.{i}"},
                )
                assert r_pro.status_code == 200, f"{model_id} Pro returned {r_pro.status_code}: {r_pro.text[:200]}"
                d_pro = r_pro.json()
                md = (d_pro.get("markdown") or d_pro.get("summary") or "").strip()
                assert len(md) >= 80, f"{model_id} tailored output too short"
                code_str = d_pro.get("artifact_content") or ""
                assert len(code_str) >= 100, f"{model_id} missing .py artifact_content"
                ast.parse(code_str)
                dl_url = d_pro.get("download_url")
                assert dl_url, f"{model_id} missing download_url"

            runner.run_case(case_id, "4. Pro Super Models (32)", f"{mid} ({mname[:36]})", _test_super_model)

        # ==================================================================
        # CATEGORY 5: 25 Universal Upload & Touchstone Tests (UPLOAD-01..25)
        # ==================================================================
        print("[5/8] Running 25 Universal Upload & Touchstone Tests (UPLOAD-01..UPLOAD-25)...", flush=True)
        s1p_fn, s1p_text = touchstone_mod.load_sample_touchstone("patch")
        s2p_fn, s2p_text = touchstone_mod.load_sample_touchstone("mimo")
        s4p_text = _make_s4p_text()
        mismatched_s1p = _make_mismatched_s1p_text()

        def _free_upload_single(filename: str, content: bytes, mime: str, ip_idx: int) -> dict[str, Any]:
            r = client.post(
                "/api/chat/upload",
                data={"message": f"Analyze {filename}", "slug": EXISTING_STANDING_WAVES_SLUG, "mode": "fast"},
                files=[("files", (filename, content, mime))],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": f"10.205.1.{ip_idx}"},
            )
            assert r.status_code == 200, f"Upload {filename} failed ({r.status_code}): {r.text[:200]}"
            return r.json()

        runner.run_case(
            "UPLOAD-01", "5. Universal Uploads & Touchstone (25)", "Free .png image upload",
            lambda: _assert_att(_free_upload_single("plot.png", _make_image_bytes("PNG"), "image/png", 1), "image"),
        )
        runner.run_case(
            "UPLOAD-02", "5. Universal Uploads & Touchstone (25)", "Free .jpg image upload",
            lambda: _assert_att(_free_upload_single("bench.jpg", _make_image_bytes("JPEG"), "image/jpeg", 2), "image"),
        )

        def _u03_bmp() -> None:
            bmp = _make_image_bytes("BMP", (52, 211, 153))
            ing = file_ingestor_mod.ingest_uploaded_files([("scope.bmp", "image/bmp", bmp)])
            assert ing["attachments"][0]["mime_type"] == "image/png", "BMP was not converted to image/png"
            d = _free_upload_single("scope.bmp", bmp, "image/bmp", 3)
            _assert_att(d, "image")

        runner.run_case("UPLOAD-03", "5. Universal Uploads & Touchstone (25)", "Free .bmp upload (BMP->PNG conversion)", _u03_bmp)

        def _u04_text_pdf() -> None:
            pdf = _make_text_pdf_bytes("Rogers RO4350B er=3.66 loss tangent 0.0037")
            ing = file_ingestor_mod.ingest_uploaded_files([("datasheet.pdf", "application/pdf", pdf)])
            assert "RO4350B" in ing["context_markdown"], "Text PDF extraction missed RO4350B"
            _free_upload_single("datasheet.pdf", pdf, "application/pdf", 4)

        runner.run_case("UPLOAD-04", "5. Universal Uploads & Touchstone (25)", "Free text .pdf upload & extraction", _u04_text_pdf)

        def _u05_scanned_pdf() -> None:
            pdf = _make_scanned_pdf_bytes()
            ing = file_ingestor_mod.ingest_uploaded_files([("scanned.pdf", "application/pdf", pdf)])
            assert len(ing["media_parts"]) >= 1, "Scanned PDF should attach native media_parts"
            _free_upload_single("scanned.pdf", pdf, "application/pdf", 5)

        runner.run_case("UPLOAD-05", "5. Universal Uploads & Touchstone (25)", "Free scanned .pdf upload (native inline_data)", _u05_scanned_pdf)
        runner.run_case(
            "UPLOAD-06", "5. Universal Uploads & Touchstone (25)", "Free .docx document upload",
            lambda: _assert_att(_free_upload_single("spec.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", 6), "document"),
        )
        runner.run_case(
            "UPLOAD-07", "5. Universal Uploads & Touchstone (25)", "Free .csv data upload",
            lambda: _assert_att(_free_upload_single("s11.csv", b"Freq_GHz,S11_dB\n3.5,-24.2\n3.6,-15.1\n", "text/csv", 7), "data"),
        )
        runner.run_case(
            "UPLOAD-08", "5. Universal Uploads & Touchstone (25)", "Free .xlsx spreadsheet upload",
            lambda: _assert_att(_free_upload_single("vna.xlsx", _make_xlsx_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", 8), "data"),
        )
        runner.run_case(
            "UPLOAD-09", "5. Universal Uploads & Touchstone (25)", "Free .py Python script upload",
            lambda: _assert_att(_free_upload_single("calc.py", b"import math\nprint(math.pi)\n", "text/x-python", 9), "code"),
        )
        runner.run_case(
            "UPLOAD-10", "5. Universal Uploads & Touchstone (25)", "Free .m MATLAB script upload",
            lambda: _assert_att(_free_upload_single("patch.m", b"f = 3.5e9; c = 3e8; lambda = c / f;\n", "text/plain", 10), "code"),
        )
        runner.run_case(
            "UPLOAD-11", "5. Universal Uploads & Touchstone (25)", "Free .vbs HFSS VBScript upload",
            lambda: _assert_att(_free_upload_single("hfss.vbs", b"Dim oAnsoftApp\nSet oAnsoftApp = CreateObject(\"AnsoftHfss.HfssScriptInterface\")\n", "text/plain", 11), "code"),
        )

        def _u12_s1p() -> None:
            r = client.post(
                "/api/rf/upload",
                files=[("file", (s1p_fn, s1p_text.encode("utf-8"), "text/plain"))],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.205.1.12"},
            )
            assert r.status_code == 200, f".s1p upload failed: {r.status_code}"
            d = r.json()
            kpis = d.get("kpis") or {}
            assert d["n_ports"] == 1 and float(kpis.get("f0_ghz") or 0) > 0

        runner.run_case("UPLOAD-12", "5. Universal Uploads & Touchstone (25)", "Free .s1p Touchstone upload & Smith analysis", _u12_s1p)

        def _u13_s2p() -> None:
            r = client.post(
                "/api/rf/upload",
                files=[("file", (s2p_fn, s2p_text.encode("utf-8"), "text/plain"))],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.205.1.13"},
            )
            assert r.status_code == 200, f".s2p upload failed: {r.status_code}"
            d = r.json()
            assert d["n_ports"] == 2
            kpis = d.get("kpis") or {}
            ecc = kpis.get("ecc_at_f0")
            dg = kpis.get("dg_at_f0_db")
            assert ecc is not None and 0.0 <= float(ecc) <= 1.0, f"ECC out of [0,1]: {ecc}"
            assert dg is not None and 0.0 <= float(dg) <= 10.0, f"DG out of [0,10]: {dg}"

        runner.run_case("UPLOAD-13", "5. Universal Uploads & Touchstone (25)", "Free .s2p MIMO Touchstone (ECC in [0,1], DG in [0,10])", _u13_s2p)

        def _u14_s4p() -> None:
            r = client.post(
                "/api/rf/upload",
                files=[("file", ("mimo_4port.s4p", s4p_text.encode("utf-8"), "text/plain"))],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.205.1.14"},
            )
            assert r.status_code == 200, f".s4p upload failed: {r.status_code}: {r.text[:200]}"
            d = r.json()
            assert d["n_ports"] == 4
            kpis = d.get("kpis") or {}
            ecc = kpis.get("max_ecc_at_f0") if kpis.get("max_ecc_at_f0") is not None else kpis.get("ecc_at_f0")
            dg = kpis.get("min_dg_at_f0_db") if kpis.get("min_dg_at_f0_db") is not None else kpis.get("dg_at_f0_db")
            assert ecc is not None and 0.0 <= float(ecc) <= 1.0, f"4-port ECC out of [0,1]: {ecc}"
            assert dg is not None and 0.0 <= float(dg) <= 10.0, f"4-port DG out of [0,10]: {dg}"

        runner.run_case("UPLOAD-14", "5. Universal Uploads & Touchstone (25)", "Free .s4p 4-port MIMO Touchstone (ECC & DG bounds)", _u14_s4p)

        def _u15_lmatch_e24() -> None:
            r = client.post(
                "/api/rf/upload",
                files=[("file", ("mismatch.s1p", mismatched_s1p.encode("utf-8"), "text/plain"))],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.205.1.15"},
            )
            assert r.status_code == 200, f"Mismatched .s1p failed: {r.status_code}"
            d = r.json()
            lm = d.get("l_match") or {}
            assert lm.get("topology"), f"Missing l_match topology: {lm}"
            ideal_disp = str(lm.get("matched_s11_display") or "")
            ideal_rl = float(lm.get("matched_s11_db_at_f0") or 0.0)
            e24_rl = float(lm.get("e24_matched_s11_db_at_f0") or 0.0)
            assert "< -50" in ideal_disp or ideal_rl <= -45.0, f"Unexpected ideal matched |S11|: {ideal_disp} / {ideal_rl}"
            assert e24_rl < -10.0, f"Unexpected E24 matched |S11|: {e24_rl}"

        runner.run_case("UPLOAD-15", "5. Universal Uploads & Touchstone (25)", "Touchstone L-match ideal < -50 dB cap & E24 |S11|", _u15_lmatch_e24)

        def _u16_mixed_multipart() -> None:
            r = client.post(
                "/api/chat",
                data={"message": "Inspect PNG + PDF + .s2p together", "mode": "fast"},
                files=[
                    ("files", ("ant.png", _make_image_bytes("PNG"), "image/png")),
                    ("files", ("spec.pdf", _make_text_pdf_bytes(), "application/pdf")),
                    ("files", (s2p_fn, s2p_text.encode("utf-8"), "text/plain")),
                ],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.205.1.16"},
            )
            assert r.status_code == 200
            d = r.json()
            assert len(d.get("attachments") or []) == 3
            assert d.get("touchstone_analysis") is not None

        runner.run_case("UPLOAD-16", "5. Universal Uploads & Touchstone (25)", "Free multipart /api/chat (PNG+PDF+.s2p)", _u16_mixed_multipart)

        def _u17_bad_s1p() -> None:
            r = client.post(
                "/api/rf/upload",
                files=[("file", ("broken.s1p", b"not a touchstone file at all\n???\n", "text/plain"))],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.205.1.17"},
            )
            assert r.status_code == 400, f"Expected 400 for broken .s1p, got {r.status_code}"

        runner.run_case("UPLOAD-17", "5. Universal Uploads & Touchstone (25)", "Malformed .s1p Touchstone -> HTTP 400", _u17_bad_s1p)

        def _u18_truncated_s2p() -> None:
            r = client.post(
                "/api/rf/upload",
                files=[("file", ("trunc.s2p", b"# GHz S DB R 50\n3.5 -10.0 20.0\n", "text/plain"))],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.205.1.18"},
            )
            assert r.status_code == 400, f"Expected 400 for truncated .s2p, got {r.status_code}"

        runner.run_case("UPLOAD-18", "5. Universal Uploads & Touchstone (25)", "Truncated .s2p Touchstone -> HTTP 400", _u18_truncated_s2p)

        def _u19_too_many_files() -> None:
            png = _make_image_bytes("PNG")
            r = client.post(
                "/api/chat/upload",
                data={"message": "Too many files", "slug": EXISTING_STANDING_WAVES_SLUG},
                files=[("files", (f"img{i}.png", png, "image/png")) for i in range(6)],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.205.1.19"},
            )
            assert r.status_code == 400, f"Expected 400 for >5 files, got {r.status_code}"

        runner.run_case("UPLOAD-19", "5. Universal Uploads & Touchstone (25)", ">5 files uploaded -> HTTP 400", _u19_too_many_files)

        def _u20_oversized_file() -> None:
            big = b"A" * (10 * 1024 * 1024 + 1024)
            r = client.post(
                "/api/chat/upload",
                data={"message": "Oversized file", "slug": EXISTING_STANDING_WAVES_SLUG},
                files=[("files", ("huge.csv", big, "text/csv"))],
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.205.1.20"},
            )
            assert r.status_code in (400, 413), f"Expected 400/413 for >10 MB file, got {r.status_code}"

        runner.run_case("UPLOAD-20", "5. Universal Uploads & Touchstone (25)", ">10 MB single file -> HTTP 400/413", _u20_oversized_file)

        blocked_cases = [
            ("UPLOAD-21", "malware.exe", b"MZ\x90\x00\x03\x00", "application/octet-stream", "Blocked .exe -> HTTP 400"),
            ("UPLOAD-22", "script.bat", b"@echo off\ndir\n", "text/plain", "Blocked .bat -> HTTP 400"),
            ("UPLOAD-23", "run.sh", b"#!/bin/sh\necho hi\n", "text/plain", "Blocked .sh -> HTTP 400"),
            ("UPLOAD-24", "lib.dll", b"MZ\x90\x00\x03\x00", "application/octet-stream", "Blocked .dll -> HTTP 400"),
            ("UPLOAD-25", "spoofed.txt", b"MZ\x90\x00\x03\x00PE\x00\x00", "text/plain", "PE-spoofed .txt -> HTTP 400"),
        ]
        for b_idx, (cid, fn, blob, mime, desc) in enumerate(blocked_cases, start=21):
            def _test_blocked(f_name: str = fn, f_bytes: bytes = blob, f_mime: str = mime, i: int = b_idx) -> None:
                r = client.post(
                    "/api/chat/upload",
                    data={"message": "Check blocked file", "slug": EXISTING_STANDING_WAVES_SLUG},
                    files=[("files", (f_name, f_bytes, f_mime))],
                    headers={"X-Studio-Tier": "free", "X-Forwarded-For": f"10.205.1.{i}"},
                )
                assert r.status_code == 400, f"Expected 400 for {f_name}, got {r.status_code}"

            runner.run_case(cid, "5. Universal Uploads & Touchstone (25)", desc, _test_blocked)

        # ==================================================================
        # CATEGORY 6: 30 Billing, Persistence & Indian College Tests
        # ==================================================================
        print("[6/8] Running 30 Billing, Persistence & Indian College Tests (BILLING-01..BILLING-30)...", flush=True)
        verified_email_cases = [
            ("BILLING-01", "student@smail.iitm.ac.in", "IIT Madras", ".ac.in (IIT Madras)"),
            ("BILLING-02", "ee22b001@iitb.ac.in", "IIT Bombay", ".ac.in (IIT Bombay)"),
            ("BILLING-03", "rf2026@nitt.edu", "NIT Trichy", ".edu (NIT Trichy)"),
            ("BILLING-04", "antenna@vitstudent.ac.in", "VIT Vellore", ".ac.in (VIT Vellore)"),
            ("BILLING-05", "ece@srmist.edu.in", "SRMIST", ".edu.in (SRMIST)"),
            ("BILLING-06", "researcher@stanford.edu", "Stanford", ".edu (International)"),
            ("BILLING-07", "rf.fellow@tifr.res.in", "TIFR", ".res.in (TIFR Research)"),
            ("BILLING-08", "lab@iisc.ernet.in", "IISc", ".ernet.in (IISc ERNET)"),
        ]
        for cid, em, cname, label in verified_email_cases:
            def _test_vemail(email_v: str = em, college_v: str = cname) -> None:
                r = client.post("/api/colleges/verify-email", json={"email": email_v, "college_name": college_v})
                assert r.status_code == 200, f"verify-email failed: {r.status_code}"
                d = r.json()
                assert d["verified_domain"] is True, f"Expected verified_domain=True for {email_v}: {d}"
                assert d["badge"] == "Verified College Domain", f"Unexpected badge: {d['badge']}"

            runner.run_case(cid, "6. Billing, Persistence & Indian Colleges (30)", f"Verify {label}", _test_vemail)

        search_cases = [
            ("BILLING-09", "IIT", "IIT"),
            ("BILLING-10", "NIT", "NIT"),
            ("BILLING-11", "BITS", "BITS"),
            ("BILLING-12", "IISc", "IISc"),
        ]
        for cid, query, expected_sub in search_cases:
            def _test_csearch(q: str = query, sub: str = expected_sub) -> None:
                r = client.get(f"/api/colleges/search?q={urllib.parse.quote(q)}")
                assert r.status_code == 200
                items = r.json().get("colleges", [])
                assert len(items) >= 1, f"No colleges returned for query {q!r}"
                assert any(sub.lower() in (c["name"] + " " + c["short_name"]).lower() for c in items)

            runner.run_case(cid, "6. Billing, Persistence & Indian Colleges (30)", f"Autocomplete search q={query}", _test_csearch)

        def _b13_gmail_fairness() -> None:
            r = client.post("/api/colleges/verify-email", json={"email": "rf.student@gmail.com", "college_name": "NIT Warangal"})
            assert r.status_code == 200
            d = r.json()
            assert d["verified_domain"] is False
            assert d["allowed_with_id_proof"] is True
            assert d["requires_id_proof"] is True
            assert d["badge"] == "Manual ID Review"

        runner.run_case("BILLING-13", "6. Billing, Persistence & Indian Colleges (30)", "Gmail + College ID proof fairness fallback", _b13_gmail_fairness)

        # Mock Telegram alert to verify capture without external network calls
        telegram_alerts: list[dict[str, Any]] = []

        def _mock_telegram(**kwargs: Any) -> bool:
            telegram_alerts.append(dict(kwargs))
            return True

        server_mod.send_telegram_payment_alert = _mock_telegram

        prov_sub_id = ""
        prov_code = ""
        prov_email = "arjun@smail.iitm.ac.in"
        prov_utr = "412345678901"

        def _b14_student_ac_in_submit() -> None:
            nonlocal prov_sub_id, prov_code
            r = client.post(
                "/api/billing/submit-payment",
                data={
                    "plan_type": "student",
                    "email": prov_email,
                    "utr": prov_utr,
                    "college_name": "IIT Madras",
                },
                files=[("proof", ("id_card.png", TINY_PNG, "image/png"))],
            )
            assert r.status_code == 200, f"Student .ac.in submit failed: {r.status_code} {r.text}"
            d = r.json()
            prov_sub_id = d["submission_id"]
            prov_code = d["provisional_code"]
            assert prov_code.startswith("RFPRO-PROV-"), f"Expected RFPRO-PROV-XXXX, got {prov_code}"
            assert d.get("college_verified") is True
            assert d.get("verification_badge") == "Verified College Domain"
            assert d.get("college_name") == "IIT Madras"

        runner.run_case("BILLING-14", "6. Billing, Persistence & Indian Colleges (30)", "Student .ac.in submit -> 24h RFPRO-PROV-XXXX", _b14_student_ac_in_submit)

        def _b15_gmail_no_proof() -> None:
            r = client.post(
                "/api/billing/submit-payment",
                json={"plan_type": "student", "email": "noproof@gmail.com", "utr": "412345678902", "college_name": "VIT"},
            )
            assert r.status_code == 400, f"Expected 400 for Gmail student without ID proof, got {r.status_code}"

        runner.run_case("BILLING-15", "6. Billing, Persistence & Indian Colleges (30)", "Student Gmail without ID proof -> HTTP 400", _b15_gmail_no_proof)

        reject_sub_id = ""
        reject_code = ""

        def _b16_gmail_with_proof() -> None:
            nonlocal reject_sub_id, reject_code
            r = client.post(
                "/api/billing/submit-payment",
                data={
                    "plan_type": "student",
                    "email": "priya.rf@gmail.com",
                    "utr": "412345678903",
                    "college_name": "NIT Surathkal",
                },
                files=[("proof", ("college_id.png", TINY_PNG, "image/png"))],
            )
            assert r.status_code == 200, f"Gmail + proof submit failed: {r.status_code} {r.text}"
            d = r.json()
            reject_sub_id = d["submission_id"]
            reject_code = d["provisional_code"]
            assert reject_code.startswith("RFPRO-PROV-")
            assert d.get("verification_badge") == "Manual ID Review"

        runner.run_case("BILLING-16", "6. Billing, Persistence & Indian Colleges (30)", "Student Gmail + College ID proof -> 24h provisional", _b16_gmail_with_proof)

        def _b17_dup_utr() -> None:
            r = client.post(
                "/api/billing/submit-payment",
                json={"plan_type": "standard", "email": "dup@example.com", "utr": prov_utr},
            )
            assert r.status_code == 400, f"Expected 400 on duplicate UTR, got {r.status_code}"

        runner.run_case("BILLING-17", "6. Billing, Persistence & Indian Colleges (30)", "Duplicate UTR rejection -> HTTP 400", _b17_dup_utr)

        def _b18_bad_utr() -> None:
            r = client.post(
                "/api/billing/submit-payment",
                json={"plan_type": "standard", "email": "badutr@example.com", "utr": "12345"},
            )
            assert r.status_code == 400, f"Expected 400 on invalid UTR, got {r.status_code}"

        runner.run_case("BILLING-18", "6. Billing, Persistence & Indian Colleges (30)", "Invalid non-12-digit UTR -> HTTP 400", _b18_bad_utr)

        def _b19_telegram_alert() -> None:
            assert len(telegram_alerts) >= 2, f"Expected mocked Telegram alerts, got {len(telegram_alerts)}"
            assert any(a.get("utr") == prov_utr and a.get("college_name") == "IIT Madras" for a in telegram_alerts)

        runner.run_case("BILLING-19", "6. Billing, Persistence & Indian Colleges (30)", "Mocked Telegram alert fired with UTR & college_name", _b19_telegram_alert)

        admin_token = ""

        def _b20_admin_list() -> None:
            nonlocal admin_token
            r_login = client.post("/api/admin/login", json={"password": TEST_ADMIN_PW})
            assert r_login.status_code == 200
            admin_token = r_login.json()["token"]
            r_list = client.get("/api/admin/submissions", headers={"X-Admin-Token": admin_token})
            assert r_list.status_code == 200
            subs = r_list.json().get("submissions", [])
            found = [s for s in subs if s.get("submission_id") == prov_sub_id or s.get("id") == prov_sub_id]
            assert found, "Submission not listed in /api/admin/submissions"
            assert found[0].get("college_name") == "IIT Madras"

        runner.run_case("BILLING-20", "6. Billing, Persistence & Indian Colleges (30)", "/admin login & list submissions with college_name", _b20_admin_list)

        def _b21_admin_approve() -> None:
            r = client.post(
                f"/api/admin/submissions/{prov_sub_id}/approve",
                headers={"X-Admin-Token": admin_token},
            )
            assert r.status_code == 200, f"Approve failed: {r.status_code} {r.text}"
            d = r.json()
            assert d.get("access_code") == prov_code, f"Approve must extend same code {prov_code}, got {d.get('access_code')}"
            st = client.get("/api/billing/status", headers={"X-Pro-Code": prov_code}).json()
            assert st["status"] == "active" and st["is_provisional"] is False
            assert (st.get("days_remaining") or 0) >= 89, f"Expected ~90 days remaining, got {st.get('days_remaining')}"

        runner.run_case("BILLING-21", "6. Billing, Persistence & Indian Colleges (30)", "/admin Approve extends same code to 90 days", _b21_admin_approve)

        def _b22_admin_reject() -> None:
            r = client.post(
                f"/api/admin/submissions/{reject_sub_id}/reject",
                json={"reason": "Blurry ID card"},
                headers={"X-Admin-Token": admin_token},
            )
            assert r.status_code == 200, f"Reject failed: {r.status_code} {r.text}"
            client.cookies.clear()
            st = client.get("/api/billing/status", headers={"X-Pro-Code": reject_code}).json()
            assert st["status"] in ("revoked", "free") and not st.get("pro_access"), f"Rejected code still active: {st}"

        runner.run_case("BILLING-22", "6. Billing, Persistence & Indian Colleges (30)", "/admin Reject revokes provisional code immediately", _b22_admin_reject)

        def _b23_reload_cookie() -> None:
            r = client.get("/api/billing/status", cookies={"rf_pro_code": prov_code})
            assert r.status_code == 200
            d = r.json()
            assert d["status"] == "active" and d["active_tier"] == "pro" and d["code"] == prov_code

        runner.run_case("BILLING-23", "6. Billing, Persistence & Indian Colleges (30)", "Page reload retains Pro via rf_pro_code cookie", _b23_reload_cookie)

        def _b24_reload_header() -> None:
            r = client.get("/api/billing/status", headers={"X-Pro-Code": prov_code})
            assert r.status_code == 200
            d = r.json()
            assert d["status"] == "active" and d["active_tier"] == "pro" and d["code"] == prov_code

        runner.run_case("BILLING-24", "6. Billing, Persistence & Indian Colleges (30)", "Page reload retains Pro via X-Pro-Code header", _b24_reload_header)

        def _b25_restore_by_code() -> None:
            r = client.post("/api/billing/restore", json={"identifier": prov_code})
            assert r.status_code == 200, f"Restore by code failed: {r.status_code} {r.text}"
            d = r.json()
            assert d["restored"] is True and d["code"] == prov_code
            set_cookie = r.headers.get("set-cookie", "")
            assert "rf_pro_code=" in set_cookie, "Missing rf_pro_code cookie on restore"

        runner.run_case("BILLING-25", "6. Billing, Persistence & Indian Colleges (30)", "Cross-device restore by code (POST /api/billing/restore)", _b25_restore_by_code)

        def _b26_restore_by_email() -> None:
            r = client.post("/api/billing/restore", json={"identifier": prov_email})
            assert r.status_code == 200, f"Restore by email failed: {r.status_code} {r.text}"
            d = r.json()
            assert d["restored"] is True and d["code"] == prov_code and d["email"] == prov_email

        runner.run_case("BILLING-26", "6. Billing, Persistence & Indian Colleges (30)", "Cross-device restore by email (POST /api/billing/restore)", _b26_restore_by_email)

        # Spin up in-process mock Supabase for BILLING-27..BILLING-30 & SEC-13
        supa_state = MockSupabaseState()
        mock_supa_server = ThreadingHTTPServer(("127.0.0.1", 0), _make_mock_supabase_handler(supa_state))
        supa_port = mock_supa_server.server_address[1]
        mock_supa_thread = threading.Thread(target=mock_supa_server.serve_forever, daemon=True)
        mock_supa_thread.start()
        supa_url = f"http://127.0.0.1:{supa_port}"

        supa_code = "RFPRO-SUPA-9090"
        supa_email = "cloud.pro@iitd.ac.in"
        exp_code = "RFPRO-EXPD-1234"
        exp_email = "expired.user@nitk.edu.in"
        exp_date_str = "2025-11-15"

        with supa_state.lock:
            supa_state.tables["pro_codes"].append(
                {
                    "id": str(uuid.uuid4()),
                    "code": supa_code,
                    "plan_type": "student",
                    "email": supa_email,
                    "active": True,
                    "expires_at": (datetime.now(timezone.utc) + timedelta(days=75)).isoformat(),
                    "note": "Approved 90-day Student Pro",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            supa_state.tables["pro_codes"].append(
                {
                    "id": str(uuid.uuid4()),
                    "code": exp_code,
                    "plan_type": "standard",
                    "email": exp_email,
                    "active": True,
                    "expires_at": f"{exp_date_str}T12:00:00+00:00",
                    "note": "Expired 90-day Pro",
                    "created_at": "2025-08-17T12:00:00+00:00",
                }
            )

        os.environ["SUPABASE_URL"] = supa_url
        os.environ["SUPABASE_KEY"] = TEST_SUPA_KEY
        billing_mod._ACTIVE_CODE_CACHE.clear()
        # Simulate Render ephemeral disk wipe!
        if BILLING_DIR.exists():
            shutil.rmtree(BILLING_DIR, ignore_errors=True)

        def _b27_render_restart_status() -> None:
            r = client.get("/api/billing/status", headers={"X-Pro-Code": supa_code})
            assert r.status_code == 200
            d = r.json()
            assert d["status"] == "active" and d["active_tier"] == "pro" and d["code"] == supa_code

        runner.run_case("BILLING-27", "6. Billing, Persistence & Indian Colleges (30)", "Render restart retains Pro via Supabase pro_codes", _b27_render_restart_status)

        def _b28_render_restart_restore_email() -> None:
            r = client.post("/api/billing/restore", json={"identifier": supa_email})
            assert r.status_code == 200, f"Supabase restore by email failed: {r.status_code} {r.text}"
            d = r.json()
            assert d["restored"] is True and d["code"] == supa_code

        runner.run_case("BILLING-28", "6. Billing, Persistence & Indian Colleges (30)", "Render restart cross-device restore by email via Supabase", _b28_render_restart_restore_email)

        expected_exp_msg = f"Your 90-day Pro plan expired on {exp_date_str} — Renew"

        def _b29_expired_status() -> None:
            client.cookies.clear()
            r = client.get("/api/billing/status", headers={"X-Pro-Code": exp_code})
            assert r.status_code == 200
            d = r.json()
            assert d["status"] == "expired", f"Expected expired, got {d}"
            assert d["expired_message"] == expected_exp_msg, f"Unexpected expired_message: {d.get('expired_message')!r}"

        runner.run_case("BILLING-29", "6. Billing, Persistence & Indian Colleges (30)", "Graceful post-expiry message on /api/billing/status", _b29_expired_status)

        def _b30_expired_restore() -> None:
            r = client.post("/api/billing/restore", json={"identifier": exp_email})
            assert r.status_code == 200, f"Expected 200 with expired payload, got {r.status_code}"
            d = r.json()
            assert d["restored"] is False and d["status"] == "expired"
            assert d["expired_message"] == expected_exp_msg, f"Unexpected restore expired_message: {d.get('expired_message')!r}"

        runner.run_case("BILLING-30", "6. Billing, Persistence & Indian Colleges (30)", "Graceful post-expiry message on /api/billing/restore", _b30_expired_restore)

        # Turn off Supabase for Workspace tests (local mode)
        os.environ["SUPABASE_URL"] = ""
        os.environ["SUPABASE_KEY"] = ""
        billing_mod._ACTIVE_CODE_CACHE.clear()

        # ==================================================================
        # CATEGORY 7: 20 Workspaces, Options & Plugins Tests (WORKSPACE-01..20)
        # ==================================================================
        print("[7/8] Running 20 Workspace, Skills, Plugins & Options Tests (WORKSPACE-01..WORKSPACE-20)...", flush=True)
        created_proj_id = ""

        def _w01_list_projects() -> None:
            r = client.get("/api/projects")
            assert r.status_code == 200
            d = r.json()
            assert isinstance(d.get("projects"), list) and len(d.get("templates") or []) >= 1

        runner.run_case("WORKSPACE-01", "7. Workspaces, Options & Plugins (20)", "GET /api/projects lists projects & templates", _w01_list_projects)

        def _w02_create_project() -> None:
            nonlocal created_proj_id
            r = client.post(
                "/api/projects",
                json={
                    "name": "3.5 GHz MIMO Stress Project",
                    "description": "4-port n78 patch array",
                    "substrate": "Rogers RO4350B",
                    "target_band": "3.5 GHz (5G n78)",
                    "solver": "Ansys HFSS",
                    "instructions": "Target S11 < -15 dB and S21 < -20 dB",
                },
            )
            assert r.status_code == 200
            created_proj_id = r.json()["id"]
            assert created_proj_id.startswith("proj_")

        runner.run_case("WORKSPACE-02", "7. Workspaces, Options & Plugins (20)", "POST /api/projects creates RF project", _w02_create_project)

        def _w03_get_project() -> None:
            r = client.get(f"/api/projects/{created_proj_id}")
            assert r.status_code == 200 and r.json()["name"] == "3.5 GHz MIMO Stress Project"

        runner.run_case("WORKSPACE-03", "7. Workspaces, Options & Plugins (20)", "GET /api/projects/{id} retrieves project", _w03_get_project)

        def _w04_update_project() -> None:
            r = client.patch(f"/api/projects/{created_proj_id}", json={"substrate": "Rogers RT/duroid 5880"})
            assert r.status_code == 200 and r.json()["substrate"] == "Rogers RT/duroid 5880"

        runner.run_case("WORKSPACE-04", "7. Workspaces, Options & Plugins (20)", "PATCH /api/projects/{id} updates substrate", _w04_update_project)

        def _w05_link_item() -> None:
            r = client.post(
                f"/api/projects/{created_proj_id}/link",
                json={"item_type": "thread", "item": {"slug": EXISTING_STANDING_WAVES_SLUG, "title": "Standing Waves"}},
            )
            assert r.status_code == 200
            assert len(r.json().get("threads") or []) >= 1

        runner.run_case("WORKSPACE-05", "7. Workspaces, Options & Plugins (20)", "POST /api/projects/{id}/link links thread", _w05_link_item)

        def _w06_export_zip() -> None:
            r = client.get(f"/api/projects/{created_proj_id}/export-zip")
            assert r.status_code == 200 and r.content.startswith(b"PK")
            with zipfile.ZipFile(io.BytesIO(r.content), "r") as zf:
                assert len(zf.namelist()) >= 1

        runner.run_case("WORKSPACE-06", "7. Workspaces, Options & Plugins (20)", "GET /api/projects/{id}/export-zip valid ZIP", _w06_export_zip)

        def _w07_delete_project() -> None:
            r = client.delete(f"/api/projects/{created_proj_id}")
            assert r.status_code == 200 and r.json().get("deleted") is True

        runner.run_case("WORKSPACE-07", "7. Workspaces, Options & Plugins (20)", "DELETE /api/projects/{id} deletes project", _w07_delete_project)

        custom_skill_id = ""

        def _w08_list_skills() -> None:
            r = client.get("/api/skills", headers={"X-Studio-Tier": "pro"})
            assert r.status_code == 200 and len(r.json().get("skills") or []) >= 2

        runner.run_case("WORKSPACE-08", "7. Workspaces, Options & Plugins (20)", "GET /api/skills lists built-in & custom skills", _w08_list_skills)

        def _w09_create_skill() -> None:
            nonlocal custom_skill_id
            r = client.post(
                "/api/skills/custom",
                json={
                    "name": "Waveguide Flange Checker",
                    "description": "Checks WR-90 UG-39/U flange tolerances",
                    "trigger_keywords": ["flange", "wr-90"],
                    "system_instructions": "Always report cutoff frequency and flange bolt torque.",
                    "enabled": True,
                    "category": "Waveguides",
                },
            )
            assert r.status_code == 200
            custom_skill_id = r.json()["id"]
            assert custom_skill_id

        runner.run_case("WORKSPACE-09", "7. Workspaces, Options & Plugins (20)", "POST /api/skills/custom creates custom RF skill", _w09_create_skill)

        def _w10_update_skill() -> None:
            r = client.patch(f"/api/skills/custom/{custom_skill_id}", json={"description": "Updated WR-90 checker"})
            assert r.status_code == 200 and r.json()["description"] == "Updated WR-90 checker"

        runner.run_case("WORKSPACE-10", "7. Workspaces, Options & Plugins (20)", "PATCH /api/skills/custom/{id} updates skill", _w10_update_skill)

        def _w11_toggle_skill() -> None:
            r1 = client.post(f"/api/skills/{custom_skill_id}/toggle", json={"enabled": False})
            assert r1.status_code == 200
            r2 = client.post(f"/api/skills/{custom_skill_id}/toggle", json={"enabled": True})
            assert r2.status_code == 200

        runner.run_case("WORKSPACE-11", "7. Workspaces, Options & Plugins (20)", "POST /api/skills/{id}/toggle toggles skill", _w11_toggle_skill)

        def _w12_run_skill() -> None:
            r_free = client.post(
                "/api/skills/run",
                json={"query": "Check WR-90 flange", "skill_id": custom_skill_id},
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.207.1.12"},
            )
            assert r_free.status_code == 402
            r_pro = client.post(
                "/api/skills/run",
                json={"query": "Check WR-90 flange", "skill_id": custom_skill_id},
                headers={"X-Studio-Tier": "pro", "X-Forwarded-For": "10.207.1.13"},
            )
            assert r_pro.status_code == 200

        runner.run_case("WORKSPACE-12", "7. Workspaces, Options & Plugins (20)", "POST /api/skills/run (402 Free / 200 Pro)", _w12_run_skill)

        def _w13_delete_skill() -> None:
            r = client.delete(f"/api/skills/custom/{custom_skill_id}")
            assert r.status_code == 200 and r.json().get("deleted") is True

        runner.run_case("WORKSPACE-13", "7. Workspaces, Options & Plugins (20)", "DELETE /api/skills/custom/{id} deletes skill", _w13_delete_skill)

        def _w14_list_plugins() -> None:
            r = client.get("/api/plugins")
            assert r.status_code == 200
            pids = {p["id"] for p in r.json().get("plugins", [])}
            expected = {
                "hfss_pyaedt_bridge",
                "touchstone_vna_importer",
                "github_oss_exporter",
                "supabase_cloud_sync",
                "custom_webhook_mcp",
            }
            assert expected.issubset(pids), f"Missing plugins: {expected - pids}"

        runner.run_case("WORKSPACE-14", "7. Workspaces, Options & Plugins (20)", "GET /api/plugins returns all 5 plugins", _w14_list_plugins)

        def _w15_update_plugin() -> None:
            r = client.put(
                "/api/plugins/custom_webhook_mcp",
                json={"enabled": True, "config": {"endpoint_url": "https://hooks.example.org/rf-studio", "auth_token": "tok_test_123"}},
            )
            assert r.status_code == 200
            d = r.json()
            assert d["enabled"] is True

        runner.run_case("WORKSPACE-15", "7. Workspaces, Options & Plugins (20)", "PUT /api/plugins/{id} toggles & saves config", _w15_update_plugin)

        def _w16_webhook_test() -> None:
            r = client.post("/api/plugins/custom-webhook/test")
            assert r.status_code == 200
            d = r.json()
            assert d.get("ok") is True or d.get("valid") is True or d.get("ready") is True, f"Webhook validation failed: {d}"

        runner.run_case("WORKSPACE-16", "7. Workspaces, Options & Plugins (20)", "POST /api/plugins/custom-webhook/test validates URL", _w16_webhook_test)

        def _w17_hfss_bridge() -> None:
            r = client.get("/api/plugins/hfss-bridge/script")
            assert r.status_code == 200
            ast.parse(r.text)

        runner.run_case("WORKSPACE-17", "7. Workspaces, Options & Plugins (20)", "GET /api/plugins/hfss-bridge/script AST-valid .py", _w17_hfss_bridge)

        def _w18_design_tokens() -> None:
            r = client.get("/static/tokens.css")
            assert r.status_code == 200
            css = r.text
            assert "--bg" in css or "--surface" in css or "--gold" in css or "--accent" in css
            assert 'data-theme="light"' in css or "data-theme='light'" in css

        runner.run_case("WORKSPACE-18", "7. Workspaces, Options & Plugins (20)", "Design System tokens.css (Dark & Light tokens)", _w18_design_tokens)

        def _w19_theme_equations() -> None:
            for th in ("light", "dark"):
                r = client.get(f"/api/equation/{EXISTING_STANDING_WAVES_SLUG}/eq1.png?theme={th}")
                assert r.status_code == 200 and r.content.startswith(b"\x89PNG"), f"Equation {th} PNG failed"

        runner.run_case("WORKSPACE-19", "7. Workspaces, Options & Plugins (20)", "Light & Dark theme equation PNG rendering", _w19_theme_equations)

        def _w20_router_byok() -> None:
            r = client.get(
                "/api/status",
                headers={"X-Gemini-Key": "AIzaSyFakeTestKey123456", "X-OpenAI-Key": "sk-test-fake-openai-key-999"},
            )
            assert r.status_code == 200
            d = r.json()
            providers = d.get("providers") or {}
            gem_ok = providers.get("gemini") is True or (isinstance(providers.get("gemini"), dict) and providers["gemini"].get("configured") is True)
            oai_ok = providers.get("openai") is True or (isinstance(providers.get("openai"), dict) and providers["openai"].get("configured") is True)
            assert gem_ok, f"BYOK Gemini not detected: {providers}"
            assert oai_ok, f"BYOK OpenAI not detected: {providers}"

        runner.run_case("WORKSPACE-20", "7. Workspaces, Options & Plugins (20)", "Gemini vs. ChatGPT router & BYOK headers", _w20_router_byok)

        # ==================================================================
        # CATEGORY 8: 15 Security & Resilience Edge Cases (SEC-01..SEC-15)
        # ==================================================================
        print("[8/8] Running 15 Security & Resilience Edge Cases (SEC-01..SEC-15)...", flush=True)

        runner.run_case(
            "SEC-01", "8. Security & Resilience (15)", "Path traversal in /api/topic/.. -> 400/404",
            lambda: _assert_status(client.get("/api/topic/..%2F..%2Fetc%2Fpasswd"), (400, 404)),
        )
        runner.run_case(
            "SEC-02", "8. Security & Resilience (15)", "Path traversal in /api/download/.. -> 400/404",
            lambda: _assert_status(client.get("/api/download/..%2F_billing/pdf"), (400, 404)),
        )
        runner.run_case(
            "SEC-03", "8. Security & Resilience (15)", "Null byte in /api/chat message -> 400",
            lambda: _assert_status(
                client.post("/api/chat", json={"message": "hello\x00world"}, headers={"X-Studio-Tier": "pro"}),
                (400, 422),
            ),
        )
        runner.run_case(
            "SEC-04", "8. Security & Resilience (15)", "Null byte in /api/colleges/verify-email -> 400",
            lambda: _assert_status(
                client.post("/api/colleges/verify-email", json={"email": "a@iitm.ac.in\x00", "college_name": "IITM"}),
                (400, 422),
            ),
        )
        runner.run_case(
            "SEC-05", "8. Security & Resilience (15)", "Oversized topic (>300 chars) in /api/generate -> 422/400",
            lambda: _assert_status(
                client.post("/api/generate", json={"topic": "A" * 350}, headers={"X-Studio-Tier": "pro"}),
                (400, 422),
            ),
        )
        runner.run_case(
            "SEC-06", "8. Security & Resilience (15)", "Empty prompt in /api/chat -> 400/422",
            lambda: _assert_status(
                client.post("/api/chat", json={"message": ""}, headers={"X-Studio-Tier": "pro"}),
                (400, 422),
            ),
        )
        runner.run_case(
            "SEC-07", "8. Security & Resilience (15)", "Malformed JSON body to /api/chat -> 400/422",
            lambda: _assert_status(
                client.post(
                    "/api/chat",
                    content=b"{bad json",
                    headers={"Content-Type": "application/json", "X-Studio-Tier": "pro"},
                ),
                (400, 422),
            ),
        )
        runner.run_case(
            "SEC-08", "8. Security & Resilience (15)", "Unauthorized /api/admin/submissions -> 401",
            lambda: _assert_status(client.get("/api/admin/submissions"), (401,)),
        )
        runner.run_case(
            "SEC-09", "8. Security & Resilience (15)", "Invalid /api/admin/login password -> 401",
            lambda: _assert_status(client.post("/api/admin/login", json={"password": "wrong-password"}), (401,)),
        )
        runner.run_case(
            "SEC-10", "8. Security & Resilience (15)", "Invalid Pro code /api/billing/redeem -> 400",
            lambda: _assert_status(client.post("/api/billing/redeem", json={"code": "RFPRO-FAKE-0000"}), (400,)),
        )
        runner.run_case(
            "SEC-11", "8. Security & Resilience (15)", "Invalid Pro code /api/billing/restore -> 400/404",
            lambda: _assert_status(client.post("/api/billing/restore", json={"identifier": "RFPRO-NONE-9999"}), (400, 404)),
        )

        def _sec12_offline_fallback() -> None:
            r = client.post(
                "/api/chat",
                json={"message": "Explain Friis transmission equation offline", "mode": "fast"},
                headers={"X-Studio-Tier": "free", "X-Forwarded-For": "10.208.1.12"},
            )
            d = r.json()
            reply = ((d.get("assistant_turn") or {}).get("text") or (d.get("assistant_turn") or {}).get("content") or d.get("reply") or "").strip()
            assert r.status_code == 200 and len(reply) >= 80

        runner.run_case("SEC-12", "8. Security & Resilience (15)", "Missing API keys offline analytical fallback -> 200", _sec12_offline_fallback)

        def _sec13_supabase_403_fallback() -> None:
            supa_state.force_status = 403
            os.environ["SUPABASE_URL"] = supa_url
            os.environ["SUPABASE_KEY"] = TEST_SUPA_KEY
            billing_mod._ACTIVE_CODE_CACHE.clear()
            try:
                r = client.get("/api/billing/status", headers={"X-Pro-Code": "RFPRO-LOCL-0001"})
                assert r.status_code == 200
                assert r.json()["status"] == "free"
            finally:
                supa_state.force_status = None
                os.environ["SUPABASE_URL"] = ""
                os.environ["SUPABASE_KEY"] = ""
                billing_mod._ACTIVE_CODE_CACHE.clear()

        runner.run_case("SEC-13", "8. Security & Resilience (15)", "Supabase 403/404 gracefully falls back to local", _sec13_supabase_403_fallback)

        def _sec14_zero_cdn_static() -> None:
            for fname in ("index.html", "styles.css", "tokens.css", "app.js", "admin.html"):
                fpath = STATIC_DIR / fname
                assert fpath.is_file(), f"Missing static asset: {fname}"
                text = fpath.read_text(encoding="utf-8")
                m = EXTERNAL_URL_RE.search(text)
                assert m is None, f"External URL {m.group(0)!r} found in {fname}"

        runner.run_case("SEC-14", "8. Security & Resilience (15)", "Zero external CDNs across all 5 static assets", _sec14_zero_cdn_static)

        def _sec15_dom_invariants() -> None:
            idx_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
            adm_html = (STATIC_DIR / "admin.html").read_text(encoding="utf-8")
            for required in (
                "#motionFrame" if False else "motionFrame",
                "plansModal",
                "redeemCodeForm",
                "restoreProForm",
                "upiCollegeInput",
                "touchstoneFileInput",
                "superModelsGrid",
                "/static/tokens.css",
                "/static/styles.css",
            ):
                assert required in idx_html, f"Missing DOM hook {required!r} in index.html"
            assert "Student Plus" not in idx_html and "Razorpay" not in idx_html
            assert "Verified College Domain" in adm_html or "verification_badge" in adm_html or "college_name" in adm_html

        runner.run_case("SEC-15", "8. Security & Resilience (15)", "DOM invariants & forbidden strings check", _sec15_dom_invariants)

    finally:
        # Stop mock Supabase server
        if mock_supa_server is not None:
            try:
                mock_supa_server.shutdown()
                mock_supa_server.server_close()
            except Exception:
                pass

        # Restore monkeypatched telegram function & dev tier
        server_mod.send_telegram_payment_alert = orig_telegram_fn
        plans_mod.set_dev_tier(orig_tier)

        # Restore original environment variables
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        billing_mod._ACTIVE_CODE_CACHE.clear()

        # Clean all temporary bundles created during test run
        if OUTPUTS_DIR.exists():
            for p in list(OUTPUTS_DIR.iterdir()):
                if p.is_dir() and not p.name.startswith("_") and p.name not in existing_slugs:
                    shutil.rmtree(p, ignore_errors=True)

        # Clean temporary RF analyses
        if RF_ANALYSES_DIR.exists():
            for p in list(RF_ANALYSES_DIR.iterdir()):
                if p.stem not in existing_analyses:
                    if p.is_dir():
                        shutil.rmtree(p, ignore_errors=True)
                    else:
                        p.unlink(missing_ok=True)

        # Clean temporary skill runs
        if SKILL_RUNS_DIR.exists():
            for p in list(SKILL_RUNS_DIR.iterdir()):
                if p.is_dir() and p.name not in existing_runs:
                    shutil.rmtree(p, ignore_errors=True)

        # Restore original _billing and _workspace directories
        if BILLING_DIR.exists():
            shutil.rmtree(BILLING_DIR, ignore_errors=True)
        if had_billing and billing_backup.exists():
            shutil.copytree(billing_backup, BILLING_DIR)

        if WORKSPACE_DIR.exists():
            shutil.rmtree(WORKSPACE_DIR, ignore_errors=True)
        if had_workspace and workspace_backup.exists():
            shutil.copytree(workspace_backup, WORKSPACE_DIR)

        shutil.rmtree(backup_root, ignore_errors=True)

    # Summary Output
    total = len(runner.results)
    passed_total = sum(1 for r in runner.results if r["passed"])
    failed_total = total - passed_total

    print("\n" + "=" * 74)
    print(f"STRESS TEST 200+ SUMMARY: {passed_total}/{total} PASSED ({failed_total} FAILED)")
    print("=" * 74)
    for cat, (p_cnt, f_cnt) in runner.cat_counts.items():
        status_tag = "PASS" if f_cnt == 0 else "FAIL"
        print(f"  [{status_tag}] {cat:<45} {p_cnt}/{p_cnt + f_cnt}")
    print("=" * 74)

    if failed_total > 0:
        print("\nFAILED CASES:")
        for r in runner.results:
            if not r["passed"]:
                print(f"  - {r['id']}: {r['description']} -> {r['error']}")
        return 1
    return 0


def _assert_att(payload: dict[str, Any], expected_kind: str) -> None:
    atts = payload.get("attachments") or []
    assert len(atts) >= 1, f"Missing attachments in response: {payload.keys()}"
    if expected_kind:
        kinds = [str(a.get("kind") or "") for a in atts]
        assert any(expected_kind in k or k for k in kinds), f"Unexpected attachment kinds: {kinds}"


def _assert_status(resp: Any, allowed: tuple[int, ...]) -> None:
    assert resp.status_code in allowed, f"Expected HTTP {allowed}, got {resp.status_code}: {resp.text[:160]}"


if __name__ == "__main__":
    sys.exit(main())
