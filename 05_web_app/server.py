"""FastAPI web dashboard backend for the RF & Telecom Concept Studio.

Key capabilities:
- Fast Chat First: ``POST /api/chat`` and ``POST /api/generate`` create ONLY
  ``concept.json``, ``motion_interactive.html``, and ``chat_history.json`` by default —
  never building PDF, DOCX, video, GIF, or Anki CSV unless explicitly requested.
- Multi-Provider Free AI Router & BYOK: Delegates reasoning to ``01_explainer/model_router.py``
  (Gemini Thinking + Google Search Grounding, OpenAI ChatGPT, Groq fast fallback, OpenRouter
  fallback, or transparent offline synthesis), honoring optional ``X-Gemini-Key``,
  ``X-OpenAI-Key``, ``X-Groq-Key``, and ``X-OpenRouter-Key`` headers without ever logging or
  persisting user keys.
- Simplified 2-Plan Access & Direct UPI Billing: Free (₹0 / forever — 60 fps animations always
  free!) vs. Pro Plan (₹299 / 3 months, or ₹49 / 3 months for Verified Students) with Direct
  UPI QR code payments, Student ID/Fee Receipt verification, private ``/admin`` owner approval
  panel, and 90-day ``RFPRO-XXXX-XXXX`` access codes.
- Touchstone (.s1p/.s2p/.s4p) Analyzer + Python Exporter, Workspace Projects, Custom Skills
  Hub, and Plugins & Connectors: Wired cleanly via ``importlib.import_module`` and
  ``workspace_store`` with graceful handling for parallel sibling modules.
"""

from __future__ import annotations

import asyncio
import base64
import email.parser
import email.policy
import importlib
import json
import os
import re
import sys
import threading
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from . import analytics, auth, billing_store, file_ingestor, plans, workspace_store
from .rate_limiter import rate_limiter

WEB_APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = WEB_APP_DIR.parent
STATIC_DIR = WEB_APP_DIR / "static"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
RF_ANALYSES_DIR = OUTPUTS_DIR / "_rf_analyses"
SKILL_RUNS_DIR = OUTPUTS_DIR / "_skill_runs"

STATIC_DIR.mkdir(parents=True, exist_ok=True)
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
RF_ANALYSES_DIR.mkdir(parents=True, exist_ok=True)
SKILL_RUNS_DIR.mkdir(parents=True, exist_ok=True)

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _load_env_file() -> None:
    """Load <project_root>/.env into os.environ via python-dotenv or stdlib fallback."""
    env_path = PROJECT_ROOT / ".env"
    if not env_path.is_file():
        return
    try:
        dotenv_mod = importlib.import_module("dotenv")
        dotenv_mod.load_dotenv(dotenv_path=env_path, override=False)
        return
    except Exception:
        pass

    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except Exception:
        pass


_load_env_file()

schema_utils = importlib.import_module("00_spec.schema_utils")
explainer = importlib.import_module("01_explainer.explainer")
gemini_engine = importlib.import_module("01_explainer.gemini_engine")
html_generator = importlib.import_module("02_motion.html_generator")
plot_renderer = importlib.import_module("02_motion.plot_renderer")
artifact_builder = importlib.import_module("03_artifacts.artifact_builder")
math_renderer = importlib.import_module("03_artifacts.math_renderer")

_OPTIONAL_MODULES: dict[str, Any] = {}


def _optional_import(module_name: str) -> Any | None:
    """Safely import a sibling module, retrying if not yet created during parallel builds."""
    cached = _OPTIONAL_MODULES.get(module_name)
    if cached is not None:
        return cached
    try:
        importlib.invalidate_caches()
        mod = importlib.import_module(module_name)
        _OPTIONAL_MODULES[module_name] = mod
        return mod
    except Exception:
        return None


def _require_optional(module_name: str, friendly_label: str) -> Any:
    mod = _optional_import(module_name)
    if mod is None:
        raise HTTPException(
            status_code=503,
            detail=f"{friendly_label} ({module_name}) is currently unavailable or initializing.",
        )
    return mod


# Matplotlib is not thread-safe; serialize equation renders and export builds.
_RENDER_LOCK = threading.Lock()
_ANALYSIS_LOCK = threading.Lock()
_RF_ANALYSES: dict[str, dict[str, Any]] = {}
_SKILL_RUNS: dict[str, dict[str, Any]] = {}

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
_EQ_ID_RE = re.compile(r"^eq[0-9]{1,6}$")
_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")
_MAX_SLUG_LEN = 120
_MAX_TOUCHSTONE_BYTES = 10 * 1024 * 1024
_PLACEHOLDER_BYOK_VALUES = frozenset(
    {
        "null",
        "none",
        "undefined",
        "changeme",
        "replace_me",
        "your_gemini_api_key_here",
        "your_openai_api_key_here",
        "your_groq_api_key_here",
        "your_openrouter_api_key_here",
        "your-api-key-here",
    }
)

ALLOWED_KEYFRAMES = frozenset({"frame_start.png", "frame_mid.png", "frame_peak.png"})

RF_PRESETS: tuple[dict[str, str], ...] = (
    {
        "label": "TE10 Waveguide",
        "query": "TE10 rectangular waveguide mode",
        "engine_type": "waveguide_te10",
    },
    {
        "label": "Smith Chart Stub Matching",
        "query": "Smith chart stub matching",
        "engine_type": "smith_stub_matching",
    },
    {
        "label": "5G MIMO DGS Isolation",
        "query": "5G MIMO DGS isolation",
        "engine_type": "mimo_dgs_isolation",
    },
    {
        "label": "Phased Array Beam Steering",
        "query": "Phased array beam steering",
        "engine_type": "phased_array_steering",
    },
    {
        "label": "GPR Gaussian Monocycle",
        "query": "GPR Gaussian monocycle pulse",
        "engine_type": "gpr_monocycle_pulse",
    },
)

DOWNLOAD_FORMATS: dict[str, tuple[str, str, str]] = {
    "pdf": ("study_guide.pdf", "application/pdf", "PDF"),
    "docx": (
        "study_guide.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "DOCX",
    ),
    "video": ("motion_clip.mp4", "video/mp4", "60fps Video"),
    "gif": ("motion_clip.gif", "image/gif", "GIF"),
    "md": ("explanation.md", "text/markdown; charset=utf-8", "MD"),
    "csv": ("cue_cards.csv", "text/csv; charset=utf-8", "Anki CSV"),
}

DOWNLOAD_ALIASES: dict[str, str] = {
    "anki": "csv",
    "anki_csv": "csv",
    "word": "docx",
    "markdown": "md",
    "mp4": "video",
}

EXPORTABLE_FORMATS = frozenset({"pdf", "docx", "video", "gif", "csv", "md"})


class GenerateRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=300)
    mode: str = Field(default="fast")
    generate_mp4: bool = False
    force: bool = False
    provider: str | None = None
    model: str | None = None
    project_id: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    slug: str | None = None
    mode: str = Field(default="fast")
    provider: str | None = None
    model: str | None = None
    project_id: str | None = None


class DevTierRequest(BaseModel):
    tier: str = Field(..., min_length=2, max_length=32)


class RedeemCodeRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=40)


class RestoreProRequest(BaseModel):
    identifier: str | None = Field(default=None, max_length=254)
    code: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)


class CollegeVerifyEmailRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    college_name: str = Field(default="", max_length=200)


class AuthRegisterRequest(BaseModel):
    full_name: str = Field(default="", max_length=120)
    name: str | None = Field(default=None, max_length=120)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=6, max_length=200)


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=200)


class AdminLoginRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)


class AdminRejectRequest(BaseModel):
    reason: str = Field(default="", max_length=400)


class AdminGenerateCodeRequest(BaseModel):
    note: str = Field(default="Owner Pro Access", max_length=200)
    email: str = Field(default="", max_length=200)
    plan_type: str = Field(default="owner", max_length=32)


class SkillRunRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000)
    skill_id: str | None = None
    params: dict[str, Any] | None = None
    project_id: str | None = None
    provider: str | None = None
    model: str | None = None


class SuperModelRunRequest(BaseModel):
    query: str = Field(default="", max_length=3000)
    project_id: str | None = None
    provider: str | None = None
    model: str | None = None


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., max_length=160)
    description: str = Field(default="", max_length=2000)
    substrate: str = Field(default="Rogers RO4350B", max_length=200)
    target_band: str = Field(default="3.5 GHz (5G n78)", max_length=200)
    solver: str = Field(default="Ansys HFSS", max_length=200)
    instructions: str = Field(default="", max_length=8000)


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    substrate: str | None = Field(default=None, max_length=200)
    target_band: str | None = Field(default=None, max_length=200)
    solver: str | None = Field(default=None, max_length=200)
    instructions: str | None = Field(default=None, max_length=8000)
    threads: list[dict[str, Any]] | None = None
    scans: list[dict[str, Any]] | None = None
    scripts: list[dict[str, Any]] | None = None


class ProjectLinkRequest(BaseModel):
    item_type: str = Field(..., min_length=1, max_length=32)
    item: dict[str, Any]


class CustomSkillCreateRequest(BaseModel):
    name: str = Field(..., max_length=160)
    description: str = Field(default="", max_length=1000)
    trigger_keywords: list[str] | str = Field(default_factory=list)
    system_instructions: str = Field(..., max_length=12000)
    enabled: bool = True
    category: str = Field(default="custom", max_length=64)


class CustomSkillUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    trigger_keywords: list[str] | str | None = None
    system_instructions: str | None = Field(default=None, max_length=12000)
    enabled: bool | None = None
    category: str | None = Field(default=None, max_length=64)


class SkillToggleRequest(BaseModel):
    enabled: bool


class PluginUpdateRequest(BaseModel):
    enabled: bool | None = None
    config: dict[str, Any] | None = None


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_format(fmt: str) -> str:
    cleaned = (fmt or "").strip().lower()
    return DOWNLOAD_ALIASES.get(cleaned, cleaned)


def _normalize_mode(mode: str | None) -> str:
    cleaned = (mode or "fast").strip().lower()
    if cleaned in ("fast", "deep_research", "pro_skills"):
        return cleaned
    return "fast"


def _normalize_pref(val: str | None) -> str | None:
    cleaned = (val or "").strip()
    if not cleaned or cleaned.lower() == "auto":
        return None
    return cleaned


def _extract_byok_keys(request: Request | None) -> dict[str, str]:
    """Read optional BYOK headers without ever logging or storing them."""
    if request is None:
        return {}
    out: dict[str, str] = {}
    mapping = (
        ("gemini", "X-Gemini-Key"),
        ("openai", "X-OpenAI-Key"),
        ("groq", "X-Groq-Key"),
        ("openrouter", "X-OpenRouter-Key"),
    )
    for k, hdr in mapping:
        val = (request.headers.get(hdr) or "").strip()
        if val and "\x00" not in val and val.lower() not in _PLACEHOLDER_BYOK_VALUES:
            out[k] = val
    return out


def _client_key(request: Request) -> str:
    forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    if forwarded:
        return forwarded[:128]
    if request.client and request.client.host:
        return str(request.client.host)[:128]
    return "local"


def _extract_pro_code(request: Request) -> str | None:
    hdr = (request.headers.get("X-Pro-Code") or "").strip()
    if hdr:
        return hdr
    cookie_code = (request.cookies.get("rf_pro_code") or "").strip()
    return cookie_code or None


def _is_admin_owner_session(request: Request) -> bool:
    admin_cookie = (request.cookies.get(auth.ADMIN_SESSION_COOKIE_NAME) or "").strip()
    if admin_cookie and auth.verify_admin_session_token(admin_cookie):
        return True
    return False


def _active_pro_access(request: Request) -> dict[str, Any] | None:
    code = _extract_pro_code(request)
    if code:
        active = billing_store.is_code_active(code)
        if active is not None:
            return active

    sess_tok = (request.cookies.get(auth.SESSION_COOKIE_NAME) or "").strip()
    if sess_tok:
        sess_info = auth.get_session_info(sess_tok)
        if sess_info and sess_info.get("plan_tier") == "pro":
            return sess_info.get("pro_access") or {
                "code": sess_info.get("pro_code") or "USER-PRO",
                "email": (sess_info.get("user") or {}).get("email"),
                "expires_at": sess_info.get("pro_expires_at"),
                "days_remaining": sess_info.get("days_left") or 90,
                "hours_remaining": sess_info.get("hours_left") or 2160,
                "provisional": bool(sess_info.get("is_provisional")),
                "is_provisional": bool(sess_info.get("is_provisional")),
            }

    if _is_admin_owner_session(request):
        return {
            "code": "OWNER-ADMIN",
            "email": "owner@admin",
            "expires_at": None,
            "days_remaining": 90,
            "hours_remaining": 2160,
            "provisional": False,
            "is_provisional": False,
            "owner_admin": True,
        }
    return None


def _active_tier(request: Request) -> str:
    pro_access = _active_pro_access(request)
    return plans.resolve_request_tier(
        request.headers.get("X-Studio-Tier"),
        pro_code_valid=bool(pro_access),
    )


def _require_admin(request: Request) -> None:
    if not billing_store.is_admin_configured():
        raise HTTPException(
            status_code=503,
            detail="ADMIN_PASSWORD is not configured in environment / .env.",
        )
    token = request.headers.get("X-Admin-Token")
    password = request.headers.get("X-Admin-Password")
    if not billing_store.verify_admin_credentials(token=token, password=password):
        raise HTTPException(status_code=401, detail="Unauthorized: invalid admin credentials.")


def _upgrade_response(tier_id: str, feature_key: str, msg: str | None = None, status_code: int = 402) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=plans.build_upgrade_payload(tier_id, feature_key, custom_message=msg),
    )


def _get_storage() -> Any | None:
    cloud_mod = _optional_import("06_storage.cloud_store")
    if cloud_mod is None or not hasattr(cloud_mod, "StudioStorage"):
        return None
    try:
        return cloud_mod.StudioStorage(OUTPUTS_DIR)
    except Exception:
        return None


def _get_provider_status(
    byok_keys: dict[str, str] | None = None,
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
) -> dict[str, Any]:
    pref_provider = _normalize_pref(preferred_provider)
    pref_model = _normalize_pref(preferred_model)
    router = _optional_import("01_explainer.model_router")
    if router is not None and hasattr(router, "get_provider_status"):
        try:
            return router.get_provider_status(
                byok_keys=byok_keys or None,
                preferred_provider=pref_provider,
                preferred_model=pref_model,
            )
        except Exception:
            pass
    base = gemini_engine.get_gemini_status()
    active = "gemini" if base.get("configured") else "offline"
    return {
        "active_provider": active,
        "selected_provider": pref_provider or active,
        "configured": bool(base.get("configured")),
        "has_api_key": bool(base.get("has_api_key")),
        "sdk_installed": bool(base.get("sdk_installed")),
        "model": pref_model or base.get("model", "gemini-3.5-flash-lite"),
        "providers": {
            "gemini": bool(base.get("configured")),
            "openai": False,
            "groq": False,
            "openrouter": False,
        },
        "available_models": {
            "gemini": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro"],
            "openai": ["gpt-4o", "gpt-4o-mini", "o3-mini"],
        },
        "env_path": base.get("env_path", str(PROJECT_ROOT / ".env")),
        "example_path": base.get("example_path", str(PROJECT_ROOT / ".env.example")),
    }


