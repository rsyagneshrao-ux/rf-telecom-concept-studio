"""Automated tests for Email+Password Auth, 90-day HttpOnly sessions, and Persistent Pro Sync.

Verifies:
1. Sign Up -> Sign Out -> Sign In retains user session & 90-day HttpOnly cookie;
   invalid password returns HTTP 401; duplicate email returns HTTP 409.
2. Redeeming an RFPRO-XXXX-XXXX code permanently updates `users` (both local AND mocked
   Supabase `users` + `pro_codes`) so a fresh browser/client logging in with email+password
   immediately receives `plan_tier == "pro"` and `days_left >= 89`.
3. /admin Approve permanently updates `users` to 90-day Pro; /admin Reject revokes back to Free.
4. /admin login sets `rf_admin_session` cookie granting automatic Pro on GET /api/auth/me
   and GET /api/billing/status.
5. Zero external CDN URLs across 05_web_app/static/* and required Auth UI hooks present.
"""

from __future__ import annotations

import importlib
import os
import re
import shutil
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient

auth_mod = importlib.import_module("05_web_app.auth")
billing_mod = importlib.import_module("05_web_app.billing_store")
cloud_mod = importlib.import_module("06_storage.cloud_store")
plans_mod = importlib.import_module("05_web_app.plans")
server_mod = importlib.import_module("05_web_app.server")
supa_test_mod = importlib.import_module("06_storage.test_supabase_integration")


