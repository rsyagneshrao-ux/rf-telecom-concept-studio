#!/usr/bin/env python3
"""Comprehensive Adversarial QA & Launch-Readiness Audit Suite (`04_qa/audit_report.py`).

Exercises all 4 domains of RF & Telecom Concept Studio adversarially:
1. Dynamic AI Brain & Intent Router (`01_explainer/`):
   - 5 novel non-preset RF prompts + `lint_rf_units_and_notation` + distinct quantitative offline synthesis + fast-chat no-auto-export
   - `analyze_prompt_intent` across concept_teaching, artifact_export, touchstone_analysis, pyaedt_hfss + zero false positives
   - Mocked OpenAI (`gpt-4o`, `o3-mini`) & Gemini live calls + HTTP 401 (`invalid_key`), 429 (`rate_limited`),
     empty (`provider_error`), and timeout (`network_error`) error surfacing via both `route_chat` & `POST /api/chat`
2. Touchstone Edge Cases & PyAEDT/Guided Skills (`07_rf_analyzer/` & `08_skills/`):
   - `.s1p`, `.s2p`, `.s4p` built-in samples + 1-point, exact 50 Ohm, open/short, dual-port non-passive,
     zero coupling, Hz/kHz units, RI/MA/DB formats -> `math.isfinite()` & strict `json.dumps(..., allow_nan=False)`
   - Malformed / empty / NaN / Inf / f<=0 / truncated Touchstone uploads -> HTTP 400 (never 500)
   - All 5 built-in skills (`hfss_pyaedt`, `deep_research`, `pyaedt_wizard`, `touchstone_postproc`, `smith_lmatch_stub`)
     including 5.8 GHz RO4350B & 50 Ohm load -> `ast.parse()`, `ansys.aedt.core`, guided checklists (`len >= 4`)
3. Server, Billing, Workspaces & Supabase Adversarial Tests (`05_web_app/` & `06_storage/`):
   - Empty/whitespace prompts, null-byte payloads, path traversal, oversized slug, malformed JSON -> 400/404/422 (never 500)
   - Unauthorized `/admin`, wrong password, invalid/expired/malformed Pro codes, duplicate UTR,
     student plan without proof, invalid proof magic bytes
   - Mocked Supabase HTTP server verifying dual `apikey` + `Authorization: Bearer` headers, HTTP 403/42501 RLS denial,
     HTTP 404/PGRST205 missing table graceful local fallback, and simulated server restart recovery
4. UI/UX Static Verification (`05_web_app/static/`):
   - `<textarea id="promptInput"` + `Shift+Enter`, `cancelAllAnimationLoops` / `pauseMotionFrame`,
     `surfaceAiErrorIfAny` / `#errorBanner`, zero `https?://`, `/favicon.ico` & `/static/assets/logo.png` PNG bytes,
     `tokens.css` before `styles.css`, and `#wsProjects` / `#wsSkills` / `#wsPlugins` / `#wsDesign`

Cleans up ALL temporary test bundles, RF analyses, skill runs, workspaces, and billing records in `finally:`.
100% Python 3.11+ compatible.
"""

from __future__ import annotations

import ast
import base64
import importlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import types
import urllib.parse
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

QA_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = QA_DIR.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
BILLING_DIR = OUTPUTS_DIR / "_billing"
WORKSPACES_DIR = OUTPUTS_DIR / "_workspaces"
RF_ANALYSES_DIR = OUTPUTS_DIR / "_rf_analyses"
SKILL_RUNS_DIR = OUTPUTS_DIR / "_skill_runs"
STATIC_DIR = PROJECT_ROOT / "05_web_app" / "static"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

URL_RE = re.compile(r"https?://", re.IGNORECASE)
RFPRO_RE = re.compile(r"^RFPRO-[A-Z0-9]{4}-[A-Z0-9]{4}$")
TINY_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
FORBIDDEN_AUTO_ARTIFACTS = (
    "study_guide.pdf",
    "study_guide.docx",
    "motion_clip.mp4",
    "motion_clip.gif",
    "cue_cards.csv",
)

TEST_OPENAI_KEY = "sk-audit-test-openai-key-987654"
TEST_GEMINI_KEY = "AIzaSyAuditTestGeminiKey1234567890"
TEST_SUPA_KEY = "sb_secret_audit_key_0987654321"
TEST_ADMIN_PW = "audit-admin-secret-pw"

NOVEL_RF_PROMPTS: list[tuple[str, tuple[str, ...]]] = [
    (
        "Design a 5.8 GHz inset-fed patch on Rogers RO4350B",
        ("5.8", "RO4350B"),
    ),
    (
        "Explain Wilkinson power divider odd/even mode analysis",
        ("70.7", "100"),
    ),
    (
        "Why is my HFSS lumped port showing negative S11?",
        ("S11", "dB"),
    ),
    (
        "Calculate a 28 GHz 5G mmWave backhaul link budget over 1.2 km",
        ("28", "1.2", "122.9"),
    ),
    (
        "How do EBG metamaterial cells suppress surface waves in patch arrays?",
        ("EBG", "surface"),
    ),
]


def _configure_utf8_console() -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


@dataclass
class AuditCheck:
    domain: str
    name: str
    passed: bool
    detail: str


class AuditRunner:
    def __init__(self) -> None:
        self.results: list[AuditCheck] = []

    def check(self, domain: str, name: str, fn: Any) -> Any:
        try:
            out = fn()
            if isinstance(out, tuple) and len(out) == 2 and isinstance(out[0], str):
                detail, payload = out
            else:
                detail, payload = str(out), out
            self.results.append(AuditCheck(domain=domain, name=name, passed=True, detail=detail))
            print(f"[PASS] [{domain}] {name}: {detail}", flush=True)
            return payload
        except Exception as exc:
            msg = f"{type(exc).__name__}: {exc}"
            self.results.append(AuditCheck(domain=domain, name=name, passed=False, detail=msg))
            print(f"[FAIL] [{domain}] {name}: {msg}", flush=True)
            return None


def _assert_all_finite(obj: Any, path: str = "root") -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        assert math.isfinite(float(obj)), f"Non-finite numeric value at {path}: {obj!r}"
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            _assert_all_finite(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            _assert_all_finite(item, f"{path}[{idx}]")


def _build_multipart(
    fields: dict[str, str],
    file_part: tuple[str, str, str, bytes] | None = None,
) -> tuple[str, bytes]:
    boundary = "----RFAuditBoundary555"
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\n".encode("ascii"))
        parts.append(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        parts.append(v.encode("utf-8") + b"\r\n")
    if file_part is not None:
        field_name, filename, content_type, data = file_part
        parts.append(f"--{boundary}\r\n".encode("ascii"))
        parts.append(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode("utf-8")
        )
        parts.append(f"Content-Type: {content_type}\r\n\r\n".encode("ascii"))
        parts.append(data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode("ascii"))
    return f"multipart/form-data; boundary={boundary}", b"".join(parts)


# ---------------------------------------------------------------------------
# In-Process Mock OpenAI HTTP Server (with switchable error modes)
# ---------------------------------------------------------------------------


class MockOpenAIState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.behavior = "ok"  # ok | 401 | 429 | empty
        self.requests: list[dict[str, Any]] = []


def _make_openai_handler(state: MockOpenAIState) -> type[BaseHTTPRequestHandler]:
    class OpenAIHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            del format, args

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            payload = json.loads(raw.decode("utf-8"))
            auth = self.headers.get("Authorization") or ""

            with state.lock:
                behavior = state.behavior
                state.requests.append({"path": self.path, "auth": auth, "payload": payload})

            if behavior == "401":
                self._send_json(401, {"error": {"message": "Incorrect API key provided", "code": "invalid_api_key"}})
                return
            if behavior == "429":
                self._send_json(429, {"error": {"message": "Rate limit reached for requests", "code": "rate_limit_exceeded"}})
                return
            if behavior == "empty":
                self._send_json(
                    200,
                    {
                        "id": "chatcmpl-empty",
                        "choices": [{"index": 0, "message": {"role": "assistant", "content": "   "}}],
                    },
                )
                return

            model = str(payload.get("model") or "gpt-4o-mini")
            msgs = payload.get("messages") or []
            user_prompt = ""
            for m in reversed(msgs):
                if m.get("role") == "user":
                    user_prompt = str(m.get("content") or "")
                    break
            snippet = " ".join(user_prompt.split())
            content = (
                f"### Dynamic Live OpenAI ({model})\n\n"
                f"Tailored RF analysis for query: `{snippet}`.\n"
                "Matched $Z_0 = 50\\,\\Omega$ with $|S_{11}| < -15\\text{ dB}$."
            )
            self._send_json(
                200,
                {
                    "id": f"chatcmpl-audit-{uuid.uuid4().hex[:8]}",
                    "object": "chat.completion",
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": content,
                                "reasoning_content": f"Verified RF parameters for {model}.",
                            },
                            "finish_reason": "stop",
                        }
                    ],
                },
            )

    return OpenAIHandler