def _analyze_prompt_intent(message: str) -> dict[str, Any] | None:
    router = _optional_import("01_explainer.model_router")
    if router is not None and hasattr(router, "analyze_prompt_intent"):
        try:
            res = router.analyze_prompt_intent(message)
            if isinstance(res, dict):
                return res
        except Exception:
            pass
    return None


def _strip_attachment_filenames(
    message: str,
    ui_attachments: list[dict[str, Any]] | None = None,
) -> str:
    """Remove uploaded attachment filenames before export-intent detection so Free uploads of .docx/.csv/.pdf are never misclassified as export requests."""
    cleaned = message or ""
    if not ui_attachments:
        return cleaned
    for att in ui_attachments:
        fname = str((att or {}).get("filename") or "").strip()
        if fname:
            cleaned = re.sub(re.escape(fname), " ", cleaned, flags=re.IGNORECASE)
    return cleaned


def _detect_exports(
    message: str,
    ui_attachments: list[dict[str, Any]] | None = None,
) -> list[str]:
    target_msg = _strip_attachment_filenames(message, ui_attachments)
    analysis = _analyze_prompt_intent(target_msg)
    if analysis is not None and isinstance(analysis.get("requested_exports"), list):
        return [str(fmt) for fmt in analysis["requested_exports"] if fmt]
    router = _optional_import("01_explainer.model_router")
    if router is not None and hasattr(router, "detect_requested_exports"):
        return list(router.detect_requested_exports(target_msg))
    return list(gemini_engine.detect_requested_exports(target_msg))


def _is_export_only(message: str, formats: list[str]) -> bool:
    analysis = _analyze_prompt_intent(message)
    if analysis is not None and "export_only" in analysis:
        return bool(analysis["export_only"]) and bool(formats)
    router = _optional_import("01_explainer.model_router")
    if router is not None and hasattr(router, "is_export_only_request"):
        return bool(router.is_export_only_request(message, formats))
    return bool(gemini_engine.is_export_only_request(message, formats))


