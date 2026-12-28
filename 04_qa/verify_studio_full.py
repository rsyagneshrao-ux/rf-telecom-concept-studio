#!/usr/bin/env python3
"""Comprehensive End-to-End QA Verification Suite for RF & Telecom Concept Studio.

Boots ``start_dashboard.py --host 127.0.0.1 --port 8000`` cleanly as a subprocess,
executes strict assertions across all 7 studio pillars, cleans up all temporary QA
artifacts in ``finally:``, and exits 0 iff 100% of checks pass.

Usage:
    C:\\Users\\yagne\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe 04_qa\\verify_studio_full.py
"""

from __future__ import annotations

import argparse
import ast
import csv
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

QA_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = QA_DIR.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
RF_ANALYSES_DIR = OUTPUTS_DIR / "_rf_analyses"
SKILL_RUNS_DIR = OUTPUTS_DIR / "_skill_runs"
STATIC_DIR = PROJECT_ROOT / "05_web_app" / "static"
NODE_FALLBACK_EXE = Path(r"C:\Program Files\nodejs\node.exe")

TEMP_TOPIC = "Wilkinson Power Divider QA Test"
TEMP_SLUG_EXPECTED = "wilkinson_power_divider_qa_test"
STANDING_WAVES_SLUG = "standing_waves_reflection_coefficient_and_vswr_on_a_transmission_line"

FORBIDDEN_AUTO_ARTIFACTS = (
    "study_guide.pdf",
    "study_guide.docx",
    "motion_clip.mp4",
    "motion_clip.gif",
    "cue_cards.csv",
)

URL_PATTERN = re.compile(r"https?://", re.IGNORECASE)


def _configure_utf8_console() -> None:
    """Ensure UTF-8 console output on Windows for RF symbols (Ω, λ, Γ, ₹)."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _find_node_executable() -> str | None:
    node_path = shutil.which("node")
    if node_path:
        return node_path
    if NODE_FALLBACK_EXE.is_file():
        return str(NODE_FALLBACK_EXE)
    return None


@dataclass
class CheckResult:
    section: str
    name: str
    passed: bool
    detail: str


class QARunner:
    """Collects structured [PASS]/[FAIL] check results and tracks temp QA artifacts."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.results: list[CheckResult] = []
        self.created_slugs: set[str] = set()
        self.created_analysis_ids: set[str] = set()
        self.created_skill_run_ids: set[str] = set()

    def record(self, section: str, name: str, passed: bool, detail: str) -> None:
        self.results.append(CheckResult(section=section, name=name, passed=bool(passed), detail=detail))
        tag = "[PASS]" if passed else "[FAIL]"
        print(f"{tag} [{section}] {name}: {detail}", flush=True)

    def run_check(self, section: str, name: str, fn: Any) -> Any:
        try:
            detail_or_tuple = fn()
            if isinstance(detail_or_tuple, tuple) and len(detail_or_tuple) == 2 and isinstance(detail_or_tuple[0], str):
                detail, payload = detail_or_tuple
            else:
                detail, payload = str(detail_or_tuple), detail_or_tuple
            self.record(section, name, True, detail)
            return payload
        except Exception as exc:
            self.record(section, name, False, f"{type(exc).__name__}: {exc}")
            return None

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 90.0,
    ) -> tuple[int, dict[str, str], bytes]:
        url = f"{self.base_url}{path}" if path.startswith("/") else f"{self.base_url}/{path}"
        hdrs = dict(headers or {})
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = int(resp.getcode())
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                body = resp.read()
                return status, resp_headers, body
        except urllib.error.HTTPError as err:
            status = int(err.code)
            resp_headers = {k.lower(): v for k, v in err.headers.items()} if err.headers else {}
            body = err.read() if err.fp is not None else b""
            return status, resp_headers, body

    def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 90.0,
    ) -> tuple[int, dict[str, str], Any]:
        status, resp_headers, body = self.request(
            method,
            path,
            json_body=json_body,
            headers=headers,
            timeout=timeout,
        )
        try:
            parsed = json.loads(body.decode("utf-8"))
        except Exception:
            parsed = body.decode("utf-8", errors="replace")
        return status, resp_headers, parsed


def _wait_for_server(
    base_url: str,
    proc: subprocess.Popen[Any],
    log_path: Path,
    timeout_sec: float = 25.0,
) -> None:
    deadline = time.monotonic() + timeout_sec
    last_err = ""
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
            raise RuntimeError(
                f"Dashboard subprocess exited prematurely (code={proc.returncode}).\n"
                f"SERVER LOG:\n{log_text[-4000:]}"
            )
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=2.0) as resp:
                if resp.getcode() == 200:
                    payload = json.loads(resp.read().decode("utf-8"))
                    if payload.get("status") == "ok":
                        return
        except Exception as exc:
            last_err = str(exc)
        time.sleep(0.35)
    raise TimeoutError(f"Server did not become healthy at {base_url}/api/health within {timeout_sec}s ({last_err})")


def _validate_download_signature(fmt: str, body: bytes) -> str:
    if fmt == "pdf":
        assert body.startswith(b"%PDF"), f"PDF download does not start with %PDF (got {body[:16]!r})"
        return f"valid %PDF ({len(body)} bytes)"
    if fmt == "docx":
        assert body.startswith(b"PK"), f"DOCX download does not start with PK zip signature (got {body[:16]!r})"
        return f"valid PK/DOCX ({len(body)} bytes)"
    if fmt == "video":
        is_mp4 = b"ftyp" in body[:32]
        is_gif = body.startswith(b"GIF8")
        assert is_mp4 or is_gif, f"Video download is neither MP4 (ftyp) nor GIF8 (got {body[:16]!r})"
        kind = "MP4 (ftyp)" if is_mp4 else "GIF8 fallback"
        return f"valid {kind} ({len(body)} bytes)"
    if fmt == "gif":
        assert body.startswith(b"GIF8"), f"GIF download does not start with GIF8 (got {body[:16]!r})"
        return f"valid GIF8 ({len(body)} bytes)"
    if fmt == "csv":
        text = body.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        fields = reader.fieldnames or []
        rows = list(reader)
        assert "Front" in fields and "Back" in fields, f"CSV missing Front/Back columns: {fields}"
        assert len(rows) >= 3, f"CSV has too few cue cards: {len(rows)}"
        return f"valid CSV with Front/Back ({len(rows)} rows, {len(body)} bytes)"
    if fmt == "md":
        text = body.decode("utf-8")
        assert len(text.strip()) >= 100, f"Markdown too short ({len(text)} chars)"
        return f"valid Markdown ({len(body)} bytes)"
    raise AssertionError(f"Unknown format for signature validation: {fmt}")


