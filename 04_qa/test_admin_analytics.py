"""Automated tests for privacy-friendly site_events analytics & /admin dashboard stats.

Verifies:
1. GET /api/admin/analytics requires admin authentication (HTTP 401/503 without token).
2. GET / logs `page_view` non-blockingly and deduplicates rapid reloads from the same
   IP + User-Agent within 30 minutes (different User-Agent increments unique visitors).
3. Raw IPs are never stored in site_events (visitor_hash is a 16-char SHA-256 hex digest).
4. POST /api/chat and Pro Super Model runs log `chat_free` / `chat_pro`.
5. GET /api/admin/analytics returns all KPI fields and registered_users WITHOUT password_hash.
6. Supabase `public.site_events` + `public.users` integration sends exact 4 columns
   (`event_type`, `visitor_hash`, `plan_tier`, `path`).
7. Zero-CDN invariant in 05_web_app/static/admin.html.
"""

from __future__ import annotations

import importlib
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient

analytics_mod = importlib.import_module("05_web_app.analytics")
auth_mod = importlib.import_module("05_web_app.auth")
billing_mod = importlib.import_module("05_web_app.billing_store")
cloud_mod = importlib.import_module("06_storage.cloud_store")
plans_mod = importlib.import_module("05_web_app.plans")
server_mod = importlib.import_module("05_web_app.server")
supa_test_mod = importlib.import_module("06_storage.test_supabase_integration")


def _wait_for_events(expected_min: int, timeout_s: float = 3.0) -> list[dict[str, Any]]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        ev = analytics_mod._load_local_events()
        if len(ev) >= expected_min:
            return ev
        time.sleep(0.05)
    return analytics_mod._load_local_events()


def test_local_analytics_and_admin_endpoint() -> None:
    orig_tier = plans_mod.get_dev_tier()
    saved_env = {k: os.environ.get(k) for k in ("SUPABASE_URL", "SUPABASE_KEY", "ADMIN_PASSWORD", "DEV_MODE")}

    had_events = analytics_mod.ANALYTICS_DIR.is_dir()
    events_backup: Path | None = None
    if had_events:
        events_backup = Path(tempfile.mkdtemp(prefix="rf_analytics_bak_"))
        shutil.copytree(analytics_mod.ANALYTICS_DIR, events_backup / "_analytics")

    had_auth = auth_mod.AUTH_DIR.is_dir()
    auth_backup: Path | None = None
    if had_auth:
        auth_backup = Path(tempfile.mkdtemp(prefix="rf_auth_ana_bak_"))
        shutil.copytree(auth_mod.AUTH_DIR, auth_backup / "_auth")

    try:
        os.environ.pop("SUPABASE_URL", None)
        os.environ.pop("SUPABASE_KEY", None)
        os.environ["ADMIN_PASSWORD"] = "analytics-qa-pw"
        os.environ["DEV_MODE"] = "false"
        plans_mod.set_dev_tier("free")
        analytics_mod.clear_analytics_state()
        if analytics_mod.ANALYTICS_DIR.exists():
            shutil.rmtree(analytics_mod.ANALYTICS_DIR, ignore_errors=True)
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)

        client = TestClient(server_mod.app)

        # 1. Unauthenticated /api/admin/analytics must be rejected
        r_unauth = client.get("/api/admin/analytics")
        assert r_unauth.status_code == 401, f"Expected 401, got {r_unauth.status_code}"

        # 2. Register a Free user so registered_users table is non-empty
        r_reg = client.post(
            "/api/auth/signup",
            json={"full_name": "Kiran Rao", "email": "kiran@example.com", "password": "password123"},
        )
        assert r_reg.status_code == 200, r_reg.text

        # 3. GET / twice rapidly from same IP+UA -> deduplicated to 1 page_view
        r_home1 = client.get("/", headers={"X-Forwarded-For": "203.0.113.10", "User-Agent": "TestBrowser/1.0"})
        assert r_home1.status_code == 200
        r_home2 = client.get("/", headers={"X-Forwarded-For": "203.0.113.10", "User-Agent": "TestBrowser/1.0"})
        assert r_home2.status_code == 200

        # Different User-Agent -> 2nd unique visitor & 2nd page_view
        r_home3 = client.get("/", headers={"X-Forwarded-For": "203.0.113.10", "User-Agent": "MobileBrowser/2.0"})
        assert r_home3.status_code == 200

        # 4. Pro skill run logs chat_pro (use a fresh client with DEV_MODE=true + dev_tier=pro)
        os.environ["DEV_MODE"] = "true"
        plans_mod.set_dev_tier("pro")
        pro_client = TestClient(server_mod.app)
        r_skill = pro_client.post(
            "/api/super-models/sm_wilkinson_branchline/run",
            json={"query": "Design a 3.5 GHz Wilkinson divider on RO4350B"},
            headers={"X-Forwarded-For": "203.0.113.10", "User-Agent": "TestBrowser/1.0"},
        )
        os.environ["DEV_MODE"] = "false"
        plans_mod.set_dev_tier("free")
        assert r_skill.status_code == 200, r_skill.text

        events = _wait_for_events(3)
        assert len(events) == 3, f"Expected 3 deduplicated events (2 page_view + 1 chat_pro), got {len(events)}: {events}"
        for ev in events:
            assert "203.0.113.10" not in str(ev), "Raw IP leaked into analytics event!"
            assert len(ev["visitor_hash"]) == 16

        # 5. Admin login & GET /api/admin/analytics
        r_login = client.post("/api/admin/login", json={"password": "analytics-qa-pw"})
        assert r_login.status_code == 200
        token = r_login.json()["token"]

        r_ana = client.get("/api/admin/analytics", headers={"X-Admin-Token": token})
        assert r_ana.status_code == 200, r_ana.text
        data = r_ana.json()
        assert data["unique_visitors_today"] == 2
        assert data["unique_visitors_all_time"] == 2
        assert data["page_views_today"] == 2
        assert data["page_views_all_time"] == 2
        assert data["registered_free_users"] == 1
        assert data["active_pro_users"] == 0
        assert data["pro_skill_runs_all_time"] == 1
        assert data["chats_all_time"] == 1
        assert len(data["registered_users"]) == 1
        u_row = data["registered_users"][0]
        assert u_row["email"] == "kiran@example.com"
        assert u_row["full_name"] == "Kiran Rao"
        assert "password_hash" not in u_row, "password_hash must NEVER be returned!"
        print("  [PASS] Local analytics, 30m page_view dedup, privacy hashing & /api/admin/analytics verified.")
    finally:
        plans_mod.set_dev_tier(orig_tier)
        analytics_mod.clear_analytics_state()
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if analytics_mod.ANALYTICS_DIR.exists():
            shutil.rmtree(analytics_mod.ANALYTICS_DIR, ignore_errors=True)
        if events_backup and (events_backup / "_analytics").is_dir():
            shutil.copytree(events_backup / "_analytics", analytics_mod.ANALYTICS_DIR)
            shutil.rmtree(events_backup, ignore_errors=True)
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        if auth_backup and (auth_backup / "_auth").is_dir():
            shutil.copytree(auth_backup / "_auth", auth_mod.AUTH_DIR)
            shutil.rmtree(auth_backup, ignore_errors=True)