def _route_ai_chat(
    message: str,
    *,
    mode: str,
    concept: dict[str, Any] | None,
    history: list[dict[str, Any]],
    is_followup: bool,
    byok_keys: dict[str, str],
    extra_context: str = "",
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
    attachments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    pref_provider = _normalize_pref(preferred_provider)
    pref_model = _normalize_pref(preferred_model)
    router = _optional_import("01_explainer.model_router")
    if router is not None and hasattr(router, "route_chat"):
        res = router.route_chat(
            message,
            mode=mode,
            concept=concept,
            history=history,
            is_followup=is_followup,
            byok_keys=byok_keys or None,
            extra_context=extra_context,
            preferred_provider=pref_provider,
            preferred_model=pref_model,
            attachments=attachments,
        )
        res.setdefault("citations", [])
        res.setdefault("error", None)
        res.setdefault("error_code", None)
        res.setdefault("intent", None)
        return res

    res = gemini_engine.generate_deep_response(
        message,
        concept,
        history,
        is_followup,
    )
    res.setdefault("citations", [])
    res.setdefault("provider", "gemini" if res.get("mode") == "gemini_thinking" else "offline")
    res.setdefault("error", None)
    res.setdefault("error_code", None)
    res.setdefault("intent", None)
    return res


def _read_cloud_meta(bundle_dir: Path) -> dict[str, Any]:
    meta_path = bundle_dir / "_cloud_meta.json"
    if not meta_path.is_file():
        return {"artifact_urls": {}}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            urls = data.get("artifact_urls")
            return {"artifact_urls": urls if isinstance(urls, dict) else {}}
    except Exception:
        pass
    return {"artifact_urls": {}}


def _write_cloud_meta(bundle_dir: Path, meta: dict[str, Any]) -> None:
    try:
        bundle_dir.mkdir(parents=True, exist_ok=True)
        meta_path = bundle_dir / "_cloud_meta.json"
        meta_path.write_text(
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    except Exception:
        pass


def _record_cloud_artifact_url(bundle_dir: Path, fmt: str, public_url: str) -> dict[str, str]:
    meta = _read_cloud_meta(bundle_dir)
    urls = dict(meta.get("artifact_urls") or {})
    urls[fmt] = public_url
    meta["artifact_urls"] = urls
    _write_cloud_meta(bundle_dir, meta)
    return urls


def _restore_bundle_from_cloud_if_missing(slug: str) -> Path | None:
    """Rehydrate a concept bundle from Supabase ``study_concepts`` / ``rf-artifacts`` after restarts."""
    if not slug or len(slug) > _MAX_SLUG_LEN or not _SLUG_RE.match(slug):
        return None
    root_resolved = OUTPUTS_DIR.resolve()
    candidate = (root_resolved / slug).resolve()
    if candidate.parent != root_resolved:
        return None
    if (candidate / "concept.json").is_file() and (candidate / "motion_interactive.html").is_file():
        return candidate

    storage = _get_storage()
    remote_row: dict[str, Any] | None = None
    if storage is not None and getattr(storage, "configured", False):
        remote_row = storage.get_study_concept(slug) if hasattr(storage, "get_study_concept") else None

    concept: Any = remote_row.get("concept") if isinstance(remote_row, dict) else None
    if isinstance(concept, str) and concept.strip():
        try:
            concept = json.loads(concept)
        except Exception:
            concept = None

    artifact_urls: dict[str, str] = {}
    chat_history: list[dict[str, Any]] | None = None
    markdown_text = ""

    if isinstance(remote_row, dict):
        if isinstance(remote_row.get("artifact_urls"), dict):
            artifact_urls.update(remote_row["artifact_urls"])
        if isinstance(remote_row.get("chat_history"), list):
            chat_history = remote_row["chat_history"]
        markdown_text = str(remote_row.get("markdown_text") or "")

    if (not isinstance(concept, dict) or not concept) and storage is not None and getattr(storage, "configured", False):
        loaded = storage.load_json(slug, "concept.json")
        if isinstance(loaded, dict) and loaded:
            concept = loaded

    if not isinstance(concept, dict) or not concept:
        # Reconstruct from Supabase study_concepts metadata (e.g. minimal schema row) or built-in preset
        seed_title = ""
        if isinstance(remote_row, dict):
            seed_title = str(remote_row.get("topic_title") or slug.replace("_", " ")).strip()
        else:
            for preset in RF_PRESETS:
                if schema_utils.slugify_topic(preset["query"]) == slug:
                    seed_title = preset["query"]
                    break
        if not seed_title:
            return None
        try:
            concept = explainer.generate_concept(seed_title)
            concept["topic_slug"] = slug
        except Exception:
            return None

    candidate.mkdir(parents=True, exist_ok=True)
    if not (candidate / "concept.json").is_file():
        (candidate / "concept.json").write_text(
            json.dumps(concept, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    if not (candidate / "chat_history.json").is_file():
        if chat_history is None and storage is not None and getattr(storage, "configured", False):
            loaded_hist = storage.load_json(slug, "chat_history.json")
            if isinstance(loaded_hist, list):
                chat_history = loaded_hist
        if isinstance(chat_history, list) and chat_history:
            _save_chat_history(candidate, chat_history)

    if markdown_text and not (candidate / "explanation.md").is_file() and artifact_urls.get("md"):
        (candidate / "explanation.md").write_text(markdown_text, encoding="utf-8")

    motion_path = candidate / "motion_interactive.html"
    if not motion_path.is_file() or motion_path.stat().st_size == 0:
        motion_bytes: bytes | None = None
        if storage is not None and getattr(storage, "configured", False) and hasattr(storage, "download_artifact_bytes"):
            motion_bytes = storage.download_artifact_bytes(
                slug,
                "motion_interactive.html",
                public_url=artifact_urls.get("motion"),
            )
        if motion_bytes:
            motion_path.write_bytes(motion_bytes)
        else:
            motion_path.write_text(html_generator.generate_interactive_html(concept), encoding="utf-8")

    if artifact_urls:
        existing_meta = _read_cloud_meta(candidate)
        merged = dict(existing_meta.get("artifact_urls") or {})
        merged.update(artifact_urls)
        existing_meta["artifact_urls"] = merged
        _write_cloud_meta(candidate, existing_meta)

    return candidate


def _resolve_bundle_dir(slug: str) -> Path:
    """Validate slug and return resolved bundle directory inside OUTPUTS_DIR."""
    if not slug or len(slug) > _MAX_SLUG_LEN or not _SLUG_RE.match(slug):
        raise HTTPException(status_code=404, detail=f"Invalid or unknown topic slug: {slug!r}")
    root_resolved = OUTPUTS_DIR.resolve()
    candidate = (root_resolved / slug).resolve()
    if candidate.parent != root_resolved:
        raise HTTPException(status_code=404, detail=f"Topic bundle not found: {slug!r}")
    if not candidate.is_dir() or not (candidate / "concept.json").is_file():
        restored = _restore_bundle_from_cloud_if_missing(slug)
        if restored is not None and restored.is_dir():
            return restored
        raise HTTPException(status_code=404, detail=f"Topic bundle not found: {slug!r}")
    return candidate


def _load_concept(bundle_dir: Path) -> tuple[dict[str, Any], int]:
    concept_path = bundle_dir / "concept.json"
    if not concept_path.is_file():
        raise HTTPException(status_code=404, detail=f"concept.json missing in {bundle_dir.name}")
    try:
        stat = concept_path.stat()
        data = json.loads(concept_path.read_text(encoding="utf-8"))
        return data, stat.st_mtime_ns
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read concept.json: {exc}") from exc


def _load_chat_history(bundle_dir: Path) -> list[dict[str, Any]]:
    history_path = bundle_dir / "chat_history.json"
    if not history_path.is_file():
        return []
    try:
        data = json.loads(history_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_chat_history(bundle_dir: Path, history: list[dict[str, Any]]) -> None:
    history_path = bundle_dir / "chat_history.json"
    history_path.write_text(
        json.dumps(history, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _build_downloads_from_urls(slug: str, artifact_urls: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Build download metadata solely from cloud artifact URLs (e.g. unhydrated study_concepts rows)."""
    downloads: dict[str, dict[str, Any]] = {}
    for fmt, (filename, media_type, label) in DOWNLOAD_FORMATS.items():
        if fmt == "video":
            vid_url = artifact_urls.get("video") or artifact_urls.get("gif")
            is_gif_fallback = bool(not artifact_urls.get("video") and artifact_urls.get("gif"))
            downloads[fmt] = {
                "format": "video",
                "label": "60fps Video (GIF)" if is_gif_fallback else "60fps Video",
                "filename": "motion_clip.gif" if is_gif_fallback else filename,
                "media_type": "image/gif" if is_gif_fallback else media_type,
                "url": f"/api/download/{slug}/video",
                "public_url": vid_url,
                "size_bytes": 0,
                "available": bool(vid_url),
            }
            continue
        pub_url = artifact_urls.get(fmt)
        downloads[fmt] = {
            "format": fmt,
            "label": label,
            "filename": filename,
            "media_type": media_type,
            "url": f"/api/download/{slug}/{fmt}",
            "public_url": pub_url,
            "size_bytes": 0,
            "available": bool(pub_url),
        }
    return downloads


def _collect_downloads(slug: str, bundle_dir: Path) -> dict[str, dict[str, Any]]:
    """Build metadata for all supported download formats in a bundle."""
    artifact_urls = _read_cloud_meta(bundle_dir).get("artifact_urls") or {}
    downloads: dict[str, dict[str, Any]] = {}
    for fmt, (filename, media_type, label) in DOWNLOAD_FORMATS.items():
        if fmt == "video":
            mp4_path = bundle_dir / "motion_clip.mp4"
            gif_path = bundle_dir / "motion_clip.gif"
            vid_pub = artifact_urls.get("video")
            gif_pub = artifact_urls.get("gif")
            if mp4_path.is_file() and mp4_path.stat().st_size > 0:
                downloads[fmt] = {
                    "format": "video",
                    "label": "60fps Video",
                    "filename": "motion_clip.mp4",
                    "media_type": "video/mp4",
                    "url": f"/api/download/{slug}/video",
                    "public_url": vid_pub,
                    "size_bytes": mp4_path.stat().st_size,
                    "available": True,
                }
            elif gif_path.is_file() and gif_path.stat().st_size > 0:
                downloads[fmt] = {
                    "format": "video",
                    "label": "60fps Video (GIF)",
                    "filename": "motion_clip.gif",
                    "media_type": "image/gif",
                    "url": f"/api/download/{slug}/video",
                    "public_url": vid_pub or gif_pub,
                    "size_bytes": gif_path.stat().st_size,
                    "available": True,
                }
            elif vid_pub or gif_pub:
                is_gif_fb = bool(not vid_pub and gif_pub)
                downloads[fmt] = {
                    "format": "video",
                    "label": "60fps Video (GIF)" if is_gif_fb else "60fps Video",
                    "filename": "motion_clip.gif" if is_gif_fb else filename,
                    "media_type": "image/gif" if is_gif_fb else media_type,
                    "url": f"/api/download/{slug}/video",
                    "public_url": vid_pub or gif_pub,
                    "size_bytes": 0,
                    "available": True,
                }
            else:
                downloads[fmt] = {
                    "format": "video",
                    "label": "60fps Video",
                    "filename": filename,
                    "media_type": media_type,
                    "url": f"/api/download/{slug}/video",
                    "public_url": None,
                    "size_bytes": 0,
                    "available": False,
                }
            continue

        fpath = bundle_dir / filename
        local_avail = fpath.is_file() and fpath.stat().st_size > 0
        pub_url = artifact_urls.get(fmt)
        available = local_avail or bool(pub_url)
        downloads[fmt] = {
            "format": fmt,
            "label": label,
            "filename": filename,
            "media_type": media_type,
            "url": f"/api/download/{slug}/{fmt}",
            "public_url": pub_url,
            "size_bytes": fpath.stat().st_size if local_avail else 0,
            "available": available,
        }
    return downloads


def _collect_keyframes(slug: str, bundle_dir: Path, concept: dict[str, Any]) -> list[dict[str, Any]]:
    kf_meta = concept.get("motion_storyboard", {}).get("keyframe_timestamps", {})
    kf_dir = bundle_dir / "keyframes"
    result: list[dict[str, Any]] = []
    for key in ("frame_start", "frame_mid", "frame_peak"):
        spec = kf_meta.get(key, {})
        filename = spec.get("filename", f"{key}.png")
        if filename not in ALLOWED_KEYFRAMES:
            continue
        fpath = kf_dir / filename
        if fpath.is_file() and fpath.stat().st_size > 0:
            result.append(
                {
                    "key": key,
                    "filename": filename,
                    "url": f"/api/keyframe/{slug}/{filename}",
                    "caption": spec.get("caption", ""),
                    "annotation": spec.get("annotation", ""),
                    "t_norm": spec.get("t_norm", 0.0),
                }
            )
    return result


def _get_markdown_text(bundle_dir: Path, concept: dict[str, Any]) -> str:
    md_path = bundle_dir / "explanation.md"
    if md_path.is_file() and md_path.stat().st_size > 0:
        try:
            return md_path.read_text(encoding="utf-8")
        except Exception:
            pass
    return explainer.render_explanation_markdown(concept)


def _build_topic_summary(bundle_dir: Path) -> dict[str, Any] | None:
    concept_path = bundle_dir / "concept.json"
    if not concept_path.is_file():
        return None
    try:
        stat = concept_path.stat()
        concept = json.loads(concept_path.read_text(encoding="utf-8"))
    except Exception:
        return None

    slug = bundle_dir.name
    updated_iso = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
    return {
        "slug": slug,
        "topic_title": concept.get("topic_title", slug),
        "domain_category": concept.get("domain_category", "rf_systems_general"),
        "difficulty_level": concept.get("difficulty_level", "graduate"),
        "engine_type": concept.get("motion_storyboard", {}).get("engine_type", "generic_rf_wave"),
        "keywords": concept.get("keywords", []),
        "updated_at": updated_iso,
        "_mtime_ns": stat.st_mtime_ns,
        "available_downloads": _collect_downloads(slug, bundle_dir),
    }


def _list_saved_topics() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()
    if OUTPUTS_DIR.is_dir():
        for child in OUTPUTS_DIR.iterdir():
            if not child.is_dir() or not _SLUG_RE.match(child.name):
                continue
            summary = _build_topic_summary(child)
            if summary is not None:
                entries.append(summary)
                seen_slugs.add(summary["slug"])

    storage = _get_storage()
    if storage is not None and getattr(storage, "configured", False) and hasattr(storage, "list_study_concepts"):
        remote_concepts = storage.list_study_concepts(limit=100) or []
        for item in remote_concepts:
            slug = str(item.get("slug") or "").strip()
            if not slug or not _SLUG_RE.match(slug) or slug in seen_slugs:
                continue
            updated_iso = str(item.get("updated_at") or "")
            sort_key = 0
            if updated_iso:
                try:
                    dt = datetime.fromisoformat(updated_iso.replace("Z", "+00:00"))
                    sort_key = int(dt.timestamp() * 1e9)
                except Exception:
                    sort_key = 0
            entries.append(
                {
                    "slug": slug,
                    "topic_title": item.get("topic_title") or slug,
                    "domain_category": item.get("domain_category") or "rf_systems_general",
                    "difficulty_level": item.get("difficulty_level") or "graduate",
                    "engine_type": item.get("engine_type") or "generic_rf_wave",
                    "keywords": item.get("keywords") or [],
                    "updated_at": updated_iso,
                    "_mtime_ns": sort_key,
                    "available_downloads": _build_downloads_from_urls(
                        slug,
                        item.get("artifact_urls") or {},
                    ),
                }
            )
            seen_slugs.add(slug)

    entries.sort(key=lambda item: item["_mtime_ns"], reverse=True)
    for item in entries:
        item.pop("_mtime_ns", None)
    return entries


def _build_topic_detail(
    slug: str,
    byok_keys: dict[str, str] | None = None,
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
) -> dict[str, Any]:
    bundle_dir = _resolve_bundle_dir(slug)
    concept, mtime_ns = _load_concept(bundle_dir)
    updated_iso = datetime.fromtimestamp(mtime_ns / 1e9, tz=timezone.utc).isoformat()
    return {
        "slug": slug,
        "concept": concept,
        "downloads": _collect_downloads(slug, bundle_dir),
        "motion_url": f"/api/motion/{slug}",
        "keyframes": _collect_keyframes(slug, bundle_dir, concept),
        "chat_history": _load_chat_history(bundle_dir),
        "markdown_text": _get_markdown_text(bundle_dir, concept),
        "gemini_status": _get_provider_status(
            byok_keys,
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
        ),
        "updated_at": updated_iso,
    }


def _ensure_fast_bundle(topic_text: str, force: bool = False) -> tuple[str, Path, dict[str, Any], bool]:
    """Fast-chat-first bundle creator: writes ONLY concept.json and motion_interactive.html."""
    slug = schema_utils.slugify_topic(topic_text)
    bundle_dir = (OUTPUTS_DIR / slug).resolve()
    concept_path = bundle_dir / "concept.json"
    motion_path = bundle_dir / "motion_interactive.html"

    if not force:
        if not (concept_path.is_file() and motion_path.is_file()):
            _restore_bundle_from_cloud_if_missing(slug)
        if concept_path.is_file() and motion_path.is_file():
            concept, _ = _load_concept(bundle_dir)
            return slug, bundle_dir, concept, True

    concept = explainer.generate_concept(topic_text)
    actual_slug = concept.get("topic_slug") or slug
    bundle_dir = (OUTPUTS_DIR / actual_slug).resolve()
    bundle_dir.mkdir(parents=True, exist_ok=True)

    (bundle_dir / "concept.json").write_text(
        json.dumps(concept, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    html_content = html_generator.generate_interactive_html(concept)
    (bundle_dir / "motion_interactive.html").write_text(html_content, encoding="utf-8")

    _persist_concept_to_cloud(actual_slug, bundle_dir, concept)
    return actual_slug, bundle_dir, concept, False


def _ensure_keyframes_locked(concept: dict[str, Any], bundle_dir: Path) -> None:
    kf_dir = bundle_dir / "keyframes"
    if all((kf_dir / fn).is_file() and (kf_dir / fn).stat().st_size > 0 for fn in ALLOWED_KEYFRAMES):
        return
    plot_renderer.render_keyframes_only(concept, bundle_dir)


def _persist_concept_to_cloud(slug: str, bundle_dir: Path, concept: dict[str, Any]) -> None:
    """Save generated concept, motion HTML, and chat history to Supabase ``study_concepts`` & ``rf-artifacts``."""
    storage = _get_storage()
    if storage is None or not getattr(storage, "configured", False):
        return
    try:
        artifact_urls = dict(_read_cloud_meta(bundle_dir).get("artifact_urls") or {})
        concept_path = bundle_dir / "concept.json"
        if concept_path.is_file():
            storage.sync_file(slug, concept_path, content_type="application/json")
        motion_path = bundle_dir / "motion_interactive.html"
        if motion_path.is_file():
            motion_sync = storage.sync_file(slug, motion_path, content_type="text/html; charset=utf-8")
            if motion_sync.get("remote_url"):
                artifact_urls["motion"] = motion_sync["remote_url"]
                _record_cloud_artifact_url(bundle_dir, "motion", motion_sync["remote_url"])
        history_path = bundle_dir / "chat_history.json"
        if history_path.is_file():
            storage.sync_file(slug, history_path, content_type="application/json")

        if hasattr(storage, "upsert_study_concept"):
            storage.upsert_study_concept(
                slug,
                concept,
                markdown_text=_get_markdown_text(bundle_dir, concept),
                chat_history=_load_chat_history(bundle_dir),
                artifact_urls=artifact_urls or None,
            )
    except Exception:
        pass


def _sync_bundle_to_cloud(
    slug: str,
    file_path: Path,
    content_type: str,
    tier_id: str = "pro",
    *,
    fmt: str | None = None,
    concept: dict[str, Any] | None = None,
) -> str | None:
    del tier_id
    storage = _get_storage()
    if storage is None or not getattr(storage, "configured", False):
        return None
    try:
        sync_res = storage.sync_file(slug, file_path, content_type=content_type)
        public_url = sync_res.get("remote_url") or sync_res.get("public_url")
        if public_url and fmt:
            _record_cloud_artifact_url(file_path.parent, fmt, public_url)
            if hasattr(storage, "update_study_concept_artifact_url"):
                storage.update_study_concept_artifact_url(
                    slug,
                    fmt,
                    public_url,
                    concept=concept,
                )
        return public_url
    except Exception:
        return None


def _rehydrate_artifact_from_cloud(
    slug: str,
    bundle_dir: Path,
    fmt: str,
    filename: str,
) -> Path | None:
    """Download an already-exported artifact from ``rf-artifacts`` when missing on local disk."""
    storage = _get_storage()
    if storage is None or not getattr(storage, "configured", False):
        return None
    artifact_urls = _read_cloud_meta(bundle_dir).get("artifact_urls") or {}
    public_url = artifact_urls.get(fmt)
    if not public_url and hasattr(storage, "get_study_concept"):
        remote_row = storage.get_study_concept(slug)
        if isinstance(remote_row, dict):
            remote_urls = remote_row.get("artifact_urls") or {}
            public_url = remote_urls.get(fmt)
            if public_url:
                _record_cloud_artifact_url(bundle_dir, fmt, public_url)
    if not public_url:
        return None
    raw_bytes = storage.download_artifact_bytes(slug, filename, public_url=public_url)
    if not raw_bytes:
        return None
    target_path = bundle_dir / filename
    target_path.write_bytes(raw_bytes)
    return target_path


def _build_single_artifact_locked(slug: str, normalized_fmt: str, tier_id: str = "pro") -> dict[str, Any]:
    """Build ONLY the requested artifact format on demand and return its metadata."""
    if normalized_fmt not in EXPORTABLE_FORMATS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported export format {normalized_fmt!r}. Expected: pdf, docx, video, gif, csv, md.",
        )

    bundle_dir = _resolve_bundle_dir(slug)
    concept, _ = _load_concept(bundle_dir)

    if normalized_fmt == "video":
        mp4_path = bundle_dir / "motion_clip.mp4"
        gif_path = bundle_dir / "motion_clip.gif"
        built = False
        if not (mp4_path.is_file() and mp4_path.stat().st_size > 0):
            _rehydrate_artifact_from_cloud(slug, bundle_dir, "video", "motion_clip.mp4")
        with _RENDER_LOCK:
            if not (mp4_path.is_file() and mp4_path.stat().st_size > 0):
                plot_renderer.render_animation_and_keyframes(
                    concept=concept,
                    output_dir=bundle_dir,
                    generate_mp4=True,
                )
                built = True

        if mp4_path.is_file() and mp4_path.stat().st_size > 0:
            pub_url = _sync_bundle_to_cloud(slug, mp4_path, "video/mp4", tier_id, fmt="video", concept=concept)
            return {
                "slug": slug,
                "format": "video",
                "label": "60fps Video (MP4)",
                "built": built,
                "filename": mp4_path.name,
                "media_type": "video/mp4",
                "size_bytes": mp4_path.stat().st_size,
                "download_url": f"/api/download/{slug}/video",
                "public_url": pub_url or _read_cloud_meta(bundle_dir).get("artifact_urls", {}).get("video"),
            }
        if gif_path.is_file() and gif_path.stat().st_size > 0:
            pub_url = _sync_bundle_to_cloud(slug, gif_path, "image/gif", tier_id, fmt="gif", concept=concept)
            if pub_url:
                _sync_bundle_to_cloud(slug, gif_path, "image/gif", tier_id, fmt="video", concept=concept)
            return {
                "slug": slug,
                "format": "video",
                "label": "60fps Video (GIF)",
                "built": built,
                "filename": gif_path.name,
                "media_type": "image/gif",
                "size_bytes": gif_path.stat().st_size,
                "download_url": f"/api/download/{slug}/video",
                "public_url": pub_url or _read_cloud_meta(bundle_dir).get("artifact_urls", {}).get("gif"),
            }
        raise HTTPException(
            status_code=500,
            detail=f"Failed to build 60fps video or GIF fallback for topic {slug!r}.",
        )

    filename, media_type, label = DOWNLOAD_FORMATS[normalized_fmt]
    target_path = bundle_dir / filename

    if not (target_path.is_file() and target_path.stat().st_size > 0):
        _rehydrate_artifact_from_cloud(slug, bundle_dir, normalized_fmt, filename)

    if target_path.is_file() and target_path.stat().st_size > 0:
        existing_pub = _read_cloud_meta(bundle_dir).get("artifact_urls", {}).get(normalized_fmt)
        if not existing_pub:
            existing_pub = _sync_bundle_to_cloud(
                slug,
                target_path,
                media_type,
                tier_id,
                fmt=normalized_fmt,
                concept=concept,
            )
        res: dict[str, Any] = {
            "slug": slug,
            "format": normalized_fmt,
            "label": label,
            "built": False,
            "filename": filename,
            "media_type": media_type,
            "size_bytes": target_path.stat().st_size,
            "download_url": f"/api/download/{slug}/{normalized_fmt}",
            "public_url": existing_pub,
        }
        if normalized_fmt == "md":
            res["markdown_text"] = target_path.read_text(encoding="utf-8")
        return res

    with _RENDER_LOCK:
        if not (target_path.is_file() and target_path.stat().st_size > 0):
            if normalized_fmt == "pdf":
                _ensure_keyframes_locked(concept, bundle_dir)
                rendered_eqs = artifact_builder._pre_render_equations(concept, dpi=260)
                keyframes = artifact_builder._resolve_keyframes(concept, bundle_dir, None)
                artifact_builder._build_study_guide_pdf(concept, target_path, rendered_eqs, keyframes)
            elif normalized_fmt == "docx":
                _ensure_keyframes_locked(concept, bundle_dir)
                rendered_eqs = artifact_builder._pre_render_equations(concept, dpi=260)
                keyframes = artifact_builder._resolve_keyframes(concept, bundle_dir, None)
                artifact_builder._build_study_guide_docx(concept, target_path, rendered_eqs, keyframes)
            elif normalized_fmt == "gif":
                plot_renderer.render_animation_and_keyframes(
                    concept=concept,
                    output_dir=bundle_dir,
                    generate_mp4=False,
                )
            elif normalized_fmt == "csv":
                csv_text = explainer.render_cue_cards_csv(concept)
                target_path.write_text(csv_text, encoding="utf-8", newline="")
            elif normalized_fmt == "md":
                md_text = explainer.render_explanation_markdown(concept)
                target_path.write_text(md_text, encoding="utf-8")

    if not target_path.is_file() or target_path.stat().st_size == 0:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to build artifact '{filename}' for topic {slug!r}.",
        )

    pub_url = _sync_bundle_to_cloud(
        slug,
        target_path,
        media_type,
        tier_id,
        fmt=normalized_fmt,
        concept=concept,
    )

    out: dict[str, Any] = {
        "slug": slug,
        "format": normalized_fmt,
        "label": label,
        "built": True,
        "filename": filename,
        "media_type": media_type,
        "size_bytes": target_path.stat().st_size,
        "download_url": f"/api/download/{slug}/{normalized_fmt}",
        "public_url": pub_url,
    }
    if normalized_fmt == "md":
        out["markdown_text"] = target_path.read_text(encoding="utf-8")
    return out


@lru_cache(maxsize=256)
def _render_equation_cached(
    slug: str,
    eq_id: str,
    theme: str,
    mtime_ns: int,
    latex: str,
) -> bytes:
    del slug, eq_id, mtime_ns
    color = "#E2E8F0" if theme == "dark" else "#0F2942"
    with _RENDER_LOCK:
        png_bytes, _, _ = math_renderer.render_latex_to_png(
            latex,
            dpi=240,
            fontsize=16,
            color=color,
            background="transparent",
            pad_inches=0.06,
        )
    return png_bytes


def _make_turn(
    role: str,
    text: str,
    *,
    thinking_summary: str = "",
    ai_mode: str = "offline_fallback",
    provider: str = "offline",
    model: str = "",
    citations: list[dict[str, str]] | None = None,
    is_initial_concept: bool = False,
    generated_downloads: list[dict[str, Any]] | None = None,
    ai_error: str | None = None,
    ai_error_code: str | None = None,
    intent: Any = None,
    attachments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "id": uuid.uuid4().hex[:12],
        "role": role,
        "text": text,
        "thinking_summary": thinking_summary,
        "ai_mode": ai_mode,
        "provider": provider,
        "model": model,
        "citations": citations or [],
        "is_initial_concept": is_initial_concept,
        "generated_downloads": generated_downloads or [],
        "ai_error": ai_error,
        "ai_error_code": ai_error_code,
        "intent": intent,
        "attachments": attachments or [],
        "timestamp": _utc_now_iso(),
    }


def _parse_multipart_upload(content_type: str, body: bytes) -> tuple[str, str] | None:
    """Parse multipart/form-data cleanly using Python stdlib email parser (no python-multipart needed)."""
    if "multipart/form-data" not in content_type.lower():
        return None
    raw_msg = b"Content-Type: " + content_type.encode("latin-1", errors="ignore") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
    msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(raw_msg)
    if not msg.is_multipart():
        return None

    filename = "upload.s1p"
    file_text: str | None = None
    for part in msg.iter_parts():
        disp = part.get("Content-Disposition", "")
        name = part.get_param("name", header="content-disposition")
        part_fn = part.get_filename()
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        decoded = payload.decode("utf-8", errors="replace")
        if part_fn or name == "file":
            if part_fn:
                filename = Path(part_fn).name
            file_text = decoded
        elif name == "filename" and decoded.strip():
            filename = Path(decoded.strip()).name
        elif name == "content" and file_text is None:
            file_text = decoded
    if file_text is None:
        return None
    return filename, file_text


def _parse_payment_multipart(content_type: str, body: bytes) -> tuple[dict[str, str], str | None, bytes | None]:
    """Parse multipart/form-data fields + binary proof file using stdlib email parser."""
    raw_msg = (
        b"Content-Type: "
        + content_type.encode("latin-1", errors="ignore")
        + b"\r\nMIME-Version: 1.0\r\n\r\n"
        + body
    )
    msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(raw_msg)
    if not msg.is_multipart():
        return {}, None, None

    fields: dict[str, str] = {}
    proof_filename: str | None = None
    proof_bytes: bytes | None = None

    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition") or ""
        part_fn = part.get_filename()
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        if part_fn or name in ("proof", "file", "proof_file"):
            if part_fn:
                proof_filename = Path(part_fn).name
            proof_bytes = payload
        elif name:
            fields[name] = payload.decode("utf-8", errors="replace").strip()

    return fields, proof_filename, proof_bytes


def _save_rf_analysis(analysis: dict[str, Any]) -> None:
    aid = analysis["analysis_id"]
    with _ANALYSIS_LOCK:
        _RF_ANALYSES[aid] = analysis
    try:
        (RF_ANALYSES_DIR / f"{aid}.json").write_text(
            json.dumps(analysis, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass


def _load_rf_analysis(analysis_id: str) -> dict[str, Any]:
    if not _ID_RE.match(analysis_id):
        raise HTTPException(status_code=404, detail=f"Invalid analysis id: {analysis_id!r}")
    with _ANALYSIS_LOCK:
        cached = _RF_ANALYSES.get(analysis_id)
    if cached is not None:
        return cached
    fpath = RF_ANALYSES_DIR / f"{analysis_id}.json"
    if not fpath.is_file():
        raise HTTPException(status_code=404, detail=f"Touchstone analysis {analysis_id!r} not found.")
    try:
        data = json.loads(fpath.read_text(encoding="utf-8"))
        with _ANALYSIS_LOCK:
            _RF_ANALYSES[analysis_id] = data
        return data
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to load analysis {analysis_id!r}: {exc}") from exc


app = FastAPI(
    title="RF & Telecom Concept Studio",
    description="Fast chat-first RF & Telecom learning studio with Multi-Provider AI, Touchstone Analyzer, Pro PyAEDT Skills, and on-demand exports.",
    version="2.0.0",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.on_event("startup")
def _startup_diagnostics() -> None:
    try:
        auth.log_startup_auth_health()
    except Exception:
        pass


@app.get("/", include_in_schema=False)
def serve_index(request: Request) -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.is_file():
        raise HTTPException(status_code=500, detail="Frontend index.html is missing.")
    try:
        tier = _active_tier(request)
    except Exception:
        tier = "free"
    analytics.track_event_async("page_view", request, plan_tier=tier, path="/")
    return FileResponse(index_path, media_type="text/html; charset=utf-8")


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon() -> Response:
    logo_path = STATIC_DIR / "assets" / "logo.png"
    if logo_path.is_file():
        return FileResponse(logo_path, media_type="image/png")
    return Response(status_code=204)


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/status")
def api_status(
    request: Request,
    provider: str | None = Query(default=None),
    model: str | None = Query(default=None),
) -> dict[str, Any]:
    byok = _extract_byok_keys(request)
    pro_access = _active_pro_access(request)
    tier = _active_tier(request)
    has_byok = bool(byok)
    provider_status = _get_provider_status(
        byok,
        preferred_provider=provider,
        preferred_model=model,
    )
    storage = _get_storage()
    storage_status = (
        storage.get_status()
        if storage is not None
        else {
            "backend": "local",
            "configured": False,
            "bucket": "rf-artifacts",
            "proofs_bucket": "student-proofs",
            "local_root": str(OUTPUTS_DIR),
        }
    )
    quota = rate_limiter.peek_usage(_client_key(request), tier, has_byok=has_byok)
    upi_id, upi_configured = billing_store.get_owner_upi_id()
    return {
        **provider_status,
        "dev_mode": plans.is_dev_mode(),
        "active_tier": tier,
        "pro_access": pro_access,
        "has_byok": has_byok,
        "quota": quota,
        "storage_status": storage_status,
        "owner_upi_id": upi_id,
        "upi_configured": upi_configured,
        "tiers": plans.get_tiers_catalog(),
    }


@app.get("/api/plans")
def get_plans(request: Request) -> dict[str, Any]:
    byok = _extract_byok_keys(request)
    pro_access = _active_pro_access(request)
    tier = _active_tier(request)
    quota = rate_limiter.peek_usage(_client_key(request), tier, has_byok=bool(byok))
    upi_id, upi_configured = billing_store.get_owner_upi_id()
    return {
        "tiers": plans.get_tiers_catalog(),
        "active_tier": tier,
        "pro_access": pro_access,
        "dev_mode": plans.is_dev_mode(),
        "owner_upi_id": upi_id,
        "upi_configured": upi_configured,
        "upi_standard": billing_store.build_upi_payment_info("standard"),
        "upi_student": billing_store.build_upi_payment_info("student"),
        "quota": quota,
    }


@app.post("/api/dev/tier")
def switch_dev_tier(req: DevTierRequest) -> dict[str, Any]:
    if not plans.is_dev_mode():
        raise HTTPException(
            status_code=403,
            detail="Dev tier switching is disabled when DEV_MODE=false.",
        )
    try:
        active = plans.set_dev_tier(req.tier)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "active_tier": active,
        "dev_mode": True,
        "tiers": plans.get_tiers_catalog(),
    }


# ---------------------------------------------------------------------------
# Direct UPI QR Payment, Student Verification & Pro Access Code Redemption
# ---------------------------------------------------------------------------
@app.get("/api/billing/upi-info")
def billing_upi_info(plan: str = Query(default="standard")) -> dict[str, Any]:
    try:
        return billing_store.build_upi_payment_info(plan)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/billing/upi-qr")
def billing_upi_qr(plan: str = Query(default="standard")) -> Response:
    try:
        png_bytes = billing_store.render_upi_qr_png(plan)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate UPI QR code: {exc}") from exc
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


_TELEGRAM_PLACEHOLDERS = frozenset({"", "your_telegram_bot_token", "your_telegram_chat_id", "none", "null"})


def send_telegram_payment_alert(
    *,
    plan_type: str,
    amount_inr: int,
    email: str,
    utr: str,
    submission_id: str,
    admin_url: str,
    provisional_code: str | None = None,
    college_name: str = "",
) -> bool:
    """Best-effort Telegram alert on new UPI payment submission (5s timeout, never raises)."""
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    if token.lower() in _TELEGRAM_PLACEHOLDERS or chat_id.lower() in _TELEGRAM_PLACEHOLDERS:
        return False

    plan_label = "₹49 Student" if plan_type == "student" else f"₹{amount_inr} Standard"
    lines = [
        "New RF Studio UPI Payment Request",
        f"Plan: {plan_label}",
        f"Email: {email}",
    ]
    if college_name:
        lines.append(f"College: {college_name}")
    lines.append(f"UTR: {utr}")
    if provisional_code:
        lines.append(f"24h Provisional Code: {provisional_code}")
    lines.append(f"Submission: {submission_id}")
    lines.append(f"Review in /admin: {admin_url}")
    message_text = "\n".join(lines)

    try:
        import httpx

        api_url = f"https://api.telegram.org/bot{token}/sendMessage"
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(
                api_url,
                json={
                    "chat_id": chat_id,
                    "text": message_text,
                    "disable_web_page_preview": True,
                },
            )
            return 200 <= resp.status_code < 300
    except Exception:
        return False


def _is_https_request(request: Request | None) -> bool:
    """Return True when behind Render/TLS proxy (X-Forwarded-Proto: https) or direct HTTPS."""
    if request is None:
        return False
    xfp = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if xfp == "https":
        return True
    try:
        return str(request.url.scheme).lower() == "https"
    except Exception:
        return False


def _set_pro_cookies(
    resp: JSONResponse,
    *,
    code: str | None = None,
    email: str | None = None,
    max_age: int = plans.PRO_DURATION_DAYS * 86400,
    request: Request | None = None,
) -> None:
    """Persist Pro code and paid email in SameSite=Lax cookies."""
    clean_code = (code or "").strip().upper()
    clean_email = (email or "").strip().lower()
    is_secure = _is_https_request(request)
    if clean_code:
        resp.set_cookie(
            key="rf_pro_code",
            value=clean_code,
            max_age=max_age,
            path="/",
            samesite="lax",
            httponly=False,
            secure=is_secure,
        )
    if clean_email:
        resp.set_cookie(
            key="rf_pro_email",
            value=clean_email,
            max_age=max_age,
            path="/",
            samesite="lax",
            httponly=False,
            secure=is_secure,
        )


def _set_user_session_cookie(resp: Response, token: str, request: Request | None = None) -> None:
    resp.set_cookie(
        key=auth.SESSION_COOKIE_NAME,
        value=token,
        max_age=auth.SESSION_TTL_SECONDS,
        path="/",
        samesite="lax",
        httponly=True,
        secure=_is_https_request(request),
    )


def _clear_user_session_cookies(resp: Response) -> None:
    resp.delete_cookie(key=auth.SESSION_COOKIE_NAME, path="/", samesite="lax")
    resp.delete_cookie(key="rf_pro_code", path="/", samesite="lax")
    resp.delete_cookie(key="rf_pro_email", path="/", samesite="lax")


@app.post("/api/auth/register")
@app.post("/api/auth/signup")
def auth_register_endpoint(req: AuthRegisterRequest, request: Request) -> JSONResponse:
    resolved_name = (req.full_name or req.name or "").strip()
    for val in (resolved_name, req.email, req.password):
        if "\x00" in val:
            raise HTTPException(status_code=400, detail="Input must not contain null bytes.")
    try:
        session_payload, token = auth.register_user(resolved_name, req.email, req.password)
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    resp = JSONResponse(status_code=200, content=session_payload)
    _set_user_session_cookie(resp, token, request)
    if session_payload.get("plan_tier") == "pro" and session_payload.get("pro_code"):
        age = (
            billing_store.PROVISIONAL_HOURS * 3600
            if session_payload.get("is_provisional")
            else plans.PRO_DURATION_DAYS * 86400
        )
        _set_pro_cookies(
            resp,
            code=str(session_payload["pro_code"]),
            email=str((session_payload.get("user") or {}).get("email") or req.email),
            max_age=age,
            request=request,
        )
    return resp


@app.post("/api/auth/login")
@app.post("/api/auth/signin")
def auth_login_endpoint(req: AuthLoginRequest, request: Request) -> JSONResponse:
    if "\x00" in req.email or "\x00" in req.password:
        raise HTTPException(status_code=400, detail="Input must not contain null bytes.")
    try:
        session_payload, token = auth.authenticate_user(req.email, req.password)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    resp = JSONResponse(status_code=200, content=session_payload)
    _set_user_session_cookie(resp, token, request)
    if session_payload.get("plan_tier") == "pro" and session_payload.get("pro_code"):
        age = (
            billing_store.PROVISIONAL_HOURS * 3600
            if session_payload.get("is_provisional")
            else plans.PRO_DURATION_DAYS * 86400
        )
        _set_pro_cookies(
            resp,
            code=str(session_payload["pro_code"]),
            email=str((session_payload.get("user") or {}).get("email") or req.email),
            max_age=age,
            request=request,
        )
    return resp


@app.post("/api/auth/logout")
def auth_logout_endpoint() -> JSONResponse:
    resp = JSONResponse(status_code=200, content={"authenticated": False, "user": None, "plan_tier": "free"})
    _clear_user_session_cookies(resp)
    return resp


@app.get("/api/auth/me")
def auth_me_endpoint(request: Request) -> dict[str, Any]:
    sess_tok = (request.cookies.get(auth.SESSION_COOKIE_NAME) or "").strip()
    sess_info = auth.get_session_info(sess_tok) if sess_tok else None
    is_owner = _is_admin_owner_session(request)

    if sess_info is not None:
        if sess_info.get("plan_tier") != "pro" and is_owner:
            return {
                **sess_info,
                "plan_tier": "pro",
                "status": "active",
                "days_left": 90,
                "is_admin_owner": True,
                "pro_access": _active_pro_access(request),
            }
        return {**sess_info, "is_admin_owner": is_owner}

    if is_owner:
        return {
            "authenticated": False,
            "user": None,
            "plan_tier": "pro",
            "status": "active",
            "pro_code": "OWNER-ADMIN",
            "pro_expires_at": None,
            "days_left": 90,
            "hours_left": 2160,
            "is_provisional": False,
            "expired_message": None,
            "is_admin_owner": True,
            "pro_access": _active_pro_access(request),
        }

    return {
        "authenticated": False,
        "user": None,
        "plan_tier": "free",
        "status": "free",
        "pro_code": None,
        "pro_expires_at": None,
        "days_left": 0,
        "hours_left": 0,
        "is_provisional": False,
        "expired_message": None,
        "is_admin_owner": False,
        "pro_access": None,
    }


@app.get("/api/billing/status")
def billing_status_endpoint(
    request: Request,
    code: str | None = Query(default=None),
    email: str | None = Query(default=None),
) -> JSONResponse:
    sess_tok = (request.cookies.get(auth.SESSION_COOKIE_NAME) or "").strip()
    sess_info = auth.get_session_info(sess_tok) if sess_tok else None
    sess_user = (sess_info or {}).get("user") or {}

    resolved_code = (
        (code or "").strip()
        or (request.headers.get("X-Pro-Code") or "").strip()
        or (request.cookies.get("rf_pro_code") or "").strip()
        or (sess_info or {}).get("pro_code")
        or None
    )
    resolved_email = (
        (email or "").strip()
        or (request.headers.get("X-Pro-Email") or "").strip()
        or (request.cookies.get("rf_pro_email") or "").strip()
        or sess_user.get("email")
        or None
    )
    status_info = billing_store.get_billing_status(code=resolved_code, email=resolved_email)
    status_val = str(status_info.get("status") or "free")
    pro_access = status_info.get("pro_access")
    is_pro_active = status_val in ("active", "provisional") or bool(pro_access)

    if not is_pro_active and sess_info and sess_info.get("plan_tier") == "pro":
        is_pro_active = True
        status_val = str(sess_info.get("status") or "active")
        pro_access = sess_info.get("pro_access")
    elif not is_pro_active and _is_admin_owner_session(request):
        is_pro_active = True
        status_val = "active"
        pro_access = _active_pro_access(request)

    resolved_tier = plans.resolve_request_tier(
        request.headers.get("X-Studio-Tier"),
        pro_code_valid=is_pro_active,
    )
    payload: dict[str, Any] = {
        "status": status_val,
        "active_tier": "pro" if is_pro_active else (status_info.get("active_tier") or resolved_tier),
        "pro_access": pro_access,
        "code": status_info.get("code") or (sess_info or {}).get("pro_code"),
        "email": status_info.get("email") or resolved_email,
        "expires_at": status_info.get("expires_at") or (sess_info or {}).get("pro_expires_at"),
        "expired_on": status_info.get("expired_on"),
        "expired_message": status_info.get("expired_message"),
        "days_remaining": status_info.get("days_remaining") or (sess_info or {}).get("days_left") or (90 if is_pro_active else 0),
        "hours_remaining": status_info.get("hours_remaining") or (sess_info or {}).get("hours_left") or (2160 if is_pro_active else 0),
        "is_provisional": bool(status_info.get("is_provisional") or (sess_info or {}).get("is_provisional")),
    }
    resp = JSONResponse(status_code=200, content=payload)
    if is_pro_active and payload.get("code"):
        cookie_age = (
            billing_store.PROVISIONAL_HOURS * 3600
            if payload["is_provisional"]
            else plans.PRO_DURATION_DAYS * 86400
        )
        _set_pro_cookies(
            resp,
            code=str(payload["code"]),
            email=str(payload.get("email") or resolved_email or ""),
            max_age=cookie_age,
            request=request,
        )
    return resp


@app.post("/api/billing/restore")
def billing_restore_endpoint(req: RestoreProRequest, request: Request) -> JSONResponse:
    identifier = (
        (req.identifier or "").strip()
        or (req.code or "").strip()
        or (req.email or "").strip()
    )
    if not identifier or "\x00" in identifier:
        raise HTTPException(
            status_code=400,
            detail="Please enter your Pro Access Code (RFPRO-XXXX-XXXX) or paid email address.",
        )

    try:
        result = billing_store.restore_pro_access(identifier)
    except ValueError as exc:
        msg = str(exc)
        lower_msg = msg.lower()
        status_code = 400 if ("revoked" in lower_msg or "invalid" in lower_msg or "enter" in lower_msg) else 404
        raise HTTPException(status_code=status_code, detail=msg) from exc

    status_val = str(result.get("status") or "").lower()

    if result.get("restored"):
        resp = JSONResponse(status_code=200, content=result)
        _set_pro_cookies(
            resp,
            code=str(result.get("code") or ""),
            email=str(result.get("email") or ""),
            max_age=plans.PRO_DURATION_DAYS * 86400,
            request=request,
        )
        return resp

    if status_val == "expired":
        return JSONResponse(status_code=200, content=result)

    detail_msg = (
        result.get("detail")
        or result.get("message")
        or "No active Pro plan found for that code or email."
    )
    if status_val == "revoked":
        raise HTTPException(status_code=400, detail=str(detail_msg))
    raise HTTPException(status_code=404, detail=str(detail_msg))


@app.get("/api/colleges/search")
def colleges_search_endpoint(
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=12, ge=1, le=50),
) -> dict[str, Any]:
    colleges_mod = _require_optional("05_web_app.indian_colleges", "Indian Colleges Directory")
    matches = colleges_mod.search_colleges(q, limit=limit)
    return {"query": q, "colleges": matches}


@app.post("/api/colleges/verify-email")
def colleges_verify_email_endpoint(req: CollegeVerifyEmailRequest) -> dict[str, Any]:
    if "\x00" in req.email or "\x00" in req.college_name:
        raise HTTPException(status_code=400, detail="Input must not contain null bytes.")
    colleges_mod = _require_optional("05_web_app.indian_colleges", "Indian Colleges Directory")
    return colleges_mod.verify_student_email(req.email, college_name=req.college_name)


@app.post("/api/billing/submit-payment")
async def billing_submit_payment(request: Request) -> JSONResponse:
    content_type = (request.headers.get("content-type") or "").lower()
    raw_body = await request.body()
    if not raw_body:
        raise HTTPException(status_code=400, detail="Empty submission body.")

    if len(raw_body) > billing_store.MAX_PROOF_BYTES + 262144:
        raise HTTPException(status_code=413, detail="Submission exceeds the 5 MB proof file limit.")

    plan_type = "standard"
    email_val = ""
    utr_val = ""
    college_name_val = ""
    proof_filename: str | None = None
    proof_bytes: bytes | None = None

    if "multipart/form-data" in content_type:
        fields, proof_filename, proof_bytes = _parse_payment_multipart(
            request.headers.get("content-type") or "",
            raw_body,
        )
        plan_type = fields.get("plan_type") or fields.get("plan") or "standard"
        email_val = fields.get("email") or ""
        utr_val = fields.get("utr") or ""
        college_name_val = fields.get("college_name") or ""
    elif "application/json" in content_type:
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Expected JSON object.")
        plan_type = str(payload.get("plan_type") or payload.get("plan") or "standard")
        email_val = str(payload.get("email") or "")
        utr_val = str(payload.get("utr") or "")
        college_name_val = str(payload.get("college_name") or "")
        if payload.get("proof_base64") is not None and payload.get("proof_base64") != "":
            if not isinstance(payload.get("proof_base64"), str):
                raise HTTPException(status_code=400, detail="proof_base64 must be a base64 string.")
            proof_filename = str(payload.get("proof_filename") or "student_proof.png")
            try:
                proof_bytes = base64.b64decode(payload["proof_base64"], validate=True)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid proof_base64 data: {exc}") from exc
    else:
        raise HTTPException(status_code=400, detail="Use multipart/form-data or application/json.")

    try:
        result = billing_store.submit_payment(
            plan_type=plan_type,
            email=email_val,
            utr=utr_val,
            proof_filename=proof_filename,
            proof_bytes=proof_bytes,
            college_name=college_name_val,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    public_base = (
        (os.getenv("PUBLIC_BASE_URL") or "").strip()
        or (os.getenv("RENDER_EXTERNAL_URL") or "").strip()
        or str(request.base_url)
    ).rstrip("/")
    admin_url = f"{public_base}/admin"
    telegram_sent = await asyncio.to_thread(
        send_telegram_payment_alert,
        plan_type=result["plan_type"],
        amount_inr=int(result["amount_inr"]),
        email=result["email"],
        utr=result["utr"],
        submission_id=result["submission_id"],
        admin_url=admin_url,
        provisional_code=result.get("provisional_code"),
        college_name=str(result.get("college_name") or college_name_val or ""),
    )
    result["telegram_notified"] = bool(telegram_sent)

    resp = JSONResponse(status_code=200, content=result)
    prov_code = result.get("provisional_code")
    if prov_code:
        auth.sync_user_pro_plan(
            result.get("email") or email_val,
            plan_tier="pro",
            pro_code=str(prov_code),
            pro_expires_at=result.get("provisional_expires_at"),
        )
    _set_pro_cookies(
        resp,
        code=str(prov_code or ""),
        email=str(result.get("email") or email_val or ""),
        max_age=billing_store.PROVISIONAL_HOURS * 3600,
        request=request,
    )
    return resp


@app.post("/api/billing/redeem")
def billing_redeem_code(req: RedeemCodeRequest, request: Request) -> JSONResponse:
    try:
        result = billing_store.redeem_code(req.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    sess_tok = (request.cookies.get(auth.SESSION_COOKIE_NAME) or "").strip()
    sess_info = auth.get_session_info(sess_tok) if sess_tok else None
    sess_email = str(((sess_info or {}).get("user") or {}).get("email") or "").strip().lower()
    target_email = str(result.get("email") or sess_email or "").strip().lower()
    if target_email:
        auth.sync_user_pro_plan(
            target_email,
            plan_tier="pro",
            pro_code=str(result.get("code") or ""),
            pro_expires_at=result.get("expires_at"),
        )

    resp = JSONResponse(status_code=200, content=result)
    _set_pro_cookies(
        resp,
        code=str(result.get("code") or ""),
        email=target_email,
        max_age=plans.PRO_DURATION_DAYS * 86400,
        request=request,
    )
    return resp


# ---------------------------------------------------------------------------
# Private Owner Approval Panel (/admin)
# ---------------------------------------------------------------------------
@app.get("/admin", include_in_schema=False)
def serve_admin_panel() -> FileResponse:
    admin_path = STATIC_DIR / "admin.html"
    if not admin_path.is_file():
        raise HTTPException(status_code=500, detail="Admin panel admin.html is missing.")
    return FileResponse(admin_path, media_type="text/html; charset=utf-8")


@app.post("/api/admin/login")
def admin_login(req: AdminLoginRequest, request: Request) -> JSONResponse:
    if not billing_store.is_admin_configured():
        raise HTTPException(
            status_code=503,
            detail="ADMIN_PASSWORD is not configured in environment / .env.",
        )
    if not billing_store.verify_admin_password(req.password):
        raise HTTPException(status_code=401, detail="Invalid ADMIN_PASSWORD.")
    token = billing_store.create_admin_token()
    admin_sess_tok = auth.create_admin_session_token()
    resp = JSONResponse(status_code=200, content={"authenticated": True, "token": token})
    resp.set_cookie(
        key=auth.ADMIN_SESSION_COOKIE_NAME,
        value=admin_sess_tok,
        max_age=auth.ADMIN_SESSION_TTL_SECONDS,
        path="/",
        samesite="lax",
        httponly=True,
        secure=_is_https_request(request),
    )
    return resp


@app.get("/api/admin/submissions")
def admin_list_submissions(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return billing_store.list_submissions_and_codes()


@app.get("/api/admin/analytics")
def admin_get_analytics(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return analytics.get_admin_analytics()


@app.get("/api/admin/proof/{submission_id}")
def admin_preview_proof(submission_id: str, request: Request) -> FileResponse:
    _require_admin(request)
    try:
        proof_path, mime = billing_store.get_proof_file(submission_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path=proof_path, media_type=mime)


@app.post("/api/admin/submissions/{submission_id}/approve")
def admin_approve_submission(submission_id: str, request: Request) -> dict[str, Any]:
    _require_admin(request)
    try:
        res = billing_store.approve_submission(submission_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    auth.sync_user_pro_plan(
        res.get("email"),
        plan_tier="pro",
        pro_code=res.get("access_code"),
        pro_expires_at=res.get("expires_at"),
    )
    return res


@app.post("/api/admin/submissions/{submission_id}/reject")
def admin_reject_submission(submission_id: str, req: AdminRejectRequest, request: Request) -> dict[str, Any]:
    _require_admin(request)
    try:
        res = billing_store.reject_submission(submission_id, reason=req.reason)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sub_obj = res.get("submission") or {}
    auth.sync_user_pro_plan(
        sub_obj.get("email"),
        plan_tier="free",
        pro_code=None,
        pro_expires_at=None,
    )
    return res


@app.post("/api/admin/codes/generate")
def admin_generate_code(req: AdminGenerateCodeRequest, request: Request) -> dict[str, Any]:
    _require_admin(request)
    try:
        return billing_store.generate_owner_code(
            note=req.note,
            email=req.email,
            plan_type=req.plan_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/topics")
def list_topics(request: Request) -> dict[str, Any]:
    byok = _extract_byok_keys(request)
    saved = _list_saved_topics()
    saved_slugs = {t["slug"] for t in saved}
    presets = []
    for preset in RF_PRESETS:
        preset_slug = schema_utils.slugify_topic(preset["query"])
        presets.append(
            {
                **preset,
                "slug": preset_slug,
                "saved": preset_slug in saved_slugs,
            }
        )
    return {
        "topics": saved,
        "presets": presets,
        "gemini_status": _get_provider_status(byok),
        "active_tier": _active_tier(request),
        "dev_mode": plans.is_dev_mode(),
    }


@app.get("/api/topic/{slug}")
@app.get("/api/topics/{slug}")
def get_topic_detail(slug: str, request: Request) -> dict[str, Any]:
    byok = _extract_byok_keys(request)
    return _build_topic_detail(slug, byok_keys=byok)


async def _handle_new_concept(
    message: str,
    *,
    mode: str,
    force: bool,
    tier_id: str,
    byok_keys: dict[str, str],
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
    project_id: str | None = None,
    extra_context_append: str = "",
    media_parts: list[dict[str, Any]] | None = None,
    ui_attachments: list[dict[str, Any]] | None = None,
    topic_seed: str | None = None,
) -> dict[str, Any]:
    """Shared fast-chat-first pipeline for POST /api/generate, /api/chat, and /api/chat/upload."""
    requested_exports = _detect_exports(message, ui_attachments)
    blocked_exports = [
        fmt for fmt in requested_exports if not plans.is_export_format_allowed(tier_id, fmt)
    ]
    if blocked_exports:
        return JSONResponse(
            status_code=402,
            content=plans.build_upgrade_payload(
                tier_id,
                "video_exports",
                "60 fps Video export requires the Pro Plan (₹299 / 3 months — or ₹49 / 3 months for Verified Students). PDF, DOCX, Markdown & Anki CSV exports are Free!",
            ),
        )  # type: ignore[return-value]

    seed_text = (topic_seed or message).strip() or message
    try:
        slug, bundle_dir, concept, cached = await asyncio.to_thread(
            _ensure_fast_bundle,
            seed_text,
            force,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Concept bootstrap failed: {exc}") from exc

    generated_downloads: list[dict[str, Any]] = []
    for fmt in requested_exports:
        exported = await asyncio.to_thread(_build_single_artifact_locked, slug, fmt, tier_id)
        generated_downloads.append(exported)

    clean_project_id = (project_id or "").strip() or None
    context_parts: list[str] = []
    if clean_project_id:
        try:
            proj_ctx = workspace_store.build_project_context_prompt(clean_project_id)
            if proj_ctx:
                context_parts.append(proj_ctx)
        except Exception:
            pass
    if extra_context_append and extra_context_append.strip():
        context_parts.append(extra_context_append.strip())
    extra_context = "\n\n".join(context_parts)

    prompt_analysis = _analyze_prompt_intent(message)
    history = _load_chat_history(bundle_dir)
    ai_res: dict[str, Any] | None = None
    has_attachments = bool(ui_attachments) or bool(media_parts)

    if (
        not cached
        or not history
        or requested_exports
        or mode == "deep_research"
        or bool(byok_keys)
        or bool(preferred_provider)
        or has_attachments
    ):
        ai_res = await asyncio.to_thread(
            _route_ai_chat,
            message,
            mode=mode,
            concept=concept,
            history=[],
            is_followup=False,
            byok_keys=byok_keys,
            extra_context=extra_context,
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
            attachments=media_parts,
        )
        intent_val = ai_res.get("intent") or (prompt_analysis.get("intent") if prompt_analysis else None)
        user_turn = _make_turn(
            "user",
            message,
            is_initial_concept=True,
            intent=intent_val,
            attachments=ui_attachments,
        )
        assistant_turn = _make_turn(
            "assistant",
            ai_res.get("answer_markdown", ""),
            thinking_summary=ai_res.get("thinking_summary", ""),
            ai_mode=ai_res.get("mode", "offline_fallback"),
            provider=ai_res.get("provider", "offline"),
            model=ai_res.get("model", ""),
            citations=ai_res.get("citations", []),
            is_initial_concept=True,
            generated_downloads=generated_downloads,
            ai_error=ai_res.get("error"),
            ai_error_code=ai_res.get("error_code"),
            intent=intent_val,
        )
        if not history:
            history = [user_turn, assistant_turn]
        else:
            history.extend([user_turn, assistant_turn])
        _save_chat_history(bundle_dir, history)
    else:
        assistant_turn = history[-1]

    await asyncio.to_thread(_persist_concept_to_cloud, slug, bundle_dir, concept)

    if clean_project_id:
        try:
            workspace_store.link_project_item(
                clean_project_id,
                "thread",
                {"slug": slug, "title": concept.get("topic_title", slug)},
            )
        except Exception:
            pass

    detail = _build_topic_detail(
        slug,
        byok_keys=byok_keys,
        preferred_provider=preferred_provider,
        preferred_model=preferred_model,
    )
    ai_error = ai_res.get("error") if ai_res is not None else assistant_turn.get("ai_error")
    ai_error_code = ai_res.get("error_code") if ai_res is not None else assistant_turn.get("ai_error_code")
    intent_out = (
        (ai_res.get("intent") if ai_res is not None else assistant_turn.get("intent"))
        or (prompt_analysis.get("intent") if prompt_analysis else None)
    )
    return {
        "slug": slug,
        "cached": cached,
        "topic": detail,
        "assistant_turn": assistant_turn,
        "generated_downloads": generated_downloads,
        "attachments": ui_attachments or [],
        "gemini_status": _get_provider_status(
            byok_keys,
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
        ),
        "active_tier": tier_id,
        "ai_error": ai_error,
        "ai_error_code": ai_error_code,
        "intent": intent_out,
        "prompt_analysis": prompt_analysis,
    }


@app.post("/api/generate")
async def generate_topic(req: GenerateRequest, request: Request) -> Any:
    if "\x00" in req.topic:
        raise HTTPException(status_code=400, detail="Topic query must not contain null bytes.")
    topic_clean = req.topic.strip()
    if len(topic_clean) < 2:
        raise HTTPException(status_code=400, detail="Topic query must be at least 2 characters.")

    tier = _active_tier(request)
    byok = _extract_byok_keys(request)
    mode = _normalize_mode(req.mode)

    if mode == "pro_skills" and not plans.has_feature(tier, "pro_skills"):
        return _upgrade_response(tier, "pro_skills")

    quota = rate_limiter.check_and_consume(_client_key(request), tier, has_byok=bool(byok))
    if not quota["allowed"]:
        return JSONResponse(
            status_code=429,
            content={
                **plans.build_upgrade_payload(
                    tier,
                    "deep_research_unlimited",
                    f"Free daily limit ({quota['limit']}/day) reached. Upgrade to Pro (₹299 / 3 months — ₹49 for Verified Students) or add your own API key (BYOK) for unlimited queries.",
                ),
                "quota": quota,
            },
        )

    analytics.track_event_async(
        "chat_pro" if (tier == "pro" or mode == "pro_skills") else "chat_free",
        request,
        plan_tier=tier,
        path="/api/generate",
    )

    res = await _handle_new_concept(
        topic_clean,
        mode=mode,
        force=req.force,
        tier_id=tier,
        byok_keys=byok,
        preferred_provider=req.provider,
        preferred_model=req.model,
        project_id=req.project_id,
    )
    if isinstance(res, dict):
        res["quota"] = quota
    return res


async def _parse_chat_multipart_request(request: Request) -> tuple[dict[str, str], dict[str, Any]]:
    """Parse multipart/form-data chat upload and run universal file ingestion."""
    raw_body = await request.body()
    if not raw_body:
        raise HTTPException(status_code=400, detail="Empty upload body.")
    if len(raw_body) > file_ingestor.MAX_TOTAL_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Total upload exceeds the maximum request size limit.",
        )

    fields, raw_files = file_ingestor.parse_chat_multipart(
        request.headers.get("content-type") or "",
        raw_body,
    )
    try:
        ingested = await asyncio.to_thread(file_ingestor.ingest_uploaded_files, raw_files)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return fields, ingested


async def _process_chat_turn(
    request: Request,
    *,
    message: str,
    slug: str | None = None,
    mode: str = "fast",
    provider: str | None = None,
    model: str | None = None,
    project_id: str | None = None,
    ingested: dict[str, Any] | None = None,
) -> Any:
    if "\x00" in message:
        raise HTTPException(status_code=400, detail="Message must not contain null bytes.")

    ui_attachments: list[dict[str, Any]] = list((ingested or {}).get("attachments") or [])
    media_parts: list[dict[str, Any]] = list((ingested or {}).get("media_parts") or [])
    ingested_ctx: str = str((ingested or {}).get("context_markdown") or "")
    touchstone_analyses: list[dict[str, Any]] = list((ingested or {}).get("touchstone_analyses") or [])

    msg = message.strip()
    is_auto_message = False
    if not msg:
        if ui_attachments:
            msg = "Analyze the attached file(s) step-by-step and point out any RF, circuit, or code insights and fixes."
            is_auto_message = True
        else:
            raise HTTPException(status_code=400, detail="Message cannot be empty.")

    if len(msg) > 4000:
        raise HTTPException(status_code=400, detail="Message exceeds the 4000 character limit.")

    tier = _active_tier(request)
    byok = _extract_byok_keys(request)
    norm_mode = _normalize_mode(mode)

    if norm_mode == "pro_skills" and not plans.has_feature(tier, "pro_skills"):
        return _upgrade_response(tier, "pro_skills")

    quota = rate_limiter.check_and_consume(_client_key(request), tier, has_byok=bool(byok))
    if not quota["allowed"]:
        return JSONResponse(
            status_code=429,
            content={
                **plans.build_upgrade_payload(
                    tier,
                    "deep_research_unlimited",
                    f"Free daily limit ({quota['limit']}/day) reached. Upgrade to Pro (₹299 / 3 months — ₹49 for Verified Students) or add your own API key (BYOK) for unlimited queries.",
                ),
                "quota": quota,
            },
        )

    clean_project_id = (project_id or "").strip() or None
    for ts_analysis in touchstone_analyses:
        _save_rf_analysis(ts_analysis)
        if clean_project_id:
            try:
                workspace_store.link_project_item(
                    clean_project_id,
                    "scan",
                    {
                        "analysis_id": ts_analysis["analysis_id"],
                        "filename": ts_analysis["filename"],
                        "n_ports": ts_analysis["n_ports"],
                        "f0_ghz": (ts_analysis.get("kpis") or {}).get("f0_ghz"),
                        "min_s11_db": (ts_analysis.get("kpis") or {}).get("min_s11_db"),
                    },
                )
            except Exception:
                pass

    primary_touchstone = touchstone_analyses[0] if touchstone_analyses else None

    slug_clean = (slug or "").strip()
    if not slug_clean:
        if len(msg) < 2 and not ui_attachments:
            raise HTTPException(status_code=400, detail="Please enter at least 2 characters.")
        topic_seed = msg
        if is_auto_message and primary_touchstone is not None:
            topic_seed = f"Smith chart stub matching {primary_touchstone.get('filename', '')}".strip()
        elif is_auto_message and ui_attachments:
            topic_seed = f"RF analysis {ui_attachments[0].get('filename', 'uploaded file')}"

        res = await _handle_new_concept(
            msg,
            mode=norm_mode,
            force=False,
            tier_id=tier,
            byok_keys=byok,
            preferred_provider=provider,
            preferred_model=model,
            project_id=clean_project_id,
            extra_context_append=ingested_ctx,
            media_parts=media_parts,
            ui_attachments=ui_attachments,
            topic_seed=topic_seed,
        )
        if isinstance(res, dict):
            res["quota"] = quota
            res["attachments"] = ui_attachments
            res["touchstone_analysis"] = primary_touchstone
            res["touchstone_analyses"] = touchstone_analyses
        return res

    active_slug = slug_clean
    bundle_dir = _resolve_bundle_dir(active_slug)
    concept, _ = _load_concept(bundle_dir)
    history = _load_chat_history(bundle_dir)

    prompt_analysis = _analyze_prompt_intent(msg)
    requested_exports = _detect_exports(msg, ui_attachments)
    blocked_exports = [
        fmt for fmt in requested_exports if not plans.is_export_format_allowed(tier, fmt)
    ]
    if blocked_exports:
        return _upgrade_response(
            tier,
            "video_exports",
            "60 fps Video export requires the Pro Plan (₹299 / 3 months — or ₹49 / 3 months for Verified Students). PDF, DOCX, Markdown & Anki CSV exports are Free!",
        )

    generated_downloads: list[dict[str, Any]] = []
    for fmt in requested_exports:
        exported = await asyncio.to_thread(_build_single_artifact_locked, active_slug, fmt, tier)
        generated_downloads.append(exported)

    context_parts: list[str] = []
    if clean_project_id:
        try:
            proj_ctx = workspace_store.build_project_context_prompt(clean_project_id)
            if proj_ctx:
                context_parts.append(proj_ctx)
        except Exception:
            pass
    if ingested_ctx.strip():
        context_parts.append(ingested_ctx.strip())
    extra_context = "\n\n".join(context_parts)

    user_turn = _make_turn(
        "user",
        msg,
        is_initial_concept=False,
        attachments=ui_attachments,
    )
    ai_res: dict[str, Any] | None = None

    if requested_exports and _is_export_only(msg, requested_exports) and not ui_attachments:
        labels = ", ".join(item["label"] for item in generated_downloads)
        intent_val = prompt_analysis.get("intent") if prompt_analysis else "artifact_export"
        assistant_turn = _make_turn(
            "assistant",
            f"Your requested export (**{labels}**) for **{concept['topic_title']}** is ready. Click below to download.",
            thinking_summary=(
                f"Detected explicit export request ({labels}) for active bundle `{active_slug}`. "
                "Built only the requested artifact format(s) on demand without running unnecessary exports."
            ),
            ai_mode="export_action",
            provider="local",
            model="on_demand_exporter",
            is_initial_concept=False,
            generated_downloads=generated_downloads,
            intent=intent_val,
        )
    else:
        ai_res = await asyncio.to_thread(
            _route_ai_chat,
            msg,
            mode=norm_mode,
            concept=concept,
            history=history,
            is_followup=True,
            byok_keys=byok,
            extra_context=extra_context,
            preferred_provider=provider,
            preferred_model=model,
            attachments=media_parts,
        )
        intent_val = ai_res.get("intent") or (prompt_analysis.get("intent") if prompt_analysis else None)
        assistant_turn = _make_turn(
            "assistant",
            ai_res.get("answer_markdown", ""),
            thinking_summary=ai_res.get("thinking_summary", ""),
            ai_mode=ai_res.get("mode", "offline_fallback"),
            provider=ai_res.get("provider", "offline"),
            model=ai_res.get("model", ""),
            citations=ai_res.get("citations", []),
            is_initial_concept=False,
            generated_downloads=generated_downloads,
            ai_error=ai_res.get("error"),
            ai_error_code=ai_res.get("error_code"),
            intent=intent_val,
        )

    history.extend([user_turn, assistant_turn])
    _save_chat_history(bundle_dir, history)
    await asyncio.to_thread(_persist_concept_to_cloud, active_slug, bundle_dir, concept)

    if clean_project_id:
        try:
            workspace_store.link_project_item(
                clean_project_id,
                "thread",
                {"slug": active_slug, "title": concept.get("topic_title", active_slug)},
            )
        except Exception:
            pass

    ai_error = ai_res.get("error") if ai_res is not None else None
    ai_error_code = ai_res.get("error_code") if ai_res is not None else None
    intent_out = assistant_turn.get("intent") or (prompt_analysis.get("intent") if prompt_analysis else None)
    return {
        "slug": active_slug,
        "user_turn": user_turn,
        "assistant_turn": assistant_turn,
        "generated_downloads": generated_downloads,
        "downloads": _collect_downloads(active_slug, bundle_dir),
        "chat_history": history,
        "attachments": ui_attachments,
        "touchstone_analysis": primary_touchstone,
        "touchstone_analyses": touchstone_analyses,
        "gemini_status": _get_provider_status(
            byok,
            preferred_provider=provider,
            preferred_model=model,
        ),
        "active_tier": tier,
        "quota": quota,
        "ai_error": ai_error,
        "ai_error_code": ai_error_code,
        "intent": intent_out,
        "prompt_analysis": prompt_analysis,
    }


@app.post("/api/chat")
async def chat_endpoint(request: Request) -> Any:
    tier = _active_tier(request)
    analytics.track_event_async(
        "chat_pro" if tier == "pro" else "chat_free",
        request,
        plan_tier=tier,
        path="/api/chat",
    )
    content_type = (request.headers.get("content-type") or "").lower()
    if "multipart/form-data" in content_type:
        fields, ingested = await _parse_chat_multipart_request(request)
        return await _process_chat_turn(
            request,
            message=fields.get("message", ""),
            slug=fields.get("slug") or None,
            mode=fields.get("mode") or "fast",
            provider=fields.get("provider") or None,
            model=fields.get("model") or None,
            project_id=fields.get("project_id") or None,
            ingested=ingested,
        )

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid JSON payload: {exc}") from exc
    try:
        req = ChatRequest.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    return await _process_chat_turn(
        request,
        message=req.message,
        slug=req.slug,
        mode=req.mode,
        provider=req.provider,
        model=req.model,
        project_id=req.project_id,
        ingested=None,
    )


@app.post("/api/chat/upload")
async def chat_upload_endpoint(request: Request) -> Any:
    """Universal multimodal chat uploader accepting up to 5 files/images (10 MB each)."""
    content_type = (request.headers.get("content-type") or "").lower()
    if "multipart/form-data" not in content_type:
        raise HTTPException(
            status_code=400,
            detail="Expected multipart/form-data request for /api/chat/upload.",
        )
    fields, ingested = await _parse_chat_multipart_request(request)
    return await _process_chat_turn(
        request,
        message=fields.get("message", ""),
        slug=fields.get("slug") or None,
        mode=fields.get("mode") or "fast",
        provider=fields.get("provider") or None,
        model=fields.get("model") or None,
        project_id=fields.get("project_id") or None,
        ingested=ingested,
    )


@app.post("/api/export/{slug}/{fmt}")
async def export_artifact_on_demand(slug: str, fmt: str, request: Request) -> Any:
    tier = _active_tier(request)
    normalized = _normalize_format(fmt)
    if normalized not in EXPORTABLE_FORMATS:
        raise HTTPException(
            status_code=404,
            detail=f"Unsupported export format {fmt!r}. Expected one of: pdf, docx, video, gif, csv, md.",
        )
    if not plans.is_export_format_allowed(tier, normalized):
        return _upgrade_response(
            tier,
            "video_exports",
            "60 fps Video export requires the Pro Plan (₹299 / 3 months — or ₹49 / 3 months for Verified Students). PDF, DOCX, Markdown & Anki CSV exports are Free!",
        )
    return await asyncio.to_thread(_build_single_artifact_locked, slug, normalized, tier)


@app.get("/api/motion/{slug}")
def serve_motion_html(slug: str) -> FileResponse:
    bundle_dir = _resolve_bundle_dir(slug)
    motion_path = bundle_dir / "motion_interactive.html"
    if not motion_path.is_file() or motion_path.stat().st_size == 0:
        concept, _ = _load_concept(bundle_dir)
        motion_path.write_text(html_generator.generate_interactive_html(concept), encoding="utf-8")
    return FileResponse(motion_path, media_type="text/html; charset=utf-8")


@app.get("/api/download/{slug}/{fmt}")
def download_artifact(slug: str, fmt: str) -> FileResponse:
    bundle_dir = _resolve_bundle_dir(slug)
    normalized = _normalize_format(fmt)
    spec = DOWNLOAD_FORMATS.get(normalized)
    if spec is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unsupported download format {fmt!r}. Expected one of: pdf, docx, video, gif, md, csv.",
        )

    if normalized == "video":
        mp4_path = bundle_dir / "motion_clip.mp4"
        gif_path = bundle_dir / "motion_clip.gif"
        if not (mp4_path.is_file() and mp4_path.stat().st_size > 0) and not (
            gif_path.is_file() and gif_path.stat().st_size > 0
        ):
            _rehydrate_artifact_from_cloud(slug, bundle_dir, "video", "motion_clip.mp4")
            if not (mp4_path.is_file() and mp4_path.stat().st_size > 0):
                _rehydrate_artifact_from_cloud(slug, bundle_dir, "gif", "motion_clip.gif")
        if mp4_path.is_file() and mp4_path.stat().st_size > 0:
            file_path, media_type, filename = mp4_path, "video/mp4", "motion_clip.mp4"
        elif gif_path.is_file() and gif_path.stat().st_size > 0:
            file_path, media_type, filename = gif_path, "image/gif", "motion_clip.gif"
        else:
            raise HTTPException(
                status_code=404,
                detail=f"Video/GIF not built yet for topic {slug!r}. Use POST /api/export/{slug}/video first.",
            )
        return FileResponse(
            path=file_path,
            media_type=media_type,
            filename=f"{slug}_{filename}",
            content_disposition_type="attachment",
        )

    filename, media_type, _ = spec
    file_path = bundle_dir / filename
    if not file_path.is_file() or file_path.stat().st_size == 0:
        _rehydrate_artifact_from_cloud(slug, bundle_dir, normalized, filename)
    if not file_path.is_file() or file_path.stat().st_size == 0:
        raise HTTPException(
            status_code=404,
            detail=f"Artifact '{filename}' not built yet for topic {slug!r}. Use POST /api/export/{slug}/{normalized} first.",
        )

    return FileResponse(
        path=file_path,
        media_type=media_type,
        filename=f"{slug}_{filename}",
        content_disposition_type="attachment",
    )


@app.get("/api/equation/{slug}/{eq_id}.png")
def render_equation_image(
    slug: str,
    eq_id: str,
    theme: str = Query(default="light", pattern="^(light|dark)$"),
) -> Response:
    if not _EQ_ID_RE.match(eq_id):
        raise HTTPException(status_code=404, detail=f"Invalid equation id: {eq_id!r}")

    bundle_dir = _resolve_bundle_dir(slug)
    concept, mtime_ns = _load_concept(bundle_dir)

    target_eq = next((eq for eq in concept.get("equations", []) if eq.get("id") == eq_id), None)
    if target_eq is None:
        raise HTTPException(status_code=404, detail=f"Equation {eq_id!r} not found in {slug!r}")

    try:
        png_bytes = _render_equation_cached(slug, eq_id, theme, mtime_ns, target_eq["latex"])
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Equation rendering failed: {exc}") from exc

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/api/keyframe/{slug}/{name}")
def serve_keyframe_image(slug: str, name: str) -> FileResponse:
    if name not in ALLOWED_KEYFRAMES:
        raise HTTPException(status_code=404, detail=f"Unknown keyframe: {name!r}")
    bundle_dir = _resolve_bundle_dir(slug)
    kf_path = bundle_dir / "keyframes" / name
    if not kf_path.is_file():
        raise HTTPException(status_code=404, detail=f"Keyframe '{name}' not found for {slug!r}")
    return FileResponse(kf_path, media_type="image/png")


# ---------------------------------------------------------------------------
# Touchstone (.s1p / .s2p / .s4p) Analyzer & Smith Chart Matching Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/rf/samples")
def list_rf_samples(request: Request) -> dict[str, Any]:
    parser_mod = _optional_import("07_rf_analyzer.touchstone_parser")
    tier = _active_tier(request)
    if parser_mod is None:
        samples = [
            {
                "id": "patch",
                "filename": "patch_2p4ghz_mismatched.s1p",
                "label": "2.4 GHz Mismatched Patch (.s1p)",
                "description": "1-port microstrip patch antenna sample",
                "n_ports": 1,
            },
            {
                "id": "mimo",
                "filename": "mimo_3p5ghz_2port.s2p",
                "label": "3.5 GHz 5G MIMO 2-Port (.s2p)",
                "description": "2-port 5G n78 MIMO array sample",
                "n_ports": 2,
            },
            {
                "id": "mimo4",
                "filename": "mimo_4port_3p5ghz.s4p",
                "label": "3.50 GHz 5G n78 4-Port MIMO Antenna Array (.s4p)",
                "description": "4-port 5G n78 MIMO antenna array sample with multi-port isolation & ECC",
                "n_ports": 4,
            },
        ]
    else:
        samples = parser_mod.list_samples()
    return {
        "samples": samples,
        "unlocked": True,
        "tier_required": "free",
    }


@app.get("/api/rf/sample/{sample_name}")
def get_rf_sample(sample_name: str, request: Request) -> Any:
    del request
    if not sample_name or "/" in sample_name or "\\" in sample_name or ".." in sample_name or "\x00" in sample_name:
        raise HTTPException(status_code=400, detail="Invalid sample name.")

    parser_mod = _require_optional("07_rf_analyzer.touchstone_parser", "Touchstone Parser")
    try:
        filename, raw_text = parser_mod.load_sample_touchstone(sample_name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to load sample {sample_name!r}: {exc}") from exc

    return {
        "sample_name": sample_name,
        "filename": filename,
        "content": raw_text,
    }


@app.post("/api/rf/upload")
@app.post("/api/rf/analyze")
async def analyze_touchstone_endpoint(request: Request) -> Any:
    """Analyze uploaded .s1p/.s2p/.s4p Touchstone files — 100% Free for all users."""
    solver_mod = _require_optional("07_rf_analyzer.lmatch_solver", "Touchstone L-Match Solver")
    content_type = (request.headers.get("content-type") or "").lower()
    raw_body = await request.body()
    if not raw_body:
        raise HTTPException(
            status_code=400,
            detail="Empty request body; upload a .s1p/.s2p/.s4p file or JSON {filename, content}.",
        )
    if len(raw_body) > _MAX_TOUCHSTONE_BYTES:
        raise HTTPException(status_code=413, detail="Touchstone payload exceeds 10 MB limit.")

    filename = request.query_params.get("filename") or "upload.s1p"
    project_id = (request.query_params.get("project_id") or "").strip() or None
    text_content: str | None = None

    if "application/json" in content_type:
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("content"), str) or not payload["content"].strip():
            raise HTTPException(status_code=400, detail="JSON body must include non-empty string 'content' field.")
        raw_fn = str(payload.get("filename") or filename).replace("\\", "/").split("/")[-1].strip()
        filename = raw_fn if raw_fn and raw_fn not in (".", "..") else "upload.s1p"
        text_content = payload["content"]
        if payload.get("project_id"):
            project_id = str(payload["project_id"]).strip() or project_id
    elif "multipart/form-data" in content_type:
        parsed = _parse_multipart_upload(request.headers.get("content-type") or "", raw_body)
        if parsed is None:
            raise HTTPException(status_code=400, detail="Could not extract Touchstone file from multipart form data.")
        filename, text_content = parsed
        if not text_content.strip():
            raise HTTPException(status_code=400, detail="Uploaded Touchstone file is empty.")
    else:
        text_content = raw_body.decode("utf-8", errors="replace")
        if not text_content.strip():
            raise HTTPException(status_code=400, detail="Touchstone request body is empty.")

    try:
        analysis = await asyncio.to_thread(solver_mod.analyze_touchstone, text_content, filename)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Touchstone analysis failed: {exc}") from exc

    _save_rf_analysis(analysis)

    if project_id:
        try:
            kpis = analysis.get("kpis") or {}
            workspace_store.link_project_item(
                project_id,
                "scan",
                {
                    "analysis_id": analysis["analysis_id"],
                    "filename": analysis["filename"],
                    "n_ports": analysis["n_ports"],
                    "f0_ghz": kpis.get("f0_ghz"),
                    "min_s11_db": kpis.get("min_s11_db"),
                },
            )
        except Exception:
            pass

    return analysis


@app.post("/api/rf/script/{analysis_id}")
async def build_rf_postprocessing_script(analysis_id: str, request: Request) -> Any:
    tier = _active_tier(request)
    if not plans.has_feature(tier, "pro_skills"):
        return _upgrade_response(
            tier,
            "pro_skills",
            "Automated Python post-processing script (.py) generation requires the Pro Plan (₹299 / 3 months — or ₹49 / 3 months for Verified Students).",
        )

    analysis = _load_rf_analysis(analysis_id)
    ta_mod = _require_optional("07_rf_analyzer.touchstone_analyzer", "Touchstone Analyzer")
    try:
        script_filename, script_source = await asyncio.to_thread(
            ta_mod.generate_postprocessing_script,
            analysis,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Post-processing script generation failed: {exc}") from exc

    safe_filename = Path(str(script_filename)).name
    return {
        "analysis_id": analysis_id,
        "filename": safe_filename,
        "code": script_source,
        "size_bytes": len(script_source.encode("utf-8")),
        "download_url": f"/api/rf/script/{analysis_id}/download",
    }


@app.get("/api/rf/script/{analysis_id}/download")
async def download_rf_postprocessing_script(analysis_id: str, request: Request) -> Any:
    tier = _active_tier(request)
    if not plans.has_feature(tier, "pro_skills"):
        return _upgrade_response(
            tier,
            "pro_skills",
            "Automated Python post-processing script (.py) downloads require the Pro Plan (₹299 / 3 months — or ₹49 / 3 months for Verified Students).",
        )

    analysis = _load_rf_analysis(analysis_id)
    ta_mod = _require_optional("07_rf_analyzer.touchstone_analyzer", "Touchstone Analyzer")
    try:
        script_filename, script_source = await asyncio.to_thread(
            ta_mod.generate_postprocessing_script,
            analysis,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Post-processing script generation failed: {exc}") from exc

    safe_filename = Path(str(script_filename)).name
    return Response(
        content=script_source.encode("utf-8"),
        media_type="text/x-python; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'},
    )


def _build_rf_pdf_locked(report_mod: Any, analysis: dict[str, Any], pdf_path: Path) -> None:
    with _RENDER_LOCK:
        if not (pdf_path.is_file() and pdf_path.stat().st_size > 0):
            report_mod.build_touchstone_pdf_report(analysis, pdf_path)


@app.post("/api/rf/report/{analysis_id}/pdf")
async def build_rf_pdf_report(analysis_id: str, request: Request) -> Any:
    del request
    report_mod = _require_optional("07_rf_analyzer.report_pdf", "Touchstone PDF Report Builder")
    analysis = _load_rf_analysis(analysis_id)
    pdf_path = RF_ANALYSES_DIR / f"{analysis_id}_report.pdf"

    if not (pdf_path.is_file() and pdf_path.stat().st_size > 0):
        await asyncio.to_thread(_build_rf_pdf_locked, report_mod, analysis, pdf_path)

    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        raise HTTPException(status_code=500, detail="Failed to build Touchstone PDF report.")

    return {
        "analysis_id": analysis_id,
        "filename": pdf_path.name,
        "size_bytes": pdf_path.stat().st_size,
        "download_url": f"/api/rf/report/{analysis_id}/download",
    }


@app.get("/api/rf/report/{analysis_id}/download")
def download_rf_pdf_report(analysis_id: str, request: Request) -> Any:
    del request

    if not _ID_RE.match(analysis_id):
        raise HTTPException(status_code=404, detail=f"Invalid analysis id: {analysis_id!r}")
    pdf_path = RF_ANALYSES_DIR / f"{analysis_id}_report.pdf"
    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        raise HTTPException(
            status_code=404,
            detail=f"PDF report not built yet for analysis {analysis_id!r}. Call POST /api/rf/report/{analysis_id}/pdf first.",
        )
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"rf_touchstone_report_{analysis_id}.pdf",
        content_disposition_type="attachment",
    )


# ---------------------------------------------------------------------------
# Pro RF & Telecom Skills Hub & Custom Skills Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/skills")
def list_pro_skills(request: Request) -> dict[str, Any]:
    tier = _active_tier(request)
    reg = _optional_import("08_skills.skill_registry")
    if reg is None:
        raw_skills = [
            {
                "id": "hfss_pyaedt",
                "name": "HFSS Optimetrics & PSO Optimizer",
                "category": "em_automation",
                "tier_required": "pro",
                "description": "Generates parameterized PyAEDT Hfss Python scripts with Optimetrics and PSO optimization hooks.",
                "downloadable_ext": ".py",
            },
            {
                "id": "deep_research",
                "name": "Deep EMFT & Datasheet Analyzer",
                "category": "research",
                "tier_required": "pro",
                "description": "Multi-step RF trade-off matrices, tolerance sensitivity & VNA lab debugging playbooks.",
                "downloadable_ext": ".md",
            },
            {
                "id": "pyaedt_wizard",
                "name": "PyAEDT Setup & Troubleshooting Wizard",
                "category": "em_automation",
                "tier_required": "pro",
                "description": "Diagnoses Ansys HFSS port/boundary setups and builds ready-to-run PyAEDT templates.",
                "downloadable_ext": ".py",
            },
            {
                "id": "touchstone_postproc",
                "name": "Touchstone .s2p/.s4p Post-Processor",
                "category": "measurement",
                "tier_required": "pro",
                "description": "Generates Python post-processing scripts for multi-port S-parameters, ECC, and Diversity Gain.",
                "downloadable_ext": ".py",
            },
            {
                "id": "smith_lmatch_stub",
                "name": "Smith Chart L-Match & Stub Automator",
                "category": "matching",
                "tier_required": "pro",
                "description": "Synthesizes lumped L-section and microstrip single-stub matching networks with Python plots.",
                "downloadable_ext": ".py",
            },
        ]
    else:
        raw_skills = reg.list_skills()

    toggles = workspace_store.get_skill_toggles()
    skills = [
        {
            **s,
            "enabled": toggles.get(s["id"], True),
            "builtin": True,
        }
        for s in raw_skills
    ]
    custom_skills = [
        {**cs, "builtin": False}
        for cs in workspace_store.list_custom_skills()
    ]
    return {
        "skills": skills,
        "custom_skills": custom_skills,
        "toggles": toggles,
        "tier_required": "pro",
        "unlocked": plans.has_feature(tier, "pro_skills"),
    }


@app.post("/api/skills/custom")
def create_custom_skill_endpoint(req: CustomSkillCreateRequest) -> dict[str, Any]:
    try:
        return workspace_store.create_custom_skill(
            name=req.name,
            description=req.description,
            trigger_keywords=req.trigger_keywords,
            system_instructions=req.system_instructions,
            enabled=req.enabled,
            category=req.category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/skills/custom/{skill_id}")
@app.patch("/api/skills/custom/{skill_id}")
def update_custom_skill_endpoint(skill_id: str, req: CustomSkillUpdateRequest) -> dict[str, Any]:
    updates = req.model_dump(exclude_none=True)
    try:
        return workspace_store.update_custom_skill(skill_id, updates)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/skills/custom/{skill_id}")
def delete_custom_skill_endpoint(skill_id: str) -> dict[str, Any]:
    try:
        workspace_store.delete_custom_skill(skill_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"deleted": True, "skill_id": skill_id}


@app.post("/api/skills/{skill_id}/toggle")
def toggle_skill_endpoint(skill_id: str, req: SkillToggleRequest) -> dict[str, Any]:
    try:
        return workspace_store.set_skill_enabled(skill_id, req.enabled)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/skills/run")
async def run_pro_skill(req: SkillRunRequest, request: Request) -> Any:
    tier = _active_tier(request)
    if not plans.has_feature(tier, "pro_skills"):
        return _upgrade_response(
            tier,
            "pro_skills",
            "Ansys HFSS PyAEDT Automation and Deep RF Research skills require the Pro Plan (₹299 / 3 months — or ₹49 / 3 months for Verified Students).",
        )

    if "\x00" in req.query:
        raise HTTPException(status_code=400, detail="Query must not contain null bytes.")
    query_clean = req.query.strip()
    if len(query_clean) < 2:
        raise HTTPException(status_code=400, detail="Skill query must be at least 2 characters.")

    analytics.track_event_async("chat_pro", request, plan_tier="pro", path="/api/skills/run")

    byok = _extract_byok_keys(request)
    pref_provider = _normalize_pref(req.provider)
    pref_model = _normalize_pref(req.model)
    requested_skill_id = (req.skill_id or "").strip()
    if requested_skill_id and (
        "/" in requested_skill_id
        or "\\" in requested_skill_id
        or ".." in requested_skill_id
        or "\x00" in requested_skill_id
    ):
        raise HTTPException(status_code=400, detail=f"Invalid skill_id: {requested_skill_id!r}")

    try:
        custom_skill = workspace_store.get_custom_skill(requested_skill_id) if requested_skill_id else None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    sm_mod = _optional_import("08_skills.super_models_catalog")
    super_model_obj = (
        sm_mod.get_super_model(requested_skill_id)
        if (sm_mod is not None and requested_skill_id)
        else None
    )

    if super_model_obj is not None:
        skill_id = super_model_obj["id"]
        clean_proj_ctx = ""
        if req.project_id:
            try:
                clean_proj_ctx = workspace_store.build_project_context_prompt(req.project_id.strip())
            except Exception:
                clean_proj_ctx = ""
        try:
            result = await asyncio.to_thread(
                sm_mod.run_super_model,
                skill_id,
                query_clean,
                byok_keys=byok or None,
                preferred_provider=pref_provider,
                preferred_model=pref_model,
                project_context=clean_proj_ctx,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Super Model execution failed: {exc}") from exc
    elif custom_skill is not None:
        skill_id = custom_skill["id"]
        try:
            result = await asyncio.to_thread(
                workspace_store.execute_custom_skill,
                custom_skill,
                query_clean,
                byok_keys=byok or None,
                preferred_provider=pref_provider,
                preferred_model=pref_model,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Custom skill execution failed: {exc}") from exc
    else:
        reg = _require_optional("08_skills.skill_registry", "RF Pro Skill Registry")
        skill_id = requested_skill_id or reg.match_skill(query_clean)

        try:
            result = await asyncio.to_thread(reg.run_skill, skill_id, query_clean, req.params)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Skill execution failed: {exc}") from exc

    run_id = uuid.uuid4().hex[:12]
    run_dir = SKILL_RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    artifact_filename = result.get("artifact_filename")
    artifact_content = result.get("artifact_content")
    artifact_media_type = result.get("artifact_media_type") or "text/plain; charset=utf-8"

    saved_artifact_path: Path | None = None
    if artifact_filename and artifact_content:
        safe_name = Path(str(artifact_filename)).name
        saved_artifact_path = run_dir / safe_name
        saved_artifact_path.write_text(str(artifact_content), encoding="utf-8")

    record = {
        "run_id": run_id,
        "skill_id": result.get("skill_id", skill_id),
        "artifact_filename": saved_artifact_path.name if saved_artifact_path else None,
        "artifact_media_type": artifact_media_type,
        "artifact_path": str(saved_artifact_path) if saved_artifact_path else None,
    }
    _SKILL_RUNS[run_id] = record
    (run_dir / "meta.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

    download_url = f"/api/skills/download/{run_id}" if saved_artifact_path else None
    clean_project_id = (req.project_id or "").strip() or None
    if clean_project_id:
        try:
            workspace_store.link_project_item(
                clean_project_id,
                "script",
                {
                    "run_id": run_id,
                    "skill_id": record["skill_id"],
                    "title": result.get("title", ""),
                    "artifact_filename": record["artifact_filename"],
                    "download_url": download_url,
                },
            )
        except Exception:
            pass

    return {
        "run_id": run_id,
        **result,
        "download_url": download_url,
    }


@app.get("/api/skills/download/{run_id}")
def download_pro_skill_artifact(run_id: str, request: Request) -> Any:
    tier = _active_tier(request)
    if not plans.has_feature(tier, "pro_skills"):
        return _upgrade_response(tier, "pro_skills")

    if not _ID_RE.match(run_id):
        raise HTTPException(status_code=404, detail=f"Invalid run id: {run_id!r}")

    rec = _SKILL_RUNS.get(run_id)
    if rec is None:
        meta_path = SKILL_RUNS_DIR / run_id / "meta.json"
        if meta_path.is_file():
            rec = json.loads(meta_path.read_text(encoding="utf-8"))
            _SKILL_RUNS[run_id] = rec
    if rec is None or not rec.get("artifact_path"):
        raise HTTPException(status_code=404, detail=f"No downloadable artifact found for skill run {run_id!r}.")

    fpath = Path(rec["artifact_path"]).resolve()
    try:
        fpath.relative_to(SKILL_RUNS_DIR.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=f"Invalid artifact path for skill run {run_id!r}.") from exc
    if not fpath.is_file():
        raise HTTPException(status_code=404, detail=f"Artifact file missing for skill run {run_id!r}.")

    return FileResponse(
        path=fpath,
        media_type=rec.get("artifact_media_type") or "text/plain; charset=utf-8",
        filename=rec.get("artifact_filename") or fpath.name,
        content_disposition_type="attachment",
    )


# ---------------------------------------------------------------------------
# 32-Model RF, Optimization, Surrogate Modeling & Automation Super-Model Suite
# ---------------------------------------------------------------------------
@app.get("/api/super-models")
def list_super_models_endpoint(
    request: Request,
    category: str | None = Query(default=None),
    search: str | None = Query(default=None),
) -> dict[str, Any]:
    """Browse & search all 32 RF Super Models across 6 categories (open to Free + Pro)."""
    tier = _active_tier(request)
    sm_mod = _require_optional("08_skills.super_models_catalog", "RF Super Models Catalog")
    payload = sm_mod.list_super_models(category=category, search=search)
    return {
        **payload,
        "unlocked": plans.has_feature(tier, "super_models"),
        "active_tier": tier,
        "tier_required": "pro",
    }


@app.get("/api/super-models/{model_id}")
def get_super_model_endpoint(model_id: str, request: Request) -> dict[str, Any]:
    tier = _active_tier(request)
    sm_mod = _require_optional("08_skills.super_models_catalog", "RF Super Models Catalog")
    found = sm_mod.get_super_model(model_id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"Unknown RF Super Model: {model_id!r}")

    analytics.track_event_async(
        "chat_pro",
        request,
        plan_tier="pro",
        path=f"/api/super-models/{model_id}/run",
    )
    return {
        "model": found,
        "unlocked": plans.has_feature(tier, "super_models"),
        "active_tier": tier,
        "tier_required": "pro",
    }


@app.get("/api/super-models/{model_id}/preview")
def preview_super_model_endpoint(model_id: str, request: Request) -> dict[str, Any]:
    """Return an honest sample preview (verified math + runnable .py snippet) for Free/Pro users."""
    tier = _active_tier(request)
    sm_mod = _require_optional("08_skills.super_models_catalog", "RF Super Models Catalog")
    try:
        preview = sm_mod.get_super_model_sample_preview(model_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        **preview,
        "unlocked": plans.has_feature(tier, "super_models"),
        "active_tier": tier,
    }


@app.post("/api/super-models/{model_id}/run")
async def run_super_model_endpoint(model_id: str, req: SuperModelRunRequest, request: Request) -> Any:
    """Launch one of the 32 Pro RF Super Models (Pro Plan required; Free gets clean HTTP 402)."""
    tier = _active_tier(request)
    if not plans.has_feature(tier, "super_models"):
        return _upgrade_response(
            tier,
            "super_models",
            "All 32+ RF Optimization, Surrogate Modeling, PyAEDT & Automation Super Models require the Pro Plan (₹299 / 3 months — or ₹49 / 3 months for Verified Students, with instant 24h provisional unlock on UPI submission).",
        )

    if "\x00" in (req.query or ""):
        raise HTTPException(status_code=400, detail="Query must not contain null bytes.")

    sm_mod = _require_optional("08_skills.super_models_catalog", "RF Super Models Catalog")
    found = sm_mod.get_super_model(model_id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"Unknown RF Super Model: {model_id!r}")

    analytics.track_event_async(
        "chat_pro",
        request,
        plan_tier="pro",
        path=f"/api/super-models/{model_id}/run",
    )

    byok = _extract_byok_keys(request)
    pref_provider = _normalize_pref(req.provider)
    pref_model = _normalize_pref(req.model)
    clean_project_id = (req.project_id or "").strip() or None
    proj_ctx = ""
    if clean_project_id:
        try:
            proj_ctx = workspace_store.build_project_context_prompt(clean_project_id)
        except Exception:
            proj_ctx = ""

    try:
        result = await asyncio.to_thread(
            sm_mod.run_super_model,
            model_id,
            req.query.strip() or None,
            byok_keys=byok or None,
            preferred_provider=pref_provider,
            preferred_model=pref_model,
            project_context=proj_ctx,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Super Model execution failed: {exc}") from exc

    run_id = uuid.uuid4().hex[:12]
    run_dir = SKILL_RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    artifact_filename = result.get("artifact_filename")
    artifact_content = result.get("artifact_content")
    artifact_media_type = result.get("artifact_media_type") or "text/x-python; charset=utf-8"

    saved_artifact_path: Path | None = None
    if artifact_filename and artifact_content:
        safe_name = Path(str(artifact_filename)).name
        saved_artifact_path = run_dir / safe_name
        saved_artifact_path.write_text(str(artifact_content), encoding="utf-8")

    record = {
        "run_id": run_id,
        "skill_id": result.get("skill_id", model_id),
        "artifact_filename": saved_artifact_path.name if saved_artifact_path else None,
        "artifact_media_type": artifact_media_type,
        "artifact_path": str(saved_artifact_path) if saved_artifact_path else None,
    }
    _SKILL_RUNS[run_id] = record
    (run_dir / "meta.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

    download_url = f"/api/skills/download/{run_id}" if saved_artifact_path else None
    if clean_project_id:
        try:
            workspace_store.link_project_item(
                clean_project_id,
                "script",
                {
                    "run_id": run_id,
                    "skill_id": record["skill_id"],
                    "title": result.get("title", ""),
                    "artifact_filename": record["artifact_filename"],
                    "download_url": download_url,
                },
            )
        except Exception:
            pass

    return {
        "run_id": run_id,
        **result,
        "download_url": download_url,
    }


# ---------------------------------------------------------------------------
# Workspace Projects Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/projects")
def list_workspace_projects() -> dict[str, Any]:
    return workspace_store.list_projects()


@app.post("/api/projects")
def create_workspace_project(req: ProjectCreateRequest) -> dict[str, Any]:
    try:
        return workspace_store.create_project(
            name=req.name,
            description=req.description,
            substrate=req.substrate,
            target_band=req.target_band,
            solver=req.solver,
            instructions=req.instructions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}")
def get_workspace_project(project_id: str) -> dict[str, Any]:
    try:
        project = workspace_store.get_project(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project {project_id!r} not found.")
    return project


@app.put("/api/projects/{project_id}")
@app.patch("/api/projects/{project_id}")
def update_workspace_project(project_id: str, req: ProjectUpdateRequest) -> dict[str, Any]:
    updates = req.model_dump(exclude_none=True)
    try:
        return workspace_store.update_project(project_id, updates)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/projects/{project_id}")
def delete_workspace_project(project_id: str) -> dict[str, Any]:
    try:
        workspace_store.delete_project(project_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"deleted": True, "project_id": project_id}


@app.post("/api/projects/{project_id}/link")
def link_workspace_project_item(project_id: str, req: ProjectLinkRequest) -> dict[str, Any]:
    try:
        return workspace_store.link_project_item(project_id, req.item_type, req.item)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}/export-zip")
def export_workspace_project_zip(project_id: str) -> Response:
    try:
        zip_name, zip_bytes = workspace_store.build_project_export_zip(project_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    safe_zip_name = Path(str(zip_name)).name
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_zip_name}"'},
    )


# ---------------------------------------------------------------------------
# Plugins & Connectors Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/plugins")
def list_workspace_plugins() -> dict[str, Any]:
    return {"plugins": workspace_store.list_plugins()}


@app.get("/api/plugins/hfss-bridge/script")
def download_hfss_bridge_script() -> Response:
    fname, code = workspace_store.generate_pyaedt_bridge_script()
    safe_fname = Path(str(fname)).name
    return Response(
        content=code.encode("utf-8"),
        media_type="text/x-python; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_fname}"'},
    )


@app.post("/api/plugins/custom-webhook/test")
def test_custom_webhook_plugin() -> dict[str, Any]:
    return workspace_store.validate_webhook_connector()


@app.put("/api/plugins/{plugin_id}")
@app.post("/api/plugins/{plugin_id}")
def update_workspace_plugin(plugin_id: str, req: PluginUpdateRequest) -> dict[str, Any]:
    try:
        return workspace_store.update_plugin(
            plugin_id,
            enabled=req.enabled,
            config=req.config,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