def _validate_touchstone_analysis(analysis: dict[str, Any], expect_ports: int, label: str) -> str:
    assert isinstance(analysis, dict), f"{label}: analysis payload is not a dict"
    assert analysis.get("analysis_id"), f"{label}: missing analysis_id"
    assert analysis.get("n_ports") == expect_ports, f"{label}: expected n_ports={expect_ports}, got {analysis.get('n_ports')}"

    kpis = analysis.get("kpis")
    assert isinstance(kpis, dict), f"{label}: missing kpis dict"
    for key in ("f0_ghz", "min_s11_db", "vswr_at_f0", "z_in_real_ohm"):
        assert key in kpis and isinstance(kpis[key], (int, float)), f"{label}: invalid KPI {key}={kpis.get(key)!r}"

    assert kpis["f0_ghz"] > 0, f"{label}: f0_ghz must be > 0, got {kpis['f0_ghz']}"
    assert kpis["min_s11_db"] < 0, f"{label}: min_s11_db must be < 0, got {kpis['min_s11_db']}"
    assert kpis["vswr_at_f0"] >= 1.0, f"{label}: vswr_at_f0 must be >= 1.0, got {kpis['vswr_at_f0']}"
    assert kpis["z_in_real_ohm"] > 0, f"{label}: z_in_real_ohm must be > 0, got {kpis['z_in_real_ohm']}"

    iso_note = ""
    if expect_ports == 2:
        iso = kpis.get("isolation_at_f0_db")
        assert isinstance(iso, (int, float)) and iso > 0, f"{label}: expected positive isolation_at_f0_db, got {iso!r}"
        ecc = kpis.get("ecc_at_f0")
        assert isinstance(ecc, (int, float)) and 0.0 <= ecc <= 1.0, f"{label}: invalid ecc_at_f0={ecc!r}"
        iso_note = f", iso={iso:.2f} dB, ECC={ecc:.4f}"

    l_match = analysis.get("l_match")
    assert isinstance(l_match, dict), f"{label}: missing l_match dict"
    assert l_match.get("l_nh", 0) > 0, f"{label}: expected l_nh > 0, got {l_match.get('l_nh')!r}"
    assert l_match.get("c_pf", 0) > 0, f"{label}: expected c_pf > 0, got {l_match.get('c_pf')!r}"
    assert l_match.get("matched_s11_db_at_f0", 0) < -20.0, (
        f"{label}: expected matched_s11_db_at_f0 < -20 dB, got {l_match.get('matched_s11_db_at_f0')!r}"
    )
    traj = l_match.get("smith_trajectory")
    assert isinstance(traj, list) and len(traj) >= 3, f"{label}: smith_trajectory missing or too short ({traj!r})"

    return (
        f"f0={kpis['f0_ghz']:.3f} GHz, S11={kpis['min_s11_db']:.2f} dB -> {l_match['matched_s11_db_at_f0']:.1f} dB, "
        f"VSWR={kpis['vswr_at_f0']:.2f}, Zin_re={kpis['z_in_real_ohm']:.1f} Ω, "
        f"L={l_match['l_nh']:.3f} nH, C={l_match['c_pf']:.3f} pF, traj={len(traj)} pts{iso_note}"
    )


def _cleanup_qa_artifacts(
    runner: QARunner,
    pre_outputs: set[str],
    pre_rf_files: set[str],
    pre_skill_dirs: set[str],
) -> list[str]:
    """Remove ONLY temporary bundles, RF analyses, and skill runs created during this QA run."""
    removed: list[str] = []

    # 1. Remove tracked temp topic bundles (plus TEMP_SLUG_EXPECTED if created)
    slugs_to_remove = set(runner.created_slugs)
    if TEMP_SLUG_EXPECTED not in pre_outputs and (OUTPUTS_DIR / TEMP_SLUG_EXPECTED).exists():
        slugs_to_remove.add(TEMP_SLUG_EXPECTED)
    for slug in sorted(slugs_to_remove):
        if slug in pre_outputs:
            continue
        target = OUTPUTS_DIR / slug
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=False)
            removed.append(f"outputs/{slug}/")

    # 2. Remove QA-created RF analysis JSON/PDF files
    if RF_ANALYSES_DIR.is_dir():
        for child in list(RF_ANALYSES_DIR.iterdir()):
            if child.name in pre_rf_files:
                continue
            matches_tracked = any(child.name.startswith(aid) for aid in runner.created_analysis_ids)
            if matches_tracked or child.name not in pre_rf_files:
                if child.is_file():
                    child.unlink()
                    removed.append(f"outputs/_rf_analyses/{child.name}")
                elif child.is_dir():
                    shutil.rmtree(child, ignore_errors=False)
                    removed.append(f"outputs/_rf_analyses/{child.name}/")

    # 3. Remove QA-created Pro Skill run directories
    if SKILL_RUNS_DIR.is_dir():
        for child in list(SKILL_RUNS_DIR.iterdir()):
            if child.name in pre_skill_dirs:
                continue
            if child.name in runner.created_skill_run_ids or child.name not in pre_skill_dirs:
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=False)
                    removed.append(f"outputs/_skill_runs/{child.name}/")
                elif child.is_file():
                    child.unlink()
                    removed.append(f"outputs/_skill_runs/{child.name}")

    return removed


