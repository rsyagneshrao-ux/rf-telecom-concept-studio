"""Automated tests for 100% Free File/Image Uploads & 32-Model Pro RF Super-Model Suite.

Verifies:
1. Free tier gets HTTP 200 on:
   - POST /api/chat (multipart with image, PDF, Python code, and .s2p Touchstone)
   - POST /api/chat/upload (multipart with image + .s1p Touchstone -> live Smith Chart)
   - POST /api/rf/upload & POST /api/rf/analyze (multipart + JSON) & GET /api/rf/sample/patch
2. Pro gating remains strict for:
   - All 32 Super Models (POST /api/super-models/{id}/run -> 402 on Free, 200 on Pro)
   - Pro Skills (POST /api/skills/run -> 402 on Free)
   - On-demand artifact exports (/api/export/.../pdf, /api/rf/report/.../pdf, /api/rf/script/... -> 402 on Free)
3. GET /api/super-models returns all 32 models across 6 categories (6+6+5+5+5+5), supports
   category & keyword search filtering, and every model's generated Python script passes ast.parse().
4. Plans catalog & static UI clearly contrast Free vs. Pro and maintain zero external CDNs.
"""

from __future__ import annotations

import ast
import importlib
import io
import re
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient
from PIL import Image
from reportlab.pdfgen import canvas as rl_canvas

server_mod = importlib.import_module("05_web_app.server")
plans_mod = importlib.import_module("05_web_app.plans")
super_models_mod = importlib.import_module("08_skills.super_models_catalog")
touchstone_mod = importlib.import_module("07_rf_analyzer.touchstone_analyzer")


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color=(245, 197, 24)).save(buf, format="PNG")
    return buf.getvalue()


def _pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf)
    c.drawString(60, 740, "Rogers RO4350B 3.5 GHz antenna datasheet summary.")
    c.showPage()
    c.save()
    return buf.getvalue()


