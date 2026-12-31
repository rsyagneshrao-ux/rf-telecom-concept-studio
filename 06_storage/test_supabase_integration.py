#!/usr/bin/env python3
"""End-to-end verification for Supabase Postgres/Storage wiring + local fallback.

Spins up an in-process mock Supabase HTTP server implementing:
- PostgREST OpenAPI spec (GET /rest/v1/) & tables:
  * payment_requests
  * pro_codes
  * study_concepts
- Supabase Storage REST API:
  * private bucket ``student-proofs`` (upload, signed preview URL, authenticated download)
  * public bucket ``rf-artifacts`` (upload, public download)

Exercises real ``httpx`` calls end-to-end through ``06_storage/cloud_store.py``,
``05_web_app/billing_store.py``, and ``05_web_app/server.py`` (via FastAPI TestClient),
including simulated Render restart recovery and clean local fallback when env vars are unset.
"""

from __future__ import annotations

import base64
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
BILLING_DIR = OUTPUTS_DIR / "_billing"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

TINY_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
RFPRO_RE = re.compile(r"^RFPRO-[A-Z0-9]{4}-[A-Z0-9]{4}$")
TEST_TOPIC = "Supabase Persistence Verification Stub"
TEST_SLUG = "supabase_persistence_verification_stub"
TEST_ADMIN_PW = "supa-test-admin-secret"
TEST_SUPA_KEY = "sb_secret_test_key_1234567890"


class MockSupabaseState:
    """In-memory state for a realistic Supabase PostgREST + Storage server."""

    def __init__(self, *, expose_openapi: bool = True) -> None:
        self.lock = threading.Lock()
        self.expose_openapi = expose_openapi
        self.tables: dict[str, list[dict[str, Any]]] = {
            "payment_requests": [],
            "pro_codes": [],
            "study_concepts": [],
        }
        # Deliberately use realistic production-like schemas (uuid PKs, mixed alias names)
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
        }
        # buckets[bucket_name][object_path] = (bytes, content_type)
        self.buckets: dict[str, dict[str, tuple[bytes, str]]] = {
            "rf-artifacts": {},
            "student-proofs": {},
        }
        self.signed_tokens: dict[str, tuple[str, str]] = {}  # token -> (bucket, object_path)


def _make_handler(state: MockSupabaseState) -> type[BaseHTTPRequestHandler]:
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
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            # Public bucket download (no auth required)
            if path.startswith("/storage/v1/object/public/"):
                rel = path[len("/storage/v1/object/public/") :]
                bucket, _, obj_path = rel.partition("/")
                if bucket != "rf-artifacts":
                    self._send_json(400, {"error": "Bucket is private"})
                    return
                with state.lock:
                    item = state.buckets.get(bucket, {}).get(obj_path)
                if item is None:
                    self._send_json(404, {"error": "Not found"})
                    return
                self._send_bytes(200, item[0], item[1])
                return

            # Signed URL download (token-authenticated, no Bearer header required)
            if path.startswith("/storage/v1/object/sign/"):
                rel = path[len("/storage/v1/object/sign/") :]
                bucket, _, obj_path = rel.partition("/")
                token = (qs.get("token") or [""])[0]
                with state.lock:
                    mapped = state.signed_tokens.get(token)
                    item = state.buckets.get(bucket, {}).get(obj_path) if mapped == (bucket, obj_path) else None
                if item is None:
                    self._send_json(403, {"error": "Invalid or expired signed URL token"})
                    return
                self._send_bytes(200, item[0], item[1])
                return

            if not self._check_auth():
                self._send_json(401, {"message": "Unauthorized"})
                return

            # Authenticated Storage download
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

            # PostgREST OpenAPI root
            if path in ("/rest/v1", "/rest/v1/"):
                if not state.expose_openapi:
                    self._send_json(200, {})
                    return
                defs = {tbl: {"properties": props} for tbl, props in state.table_columns.items()}
                self._send_json(200, {"swagger": "2.0", "definitions": defs})
                return

            # PostgREST table SELECT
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

            # Storage: create signed URL
            if path.startswith("/storage/v1/object/sign/"):
                rel = path[len("/storage/v1/object/sign/") :]
                bucket, _, obj_path = rel.partition("/")
                with state.lock:
                    exists = obj_path in state.buckets.get(bucket, {})
                    if not exists:
                        self._send_json(404, {"error": "Object not found"})
                        return
                    token = uuid.uuid4().hex
                    state.signed_tokens[token] = (bucket, obj_path)
                # Mirror real Supabase Storage format: relative `/object/sign/...`
                self._send_json(200, {"signedURL": f"/object/sign/{bucket}/{obj_path}?token={token}"})
                return

            # Storage: list objects
            if path.startswith("/storage/v1/object/list/"):
                bucket = path[len("/storage/v1/object/list/") :].strip("/")
                with state.lock:
                    objs = state.buckets.get(bucket, {})
                    top_names = sorted({k.split("/", 1)[0] for k in objs})
                self._send_json(200, [{"name": n} for n in top_names])
                return

            # Storage: upload object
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

            # PostgREST table INSERT (enforces schema columns with realistic PGRST204 errors)
            if path.startswith("/rest/v1/"):
                table = path[len("/rest/v1/") :].strip("/")
                if table not in state.tables:
                    self._send_json(404, {"message": f"Table {table} not found"})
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
                with state.lock:
                    matched = self._filter_rows(table, qs)
                    for row in matched:
                        row.update(payload)
                self._send_json(200, matched)
                return

            self._send_json(404, {"error": f"Unknown PATCH {path}"})

    return Handler


