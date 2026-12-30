#!/usr/bin/env python3
"""Comprehensive End-to-End Verification Suite for the Major Studio Upgrade.

Uses FastAPI ``TestClient`` alongside in-process mock HTTP servers (Mock OpenAI ChatGPT
API and Mock Supabase PostgREST server supporting ``projects`` and ``custom_skills``) to
verify all 6 upgraded pillars and local fallbacks cleanly:

1. Brand, Logo & Obsidian/Gold Design System + Zero-CDN Offline Invariant
2. Dual AI Brain (Gemini + OpenAI ChatGPT: ``gpt-4o``, ``gpt-4o-mini``, ``o3-mini``) & BYOK
3. Upgraded Touchstone ``.s1p``, ``.s2p``, and ``.s4p`` + MIMO ECC/DG + Python Export Script
4. Projects Workspace CRUD + Linking + ZIP Export + Supabase Sync & Local Fallback
5. Skills Hub (5 Built-ins + Toggle) & Custom Skills CRUD + Execution + Supabase & Fallback
6. Plugins & Connectors (5 plugins, secret masking, webhook validation, PyAEDT bridge script)

Cleans up ALL temporary artifacts in ``finally:`` and restores pre-existing
``outputs/_workspaces`` and ``outputs/_billing`` directories intact.

Usage:
    C:\\Users\\yagne\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe 04_qa\\verify_upgrade.py
"""

from __future__ import annotations

import ast
import importlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import urllib.parse
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

QA_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = QA_DIR.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
WORKSPACES_DIR = OUTPUTS_DIR / "_workspaces"
BILLING_DIR = OUTPUTS_DIR / "_billing"
RF_ANALYSES_DIR = OUTPUTS_DIR / "_rf_analyses"
SKILL_RUNS_DIR = OUTPUTS_DIR / "_skill_runs"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

URL_RE = re.compile(r"https?://", re.IGNORECASE)
TEST_SUPA_KEY = "sb_secret_upgrade_qa_key_987654321"
TEST_OPENAI_KEY = "sk-test-1234567890"
TEST_WEBHOOK_SECRET = "whsec-super-secret-rf-token-999"
CHAT_TEST_TOPIC = "Upgrade Dual Brain Stub QA"


