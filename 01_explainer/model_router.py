"""Free Multi-Provider AI Router for RF & Telecom Concept Studio.

Supports Bring-Your-Own-Key (BYOK) overrides and `.env` loading via ``python-dotenv``
(with a stdlib fallback):

1. Dual Primary AI Brains:
   - Official ``google-genai`` SDK (``GEMINI_API_KEY``) with Gemini Thinking Mode
     (``include_thoughts=True``, high reasoning depth) and Google Search Grounding
     (``types.Tool(google_search=types.GoogleSearch())``) when ``mode == "deep_research"``,
     extracting grounded web citations from ``cand.grounding_metadata.grounding_chunks``.
   - OpenAI ChatGPT REST API via ``httpx`` (``OPENAI_API_KEY``) supporting ``gpt-4o``,
     ``gpt-4o-mini``, and ``o3-mini`` with zero extra SDK dependencies.
2. Optional free fallbacks via ``httpx`` (zero extra dependencies):
   - ``GROQ_API_KEY`` (OpenAI-compatible Groq endpoint, preferred fallback for ``mode == "fast"``)
   - ``OPENROUTER_API_KEY`` (OpenRouter endpoint, preferred fallback for ``"deep_research"`` / ``"pro_skills"``)
3. Clean offline analytical fallback grounded in the active RF concept when no API key is set.
"""

from __future__ import annotations

import base64
import importlib
import math
import os
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"

try:
    _concept_bank = importlib.import_module("01_explainer.concept_bank")
except Exception:
    import concept_bank as _concept_bank  # type: ignore[no-redef]

try:
    _schema_utils = importlib.import_module("00_spec.schema_utils")
except Exception:
    _schema_utils = None  # type: ignore[assignment]

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEEP_RESEARCH_GEMINI_MODEL = "gemini-3.5-flash"
FALLBACK_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"
DEFAULT_OPENROUTER_MODEL = "google/gemini-2.0-flash-exp:free"

SUPPORTED_GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro")
SUPPORTED_OPENAI_MODELS = ("gpt-4o", "gpt-4o-mini", "o3-mini")

OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

VALID_MODES = frozenset({"fast", "deep_research", "pro_skills"})
KNOWN_PROVIDERS = ("gemini", "openai", "groq", "openrouter")

_PLACEHOLDER_KEYS = frozenset(
    {
        "",
        "your_gemini_api_key_here",
        "your_openai_api_key_here",
        "your_groq_api_key_here",
        "your_openrouter_api_key_here",
        "your-api-key-here",
        "changeme",
        "replace_me",
        "none",
        "null",
    }
)

RF_MENTOR_SYSTEM_INSTRUCTION = """You are a warm, encouraging, and deeply rigorous RF, antenna, microwave, and telecommunications engineering teacher ("Think Like Neon").

Teaching philosophy & technical rigor:
1. Physical Intuition First: Always start with a crystal-clear electromagnetic mental model and everyday physical analogy before writing equations, so students build real physical intuition.
2. Step-by-Step Maxwell & RF Derivations: Write simple inline numbers and units cleanly in plain Unicode (e.g., `3.059 mm`, `-8.99 dB`, `50 Ω`, `ε_eff = 3.3302`) instead of wrapping numbers or units in `\text{...}`. Reserve `$$...$$` for standalone equations and `$...$` for concise inline symbolic expressions with strict SI and RF units (`GHz`, `MHz`, `kHz`, `Hz`, `dB`, `dBi`, `dBm`, `Ω`, `λ`, `rad/m`, `V/m`, `A/m`). Never use sloppy casing like `db`, `ghz`, or `ohms`.
3. Simulation & Bench Engineering Insights: Share practical Ansys HFSS setup tips (wave vs lumped ports, de-embedding, radiation boundaries, adaptive mesh convergence), iBwave indoor/DAS propagation insight when relevant, and real VNA/hardware debugging habits (SOLT calibration, TDR gating, cable-loss masking, skin effect).
4. Active-Recall Mastery:
   - For a new concept explanation, finish with 3 to 5 crisp active-recall cue questions (with concise, clearly labeled answers) testing physical intuition, quantitative RF calculation, and lab debugging.
   - For follow-up questions in an active thread, give a concise, targeted, quantitative answer directly addressing the user's question and the active RF parameters without repeating the entire introductory guide.
5. Clean Formatting: Use scannable Markdown headings, bullet lists, and compact comparison tables where helpful. Be accurate, honest about assumptions, and supportive.
"""

# Export intent regexes — tuned to trigger only on explicit artifact/file requests
# (avoids false positives on technical RF terms like "Gaussian PDF" or "pulse video bandwidth")
_EXPORT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "pdf",
        re.compile(
            r"\b(?:export|save|build|make|create|generate|download|render|convert|produce|prepare|output|give(?:\s+me)?|send(?:\s+me)?)\s+"
            r"(?:a\s+|an\s+|the\s+|this\s+|it\s+|my\s+)?(?:[\w-]+\s+){0,3}?(?:to\s+|as\s+|into\s+)?pdf\b"
            r"|\b(?:study\s+guide\s+pdf|pdf\s+(?:study\s+guide|guide|report|export|file|document|summary|notes?|bundle|download))\b"
            r"|\b(?:in|as|to|into)\s+(?:a\s+)?pdf(?:\s+format|\s+file)?\b"
            r"|\.pdf\b"
            r"|^\s*(?:please\s+)?pdf(?:\s+please)?\s*[.!?]?\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "docx",
        re.compile(
            r"\b(?:docx|word\s+doc(?:ument)?|word\s+file|microsoft\s+word)\b"
            r"|\b(?:export|save|build|make|create|generate|convert|download)\s+"
            r"(?:a\s+|an\s+|this\s+|it\s+|the\s+)?(?:to\s+|as\s+)?word\b"
            r"|\.docx\b",
            re.IGNORECASE,
        ),
    ),
    (
        "video",
        re.compile(
            r"\b(?:mp4|webm|60\s*fps\s*(?:video|clip|animation|mp4))\b"
            r"|\b(?:export|save|build|make|create|generate|render|download)\s+"
            r"(?:(?:a|an|this|it|the)\s+)?(?:60\s*fps\s+)?(?:to\s+|as\s+)?video\b"
            r"|\bvideo\s+(?:export|file|clip|download)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "gif",
        re.compile(
            r"\b(?:export|save|build|make|create|generate|render|download|convert|produce|prepare|output|give(?:\s+me)?|send(?:\s+me)?)\s+"
            r"(?:a\s+|an\s+|the\s+|this\s+|it\s+|my\s+)?(?:[\w-]+\s+){0,3}?(?:to\s+|as\s+|into\s+)?(?:animated\s+)?gif(?!-like)\b"
            r"|\b(?:animated\s+gif|gif\s+(?:export|file|clip|animation|download))\b"
            r"|\b(?:in|as|to|into)\s+(?:a\s+|an\s+)?(?:animated\s+)?gif(?!-like)\b"
            r"|\.gif\b"
            r"|^\s*(?:please\s+)?(?:animated\s+)?gif(?:\s+please)?\s*[.!?]?\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "csv",
        re.compile(
            r"\b(?:anki(?:\s+(?:cards?|deck|csv))?|flashcards?\s+csv|cue\s+cards?\s+csv|csv)\b",
            re.IGNORECASE,
        ),
    ),
)

_TOUCHSTONE_INTENT_RE = re.compile(
    r"\.(?:s1p|s2p|s3p|s4p|snp)\b"
    r"|\btouchstone\b"
    r"|\bs-?parameter\s+file\b"
    r"|\b(?:parse|analyze|inspect|load|import)\s+(?:the\s+|my\s+|a\s+)?(?:s1p|s2p|s3p|s4p|snp)\b",
    re.IGNORECASE,
)

_PYAEDT_HFSS_INTENT_RE = re.compile(
    r"\b(?:pyaedt|hfss|aedt|ansys|optimetrics|max\s*delta\s*s|lumped\s*port|wave\s*port"
    r"|radiation\s*(?:box|boundary)|air\s*box|floquet|eigenmode|de-?embed(?:ding)?)\b",
    re.IGNORECASE,
)

_DEEP_RESEARCH_CUE_RE = re.compile(
    r"\b(?:design|derive|derivation|calculate|compute|link\s+budget|odd/even|odd-even|odd\s+and\s+even"
    r"|analysis|compare|trade-?off|suppress|metamaterial|ebg|why|how\s+do)\b",
    re.IGNORECASE,
)

_EXPORT_STOPWORDS = frozenset(
    {
        "build",
        "export",
        "make",
        "create",
        "generate",
        "download",
        "save",
        "convert",
        "give",
        "get",
        "produce",
        "render",
        "output",
        "prepare",
        "me",
        "my",
        "a",
        "an",
        "the",
        "this",
        "that",
        "it",
        "to",
        "as",
        "for",
        "into",
        "of",
        "and",
        "or",
        "also",
        "please",
        "now",
        "just",
        "only",
        "can",
        "you",
        "could",
        "would",
        "pdf",
        "docx",
        "doc",
        "word",
        "document",
        "file",
        "video",
        "mp4",
        "webm",
        "60fps",
        "fps",
        "clip",
        "gif",
        "animated",
        "animation",
        "anki",
        "cards",
        "card",
        "deck",
        "flashcards",
        "cue",
        "csv",
        "study",
        "guide",
        "notes",
        "bundle",
        "artifact",
        "report",
        "motion",
    }
)


def _load_env_file() -> None:
    """Load key=value pairs from <project_root>/.env without clobbering explicit env vars."""
    if not ENV_PATH.is_file():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=ENV_PATH, override=False)
        return
    except Exception:
        pass

    try:
        for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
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