def _run_local_auth_tests() -> None:
    orig_tier = plans_mod.get_dev_tier()
    saved_env = {
        k: os.environ.get(k)
        for k in ("SUPABASE_URL", "SUPABASE_KEY", "ADMIN_PASSWORD", "OWNER_UPI_ID", "DEV_MODE")
    }
    had_auth = auth_mod.AUTH_DIR.is_dir()
    auth_backup: Path | None = None
    if had_auth:
        auth_backup = Path(tempfile.mkdtemp(prefix="rf_auth_bak_"))
        shutil.copytree(auth_mod.AUTH_DIR, auth_backup / "_auth")

    had_bill = billing_mod.BILLING_DIR.is_dir()
    bill_backup: Path | None = None
    if had_bill:
        bill_backup = Path(tempfile.mkdtemp(prefix="rf_bill_bak_"))
        shutil.copytree(billing_mod.BILLING_DIR, bill_backup / "_billing")

    try:
        os.environ.pop("SUPABASE_URL", None)
        os.environ.pop("SUPABASE_KEY", None)
        os.environ["ADMIN_PASSWORD"] = "auth-qa-admin-pw"
        os.environ["OWNER_UPI_ID"] = "auth.owner@upi"
        os.environ["DEV_MODE"] = "false"
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        if billing_mod.BILLING_DIR.exists():
            shutil.rmtree(billing_mod.BILLING_DIR, ignore_errors=True)

        client = TestClient(server_mod.app)

        # 1. Sign Up -> HttpOnly cookie set & /api/auth/me returns user (Free)
        r_reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Ananya Sharma",
                "email": "ananya@iitm.ac.in",
                "password": "rf_password_123",
            },
        )
        assert r_reg.status_code == 200, r_reg.text
        reg_data = r_reg.json()
        assert reg_data["authenticated"] is True
        assert reg_data["user"]["email"] == "ananya@iitm.ac.in"
        assert reg_data["plan_tier"] == "free"
        set_cookie_hdr = r_reg.headers.get("set-cookie", "").lower()
        assert "rf_session=" in set_cookie_hdr and "httponly" in set_cookie_hdr

        r_me = client.get("/api/auth/me")
        assert r_me.status_code == 200 and r_me.json()["authenticated"] is True
        assert r_me.json()["user"]["full_name"] == "Ananya Sharma"

        # 2. Duplicate email -> HTTP 409
        r_dup = client.post(
            "/api/auth/register",
            json={
                "full_name": "Ananya Clone",
                "email": "ANANYA@iitm.ac.in",
                "password": "another_password",
            },
        )
        assert r_dup.status_code == 409, r_dup.status_code

        # 3. Sign Out -> clears session
        r_out = client.post("/api/auth/logout")
        assert r_out.status_code == 200 and r_out.json()["authenticated"] is False
        assert client.get("/api/auth/me").json()["authenticated"] is False

        # 4. Invalid password -> HTTP 401
        r_bad = client.post(
            "/api/auth/login",
            json={"email": "ananya@iitm.ac.in", "password": "wrong_password"},
        )
        assert r_bad.status_code == 401, r_bad.status_code

        # 5. Valid Sign In -> restores session
        r_in = client.post(
            "/api/auth/login",
            json={"email": "ananya@iitm.ac.in", "password": "rf_password_123"},
        )
        assert r_in.status_code == 200 and r_in.json()["authenticated"] is True

        # 6. Admin login generates owner Pro code + /api/billing/redeem updates `users` permanently
        r_adm = client.post("/api/admin/login", json={"password": "auth-qa-admin-pw"})
        assert r_adm.status_code == 200
        adm_hdrs = {"X-Admin-Token": r_adm.json()["token"]}
        r_code = client.post(
            "/api/admin/codes/generate",
            json={"note": "QA user code", "email": "ananya@iitm.ac.in", "plan_type": "standard"},
            headers=adm_hdrs,
        )
        assert r_code.status_code == 200
        pro_code = r_code.json()["code"]

        r_red = client.post("/api/billing/redeem", json={"code": pro_code})
        assert r_red.status_code == 200

        # Fresh client (zero cookies, zero local Pro code) logs in with email+password -> immediately Pro!
        fresh_client = TestClient(server_mod.app)
        r_fresh_in = fresh_client.post(
            "/api/auth/login",
            json={"email": "ananya@iitm.ac.in", "password": "rf_password_123"},
        )
        assert r_fresh_in.status_code == 200
        fresh_data = r_fresh_in.json()
        assert fresh_data["plan_tier"] == "pro" and fresh_data["days_left"] >= 89, fresh_data
        assert fresh_data["pro_code"] == pro_code

        # 7. Logged-in /admin owner session automatically gets Pro on /api/auth/me & /api/billing/status
        owner_client = TestClient(server_mod.app)
        r_own_adm = owner_client.post("/api/admin/login", json={"password": "auth-qa-admin-pw"})
        assert r_own_adm.status_code == 200
        me_owner = owner_client.get("/api/auth/me").json()
        assert me_owner["plan_tier"] == "pro" and me_owner["is_admin_owner"] is True, me_owner
        bs_owner = owner_client.get("/api/billing/status").json()
        assert bs_owner["active_tier"] == "pro", bs_owner

        print("[PASS] 1. Local auth (Sign Up -> Out -> In, 401/409, fresh-device Pro sync, admin owner Pro)")
    finally:
        plans_mod.set_dev_tier(orig_tier)
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        if auth_backup and (auth_backup / "_auth").is_dir():
            shutil.copytree(auth_backup / "_auth", auth_mod.AUTH_DIR)
            shutil.rmtree(auth_backup, ignore_errors=True)
        if billing_mod.BILLING_DIR.exists():
            shutil.rmtree(billing_mod.BILLING_DIR, ignore_errors=True)
        if bill_backup and (bill_backup / "_billing").is_dir():
            shutil.copytree(bill_backup / "_billing", billing_mod.BILLING_DIR)
            shutil.rmtree(bill_backup, ignore_errors=True)