def _configure_utf8_console() -> None:
    """Ensure UTF-8 console output on Windows for RF symbols."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


@dataclass
class CheckResult:
    section: str
    name: str
    passed: bool
    detail: str


class UpgradeQARunner:
    """Structured [PASS]/[FAIL] collector for the upgrade verification matrix."""

    def __init__(self) -> None:
        self.results: list[CheckResult] = []

    def record(self, section: str, name: str, passed: bool, detail: str) -> None:
        self.results.append(CheckResult(section=section, name=name, passed=bool(passed), detail=detail))
        tag = "[PASS]" if passed else "[FAIL]"
        print(f"{tag} [{section}] {name}: {detail}", flush=True)

    def check(self, section: str, name: str, fn: Any) -> Any:
        try:
            res = fn()
            if isinstance(res, tuple) and len(res) == 2 and isinstance(res[0], str):
                detail, payload = res
            else:
                detail, payload = str(res), res
            self.record(section, name, True, detail)
            return payload
        except Exception as exc:
            self.record(section, name, False, f"{type(exc).__name__}: {exc}")
            return None


# ---------------------------------------------------------------------------
# In-Process Mock OpenAI ChatGPT HTTP Server
# ---------------------------------------------------------------------------


class MockOpenAIState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.requests: list[dict[str, Any]] = []


def _make_openai_handler(state: MockOpenAIState) -> type[BaseHTTPRequestHandler]:
    class OpenAIHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            del format, args

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            payload = json.loads(raw.decode("utf-8"))
            auth = self.headers.get("Authorization") or ""

            with state.lock:
                state.requests.append(
                    {
                        "path": self.path,
                        "authorization": auth,
                        "payload": payload,
                    }
                )

            if not auth.startswith("Bearer ") or len(auth.split(" ", 1)[1].strip()) < 5:
                err_body = json.dumps({"error": {"message": "Unauthorized"}}).encode("utf-8")
                self.send_response(401)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(err_body)))
                self.end_headers()
                self.wfile.write(err_body)
                return

            model = str(payload.get("model") or "gpt-4o-mini")
            resp_payload = {
                "id": f"chatcmpl-qa-{uuid.uuid4().hex[:8]}",
                "object": "chat.completion",
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": (
                                f"### Mock OpenAI RF Response ({model})\n\n"
                                "For a 3.5 GHz patch on Rogers RO4350B, match $Z_0 = 50\\,\\Omega$ "
                                "with $|S_{11}| < -15\\text{ dB}$ and verify radiation clearance $\\ge \\lambda/4$."
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
            body = json.dumps(resp_payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return OpenAIHandler


# ---------------------------------------------------------------------------
# In-Process Mock Supabase PostgREST Server (projects & custom_skills)
# ---------------------------------------------------------------------------


class MockSupabaseWorkspaceState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.tables: dict[str, list[dict[str, Any]]] = {
            "projects": [],
            "custom_skills": [],
            "study_concepts": [],
            "payment_requests": [],
            "pro_codes": [],
        }
        self.table_columns: dict[str, dict[str, dict[str, Any]]] = {
            "projects": {
                "id": {"type": "string", "format": "uuid", "default": "gen_random_uuid()"},
                "project_id": {"type": "string", "format": "text"},
                "name": {"type": "string", "format": "text"},
                "description": {"type": "string", "format": "text"},
                "substrate": {"type": "string", "format": "text"},
                "target_band": {"type": "string", "format": "text"},
                "solver": {"type": "string", "format": "text"},
                "instructions": {"type": "string", "format": "text"},
                "threads": {"type": "array", "format": "jsonb"},
                "scans": {"type": "array", "format": "jsonb"},
                "scripts": {"type": "array", "format": "jsonb"},
                "created_at": {"type": "string", "format": "timestamp with time zone"},
                "updated_at": {"type": "string", "format": "timestamp with time zone"},
            },
            "custom_skills": {
                "id": {"type": "string", "format": "uuid", "default": "gen_random_uuid()"},
                "skill_id": {"type": "string", "format": "text"},
                "name": {"type": "string", "format": "text"},
                "description": {"type": "string", "format": "text"},
                "trigger_keywords": {"type": "array", "format": "jsonb"},
                "system_instructions": {"type": "string", "format": "text"},
                "enabled": {"type": "boolean", "format": "boolean"},
                "category": {"type": "string", "format": "text"},
                "created_at": {"type": "string", "format": "timestamp with time zone"},
                "updated_at": {"type": "string", "format": "timestamp with time zone"},
            },
            "study_concepts": {
                "id": {"type": "string", "format": "uuid", "default": "gen_random_uuid()"},
                "slug": {"type": "string", "format": "text"},
                "topic_title": {"type": "string", "format": "text"},
                "domain_category": {"type": "string", "format": "text"},
                "difficulty_level": {"type": "string", "format": "text"},
                "engine_type": {"type": "string", "format": "text"},
                "concept_json": {"type": "object", "format": "jsonb"},
                "chat_history": {"type": "array", "format": "jsonb"},
                "artifact_urls": {"type": "object", "format": "jsonb"},
                "created_at": {"type": "string", "format": "timestamp with time zone"},
                "updated_at": {"type": "string", "format": "timestamp with time zone"},
            },
        }


def _make_supabase_handler(state: MockSupabaseWorkspaceState) -> type[BaseHTTPRequestHandler]:
    class SupabaseHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            del format, args

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _check_auth(self) -> bool:
            apikey = self.headers.get("apikey") or ""
            auth = self.headers.get("Authorization") or ""
            return apikey == TEST_SUPA_KEY and auth == f"Bearer {TEST_SUPA_KEY}"

        def _read_body(self) -> bytes:
            length = int(self.headers.get("Content-Length") or "0")
            return self.rfile.read(length) if length > 0 else b""

        def _filter_rows(self, table: str, qs: dict[str, list[str]]) -> list[dict[str, Any]]:
            rows = list(state.tables[table])
            for key, vals in qs.items():
                if key in ("limit", "offset", "order", "select"):
                    continue
                val = vals[0]
                if val.startswith("eq."):
                    expected = val[3:]
                    rows = [r for r in rows if str(r.get(key)) == expected]
            if "limit" in qs:
                try:
                    rows = rows[: int(qs["limit"][0])]
                except ValueError:
                    pass
            return rows

        def do_GET(self) -> None:
            if not self._check_auth():
                self._send_json(401, {"message": "Unauthorized"})
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path in ("/rest/v1", "/rest/v1/"):
                defs = {tbl: {"properties": props} for tbl, props in state.table_columns.items()}
                self._send_json(200, {"swagger": "2.0", "definitions": defs})
                return

            if path.startswith("/rest/v1/"):
                table = path[len("/rest/v1/") :].strip("/")
                if table not in state.tables:
                    self._send_json(404, {"message": f"Table {table} not found"})
                    return
                with state.lock:
                    rows = self._filter_rows(table, qs)
                self._send_json(200, rows)
                return

            self._send_json(404, {"error": f"Unknown GET {path}"})

        def do_POST(self) -> None:
            if not self._check_auth():
                self._send_json(401, {"message": "Unauthorized"})
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            raw = self._read_body()

            if path.startswith("/storage/v1/object/"):
                self._send_json(200, {"Key": path})
                return

            if path.startswith("/rest/v1/"):
                table = path[len("/rest/v1/") :].strip("/")
                if table not in state.tables:
                    self._send_json(404, {"message": f"Table {table} not found"})
                    return
                payload = json.loads(raw.decode("utf-8"))
                allowed_cols = state.table_columns.get(table, {})
                for col in payload:
                    if allowed_cols and col not in allowed_cols:
                        self._send_json(
                            400,
                            {
                                "code": "PGRST204",
                                "message": f"Could not find the '{col}' column of '{table}' in the schema cache",
                            },
                        )
                        return
                row = dict(payload)
                row.setdefault("id", str(uuid.uuid4()))
                row.setdefault("created_at", datetime.now(timezone.utc).isoformat())
                with state.lock:
                    state.tables[table].append(row)
                self._send_json(201, [row])
                return

            self._send_json(404, {"error": f"Unknown POST {path}"})

        def do_PATCH(self) -> None:
            if not self._check_auth():
                self._send_json(401, {"message": "Unauthorized"})
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            raw = self._read_body()

            if path.startswith("/rest/v1/"):
                table = path[len("/rest/v1/") :].strip("/")
                if table not in state.tables:
                    self._send_json(404, {"message": f"Table {table} not found"})
                    return
                payload = json.loads(raw.decode("utf-8"))
                allowed_cols = state.table_columns.get(table, {})
                for col in payload:
                    if allowed_cols and col not in allowed_cols:
                        self._send_json(
                            400,
                            {
                                "code": "PGRST204",
                                "message": f"Could not find the '{col}' column of '{table}' in the schema cache",
                            },
                        )
                        return
                with state.lock:
                    matched = self._filter_rows(table, qs)
                    for row in matched:
                        row.update(payload)
                self._send_json(200, matched)
                return

            self._send_json(404, {"error": f"Unknown PATCH {path}"})

        def do_DELETE(self) -> None:
            if not self._check_auth():
                self._send_json(401, {"message": "Unauthorized"})
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path.startswith("/rest/v1/"):
                table = path[len("/rest/v1/") :].strip("/")
                if table not in state.tables:
                    self._send_json(404, {"message": f"Table {table} not found"})
                    return
                with state.lock:
                    matched = self._filter_rows(table, qs)
                    matched_ids = {id(r) for r in matched}
                    state.tables[table] = [r for r in state.tables[table] if id(r) not in matched_ids]
                self.send_response(204)
                self.end_headers()
                return

            self._send_json(404, {"error": f"Unknown DELETE {path}"})

    return SupabaseHandler


def run_upgrade_suite() -> int:
    _configure_utf8_console()

    from fastapi.testclient import TestClient

    model_router = importlib.import_module("01_explainer.model_router")
    cloud_mod = importlib.import_module("06_storage.cloud_store")
    server_mod = importlib.import_module("05_web_app.server")
    plans_mod = importlib.import_module("05_web_app.plans")

    runner = UpgradeQARunner()

    # Snapshot environment and pre-existing outputs
    env_keys = (
        "SUPABASE_URL",
        "SUPABASE_KEY",
        "SUPABASE_BUCKET",
        "SUPABASE_PROOFS_BUCKET",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "DEV_MODE",
    )
    saved_env = {k: os.environ.get(k) for k in env_keys}
    saved_openai_url = model_router.OPENAI_API_URL

    pre_outputs = {p.name for p in OUTPUTS_DIR.iterdir()} if OUTPUTS_DIR.is_dir() else set()
    pre_rf_files = {p.name for p in RF_ANALYSES_DIR.iterdir()} if RF_ANALYSES_DIR.is_dir() else set()
    pre_skill_dirs = {p.name for p in SKILL_RUNS_DIR.iterdir()} if SKILL_RUNS_DIR.is_dir() else set()

    had_workspaces = WORKSPACES_DIR.is_dir()
    workspaces_backup: Path | None = None
    if had_workspaces:
        workspaces_backup = Path(tempfile.mkdtemp(prefix="rf_upg_wsbak_"))
        shutil.copytree(WORKSPACES_DIR, workspaces_backup / "_workspaces")

    had_billing = BILLING_DIR.is_dir()
    billing_backup: Path | None = None
    if had_billing:
        billing_backup = Path(tempfile.mkdtemp(prefix="rf_upg_billbak_"))
        shutil.copytree(BILLING_DIR, billing_backup / "_billing")

    # Start in-process Mock OpenAI and Mock Supabase HTTP servers
    openai_state = MockOpenAIState()
    openai_httpd = ThreadingHTTPServer(("127.0.0.1", 0), _make_openai_handler(openai_state))
    openai_port = openai_httpd.server_address[1]
    openai_url = f"http://127.0.0.1:{openai_port}/v1/chat/completions"
    threading.Thread(target=openai_httpd.serve_forever, daemon=True).start()

    supa_state = MockSupabaseWorkspaceState()
    supa_httpd = ThreadingHTTPServer(("127.0.0.1", 0), _make_supabase_handler(supa_state))
    supa_port = supa_httpd.server_address[1]
    supa_url = f"http://127.0.0.1:{supa_port}"
    threading.Thread(target=supa_httpd.serve_forever, daemon=True).start()

    created_analysis_ids: set[str] = set()
    created_skill_run_ids: set[str] = set()
    created_slugs: set[str] = set()

    print("=" * 78, flush=True)
    print("RF & Telecom Concept Studio — Comprehensive Upgrade QA Suite", flush=True)
    print(f"Python: {sys.executable}", flush=True)
    print("=" * 78, flush=True)

    try:
        # Start in deterministic local offline mode with DEV_MODE=true for Pro feature verification
        os.environ["DEV_MODE"] = "true"
        os.environ["SUPABASE_URL"] = ""
        os.environ["SUPABASE_KEY"] = ""
        os.environ["GEMINI_API_KEY"] = ""
        os.environ["OPENAI_API_KEY"] = ""
        os.environ["GROQ_API_KEY"] = ""
        os.environ["OPENROUTER_API_KEY"] = ""
        plans_mod.set_dev_tier("pro")
        cloud_mod.clear_schema_cache()

        if WORKSPACES_DIR.exists():
            shutil.rmtree(WORKSPACES_DIR, ignore_errors=True)

        client = TestClient(server_mod.app)
        pro_headers = {"X-Studio-Tier": "pro"}

        # =====================================================================
        # PILLAR 1: Brand, Logo & Obsidian/Gold Design System + Zero-CDN
        # =====================================================================
        def _check_logo_and_favicon() -> str:
            r_fav = client.get("/favicon.ico")
            assert r_fav.status_code == 200, f"/favicon.ico returned {r_fav.status_code}"
            assert r_fav.content.startswith(b"\x89PNG"), "favicon bytes do not start with PNG signature"

            r_logo = client.get("/static/assets/logo.png")
            assert r_logo.status_code == 200, f"/static/assets/logo.png returned {r_logo.status_code}"
            assert r_logo.content.startswith(b"\x89PNG"), "logo.png bytes do not start with PNG signature"
            assert r_fav.content == r_logo.content, "favicon.ico does not match logo.png bytes"
            return f"favicon.ico & logo.png both 200 OK ({len(r_logo.content)}B PNG)"

        runner.check("1-Design", "favicon_and_logo_png", _check_logo_and_favicon)

        def _check_tokens_css() -> str:
            r = client.get("/static/tokens.css")
            assert r.status_code == 200, f"GET /static/tokens.css returned {r.status_code}"
            css = r.text
            required_tokens = (
                "#09090B",
                "#111216",
                "#1A1C22",
                "#262830",
                "#F4F4F6",
                "#F5C518",
                "#FFD84D",
                "#D99B00",
                "#FAF9F6",
                "#F2EFE9",
                "#B8860B",
                "--rf-s11",
                "--rf-s21",
                "--rf-s31",
                "--rf-s41",
            )
            missing = [tok for tok in required_tokens if tok not in css]
            assert not missing, f"tokens.css missing required tokens: {missing}"
            return f"tokens.css 200 OK ({len(css)} chars) with all {len(required_tokens)} Obsidian/Gold & RF trace tokens"

        runner.check("1-Design", "tokens_css_palette", _check_tokens_css)

        def _check_index_hooks_and_order() -> str:
            r = client.get("/")
            assert r.status_code == 200, f"GET / returned {r.status_code}"
            html = r.text

            assert 'href="/static/assets/logo.png"' in html, "GET / missing favicon link to /static/assets/logo.png"
            assert "sidebar-logo-img" in html, "GET / missing .sidebar-logo-img"
            assert "welcome-logo-img" in html, "GET / missing .welcome-logo-img"
            assert html.count("/static/assets/logo.png") >= 3, (
                f"Expected >=3 references to /static/assets/logo.png, found {html.count('/static/assets/logo.png')}"
            )

            idx_tokens = html.find("/static/tokens.css")
            idx_styles = html.find("/static/styles.css")
            assert idx_tokens != -1 and idx_styles != -1, "Missing tokens.css or styles.css link"
            assert idx_tokens < idx_styles, "tokens.css must load BEFORE styles.css"

            for label in ("Projects", "Skills", "Plugins", "Design System"):
                assert label in html, f"Missing workspace nav button label {label!r}"
            for ws_id in ("wsProjects", "wsSkills", "wsPlugins", "wsDesign"):
                assert f'id="{ws_id}"' in html, f"Missing workspace section #{ws_id}"
            return "index.html references logo.png (favicon/sidebar/welcome), tokens.css < styles.css, all 4 workspaces"

        runner.check("1-Design", "index_logo_order_and_workspaces", _check_index_hooks_and_order)

        def _check_zero_cdn() -> str:
            targets = ("/", "/admin", "/static/tokens.css", "/static/styles.css", "/static/app.js")
            sizes: list[str] = []
            for path in targets:
                r = client.get(path)
                assert r.status_code == 200, f"GET {path} returned {r.status_code}"
                matches = URL_RE.findall(r.text)
                assert not matches, f"GET {path} contains external URL(s): {matches[:5]}"
                sizes.append(f"{path}={len(r.content)}B")
            return "ZERO http(s):// URLs across " + ", ".join(sizes)

        runner.check("1-Design", "zero_cdn_offline_invariant", _check_zero_cdn)

        # =====================================================================
        # PILLAR 2: Dual AI Brain (Gemini + OpenAI ChatGPT)
        # =====================================================================
        def _check_status_dual_brain() -> str:
            r = client.get("/api/status")
            assert r.status_code == 200, r.text
            data = r.json()
            providers = data.get("providers") or {}
            assert "gemini" in providers and "openai" in providers, f"Missing providers keys: {providers}"
            avail = data.get("available_models") or {}
            assert "gemini" in avail and "openai" in avail, f"Missing available_models: {avail}"
            for expected_model in ("gpt-4o", "gpt-4o-mini", "o3-mini"):
                assert expected_model in avail["openai"], f"Missing OpenAI model {expected_model}: {avail}"

            # Check BYOK OpenAI selection via query params + header
            r_byok = client.get(
                "/api/status?provider=openai&model=gpt-4o",
                headers={"X-OpenAI-Key": TEST_OPENAI_KEY},
            )
            assert r_byok.status_code == 200, r_byok.text
            bdata = r_byok.json()
            assert bdata["providers"]["openai"] is True, bdata
            assert bdata["active_provider"] == "openai" and bdata["model"] == "gpt-4o", bdata
            return f"providers={list(providers.keys())}, openai_models={avail['openai']}, BYOK status verified"

        runner.check("2-DualAI", "status_providers_and_models", _check_status_dual_brain)

        def _check_model_router_openai_and_fallback() -> str:
            model_router.OPENAI_API_URL = openai_url
            with openai_state.lock:
                openai_state.requests.clear()

            # 1) gpt-4o call
            res_4o = model_router.route_chat(
                "Explain microstrip patch inset feeding at 3.5 GHz",
                mode="fast",
                preferred_provider="openai",
                preferred_model="gpt-4o",
                byok_keys={"openai": TEST_OPENAI_KEY},
            )
            assert res_4o["mode"] == "openai_chatgpt", res_4o
            assert res_4o["provider"] == "openai" and res_4o["model"] == "gpt-4o", res_4o
            assert res_4o["error"] is None and res_4o["answer_markdown"].strip(), res_4o

            # 2) o3-mini reasoning call (must send max_completion_tokens WITHOUT temperature)
            res_o3 = model_router.route_chat(
                "Derive WR-90 TE10 cutoff frequency",
                mode="deep_research",
                preferred_provider="openai",
                preferred_model="o3-mini",
                byok_keys={"openai": TEST_OPENAI_KEY},
            )
            assert res_o3["mode"] == "openai_chatgpt", res_o3
            assert res_o3["provider"] == "openai" and res_o3["model"] == "o3-mini", res_o3
            assert res_o3["error"] is None and res_o3["answer_markdown"].strip(), res_o3

            with openai_state.lock:
                reqs = list(openai_state.requests)
            assert len(reqs) == 2, f"Expected 2 OpenAI requests, captured {len(reqs)}"

            req_4o = reqs[0]
            assert req_4o["authorization"] == f"Bearer {TEST_OPENAI_KEY}"
            assert req_4o["payload"]["model"] == "gpt-4o"
            assert "temperature" in req_4o["payload"] and "max_tokens" in req_4o["payload"]
            assert req_4o["payload"]["messages"][0]["role"] == "system"

            req_o3 = reqs[1]
            assert req_o3["authorization"] == f"Bearer {TEST_OPENAI_KEY}"
            assert req_o3["payload"]["model"] == "o3-mini"
            assert "max_completion_tokens" in req_o3["payload"], req_o3["payload"]
            assert "temperature" not in req_o3["payload"], f"o3-mini must omit temperature: {req_o3['payload']}"
            assert "max_tokens" not in req_o3["payload"], f"o3-mini must omit max_tokens: {req_o3['payload']}"
            assert req_o3["payload"]["messages"][0]["role"] == "developer"

            # 3) Clean offline fallback when no keys are configured
            res_off = model_router.route_chat(
                "Explain standing wave ratio VSWR",
                mode="fast",
                preferred_provider="openai",
                preferred_model="gpt-4o",
                byok_keys={},
            )
            assert res_off["mode"] == "offline_fallback" and res_off["provider"] == "offline", res_off
            assert res_off["answer_markdown"].strip(), "Offline fallback answer is empty"
            return "gpt-4o (temp+max_tokens), o3-mini (developer+max_completion_tokens, no temp), & offline_fallback verified"

        runner.check("2-DualAI", "route_chat_openai_gpt4o_o3mini_and_offline", _check_model_router_openai_and_fallback)

        # Create a project first so we can verify POST /api/chat accepts provider, model, AND project_id
        def _check_chat_endpoint_provider_model_project() -> str:
            model_router.OPENAI_API_URL = openai_url
            r_proj = client.post(
                "/api/projects",
                json={
                    "name": "Chat Context Test Project",
                    "substrate": "Rogers RO4350B",
                    "target_band": "3.5 GHz n78",
                    "solver": "Ansys HFSS",
                    "instructions": "Keep |S11| < -15 dB.",
                },
            )
            assert r_proj.status_code == 200, r_proj.text
            proj_id = r_proj.json()["id"]

            r_chat = client.post(
                "/api/chat",
                json={
                    "message": CHAT_TEST_TOPIC,
                    "mode": "fast",
                    "provider": "openai",
                    "model": "gpt-4o",
                    "project_id": proj_id,
                },
                headers={**pro_headers, "X-OpenAI-Key": TEST_OPENAI_KEY},
            )
            assert r_chat.status_code == 200, r_chat.text
            cdata = r_chat.json()
            slug = cdata.get("slug")
            assert slug, cdata
            created_slugs.add(slug)
            aturn = cdata.get("assistant_turn") or {}
            assert aturn.get("provider") == "openai" and aturn.get("model") == "gpt-4o", aturn

            # Verify thread auto-linked to project
            r_getp = client.get(f"/api/projects/{proj_id}")
            assert r_getp.status_code == 200, r_getp.text
            linked_slugs = [t.get("slug") for t in r_getp.json().get("threads", [])]
            assert slug in linked_slugs, f"Chat thread {slug} was not auto-linked to project: {linked_slugs}"

            # Clean up this helper project immediately
            r_del = client.delete(f"/api/projects/{proj_id}")
            assert r_del.status_code == 200, r_del.text
            return f"POST /api/chat accepted provider=openai, model=gpt-4o, project_id={proj_id} & auto-linked slug={slug}"

        runner.check("2-DualAI", "post_api_chat_provider_model_project_id", _check_chat_endpoint_provider_model_project)

        # =====================================================================
        # PILLAR 3: Upgraded Touchstone .s1p, .s2p, .s4p + ECC/DG + .py Export
        # =====================================================================
        def _check_rf_samples_three() -> str:
            r = client.get("/api/rf/samples", headers=pro_headers)
            assert r.status_code == 200, r.text
            fnames = {s["filename"] for s in r.json().get("samples", [])}
            expected = {
                "patch_2p4ghz_mismatched.s1p",
                "mimo_3p5ghz_2port.s2p",
                "mimo_4port_3p5ghz.s4p",
            }
            missing = expected - fnames
            assert not missing, f"GET /api/rf/samples missing {missing}; got {fnames}"
            return f"All 3 Touchstone samples listed: {sorted(fnames)}"

        runner.check("3-Touchstone", "list_s1p_s2p_s4p_samples", _check_rf_samples_three)

        sample_analyses: dict[str, dict[str, Any]] = {}

        def _analyze_sample(sample_name: str) -> dict[str, Any]:
            r_s = client.get(f"/api/rf/sample/{sample_name}", headers=pro_headers)
            assert r_s.status_code == 200, f"GET /api/rf/sample/{sample_name} failed: {r_s.text}"
            sdata = r_s.json()
            assert sdata.get("content", "").strip(), f"Empty sample content for {sample_name}"

            r_a = client.post(
                "/api/rf/analyze",
                json={"filename": sdata["filename"], "content": sdata["content"]},
                headers=pro_headers,
            )
            assert r_a.status_code == 200, f"POST /api/rf/analyze failed for {sample_name}: {r_a.text}"
            analysis = r_a.json()
            created_analysis_ids.add(analysis["analysis_id"])
            return analysis

        def _check_s1p() -> str:
            a = _analyze_sample("patch_2p4ghz_mismatched.s1p")
            sample_analyses["s1p"] = a
            assert a["n_ports"] == 1, a["n_ports"]
            k = a["kpis"]
            lm = a["l_match"]
            assert k["f0_ghz"] > 0 and k["min_s11_db"] < 0, k
            assert k["vswr_at_f0"] >= 1.0 and k["bw_10db_mhz"] >= 0.0 and k["z_in_real_ohm"] > 0, k
            assert lm["matched_s11_db_at_f0"] < -20.0, lm
            return (
                f"n_ports=1, f0={k['f0_ghz']:.3f} GHz, S11={k['min_s11_db']:.2f}->{lm['matched_s11_db_at_f0']:.1f} dB, "
                f"VSWR={k['vswr_at_f0']:.2f}, BW={k['bw_10db_mhz']:.1f} MHz, Zin_re={k['z_in_real_ohm']:.1f} Ohm"
            )

        runner.check("3-Touchstone", "analyze_s1p_kpis_and_lmatch", _check_s1p)

        def _check_s2p() -> str:
            a = _analyze_sample("mimo_3p5ghz_2port.s2p")
            sample_analyses["s2p"] = a
            assert a["n_ports"] == 2, a["n_ports"]
            k = a["kpis"]
            assert isinstance(k.get("ecc_at_f0"), (int, float)) and 0.0 <= k["ecc_at_f0"] <= 1.0, k
            assert isinstance(k.get("dg_at_f0_db"), (int, float)) and k["dg_at_f0_db"] > 9.0, k
            assert isinstance(k.get("isolation_at_f0_db"), (int, float)) and k["isolation_at_f0_db"] > 0, k
            return (
                f"n_ports=2, f0={k['f0_ghz']:.3f} GHz, iso={k['isolation_at_f0_db']:.2f} dB, "
                f"ECC={k['ecc_at_f0']:.5f}, DG={k['dg_at_f0_db']:.3f} dB"
            )

        runner.check("3-Touchstone", "analyze_s2p_mimo_ecc_dg", _check_s2p)

        def _check_s4p() -> str:
            a = _analyze_sample("mimo_4port_3p5ghz.s4p")
            sample_analyses["s4p"] = a
            assert a["n_ports"] == 4, a["n_ports"]
            sw = a["sweeps"]
            n_pts = len(sw["freqs_ghz"])
            assert n_pts >= 20, f"Too few sweep points: {n_pts}"
            for key in ("s11_db", "s21_db", "s31_db", "s41_db"):
                arr = sw.get(key)
                assert isinstance(arr, list) and len(arr) == n_pts, f"Invalid sweep {key}"
            k = a["kpis"]
            lm = a["l_match"]
            assert isinstance(k.get("ecc_at_f0"), (int, float)) and 0.0 <= k["ecc_at_f0"] < 0.05, k
            assert isinstance(k.get("dg_at_f0_db"), (int, float)) and k["dg_at_f0_db"] > 9.5, k
            assert isinstance(k.get("max_ecc_at_f0"), (int, float)) and 0.0 <= k["max_ecc_at_f0"] < 0.05, k
            assert isinstance(k.get("min_dg_at_f0_db"), (int, float)) and k["min_dg_at_f0_db"] > 9.5, k
            pairs = k.get("mimo_pairs") or []
            assert len(pairs) == 3, f"Expected 3 mimo_pairs, got {pairs}"
            assert {p["pair"] for p in pairs} == {"1-2", "1-3", "1-4"}, pairs
            assert lm["matched_s11_db_at_f0"] < -20.0, lm
            return (
                f"n_ports=4 ({n_pts} pts), S11={k['min_s11_db']:.2f}->{lm['matched_s11_db_at_f0']:.1f} dB, "
                f"max_ECC={k['max_ecc_at_f0']:.5f}, min_DG={k['min_dg_at_f0_db']:.4f} dB, 3 mimo_pairs"
            )

        runner.check("3-Touchstone", "analyze_s4p_mimo_4port_ecc_dg_lmatch", _check_s4p)

        def _check_rf_python_script_export() -> str:
            a4 = sample_analyses.get("s4p") or sample_analyses.get("s1p")
            assert a4 is not None, "No analyzed Touchstone available for script export"
            aid = a4["analysis_id"]

            r_post = client.post(f"/api/rf/script/{aid}", headers=pro_headers)
            assert r_post.status_code == 200, r_post.text
            pdata = r_post.json()
            assert pdata["filename"].endswith(".py") and pdata["size_bytes"] > 500, pdata
            ast.parse(pdata["code"], filename=pdata["filename"])

            r_dl = client.get(f"/api/rf/script/{aid}/download", headers=pro_headers)
            assert r_dl.status_code == 200, r_dl.text
            disp = r_dl.headers.get("content-disposition", "")
            assert "attachment" in disp.lower(), f"Missing attachment header: {disp!r}"
            py_src = r_dl.content.decode("utf-8")
            tree = ast.parse(py_src, filename=pdata["filename"])
            assert "#09090B" in py_src and "#F5C518" in py_src, "Exported script missing Obsidian & Gold palette"
            return (
                f"POST & GET /api/rf/script/{aid}/download -> 200 OK ({len(r_dl.content)}B, "
                f"attachment, ast.parse OK with {len(tree.body)} nodes)"
            )

        runner.check("3-Touchstone", "python_postprocessing_script_export", _check_rf_python_script_export)

        # =====================================================================
        # PILLAR 4: Projects CRUD + Linking + ZIP Export + Supabase & Fallback
        # =====================================================================
        def _check_projects_crud_link_zip_local() -> str:
            # Create
            r_c = client.post(
                "/api/projects",
                json={
                    "name": "5G MIMO n78 QA Array",
                    "description": "4-port sub-6 GHz MIMO array",
                    "substrate": "Rogers RO4350B",
                    "target_band": "3.5 GHz (5G n78)",
                    "solver": "Ansys HFSS",
                    "instructions": "Target |S11| <= -10 dB and ECC < 0.05",
                },
            )
            assert r_c.status_code == 200, r_c.text
            proj = r_c.json()
            pid = proj["id"]

            # List (local fallback)
            r_l = client.get("/api/projects")
            assert r_l.status_code == 200, r_l.text
            ldata = r_l.json()
            assert ldata["storage_backend"] == "local", ldata
            assert any(p["id"] == pid for p in ldata["projects"]), ldata

            # Update (rename + update substrate & target_band)
            r_u = client.put(
                f"/api/projects/{pid}",
                json={
                    "name": "5G MIMO n78 QA Array v2",
                    "substrate": "Rogers RT/duroid 5880",
                    "target_band": "3.3-3.8 GHz n78",
                },
            )
            assert r_u.status_code == 200, r_u.text
            uproj = r_u.json()
            assert uproj["name"] == "5G MIMO n78 QA Array v2"
            assert uproj["substrate"] == "Rogers RT/duroid 5880"
            assert uproj["target_band"] == "3.3-3.8 GHz n78"

            # Link thread, scan, and script
            r_lt = client.post(
                f"/api/projects/{pid}/link",
                json={"item_type": "thread", "item": {"slug": "te10_rectangular_waveguide_mode", "title": "TE10 Waveguide"}},
            )
            assert r_lt.status_code == 200 and len(r_lt.json()["threads"]) == 1, r_lt.text

            scan_id = (sample_analyses.get("s4p") or {}).get("analysis_id", "qa_scan_001")
            r_ls = client.post(
                f"/api/projects/{pid}/link",
                json={"item_type": "scan", "item": {"analysis_id": scan_id, "filename": "mimo_4port_3p5ghz.s4p"}},
            )
            assert r_ls.status_code == 200 and len(r_ls.json()["scans"]) == 1, r_ls.text

            r_lsc = client.post(
                f"/api/projects/{pid}/link",
                json={
                    "item_type": "script",
                    "item": {
                        "run_id": "qa_inline_script_1",
                        "filename": "qa_helper.py",
                        "content": "print('rf studio qa')\n",
                    },
                },
            )
            assert r_lsc.status_code == 200 and len(r_lsc.json()["scripts"]) == 1, r_lsc.text

            # Export ZIP
            r_zip = client.get(f"/api/projects/{pid}/export-zip")
            assert r_zip.status_code == 200, r_zip.text
            disp = r_zip.headers.get("content-disposition", "")
            assert "attachment" in disp.lower(), f"Missing attachment header on ZIP: {disp!r}"
            with zipfile.ZipFile(io.BytesIO(r_zip.content), mode="r") as zf:
                names = set(zf.namelist())
                assert "README.md" in names and "project_spec.json" in names, f"ZIP missing core files: {names}"
                spec = json.loads(zf.read("project_spec.json").decode("utf-8"))
                assert spec["name"] == "5G MIMO n78 QA Array v2", spec
                readme = zf.read("README.md").decode("utf-8")
                assert "Rogers RT/duroid 5880" in readme, readme

            # Delete -> 404
            r_del = client.delete(f"/api/projects/{pid}")
            assert r_del.status_code == 200 and r_del.json()["deleted"] is True, r_del.text
            r_404 = client.get(f"/api/projects/{pid}")
            assert r_404.status_code == 404, f"Expected 404 after delete, got {r_404.status_code}"
            return f"Local CRUD + 3 links + ZIP ({len(names)} entries: README.md, project_spec.json, ...) + DELETE->404"

        runner.check("4-Projects", "crud_link_zip_local_fallback", _check_projects_crud_link_zip_local)

        def _check_projects_supabase_sync() -> str:
            os.environ["SUPABASE_URL"] = supa_url
            os.environ["SUPABASE_KEY"] = TEST_SUPA_KEY
            cloud_mod.clear_schema_cache()
            try:
                r_c = client.post(
                    "/api/projects",
                    json={
                        "name": "Cloud Synced X-Band Waveguide",
                        "substrate": "Air WR-90",
                        "target_band": "8.2-12.4 GHz",
                        "solver": "Ansys HFSS",
                    },
                )
                assert r_c.status_code == 200, r_c.text
                pid = r_c.json()["id"]
                assert any(row.get("project_id") == pid for row in supa_state.tables["projects"]), (
                    supa_state.tables["projects"]
                )

                # Wipe local projects.json and prove GET /api/projects loads from Supabase
                proj_json = WORKSPACES_DIR / "projects.json"
                if proj_json.is_file():
                    proj_json.unlink()

                r_l = client.get("/api/projects")
                assert r_l.status_code == 200, r_l.text
                ldata = r_l.json()
                assert ldata["storage_backend"] == "supabase", ldata
                assert any(p["id"] == pid for p in ldata["projects"]), ldata

                # Update syncs PATCH to Supabase
                r_u = client.put(f"/api/projects/{pid}", json={"name": "Cloud Synced X-Band v2"})
                assert r_u.status_code == 200, r_u.text
                supa_row = next(r for r in supa_state.tables["projects"] if r.get("project_id") == pid)
                assert supa_row["name"] == "Cloud Synced X-Band v2", supa_row

                # Delete syncs DELETE to Supabase
                r_d = client.delete(f"/api/projects/{pid}")
                assert r_d.status_code == 200, r_d.text
                assert not any(r.get("project_id") == pid for r in supa_state.tables["projects"])
                assert client.get(f"/api/projects/{pid}").status_code == 404
                return f"Supabase projects INSERT, restart-recovery SELECT, PATCH, DELETE verified ({pid})"
            finally:
                os.environ["SUPABASE_URL"] = ""
                os.environ["SUPABASE_KEY"] = ""
                cloud_mod.clear_schema_cache()

        runner.check("4-Projects", "supabase_projects_sync", _check_projects_supabase_sync)

        # =====================================================================
        # PILLAR 5: Skills Hub (5 Built-ins + Toggle) & Custom Skills CRUD
        # =====================================================================
        def _check_skills_5_builtins_and_toggle() -> str:
            r = client.get("/api/skills", headers=pro_headers)
            assert r.status_code == 200, r.text
            data = r.json()
            ids = {s["id"] for s in data.get("skills", [])}
            expected = {
                "hfss_pyaedt",
                "deep_research",
                "pyaedt_wizard",
                "touchstone_postproc",
                "smith_lmatch_stub",
            }
            missing = expected - ids
            assert not missing, f"GET /api/skills missing built-in skills: {missing}; got {ids}"

            # Toggle disable & re-enable
            r_off = client.post("/api/skills/pyaedt_wizard/toggle", json={"enabled": False})
            assert r_off.status_code == 200 and r_off.json()["enabled"] is False, r_off.text
            r_chk1 = client.get("/api/skills", headers=pro_headers).json()
            wiz1 = next(s for s in r_chk1["skills"] if s["id"] == "pyaedt_wizard")
            assert wiz1["enabled"] is False, wiz1

            r_on = client.post("/api/skills/pyaedt_wizard/toggle", json={"enabled": True})
            assert r_on.status_code == 200 and r_on.json()["enabled"] is True, r_on.text
            r_chk2 = client.get("/api/skills", headers=pro_headers).json()
            wiz2 = next(s for s in r_chk2["skills"] if s["id"] == "pyaedt_wizard")
            assert wiz2["enabled"] is True, wiz2
            return f"All 5 built-in skills listed ({sorted(ids)}) & toggle off/on verified"

        runner.check("5-Skills", "list_5_builtins_and_toggle", _check_skills_5_builtins_and_toggle)

        def _check_run_new_builtin_skills() -> str:
            checked: list[str] = []
            for skill_id, query in (
                ("pyaedt_wizard", "Verify Ansys HFSS 2024.2 wave port & radiation boundary at 3.5 GHz"),
                ("touchstone_postproc", "Post-process 4-port 3.5 GHz MIMO .s4p file for ECC and DG"),
                ("smith_lmatch_stub", "Match 28 + j18 ohm antenna load to 50 ohm at 2.45 GHz on Rogers 5880"),
            ):
                r_run = client.post(
                    "/api/skills/run",
                    json={"skill_id": skill_id, "query": query},
                    headers=pro_headers,
                )
                assert r_run.status_code == 200, f"{skill_id} failed: {r_run.text}"
                rdata = r_run.json()
                run_id = rdata["run_id"]
                created_skill_run_ids.add(run_id)
                dl_url = rdata.get("download_url")
                assert dl_url, f"{skill_id} missing download_url"

                r_dl = client.get(dl_url, headers=pro_headers)
                assert r_dl.status_code == 200, f"GET {dl_url} returned {r_dl.status_code}"
                disp = r_dl.headers.get("content-disposition", "")
                assert "attachment" in disp.lower(), f"Missing attachment header for {skill_id}: {disp!r}"
                py_text = r_dl.content.decode("utf-8")
                ast.parse(py_text, filename=rdata.get("artifact_filename") or f"{skill_id}.py")
                checked.append(f"{skill_id}({len(r_dl.content)}B)")
            return "Executed & ast.parse()-verified .py downloads: " + ", ".join(checked)

        runner.check("5-Skills", "run_new_builtin_skills_ast_valid", _check_run_new_builtin_skills)

        def _check_custom_skill_crud_and_run_local() -> str:
            # Create
            r_c = client.post(
                "/api/skills/custom",
                json={
                    "name": "Microstrip Hairpin Filter Advisor",
                    "description": "Synthesizes coupled hairpin bandpass filter notes.",
                    "trigger_keywords": ["hairpin", "bandpass", "filter"],
                    "system_instructions": "Always specify fractional bandwidth, ripple in dB, and Rogers RO4350B loss tangent.",
                    "enabled": True,
                },
            )
            assert r_c.status_code == 200, r_c.text
            cs = r_c.json()
            sid = cs["id"]

            # List
            r_l = client.get("/api/skills", headers=pro_headers)
            assert r_l.status_code == 200, r_l.text
            assert any(item["id"] == sid for item in r_l.json().get("custom_skills", [])), r_l.json()

            # Update
            r_u = client.put(
                f"/api/skills/custom/{sid}",
                json={
                    "name": "Microstrip Hairpin Filter Advisor v2",
                    "trigger_keywords": ["hairpin", "chebyshev", "bandpass"],
                },
            )
            assert r_u.status_code == 200, r_u.text
            assert r_u.json()["name"] == "Microstrip Hairpin Filter Advisor v2"
            assert "chebyshev" in r_u.json()["trigger_keywords"]

            # Execute custom skill via POST /api/skills/run
            r_run = client.post(
                "/api/skills/run",
                json={"skill_id": sid, "query": "Design a 3.5 GHz 5th-order Chebyshev hairpin filter"},
                headers=pro_headers,
            )
            assert r_run.status_code == 200, r_run.text
            rdata = r_run.json()
            created_skill_run_ids.add(rdata["run_id"])
            assert rdata["skill_id"] == sid and rdata["markdown"].strip(), rdata
            assert rdata.get("download_url"), rdata

            r_dl = client.get(rdata["download_url"], headers=pro_headers)
            assert r_dl.status_code == 200 and len(r_dl.content) > 50, r_dl.status_code

            # Delete
            r_d = client.delete(f"/api/skills/custom/{sid}")
            assert r_d.status_code == 200 and r_d.json()["deleted"] is True, r_d.text
            r_l2 = client.get("/api/skills", headers=pro_headers).json()
            assert not any(item["id"] == sid for item in r_l2.get("custom_skills", []))
            assert client.delete(f"/api/skills/custom/{sid}").status_code == 404
            return f"Custom skill local CRUD + execution ({sid}) + artifact download + DELETE->404 verified"

        runner.check("5-Skills", "custom_skill_crud_and_run_local", _check_custom_skill_crud_and_run_local)

        def _check_custom_skills_supabase_sync() -> str:
            os.environ["SUPABASE_URL"] = supa_url
            os.environ["SUPABASE_KEY"] = TEST_SUPA_KEY
            cloud_mod.clear_schema_cache()
            try:
                r_c = client.post(
                    "/api/skills/custom",
                    json={
                        "name": "Cloud Phased Array Grating Lobe Checker",
                        "description": "Checks element spacing d/lambda for scan angles.",
                        "trigger_keywords": ["phased array", "grating lobe"],
                        "system_instructions": "Compute max scan angle before grating lobes enter visible space.",
                    },
                )
                assert r_c.status_code == 200, r_c.text
                sid = r_c.json()["id"]
                assert any(row.get("skill_id") == sid for row in supa_state.tables["custom_skills"]), (
                    supa_state.tables["custom_skills"]
                )

                # Wipe local custom_skills.json and verify reload from Supabase
                cs_json = WORKSPACES_DIR / "custom_skills.json"
                if cs_json.is_file():
                    cs_json.unlink()

                r_l = client.get("/api/skills", headers=pro_headers)
                assert r_l.status_code == 200, r_l.text
                assert any(item["id"] == sid for item in r_l.json().get("custom_skills", [])), r_l.json()

                # Update syncs PATCH
                r_u = client.put(f"/api/skills/custom/{sid}", json={"name": "Cloud Grating Lobe Checker v2"})
                assert r_u.status_code == 200, r_u.text
                supa_row = next(r for r in supa_state.tables["custom_skills"] if r.get("skill_id") == sid)
                assert supa_row["name"] == "Cloud Grating Lobe Checker v2", supa_row

                # Delete syncs DELETE
                r_d = client.delete(f"/api/skills/custom/{sid}")
                assert r_d.status_code == 200, r_d.text
                assert not any(r.get("skill_id") == sid for r in supa_state.tables["custom_skills"])
                return f"Supabase custom_skills INSERT, restart-recovery SELECT, PATCH, DELETE verified ({sid})"
            finally:
                os.environ["SUPABASE_URL"] = ""
                os.environ["SUPABASE_KEY"] = ""
                cloud_mod.clear_schema_cache()

        runner.check("5-Skills", "supabase_custom_skills_sync", _check_custom_skills_supabase_sync)

        # =====================================================================
        # PILLAR 6: Plugins & Connectors
        # =====================================================================
        def _check_plugins_list_and_secret_masking() -> str:
            r = client.get("/api/plugins")
            assert r.status_code == 200, r.text
            plugins = r.json().get("plugins") or []
            ids = {p["id"] for p in plugins}
            expected = {
                "hfss_pyaedt_bridge",
                "touchstone_vna_importer",
                "github_oss_exporter",
                "supabase_cloud_sync",
                "custom_webhook_mcp",
            }
            missing = expected - ids
            assert not missing, f"GET /api/plugins missing {missing}; got {ids}"

            # Update custom_webhook_mcp with endpoint_url + secret auth_token
            r_put = client.put(
                "/api/plugins/custom_webhook_mcp",
                json={
                    "enabled": True,
                    "config": {
                        "endpoint_url": "https://rf-lab.example.com/mcp",
                        "auth_token": TEST_WEBHOOK_SECRET,
                        "protocol": "mcp",
                    },
                },
            )
            assert r_put.status_code == 200, r_put.text
            assert TEST_WEBHOOK_SECRET not in r_put.text, "Secret auth_token leaked in PUT response!"
            put_cfg = r_put.json()["config"]
            assert put_cfg["auth_token"] == "" and put_cfg["has_auth_token"] is True, put_cfg

            # Verify GET /api/plugins masks auth_token and reports has_auth_token == True
            r_get = client.get("/api/plugins")
            assert r_get.status_code == 200, r_get.text
            assert TEST_WEBHOOK_SECRET not in r_get.text, "Secret auth_token leaked in GET /api/plugins!"
            hook = next(p for p in r_get.json()["plugins"] if p["id"] == "custom_webhook_mcp")
            assert hook["config"]["auth_token"] == "", hook
            assert hook["config"]["has_auth_token"] is True, hook
            assert hook["config"]["endpoint_url"] == "https://rf-lab.example.com/mcp", hook
            return f"All 5 plugins listed; custom_webhook_mcp masked auth_token='' & has_auth_token=True"

        runner.check("6-Plugins", "list_5_plugins_and_secret_masking", _check_plugins_list_and_secret_masking)

        def _check_webhook_test_endpoint() -> str:
            r_test = client.post("/api/plugins/custom-webhook/test")
            assert r_test.status_code == 200, r_test.text
            assert TEST_WEBHOOK_SECRET not in r_test.text, "Secret leaked in webhook test response!"
            tdata = r_test.json()
            is_ok = bool(tdata.get("ok") if "ok" in tdata else tdata.get("valid"))
            assert is_ok is True, f"Expected valid/ok webhook check to be True, got {tdata}"
            assert tdata.get("ready") is True and tdata.get("has_auth_token") is True, tdata
            return (
                f"POST /api/plugins/custom-webhook/test -> 200 OK "
                f"(valid={tdata.get('valid')}, ready={tdata.get('ready')}, ok_key={'ok' in tdata}, host={tdata.get('host')})"
            )

        runner.check("6-Plugins", "custom_webhook_test", _check_webhook_test_endpoint)

        def _check_hfss_bridge_script_download() -> str:
            r = client.get("/api/plugins/hfss-bridge/script")
            assert r.status_code == 200, r.text
            disp = r.headers.get("content-disposition", "")
            assert "attachment" in disp.lower(), f"Missing attachment header: {disp!r}"
            src = r.content.decode("utf-8")
            tree = ast.parse(src, filename="hfss_pyaedt_local_bridge.py")
            assert "Hfss" in src and "export_touchstone" in src, "Bridge script missing PyAEDT Hfss references"
            return f"GET /api/plugins/hfss-bridge/script -> 200 OK ({len(r.content)}B, attachment, ast.parse OK with {len(tree.body)} nodes)"

        runner.check("6-Plugins", "hfss_bridge_script_ast_valid", _check_hfss_bridge_script_download)

    finally:
        openai_httpd.shutdown()
        openai_httpd.server_close()
        supa_httpd.shutdown()
        supa_httpd.server_close()

        model_router.OPENAI_API_URL = saved_openai_url
        for key, val in saved_env.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val
        cloud_mod.clear_schema_cache()

        # Clean up created topic bundles
        for slug in created_slugs:
            if slug not in pre_outputs:
                shutil.rmtree(OUTPUTS_DIR / slug, ignore_errors=True)

        # Clean up created RF analysis artifacts
        if RF_ANALYSES_DIR.is_dir():
            for child in list(RF_ANALYSES_DIR.iterdir()):
                if child.name not in pre_rf_files:
                    if child.is_file():
                        child.unlink(missing_ok=True)
                    elif child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
        for aid in created_analysis_ids:
            server_mod._RF_ANALYSES.pop(aid, None)

        # Clean up created skill run artifacts
        if SKILL_RUNS_DIR.is_dir():
            for child in list(SKILL_RUNS_DIR.iterdir()):
                if child.name not in pre_skill_dirs:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    elif child.is_file():
                        child.unlink(missing_ok=True)
        for rid in created_skill_run_ids:
            server_mod._SKILL_RUNS.pop(rid, None)

        # Restore outputs/_workspaces
        if WORKSPACES_DIR.exists():
            shutil.rmtree(WORKSPACES_DIR, ignore_errors=True)
        if had_workspaces and workspaces_backup is not None:
            shutil.copytree(workspaces_backup / "_workspaces", WORKSPACES_DIR)
        if workspaces_backup is not None:
            shutil.rmtree(workspaces_backup, ignore_errors=True)

        # Restore outputs/_billing
        if BILLING_DIR.exists():
            shutil.rmtree(BILLING_DIR, ignore_errors=True)
        if had_billing and billing_backup is not None:
            shutil.copytree(billing_backup / "_billing", BILLING_DIR)
        if billing_backup is not None:
            shutil.rmtree(billing_backup, ignore_errors=True)

    total = len(runner.results)
    passed_count = sum(1 for r in runner.results if r.passed)
    failed = [r for r in runner.results if not r.passed]

    print("=" * 78, flush=True)
    if failed:
        print(f"UPGRADE QA VERIFICATION FAILED: {passed_count}/{total} checks passed ({len(failed)} failed)", flush=True)
        for item in failed:
            print(f"  [FAIL] [{item.section}] {item.name}: {item.detail}", flush=True)
        print("=" * 78, flush=True)
        return 1

    print(f"UPGRADE QA VERIFICATION PASSED: {passed_count}/{total} checks passed (100%)", flush=True)
    print("=" * 78, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run_upgrade_suite())