def _build_multipart(fields: dict[str, str], filename: str, content_type: str, data: bytes) -> tuple[str, bytes]:
    boundary = "----SupaTestBoundary777"
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\n".encode("ascii"))
        parts.append(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        parts.append(v.encode("utf-8") + b"\r\n")
    parts.append(f"--{boundary}\r\n".encode("ascii"))
    parts.append(f'Content-Disposition: form-data; name="proof"; filename="{filename}"\r\n'.encode("utf-8"))
    parts.append(f"Content-Type: {content_type}\r\n\r\n".encode("ascii"))
    parts.append(data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode("ascii"))
    return f"multipart/form-data; boundary={boundary}", b"".join(parts)


def run_tests() -> int:
    cloud_mod = importlib.import_module("06_storage.cloud_store")
    billing_mod = importlib.import_module("05_web_app.billing_store")
    server_mod = importlib.import_module("05_web_app.server")
    from fastapi.testclient import TestClient
    import httpx

    saved_env = {
        k: os.environ.get(k)
        for k in (
            "SUPABASE_URL",
            "SUPABASE_KEY",
            "SUPABASE_BUCKET",
            "SUPABASE_PROOFS_BUCKET",
            "ADMIN_PASSWORD",
            "OWNER_UPI_ID",
            "DEV_MODE",
        )
    }

    had_billing = BILLING_DIR.is_dir()
    billing_backup: Path | None = None
    if had_billing:
        billing_backup = Path(tempfile.mkdtemp(prefix="rf_supa_billbak_"))
        shutil.copytree(BILLING_DIR, billing_backup / "_billing")

    test_bundle_dir = OUTPUTS_DIR / TEST_SLUG
    if test_bundle_dir.exists():
        shutil.rmtree(test_bundle_dir, ignore_errors=True)

    state = MockSupabaseState(expose_openapi=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(state))
    port = httpd.server_address[1]
    base_supa_url = f"http://127.0.0.1:{port}"
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()

    passed: list[str] = []
    try:
        # =====================================================================
        # PART A: Live Supabase Wiring via Mocked Supabase Server (real httpx!)
        # =====================================================================
        os.environ["SUPABASE_URL"] = base_supa_url
        os.environ["SUPABASE_KEY"] = TEST_SUPA_KEY
        os.environ["SUPABASE_BUCKET"] = "rf-artifacts"
        os.environ["SUPABASE_PROOFS_BUCKET"] = "student-proofs"
        os.environ["ADMIN_PASSWORD"] = TEST_ADMIN_PW
        os.environ["OWNER_UPI_ID"] = "owner.test@upi"
        os.environ["DEV_MODE"] = "true"
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        if BILLING_DIR.exists():
            shutil.rmtree(BILLING_DIR, ignore_errors=True)

        client = TestClient(server_mod.app)

        # 1. Verify /api/status reports Supabase backend with both buckets
        r = client.get("/api/status")
        assert r.status_code == 200, r.text
        st_status = r.json()["storage_status"]
        assert st_status["backend"] == "supabase" and st_status["configured"] is True, st_status
        assert st_status["bucket"] == "rf-artifacts", st_status
        assert st_status["proofs_bucket"] == "student-proofs", st_status
        passed.append("GET /api/status -> Supabase backend active (rf-artifacts + student-proofs)")

        # 2. POST /api/billing/submit-payment uploads proof to `student-proofs` & inserts `payment_requests`
        mp_ct, mp_body = _build_multipart(
            {"plan_type": "student", "email": "alice@iitm.ac.in", "utr": "512345678901"},
            "college_receipt.png",
            "image/png",
            TINY_PNG_BYTES,
        )
        r = client.post("/api/billing/submit-payment", content=mp_body, headers={"Content-Type": mp_ct})
        assert r.status_code == 200, r.text
        sub_resp = r.json()
        assert sub_resp["storage_backend"] == "supabase", sub_resp
        assert len(state.tables["payment_requests"]) == 1, state.tables["payment_requests"]
        assert len(state.buckets["student-proofs"]) == 1, state.buckets["student-proofs"]
        db_sub_id = sub_resp["submission_id"]
        passed.append(
            f"POST /api/billing/submit-payment -> uploaded to student-proofs & inserted payment_requests ({db_sub_id})"
        )

        # 3. /admin loads rows from `payment_requests` & generates working signed preview URLs for `student-proofs`
        r_login = client.post("/api/admin/login", json={"password": TEST_ADMIN_PW})
        assert r_login.status_code == 200, r_login.text
        admin_hdrs = {"X-Admin-Token": r_login.json()["token"]}

        # Wipe local billing folder to prove /admin reads purely from Supabase!
        shutil.rmtree(BILLING_DIR, ignore_errors=True)

        r_subs = client.get("/api/admin/submissions", headers=admin_hdrs)
        assert r_subs.status_code == 200, r_subs.text
        subs_data = r_subs.json()
        assert subs_data["storage_backend"] == "supabase", subs_data
        assert len(subs_data["submissions"]) == 1, subs_data
        row0 = subs_data["submissions"][0]
        signed_url = row0.get("proof_signed_url")
        assert signed_url and "/storage/v1/object/sign/student-proofs/" in signed_url, row0
        # Verify signed preview URL actually serves the uploaded PNG bytes!
        signed_fetch = httpx.get(signed_url, timeout=10.0)
        assert signed_fetch.status_code == 200 and signed_fetch.content == TINY_PNG_BYTES, signed_fetch.status_code
        # Also verify /api/admin/proof/{id} recovers from Supabase even after local disk wipe!
        r_proof = client.get(f"/api/admin/proof/{db_sub_id}", headers=admin_hdrs)
        assert r_proof.status_code == 200 and r_proof.content == TINY_PNG_BYTES, r_proof.status_code
        passed.append("GET /api/admin/submissions -> loaded payment_requests + verified signed student-proofs preview URL")

        # 4. Approve in /admin -> inserts 90-day RFPRO-XXXX-XXXX into `pro_codes` & sets payment_requests.status='approved'
        r_app = client.post(f"/api/admin/submissions/{db_sub_id}/approve", headers=admin_hdrs)
        assert r_app.status_code == 200, r_app.text
        app_data = r_app.json()
        pro_code = app_data["access_code"]
        assert RFPRO_RE.match(pro_code), app_data
        assert state.tables["payment_requests"][0]["status"] == "approved", state.tables["payment_requests"]
        assert len(state.tables["pro_codes"]) == 1 and state.tables["pro_codes"][0]["code"] == pro_code, (
            state.tables["pro_codes"]
        )
        passed.append(f"POST /api/admin/submissions/{{id}}/approve -> inserted {pro_code} into pro_codes & set approved")

        # 5. POST /api/billing/redeem verifies active & unexpired code against `pro_codes`
        shutil.rmtree(BILLING_DIR, ignore_errors=True)
        billing_mod.clear_active_code_cache()
        r_red = client.post("/api/billing/redeem", json={"code": pro_code})
        assert r_red.status_code == 200, r_red.text
        red_data = r_red.json()
        assert red_data["valid"] is True and red_data["active_tier"] == "pro" and red_data["days_remaining"] >= 89, (
            red_data
        )
        assert state.tables["pro_codes"][0]["redeem_count"] == 1, state.tables["pro_codes"]

        # Insert an expired code & an inactive code into `pro_codes` and verify rejection!
        expired_code = "RFPRO-EXPD-0001"
        inactive_code = "RFPRO-OFFF-0002"
        state.tables["pro_codes"].append(
            {
                "id": str(uuid.uuid4()),
                "code": expired_code,
                "plan_type": "student",
                "email": "old@iitm.ac.in",
                "active": True,
                "expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
            }
        )
        state.tables["pro_codes"].append(
            {
                "id": str(uuid.uuid4()),
                "code": inactive_code,
                "plan_type": "student",
                "email": "revoked@iitm.ac.in",
                "active": False,
                "expires_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
            }
        )
        r_exp = client.post("/api/billing/redeem", json={"code": expired_code})
        assert r_exp.status_code == 400 and "expired" in r_exp.json()["detail"].lower(), r_exp.text
        r_inact = client.post("/api/billing/redeem", json={"code": inactive_code})
        assert r_inact.status_code == 400, r_inact.text
        passed.append("POST /api/billing/redeem -> verified active code & rejected expired/inactive pro_codes")

        # 6. Study History (`study_concepts`) & Exports (`rf-artifacts` PDF/DOCX/GIF) + Render Restart Survival
        r_gen = client.post("/api/generate", json={"topic": TEST_TOPIC, "mode": "fast", "force": True})
        assert r_gen.status_code == 200, r_gen.text
        gen_slug = r_gen.json()["slug"]
        assert gen_slug == TEST_SLUG, gen_slug
        assert any(row["slug"] == TEST_SLUG for row in state.tables["study_concepts"]), state.tables["study_concepts"]

        # Export PDF, DOCX, and GIF on demand and verify uploads to `rf-artifacts` & stored public URLs
        public_urls: dict[str, str] = {}
        for fmt in ("pdf", "docx", "gif"):
            r_exp_art = client.post(f"/api/export/{TEST_SLUG}/{fmt}")
            assert r_exp_art.status_code == 200, f"{fmt}: {r_exp_art.text}"
            exp_payload = r_exp_art.json()
            pub_url = exp_payload.get("public_url")
            assert pub_url and f"/storage/v1/object/public/rf-artifacts/{TEST_SLUG}/" in pub_url, exp_payload
            public_urls[fmt] = pub_url

        sc_row = next(row for row in state.tables["study_concepts"] if row["slug"] == TEST_SLUG)
        assert sc_row.get("pdf_url") == public_urls["pdf"], sc_row
        assert sc_row.get("docx_url") == public_urls["docx"], sc_row
        assert sc_row.get("gif_url") == public_urls["gif"], sc_row
        passed.append("Study concepts + PDF/DOCX/GIF exports saved to study_concepts & uploaded to rf-artifacts")

        # SIMULATE RENDER RESTART: completely delete local outputs/{TEST_SLUG}/!
        shutil.rmtree(test_bundle_dir)
        assert not test_bundle_dir.exists()

        # Verify GET /api/topics still lists TEST_SLUG from `study_concepts` with PDF/DOCX/GIF available!
        r_topics = client.get("/api/topics")
        assert r_topics.status_code == 200, r_topics.text
        remote_topic = next((t for t in r_topics.json()["topics"] if t["slug"] == TEST_SLUG), None)
        assert remote_topic is not None, "Topic disappeared after simulated Render restart!"
        assert remote_topic["available_downloads"]["pdf"]["public_url"] == public_urls["pdf"], remote_topic
        assert remote_topic["available_downloads"]["docx"]["public_url"] == public_urls["docx"], remote_topic
        assert remote_topic["available_downloads"]["gif"]["public_url"] == public_urls["gif"], remote_topic

        # Verify GET /api/topic/{slug}, GET /api/topics/{slug}, GET /api/motion/{slug}, and GET /api/download/{slug}/{pdf,docx,gif} recover seamlessly!
        r_detail = client.get(f"/api/topic/{TEST_SLUG}")
        assert r_detail.status_code == 200 and r_detail.json()["slug"] == TEST_SLUG, r_detail.text
        r_detail_plural = client.get(f"/api/topics/{TEST_SLUG}")
        assert r_detail_plural.status_code == 200 and r_detail_plural.json()["slug"] == TEST_SLUG, r_detail_plural.text
        r_motion = client.get(f"/api/motion/{TEST_SLUG}")
        assert r_motion.status_code == 200 and "<canvas" in r_motion.text.lower() and "requestAnimationFrame" in r_motion.text, r_motion.status_code
        for fmt, magic in (("pdf", b"%PDF"), ("docx", b"PK"), ("gif", b"GIF8")):
            r_dl = client.get(f"/api/download/{TEST_SLUG}/{fmt}")
            assert r_dl.status_code == 200 and r_dl.content.startswith(magic), f"{fmt}: {r_dl.status_code}"
        passed.append("Simulated Render restart -> /api/topics, /api/topics/{slug}, /api/motion/{slug}, /api/download/{pdf,docx,gif} recovered")

        # SIMULATE FULL DISK WIPE + MINIMAL SUPABASE STUDY_CONCEPTS ROW (no motion HTML or concept_json in storage!)
        shutil.rmtree(test_bundle_dir, ignore_errors=True)
        state.buckets["rf-artifacts"] = {
            k: v for k, v in state.buckets["rf-artifacts"].items() if not k.startswith(f"{TEST_SLUG}/")
        }
        sc_row.pop("concept_json", None)
        sc_row.pop("concept", None)
        sc_row["artifact_urls"] = {}

        r_wipe_topic = client.get(f"/api/topics/{TEST_SLUG}")
        assert r_wipe_topic.status_code == 200 and r_wipe_topic.json()["slug"] == TEST_SLUG, r_wipe_topic.text
        # Delete generated motion_interactive.html explicitly to verify /api/motion/{slug} regenerates on the fly!
        (test_bundle_dir / "motion_interactive.html").unlink(missing_ok=True)
        r_wipe_motion = client.get(f"/api/motion/{TEST_SLUG}")
        assert r_wipe_motion.status_code == 200 and "<canvas" in r_wipe_motion.text.lower() and "requestAnimationFrame" in r_wipe_motion.text
        # Unknown slug still returns 404
        assert client.get("/api/topics/totally_nonexistent_slug_xyz").status_code == 404
        passed.append("Full Render disk wipe + minimal study_concepts row -> /api/topics/{slug} & /api/motion/{slug} both 200 OK (unknown -> 404)")

        # =====================================================================
        # PART B: PGRST204 Unknown-Column Resilience (OpenAPI root disabled!)
        # =====================================================================
        state.expose_openapi = False
        cloud_mod.clear_schema_cache()
        storage_no_openapi = cloud_mod.StudioStorage(OUTPUTS_DIR)
        code_inserted = storage_no_openapi.insert_pro_code(
            {
                "code": "RFPRO-NOAP-9999",
                "plan_type": "owner",
                "email": "noopenapi@example.com",
                "active": True,
                "duration_days": 90,
                "expires_at": (datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
                "note": "PGRST204 fallback test",
            }
        )
        assert code_inserted is not None and code_inserted["code"] == "RFPRO-NOAP-9999", code_inserted
        passed.append("PGRST204 adaptive column stripping passed with OpenAPI root disabled")

        # =====================================================================
        # PART C: Safe Local Fallback when SUPABASE_URL / SUPABASE_KEY are unset
        # =====================================================================
        os.environ["SUPABASE_URL"] = ""
        os.environ["SUPABASE_KEY"] = ""
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        if BILLING_DIR.exists():
            shutil.rmtree(BILLING_DIR, ignore_errors=True)

        r_local_status = client.get("/api/status")
        assert r_local_status.status_code == 200
        assert r_local_status.json()["storage_status"]["backend"] == "local", r_local_status.json()["storage_status"]

        mp_ct2, mp_body2 = _build_multipart(
            {"plan_type": "student", "email": "local@iitb.ac.in", "utr": "612345678902"},
            "id_local.png",
            "image/png",
            TINY_PNG_BYTES,
        )
        r_loc_sub = client.post("/api/billing/submit-payment", content=mp_body2, headers={"Content-Type": mp_ct2})
        assert r_loc_sub.status_code == 200 and r_loc_sub.json()["storage_backend"] == "local", r_loc_sub.text
        loc_sub_id = r_loc_sub.json()["submission_id"]
        r_loc_app = client.post(f"/api/admin/submissions/{loc_sub_id}/approve", headers=admin_hdrs)
        assert r_loc_app.status_code == 200 and RFPRO_RE.match(r_loc_app.json()["access_code"]), r_loc_app.text
        r_loc_red = client.post("/api/billing/redeem", json={"code": r_loc_app.json()["access_code"]})
        assert r_loc_red.status_code == 200 and r_loc_red.json()["valid"] is True, r_loc_red.text
        passed.append("Local fallback (unset SUPABASE_URL/KEY) -> submit, approve, redeem passed purely on local disk")

        print("=" * 78)
        print("SUPABASE INTEGRATION & LOCAL FALLBACK SUITE: ALL CHECKS PASSED")
        print("=" * 78)
        for line in passed:
            print(f"  [PASS] {line}")
        print("=" * 78)
        return 0
    finally:
        httpd.shutdown()
        httpd.server_close()

        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()

        if test_bundle_dir.exists():
            shutil.rmtree(test_bundle_dir, ignore_errors=True)
        if BILLING_DIR.exists():
            shutil.rmtree(BILLING_DIR, ignore_errors=True)
        if had_billing and billing_backup is not None:
            shutil.copytree(billing_backup / "_billing", BILLING_DIR)
        if billing_backup is not None:
            shutil.rmtree(billing_backup, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(run_tests())
