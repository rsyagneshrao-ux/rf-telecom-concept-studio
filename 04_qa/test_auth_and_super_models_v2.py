"""Comprehensive v2 verification suite for:
1. Persistent Auth & 90-day HMAC-SHA256 Sessions across simulated Render restarts & Supabase-first users table.
2. Deterministic Python/NumPy RF Calculators (08_skills/rf_calculators.py) against textbook RF values.
3. All 32 Pro RF Super Models: hardened prompts, AST-valid .py scripts, Free Preview Sample endpoint, and verified_calculations.
4. Zero-CDN invariant across 05_web_app/static/*.
"""

from __future__ import annotations

import ast
import importlib
import os
import re
import shutil
import sys
import tempfile
import threading
import uuid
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
rf_calc_mod = importlib.import_module("08_skills.rf_calculators")
super_mod = importlib.import_module("08_skills.super_models_catalog")
supa_test_mod = importlib.import_module("06_storage.test_supabase_integration")


def test_rf_calculators_textbook_values() -> None:
    # 1. 2.45 GHz FR-4 microstrip patch (er=4.4, h=1.6 mm)
    patch = rf_calc_mod.calc_microstrip_patch(f0_ghz=2.45, eps_r=4.4, h_mm=1.6)
    p_out = patch["outputs"]
    assert 36.0 < p_out["W_mm"] < 38.5, f"Unexpected patch W: {patch}"
    assert 28.0 < p_out["L_mm"] < 31.0, f"Unexpected patch L: {patch}"
    assert 0.0 < p_out["inset_y0_mm"] < p_out["L_mm"] / 2.0

    # 2. 50 ohm RO4350B microstrip line (er=3.48, h=0.762 mm) -> ~1.67 mm
    ms = rf_calc_mod.calc_microstrip_line(z0_ohm=50.0, eps_r=3.48, h_mm=0.762, f0_ghz=3.5)
    ms_out = ms["outputs"]
    assert 1.50 < ms_out["width_mm"] < 1.85, f"Unexpected 50-ohm width: {ms}"
    assert abs(ms_out["z0_verified_ohm"] - 50.0) < 0.8

    # 3. Quarter-wave transformer: 50 -> 100 ohm => Z_qwt = 70.71 ohm
    qwt = rf_calc_mod.calc_quarter_wave_transformer(z0_ohm=50.0, zl_ohm=100.0, f0_ghz=2.45, eps_r=3.2)
    qwt_out = qwt["outputs"]
    assert abs(qwt_out["section_impedances_ohm"][0] - 70.71) < 0.05, f"Unexpected QWT Z: {qwt}"
    assert qwt_out["sections"][0]["length_lambda_4_mm"] > 10.0

    # 4. Wilkinson power divider (50 ohm) => Z_arm = 70.71 ohm, R_iso = 100 ohm
    wilk = rf_calc_mod.calc_wilkinson_divider(z0_ohm=50.0, f0_ghz=2.45, eps_r=3.2)
    w_out = wilk["outputs"]
    assert abs(w_out["Z_arm_ohm"] - 70.71) < 0.05
    assert abs(w_out["R_isolation_ohm"] - 100.0) < 0.05

    # 5. L-network match (35 + j18 -> 50 ohm at 2.45 GHz) with E24 standard values
    lmatch = rf_calc_mod.calc_l_network_match(r_load_ohm=35.0, x_load_ohm=18.0, z0_ohm=50.0, f0_ghz=2.45)
    lm_out = lmatch["outputs"]
    assert lm_out["e24_matched_s11_db"] < -15.0, f"Poor E24 L-match: {lmatch}"
    assert lm_out["e24_L_nh"] > 0.0 and lm_out["e24_C_pf"] > 0.0

    # 6. WR-90 rectangular waveguide (a=22.86 mm, b=10.16 mm) => fc10 = 6.557 GHz
    wg = rf_calc_mod.calc_rectangular_waveguide_te10(a_mm=22.86, b_mm=10.16, f0_ghz=10.0)
    wg_out = wg["outputs"]
    assert abs(wg_out["fc10_ghz"] - 6.557) < 0.03, f"Unexpected WR-90 fc10: {wg}"
    assert wg_out["propagating_te10"] is True
    assert wg_out["Z_TE10_ohm"] > 376.7

    # 7. Friis transmission link budget & Radar range (100m = 0.1 km)
    link = rf_calc_mod.calc_friis_and_radar(f0_ghz=28.0, dist_km=0.1, pt_dbm=23.0, gt_dbi=12.0, gr_dbi=12.0)
    lk_out = link["outputs"]
    assert 95.0 < lk_out["fspl_db"] < 105.0, f"Unexpected 28 GHz 100m FSPL: {link}"
    assert lk_out["pr_radar_dbm"] < 0.0

    # 8. Linear phased array (N=8, d=0.5 lambda, theta0=30 deg)
    arr = rf_calc_mod.calc_linear_phased_array(n_elements=8, d_over_lambda=0.5, steer_deg=30.0)
    a_out = arr["outputs"]
    assert 10.0 < a_out["approx_hpbw_deg"] < 18.0, f"Unexpected 8-elem HPBW: {arr}"
    assert abs(a_out["progressive_phase_deg"] - (-90.0)) < 0.5
    assert a_out["grating_lobe_free_at_steer"] is True

    # 9. Dispatch helper
    routed = rf_calc_mod.run_relevant_calculators(
        model_id="sm_pyaedt_patch",
        category="hfss_pyaedt",
        query="Design a 2.45 GHz inset-fed microstrip patch on FR-4 er=4.4 h=1.6 mm",
    )
    assert routed is not None and routed["calculator_name"] == "calc_microstrip_patch"
    print("  [PASS] All 8 deterministic RF calculator functions + router verified.")