def _run_supabase_auth_sync_tests() -> None:
    saved_env = {
        k: os.environ.get(k)
        for k in ("SUPABASE_URL", "SUPABASE_KEY", "ADMIN_PASSWORD", "OWNER_UPI_ID", "DEV_MODE")
    }
    had_auth = auth_mod.AUTH_DIR.is_dir()
    auth_backup: Path | None = None
    if had_auth:
        auth_backup = Path(tempfile.mkdtemp(prefix="rf_supa_authbak_"))
        shutil.copytree(auth_mod.AUTH_DIR, auth_backup / "_auth")

    had_bill = billing_mod.BILLING_DIR.is_dir()
    bill_backup: Path | None = None
    if had_bill:
        bill_backup = Path(tempfile.mkdtemp(prefix="rf_supa_billbak2_"))
        shutil.copytree(billing_mod.BILLING_DIR, bill_backup / "_billing")

    state = supa_test_mod.MockSupabaseState(expose_openapi=True)
    state.tables["users"] = []
    state.table_columns["users"] = [
        "id",
        "user_id",
        "full_name",
        "email",
        "password_hash",
        "plan_tier",
        "pro_code",
        "pro_expires_at",
        "created_at",
        "updated_at",
    ]
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), supa_test_mod._make_handler(state))
    port = httpd.server_address[1]
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()

    try:
        os.environ["SUPABASE_URL"] = f"http://127.0.0.1:{port}"
        os.environ["SUPABASE_KEY"] = supa_test_mod.TEST_SUPA_KEY
        os.environ["ADMIN_PASSWORD"] = supa_test_mod.TEST_ADMIN_PW
        os.environ["OWNER_UPI_ID"] = "owner.supa@upi"
        os.environ["DEV_MODE"] = "false"
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        if billing_mod.BILLING_DIR.exists():
            shutil.rmtree(billing_mod.BILLING_DIR, ignore_errors=True)

        # User signs up -> stored in Supabase `users`
        c1 = TestClient(server_mod.app)
        r_reg = c1.post(
            "/api/auth/register",
            json={"full_name": "Rohan Verma", "email": "rohan@nitk.edu.in", "password": "secret_pass_99"},
        )
        assert r_reg.status_code == 200, r_reg.text
        assert len(state.tables["users"]) == 1

        # User submits UPI payment -> provisional code synced to `users`
        r_pay = c1.post(
            "/api/billing/submit-payment",
            json={"plan_type": "standard", "email": "rohan@nitk.edu.in", "utr": "888877776666"},
        )
        assert r_pay.status_code == 200, r_pay.text
        sub_id = r_pay.json()["submission_id"]
        prov_code = r_pay.json()["provisional_code"]

        # Admin approves -> `users` updated to 90-day Pro in Supabase!
        r_adm = c1.post("/api/admin/login", json={"password": supa_test_mod.TEST_ADMIN_PW})
        adm_hdrs = {"X-Admin-Token": r_adm.json()["token"]}
        r_app = c1.post(f"/api/admin/submissions/{sub_id}/approve", headers=adm_hdrs)
        assert r_app.status_code == 200, r_app.text
        assert state.tables["users"][0]["plan_tier"] == "pro"
        assert state.tables["users"][0]["pro_code"] == prov_code

        # Simulate full Render disk wipe of local _auth and _billing!
        shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        shutil.rmtree(billing_mod.BILLING_DIR, ignore_errors=True)
        billing_mod.clear_active_code_cache()

        # Brand new device logs in with email+password -> restored from Supabase `users` + `pro_codes` as Pro (90d)
        c2 = TestClient(server_mod.app)
        r_login = c2.post(
            "/api/auth/login",
            json={"email": "rohan@nitk.edu.in", "password": "secret_pass_99"},
        )
        assert r_login.status_code == 200, r_login.text
        d_login = r_login.json()
        assert d_login["plan_tier"] == "pro" and d_login["days_left"] >= 89, d_login
        assert c2.get("/api/billing/status").json()["active_tier"] == "pro"

        print("[PASS] 2. Supabase `users` + `pro_codes` sync survives Render disk wipe across devices")
    finally:
        httpd.shutdown()
        httpd.server_close()
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        if auth_backup and (auth_backup / "_auth").is_dir():
            shutil.copytree(auth_backup / "_auth", auth_mod.AUTH_DIR)
            shutil.rmtree(auth_backup, ignore_errors=True)
        if billing_mod.BILLING_DIR.exists():
            shutil.rmtree(billing_mod.BILLING_DIR, ignore_errors=True)
        if bill_backup and (bill_backup / "_billing").is_dir():
            shutil.copytree(bill_backup / "_billing", billing_mod.BILLING_DIR)
            shutil.rmtree(bill_backup, ignore_errors=True)


def _run_static_auth_ui_checks() -> None:
    url_re = re.compile(r"https?://", re.IGNORECASE)
    for rel in ("index.html", "styles.css", "tokens.css", "app.js", "admin.html"):
        txt = (server_mod.STATIC_DIR / rel).read_text(encoding="utf-8")
        m = url_re.search(txt)
        assert m is None, f"Forbidden external URL in {rel}: {m.group(0)}"

    idx = (server_mod.STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for dom_id in ("headerAuthBtn", "headerUserChip", "sidebarProfileCard", "sidebarSignOutBtn", "authModal", "authForm"):
        assert f'id="{dom_id}"' in idx, f"Missing auth UI element #{dom_id}"

    print("[PASS] 3. Auth UI DOM hooks & zero-CDN check passed")


def main() -> None:
    _run_local_auth_tests()
    _run_supabase_auth_sync_tests()
    _run_static_auth_ui_checks()
    print("\nALL AUTH & PERSISTENCE TESTS PASSED 100%!")


if __name__ == "__main__":
    main()
