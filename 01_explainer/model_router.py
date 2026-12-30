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

import os
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"

DEFAULT_GEMINI_MODEL = "gemini-2.5-pro"
FALLBACK_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"
DEFAULT_OPENROUTER_MODEL = "google/gemini-2.0-flash-exp:free"

SUPPORTED_GEMINI_MODELS = ("gemini-2.5-pro", "gemini-2.5-flash")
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
2. Step-by-Step Maxwell & RF Derivations: Present clean derivations in Markdown math (`$$...$$` for display, `$...$` for inline) with strict SI and RF units (`GHz`, `MHz`, `kHz`, `Hz`, `dB`, `dBi`, `dBm`, `Ω`, `λ`, `rad/m`, `V/m`, `A/m`). Never use sloppy casing like `db`, `ghz`, or `ohms`.
3. Simulation & Bench Engineering Insights: Share practical Ansys HFSS setup tips (wave vs lumped ports, de-embedding, radiation boundaries, adaptive mesh convergence), iBwave indoor/DAS propagation insight when relevant, and real VNA/hardware debugging habits (SOLT calibration, TDR gating, cable-loss masking, skin effect).
4. Active-Recall Mastery:
   - For a new concept explanation, finish with 3 to 5 crisp active-recall cue questions (with concise, clearly labeled answers) testing physical intuition, quantitative RF calculation, and lab debugging.
   - For follow-up questions in an active thread, give a concise, targeted, quantitative answer directly addressing the user's question and the active RF parameters without repeating the entire introductory guide.