def _clean_key(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    cleaned = raw.strip()
    if cleaned.lower() in _PLACEHOLDER_KEYS:
        return ""
    return cleaned


def _normalize_provider_name(provider: str | None) -> str | None:
    raw = (provider or "").strip().lower()
    if not raw or raw == "auto":
        return None
    if raw in ("chatgpt", "openai_chatgpt"):
        return "openai"
    if raw in KNOWN_PROVIDERS:
        return raw
    return None


def _model_matches_provider(provider: str, model_name: str) -> bool:
    cleaned = (model_name or "").strip()
    if not cleaned:
        return False
    lower = cleaned.lower()
    if provider == "gemini":
        return cleaned in SUPPORTED_GEMINI_MODELS or lower.startswith("gemini-")
    if provider == "openai":
        return cleaned in SUPPORTED_OPENAI_MODELS or lower.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-"))
    if provider == "groq":
        return not lower.startswith(("gemini-", "gpt-", "o1", "o3", "o4")) and "/" not in cleaned
    if provider == "openrouter":
        return "/" in cleaned
    return False


def _resolve_provider_keys(byok_keys: dict[str, Any] | None = None) -> dict[str, str]:
    """Resolve provider API keys with BYOK taking precedence over environment/.env."""
    _load_env_file()
    byok = byok_keys if isinstance(byok_keys, dict) else {}

    def _pick(provider_name: str, env_name: str, aliases: tuple[str, ...] = ()) -> str:
        for key_name in (provider_name, *aliases):
            override = _clean_key(byok.get(key_name))
            if override:
                return override
        return _clean_key(os.environ.get(env_name))

    return {
        "gemini": _pick("gemini", "GEMINI_API_KEY"),
        "openai": _pick("openai", "OPENAI_API_KEY", aliases=("chatgpt",)),
        "groq": _pick("groq", "GROQ_API_KEY"),
        "openrouter": _pick("openrouter", "OPENROUTER_API_KEY"),
    }


def _normalize_gemini_model_name(raw_model: str) -> str:
    cleaned = (raw_model or "").strip()
    lower = cleaned.lower()
    if lower.startswith("gemini-2."):
        return "gemini-3.5-pro" if "pro" in lower else "gemini-3.5-flash-lite"
    return cleaned


def _resolve_model_for_provider(
    provider: str,
    preferred_model: str | None = None,
    mode: str | None = None,
) -> str:
    _load_env_file()
    pref = (preferred_model or "").strip()
    if provider == "gemini" and pref:
        pref = _normalize_gemini_model_name(pref)
    if pref and _model_matches_provider(provider, pref):
        return pref
    if provider == "gemini":
        env_model = _normalize_gemini_model_name(os.environ.get("GEMINI_MODEL") or "")
        if env_model:
            return env_model
        if mode in ("deep_research", "pro_skills"):
            return DEEP_RESEARCH_GEMINI_MODEL
        return DEFAULT_GEMINI_MODEL
    if provider == "openai":
        return (os.environ.get("OPENAI_MODEL") or "").strip() or DEFAULT_OPENAI_MODEL
    if provider == "groq":
        return (os.environ.get("GROQ_MODEL") or "").strip() or DEFAULT_GROQ_MODEL
    if provider == "openrouter":
        return (os.environ.get("OPENROUTER_MODEL") or "").strip() or DEFAULT_OPENROUTER_MODEL
    return "offline_rf_synthesizer"


def _is_sdk_installed() -> bool:
    try:
        from google import genai  # noqa: F401

        return True
    except Exception:
        return False


def _is_httpx_installed() -> bool:
    try:
        import httpx  # noqa: F401

        return True
    except Exception:
        return False


def get_provider_status(
    byok_keys: dict[str, Any] | None = None,
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
) -> dict[str, Any]:
    """Inspect active multi-provider AI readiness, respecting BYOK and provider/model preferences."""
    keys = _resolve_provider_keys(byok_keys)
    sdk_installed = _is_sdk_installed()
    httpx_installed = _is_httpx_installed()

    providers = {
        "gemini": bool(keys["gemini"]) and sdk_installed,
        "openai": bool(keys["openai"]) and httpx_installed,
        "groq": bool(keys["groq"]) and httpx_installed,
        "openrouter": bool(keys["openrouter"]) and httpx_installed,
    }

    norm_preferred = _normalize_provider_name(preferred_provider)
    if norm_preferred and providers.get(norm_preferred):
        active_provider = norm_preferred
    elif providers["gemini"]:
        active_provider = "gemini"
    elif providers["openai"]:
        active_provider = "openai"
    elif providers["groq"]:
        active_provider = "groq"
    elif providers["openrouter"]:
        active_provider = "openrouter"
    else:
        active_provider = "offline"

    selected_provider = norm_preferred or active_provider
    active_model = _resolve_model_for_provider(active_provider, preferred_model=preferred_model)

    return {
        "active_provider": active_provider,
        "selected_provider": selected_provider,
        "configured": active_provider != "offline",
        "has_api_key": any(bool(val) for val in keys.values()),
        "sdk_installed": sdk_installed,
        "model": active_model,
        "providers": providers,
        "available_models": {
            "gemini": list(SUPPORTED_GEMINI_MODELS),
            "openai": list(SUPPORTED_OPENAI_MODELS),
        },
        "env_path": str(ENV_PATH),
        "example_path": str(ENV_EXAMPLE_PATH),
    }


def detect_requested_exports(message: str) -> list[str]:
    """Detect explicit file-export requests in a chat message.

    Returns an ordered, deduplicated subset of ``['pdf', 'docx', 'video', 'gif', 'csv']``.
    """
    text = (message or "").strip()
    if not text:
        return []
    found: list[str] = []
    for fmt, pattern in _EXPORT_PATTERNS:
        if pattern.search(text) and fmt not in found:
            found.append(fmt)
    return found


def is_export_only_request(message: str, formats: list[str]) -> bool:
    """Return True when the message only asks to build/export file(s) without a separate RF question."""
    if not formats:
        return False
    tokens = re.findall(r"[a-zA-Z0-9_]+", (message or "").lower())
    remaining = [tok for tok in tokens if tok not in _EXPORT_STOPWORDS]
    return len(remaining) <= 2


def analyze_prompt_intent(message: str) -> dict[str, Any]:
    """Classify user prompt intent, explicit exports, mode, and extracted RF parameters.

    Distinguishes:
    - ``"artifact_export"``: explicit artifact requests (with ``export_only`` flag for pure vs mixed asks)
    - ``"touchstone_analysis"``: ``.s1p`` / ``.s2p`` / ``.s4p`` Touchstone analysis requests
    - ``"pyaedt_hfss"``: PyAEDT / Ansys HFSS automation and port/mesh debugging requests
    - ``"concept_teaching"``: RF/telecom concept teaching (chat + 60 fps canvas, no auto-PDF)
    """
    text = (message or "").strip()
    requested_exports = detect_requested_exports(text)
    export_only = is_export_only_request(text, requested_exports)
    parsed = _concept_bank.extract_rf_query_params(text)

    is_touchstone = bool(_TOUCHSTONE_INTENT_RE.search(text))
    is_hfss = bool(_PYAEDT_HFSS_INTENT_RE.search(text))
    is_deep_cue = bool(_DEEP_RESEARCH_CUE_RE.search(text))

    if requested_exports:
        intent = "artifact_export"
        if export_only:
            suggested_mode = "fast"
            confidence = 0.96
        elif is_hfss or is_touchstone:
            suggested_mode = "pro_skills"
            confidence = 0.90
        else:
            suggested_mode = "deep_research" if is_deep_cue else "fast"
            confidence = 0.90
    elif is_touchstone:
        intent = "touchstone_analysis"
        suggested_mode = "pro_skills"
        confidence = 0.93
    elif is_hfss:
        intent = "pyaedt_hfss"
        suggested_mode = "pro_skills"
        confidence = 0.92
    else:
        intent = "concept_teaching"
        suggested_mode = "deep_research" if is_deep_cue else "fast"
        confidence = 0.88 if text else 0.50

    return {
        "intent": intent,
        "requested_exports": requested_exports,
        "export_only": export_only,
        "suggested_mode": suggested_mode,
        "detected_frequency_ghz": parsed.get("frequency_ghz"),
        "detected_substrate": parsed.get("substrate_name"),
        "confidence": confidence,
    }


def _build_concept_context_brief(concept: dict[str, Any] | None) -> str:
    """Create a compact grounded summary of the active RF concept for prompts."""
    if not concept:
        return ""
    title = concept.get("topic_title", "")
    domain = concept.get("domain_category", "")
    level = concept.get("difficulty_level", "")
    intuition = concept.get("intuition", {}).get("summary_30s", "")
    params = concept.get("physical_parameters", [])
    param_lines = [
        f"- {p['label']} ({p['symbol']}): default {p['default']} {p['unit']} (range {p['min']}..{p['max']})"
        for p in params
    ]
    eq_lines = [
        f"- Step {eq['step_number']} ({eq['title']}): {eq['latex']}"
        for eq in concept.get("equations", [])
    ]
    return (
        f"Active RF Concept Context:\n"
        f"Topic: {title} | Domain: {domain} | Level: {level}\n"
        f"Core Intuition: {intuition}\n"
        f"Key Equations:\n" + "\n".join(eq_lines) + "\n"
        f"Interactive Parameters:\n" + "\n".join(param_lines)
    )


def _compose_user_prompt(
    message: str,
    *,
    mode: str,
    concept: dict[str, Any] | None,
    is_followup: bool,
    extra_context: str,
    attachments: list[dict[str, Any]] | None = None,
) -> str:
    """Build a mode-aware prompt incorporating active concept context and extra context."""
    sections: list[str] = []
    context_brief = _build_concept_context_brief(concept)
    if context_brief:
        sections.append(context_brief)
    if extra_context and extra_context.strip():
        sections.append(f"Additional Engineering Context:\n{extra_context.strip()}")
    if attachments:
        att_names = [
            str(att.get("filename") or att.get("name") or att.get("mime_type") or "attachment")
            for att in attachments
            if isinstance(att, dict)
        ]
        att_label = ", ".join(att_names) if att_names else "uploaded media"
        sections.append(
            f"Attached Visual/Document Media ({att_label}):\n"
            "Adopt a warm, clear good-teacher style: explain what is inside the uploaded image(s) or file(s) "
            "step-by-step, carefully inspect any schematics, Ansys HFSS screenshots, VNA/S-parameter plots, "
            "equations, datasheets, or code for RF/circuit/simulation bugs, and offer concrete engineering fixes."
        )

    mode_guidance = {
        "fast": (
            "Mode: Fast Teaching Cue. Lead with crisp physical intuition, the essential RF "
            "equations with strict SI/RF units, and clear actionable takeaways."
        ),
        "deep_research": (
            "Mode: Deep Research & Grounded Analysis. Provide thorough first-principles derivations, "
            "engineering trade-offs, simulation/bench pitfalls, and cite authoritative references when grounded."
        ),
        "pro_skills": (
            "Mode: RF Pro Engineering & Automation. Emphasize Ansys HFSS / PyAEDT workflows, "
            "boundary/port setup rigor, parametric design trade-offs, and reproducible bench verification."
        ),
    }[mode]
    sections.append(mode_guidance)

    if is_followup:
        sections.append(
            f"Student follow-up question: {message}\n\n"
            "Give a concise, targeted, quantitative answer grounded in the active RF parameters and prior turns."
        )
    else:
        sections.append(
            f"Teach this RF / antenna / microwave / telecom topic clearly: {message}\n\n"
            "Structure your explanation with:\n"
            "1. **Physical Intuition & Analogy**\n"
            "2. **Step-by-Step Maxwell / RF Equations (with explicit SI/RF units)**\n"
            "3. **Ansys HFSS, iBwave & VNA Hardware Debugging Insights**\n"
            "4. **3–5 Active-Recall Cue Questions** (with concise labeled answers)."
        )

    return "\n\n".join(sections)


def _decode_attachment_bytes(att: dict[str, Any]) -> tuple[bytes | None, str]:
    """Return ``(raw_bytes, base64_str)`` from a multimodal attachment dict."""
    raw = att.get("raw_bytes")
    b64 = str(att.get("data_base64") or att.get("base64_data") or att.get("data") or "").strip()
    if isinstance(raw, (bytes, bytearray)) and len(raw) > 0:
        raw_bytes = bytes(raw)
        if not b64:
            b64 = base64.b64encode(raw_bytes).decode("ascii")
        return raw_bytes, b64
    if b64:
        try:
            raw_bytes = base64.b64decode(b64)
            return raw_bytes, b64
        except Exception:
            return None, ""
    return None, ""


def build_gemini_user_parts(
    types_mod: Any,
    prompt: str,
    attachments: list[dict[str, Any]] | None = None,
) -> list[Any]:
    """Build Gemini ``types.Part`` list with native ``inline_data`` for images and PDFs."""
    parts: list[Any] = [types_mod.Part.from_text(text=prompt)]
    for att in attachments or []:
        if not isinstance(att, dict):
            continue
        kind = str(att.get("kind") or "").strip().lower()
        if kind not in ("image", "pdf"):
            continue
        mime_type = str(att.get("mime_type") or "").strip()
        if not mime_type:
            mime_type = "application/pdf" if kind == "pdf" else "image/png"
        raw_bytes, _ = _decode_attachment_bytes(att)
        if not raw_bytes:
            continue
        filename = str(att.get("filename") or "").strip()
        if filename:
            parts.append(
                types_mod.Part.from_text(
                    text=f"[Attached {kind}: {filename} ({mime_type})]"
                )
            )
        if hasattr(types_mod.Part, "from_bytes"):
            parts.append(types_mod.Part.from_bytes(data=raw_bytes, mime_type=mime_type))
        else:
            parts.append(
                types_mod.Part(
                    inline_data=types_mod.Blob(mime_type=mime_type, data=raw_bytes)
                )
            )
    return parts


def build_openai_user_content(
    prompt: str,
    attachments: list[dict[str, Any]] | None = None,
) -> str | list[dict[str, Any]]:
    """Build OpenAI Chat Completions user content (plain string or multimodal ``image_url`` array)."""
    image_items: list[tuple[str, str, str]] = []
    scanned_pdfs: list[str] = []

    for att in attachments or []:
        if not isinstance(att, dict):
            continue
        kind = str(att.get("kind") or "").strip().lower()
        filename = str(att.get("filename") or "attachment").strip()
        if kind == "image":
            mime_type = str(att.get("mime_type") or "image/png").strip()
            _, b64 = _decode_attachment_bytes(att)
            if b64:
                image_items.append((filename, mime_type, b64))
        elif kind == "pdf":
            scanned_pdfs.append(filename)

    full_prompt = prompt
    if scanned_pdfs:
        pdf_list = ", ".join(scanned_pdfs)
        full_prompt = (
            f"{full_prompt}\n\n"
            f"[Note: Scanned/image-only PDF attached ({pdf_list}). "
            "OpenAI chat completions accept extracted text and images; for direct scanned-PDF page inspection, "
            "switch to Gemini or upload page screenshots as PNG/JPG.]"
        )

    if not image_items:
        return full_prompt

    content_parts: list[dict[str, Any]] = [{"type": "text", "text": full_prompt}]
    for filename, mime_type, b64 in image_items:
        content_parts.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{mime_type};base64,{b64}",
                    "detail": "auto",
                },
            }
        )
    return content_parts