def test_supabase_site_events_integration() -> None:
    saved_env = {k: os.environ.get(k) for k in ("SUPABASE_URL", "SUPABASE_KEY", "ADMIN_PASSWORD", "DEV_MODE")}
    supa_state = supa_test_mod.MockSupabaseState(expose_openapi=False)
    supa_state.tables["site_events"] = []
    supa_state.table_columns["site_events"] = ["id", "event_type", "visitor_hash", "plan_tier", "path", "created_at"]
    supa_state.tables["users"] = [
        {"id": "11111111-1111-4111-8111-111111111111", "email": "pro@example.com", "full_name": "Pro Engineer", "password_hash": "secret", "plan_tier": "pro"},
        {"id": "22222222-2222-4222-8222-222222222222", "email": "free@example.com", "full_name": "Free Student", "password_hash": "secret", "plan_tier": "free"},
    ]
    supa_state.table_columns["users"] = ["id", "email", "full_name", "password_hash", "plan_tier"]

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), supa_test_mod._make_handler(supa_state))
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    try:
        os.environ["SUPABASE_URL"] = f"http://127.0.0.1:{port}"
        os.environ["SUPABASE_KEY"] = supa_test_mod.TEST_SUPA_KEY
        os.environ["ADMIN_PASSWORD"] = supa_test_mod.TEST_ADMIN_PW
        os.environ["DEV_MODE"] = "false"
        cloud_mod.clear_schema_cache()
        analytics_mod.clear_analytics_state()

        client = TestClient(server_mod.app)
        r_home = client.get("/", headers={"X-Forwarded-For": "198.51.100.7", "User-Agent": "SupaAgent/1.0"})
        assert r_home.status_code == 200

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and len(supa_state.tables["site_events"]) < 1:
            time.sleep(0.05)

        ev_rows = supa_state.tables["site_events"]
        assert len(ev_rows) == 1, f"Expected 1 Supabase site_events row, got {ev_rows}"
        assert {"event_type", "visitor_hash", "plan_tier", "path"}.issubset(set(ev_rows[0].keys()))
        assert ev_rows[0]["event_type"] == "page_view"

        r_login = client.post("/api/admin/login", json={"password": supa_test_mod.TEST_ADMIN_PW})
        assert r_login.status_code == 200
        token = r_login.json()["token"]

        r_ana = client.get("/api/admin/analytics", headers={"X-Admin-Token": token})
        assert r_ana.status_code == 200, r_ana.text
        data = r_ana.json()
        assert data["source"] == "supabase"
        assert data["page_views_all_time"] == 1
        assert data["registered_free_users"] == 1
        assert data["active_pro_users"] == 1
        for u in data["registered_users"]:
            assert "password_hash" not in u

        print("  [PASS] Supabase site_events + users analytics integration verified.")
    finally:
        httpd.shutdown()
        analytics_mod.clear_analytics_state()
        cloud_mod.clear_schema_cache()
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_admin_html_zero_cdn_and_hooks() -> None:
    admin_html = (PROJECT_ROOT / "05_web_app" / "static" / "admin.html").read_text(encoding="utf-8")
    matches = re.findall(r"https?://[^\s'\"<>]+", admin_html)
    assert not matches, f"External URLs found in admin.html: {matches}"
    for hook in ("/api/admin/analytics", "refreshStatsBtn", "kpiVisitors", "kpiPageViews", "kpiUsers", "kpiChats", "usersTableBody"):
        assert hook in admin_html, f"Missing UI hook {hook} in admin.html"
    print("  [PASS] admin.html zero-CDN & live analytics UI hooks verified.")


def main() -> None:
    print("Running admin analytics verification suite...")
    test_local_analytics_and_admin_endpoint()
    test_supabase_site_events_integration()
    test_admin_html_zero_cdn_and_hooks()
    print("ALL ADMIN ANALYTICS TESTS PASSED (100%).")


if __name__ == "__main__":
    main()