5. Clean Formatting: Use scannable Markdown headings, bullet lists, and compact comparison tables where helpful. Be accurate, honest about assumptions, and supportive.
"""

# Export intent regexes — tuned to trigger only on explicit artifact/file requests
_EXPORT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "pdf",
        re.compile(r"\b(?:pdf|study\s+guide\s+pdf)\b", re.IGNORECASE),
    ),
    (
        "docx",
        re.compile(
            r"\b(?:docx|word\s+doc(?:ument)?|word\s+file|microsoft\s+word)\b"
            r"|\b(?:export|save|build|make|create|generate|convert)\s+"
            r"(?:a\s+|an\s+|this\s+|it\s+|the\s+)?(?:to\s+|as\s+)?word\b",
            re.IGNORECASE,
        ),
    ),
    (
        "video",
        re.compile(
            r"\b(?:mp4|webm|60\s*fps\s*(?:video|clip|animation))\b"
            r"|\b(?:export|save|build|make|create|generate|render|download)\s+"
            r"(?:a\s+|an\s+|this\s+|it\s+|the\s+|60\s*fps\s+)?(?:to\s+|as\s+)?video\b"
            r"|\bvideo\s+(?:export|file|clip|download)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "gif",
        re.compile(r"\b(?:gif|animated\s+gif)\b", re.IGNORECASE),
    ),
    (
        "csv",
        re.compile(
            r"\b(?:anki(?:\s+(?:cards?|deck|csv))?|flashcards?\s+csv|cue\s+cards?\s+csv|csv)\b",
            re.IGNORECASE,
        ),
    ),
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


def _resolve_model_for_provider(provider: str, preferred_model: str | None = None) -> str:
    _load_env_file()
    pref = (preferred_model or "").strip()
    if pref and _model_matches_provider(provider, pref):
        return pref
    if provider == "gemini":
        return (os.environ.get("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL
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
) -> str:
    """Build a mode-aware prompt incorporating active concept context and extra context."""
    sections: list[str] = []
    context_brief = _build_concept_context_brief(concept)
    if context_brief:
        sections.append(context_brief)
    if extra_context and extra_context.strip():
        sections.append(f"Additional Engineering Context:\n{extra_context.strip()}")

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
        fallback_text = getattr(response, "text", None) or ""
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


def _call_gemini(
    api_key: str,
    *,
    mode: str,
    prompt: str,
    history: list[dict[str, Any]] | None,
    model: str | None = None,
) -> dict[str, Any]:
    """Run Gemini Thinking Mode (+ Google Search Grounding for deep_research)."""
    from google import genai
    from google.genai import types

    primary_model = _resolve_model_for_provider("gemini", preferred_model=model)
    candidate_models = [primary_model]
    if FALLBACK_GEMINI_MODEL not in candidate_models:
        candidate_models.append(FALLBACK_GEMINI_MODEL)
    if DEFAULT_GEMINI_MODEL not in candidate_models:
        candidate_models.append(DEFAULT_GEMINI_MODEL)

    client = genai.Client(api_key=api_key)

    contents: list[Any] = []
    for turn in list(history or [])[-12:]:
        role = "user" if turn.get("role") == "user" else "model"
        txt = (turn.get("text") or "").strip()
        if txt:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=txt)]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=prompt)]))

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

        for grounded_attempt, config in attempt_configs:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                thinking_summary, answer_markdown = _extract_thoughts_and_answer(response)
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
                }
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                continue

    raise RuntimeError(f"Gemini request failed: {last_exc}")


def _call_openai(
    api_key: str,
    *,
    model: str,
    mode: str,
    prompt: str,
    history: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Call OpenAI ChatGPT REST API via httpx supporting gpt-4o, gpt-4o-mini, and o3-mini."""
    import httpx

    resolved_model = (model or "").strip() or _resolve_model_for_provider("openai")
    is_reasoning = resolved_model.lower().startswith(("o1", "o3"))
    system_role = "developer" if is_reasoning else "system"

    messages: list[dict[str, str]] = [
        {"role": system_role, "content": RF_MENTOR_SYSTEM_INSTRUCTION},
    ]
    for turn in list(history or [])[-12:]:
        role = "user" if turn.get("role") == "user" else "assistant"
        txt = (turn.get("text") or "").strip()
        if txt:
            messages.append({"role": role, "content": txt})
    messages.append({"role": "user", "content": prompt})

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

    with httpx.Client(timeout=60.0) as client:
        resp = client.post(OPENAI_API_URL, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("openai returned no choices.")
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

    reasoning = str(
        msg_obj.get("reasoning")
        or msg_obj.get("reasoning_content")
        or ""
    ).strip()

    if reasoning:
        thinking_summary = reasoning
    elif is_reasoning:
        thinking_summary = (
            f"OpenAI reasoning synthesis completed via `{resolved_model}` (`{mode}` mode)."
        )
    else:
        thinking_summary = (
            f"Synthesized RF response via OpenAI ChatGPT (`{resolved_model}`, `{mode}` mode)."
        )

    return {
        "mode": "openai_chatgpt",
        "provider": "openai",
        "model": resolved_model,
        "thinking_summary": thinking_summary,
        "answer_markdown": content,
        "citations": [],
        "error": None,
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
        txt = (turn.get("text") or "").strip()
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

    with httpx.Client(timeout=45.0) as client:
        resp = client.post(endpoint, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"{provider} returned no choices.")
    msg_obj = choices[0].get("message") or {}
    content = (msg_obj.get("content") or "").strip()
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
    }


def _offline_initial_response(
    query: str,
    *,
    mode: str,
    concept: dict[str, Any] | None,
    extra_context: str,
) -> tuple[str, str]:
    """Build a structured offline thinking trace and teacher-style answer without API keys."""
    if not concept:
        thinking = (
            f"1. Parsed RF query in `{mode}` mode: {query!r}.\n"
            "2. No live LLM provider key configured (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, or `OPENROUTER_API_KEY`); "
            "running in offline analytical synthesis mode.\n"
            + (
                "3. Incorporated supplied engineering context for targeted guidance."
                if extra_context.strip()
                else "3. Ready to load an offline RF preset or accept BYOK credentials."
            )
        )
        extra_block = (
            f"\n\n### Provided Engineering Context\n\n{extra_context.strip()}"
            if extra_context.strip()
            else ""
        )
        answer = (
            f"### Offline RF Mentor (`{mode}`)\n\n"
            f"You asked about **{query}**. Think of every RF structure as guiding coupled electric ($\\mathbf{{E}}$) "
            "and magnetic ($\\mathbf{{H}}$) fields along a boundary whose impedance and wavelength set how much energy "
            "radiates, propagates, or reflects.\n\n"
            "- **Check the basics first**: relate physical dimensions $L$ to operating wavelength "
            "$\\lambda = c / (f \\sqrt{{\\varepsilon_r}})$ in `GHz`/`MHz` and impedance $Z_0 = 50\\,\\Omega$.\n"
            "- **Simulation & Lab check**: verify port de-embedding and radiation boundary spacing ($\\ge \\lambda/4$) "
            "in Ansys HFSS, and perform full 2-port SOLT calibration on the VNA before interpreting $|S_{{11}}|$ in `dB`."
            f"{extra_block}\n\n"
            "---\n*Offline analytical reply. Add `GEMINI_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, or `OPENROUTER_API_KEY` in `.env` "
            "or Settings (BYOK) for live AI deep reasoning.*"
        )
        return thinking, answer

    sb = concept.get("motion_storyboard", {})
    sliders = [
        f"{p['label']} ({p['symbol']})"
        for p in concept.get("physical_parameters", [])
        if p.get("interactive_slider")
    ]
    title = concept.get("topic_title", query)
    thinking = (
        f"1. Classified topic '{title}' (`{concept.get('domain_category', 'rf_systems_general')}`) "
        f"under `{mode}` mode using physics engine `{sb.get('engine_type', 'generic_rf_wave')}`.\n"
        f"2. Grounded explanation in {len(concept.get('equations', []))} canonical RF equations with strict "
        f"SI/RF units (`GHz`, `MHz`, `dB`, `dBi`, `Ω`, `λ`).\n"
        f"3. Connected live Motion Canvas sliders ({', '.join(sliders) or 'interactive parameters'}) "
        "without building heavy export files unless requested.\n"
        "4. Running in offline fallback mode (add a Gemini, OpenAI, Groq, or OpenRouter key in `.env` or BYOK for live AI)."
    )

    intuition = concept.get("intuition", {})
    equations = concept.get("equations", [])
    lab = concept.get("hfss_lab_insights", {})
    cues = concept.get("cue_cards", [])

    eq_lines = "\n\n".join(
        f"**Step {eq['step_number']}: {eq['title']}**\n$$\n{eq['latex']}\n$$\n{eq['derivation_notes']}"
        for eq in equations[:3]
    )
    hfss_tips = "\n".join(f"- {tip}" for tip in lab.get("ansys_hfss_setup", [])[:3])
    vna_tips = "\n".join(f"- {tip}" for tip in lab.get("hardware_vna_tips", [])[:2])
    cue_lines = "\n\n".join(
        f"**Q{idx}.** {c['question']}\n> **Answer:** {c['answer']}"
        for idx, c in enumerate(cues[:3], start=1)
    )

    answer_parts = [
        f"### 1. Physical Intuition — {title}\n\n{intuition.get('summary_30s', '')}",
        f"### 2. Core RF Equations\n\n{eq_lines}" if eq_lines else "",
        (
            f"### 3. Ansys HFSS & VNA Lab Insights\n\n"
            f"**HFSS Setup**\n{hfss_tips}\n\n**VNA / Hardware Tips**\n{vna_tips}"
            if (hfss_tips or vna_tips)
            else ""
        ),
        f"### 4. Active-Recall Cue Check\n\n{cue_lines}" if cue_lines else "",
    ]
    if extra_context.strip():
        answer_parts.append(f"### Additional Context\n\n{extra_context.strip()}")

    answer = "\n\n".join(part for part in answer_parts if part)
    return thinking, answer


def _offline_followup_response(
    message: str,
    *,
    mode: str,
    concept: dict[str, Any] | None,
    extra_context: str,
) -> tuple[str, str]:
    """Generate a helpful offline context-grounded RF follow-up reply from concept.json."""
    if not concept:
        thinking = (
            f"1. Received follow-up question in offline mode (`{mode}`; no API key configured).\n"
            "2. No active concept payload loaded; prompting user to select or generate an RF topic."
        )
        extra_note = (
            f"\n\n**Active context:**\n{extra_context.strip()}"
            if extra_context.strip()
            else ""
        )
        answer = (
            "I am currently running in **offline synthesis mode** because no Gemini, Groq, or OpenRouter "
            "API key is configured.\n\n"
            "Select a concept from **Recent** or enter a new RF topic to explore its derivations and interactive motion Canvas, "
            "or add your API key in `.env` / **Settings (BYOK)** for free-form AI Q&A."
            f"{extra_note}"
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
) -> dict[str, Any]:
    """Route an RF chat request across Gemini, OpenAI ChatGPT, Groq, OpenRouter, or offline fallback."""
    normalized_mode = mode if mode in VALID_MODES else "fast"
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
    )

    failures: list[str] = []
    for provider in provider_order:
        if not ready_providers.get(provider):
            continue
        try:
            chosen_model = _resolve_model_for_provider(provider, preferred_model=preferred_model)
            if provider == "gemini":
                res = _call_gemini(
                    keys["gemini"],
                    mode=normalized_mode,
                    prompt=prompt,
                    history=history,
                    model=chosen_model,
                )
            elif provider == "openai":
                res = _call_openai(
                    keys["openai"],
                    model=chosen_model,
                    mode=normalized_mode,
                    prompt=prompt,
                    history=history,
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
            if failures:
                res["thinking_summary"] = (
                    f"[Provider fallback: {'; '.join(failures)}]\n\n"
                    f"{res.get('thinking_summary', '')}"
                ).strip()
            return res
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{provider} failed ({exc})")
            continue

    if is_followup:
        thinking, answer = _offline_followup_response(
            message,
            mode=normalized_mode,
            concept=concept,
            extra_context=extra_context,
        )
    else:
        thinking, answer = _offline_initial_response(
            message,
            mode=normalized_mode,
            concept=concept,
            extra_context=extra_context,
        )

    err_msg: str | None = None
    if failures:
        err_msg = f"Configured AI provider(s) failed ({'; '.join(failures)}); fell back to offline RF synthesis."
        thinking = f"[Fallback Notice: {err_msg}]\n\n{thinking}"

    return {
        "mode": "offline_fallback",
        "provider": "offline",
        "model": "offline_rf_synthesizer",
        "thinking_summary": thinking,
        "answer_markdown": answer,
        "citations": [],
        "error": err_msg,
    }


__all__ = [
    "DEFAULT_GEMINI_MODEL",
    "DEFAULT_GROQ_MODEL",
    "DEFAULT_OPENAI_MODEL",
    "DEFAULT_OPENROUTER_MODEL",
    "FALLBACK_GEMINI_MODEL",
    "OPENAI_API_URL",
    "RF_MENTOR_SYSTEM_INSTRUCTION",
    "SUPPORTED_GEMINI_MODELS",
    "SUPPORTED_OPENAI_MODELS",
    "detect_requested_exports",
    "get_provider_status",
    "is_export_only_request",
    "route_chat",
]