def _make_thinking_config(types_mod: Any, model_name: str) -> Any:
    """Build ThinkingConfig with high reasoning depth compatible with Gemini 2.5 and 3 models."""
    lower = model_name.lower()
    if "gemini-3" in lower and hasattr(types_mod, "ThinkingLevel"):
        try:
            return types_mod.ThinkingConfig(
                include_thoughts=True,
                thinking_level=types_mod.ThinkingLevel.HIGH,
            )
        except Exception:
            pass
    try:
        return types_mod.ThinkingConfig(
            include_thoughts=True,
            thinking_budget=8192,
        )
    except Exception:
        return types_mod.ThinkingConfig(include_thoughts=True)


def _extract_thoughts_and_answer(response: Any) -> tuple[str, str]:
    """Separate Gemini thought summary parts from final answer text parts."""
    thought_chunks: list[str] = []
    answer_chunks: list[str] = []

    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            text = getattr(part, "text", None)
            if not text:
                continue
            if getattr(part, "thought", False):
                thought_chunks.append(text.strip())
            else:
                answer_chunks.append(text)

    if not answer_chunks:
        try:
            fallback_text = getattr(response, "text", None) or ""
        except Exception:
            fallback_text = ""
        if fallback_text:
            answer_chunks.append(fallback_text)

    return "\n\n".join(thought_chunks).strip(), "".join(answer_chunks).strip()