# ---------------------------------------------------------------------------
# In-Process Mock Supabase Server (Headers + RLS 403 + PGRST205 404 + Restart)
# ---------------------------------------------------------------------------


class MockSupabaseAuditState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.mode = "normal"  # normal | rls_403 | missing_table_404
        self.auth_header_checks: list[tuple[str, bool]] = []
        self.tables: dict[str, list[dict[str, Any]]] = {
            "payment_requests": [],
            "pro_codes": [],
            "study_concepts": [],
            "projects": [],
            "custom_skills": [],
        }
        self.table_columns: dict[str, dict[str, dict[str, Any]]] = {
            "payment_requests": {
                "id": {"type": "string", "format": "uuid", "default": "gen_random_uuid()"},
                "email": {"type": "string", "format": "text"},
                "plan_type": {"type": "string", "format": "text"},
                "amount_inr": {"type": "integer", "format": "integer"},
                "utr": {"type": "string", "format": "text"},
                "proof_path": {"type": "string", "format": "text"},
                "status": {"type": "string", "format": "text", "default": "pending"},
                "access_code": {"type": "string", "format": "text"},
                "reject_reason": {"type": "string", "format": "text"},
                "created_at": {"type": "string", "format": "timestamp with time zone"},
                "reviewed_at": {"type": "string", "format": "timestamp with time zone"},
            },
            "pro_codes": {
                "id": {"type": "string", "format": "uuid", "default": "gen_random_uuid()"},
                "code": {"type": "string", "format": "text"},
                "plan_type": {"type": "string", "format": "text"},
                "email": {"type": "string", "format": "text"},
                "payment_request_id": {"type": "string", "format": "uuid"},
                "active": {"type": "boolean", "format": "boolean", "default": True},
                "expires_at": {"type": "string", "format": "timestamp with time zone"},
                "redeemed_at": {"type": "string", "format": "timestamp with time zone"},
                "redeem_count": {"type": "integer", "format": "integer", "default": 0},
                "note": {"type": "string", "format": "text"},
                "created_at": {"type": "string", "format": "timestamp with time zone"},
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
                "pdf_url": {"type": "string", "format": "text"},
                "docx_url": {"type": "string", "format": "text"},
                "gif_url": {"type": "string", "format": "text"},
                "artifact_urls": {"type": "object", "format": "jsonb"},
                "created_at": {"type": "string", "format": "timestamp with time zone"},
                "updated_at": {"type": "string", "format": "timestamp with time zone"},
            },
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
        }
        self.buckets: dict[str, dict[str, tuple[bytes, str]]] = {
            "rf-artifacts": {},
            "student-proofs": {},
        }
        self.signed_tokens: dict[str, tuple[str, str]] = {}