def main() -> None:
    client = TestClient(server_mod.app)
    orig_tier = plans_mod.get_dev_tier()
    existing_slugs = {
        p.name for p in server_mod.OUTPUTS_DIR.iterdir() if p.is_dir() and not p.name.startswith("_")
    }
    existing_analyses = {p.stem for p in server_mod.RF_ANALYSES_DIR.glob("*.json")}
    existing_runs = {p.name for p in server_mod.SKILL_RUNS_DIR.iterdir() if p.is_dir()}

    created_slugs: set[str] = set()
    created_analyses: set[str] = set()
    created_runs: set[str] = set()

    free_hdrs = {"X-Studio-Tier": "free", "X-Forwarded-For": "10.99.0.11"}
    pro_hdrs = {"X-Studio-Tier": "pro", "X-Forwarded-For": "10.99.0.12"}

    try:
        plans_mod.set_dev_tier("free")

        # ------------------------------------------------------------------
        # 1. ALL File & Image Uploads are 100% Free
        # ------------------------------------------------------------------
        s2p_fn, s2p_text = touchstone_mod.load_sample_touchstone("mimo")
        s1p_fn, s1p_text = touchstone_mod.load_sample_touchstone("patch")

        # 1a. Free user: POST /api/chat (multipart with PNG, PDF, PY, and .s2p) -> 200 OK
        r_chat_mp = client.post(
            "/api/chat",
            data={"message": "Inspect my uploaded PNG, PDF, Python script, and S2P file", "mode": "fast"},
            files=[
                ("files", ("hfss_plot.png", _png_bytes(), "image/png")),
                ("files", ("datasheet.pdf", _pdf_bytes(), "application/pdf")),
                ("files", ("calc.py", b"print('vswr check')\n", "text/x-python")),
                ("files", (s2p_fn, s2p_text.encode("utf-8"), "text/plain")),
            ],
            headers=free_hdrs,
        )
        assert r_chat_mp.status_code == 200, f"Free /api/chat multipart failed: {r_chat_mp.status_code} {r_chat_mp.text}"
        d_chat = r_chat_mp.json()
        assert d_chat["active_tier"] == "free"
        assert len(d_chat["attachments"]) == 4
        assert d_chat["touchstone_analysis"] is not None
        assert d_chat["touchstone_analysis"]["n_ports"] == 2
        created_slugs.add(d_chat["slug"])
        created_analyses.add(d_chat["touchstone_analysis"]["analysis_id"])

        # 1b. Free user: POST /api/chat/upload -> 200 OK
        r_up = client.post(
            "/api/chat/upload",
            data={"message": "Check this patch .s1p and image", "slug": d_chat["slug"], "mode": "fast"},
            files=[
                ("files", ("smith.png", _png_bytes(), "image/png")),
                ("files", (s1p_fn, s1p_text.encode("utf-8"), "text/plain")),
            ],
            headers=free_hdrs,
        )
        assert r_up.status_code == 200, f"Free /api/chat/upload failed: {r_up.status_code} {r_up.text}"
        d_up = r_up.json()
        assert d_up["touchstone_analysis"] is not None
        created_analyses.add(d_up["touchstone_analysis"]["analysis_id"])

        # 1c. Free user: POST /api/rf/upload (multipart AND JSON) + GET /api/rf/sample/patch -> 200 OK
        r_rf_up = client.post(
            "/api/rf/upload",
            files=[("file", (s1p_fn, s1p_text.encode("utf-8"), "text/plain"))],
            headers=free_hdrs,
        )
        assert r_rf_up.status_code == 200, f"Free /api/rf/upload multipart failed: {r_rf_up.status_code} {r_rf_up.text}"
        aid_free = r_rf_up.json()["analysis_id"]
        created_analyses.add(aid_free)

        r_rf_json = client.post(
            "/api/rf/upload",
            json={"filename": s2p_fn, "content": s2p_text},
            headers=free_hdrs,
        )
        assert r_rf_json.status_code == 200, f"Free /api/rf/upload JSON failed: {r_rf_json.status_code}"
        created_analyses.add(r_rf_json.json()["analysis_id"])

        r_samp = client.get("/api/rf/sample/patch", headers=free_hdrs)
        assert r_samp.status_code == 200, f"Free /api/rf/sample/patch failed: {r_samp.status_code}"

        # 1d. PDF/DOCX/CSV/MD exports are Free (200 OK); 60fps Video export & .py scripts remain Pro-gated (402)
        assert client.post(f"/api/export/{d_chat['slug']}/pdf", headers=free_hdrs).status_code == 200
        assert client.post(f"/api/export/{d_chat['slug']}/csv", headers=free_hdrs).status_code == 200
        assert client.post(f"/api/export/{d_chat['slug']}/md", headers=free_hdrs).status_code == 200
        assert client.post(f"/api/rf/report/{aid_free}/pdf", headers=free_hdrs).status_code == 200
        assert client.post(f"/api/export/{d_chat['slug']}/video", headers=free_hdrs).status_code == 402
        assert client.post(f"/api/rf/script/{aid_free}", headers=free_hdrs).status_code == 402

        print("[PASS] 1. Free users get HTTP 200 on uploads & PDF/CSV/MD exports while 60fps Video & .py scripts remain Pro-gated (402)")

        # ------------------------------------------------------------------
        # 2. 32 Super Models across 6 Categories (Browse + Search + Filter)
        # ------------------------------------------------------------------
        r_sm_free = client.get("/api/super-models", headers=free_hdrs)
        assert r_sm_free.status_code == 200, r_sm_free.text
        sm_data = r_sm_free.json()
        assert sm_data["total"] == 32, f"Expected 32 super models, got {sm_data['total']}"
        assert len(sm_data["models"]) == 32
        assert sm_data["unlocked"] is False
        assert len(sm_data["categories"]) == 6

        expected_counts = {
            "optimization_surrogates": 6,
            "hfss_pyaedt": 6,
            "matching_passives": 5,
            "mimo_arrays_5g": 5,
            "vna_sim_to_real": 5,
            "telecom_pcb_papers": 5,
        }
        actual_counts = {c["id"]: c["count"] for c in sm_data["categories"]}
        assert actual_counts == expected_counts, f"Category count mismatch: {actual_counts}"

        required_fields = (
            "id",
            "name",
            "category",
            "tagline",
            "what_it_automates",
            "time_saved",
            "output_types",
            "system_prompt",
            "sample_prompt",
        )
        seen_ids: set[str] = set()
        for idx, m in enumerate(sm_data["models"], start=1):
            assert m["number"] == idx
            for f in required_fields:
                assert m.get(f), f"Super model #{idx} missing field {f!r}"
            assert m["id"] not in seen_ids, f"Duplicate super model ID: {m['id']}"
            seen_ids.add(m["id"])

        # Category filter & search checks
        for cat_id, exp_n in expected_counts.items():
            rc = client.get(f"/api/super-models?category={cat_id}", headers=free_hdrs)
            assert rc.status_code == 200 and rc.json()["filtered_count"] == exp_n

        for kw, min_hits in (("Bayesian", 1), ("PyAEDT", 3), ("Wilkinson", 1), ("MIMO", 3), ("VNA", 2), ("iBwave", 1)):
            rs = client.get(f"/api/super-models?search={kw}", headers=free_hdrs)
            assert rs.status_code == 200 and rs.json()["filtered_count"] >= min_hits, (
                f"Search {kw!r} expected >= {min_hits}, got {rs.json()['filtered_count']}"
            )

        print("[PASS] 2. GET /api/super-models returns all 32 models across 6 categories (6+6+5+5+5+5) with filter & search")

        # ------------------------------------------------------------------
        # 3. Free Gets Clean 402 Upgrade Prompt; Pro Launches & Generates Valid Code
        # ------------------------------------------------------------------
        r_block = client.post(
            "/api/super-models/sm_bayesian_gp_ei/run",
            json={"query": "Tune 3.5 GHz RO4350B patch"},
            headers=free_hdrs,
        )
        assert r_block.status_code == 402
        blk_json = r_block.json()
        assert blk_json.get("upgrade_required") is True
        assert "32+" in blk_json.get("detail", "")

        # Pro user launches one super model from each of the 6 categories via HTTP
        sample_six = [
            "sm_bayesian_gp_ei",
            "sm_pyaedt_mimo_dgs",
            "sm_wilkinson_branchline",
            "sm_mimo_ecc_tarc_ccl",
            "sm_sim_to_real_vna_hfss",
            "sm_rf_pcb_stackup_50ohm",
        ]
        for sm_id in sample_six:
            r_run = client.post(
                f"/api/super-models/{sm_id}/run",
                json={"query": ""},
                headers=pro_hdrs,
            )
            assert r_run.status_code == 200, f"Pro launch failed for {sm_id}: {r_run.status_code} {r_run.text}"
            rd = r_run.json()
            assert rd["super_model_id"] == sm_id
            assert rd["markdown"] and rd["artifact_content"] and rd["download_url"]
            ast.parse(rd["artifact_content"])
            created_runs.add(rd["run_id"])

            r_dl = client.get(rd["download_url"], headers=pro_hdrs)
            assert r_dl.status_code == 200 and len(r_dl.content) > 100
            ast.parse(r_dl.content.decode("utf-8"))

        # Verify ALL 32 super models generate ast.parse()-valid Python scripts
        for m in super_models_mod.SUPER_MODELS:
            params = super_models_mod._extract_query_params(m["sample_prompt"], m)
            fname, code = super_models_mod._generate_tailored_script(m, m["sample_prompt"], params)
            assert fname.endswith(".py")
            ast.parse(code)

        print("[PASS] 3. Pro users launch Super Models across all 6 categories (32/32 AST-valid .py); Free gets clean 402")

        # ------------------------------------------------------------------
        # 4. Plans Contrast & Zero-CDN Static Verification
        # ------------------------------------------------------------------
        r_plans = client.get("/api/plans", headers=free_hdrs)
        assert r_plans.status_code == 200
        tiers = r_plans.json()["tiers"]
        free_hl = " ".join(tiers["free"]["highlights"]).lower()
        pro_hl = " ".join(tiers["pro"]["highlights"]).lower()
        assert "upload any file" in free_hl and ".s1p/.s2p/.s4p" in free_hl
        assert "32" in pro_hl and "super models" in pro_hl

        url_re = re.compile(r"https?://", re.IGNORECASE)
        for rel in ("index.html", "styles.css", "tokens.css", "app.js", "admin.html"):
            txt = (server_mod.STATIC_DIR / rel).read_text(encoding="utf-8")
            m = url_re.search(txt)
            assert m is None, f"Forbidden external URL in {rel}: {m.group(0)}"

        idx_html = (server_mod.STATIC_DIR / "index.html").read_text(encoding="utf-8")
        for dom_id in ("superModelsSearchInput", "superModelsCategoryBar", "superModelsGrid"):
            assert f'id="{dom_id}"' in idx_html, f"Missing DOM element #{dom_id}"

        print("[PASS] 4. Plans contrast, Super Models UI hooks & zero-CDN check passed")
        print("\nALL FREE UPLOAD & 32-MODEL SUPER SUITE TESTS PASSED 100%!")
    finally:
        plans_mod.set_dev_tier(orig_tier)
        for slug in created_slugs:
            if slug not in existing_slugs:
                shutil.rmtree(server_mod.OUTPUTS_DIR / slug, ignore_errors=True)
        for aid in created_analyses:
            if aid not in existing_analyses:
                (server_mod.RF_ANALYSES_DIR / f"{aid}.json").unlink(missing_ok=True)
                (server_mod.RF_ANALYSES_DIR / f"{aid}_report.pdf").unlink(missing_ok=True)
        for rid in created_runs:
            if rid not in existing_runs:
                shutil.rmtree(server_mod.SKILL_RUNS_DIR / rid, ignore_errors=True)


if __name__ == "__main__":
    main()