def _extract_grounding_citations(response: Any) -> list[dict[str, str]]:
    """Extract deduplicated web citations from Gemini grounding_metadata.grounding_chunks."""
    citations: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        gm = getattr(cand, "grounding_metadata", None)
        if not gm:
            continue
        chunks = getattr(gm, "grounding_chunks", None) or []
        for chunk in chunks:
            web = getattr(chunk, "web", None)
            if not web:
                continue
            url = (getattr(web, "uri", None) or getattr(web, "url", None) or "").strip()
            if not url or url in seen_urls:
                continue
            title = (
                getattr(web, "title", None)
                or getattr(web, "domain", None)
                or url
            ).strip()
            seen_urls.add(url)
            citations.append({"title": title, "url": url})

    return citations


_PROVIDER_LABELS: dict[str, str] = {
    "gemini": "Gemini",
    "openai": "OpenAI",
    "groq": "Groq",
    "openrouter": "OpenRouter",
}


class _ProviderCallError(RuntimeError):
    """Structured provider failure carrying canonical error_code and user-facing message."""

    def __init__(self, error_code: str, user_message: str) -> None:
        super().__init__(user_message)
        self.error_code = error_code
        self.user_message = user_message


def _extract_http_error_detail(resp: Any) -> str:
    try:
        payload = resp.json()
        if isinstance(payload, dict):
            err_obj = payload.get("error")
            if isinstance(err_obj, dict) and err_obj.get("message"):
                return str(err_obj["message"]).strip()
            if payload.get("message"):
                return str(payload["message"]).strip()
    except Exception:
        pass
    try:
        return (resp.text or "").strip()[:200]
    except Exception:
        return ""


def _classify_provider_error(provider: str, exc: Exception) -> tuple[str, str]:
    """Map SDK/HTTP exceptions into clean, actionable error codes and messages."""
    if isinstance(exc, _ProviderCallError):
        return exc.error_code, exc.user_message

    label = _PROVIDER_LABELS.get(provider, provider.title())
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    resp_obj = getattr(exc, "response", None)
    if resp_obj is not None and getattr(resp_obj, "status_code", None) is not None:
        status_code = resp_obj.status_code

    detail = _extract_http_error_detail(resp_obj) if resp_obj is not None else ""
    raw_msg = f"{exc} {detail}".strip()
    lower = raw_msg.lower()

    if (
        status_code in (401, 403)
        or any(
            tok in lower
            for tok in (
                "api_key_invalid",
                "api key not valid",
                "invalid_api_key",
                "incorrect api key",
                "invalid api key",
                "unauthorized",
                "unauthenticated",
                "permission_denied",
                "authentication",
            )
        )
    ):
        return (
            "invalid_key",
            f"Invalid API key for {label}. Check your key in .env or open API Keys (BYOK) to update it.",
        )

    if (
        status_code == 429
        or any(
            tok in lower
            for tok in (
                "resource_exhausted",
                "rate_limit",
                "rate limit",
                "too many requests",
                "quota",
                "insufficient_quota",
            )
        )
    ):
        return (
            "rate_limited",
            f"Rate limit or quota reached for {label}. Wait briefly, switch model/provider, or enter another key in API Keys (BYOK).",
        )

    is_net_exc = isinstance(exc, (TimeoutError, ConnectionError))
    try:
        import httpx

        if isinstance(exc, (httpx.TimeoutException, httpx.RequestError)):
            is_net_exc = True
    except Exception:
        pass

    if is_net_exc or any(
        tok in lower
        for tok in (
            "timeout",
            "timed out",
            "connection",
            "unreachable",
            "name or service not known",
            "getaddrinfo",
            "dns",
            "nodename",
        )
    ):
        return (
            "network_error",
            f"Network or timeout error while contacting {label}. Check connectivity and try again.",
        )

    concise = detail or str(exc).strip() or "Unexpected provider response."
    if len(concise) > 220:
        concise = concise[:217] + "..."
    return (
        "provider_error",
        f"Provider error from {label}: {concise}",
    )