def _make_supabase_handler(state: MockSupabaseAuditState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            del format, args

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, status: int, payload: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _check_auth(self, route_label: str) -> bool:
            apikey = self.headers.get("apikey") or ""
            auth = self.headers.get("Authorization") or ""
            ok = apikey == TEST_SUPA_KEY and auth == f"Bearer {TEST_SUPA_KEY}"
            with state.lock:
                state.auth_header_checks.append((route_label, ok))
            return ok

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

        def _check_fault_mode(self, path: str) -> bool:
            with state.lock:
                mode = state.mode
            if not path.startswith("/rest/v1/") or path in ("/rest/v1", "/rest/v1/"):
                return False
            if mode == "rls_403":
                self._send_json(
                    403,
                    {
                        "code": "42501",
                        "message": "new row violates row-level security policy",
                    },
                )
                return True
            if mode == "missing_table_404":
                self._send_json(
                    404,
                    {
                        "code": "PGRST205",
                        "message": "Could not find the table in the schema cache",
                    },
                )
                return True
            return False

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path.startswith("/storage/v1/object/public/"):
                rel = path[len("/storage/v1/object/public/") :]
                bucket, _, obj_path = rel.partition("/")
                with state.lock:
                    item = state.buckets.get(bucket, {}).get(obj_path)
                if item is None:
                    self._send_json(404, {"error": "Not found"})
                    return
                self._send_bytes(200, item[0], item[1])
                return

            if path.startswith("/storage/v1/object/sign/"):
                rel = path[len("/storage/v1/object/sign/") :]
                bucket, _, obj_path = rel.partition("/")
                token = (qs.get("token") or [""])[0]
                with state.lock:
                    mapped = state.signed_tokens.get(token)
                    item = state.buckets.get(bucket, {}).get(obj_path) if mapped == (bucket, obj_path) else None
                if item is None:
                    self._send_json(403, {"error": "Invalid signed token"})
                    return
                self._send_bytes(200, item[0], item[1])
                return

            if not self._check_auth(f"GET {path}"):
                self._send_json(401, {"message": "Unauthorized"})
                return

            if self._check_fault_mode(path):
                return

            if path.startswith("/storage/v1/object/authenticated/") or path.startswith("/storage/v1/object/"):
                prefix = (
                    "/storage/v1/object/authenticated/"
                    if path.startswith("/storage/v1/object/authenticated/")
                    else "/storage/v1/object/"
                )
                rel = path[len(prefix) :]
                bucket, _, obj_path = rel.partition("/")
                with state.lock:
                    item = state.buckets.get(bucket, {}).get(obj_path)
                if item is None:
                    self._send_json(404, {"error": "Not found"})
                    return
                self._send_bytes(200, item[0], item[1])
                return

            if path in ("/rest/v1", "/rest/v1/"):
                defs = {tbl: {"properties": props} for tbl, props in state.table_columns.items()}
                self._send_json(200, {"swagger": "2.0", "definitions": defs})
                return

            if path.startswith("/rest/v1/"):
                table = path[len("/rest/v1/") :].strip("/")
                if table not in state.tables:
                    self._send_json(404, {"code": "PGRST205", "message": f"Table {table} not found"})
                    return
                with state.lock:
                    rows = self._filter_rows(table, qs)
                self._send_json(200, rows)
                return

            self._send_json(404, {"error": f"Unknown GET {path}"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if not self._check_auth(f"POST {path}"):
                self._send_json(401, {"message": "Unauthorized"})
                return
            if self._check_fault_mode(path):
                return
            raw = self._read_body()

            if path.startswith("/storage/v1/object/sign/"):
                rel = path[len("/storage/v1/object/sign/") :]
                bucket, _, obj_path = rel.partition("/")
                with state.lock:
                    if obj_path not in state.buckets.get(bucket, {}):
                        self._send_json(404, {"error": "Object not found"})
                        return
                    token = uuid.uuid4().hex
                    state.signed_tokens[token] = (bucket, obj_path)
                self._send_json(200, {"signedURL": f"/object/sign/{bucket}/{obj_path}?token={token}"})
                return

            if path.startswith("/storage/v1/object/list/"):
                bucket = path[len("/storage/v1/object/list/") :].strip("/")
                with state.lock:
                    objs = state.buckets.get(bucket, {})
                    names = sorted({k.split("/", 1)[0] for k in objs})
                self._send_json(200, [{"name": n} for n in names])
                return

            if path.startswith("/storage/v1/object/"):
                rel = path[len("/storage/v1/object/") :]
                bucket, _, obj_path = rel.partition("/")
                if bucket not in state.buckets:
                    self._send_json(404, {"error": f"Bucket {bucket} not found"})
                    return
                ctype = self.headers.get("Content-Type") or "application/octet-stream"
                with state.lock:
                    state.buckets[bucket][obj_path] = (raw, ctype)
                self._send_json(200, {"Key": f"{bucket}/{obj_path}"})
                return

            if path.startswith("/rest/v1/"):
                table = path[len("/rest/v1/") :].strip("/")
                if table not in state.tables:
                    self._send_json(404, {"code": "PGRST205", "message": f"Table {table} not found"})
                    return
                payload = json.loads(raw.decode("utf-8"))
                allowed_cols = state.table_columns[table]
                for col in payload:
                    if col not in allowed_cols:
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
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            if not self._check_auth(f"PATCH {path}"):
                self._send_json(401, {"message": "Unauthorized"})
                return
            if self._check_fault_mode(path):
                return
            raw = self._read_body()

            if path.startswith("/rest/v1/"):
                table = path[len("/rest/v1/") :].strip("/")
                if table not in state.tables:
                    self._send_json(404, {"code": "PGRST205", "message": f"Table {table} not found"})
                    return
                payload = json.loads(raw.decode("utf-8"))
                with state.lock:
                    matched = self._filter_rows(table, qs)
                    for row in matched:
                        row.update(payload)
                self._send_json(200, matched)
                return

            self._send_json(404, {"error": f"Unknown PATCH {path}"})

    return Handler


def run_audit() -> int:
    _configure_utf8_console()

    from fastapi.testclient import TestClient
    import httpx

    explainer = importlib.import_module("01_explainer.explainer")
    model_router = importlib.import_module("01_explainer.model_router")
    rf_analyzer = importlib.import_module("07_rf_analyzer.touchstone_analyzer")
    skills_pkg = importlib.import_module("08_skills")
    cloud_mod = importlib.import_module("06_storage.cloud_store")
    billing_mod = importlib.import_module("05_web_app.billing_store")
    plans_mod = importlib.import_module("05_web_app.plans")
    server_mod = importlib.import_module("05_web_app.server")

    runner = AuditRunner()

    # Snapshot environment & outputs state for spotless cleanup
    env_keys = (
        "SUPABASE_URL",
        "SUPABASE_KEY",
        "SUPABASE_BUCKET",
        "SUPABASE_PROOFS_BUCKET",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "ADMIN_PASSWORD",
        "OWNER_UPI_ID",
        "DEV_MODE",
    )
    saved_env = {k: os.environ.get(k) for k in env_keys}
    saved_openai_url = model_router.OPENAI_API_URL

    pre_outputs = {p.name for p in OUTPUTS_DIR.iterdir()} if OUTPUTS_DIR.is_dir() else set()
    pre_rf_files = {p.name for p in RF_ANALYSES_DIR.iterdir()} if RF_ANALYSES_DIR.is_dir() else set()
    pre_skill_dirs = {p.name for p in SKILL_RUNS_DIR.iterdir()} if SKILL_RUNS_DIR.is_dir() else set()

    had_billing = BILLING_DIR.is_dir()
    billing_backup: Path | None = None
    if had_billing:
        billing_backup = Path(tempfile.mkdtemp(prefix="rf_audit_billbak_"))
        shutil.copytree(BILLING_DIR, billing_backup / "_billing")

    had_workspaces = WORKSPACES_DIR.is_dir()
    workspaces_backup: Path | None = None
    if had_workspaces:
        workspaces_backup = Path(tempfile.mkdtemp(prefix="rf_audit_wsbak_"))
        shutil.copytree(WORKSPACES_DIR, workspaces_backup / "_workspaces")

    # Start in-process mock OpenAI & Supabase servers
    openai_state = MockOpenAIState()
    openai_httpd = ThreadingHTTPServer(("127.0.0.1", 0), _make_openai_handler(openai_state))
    openai_url = f"http://127.0.0.1:{openai_httpd.server_address[1]}/v1/chat/completions"
    threading.Thread(target=openai_httpd.serve_forever, daemon=True).start()

    supa_state = MockSupabaseAuditState()
    supa_httpd = ThreadingHTTPServer(("127.0.0.1", 0), _make_supabase_handler(supa_state))
    supa_url = f"http://127.0.0.1:{supa_httpd.server_address[1]}"
    threading.Thread(target=supa_httpd.serve_forever, daemon=True).start()

    print("=" * 78, flush=True)
    print("RF & Telecom Concept Studio — Comprehensive Adversarial QA Audit", flush=True)
    print(f"Python: {sys.executable}", flush=True)
    print("=" * 78, flush=True)

    try:
        # Clean deterministic baseline
        os.environ["DEV_MODE"] = "true"
        os.environ["ADMIN_PASSWORD"] = TEST_ADMIN_PW
        os.environ["OWNER_UPI_ID"] = "audit.owner@upi"
        os.environ["SUPABASE_URL"] = ""
        os.environ["SUPABASE_KEY"] = ""
        os.environ["GEMINI_API_KEY"] = ""
        os.environ["OPENAI_API_KEY"] = ""
        os.environ["GROQ_API_KEY"] = ""
        os.environ["OPENROUTER_API_KEY"] = ""
        plans_mod.set_dev_tier("pro")
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        if BILLING_DIR.exists():
            shutil.rmtree(BILLING_DIR, ignore_errors=True)
        if WORKSPACES_DIR.exists():
            shutil.rmtree(WORKSPACES_DIR, ignore_errors=True)

        client = TestClient(server_mod.app)
        pro_hdrs = {"X-Studio-Tier": "pro"}

        # =====================================================================
        # DOMAIN 1: Dynamic AI Brain & Intent Router (`01_explainer/`)
        # =====================================================================
        def _test_novel_rf_prompts() -> str:
            answers: list[str] = []
            slugs: list[str] = []
            for prompt, expected_tokens in NOVEL_RF_PROMPTS:
                concept = explainer.generate_concept(prompt)
                lint_errors = explainer.lint_rf_units_and_notation(concept)
                assert not lint_errors, f"Lint errors for {prompt!r}: {lint_errors}"

                # Dynamic offline synthesis via route_chat
                res = model_router.route_chat(prompt, mode="fast", concept=concept, byok_keys={})
                ans = res.get("answer_markdown") or ""
                assert len(ans.strip()) > 120, f"Offline answer too short for {prompt!r}"
                for tok in expected_tokens:
                    assert tok.lower() in ans.lower() or tok.lower() in json.dumps(concept).lower(), (
                        f"Expected quantitative/domain token {tok!r} in synthesis for {prompt!r}"
                    )
                answers.append(ans)

                # Verify POST /api/chat does NOT auto-build PDF/DOCX/Video/CSV
                r_chat = client.post("/api/chat", json={"message": prompt, "mode": "fast"}, headers=pro_hdrs)
                assert r_chat.status_code == 200, f"/api/chat failed ({r_chat.status_code}): {r_chat.text}"
                slug = r_chat.json()["slug"]
                slugs.append(slug)
                bdir = OUTPUTS_DIR / slug
                assert (bdir / "concept.json").is_file() and (bdir / "motion_interactive.html").is_file()
                stray = [fn for fn in FORBIDDEN_AUTO_ARTIFACTS if (bdir / fn).exists()]
                assert not stray, f"Auto-built forbidden artifacts for {prompt!r}: {stray}"

            assert len(set(answers)) == len(NOVEL_RF_PROMPTS), "Offline synthesis returned identical boilerplate!"
            return f"All 5 novel prompts linted cleanly (0 errs), produced 5 distinct quantitative replies & 0 auto-exports"

        runner.check("1-AI-Brain", "novel_rf_prompts_lint_synthesis_no_auto_export", _test_novel_rf_prompts)

        def _test_analyze_prompt_intent() -> str:
            r_teach = model_router.analyze_prompt_intent("Explain standing waves on a transmission line")
            assert r_teach["intent"] == "concept_teaching" and r_teach["requested_exports"] == [], r_teach

            export_cases = (
                ("build a PDF", "pdf"),
                ("export DOCX", "docx"),
                ("make a 60fps video", "video"),
                ("create Anki cards", "csv"),
            )
            for msg, fmt in export_cases:
                r_exp = model_router.analyze_prompt_intent(msg)
                assert r_exp["intent"] == "artifact_export", f"{msg!r} -> {r_exp}"
                assert fmt in r_exp["requested_exports"], f"{msg!r} missing {fmt}: {r_exp}"
                assert r_exp["export_only"] is True, f"{msg!r} should be export_only: {r_exp}"

            r_ts = model_router.analyze_prompt_intent("Analyze my 4-port mimo_4port_3p5ghz.s4p Touchstone file")
            assert r_ts["intent"] == "touchstone_analysis" and r_ts["requested_exports"] == [], r_ts

            r_hfss = model_router.analyze_prompt_intent("Generate a PyAEDT HFSS script with wave ports and Optimetrics")
            assert r_hfss["intent"] == "pyaedt_hfss" and r_hfss["requested_exports"] == [], r_hfss

            # False-positive traps
            for trap in (
                "How does a Gaussian PDF model multipath fading?",
                "Explain pulse video bandwidth in radar",
            ):
                r_trap = model_router.analyze_prompt_intent(trap)
                assert r_trap["requested_exports"] == [], f"False-positive export on {trap!r}: {r_trap}"
                assert r_trap["intent"] == "concept_teaching", f"Wrong intent on {trap!r}: {r_trap}"

            return "Verified concept_teaching, 4 artifact_export triggers, touchstone_analysis, pyaedt_hfss & 0 false positives"

        runner.check("1-AI-Brain", "analyze_prompt_intent_and_zero_false_positives", _test_analyze_prompt_intent)

        def _test_mocked_openai_live_and_errors() -> str:
            model_router.OPENAI_API_URL = openai_url
            try:
                # Live dynamic gpt-4o & o3-mini
                with openai_state.lock:
                    openai_state.behavior = "ok"
                    openai_state.requests.clear()

                r_4o = model_router.route_chat(
                    "Calculate microstrip width for 5.8 GHz RO4350B unique_token_alpha",
                    mode="fast",
                    preferred_provider="openai",
                    preferred_model="gpt-4o",
                    byok_keys={"openai": TEST_OPENAI_KEY},
                )
                assert r_4o["mode"] == "openai_chatgpt" and r_4o["error"] is None and r_4o["error_code"] is None
                assert "unique_token_alpha" in r_4o["answer_markdown"], r_4o["answer_markdown"]

                r_o3 = model_router.route_chat(
                    "Derive WR-90 cutoff unique_token_beta",
                    mode="deep_research",
                    preferred_provider="openai",
                    preferred_model="o3-mini",
                    byok_keys={"openai": TEST_OPENAI_KEY},
                )
                assert r_o3["mode"] == "openai_chatgpt" and r_o3["model"] == "o3-mini"
                assert "unique_token_beta" in r_o3["answer_markdown"], r_o3["answer_markdown"]
                assert r_4o["answer_markdown"] != r_o3["answer_markdown"]

                # Error matrix: 401 -> invalid_key, 429 -> rate_limited, empty -> provider_error
                for behavior, expected_code in (
                    ("401", "invalid_key"),
                    ("429", "rate_limited"),
                    ("empty", "provider_error"),
                ):
                    with openai_state.lock:
                        openai_state.behavior = behavior
                    res_err = model_router.route_chat(
                        f"Test OpenAI error {behavior}",
                        mode="fast",
                        preferred_provider="openai",
                        preferred_model="gpt-4o",
                        byok_keys={"openai": TEST_OPENAI_KEY},
                    )
                    assert res_err["error_code"] == expected_code and res_err["error"], (
                        f"Expected {expected_code} for {behavior}, got {res_err}"
                    )

                    # Also check HTTP API surfacing on POST /api/chat
                    r_api = client.post(
                        "/api/chat",
                        json={
                            "message": f"Explain Smith chart matching ({behavior})",
                            "mode": "fast",
                            "provider": "openai",
                            "model": "gpt-4o",
                        },
                        headers={**pro_hdrs, "X-OpenAI-Key": TEST_OPENAI_KEY},
                    )
                    assert r_api.status_code == 200, r_api.text
                    cdata = r_api.json()
                    assert cdata.get("ai_error_code") == expected_code and cdata.get("ai_error"), (
                        f"/api/chat failed to surface {expected_code}: {cdata.get('ai_error_code')} / {cdata.get('ai_error')}"
                    )

                # Timeout -> network_error (via patched httpx.Client.post raising ReadTimeout)
                orig_post = httpx.Client.post

                def _timeout_post(self_client: Any, *args: Any, **kwargs: Any) -> Any:
                    del self_client, args, kwargs
                    raise httpx.ReadTimeout("Simulated OpenAI read timeout")

                httpx.Client.post = _timeout_post  # type: ignore[assignment]
                try:
                    res_to = model_router.route_chat(
                        "Test OpenAI timeout",
                        mode="fast",
                        preferred_provider="openai",
                        preferred_model="gpt-4o",
                        byok_keys={"openai": TEST_OPENAI_KEY},
                    )
                    assert res_to["error_code"] == "network_error" and res_to["error"], res_to
                finally:
                    httpx.Client.post = orig_post  # type: ignore[assignment]
            finally:
                with openai_state.lock:
                    openai_state.behavior = "ok"
                model_router.OPENAI_API_URL = saved_openai_url

            return "OpenAI gpt-4o & o3-mini dynamic live replies + 401/429/empty/timeout error surfacing verified"

        runner.check("1-AI-Brain", "mocked_openai_live_and_error_matrix", _test_mocked_openai_live_and_errors)

        def _test_mocked_gemini_live_and_errors() -> str:
            from google import genai

            gemini_mode = {"state": "ok"}

            class _FakePart:
                def __init__(self, text: str, thought: bool = False) -> None:
                    self.text = text
                    self.thought = thought

            class _FakeResponse:
                def __init__(self, parts: list[_FakePart]) -> None:
                    cand = types.SimpleNamespace(
                        content=types.SimpleNamespace(parts=parts),
                        grounding_metadata=types.SimpleNamespace(
                            grounding_chunks=[
                                types.SimpleNamespace(
                                    web=types.SimpleNamespace(
                                        title="IEEE Microwave Theory Reference",
                                        uri="https://example.org/rf-ref",
                                    )
                                )
                            ]
                        ),
                    )
                    self.candidates = [cand]
                    self.text = "".join(p.text for p in parts if not p.thought)

            class _FakeModels:
                def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
                    del config
                    st = gemini_mode["state"]
                    if st == "401":
                        err = RuntimeError("401 UNAUTHENTICATED: API_KEY_INVALID")
                        setattr(err, "status_code", 401)
                        raise err
                    if st == "429":
                        err = RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
                        setattr(err, "status_code", 429)
                        raise err
                    if st == "timeout":
                        raise TimeoutError("Simulated Gemini request timed out")
                    if st == "empty":
                        return _FakeResponse([_FakePart("   ", thought=False)])
                    # Echo user text dynamically
                    user_txt = ""
                    if contents:
                        last_c = contents[-1]
                        parts = getattr(last_c, "parts", []) or []
                        if parts:
                            user_txt = str(getattr(parts[0], "text", ""))
                    snippet = " ".join(user_txt.split())
                    return _FakeResponse(
                        [
                            _FakePart(f"Gemini thinking trace on {model}", thought=True),
                            _FakePart(
                                f"### Live Gemini ({model})\n\nDynamic RF explanation for `{snippet}` ($Z_0 = 50\\,\\Omega$).",
                                thought=False,
                            ),
                        ]
                    )

            class _FakeGenAIClient:
                def __init__(self, api_key: str) -> None:
                    self.api_key = api_key
                    self.models = _FakeModels()

            orig_client = genai.Client
            genai.Client = _FakeGenAIClient  # type: ignore[assignment]
            try:
                gemini_mode["state"] = "ok"
                r_ok = model_router.route_chat(
                    "Explain EBG surface wave bandgap unique_gemini_token",
                    mode="deep_research",
                    preferred_provider="gemini",
                    preferred_model="gemini-3.5-pro",
                    byok_keys={"gemini": TEST_GEMINI_KEY},
                )
                assert r_ok["mode"] == "gemini_thinking" and r_ok["provider"] == "gemini"
                assert "unique_gemini_token" in r_ok["answer_markdown"], r_ok
                assert r_ok["thinking_summary"] and len(r_ok["citations"]) == 1, r_ok

                for st_name, expected_code in (
                    ("401", "invalid_key"),
                    ("429", "rate_limited"),
                    ("empty", "provider_error"),
                    ("timeout", "network_error"),
                ):
                    gemini_mode["state"] = st_name
                    r_e = model_router.route_chat(
                        f"Gemini error probe {st_name}",
                        mode="fast",
                        preferred_provider="gemini",
                        preferred_model="gemini-3.5-pro",
                        byok_keys={"gemini": TEST_GEMINI_KEY},
                    )
                    assert r_e["error_code"] == expected_code and r_e["error"], (
                        f"Gemini {st_name} expected {expected_code}, got {r_e}"
                    )
            finally:
                genai.Client = orig_client  # type: ignore[assignment]

            return "Gemini live dynamic reply + thoughts + citations + 401/429/empty/timeout classification verified"

        runner.check("1-AI-Brain", "mocked_gemini_live_and_error_matrix", _test_mocked_gemini_live_and_errors)

        # =====================================================================
        # DOMAIN 2: Touchstone Edge Cases & PyAEDT/Guided Skills
        # =====================================================================
        def _test_touchstone_samples_and_adversarial() -> str:
            # 1. Built-in samples (.s1p, .s2p, .s4p)
            for sample_name, exp_ports in (
                ("patch_2p4ghz_mismatched.s1p", 1),
                ("mimo_3p5ghz_2port.s2p", 2),
                ("mimo_4port_3p5ghz.s4p", 4),
            ):
                resolved_fname, raw_text = rf_analyzer.load_sample_touchstone(sample_name)
                analysis = rf_analyzer.analyze_touchstone(raw_text, filename=resolved_fname)
                assert analysis["n_ports"] == exp_ports
                _assert_all_finite(analysis, sample_name)
                json.dumps(analysis, allow_nan=False)

            # 2. Adversarial valid Touchstone edge cases
            edge_cases: list[tuple[str, str, int]] = [
                ("one_pt.s1p", "# GHz S RI R 50\n2.45 -0.25 0.15\n", 1),
                ("one_pt.s2p", "# GHz S RI R 50\n3.50 -0.1 0.05 0.02 0.01 0.02 0.01 -0.1 0.05\n", 2),
                ("exact_50ohm.s1p", "# GHz S RI R 50\n2.40 0.0 0.0\n2.45 0.0 0.0\n2.50 0.0 0.0\n", 1),
                ("open_short.s1p", "# GHz S RI R 50\n1.0 1.0 0.0\n2.0 -1.0 0.0\n", 1),
                (
                    "non_passive_dual.s2p",
                    "# GHz S RI R 50\n"
                    "3.50 0.80 0.00 0.70 0.00 0.70 0.00 0.80 0.00\n"
                    "3.60 0.82 0.00 0.68 0.00 0.68 0.00 0.82 0.00\n",
                    2,
                ),
                (
                    "zero_coupling.s2p",
                    "# GHz S RI R 50\n"
                    "3.50 0.10 0.05 0.0 0.0 0.0 0.0 0.10 0.05\n"
                    "3.60 0.12 0.04 0.0 0.0 0.0 0.0 0.12 0.04\n",
                    2,
                ),
                ("hz_units_ma.s1p", "# Hz S MA R 50\n1000000 0.35 -45.0\n2000000 0.20 -30.0\n", 1),
                ("khz_units_db.s1p", "# kHz S DB R 50\n500 -12.5 -20.0\n1000 -18.0 -10.0\n", 1),
            ]
            for fname, content, exp_ports in edge_cases:
                analysis = rf_analyzer.analyze_touchstone(content, filename=fname)
                assert analysis["n_ports"] == exp_ports, f"{fname}: wrong n_ports"
                _assert_all_finite(analysis, fname)
                json.dumps(analysis, allow_nan=False)
                kpis = analysis["kpis"]
                assert kpis["f0_ghz"] > 0.0, f"{fname}: f0_ghz collapsed to {kpis['f0_ghz']}"
                if exp_ports >= 2:
                    ecc = kpis["ecc_at_f0"]
                    dg = kpis["dg_at_f0_db"]
                    assert 0.0 <= ecc <= 1.0, f"{fname}: ECC out of [0,1]: {ecc}"
                    assert 0.0 <= dg <= 10.0, f"{fname}: DG out of [0,10]: {dg}"
                    if fname == "zero_coupling.s2p":
                        assert ecc < 1e-9 and abs(dg - 10.0) < 1e-6, f"{fname}: {ecc}, {dg}"

            return f"3 samples + {len(edge_cases)} adversarial Touchstone cases passed strict finite/JSON/ECC/DG checks"

        runner.check("2-RF-Skills", "touchstone_samples_and_adversarial_edge_cases", _test_touchstone_samples_and_adversarial)

        def _test_malformed_touchstone_http_400() -> str:
            bad_payloads = [
                ("empty.s1p", ""),
                ("only_comments.s1p", "! just a comment\n# GHz S RI R 50\n"),
                ("nan_val.s1p", "# GHz S RI R 50\n2.45 NaN 0.1\n"),
                ("inf_val.s1p", "# GHz S RI R 50\n2.45 inf 0.1\n"),
                ("zero_freq.s1p", "# GHz S RI R 50\n0.0 0.1 0.1\n"),
                ("neg_freq.s1p", "# GHz S RI R 50\n-2.4 0.1 0.1\n"),
                ("truncated.s2p", "# GHz S RI R 50\n3.5 0.1 0.2 0.3\n"),
                ("bad_header.s1p", "# GHz S RI R\n2.4 0.1 0.2\n"),
                ("garbage.s1p", "not a touchstone file at all 12345"),
            ]
            for fname, content in bad_payloads:
                r = client.post(
                    "/api/rf/analyze",
                    json={"filename": fname, "content": content},
                    headers=pro_hdrs,
                )
                assert r.status_code == 400, f"Malformed Touchstone {fname} returned {r.status_code}: {r.text}"
            return f"All {len(bad_payloads)} malformed/NaN/Inf/f<=0/truncated uploads rejected cleanly with HTTP 400"

        runner.check("2-RF-Skills", "malformed_touchstone_uploads_return_400", _test_malformed_touchstone_http_400)

        def _test_all_five_builtin_skills() -> str:
            cases = [
                ("hfss_pyaedt", "Design a 5.8 GHz inset-fed patch on Rogers RO4350B", True, True),
                ("deep_research", "Compare Rogers RO4350B vs RT/duroid 5880 vs FR-4 at 5.8 GHz", False, False),
                ("pyaedt_wizard", "Validate PyAEDT Ansys HFSS setup and troubleshoot positive S11", True, True),
                ("touchstone_postproc", "Post-process 4-port 3.5 GHz MIMO Touchstone file", True, False),
                ("smith_lmatch_stub", "Synthesize L-match at 2.45 GHz for 50 ohm load", True, False),
            ]
            py_scripts_checked = 0
            for skill_id, query, expect_py, expect_aedt_import in cases:
                res = skills_pkg.run_skill(skill_id, query)
                checklist = res.get("checklist") or []
                assert isinstance(checklist, list) and len(checklist) >= 4, (
                    f"{skill_id}: expected checklist len >= 4, got {len(checklist)}"
                )
                if expect_py:
                    fname = str(res.get("artifact_filename") or "")
                    code = str(res.get("artifact_content") or "")
                    assert fname.endswith(".py") and len(code) > 200, f"{skill_id}: missing .py artifact"
                    ast.parse(code, filename=fname)
                    py_scripts_checked += 1
                    if expect_aedt_import:
                        assert "ansys.aedt.core" in code, f"{skill_id}: missing modern ansys.aedt.core import"
                # Also verify via POST /api/skills/run
                r_api = client.post(
                    "/api/skills/run",
                    json={"skill_id": skill_id, "query": query},
                    headers=pro_hdrs,
                )
                assert r_api.status_code == 200, f"POST /api/skills/run ({skill_id}) failed: {r_api.status_code} {r_api.text}"
            return f"All 5 built-in skills passed (including 5.8 GHz RO4350B & 50 Ohm load), {py_scripts_checked} scripts ast.parse() OK"

        runner.check("2-RF-Skills", "all_five_builtin_skills_ast_and_checklists", _test_all_five_builtin_skills)

        # =====================================================================
        # DOMAIN 3: Server, Billing, Workspaces & Supabase Adversarial Tests
        # =====================================================================
        def _test_server_input_and_traversal_hardening() -> str:
            # Empty / whitespace prompts
            for bad_msg in ("", "   ", "\t\n  "):
                r1 = client.post("/api/chat", json={"message": bad_msg}, headers=pro_hdrs)
                assert r1.status_code in (400, 422), f"/api/chat empty prompt returned {r1.status_code}"
                r2 = client.post("/api/generate", json={"topic": bad_msg}, headers=pro_hdrs)
                assert r2.status_code in (400, 422), f"/api/generate empty topic returned {r2.status_code}"

            # Null-byte payloads
            r_nb1 = client.post("/api/chat", json={"message": "Standing waves\x00evil"}, headers=pro_hdrs)
            assert r_nb1.status_code in (400, 422), f"Null-byte chat returned {r_nb1.status_code}"
            r_nb2 = client.post("/api/generate", json={"topic": "Patch\x00null"}, headers=pro_hdrs)
            assert r_nb2.status_code in (400, 422), f"Null-byte generate returned {r_nb2.status_code}"

            # Path traversal & oversized slug
            huge_slug = "a" * 200
            traversal_paths = (
                "/api/download/..%2F..%2Fetc%2Fpasswd/pdf",
                "/api/topic/..%2F..%2Fetc%2Fpasswd",
                "/api/rf/sample/..%2F..%2Fetc%2Fpasswd",
                "/api/projects/..%2F..%2Fetc%2Fpasswd",
                f"/api/topic/{huge_slug}",
                f"/api/download/{huge_slug}/pdf",
            )
            for tpath in traversal_paths:
                rt = client.get(tpath, headers=pro_hdrs)
                assert rt.status_code in (400, 404), f"Traversal/oversized {tpath} returned {rt.status_code}"

            # Malformed JSON body
            r_badjson = client.post(
                "/api/chat",
                content=b"{not valid json",
                headers={**pro_hdrs, "Content-Type": "application/json"},
            )
            assert r_badjson.status_code in (400, 422), f"Bad JSON returned {r_badjson.status_code}"

            return "Empty/whitespace, null-byte, path-traversal, oversized slug (200 chars), & bad JSON all rejected cleanly (never 500)"

        runner.check("3-Server-Billing", "adversarial_inputs_traversal_and_bad_json", _test_server_input_and_traversal_hardening)

        def _test_admin_and_billing_adversarial() -> str:
            # Unauthorized /admin API + wrong password -> 401
            assert client.get("/api/admin/submissions").status_code == 401
            assert client.post("/api/admin/login", json={"password": "wrong-password-123"}).status_code == 401

            # Invalid / malformed / nonexistent Pro codes -> 400
            for bad_code in ("", "NOT-A-CODE", "RFPRO-ZZZZ-9999", "RFPRO-1234-5678\x00"):
                r_rc = client.post("/api/billing/redeem", json={"code": bad_code})
                assert r_rc.status_code in (400, 422), f"Bad code {bad_code!r} returned {r_rc.status_code}"

            # Student plan without proof -> 400
            r_noproof = client.post(
                "/api/billing/submit-payment",
                json={"plan_type": "student", "email": "stu@iitd.ac.in", "utr": "711122223333"},
            )
            assert r_noproof.status_code == 400, f"Student without proof returned {r_noproof.status_code}"

            # Invalid proof magic bytes -> 400
            bad_ct, bad_body = _build_multipart(
                {"plan_type": "student", "email": "stu@iitd.ac.in", "utr": "711122223334"},
                ("proof", "fake_id.png", "image/png", b"NOT_A_REAL_PNG_BYTES_1234567890"),
            )
            r_badmagic = client.post("/api/billing/submit-payment", content=bad_body, headers={"Content-Type": bad_ct})
            assert r_badmagic.status_code == 400, f"Invalid magic bytes returned {r_badmagic.status_code}: {r_badmagic.text}"

            # Valid payment + Duplicate UTR rejection -> 400
            r_ok1 = client.post(
                "/api/billing/submit-payment",
                json={"plan_type": "standard", "email": "eng@rf.org", "utr": "888899990000"},
            )
            assert r_ok1.status_code == 200, r_ok1.text
            r_dup = client.post(
                "/api/billing/submit-payment",
                json={"plan_type": "standard", "email": "eng2@rf.org", "utr": "888899990000"},
            )
            assert r_dup.status_code == 400, f"Duplicate UTR returned {r_dup.status_code}: {r_dup.text}"

            return "Admin 401 guards, invalid codes, student-without-proof, invalid magic bytes, & duplicate UTR rejection all verified"

        runner.check("3-Server-Billing", "admin_auth_and_billing_adversarial_guards", _test_admin_and_billing_adversarial)

        def _test_supabase_headers_rls_missing_table_and_restart() -> str:
            os.environ["SUPABASE_URL"] = supa_url
            os.environ["SUPABASE_KEY"] = TEST_SUPA_KEY
            os.environ["SUPABASE_BUCKET"] = "rf-artifacts"
            os.environ["SUPABASE_PROOFS_BUCKET"] = "student-proofs"
            cloud_mod.clear_schema_cache()
            billing_mod.clear_active_code_cache()
            if BILLING_DIR.exists():
                shutil.rmtree(BILLING_DIR, ignore_errors=True)

            # 1. RLS 403 / 42501 graceful fallback to local storage
            with supa_state.lock:
                supa_state.mode = "rls_403"
            r_rls = client.post(
                "/api/billing/submit-payment",
                json={"plan_type": "standard", "email": "rls@rf.org", "utr": "910000000001"},
            )
            assert r_rls.status_code == 200, f"RLS 403 caused crash ({r_rls.status_code}): {r_rls.text}"
            assert r_rls.json()["storage_backend"] == "local", r_rls.json()

            # 2. Missing table 404 / PGRST205 graceful fallback to local storage
            with supa_state.lock:
                supa_state.mode = "missing_table_404"
            r_404 = client.post(
                "/api/billing/submit-payment",
                json={"plan_type": "standard", "email": "pgrst@rf.org", "utr": "910000000002"},
            )
            assert r_404.status_code == 200, f"PGRST205 404 caused crash ({r_404.status_code}): {r_404.text}"
            assert r_404.json()["storage_backend"] == "local", r_404.json()

            # 3. Normal mode: generate concept + PDF + student proof, then simulate full restart wipe
            with supa_state.lock:
                supa_state.mode = "normal"
                supa_state.auth_header_checks.clear()
            cloud_mod.clear_schema_cache()
            if BILLING_DIR.exists():
                shutil.rmtree(BILLING_DIR, ignore_errors=True)

            restart_topic = "Audit Restart Recovery Stub"
            r_gen = client.post("/api/generate", json={"topic": restart_topic, "mode": "fast", "force": True}, headers=pro_hdrs)
            assert r_gen.status_code == 200, r_gen.text
            restart_slug = r_gen.json()["slug"]
            r_pdf = client.post(f"/api/export/{restart_slug}/pdf", headers=pro_hdrs)
            assert r_pdf.status_code == 200 and r_pdf.json().get("public_url"), r_pdf.text

            mp_ct, mp_body = _build_multipart(
                {"plan_type": "student", "email": "recover@iitm.ac.in", "utr": "920000000003"},
                ("proof", "id_card.png", "image/png", TINY_PNG_BYTES),
            )
            r_sub = client.post("/api/billing/submit-payment", content=mp_body, headers={"Content-Type": mp_ct})
            assert r_sub.status_code == 200 and r_sub.json()["storage_backend"] == "supabase", r_sub.text
            sub_id = r_sub.json()["submission_id"]

            # Expired code rejection in Supabase pro_codes
            supa_state.tables["pro_codes"].append(
                {
                    "id": str(uuid.uuid4()),
                    "code": "RFPRO-EXPD-7777",
                    "plan_type": "student",
                    "email": "exp@iitm.ac.in",
                    "active": True,
                    "expires_at": (datetime.now(timezone.utc) - timedelta(days=2)).isoformat(),
                }
            )
            r_exp = client.post("/api/billing/redeem", json={"code": "RFPRO-EXPD-7777"})
            assert r_exp.status_code == 400 and "expired" in r_exp.json()["detail"].lower(), r_exp.text

            # Wipe local outputs/{restart_slug}/ and outputs/_billing/ to simulate cold restart!
            shutil.rmtree(OUTPUTS_DIR / restart_slug, ignore_errors=True)
            shutil.rmtree(BILLING_DIR, ignore_errors=True)
            assert not (OUTPUTS_DIR / restart_slug).exists() and not BILLING_DIR.exists()

            # Recover concept + PDF download + /admin signed proof preview
            r_rec_topic = client.get(f"/api/topic/{restart_slug}")
            assert r_rec_topic.status_code == 200 and r_rec_topic.json()["slug"] == restart_slug, r_rec_topic.text

            r_rec_pdf = client.get(f"/api/download/{restart_slug}/pdf")
            assert r_rec_pdf.status_code == 200 and r_rec_pdf.content.startswith(b"%PDF"), r_rec_pdf.status_code

            r_adm = client.post("/api/admin/login", json={"password": TEST_ADMIN_PW})
            assert r_adm.status_code == 200
            adm_hdrs = {"X-Admin-Token": r_adm.json()["token"]}
            r_subs = client.get("/api/admin/submissions", headers=adm_hdrs)
            assert r_subs.status_code == 200
            subs = r_subs.json()["submissions"]
            row = next((s for s in subs if s["submission_id"] == sub_id), None)
            assert row is not None and row.get("proof_signed_url"), subs
            signed_resp = httpx.get(row["proof_signed_url"], timeout=10.0)
            assert signed_resp.status_code == 200 and signed_resp.content == TINY_PNG_BYTES

            # Verify EVERY authenticated Supabase request carried dual apikey + Authorization: Bearer
            with supa_state.lock:
                checks = list(supa_state.auth_header_checks)
            assert len(checks) >= 5, f"Too few Supabase auth checks: {len(checks)}"
            failed_auth = [route for route, ok in checks if not ok]
            assert not failed_auth, f"Supabase requests missing dual apikey+Bearer headers: {failed_auth}"

            return (
                f"Dual apikey+Bearer verified across {len(checks)} calls; RLS 403/42501 & 404/PGRST205 fell back cleanly; "
                f"cold restart recovered concept, PDF (%PDF), & /admin signed proof preview"
            )

        runner.check("3-Server-Billing", "supabase_headers_rls_missing_table_and_restart_recovery", _test_supabase_headers_rls_missing_table_and_restart)

        # =====================================================================
        # DOMAIN 4: UI/UX Static Verification (`05_web_app/static/`)
        # =====================================================================
        def _test_ui_static_invariants() -> str:
            static_files = ("index.html", "admin.html", "tokens.css", "styles.css", "app.js")
            texts: dict[str, str] = {}
            for fn in static_files:
                fpath = STATIC_DIR / fn
                assert fpath.is_file(), f"Missing static file: {fpath}"
                content = fpath.read_text(encoding="utf-8")
                matches = URL_RE.findall(content)
                assert not matches, f"External URL found in {fn}: {matches[:5]}"
                texts[fn] = content

            idx_html = texts["index.html"]
            app_js = texts["app.js"]

            # Textarea prompt + Shift+Enter
            assert re.search(r'<textarea\b[^>]*id="promptInput"', idx_html), "Missing <textarea id='promptInput'> in index.html"
            assert "shiftKey" in app_js and "autoResizePromptInput" in app_js, "Missing Shift+Enter / auto-resize handling in app.js"

            # RAF cleanup & motionFrame pause
            assert "cancelAllAnimationLoops" in app_js, "Missing cancelAllAnimationLoops in app.js"
            assert "pauseMotionFrame" in app_js, "Missing pauseMotionFrame in app.js"

            # Error banner & surfaceAiErrorIfAny
            assert 'id="errorBanner"' in idx_html, "Missing #errorBanner in index.html"
            assert "surfaceAiErrorIfAny" in app_js, "Missing surfaceAiErrorIfAny in app.js"

            # tokens.css before styles.css
            pos_tok = idx_html.find("/static/tokens.css")
            pos_sty = idx_html.find("/static/styles.css")
            assert pos_tok != -1 and pos_sty != -1 and pos_tok < pos_sty, "tokens.css must load before styles.css"

            # All 4 workspace views present
            for ws_id in ("wsProjects", "wsSkills", "wsPlugins", "wsDesign"):
                assert f'id="{ws_id}"' in idx_html, f"Missing workspace section #{ws_id}"

            # /favicon.ico & /static/assets/logo.png PNG bytes
            r_fav = client.get("/favicon.ico")
            r_logo = client.get("/static/assets/logo.png")
            assert r_fav.status_code == 200 and r_fav.content.startswith(b"\x89PNG"), "Invalid /favicon.ico PNG"
            assert r_logo.status_code == 200 and r_logo.content.startswith(b"\x89PNG"), "Invalid /static/assets/logo.png PNG"

            return (
                "textarea#promptInput + Shift+Enter, cancelAllAnimationLoops/pauseMotionFrame, "
                "surfaceAiErrorIfAny/#errorBanner, 0 https?:// across 5 files, PNG favicon/logo, "
                "tokens.css < styles.css, & 4 workspaces verified"
            )

        runner.check("4-UI-Static", "ui_hooks_raf_errors_zero_cdn_and_assets", _test_ui_static_invariants)

        # =====================================================================
        # DOMAIN 5: 24h Provisional Pro, Admin Approve/Reject, Telegram, E24 S11
        # =====================================================================
        os.environ["SUPABASE_URL"] = ""
        os.environ["SUPABASE_KEY"] = ""
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        prov_code_re = re.compile(r"^RFPRO-PROV-[A-Z0-9]{4}$")
        mini_s1p = "# GHz S RI R 50\n2.40 -0.35 0.25\n2.45 -0.28 0.22\n2.50 -0.34 0.20\n"

        def _admin_headers() -> dict[str, str]:
            r_login = client.post("/api/admin/login", json={"password": TEST_ADMIN_PW})
            assert r_login.status_code == 200, r_login.text
            return {"X-Admin-Token": r_login.json()["token"]}

        def _submit_standard(email: str, utr: str) -> Any:
            return client.post(
                "/api/billing/submit-payment",
                json={"plan_type": "standard", "email": email, "utr": utr},
            )

        def _test_provisional_approve_extends_to_90_days() -> str:
            r = _submit_standard("prov.approve@example.com", "700000000011")
            assert r.status_code == 200, r.text
            data = r.json()
            code = data["provisional_code"]
            assert prov_code_re.match(code), f"Bad provisional code: {code!r}"
            assert data["provisional_hours"] == 24 and data["active_tier"] == "pro", data
            assert "24h provisional" in data["message"], data["message"]

            free_hdrs = {"X-Studio-Tier": "free", "X-Pro-Code": code}
            st = client.get("/api/status", headers=free_hdrs).json()
            assert st["active_tier"] == "pro", f"Provisional code did not unlock Pro: {st['active_tier']}"
            r_sm = client.post(
                "/api/super-models/sm_bayesian_gp_ei/run",
                json={"query": "3.5 GHz RO4350B patch"},
                headers=free_hdrs,
            )
            assert r_sm.status_code == 200, f"Provisional Pro should unlock /api/super-models/.../run: {r_sm.status_code}"

            admin_hdrs = _admin_headers()
            r_app = client.post(f"/api/admin/submissions/{data['submission_id']}/approve", headers=admin_hdrs)
            assert r_app.status_code == 200, r_app.text
            app_data = r_app.json()
            assert app_data["access_code"] == code, "Approve must extend the SAME provisional code"
            assert app_data["status"] == "approved"

            billing_mod.clear_active_code_cache()
            r_red = client.post("/api/billing/redeem", json={"code": code})
            assert r_red.status_code == 200, r_red.text
            assert int(r_red.json()["days_remaining"]) >= 89, r_red.json()
            codes_listing = client.get("/api/admin/submissions", headers=admin_hdrs).json()["codes"]
            assert sum(1 for c in codes_listing if c.get("code") == code) == 1, "Duplicate code rows after approve"
            return f"{code}: 24h unlock -> Approve extended same code to >= 89 days (single pro_codes row)"

        runner.check("5-Provisional", "provisional_unlock_and_admin_approve_extends_90d", _test_provisional_approve_extends_to_90_days)

        def _test_provisional_reject_revokes_immediately() -> str:
            r = _submit_standard("prov.reject@example.com", "700000000012")
            assert r.status_code == 200, r.text
            data = r.json()
            code = data["provisional_code"]
            free_hdrs = {"X-Studio-Tier": "free", "X-Pro-Code": code}
            assert client.get("/api/status", headers=free_hdrs).json()["active_tier"] == "pro"

            admin_hdrs = _admin_headers()
            r_rej = client.post(
                f"/api/admin/submissions/{data['submission_id']}/reject",
                json={"reason": "UTR not found"},
                headers=admin_hdrs,
            )
            assert r_rej.status_code == 200, r_rej.text
            assert r_rej.json()["status"] == "rejected" and r_rej.json().get("revoked_code") == code, r_rej.json()

            st_after = client.get("/api/status", headers=free_hdrs).json()
            assert st_after["active_tier"] == "free", f"Rejected code still grants Pro: {st_after['active_tier']}"
            r_sm = client.post(
                "/api/super-models/sm_bayesian_gp_ei/run",
                json={"query": "3.5 GHz RO4350B patch"},
                headers=free_hdrs,
            )
            assert r_sm.status_code == 402, f"Revoked code should hit 402 on Super Model, got {r_sm.status_code}"
            r_red = client.post("/api/billing/redeem", json={"code": code})
            assert r_red.status_code == 400, f"Revoked code redeem should be 400, got {r_red.status_code}"
            return f"{code}: Reject revoked access on the very next request (status free, super-model 402, redeem 400)"

        runner.check("5-Provisional", "admin_reject_revokes_provisional_immediately", _test_provisional_reject_revokes_immediately)

        def _test_telegram_alert_mocked() -> str:
            saved_tg = (os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID"))
            calls: list[tuple[str, dict[str, Any]]] = []

            class _FakeResp:
                status_code = 200

            class _FakeClient:
                def __init__(self, *args: Any, **kwargs: Any) -> None:
                    assert kwargs.get("timeout") == 5.0, f"Telegram timeout must be 5s, got {kwargs.get('timeout')}"

                def __enter__(self) -> "_FakeClient":
                    return self

                def __exit__(self, *exc: Any) -> None:
                    return None

                def post(self, url: str, json: dict[str, Any] | None = None, **kwargs: Any) -> _FakeResp:
                    calls.append((url, dict(json or {})))
                    return _FakeResp()

            class _BoomClient(_FakeClient):
                def post(self, url: str, json: dict[str, Any] | None = None, **kwargs: Any) -> _FakeResp:
                    raise httpx.ConnectTimeout("telegram unreachable")

            real_client_cls = httpx.Client
            try:
                os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TESTTOKEN"
                os.environ["TELEGRAM_CHAT_ID"] = "999000"
                httpx.Client = _FakeClient  # type: ignore[misc]
                r = _submit_standard("tg.notify@example.com", "700000000013")
                assert r.status_code == 200, r.text
                assert r.json()["telegram_notified"] is True, r.json()
                assert len(calls) == 1, f"Expected exactly 1 Telegram call, got {len(calls)}"
                url, body = calls[0]
                assert url == "https://api.telegram.org/bot123456:TESTTOKEN/sendMessage", url
                assert body["chat_id"] == "999000"
                text = body["text"]
                for needle in ("299 Standard", "tg.notify@example.com", "700000000013", "/admin"):
                    assert needle in text, f"Telegram text missing {needle!r}: {text!r}"

                httpx.Client = _BoomClient  # type: ignore[misc]
                r2 = _submit_standard("tg.fail@example.com", "700000000014")
                assert r2.status_code == 200, f"Telegram failure must never block submission: {r2.text}"
                assert r2.json()["telegram_notified"] is False

                httpx.Client = _FakeClient  # type: ignore[misc]
                calls.clear()
                os.environ["TELEGRAM_BOT_TOKEN"] = ""
                r3 = _submit_standard("tg.unset@example.com", "700000000015")
                assert r3.status_code == 200 and not calls, "Unset Telegram config must send nothing"
            finally:
                httpx.Client = real_client_cls  # type: ignore[misc]
                for key, val in zip(("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"), saved_tg):
                    if val is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = val
            return "Telegram alert verified (URL, plan/email/UTR//admin text, 5s timeout, failure & unset never block)"

        runner.check("5-Provisional", "telegram_alert_mocked_and_non_blocking", _test_telegram_alert_mocked)

        def _test_realistic_matched_s11_and_e24() -> str:
            assert rf_analyzer.snap_to_e24(4.6) == 4.7 and rf_analyzer.snap_to_e24(10.4) == 10.0
            assert rf_analyzer.snap_to_e24(0.652) == 0.68
            assert rf_analyzer.format_matched_s11_display(-180.0) == "< -50 dB"
            assert rf_analyzer.format_matched_s11_display(-12.34) == "-12.3 dB"
            fname, raw_text = rf_analyzer.load_sample_touchstone("patch")
            analysis = rf_analyzer.analyze_touchstone(raw_text, fname)
            lm = analysis["l_match"]
            assert lm["matched_s11_display"] == "< -50 dB", lm["matched_s11_display"]
            assert lm["matched_s11_db_at_f0"] < -20.0
            assert lm["e24_l_nh"] > 0 and lm["e24_c_pf"] > 0, lm
            assert -60.0 < lm["e24_matched_s11_db_at_f0"] < 0.0, lm["e24_matched_s11_db_at_f0"]
            _assert_all_finite(lm, "l_match")
            assert "< -50 dB" in analysis["summary_markdown"] and "E24" in analysis["summary_markdown"]
            assert any("E24" in line for line in analysis["matching_advice"])
            script_name, script_src = rf_analyzer.generate_postprocessing_script(analysis)
            ast.parse(script_src)
            assert "< -50 dB" in script_src and "Nearest E24 SMD" in script_src
            return (
                f"ideal '{lm['matched_s11_display']}', E24 L={lm['e24_l_nh']:g} nH C={lm['e24_c_pf']:g} pF "
                f"-> {lm['e24_matched_s11_db_at_f0']:.1f} dB; script {script_name} AST OK"
            )

        runner.check("5-Provisional", "realistic_matched_s11_cap_and_e24_values", _test_realistic_matched_s11_and_e24)

    finally:
        openai_httpd.shutdown()
        openai_httpd.server_close()
        supa_httpd.shutdown()
        supa_httpd.server_close()

        model_router.OPENAI_API_URL = saved_openai_url
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()

        # Remove every test-created bundle in outputs/
        if OUTPUTS_DIR.is_dir():
            for child in list(OUTPUTS_DIR.iterdir()):
                if child.name in ("_billing", "_workspaces", "_rf_analyses", "_skill_runs"):
                    continue
                if child.name not in pre_outputs:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)

        if RF_ANALYSES_DIR.is_dir():
            for child in list(RF_ANALYSES_DIR.iterdir()):
                if child.name not in pre_rf_files:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)

        if SKILL_RUNS_DIR.is_dir():
            for child in list(SKILL_RUNS_DIR.iterdir()):
                if child.name not in pre_skill_dirs:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)

        if BILLING_DIR.exists():
            shutil.rmtree(BILLING_DIR, ignore_errors=True)
        if had_billing and billing_backup is not None:
            shutil.copytree(billing_backup / "_billing", BILLING_DIR)
        if billing_backup is not None:
            shutil.rmtree(billing_backup, ignore_errors=True)

        if WORKSPACES_DIR.exists():
            shutil.rmtree(WORKSPACES_DIR, ignore_errors=True)
        if had_workspaces and workspaces_backup is not None:
            shutil.copytree(workspaces_backup / "_workspaces", WORKSPACES_DIR)
        if workspaces_backup is not None:
            shutil.rmtree(workspaces_backup, ignore_errors=True)

    total = len(runner.results)
    passed = sum(1 for r in runner.results if r.passed)
    failed = total - passed
    print("=" * 78, flush=True)
    print(f"ADVERSARIAL QA AUDIT SUMMARY: {passed}/{total} PASSED, {failed} FAILED", flush=True)
    if failed:
        for r in runner.results:
            if not r.passed:
                print(f"  - [{r.domain}] {r.name}: {r.detail}", flush=True)
    print("=" * 78, flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(run_audit())
