"""Deep-Reasoning ('Think Like Neon') Gemini SDK Engine & Export Intent Classifier.

Reads ``GEMINI_API_KEY`` from ``<project_root>/.env`` using ``python-dotenv`` (with a
stdlib fallback) and uses the official ``google-genai`` Python SDK with Gemini
Thinking Mode enabled (high reasoning depth + thought summaries). When no API key is
configured, provides a clean, transparent offline analytical fallback grounded in the
canonical RF concept payload.
"""

from __future__ import annotations

import importlib
import os
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"

DEFAULT_GEMINI_MODEL = "gemini-2.5-pro"
FALLBACK_GEMINI_MODEL = "gemini-2.5-flash"

try:
    _model_router = importlib.import_module("01_explainer.model_router")
except Exception:
    import model_router as _model_router  # type: ignore[no-redef]

_PLACEHOLDER_KEYS = frozenset(
    {
        "",
        "your_gemini_api_key_here",
        "your-api-key-here",
        "changeme",
        "replace_me",
    }
)

RF_MENTOR_SYSTEM_INSTRUCTION = """You are an elite RF, antenna, microwave, and telecommunications engineering mentor ("Think Like Neon").

Teaching philosophy & technical rigor:
1. Physical Intuition First: Start with a crystal-clear electromagnetic mental model and concrete physical analogy before equations.
2. Rigorous Maxwell & RF Derivations: Present clean step-by-step equations in Markdown math (`$$...$$` for display, `$...$` for inline) with explicit SI and RF units (`GHz`, `MHz`, `kHz`, `dB`, `dBi`, `dBm`, `Ω`, `λ`, `rad/m`, `V/m`, `A/m`). Never use sloppy casing like `db`, `ghz`, or `ohms`.
3. Practical Simulation & Bench Insights: Give actionable Ansys HFSS setup advice (wave vs lumped ports, de-embedding, radiation boundaries, adaptive mesh convergence), iBwave indoor/DAS propagation guidance when relevant, and real-world VNA/hardware debugging tips (SOLT calibration, TDR gating, cable loss masking, skin effect).
4. Active-Recall Mastery:
   - For a new concept explanation, conclude with 3 to 5 crisp active-recall cue questions (with concise hidden or clearly labeled answers) that test conceptual understanding, quantitative RF calculation, and lab debugging.
   - For multi-turn follow-up questions in an active thread, answer the user's specific question directly, quantitatively, and thoroughly, referencing the active RF concept, its physical parameters, and prior conversation turns without repeating the entire introductory guide verbatim.
5. Formatting: Write clean, well-structured Markdown with scannable headings, concise bullet points, and comparison tables where helpful. Stay accurate, insightful, and practical.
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
    }
)


def _load_env_file() -> None:
    """Load key=value pairs from <project_root>/.env into os.environ."""
    if not ENV_PATH.is_file():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=ENV_PATH, override=True)
        return
    except Exception:
        pass

    # Stdlib fallback parser if python-dotenv is unavailable
    try:
        for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key:
                os.environ[key] = val
    except Exception:
        pass


def _resolve_api_key() -> str:
    """Return configured GEMINI_API_KEY or empty string if missing/placeholder."""
    _load_env_file()
    raw = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if raw.lower() in _PLACEHOLDER_KEYS:
        return ""
    return raw


def _resolve_model_name() -> str:
    _load_env_file()
    model = (os.environ.get("GEMINI_MODEL") or "").strip()
    return model or DEFAULT_GEMINI_MODEL


def _is_sdk_installed() -> bool:
    try:
        from google import genai  # noqa: F401

        return True
    except Exception:
        return False


def get_gemini_status(byok_keys: dict[str, Any] | None = None) -> dict[str, Any]:
    """Inspect current Gemini API configuration and multi-provider SDK readiness."""
    provider_status = _model_router.get_provider_status(byok_keys=byok_keys)
    return {
        "configured": provider_status["configured"],
        "has_api_key": provider_status["has_api_key"],
        "sdk_installed": provider_status["sdk_installed"],
        "model": provider_status["model"],
        "active_provider": provider_status["active_provider"],
        "providers": provider_status["providers"],
        "env_path": provider_status["env_path"],
        "example_path": provider_status["example_path"],
    }


def get_provider_status(byok_keys: dict[str, Any] | None = None) -> dict[str, Any]:
    """Forward multi-provider status inspection to model_router."""
    return _model_router.get_provider_status(byok_keys=byok_keys)


def route_chat(
    message: str,
    *,
    mode: str = "fast",
    concept: dict[str, Any] | None = None,
    history: list[dict[str, Any]] | None = None,
    is_followup: bool = False,
    byok_keys: dict[str, Any] | None = None,
    extra_context: str = "",
) -> dict[str, Any]:
    """Forward multi-provider chat routing to model_router."""
    return _model_router.route_chat(
        message,
        mode=mode,
        concept=concept,
        history=history,
        is_followup=is_followup,
        byok_keys=byok_keys,
        extra_context=extra_context,
    )


def detect_requested_exports(message: str) -> list[str]:
    """Detect explicit file-export requests (pdf, docx, video, gif, csv) via model_router."""
    return _model_router.detect_requested_exports(message)


def is_export_only_request(message: str, formats: list[str]) -> bool:
    """Return True when the message only asks to build/export file(s) via model_router."""
    return _model_router.is_export_only_request(message, formats)


def _build_concept_context_brief(concept: dict[str, Any] | None) -> str:
    """Create a compact grounded summary of the active RF concept for multi-turn prompts."""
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


def _offline_initial_thinking(concept: dict[str, Any] | None, query: str) -> str:
    """Build a concise analytical reasoning trace when running offline without GEMINI_API_KEY."""
    if not concept:
        return (
            f"1. Parsed RF query: {query!r}.\n"
            "2. Running in offline analytical synthesis mode (no GEMINI_API_KEY configured in .env).\n"
            "3. Structured physical intuition, equations, HFSS/VNA tips, and interactive Canvas parameters."
        )
    sb = concept.get("motion_storyboard", {})
    sliders = [
        f"{p['label']} ({p['symbol']})"
        for p in concept.get("physical_parameters", [])
        if p.get("interactive_slider")
    ]
    return (
        f"1. Classified topic '{concept.get('topic_title', query)}' into domain "
        f"`{concept.get('domain_category', 'rf_systems_general')}` using physics engine "
        f"`{sb.get('engine_type', 'generic_rf_wave')}`.\n"
        f"2. Verified {len(concept.get('equations', []))} electromagnetic equations and SI/RF units "
        f"(GHz, dB, dBi, Ω, λ) against schema constraints.\n"
        f"3. Bound live HTML5 Canvas controls ({', '.join(sliders) or 'interactive parameters'}) "
        f"and deferred heavy PDF/DOCX/GIF builds until explicitly requested.\n"
        f"4. Note: Add `GEMINI_API_KEY` to `.env` to enable live Gemini deep-thinking reasoning."
    )


def _offline_followup_response(message: str, concept: dict[str, Any] | None) -> tuple[str, str]:
    """Generate a helpful offline context-grounded RF follow-up reply from concept.json."""
    if not concept:
        thinking = (
            "1. Received follow-up question in offline mode (GEMINI_API_KEY not configured).\n"
            "2. No active concept payload loaded; prompting user to select or generate an RF topic."
        )
        answer = (
            "I am currently running in **offline synthesis mode** because `GEMINI_API_KEY` is not set in `.env`.\n\n"
            "Select a concept from **Recent** or enter a new RF topic to explore its derivations and interactive motion Canvas, "
            "or add your Gemini API key to `.env` for free-form deep-reasoning Q&A."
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
        f"1. Grounded follow-up in active concept '{title}' (offline analytical mode — GEMINI_API_KEY not set).",
    ]

    # Match HFSS / VNA / hardware / debug keywords
    if any(k in q_lower for k in ("hfss", "vna", "sim", "mesh", "port", "de-embed", "deembed", "lab", "hardware", "debug", "ibwave", "measure", "calibrat")):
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

    # Match equations / math / formula / derive / impedance / frequency / wavelength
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

    # Match cue cards / quiz / question / practice
    if any(k in q_lower for k in ("quiz", "test", "question", "practice", "recall", "exam", "interview")):
        steps.append("2. Detected active-recall intent — presenting practice cue questions.")
        qa_lines = "\n\n".join(
            f"**{c['id']} ({c['difficulty']}):** {c['question']}\n> **Answer:** {c['answer']}"
            for c in cues[:4]
        )
        matched_sections.append(f"### Active-Recall Practice Questions\n\n{qa_lines}")

    # Default comprehensive context-aware response if none of the specific buckets matched
    if not matched_sections:
        steps.append("2. Synthesizing physical takeaways, key parameters, and misconceptions for the active concept.")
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

    steps.append("3. Note: Configure `GEMINI_API_KEY` in `.env` for unconstrained Gemini Thinking Mode multi-turn reasoning.")

    answer_md = (
        "\n\n".join(matched_sections)
        + "\n\n---\n*Offline analytical reply from the active RF concept bundle. "
        "Add `GEMINI_API_KEY` to `rf_telecom_agent/.env` for live Gemini deep-thinking follow-ups.*"
    )
    return "\n".join(steps), answer_md


def generate_deep_response(
    message: str,
    concept: dict[str, Any] | None = None,
    history: list[dict[str, Any]] | None = None,
    is_followup: bool = False,
    *,
    mode: str = "deep_research",
    byok_keys: dict[str, Any] | None = None,
    extra_context: str = "",
) -> dict[str, Any]:
    """Generate a deep-reasoning RF response via model_router (Gemini Thinking + fallbacks)."""
    result = _model_router.route_chat(
        message,
        mode=mode,
        concept=concept,
        history=history,
        is_followup=is_followup,
        byok_keys=byok_keys,
        extra_context=extra_context,
    )
    if not is_followup and result.get("mode") == "offline_fallback":
        # Preserve legacy initial-concept behavior where concept markdown is rendered separately.
        result["answer_markdown"] = ""
    return result