def run_suite(host: str, port: int) -> int:
    _configure_utf8_console()

    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))

    base_url = f"http://{host}:{port}"
    runner = QARunner(base_url)

    # Snapshot pre-existing outputs so cleanup strictly removes only QA-created artifacts
    pre_outputs = {p.name for p in OUTPUTS_DIR.iterdir()} if OUTPUTS_DIR.is_dir() else set()
    pre_rf_files = {p.name for p in RF_ANALYSES_DIR.iterdir()} if RF_ANALYSES_DIR.is_dir() else set()
    pre_skill_dirs = {p.name for p in SKILL_RUNS_DIR.iterdir()} if SKILL_RUNS_DIR.is_dir() else set()

    print("=" * 78, flush=True)
    print(f"RF & Telecom Concept Studio — Full QA Verification ({base_url})", flush=True)
    print(f"Python: {sys.executable}", flush=True)
    print("=" * 78, flush=True)

    # Boot start_dashboard.py cleanly as a subprocess, logging to a temp file
    # (avoids Windows PIPE buffer deadlocks under verbose uvicorn access logging).
    env = os.environ.copy()
    env["DEV_MODE"] = "true"
    env.setdefault("PYTHONIOENCODING", "utf-8")

    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "start_dashboard.py"),
        "--host",
        host,
        "--port",
        str(port),
    ]
    tmp_log_dir = Path(tempfile.mkdtemp(prefix="rf_qa_srvlog_"))
    server_log_path = tmp_log_dir / "dashboard.log"
    server_log_fh = server_log_path.open("w", encoding="utf-8", errors="replace")

    proc = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=server_log_fh,
        stderr=subprocess.STDOUT,
    )

    server_healthy = False
    try:
        # Boot & health check
        def _boot_check() -> str:
            _wait_for_server(base_url, proc, server_log_path, timeout_sec=25.0)
            status, _, data = runner.request_json("GET", "/api/health")
            assert status == 200 and data == {"status": "ok"}, f"Unexpected /api/health: {status} {data}"
            return f"start_dashboard.py booted cleanly on {host}:{port} and /api/health returned 200 ok"

        boot_ok = runner.run_check("0-Boot", "server_boot_and_health", _boot_check)
        server_healthy = boot_ok is not None

        if server_healthy:
            # ==================================================================
            # 1. Zero JS Syntax Errors & Offline Zero-CDN
            # ==================================================================
            def _check_node_syntax() -> str:
                node_bin = _find_node_executable()
                assert node_bin is not None, "Node.js executable not found on PATH or C:\\Program Files\\nodejs\\node.exe"
                app_js = STATIC_DIR / "app.js"
                res = subprocess.run(
                    [node_bin, "--check", str(app_js)],
                    cwd=str(PROJECT_ROOT),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=20,
                )
                assert res.returncode == 0, f"node --check failed (rc={res.returncode}): {res.stderr or res.stdout}"
                return f"node --check 05_web_app/static/app.js exited 0 ({node_bin})"

            runner.run_check("1-Static", "node_js_syntax_check", _check_node_syntax)

            def _check_static_offline_zero_cdn() -> str:
                paths = ("/", "/static/styles.css", "/static/app.js")
                sizes: list[str] = []
                index_html = ""
                for p in paths:
                    status, _, raw = runner.request("GET", p)
                    assert status == 200, f"GET {p} returned HTTP {status}"
                    text = raw.decode("utf-8")
                    matches = URL_PATTERN.findall(text)
                    assert not matches, f"GET {p} contains external URL(s): {matches[:5]}"
                    sizes.append(f"{p}={len(raw)}B")
                    if p == "/":
                        index_html = text
                assert ("RF &amp; Telecom" in index_html or "RF & Telecom" in index_html), (
                    "GET / missing 'RF &amp; Telecom' / 'RF & Telecom'"
                )
                assert "motionFrame" in index_html, "GET / missing 'motionFrame'"
                return f"200 OK, zero http(s):// URLs across {', '.join(sizes)}; title & motionFrame verified"

            runner.run_check("1-Static", "offline_zero_cdn_and_dom_hooks", _check_static_offline_zero_cdn)

            # ==================================================================
            # 2. Fast Chat First (No Auto-Build PDF/DOCX/Video/CSV)
            # ==================================================================
            def _check_fast_generate() -> tuple[str, str]:
                status, _, data = runner.request_json(
                    "POST",
                    "/api/generate",
                    json_body={"topic": TEMP_TOPIC, "mode": "fast", "force": True},
                    timeout=60.0,
                )
                assert status == 200, f"POST /api/generate failed ({status}): {data}"
                slug = data.get("slug")
                assert slug, f"Missing slug in response: {data}"
                runner.created_slugs.add(slug)

                bdir = OUTPUTS_DIR / slug
                assert (bdir / "concept.json").is_file() and (bdir / "concept.json").stat().st_size > 0, (
                    f"Missing concept.json in {bdir}"
                )
                assert (bdir / "motion_interactive.html").is_file() and (bdir / "motion_interactive.html").stat().st_size > 0, (
                    f"Missing motion_interactive.html in {bdir}"
                )
                stray = [fn for fn in FORBIDDEN_AUTO_ARTIFACTS if (bdir / fn).exists()]
                assert not stray, f"Fast generate auto-built forbidden export artifacts: {stray}"
                return (
                    f"slug='{slug}' created concept.json + motion_interactive.html only (0 auto-exports)",
                    slug,
                )

            temp_slug = runner.run_check("2-FastChat", "generate_fast_no_auto_exports", _check_fast_generate)

            if temp_slug:
                def _check_motion_html_controls() -> str:
                    motion_path = OUTPUTS_DIR / temp_slug / "motion_interactive.html"
                    html = motion_path.read_text(encoding="utf-8")
                    assert not URL_PATTERN.search(html), "motion_interactive.html contains http:// or https:// URL"
                    assert "guidedStepsBtn" in html or "Play Guided Steps" in html, (
                        "motion_interactive.html missing guided-steps control"
                    )
                    for spd in ("0.5x", "1x", "2x"):
                        assert spd in html, f"motion_interactive.html missing speed preset '{spd}'"
                    return "motion_interactive.html verified: guided-steps + 0.5x/1x/2x controls + zero external URLs"

                runner.run_check("2-FastChat", "motion_html_guided_and_zero_cdn", _check_motion_html_controls)

                def _check_chat_followup_no_auto_exports() -> str:
                    status, _, data = runner.request_json(
                        "POST",
                        "/api/chat",
                        json_body={
                            "slug": temp_slug,
                            "message": "Why is the 100 ohm isolation resistor needed between output ports?",
                            "mode": "deep_research",
                        },
                        timeout=60.0,
                    )
                    assert status == 200, f"POST /api/chat failed ({status}): {data}"
                    turn = data.get("assistant_turn") or {}
                    assert (turn.get("thinking_summary") or "").strip(), f"Missing thinking_summary in chat turn: {turn}"
                    assert (turn.get("text") or "").strip(), f"Missing assistant reply text in chat turn: {turn}"

                    bdir = OUTPUTS_DIR / temp_slug
                    stray = [fn for fn in FORBIDDEN_AUTO_ARTIFACTS if (bdir / fn).exists()]
                    assert not stray, f"Follow-up chat auto-built forbidden artifacts: {stray}"
                    return (
                        f"deep_research follow-up returned thinking_summary ({len(turn['thinking_summary'])} chars) "
                        f"+ reply ({len(turn['text'])} chars) with 0 auto-exports"
                    )

                runner.run_check("2-FastChat", "followup_chat_deep_research_no_exports", _check_chat_followup_no_auto_exports)

                # ==============================================================
                # 3. On-Demand Exports & Attachment Downloads
                # ==============================================================
                def _check_on_demand_exports() -> str:
                    summaries: list[str] = []
                    for fmt in ("pdf", "docx", "video", "csv"):
                        st_exp, _, exp_data = runner.request_json(
                            "POST",
                            f"/api/export/{temp_slug}/{fmt}",
                            timeout=180.0,
                        )
                        assert st_exp == 200, f"POST /api/export/{temp_slug}/{fmt} failed ({st_exp}): {exp_data}"
                        assert exp_data.get("built") is True, f"Expected built=True for fresh {fmt}, got {exp_data}"

                        st_dl, hdrs, body = runner.request("GET", f"/api/download/{temp_slug}/{fmt}", timeout=60.0)
                        assert st_dl == 200, f"GET /api/download/{temp_slug}/{fmt} failed ({st_dl})"
                        disp = hdrs.get("content-disposition", "")
                        assert "attachment" in disp.lower(), (
                            f"Missing 'attachment' in Content-Disposition for {fmt}: {disp!r}"
                        )
                        sig = _validate_download_signature(fmt, body)
                        summaries.append(f"{fmt}({sig})")
                    return "On-demand built & verified: " + ", ".join(summaries)

                runner.run_check("3-Exports", "on_demand_build_and_download_temp_bundle", _check_on_demand_exports)

                def _check_topics_motion_and_existing_downloads() -> str:
                    st_t, _, topics_data = runner.request_json("GET", "/api/topics")
                    assert st_t == 200, f"GET /api/topics failed ({st_t})"
                    topic_slugs = [t["slug"] for t in topics_data.get("topics", [])]
                    assert temp_slug in topic_slugs, f"{temp_slug} not listed in /api/topics ({topic_slugs})"

                    target_slug = (
                        STANDING_WAVES_SLUG
                        if (OUTPUTS_DIR / STANDING_WAVES_SLUG / "concept.json").is_file()
                        else temp_slug
                    )
                    st_m, _, motion_raw = runner.request("GET", f"/api/motion/{target_slug}")
                    assert st_m == 200 and len(motion_raw) > 500, f"GET /api/motion/{target_slug} failed ({st_m})"

                    # Ensure markdown/gif exist if using temp_slug fallback
                    fmts = ("pdf", "docx", "video", "gif", "csv")
                    if target_slug == temp_slug:
                        for extra_fmt in ("gif",):
                            if not (OUTPUTS_DIR / temp_slug / "motion_clip.gif").is_file():
                                runner.request_json("POST", f"/api/export/{temp_slug}/{extra_fmt}", timeout=120.0)

                    dl_notes: list[str] = []
                    for fmt in fmts:
                        st_dl, hdrs, body = runner.request("GET", f"/api/download/{target_slug}/{fmt}")
                        assert st_dl == 200, f"GET /api/download/{target_slug}/{fmt} failed ({st_dl})"
                        disp = hdrs.get("content-disposition", "")
                        assert "attachment" in disp.lower(), f"No attachment disposition on {target_slug}/{fmt}: {disp!r}"
                        _validate_download_signature(fmt, body)
                        dl_notes.append(fmt)

                    return (
                        f"/api/topics listed {len(topic_slugs)} topics; /api/motion/{target_slug} 200 OK; "
                        f"all 5 downloads ({', '.join(dl_notes)}) verified"
                    )

                runner.run_check("3-Exports", "topics_motion_and_five_downloads", _check_topics_motion_and_existing_downloads)

            # ==================================================================
            # 4. Touchstone .s1p & .s2p Analyzer + L-Match + On-Demand PDF Report
            # ==================================================================
            def _check_rf_samples_list() -> str:
                st, _, data = runner.request_json("GET", "/api/rf/samples")
                assert st == 200, f"GET /api/rf/samples failed ({st}): {data}"
                filenames = {s.get("filename") for s in data.get("samples", [])}
                expected = {"patch_2p4ghz_mismatched.s1p", "mimo_3p5ghz_2port.s2p"}
                missing = expected - filenames
                assert not missing, f"GET /api/rf/samples missing {missing}; got {filenames}"
                return f"Both Touchstone samples listed: {sorted(filenames)}"

            runner.run_check("4-Touchstone", "list_rf_samples", _check_rf_samples_list)

            sample_analysis_id: str | None = None

            def _check_rf_sample_and_analysis(sample_name: str, expect_ports: int) -> tuple[str, dict[str, Any]]:
                st, _, data = runner.request_json("GET", f"/api/rf/sample/{sample_name}")
                assert st == 200, f"GET /api/rf/sample/{sample_name} failed ({st}): {data}"
                assert isinstance(data, dict), f"Unexpected payload type for /api/rf/sample/{sample_name}"

                # Support both direct-analysis response and raw {filename, content} -> /api/rf/analyze flow
                if "kpis" in data and "l_match" in data:
                    analysis = data
                    via = "direct"
                else:
                    assert data.get("filename") == sample_name, (
                        f"Expected filename={sample_name}, got {data.get('filename')!r}"
                    )
                    raw_text = data.get("content") or ""
                    assert raw_text.strip(), f"Empty Touchstone content from /api/rf/sample/{sample_name}"
                    st_a, _, analysis = runner.request_json(
                        "POST",
                        "/api/rf/analyze",
                        json_body={"filename": sample_name, "content": raw_text},
                    )
                    assert st_a == 200, f"POST /api/rf/analyze on {sample_name} failed ({st_a}): {analysis}"
                    via = "sample->analyze"

                runner.created_analysis_ids.add(analysis["analysis_id"])
                summary = _validate_touchstone_analysis(analysis, expect_ports, sample_name)
                return f"[{via}] {summary}", analysis

            patch_res = runner.run_check(
                "4-Touchstone",
                "sample_patch_s1p_kpis_and_lmatch",
                lambda: _check_rf_sample_and_analysis("patch_2p4ghz_mismatched.s1p", 1),
            )
            if isinstance(patch_res, dict):
                sample_analysis_id = patch_res.get("analysis_id")

            runner.run_check(
                "4-Touchstone",
                "sample_mimo_s2p_kpis_and_lmatch",
                lambda: _check_rf_sample_and_analysis("mimo_3p5ghz_2port.s2p", 2),
            )

            def _check_rf_json_upload() -> tuple[str, dict[str, Any]]:
                # Custom synthetic mismatched 2.45 GHz 1-port Touchstone (.s1p) in RI format
                # Z_L(2.45 GHz) ~ 25 + j15 Ohm -> Gamma = (-25 + j15)/(75 + j15) = -0.28205 + j0.25641
                custom_s1p = "\n".join(
                    [
                        "! QA Custom Mismatched Resonator",
                        "# GHz S RI R 50",
                        "2.35 -0.45 0.35",
                        "2.40 -0.36 0.30",
                        "2.45 -0.28205 0.25641",
                        "2.50 -0.35 0.22",
                        "2.55 -0.44 0.18",
                    ]
                )
                st, _, analysis = runner.request_json(
                    "POST",
                    "/api/rf/analyze",
                    json_body={"filename": "qa_custom_patch.s1p", "content": custom_s1p},
                )
                assert st == 200, f"POST /api/rf/analyze JSON upload failed ({st}): {analysis}"
                runner.created_analysis_ids.add(analysis["analysis_id"])
                summary = _validate_touchstone_analysis(analysis, 1, "qa_custom_patch.s1p")
                return f"Custom JSON upload analyzed: {summary}", analysis

            custom_res = runner.run_check("4-Touchstone", "analyze_json_upload", _check_rf_json_upload)
            if not sample_analysis_id and isinstance(custom_res, dict):
                sample_analysis_id = custom_res.get("analysis_id")

            if sample_analysis_id:
                def _check_rf_pdf_report() -> str:
                    st_b, _, bdata = runner.request_json(
                        "POST",
                        f"/api/rf/report/{sample_analysis_id}/pdf",
                        timeout=60.0,
                    )
                    assert st_b == 200, f"POST /api/rf/report/{sample_analysis_id}/pdf failed ({st_b}): {bdata}"
                    assert bdata.get("size_bytes", 0) > 1000, f"PDF report unexpectedly tiny: {bdata}"

                    st_d, hdrs, body = runner.request(
                        "GET",
                        f"/api/rf/report/{sample_analysis_id}/download",
                        timeout=60.0,
                    )
                    assert st_d == 200, f"GET /api/rf/report/{sample_analysis_id}/download failed ({st_d})"
                    ctype = hdrs.get("content-type", "")
                    disp = hdrs.get("content-disposition", "")
                    assert ctype.lower().startswith("application/pdf"), f"Unexpected Content-Type: {ctype!r}"
                    assert "attachment" in disp.lower(), f"Missing attachment Content-Disposition: {disp!r}"
                    sig = _validate_download_signature("pdf", body)
                    return f"analysis_id={sample_analysis_id}: {sig}, Content-Type={ctype}"

                runner.run_check("4-Touchstone", "rf_pdf_report_build_and_download", _check_rf_pdf_report)

            # ==================================================================
            # 5. Modular Pro RF Skills (HFSS/PyAEDT & Deep Research)
            # ==================================================================
            def _check_skills_list() -> str:
                st, _, data = runner.request_json("GET", "/api/skills")
                assert st == 200, f"GET /api/skills failed ({st}): {data}"
                ids = {s.get("id") for s in data.get("skills", [])}
                assert {"hfss_pyaedt", "deep_research"}.issubset(ids), f"Missing expected skills: got {ids}"
                return f"Skills registered: {sorted(ids)}"

            runner.run_check("5-Skills", "list_pro_skills", _check_skills_list)

            def _check_skill_hfss_pyaedt() -> str:
                st, _, data = runner.request_json(
                    "POST",
                    "/api/skills/run",
                    json_body={
                        "skill_id": "hfss_pyaedt",
                        "query": "Generate a 2.4 GHz inset-fed microstrip patch antenna PyAEDT script on Rogers 5880",
                    },
                    timeout=60.0,
                )
                assert st == 200, f"POST /api/skills/run (hfss_pyaedt) failed ({st}): {data}"
                run_id = data.get("run_id")
                if run_id:
                    runner.created_skill_run_ids.add(run_id)
                dl_url = data.get("download_url")
                assert dl_url and isinstance(dl_url, str), f"Missing download_url in hfss_pyaedt result: {data}"

                st_dl, hdrs, raw_py = runner.request("GET", dl_url, timeout=30.0)
                assert st_dl == 200, f"GET {dl_url} failed ({st_dl})"
                disp = hdrs.get("content-disposition", "")
                assert "attachment" in disp.lower(), f"Missing attachment Content-Disposition: {disp!r}"
                py_text = raw_py.decode("utf-8")
                tree = ast.parse(py_text)
                assert len(tree.body) >= 3, "Downloaded PyAEDT script has too few AST nodes"
                assert "Hfss" in py_text, "Downloaded PyAEDT script does not reference Hfss"
                return (
                    f"run_id={run_id}, downloaded {data.get('artifact_filename')} ({len(raw_py)}B) "
                    f"with attachment header & valid ast.parse() ({len(tree.body)} top-level nodes)"
                )

            runner.run_check("5-Skills", "run_hfss_pyaedt_and_ast_parse", _check_skill_hfss_pyaedt)

            def _check_skill_deep_research() -> str:
                st, _, data = runner.request_json(
                    "POST",
                    "/api/skills/run",
                    json_body={
                        "skill_id": "deep_research",
                        "query": "Compare Rogers 5880 vs RO4350B vs FR-4 substrate trade-offs at 3.5 GHz n78",
                    },
                    timeout=60.0,
                )
                assert st == 200, f"POST /api/skills/run (deep_research) failed ({st}): {data}"
                run_id = data.get("run_id")
                if run_id:
                    runner.created_skill_run_ids.add(run_id)
                md = data.get("markdown") or ""
                checklist = data.get("checklist") or []
                assert "|" in md and "---" in md, "deep_research Markdown missing trade-off table"
                assert "Rogers" in md and "FR-4" in md, "deep_research Markdown missing substrate comparison"
                assert isinstance(checklist, list) and len(checklist) >= 3, (
                    f"deep_research missing checklist (got {len(checklist)} items)"
                )
                return f"run_id={run_id}, markdown={len(md)} chars with trade-off tables, checklist={len(checklist)} items"

            runner.run_check("5-Skills", "run_deep_research_skill", _check_skill_deep_research)

            # ==================================================================
            # 6. Tier Pricing, Access Gating, Dev Tier Switcher, Rate Limiter & BYOK
            # ==================================================================
            def _check_plans_catalog() -> str:
                st, _, data = runner.request_json("GET", "/api/plans")
                assert st == 200, f"GET /api/plans failed ({st}): {data}"
                assert data.get("dev_mode") is True, f"Expected dev_mode=True, got {data.get('dev_mode')!r}"
                tiers = data.get("tiers") or {}
                assert tiers["free"]["price_inr"] == 0, f"Free price != 0: {tiers.get('free')}"
                sp = tiers["student_plus"]
                assert 30 <= sp["price_inr"] <= 50 and sp["billing_period"] == "3 months", (
                    f"Unexpected student_plus pricing: {sp}"
                )
                pro = tiers["rf_pro"]
                assert pro["price_inr"] == 100 and pro["billing_period"] == "3 months", (
                    f"Unexpected rf_pro pricing: {pro}"
                )
                return (
                    f"dev_mode=True; free=₹{tiers['free']['price_inr']}, "
                    f"student_plus=₹{sp['price_inr']}/{sp['billing_period']}, "
                    f"rf_pro=₹{pro['price_inr']}/{pro['billing_period']}"
                )

            runner.run_check("6-Tiers", "plans_pricing_and_dev_mode", _check_plans_catalog)

            def _check_tier_gating_and_byok() -> str:
                mini_s1p = "# GHz S RI R 50\n2.40 -0.35 0.25\n2.45 -0.28 0.22\n2.50 -0.34 0.20\n"

                # 6a. Switch to FREE tier -> block skills & Touchstone analyzer
                st_sw, _, sw_data = runner.request_json("POST", "/api/dev/tier", json_body={"tier": "free"})
                assert st_sw == 200 and sw_data.get("active_tier") == "free", f"Switch to free failed: {st_sw} {sw_data}"

                st_sk, _, sk_data = runner.request_json(
                    "POST",
                    "/api/skills/run",
                    json_body={"skill_id": "hfss_pyaedt", "query": "2.4 GHz patch"},
                )
                assert st_sk in (402, 403) and sk_data.get("upgrade_required") is True, (
                    f"Free tier should block /api/skills/run with 402/403 + upgrade_required: got {st_sk} {sk_data}"
                )

                st_rf, _, rf_data = runner.request_json(
                    "POST",
                    "/api/rf/analyze",
                    json_body={"filename": "gated.s1p", "content": mini_s1p},
                )
                assert st_rf in (402, 403) and rf_data.get("upgrade_required") is True, (
                    f"Free tier should block /api/rf/analyze with 402/403 + upgrade_required: got {st_rf} {rf_data}"
                )

                # Verify Free daily quota status & BYOK bypass without making outbound API calls
                st_q1, _, q1 = runner.request_json("GET", "/api/status")
                assert st_q1 == 200 and q1["quota"]["bypassed"] is False and q1["quota"]["limit"] >= 1, (
                    f"Expected active Free daily quota on /api/status: {q1.get('quota')}"
                )
                st_q2, _, q2 = runner.request_json(
                    "GET",
                    "/api/status",
                    headers={"X-Gemini-Key": "qa-dummy-byok-header-check-only"},
                )
                assert st_q2 == 200 and q2.get("has_byok") is True and q2["quota"]["bypassed"] is True, (
                    f"Expected BYOK header to bypass Free quota: {q2}"
                )

                # 6b. Switch to STUDENT_PLUS -> Touchstone allowed, Pro Skills still gated
                st_sw2, _, sw2 = runner.request_json("POST", "/api/dev/tier", json_body={"tier": "student_plus"})
                assert st_sw2 == 200 and sw2.get("active_tier") == "student_plus", (
                    f"Switch to student_plus failed: {st_sw2} {sw2}"
                )

                st_rf2, _, rf2 = runner.request_json(
                    "POST",
                    "/api/rf/analyze",
                    json_body={"filename": "student_plus_test.s1p", "content": mini_s1p},
                )
                assert st_rf2 == 200 and rf2.get("analysis_id"), (
                    f"student_plus should allow /api/rf/analyze: got {st_rf2} {rf2}"
                )
                runner.created_analysis_ids.add(rf2["analysis_id"])

                st_sk2, _, sk2 = runner.request_json(
                    "POST",
                    "/api/skills/run",
                    json_body={"skill_id": "hfss_pyaedt", "query": "2.4 GHz patch"},
                )
                assert st_sk2 in (402, 403) and sk2.get("upgrade_required") is True, (
                    f"student_plus should block hfss_pyaedt with 402/403 + upgrade_required: got {st_sk2} {sk2}"
                )

                # 6c. Restore RF_PRO -> Pro Skills allowed
                st_sw3, _, sw3 = runner.request_json("POST", "/api/dev/tier", json_body={"tier": "rf_pro"})
                assert st_sw3 == 200 and sw3.get("active_tier") == "rf_pro", (
                    f"Restore to rf_pro failed: {st_sw3} {sw3}"
                )

                st_sk3, _, sk3 = runner.request_json(
                    "POST",
                    "/api/skills/run",
                    json_body={"skill_id": "hfss_pyaedt", "query": "2.4 GHz patch"},
                )
                assert st_sk3 == 200 and sk3.get("run_id"), (
                    f"rf_pro should allow /api/skills/run: got {st_sk3} {sk3}"
                )
                runner.created_skill_run_ids.add(sk3["run_id"])

                return (
                    f"free blocked skills({st_sk}) & rf({st_rf}), BYOK bypassed quota; "
                    f"student_plus allowed rf(200) & blocked skills({st_sk2}); "
                    f"rf_pro restored & allowed skills(200)"
                )

            runner.run_check("6-Tiers", "dev_tier_gating_rate_limit_and_byok", _check_tier_gating_and_byok)

            def _check_billing_placeholders() -> str:
                st_c, _, cdata = runner.request_json(
                    "POST",
                    "/api/billing/checkout",
                    json_body={"tier_id": "student_plus", "email": "rf.student@example.edu"},
                )
                assert st_c == 200, f"POST /api/billing/checkout failed ({st_c}): {cdata}"
                assert cdata.get("order_id") and cdata.get("currency") == "INR", f"Unexpected checkout payload: {cdata}"
                assert 30 <= int(cdata.get("amount_inr", 0)) <= 50, f"Unexpected checkout amount: {cdata}"

                st_w, _, wdata = runner.request_json(
                    "POST",
                    "/api/billing/webhook/razorpay",
                    json_body={"event": "payment.captured", "payload": {}},
                )
                assert st_w == 200, f"POST /api/billing/webhook/razorpay failed ({st_w}): {wdata}"
                assert wdata.get("status") and wdata.get("message"), f"Unexpected webhook payload: {wdata}"
                return (
                    f"checkout order={cdata['order_id']} (₹{cdata['amount_inr']} INR, {cdata['status']}); "
                    f"webhook status={wdata['status']}"
                )

            runner.run_check("6-Tiers", "razorpay_checkout_and_webhook_placeholders", _check_billing_placeholders)

        # ======================================================================
        # 7. Storage Fallback & Deployment Hygiene
        # ======================================================================
        def _check_storage_local_fallback() -> str:
            cloud_mod = importlib.import_module("06_storage.cloud_store")
            saved_env = {
                k: os.environ.get(k) for k in ("SUPABASE_URL", "SUPABASE_KEY", "SUPABASE_BUCKET")
            }
            try:
                # Explicitly empty so _load_env_file() will not populate from .env
                os.environ["SUPABASE_URL"] = ""
                os.environ["SUPABASE_KEY"] = ""
                os.environ["SUPABASE_BUCKET"] = ""

                with tempfile.TemporaryDirectory(prefix="rf_qa_store_") as tmpdir:
                    storage = cloud_mod.StudioStorage(Path(tmpdir))
                    st = storage.get_status()
                    assert st["backend"] == "local" and st["configured"] is False, (
                        f"Expected local fallback status, got {st}"
                    )
                    payload = {"topic": "QA Storage Test", "f0_ghz": 2.45}
                    saved_path = storage.save_json("qa_bundle", "concept.json", payload)
                    assert saved_path.is_file(), f"save_json did not create {saved_path}"
                    loaded = storage.load_json("qa_bundle", "concept.json")
                    assert loaded == payload, f"load_json mismatch: {loaded} != {payload}"
                    slugs = storage.list_saved_slugs()
                    assert "qa_bundle" in slugs, f"list_saved_slugs missing 'qa_bundle': {slugs}"

                    sample_bin = Path(tmpdir) / "probe.txt"
                    sample_bin.write_text("rf-ok", encoding="utf-8")
                    sync_res = storage.sync_file("qa_bundle", sample_bin, content_type="text/plain")
                    assert sync_res["synced"] is False and Path(sync_res["local_path"]).is_file(), (
                        f"Unexpected local sync_file result: {sync_res}"
                    )
                return "StudioStorage reported backend='local'; save_json, load_json, sync_file, list_saved_slugs passed"
            finally:
                for k, v in saved_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

        runner.run_check("7-Hygiene", "cloud_store_local_fallback", _check_storage_local_fallback)

        def _check_dockerfile() -> str:
            df_path = PROJECT_ROOT / "Dockerfile"
            assert df_path.is_file(), "Dockerfile is missing"
            text = df_path.read_text(encoding="utf-8")
            assert re.search(r"(?im)^FROM\s+python:3\.1[12]", text), "Dockerfile does not use Python 3.11/3.12"
            assert "ffmpeg" in text, "Dockerfile does not install ffmpeg"
            assert re.search(r"(?im)^EXPOSE\s+7860\b", text), "Dockerfile does not expose port 7860"
            assert "PORT" in text, "Dockerfile does not respect PORT env var"
            return "Dockerfile verified: python:3.12, ffmpeg, EXPOSE 7860, PORT respected"

        runner.run_check("7-Hygiene", "dockerfile_hygiene", _check_dockerfile)

        def _check_gitignore() -> str:
            gi_path = PROJECT_ROOT / ".gitignore"
            assert gi_path.is_file(), ".gitignore is missing"
            lines = {ln.strip() for ln in gi_path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")}
            assert ".env" in lines, f".gitignore missing '.env' entry: {sorted(lines)}"
            assert "outputs/" in lines or "outputs" in lines, f".gitignore missing 'outputs/' entry: {sorted(lines)}"
            return ".gitignore explicitly excludes .env and outputs/"

        runner.run_check("7-Hygiene", "gitignore_excludes_env_and_outputs", _check_gitignore)

        def _check_env_example() -> str:
            env_ex_path = PROJECT_ROOT / ".env.example"
            assert env_ex_path.is_file(), ".env.example is missing"
            text = env_ex_path.read_text(encoding="utf-8")
            required_keys = (
                "GEMINI_API_KEY",
                "GROQ_API_KEY",
                "OPENROUTER_API_KEY",
                "SUPABASE_URL",
                "SUPABASE_KEY",
                "SUPABASE_BUCKET",
                "DEV_MODE",
                "STUDENT_PLUS_PRICE_INR",
                "RAZORPAY_KEY_ID",
                "RAZORPAY_WEBHOOK_SECRET",
            )
            missing = [k for k in required_keys if f"{k}=" not in text]
            assert not missing, f".env.example missing keys: {missing}"

            secret_patterns = (
                ("Google/Gemini key", re.compile(r"AIza[0-9A-Za-z_\-]{20,}")),
                ("Groq key", re.compile(r"gsk_[0-9A-Za-z_\-]{20,}")),
                ("OpenRouter key", re.compile(r"sk-or-[0-9A-Za-z_\-]{16,}")),
            )
            for label, pat in secret_patterns:
                assert not pat.search(text), f".env.example appears to contain a real {label}!"
            return f".env.example contains all {len(required_keys)} expected keys and zero real API secrets"

        runner.run_check("7-Hygiene", "env_example_placeholders_and_no_secrets", _check_env_example)

    finally:
        # Best-effort restore rf_pro before shutting down server
        if server_healthy and proc.poll() is None:
            try:
                runner.request_json("POST", "/api/dev/tier", json_body={"tier": "rf_pro"}, timeout=5.0)
            except Exception:
                pass

        # Always terminate the dashboard subprocess cleanly
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=6.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=4.0)

        try:
            server_log_fh.close()
        except Exception:
            pass
        shutil.rmtree(tmp_log_dir, ignore_errors=True)

        # Clean up temporary bundles, RF analyses, and Pro Skill runs created during QA
        cleanup_err: str | None = None
        removed_items: list[str] = []
        try:
            removed_items = _cleanup_qa_artifacts(runner, pre_outputs, pre_rf_files, pre_skill_dirs)
        except Exception as exc:
            cleanup_err = f"{type(exc).__name__}: {exc}"

    # Verify cleanup succeeded (outside server lifetime)
    def _verify_cleanup() -> str:
        assert cleanup_err is None, f"Cleanup raised an error: {cleanup_err}"
        assert not (OUTPUTS_DIR / TEMP_SLUG_EXPECTED).exists(), (
            f"Temp bundle outputs/{TEMP_SLUG_EXPECTED} still exists after cleanup"
        )
        post_rf = {p.name for p in RF_ANALYSES_DIR.iterdir()} if RF_ANALYSES_DIR.is_dir() else set()
        post_sk = {p.name for p in SKILL_RUNS_DIR.iterdir()} if SKILL_RUNS_DIR.is_dir() else set()
        leftover_rf = sorted(post_rf - pre_rf_files)
        leftover_sk = sorted(post_sk - pre_skill_dirs)
        assert not leftover_rf, f"Leftover QA files in outputs/_rf_analyses: {leftover_rf}"
        assert not leftover_sk, f"Leftover QA dirs in outputs/_skill_runs: {leftover_sk}"
        return f"Server terminated cleanly (rc={proc.returncode}); removed {len(removed_items)} temp QA artifact(s)"

    runner.run_check("7-Hygiene", "cleanup_temp_qa_artifacts", _verify_cleanup)

    # Final Summary
    total = len(runner.results)
    passed = sum(1 for r in runner.results if r.passed)
    failed = total - passed

    print("=" * 78, flush=True)
    print(f"QA SUMMARY: {passed}/{total} PASSED, {failed} FAILED", flush=True)
    if failed:
        print("FAILED CHECKS:", flush=True)
        for r in runner.results:
            if not r.passed:
                print(f"  - [{r.section}] {r.name}: {r.detail}", flush=True)
    print("=" * 78, flush=True)

    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="End-to-end QA verifier for RF & Telecom Concept Studio.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind temporary dashboard server.")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind temporary dashboard server.")
    args = parser.parse_args(argv)
    return run_suite(host=args.host, port=args.port)


if __name__ == "__main__":
    raise SystemExit(main())