def test_persistent_auth_restart_and_https_cookie() -> None:
    orig_tier = plans_mod.get_dev_tier()
    env_keys = (
        "SUPABASE_URL",
        "SUPABASE_KEY",
        "ADMIN_PASSWORD",
        "SESSION_SECRET",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "DEV_MODE",
    )
    saved_env = {k: os.environ.get(k) for k in env_keys}

    had_auth = auth_mod.AUTH_DIR.is_dir()
    auth_backup: Path | None = None
    if had_auth:
        auth_backup = Path(tempfile.mkdtemp(prefix="rf_auth_v2_bak_"))
        shutil.copytree(auth_mod.AUTH_DIR, auth_backup / "_auth")

    had_bill = billing_mod.BILLING_DIR.is_dir()
    bill_backup: Path | None = None
    if had_bill:
        bill_backup = Path(tempfile.mkdtemp(prefix="rf_bill_v2_bak_"))
        shutil.copytree(billing_mod.BILLING_DIR, bill_backup / "_billing")

    supa_state = supa_test_mod.MockSupabaseState(expose_openapi=True)
    supa_state.tables["users"] = []
    supa_state.table_columns["users"] = [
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
    server = ThreadingHTTPServer(("127.0.0.1", 0), supa_test_mod._make_handler(supa_state))
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()

    try:
        os.environ["SUPABASE_URL"] = f"http://127.0.0.1:{port}"
        os.environ["SUPABASE_KEY"] = supa_test_mod.TEST_SUPA_KEY
        os.environ["ADMIN_PASSWORD"] = "render-restart-admin-pw"
        os.environ.pop("SESSION_SECRET", None)
        os.environ["GEMINI_API_KEY"] = "stable-gemini-key-xyz"
        os.environ["DEV_MODE"] = "false"
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        if billing_mod.BILLING_DIR.exists():
            shutil.rmtree(billing_mod.BILLING_DIR, ignore_errors=True)

        # Deterministic signing secret must be stable across calls
        secret1, src1 = auth_mod._get_signing_secret_with_source()
        secret2, src2 = auth_mod._get_signing_secret_with_source()
        assert secret1 == secret2 and len(secret1) == 32
        assert src1 == src2 and "derived" in src1

        client = TestClient(server_mod.app, base_url="https://testserver")

        # 1. Signup via /api/auth/signup with mixed-case email
        r_signup = client.post(
            "/api/auth/signup",
            json={
                "full_name": "Rohan Kulkarni",
                "email": "  Rohan.K@Example.COM ",
                "password": "my_secure_password_99",
            },
            headers={"X-Forwarded-Proto": "https"},
        )
        assert r_signup.status_code == 200, r_signup.text
        assert r_signup.json()["user"]["email"] == "rohan.k@example.com"
        cookie_hdr = r_signup.headers.get("set-cookie", "").lower()
        assert "rf_session=" in cookie_hdr
        assert "httponly" in cookie_hdr
        assert "secure" in cookie_hdr
        assert "max-age=7776000" in cookie_hdr

        # Localhost (no X-Forwarded-Proto) should NOT set Secure flag
        local_client = TestClient(server_mod.app)
        r_local = local_client.post(
            "/api/auth/signin",
            json={"email": "rohan.k@example.com", "password": "my_secure_password_99"},
        )
        assert r_local.status_code == 200, r_local.text
        local_cookie_hdr = r_local.headers.get("set-cookie", "").lower()
        assert "httponly" in local_cookie_hdr and "secure" not in local_cookie_hdr

        # Confirm user was written to Supabase `users` table
        supa_users = supa_state.tables.get("users", [])
        assert any(u.get("email") == "rohan.k@example.com" for u in supa_users)

        # 2. Simulate Render sleep/restart: wipe local _auth and _billing caches, reload auth module
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        if billing_mod.BILLING_DIR.exists():
            shutil.rmtree(billing_mod.BILLING_DIR, ignore_errors=True)
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()

        # Cookie from BEFORE the restart must STILL authenticate cleanly via /api/auth/me!
        r_me = client.get("/api/auth/me")
        assert r_me.status_code == 200, r_me.text
        assert r_me.json()["authenticated"] is True
        assert r_me.json()["user"]["email"] == "rohan.k@example.com"

        # 3. Fresh device signin after local disk wipe must query Supabase `users` and succeed
        fresh_client = TestClient(server_mod.app)
        r_signin = fresh_client.post(
            "/api/auth/signin",
            json={"email": "ROHAN.K@example.com", "password": "my_secure_password_99"},
        )
        assert r_signin.status_code == 200, r_signin.text
        assert r_signin.json()["authenticated"] is True

        # 4. If Supabase `users` fails on signup, return HTTP 503 instead of silent fallback
        supa_state.table_columns.pop("users", None)
        supa_state.tables.pop("users", None)
        cloud_mod.clear_schema_cache()
        r_fail = fresh_client.post(
            "/api/auth/signup",
            json={"full_name": "Fail User", "email": "fail@example.com", "password": "password123"},
        )
        assert r_fail.status_code == 503, f"Expected 503 on Supabase users error, got {r_fail.status_code}: {r_fail.text}"

        print("  [PASS] Persistent 90-day auth cookie, HTTPS Secure flag, simulated Render restart & Supabase-first users verified.")
    finally:
        server.shutdown()
        plans_mod.set_dev_tier(orig_tier)
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        if auth_backup and (auth_backup / "_auth").exists():
            shutil.copytree(auth_backup / "_auth", auth_mod.AUTH_DIR)
            shutil.rmtree(auth_backup, ignore_errors=True)
        if billing_mod.BILLING_DIR.exists():
            shutil.rmtree(billing_mod.BILLING_DIR, ignore_errors=True)
        if bill_backup and (bill_backup / "_billing").exists():
            shutil.copytree(bill_backup / "_billing", billing_mod.BILLING_DIR)
            shutil.rmtree(bill_backup, ignore_errors=True)


def test_all_32_super_models_and_previews() -> None:
    orig_tier = plans_mod.get_dev_tier()
    try:
        catalog = super_mod.list_super_models()
        assert catalog["total"] == 32, f"Expected 32 super models, got {catalog['total']}"
        client = TestClient(server_mod.app, base_url="https://testserver")

        # Free tier: Preview Sample must work for EVERY ONE of the 32 super models
        plans_mod.set_dev_tier("free")
        for m in catalog["models"]:
            mid = m["id"]
            sys_prompt = m.get("system_prompt", "")
            assert "Assumptions" in sys_prompt and "Verified Calculations" in sys_prompt, f"Thin prompt on {mid}"
            assert "50-ohm" in sys_prompt or "50 Ω" in sys_prompt, f"Missing 50-ohm constraint on {mid}"

            r_prev = client.get(f"/api/super-models/{mid}/preview")
            assert r_prev.status_code == 200, f"Preview failed for {mid}: {r_prev.text}"
            pdata = r_prev.json()
            assert "run HFSS simulations locally on your machine" in pdata["honest_note"]
            assert pdata["sample_code"] and len(pdata["sample_code"]) > 40
            if str(pdata.get("artifact_filename", "")).endswith(".py"):
                ast.parse(pdata["sample_code"])

        # Pro tier: Run representative math-heavy super model and verify verified_calculations
        plans_mod.set_dev_tier("pro")
        target_mid = catalog["models"][0]["id"]
        for m in catalog["models"]:
            if "patch" in m["id"]:
                target_mid = m["id"]
                break
        r_run = client.post(
            f"/api/super-models/{target_mid}/run",
            json={"query": "Design a 2.45 GHz microstrip patch on FR-4 er=4.4 h=1.6 mm"},
        )
        assert r_run.status_code == 200, r_run.text
        rdata = r_run.json()
        assert rdata.get("verified_calculations") is not None
        assert rdata["verified_calculations"]["calculator_name"] == "calc_microstrip_patch"
        assert "run HFSS simulations locally on your machine" in rdata.get("honest_note", "")
        if str(rdata.get("artifact_filename", "")).endswith(".py"):
            ast.parse(rdata["artifact_content"])

        print("  [PASS] All 32 Super Models hardened prompts, AST-valid scripts, Free Preview Samples & verified_calculations verified.")
    finally:
        plans_mod.set_dev_tier(orig_tier)


def test_zero_cdn_static() -> None:
    static_dir = PROJECT_ROOT / "05_web_app" / "static"
    for fp in static_dir.rglob("*"):
        if fp.is_file() and fp.suffix.lower() in {".html", ".js", ".css"}:
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            matches = re.findall(r"https?://[^\s'\"<>]+", txt)
            assert not matches, f"External URL found in {fp}: {matches}"
    index_html = (static_dir / "index.html").read_text(encoding="utf-8")
    assert "superModelPreviewModal" in index_html
    assert "skillVerifiedCalcsCard" in index_html
    assert "Download .py Script" in index_html
    print("  [PASS] Zero-CDN static check & UI hooks verified.")


def test_strict_4col_supabase_users_schema() -> None:
    """Verify signup/me/signin against a strict 4-column Supabase `users` table (id, email, full_name, password_hash)."""
    orig_tier = plans_mod.get_dev_tier()
    env_keys = ("SUPABASE_URL", "SUPABASE_KEY", "ADMIN_PASSWORD", "DEV_MODE")
    saved_env = {k: os.environ.get(k) for k in env_keys}

    had_auth = auth_mod.AUTH_DIR.is_dir()
    auth_backup: Path | None = None
    if had_auth:
        auth_backup = Path(tempfile.mkdtemp(prefix="rf_auth_4col_bak_"))
        shutil.copytree(auth_mod.AUTH_DIR, auth_backup / "_auth")

    supa_state = supa_test_mod.MockSupabaseState(expose_openapi=False)
    supa_state.tables["users"] = []
    supa_state.table_columns["users"] = ["id", "email", "full_name", "password_hash"]
    server = ThreadingHTTPServer(("127.0.0.1", 0), supa_test_mod._make_handler(supa_state))
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()

    try:
        os.environ["SUPABASE_URL"] = f"http://127.0.0.1:{port}"
        os.environ["SUPABASE_KEY"] = supa_test_mod.TEST_SUPA_KEY
        os.environ["ADMIN_PASSWORD"] = supa_test_mod.TEST_ADMIN_PW
        os.environ["DEV_MODE"] = "false"
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)

        client = TestClient(server_mod.app)
        # Also test sending `name` alias on /api/auth/signup
        r_signup = client.post(
            "/api/auth/signup",
            json={
                "name": "Priya Nair",
                "email": "priya.nair@example.com",
                "password": "strict_schema_pass_1",
            },
        )
        assert r_signup.status_code == 200, r_signup.text
        body = r_signup.json()
        assert body["user"]["full_name"] == "Priya Nair"
        assert body["user"]["name"] == "Priya Nair"

        rows = supa_state.tables.get("users", [])
        assert len(rows) == 1, f"Expected 1 user row, got {rows}"
        row = rows[0]
        assert {"id", "email", "full_name", "password_hash"}.issubset(set(row.keys())), f"Missing keys: {set(row.keys())}"
        assert "name" not in row and "user_id" not in row, f"Unexpected legacy keys in row: {set(row.keys())}"
        parsed_uuid = uuid.UUID(str(row["id"]))
        assert parsed_uuid.version == 4, f"Expected UUID4, got {row['id']}"
        assert row["email"] == "priya.nair@example.com"
        assert row["full_name"] == "Priya Nair"

        # Wipe local _auth cache; verify /api/auth/me and /api/auth/signin work from strict 4-col Supabase
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        r_me = client.get("/api/auth/me")
        assert r_me.status_code == 200 and r_me.json()["authenticated"] is True
        assert r_me.json()["user"]["name"] == "Priya Nair"

        c2 = TestClient(server_mod.app)
        r_signin = c2.post(
            "/api/auth/signin",
            json={"email": "priya.nair@example.com", "password": "strict_schema_pass_1"},
        )
        assert r_signin.status_code == 200 and r_signin.json()["authenticated"] is True

        # Verify Supabase insert rejection returns HTTP 503 with exact error detail (no silent disk fallback)
        supa_state.table_columns.pop("users", None)
        supa_state.tables.pop("users", None)
        cloud_mod.clear_schema_cache()
        r_err = c2.post(
            "/api/auth/signup",
            json={"full_name": "Blocked User", "email": "blocked@example.com", "password": "password123"},
        )
        assert r_err.status_code == 503, r_err.text
        assert "HTTP 404" in r_err.json().get("detail", ""), r_err.text
        assert not (auth_mod.AUTH_DIR / "users.json").exists() or "blocked@example.com" not in (
            auth_mod.AUTH_DIR / "users.json"
        ).read_text(encoding="utf-8")

        print("  [PASS] Strict 4-column Supabase users schema (id UUID4, email, full_name, password_hash) + 503 error verified.")
    finally:
        server.shutdown()
        plans_mod.set_dev_tier(orig_tier)
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        cloud_mod.clear_schema_cache()
        billing_mod.clear_active_code_cache()
        if auth_mod.AUTH_DIR.exists():
            shutil.rmtree(auth_mod.AUTH_DIR, ignore_errors=True)
        if auth_backup and (auth_backup / "_auth").exists():
            shutil.copytree(auth_backup / "_auth", auth_mod.AUTH_DIR)
            shutil.rmtree(auth_backup, ignore_errors=True)


def main() -> None:
    print("Running v2 verification suite...")
    test_rf_calculators_textbook_values()
    test_persistent_auth_restart_and_https_cookie()
    test_strict_4col_supabase_users_schema()
    test_all_32_super_models_and_previews()
    test_zero_cdn_static()
    print("ALL v2 CHECKS PASSED (100%).")


if __name__ == "__main__":
    main()