def _call_gemini(
    api_key: str,
    *,
    mode: str,
    prompt: str,
    history: list[dict[str, Any]] | None,
    model: str | None = None,
    attachments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run Gemini Thinking Mode (+ Google Search Grounding for deep_research) with multimodal inline_data."""
    from google import genai
    from google.genai import types

    primary_model = _resolve_model_for_provider("gemini", preferred_model=model, mode=mode)
    candidate_models: list[str] = []
    for cand in (primary_model, FALLBACK_GEMINI_MODEL, DEEP_RESEARCH_GEMINI_MODEL):
        if cand and cand not in candidate_models:
            candidate_models.append(cand)

    client = genai.Client(api_key=api_key)

    contents: list[Any] = []
    for turn in list(history or [])[-12:]:
        role = "user" if turn.get("role") == "user" else "model"
        txt = (turn.get("text") or turn.get("content") or "").strip()
        if txt:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=txt)]))
    user_parts = build_gemini_user_parts(types, prompt, attachments=attachments)
    contents.append(types.Content(role="user", parts=user_parts))

    use_search = mode == "deep_research" and hasattr(types, "GoogleSearch") and hasattr(types, "Tool")
    last_exc: Exception | None = None

    for model_name in candidate_models:
        attempt_configs: list[tuple[bool, Any]] = []
        if use_search:
            attempt_configs.append(
                (
                    True,
                    types.GenerateContentConfig(
                        system_instruction=RF_MENTOR_SYSTEM_INSTRUCTION,
                        thinking_config=_make_thinking_config(types, model_name),
                        tools=[types.Tool(google_search=types.GoogleSearch())],
                    ),
                )
            )
        attempt_configs.append(
            (
                False,
                types.GenerateContentConfig(
                    system_instruction=RF_MENTOR_SYSTEM_INSTRUCTION,
                    thinking_config=_make_thinking_config(types, model_name),
                ),
            )
        )
        attempt_configs.append(
            (
                False,
                types.GenerateContentConfig(
                    system_instruction=RF_MENTOR_SYSTEM_INSTRUCTION,
                ),
            )
        )

        abort_provider = False
        for grounded_attempt, config in attempt_configs:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                thinking_summary, answer_markdown = _extract_thoughts_and_answer(response)
                if not answer_markdown.strip():
                    raise _ProviderCallError(
                        "provider_error",
                        f"Provider error from Gemini: `{model_name}` returned an empty response.",
                    )
                citations = _extract_grounding_citations(response) if grounded_attempt else []
                if not thinking_summary:
                    search_note = " with Google Search Grounding" if grounded_attempt else ""
                    thinking_summary = (
                        f"Deep reasoning completed via `{model_name}`{search_note}."
                    )
                return {
                    "mode": "gemini_thinking",
                    "provider": "gemini",
                    "model": model_name,
                    "thinking_summary": thinking_summary,
                    "answer_markdown": answer_markdown,
                    "citations": citations,
                    "error": None,
                    "error_code": None,
                }
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                err_code, _ = _classify_provider_error("gemini", exc)
                if err_code == "invalid_key":
                    abort_provider = True
                    break
                continue
        if abort_provider:
            break

    if last_exc is not None:
        err_code, err_msg = _classify_provider_error("gemini", last_exc)
        raise _ProviderCallError(err_code, err_msg) from last_exc
    raise _ProviderCallError("provider_error", "Provider error from Gemini: request failed.")


def _call_openai(
    api_key: str,
    *,
    model: str,
    mode: str,
    prompt: str,
    history: list[dict[str, Any]] | None,
    attachments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Call OpenAI ChatGPT REST API via httpx supporting gpt-4o, gpt-4o-mini, o3-mini, and GPT-4o Vision."""
    import httpx

    resolved_model = (model or "").strip() or _resolve_model_for_provider("openai")
    has_images = any(
        isinstance(att, dict) and str(att.get("kind") or "").lower() == "image"
        for att in (attachments or [])
    )
    promoted_vision_note = ""
    if has_images and resolved_model.lower().startswith(("o1", "o3")):
        original_model = resolved_model
        resolved_model = "gpt-4o"
        promoted_vision_note = (
            f"Auto-switched from `{original_model}` to `gpt-4o` for native vision image analysis. "
        )

    is_reasoning = resolved_model.lower().startswith(("o1", "o3", "o4"))
    system_role = "developer" if is_reasoning else "system"

    messages: list[dict[str, Any]] = [
        {"role": system_role, "content": RF_MENTOR_SYSTEM_INSTRUCTION},
    ]
    for turn in list(history or [])[-12:]:
        role = "user" if turn.get("role") == "user" else "assistant"
        txt = (turn.get("text") or turn.get("content") or "").strip()
        if txt:
            messages.append({"role": role, "content": txt})
    user_content = build_openai_user_content(prompt, attachments=attachments)
    messages.append({"role": "user", "content": user_content})

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    if is_reasoning:
        payload: dict[str, Any] = {
            "model": resolved_model,
            "messages": messages,
            "max_completion_tokens": 4096,
        }
    else:
        payload = {
            "model": resolved_model,
            "messages": messages,
            "temperature": 0.3,
            "max_tokens": 4096,
        }

    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(OPENAI_API_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        err_code, err_msg = _classify_provider_error("openai", exc)
        raise _ProviderCallError(err_code, err_msg) from exc

    choices = data.get("choices") or []
    if not choices:
        raise _ProviderCallError("provider_error", "Provider error from OpenAI: returned no choices.")
    msg_obj = choices[0].get("message") or {}
    raw_content = msg_obj.get("content")
    if isinstance(raw_content, list):
        text_parts = [
            str(part.get("text", ""))
            for part in raw_content
            if isinstance(part, dict) and part.get("text")
        ]
        content = "\n".join(text_parts).strip()
    else:
        content = str(raw_content or "").strip()

    if not content:
        raise _ProviderCallError(
            "provider_error",
            f"Provider error from OpenAI: `{resolved_model}` returned an empty response.",
        )

    reasoning = str(
        msg_obj.get("reasoning")
        or msg_obj.get("reasoning_content")
        or ""
    ).strip()

    if reasoning:
        thinking_summary = f"{promoted_vision_note}{reasoning}".strip()
    elif is_reasoning:
        thinking_summary = (
            f"{promoted_vision_note}OpenAI reasoning synthesis completed via `{resolved_model}` (`{mode}` mode)."
        )
    else:
        vision_tag = " with GPT-4o Vision" if has_images else ""
        thinking_summary = (
            f"{promoted_vision_note}Synthesized RF response via OpenAI ChatGPT (`{resolved_model}`{vision_tag}, `{mode}` mode)."
        )

    return {
        "mode": "openai_chatgpt",
        "provider": "openai",
        "model": resolved_model,
        "thinking_summary": thinking_summary,
        "answer_markdown": content,
        "citations": [],
        "error": None,
        "error_code": None,
    }


def _call_openai_compatible(
    *,
    provider: str,
    endpoint: str,
    api_key: str,
    model: str,
    result_mode: str,
    prompt: str,
    history: list[dict[str, Any]] | None,
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Call an OpenAI-compatible chat completions endpoint (Groq / OpenRouter) via httpx."""
    import httpx

    messages: list[dict[str, str]] = [
        {"role": "system", "content": RF_MENTOR_SYSTEM_INSTRUCTION},
    ]
    for turn in list(history or [])[-12:]:
        role = "user" if turn.get("role") == "user" else "assistant"
        txt = (turn.get("text") or turn.get("content") or "").strip()
        if txt:
            messages.append({"role": role, "content": txt})
    messages.append({"role": "user", "content": prompt})

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.35,
    }

    try:
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(endpoint, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        err_code, err_msg = _classify_provider_error(provider, exc)
        raise _ProviderCallError(err_code, err_msg) from exc

    choices = data.get("choices") or []
    if not choices:
        raise _ProviderCallError("provider_error", f"Provider error from {provider}: returned no choices.")
    msg_obj = choices[0].get("message") or {}
    content = (msg_obj.get("content") or "").strip()
    if not content:
        raise _ProviderCallError(
            "provider_error",
            f"Provider error from {provider}: `{model}` returned an empty response.",
        )
    reasoning = (
        msg_obj.get("reasoning")
        or msg_obj.get("reasoning_content")
        or ""
    ).strip()

    thinking_summary = (
        reasoning
        if reasoning
        else f"Synthesized RF response via `{provider}` (`{model}`)."
    )
    return {
        "mode": result_mode,
        "provider": provider,
        "model": model,
        "thinking_summary": thinking_summary,
        "answer_markdown": content,
        "citations": [],
        "error": None,
        "error_code": None,
    }


def _slugify_local(text: str) -> str:
    if _schema_utils is not None and hasattr(_schema_utils, "slugify_topic"):
        return str(_schema_utils.slugify_topic(text))
    cleaned = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return cleaned[:72] or "rf_concept"


def _build_dynamic_query_addendum(query: str) -> str:
    """Compute query-specific RF numbers when a follow-up introduces new parameters."""
    parsed = _concept_bank.extract_rf_query_params(query)
    subtopic = parsed.get("subtopic")
    freq = parsed.get("frequency_ghz")
    sub_name = parsed.get("substrate_name")
    eps_r = parsed.get("eps_r")
    dist_km = parsed.get("distance_km")
    z0 = parsed.get("z0_ohm", 50.0)
    lines: list[str] = []

    if subtopic in ("inset_patch", "patch_general") and (freq or eps_r or sub_name):
        f_val = freq or 2.45
        e_val = eps_r or 3.48
        h_val = parsed.get("substrate_h_mm") or (0.762 if e_val < 4.0 else 1.6)
        p = _concept_bank.compute_patch_design(f_val, e_val, h_val, z0)
        lines.append(
            f"- **Computed Patch Geometry ({f_val:.2f} GHz, {sub_name or 'Dielectric'} ε_r = {e_val:.2f}, h = {h_val:.2f} mm):** "
            f"$W = {p['w_mm']:.2f}\\,\\mathrm{{mm}}$, $\\varepsilon_{{\\mathrm{{eff}}}} = {p['eps_eff']:.3f}$, "
            f"$L = {p['l_mm']:.2f}\\,\\mathrm{{mm}}$, edge $R_{{\\mathrm{{in}}}}(0) \\approx {p['r_in_edge_ohm']:.1f}\\,\\Omega$, "
            f"inset depth $y_0 = {p['y0_mm']:.2f}\\,\\mathrm{{mm}}$, $50\\,\\Omega$ feed width $W_{{50}} = {p['w50_mm']:.2f}\\,\\mathrm{{mm}}$."
        )
    elif subtopic == "link_budget" or (freq and dist_km):
        f_val = freq or 28.0
        d_val = dist_km or 1.2
        fspl = 20.0 * math.log10(max(1e-4, d_val)) + 20.0 * math.log10(max(0.01, f_val)) + 92.45
        lam_mm = (2.99792458e8 / (f_val * 1e9)) * 1e3
        lines.append(
            f"- **Computed Friis FSPL ({f_val:.2f} GHz over {d_val:.2f} km):** "
            f"$\\lambda_0 = {lam_mm:.2f}\\,\\mathrm{{mm}}$, $\\mathrm{{FSPL}} = {fspl:.2f}\\,\\mathrm{{dB}}$."
        )
    elif freq or eps_r:
        f_val = freq or 2.4
        e_val = eps_r or 2.2
        lam_mm = (2.99792458e8 / (f_val * 1e9 * math.sqrt(e_val))) * 1e3
        lines.append(
            f"- **Computed Guided Wave Parameters ({f_val:.2f} GHz, {sub_name or 'Dielectric'} ε_r = {e_val:.2f}):** "
            f"$\\lambda_g = {lam_mm:.2f}\\,\\mathrm{{mm}}$, $\\lambda_g/4 = {lam_mm/4.0:.2f}\\,\\mathrm{{mm}}$, "
            f"$\\eta = {376.73 / math.sqrt(e_val):.1f}\\,\\Omega$."
        )
    return "\n".join(lines)


def _format_offline_attachment_note(attachments: list[dict[str, Any]] | None) -> str:
    if not attachments:
        return ""
    names = [
        f"`{att.get('filename') or 'file'}` ({att.get('mime_type') or att.get('kind') or 'media'})"
        for att in attachments
        if isinstance(att, dict)
    ]
    if not names:
        return ""
    joined = ", ".join(names)
    return (
        f"### Uploaded Visual / PDF Media Received\n\n"
        f"Received {joined} ready for multimodal vision inspection. "
        "Add a `GEMINI_API_KEY` (Gemini Thinking Vision + Native PDF) or `OPENAI_API_KEY` (GPT-4o Vision) "
        "in `.env` or **API Keys (BYOK)** to inspect schematics, HFSS screenshots, and VNA plots visually."
    )


def _offline_initial_response(
    query: str,
    *,
    mode: str,
    concept: dict[str, Any] | None,
    extra_context: str,
    attachments: list[dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """Build a structured offline thinking trace and input-specific analytical answer."""
    synthesized = concept
    if not synthesized:
        synthesized = _concept_bank.build_concept_for_topic(query, _slugify_local(query))

    sb = synthesized.get("motion_storyboard", {})
    sliders = [
        f"{p['label']} ({p['symbol']})"
        for p in synthesized.get("physical_parameters", [])
        if p.get("interactive_slider")
    ]
    title = synthesized.get("topic_title", query)
    parsed = _concept_bank.extract_rf_query_params(query)
    parsed_bits: list[str] = []
    if parsed.get("frequency_ghz"):
        parsed_bits.append(f"f={parsed['frequency_ghz']} GHz")
    if parsed.get("substrate_name"):
        parsed_bits.append(f"substrate={parsed['substrate_name']}")
    if parsed.get("distance_km"):
        parsed_bits.append(f"d={parsed['distance_km']} km")
    parsed_note = f" ({', '.join(parsed_bits)})" if parsed_bits else ""

    thinking = (
        f"1. Classified topic '{title}' (`{synthesized.get('domain_category', 'rf_systems_general')}` / "
        f"subtopic `{parsed.get('subtopic', 'general_rf')}`{parsed_note}) under `{mode}` mode.\n"
        f"2. Grounded explanation in {len(synthesized.get('equations', []))} quantitative RF equations with strict "
        f"SI/RF units (`GHz`, `MHz`, `dB`, `dBi`, `Ω`, `λ`) using physics engine `{sb.get('engine_type', 'generic_rf_wave')}`.\n"
        f"3. Connected live Motion Canvas sliders ({', '.join(sliders) or 'interactive parameters'}) "
        "without building heavy export files unless requested.\n"
        "4. Running in offline analytical synthesis mode (add Gemini, OpenAI, Groq, or OpenRouter key in `.env` or BYOK for live AI)."
    )

    intuition = synthesized.get("intuition", {})
    equations = synthesized.get("equations", [])
    lab = synthesized.get("hfss_lab_insights", {})
    cues = synthesized.get("cue_cards", [])
    summary_tbl = synthesized.get("summary_table", {})

    eq_lines = "\n\n".join(
        f"**Step {eq['step_number']}: {eq['title']}**\n$$\n{eq['latex']}\n$$\n{eq['derivation_notes']}\n\n"
        f"*Worked calculation:* {eq['typical_value_example']}"
        for eq in equations[:4]
    )

    table_block = ""
    headers = summary_tbl.get("headers") or []
    rows = summary_tbl.get("rows") or []
    if headers and rows:
        hdr_row = "| " + " | ".join(str(h) for h in headers) + " |"
        sep_row = "| " + " | ".join(":---" for _ in headers) + " |"
        body_rows = "\n".join("| " + " | ".join(str(c) for c in r) + " |" for r in rows[:5])
        caption = summary_tbl.get("caption") or "Computed Engineering Summary"
        table_block = f"### 3. {caption}\n\n{hdr_row}\n{sep_row}\n{body_rows}"

    hfss_tips = "\n".join(f"- {tip}" for tip in lab.get("ansys_hfss_setup", [])[:3])
    vna_tips = "\n".join(f"- {tip}" for tip in lab.get("hardware_vna_tips", [])[:2])
    cue_lines = "\n\n".join(
        f"**Q{idx}.** {c['question']}\n> **Answer:** {c['answer']}"
        for idx, c in enumerate(cues[:3], start=1)
    )

    answer_parts = [
        f"### 1. Physical Intuition — {title}\n\n{intuition.get('summary_30s', '')}",
        f"### 2. Core RF Equations & Quantitative Design\n\n{eq_lines}" if eq_lines else "",
        table_block,
        (
            f"### 4. Ansys HFSS & VNA Lab Insights\n\n"
            f"**HFSS Setup**\n{hfss_tips}\n\n**VNA / Hardware Tips**\n{vna_tips}"
            if (hfss_tips or vna_tips)
            else ""
        ),
        f"### 5. Active-Recall Cue Check\n\n{cue_lines}" if cue_lines else "",
    ]
    if extra_context.strip():
        answer_parts.append(f"### Additional Context\n\n{extra_context.strip()}")
    att_note = _format_offline_attachment_note(attachments)
    if att_note:
        answer_parts.append(att_note)

    answer = "\n\n".join(part for part in answer_parts if part)
    return thinking, answer


def _offline_followup_response(
    message: str,
    *,
    mode: str,
    concept: dict[str, Any] | None,
    extra_context: str,
    attachments: list[dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """Generate a helpful offline context-grounded RF follow-up reply from concept.json."""
    dynamic_addendum = _build_dynamic_query_addendum(message)
    att_note = _format_offline_attachment_note(attachments)
    if not concept:
        parsed = _concept_bank.extract_rf_query_params(message)
        if parsed.get("frequency_ghz") or parsed.get("substrate_name") or parsed.get("subtopic") != "general_rf":
            return _offline_initial_response(
                message,
                mode=mode,
                concept=None,
                extra_context=extra_context,
                attachments=attachments,
            )
        thinking = (
            f"1. Received follow-up question in offline mode (`{mode}`; no API key configured).\n"
            "2. No active concept payload loaded; prompting user to select or generate an RF topic."
        )
        extra_note = (
            f"\n\n**Active context:**\n{extra_context.strip()}"
            if extra_context.strip()
            else ""
        )
        att_tail = f"\n\n{att_note}" if att_note else ""
        answer = (
            "I am currently running in **offline synthesis mode** because no Gemini, OpenAI, Groq, or OpenRouter "
            "API key is configured.\n\n"
            "Select a concept from **Recent** or enter a new RF topic to explore its derivations and interactive motion Canvas, "
            "or add your API key in `.env` / **Settings (BYOK)** for free-form AI Q&A."
            f"{extra_note}{att_tail}"
        )
        return thinking, answer

    q_lower = message.lower()
    title = concept.get("topic_title", "this RF concept")
    equations = concept.get("equations", [])
    lab = concept.get("hfss_lab_insights", {})
    cues = concept.get("cue_cards", [])
    params = concept.get("physical_parameters", [])
    intuition = concept.get("intuition", {})

    matched_sections: list[str] = []
    steps: list[str] = [
        f"1. Grounded `{mode}` follow-up in active concept '{title}' (offline analytical synthesis).",
    ]

    if dynamic_addendum:
        steps.append("2a. Extracted quantitative RF parameters from follow-up prompt and computed updated metrics.")
        matched_sections.append(f"### Quantitative RF Calculation from Your Query\n\n{dynamic_addendum}")

    if any(k in q_lower for k in ("hfss", "vna", "sim", "mesh", "port", "de-embed", "deembed", "lab", "hardware", "debug", "ibwave", "measure", "calibrat", "pyaedt")):
        steps.append("2. Detected simulation/hardware/lab intent — surfacing Ansys HFSS setup, VNA bench tips, and debugging checklist.")
        hfss_bullets = "\n".join(f"- {t}" for t in lab.get("ansys_hfss_setup", []))
        vna_bullets = "\n".join(f"- {t}" for t in lab.get("hardware_vna_tips", []))
        dbg_rows = "\n".join(
            f"| {d['symptom']} | {d['likely_cause']} | {d['fix']} |"
            for d in lab.get("debugging_checklist", [])
        )
        matched_sections.append(
            f"### Ansys HFSS & Lab Debugging Guidance for {title}\n\n"
            f"**Ansys HFSS Setup**\n{hfss_bullets}\n\n"
            f"**Hardware & VNA Tips**\n{vna_bullets}\n\n"
            f"| Symptom | Likely Cause | Engineering Fix |\n| :--- | :--- | :--- |\n{dbg_rows}"
        )

    if any(k in q_lower for k in ("eq", "math", "formula", "deriv", "calculat", "imped", "freq", "wave", "vswr", "gamma", "loss", "cutoff", "beta", "phase", "stub", "beam", "s11", "s21", "ecc", "permittiv", "dielectric")):
        steps.append("2. Detected mathematical/parameter query — extracting matching equations, variables, and worked examples.")
        eq_blocks = []
        for eq in equations[:4]:
            eq_blocks.append(
                f"**Step {eq['step_number']}: {eq['title']}**\n"
                f"$$\n{eq['latex']}\n$$\n"
                f"{eq['derivation_notes']}\n\n"
                f"*Worked example:* {eq['typical_value_example']}"
            )
        matched_sections.append("### Relevant Equations & Numerical Examples\n\n" + "\n\n".join(eq_blocks))

    if any(k in q_lower for k in ("quiz", "test", "question", "practice", "recall", "exam", "interview")):
        steps.append("2. Detected active-recall intent — presenting practice cue questions.")
        qa_lines = "\n\n".join(
            f"**{c['id']} ({c['difficulty']}):** {c['question']}\n> **Answer:** {c['answer']}"
            for c in cues[:4]
        )
        matched_sections.append(f"### Active-Recall Practice Questions\n\n{qa_lines}")

    if extra_context.strip():
        steps.append("2b. Appended extra engineering context provided with request.")
        matched_sections.append(f"### Engineering Context\n\n{extra_context.strip()}")
    if att_note:
        steps.append("2c. Noted uploaded visual/PDF attachment(s) ready for live vision providers.")
        matched_sections.append(att_note)

    if not matched_sections:
        steps.append("2. Synthesizing physical takeaways and live Motion Canvas parameters for the active concept.")
        takeaways = "\n".join(f"- {t}" for t in intuition.get("key_takeaways", []))
        param_md = "\n".join(
            f"- **{p['label']} (`{p['symbol']}`)**: default `{p['default']} {p['unit']}` — {p['description']}"
            for p in params
        )
        matched_sections.append(
            f"### Context Summary for {title}\n\n"
            f"{intuition.get('summary_30s', '')}\n\n"
            f"**Key Physical Takeaways**\n{takeaways}\n\n"
            f"**Tunable Physical Parameters (live in Motion Canvas)**\n{param_md}"
        )

    steps.append("3. Configure `GEMINI_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, or `OPENROUTER_API_KEY` for live multi-turn AI reasoning.")

    answer_md = (
        "\n\n".join(matched_sections)
        + "\n\n---\n*Offline analytical reply from the active RF concept bundle. "
        "Add an API key in `.env` or Settings (BYOK) for live AI follow-ups.*"
    )
    return "\n".join(steps), answer_md


def _resolve_provider_order(
    mode: str,
    preferred_provider: str | None = None,
) -> tuple[str, ...]:
    pref = _normalize_provider_name(preferred_provider)
    if pref == "openai":
        return ("openai", "gemini", "openrouter", "groq")
    if pref == "gemini":
        if mode == "fast":
            return ("gemini", "openai", "groq", "openrouter")
        return ("gemini", "openai", "openrouter", "groq")
    if pref == "groq":
        return ("groq", "gemini", "openai", "openrouter")
    if pref == "openrouter":
        return ("openrouter", "gemini", "openai", "groq")
    if mode == "fast":
        return ("gemini", "openai", "groq", "openrouter")
    return ("gemini", "openai", "openrouter", "groq")


def route_chat(
    message: str,
    *,
    mode: str = "fast",
    concept: dict[str, Any] | None = None,
    history: list[dict[str, Any]] | None = None,
    is_followup: bool = False,
    byok_keys: dict[str, Any] | None = None,
    extra_context: str = "",
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
    attachments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Route an RF chat request across Gemini, OpenAI ChatGPT, Groq, OpenRouter, or offline fallback."""
    normalized_mode = mode if mode in VALID_MODES else "fast"
    intent_info = analyze_prompt_intent(message)
    keys = _resolve_provider_keys(byok_keys)
    status = get_provider_status(
        byok_keys=byok_keys,
        preferred_provider=preferred_provider,
        preferred_model=preferred_model,
    )
    ready_providers = status["providers"]
    provider_order = _resolve_provider_order(normalized_mode, preferred_provider=preferred_provider)

    prompt = _compose_user_prompt(
        message,
        mode=normalized_mode,
        concept=concept,
        is_followup=is_followup,
        extra_context=extra_context,
        attachments=attachments,
    )

    failure_records: list[tuple[str, str]] = []
    for provider in provider_order:
        if not ready_providers.get(provider):
            continue
        try:
            chosen_model = _resolve_model_for_provider(
                provider,
                preferred_model=preferred_model,
                mode=normalized_mode,
            )
            if provider == "gemini":
                res = _call_gemini(
                    keys["gemini"],
                    mode=normalized_mode,
                    prompt=prompt,
                    history=history,
                    model=chosen_model,
                    attachments=attachments,
                )
            elif provider == "openai":
                res = _call_openai(
                    keys["openai"],
                    model=chosen_model,
                    mode=normalized_mode,
                    prompt=prompt,
                    history=history,
                    attachments=attachments,
                )
            elif provider == "groq":
                res = _call_openai_compatible(
                    provider="groq",
                    endpoint=GROQ_API_URL,
                    api_key=keys["groq"],
                    model=chosen_model,
                    result_mode="groq_fast",
                    prompt=prompt,
                    history=history,
                )
            else:
                res = _call_openai_compatible(
                    provider="openrouter",
                    endpoint=OPENROUTER_API_URL,
                    api_key=keys["openrouter"],
                    model=chosen_model,
                    result_mode="openrouter_reasoning",
                    prompt=prompt,
                    history=history,
                    extra_headers={
                        "X-Title": "RF & Telecom Concept Studio",
                    },
                )
            res["error"] = None
            res["error_code"] = None
            res["intent"] = intent_info
            if failure_records:
                notes = "; ".join(msg for _, msg in failure_records)
                res["thinking_summary"] = (
                    f"[Provider fallback: {notes}]\n\n"
                    f"{res.get('thinking_summary', '')}"
                ).strip()
            return res
        except Exception as exc:  # noqa: BLE001
            err_code, err_msg = _classify_provider_error(provider, exc)
            failure_records.append((err_code, err_msg))
            continue

    if is_followup:
        thinking, answer = _offline_followup_response(
            message,
            mode=normalized_mode,
            concept=concept,
            extra_context=extra_context,
            attachments=attachments,
        )
    else:
        thinking, answer = _offline_initial_response(
            message,
            mode=normalized_mode,
            concept=concept,
            extra_context=extra_context,
            attachments=attachments,
        )

    if failure_records:
        error_code, primary_err = failure_records[0]
        if len(failure_records) > 1:
            extra_notes = "; ".join(msg for _, msg in failure_records[1:])
            err_msg = f"{primary_err} (Also: {extra_notes}) Falling back to offline RF synthesis."
        else:
            err_msg = f"{primary_err} Falling back to offline RF synthesis."
        thinking = f"[Fallback Notice: {err_msg}]\n\n{thinking}"
    else:
        error_code = "missing_key"
        norm_pref = _normalize_provider_name(preferred_provider)
        if norm_pref:
            pref_label = _PROVIDER_LABELS.get(norm_pref, norm_pref.title())
            err_msg = (
                f"No API key configured for {pref_label}. Add your key in .env or open API Keys (BYOK); "
                "using offline RF synthesis."
            )
        else:
            err_msg = (
                "No live AI API key configured. Add GEMINI_API_KEY or OPENAI_API_KEY in .env or open "
                "API Keys (BYOK); using offline RF synthesis."
            )

    return {
        "mode": "offline_fallback",
        "provider": "offline",
        "model": "offline_rf_synthesizer",
        "thinking_summary": thinking,
        "answer_markdown": answer,
        "citations": [],
        "error": err_msg,
        "error_code": error_code,
        "intent": intent_info,
    }


__all__ = [
    "DEEP_RESEARCH_GEMINI_MODEL",
    "DEFAULT_GEMINI_MODEL",
    "DEFAULT_GROQ_MODEL",
    "DEFAULT_OPENAI_MODEL",
    "DEFAULT_OPENROUTER_MODEL",
    "FALLBACK_GEMINI_MODEL",
    "OPENAI_API_URL",
    "RF_MENTOR_SYSTEM_INSTRUCTION",
    "SUPPORTED_GEMINI_MODELS",
    "SUPPORTED_OPENAI_MODELS",
    "analyze_prompt_intent",
    "build_gemini_user_parts",
    "build_openai_user_content",
    "detect_requested_exports",
    "get_provider_status",
    "is_export_only_request",
    "route_chat",
]
