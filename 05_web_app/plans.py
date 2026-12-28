"""Simplified 2-plan subscription catalog (Free vs. Pro), DEV_MODE switching, and feature gating.

Plans:
- ``free`` (₹0 / forever): Fast Chat + limited daily Deep Research, 60 fps interactive HTML5
  Canvas animations (always free), built-in RF presets, and BYOK API keys.
- ``pro`` (₹299 / 3 months — or ₹49 / 3 months for Verified Students): Unlimited Deep Research
  with grounded web citations, Touchstone .s1p/.s2p Analyzer & Live Smith Chart L-Match,
  Ansys HFSS & PyAEDT Automation Skill + .py downloads, Deep RF Research & Substrate Trade-Off
  Skill, and unlimited on-demand PDF, DOCX, 60 fps Video, and Anki CSV exports.
"""

from __future__ import annotations

import os
import threading
from typing import Any

VALID_TIERS: tuple[str, ...] = ("free", "pro")

PRO_STANDARD_PRICE_INR = 299
PRO_STUDENT_PRICE_INR = 49
PRO_DURATION_DAYS = 90

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})

_DEV_LOCK = threading.Lock()
_DEV_ACTIVE_TIER: str = "pro"


def is_dev_mode() -> bool:
    """Return True when DEV_MODE is enabled (defaults to True locally if unset)."""
    raw = os.getenv("DEV_MODE")
    if raw is None or not raw.strip():
        return True
    cleaned = raw.strip().lower()
    if cleaned in _FALSE_VALUES:
        return False
    return cleaned in _TRUE_VALUES


def get_free_daily_limit() -> int:
    """Read FREE_DAILY_LIMIT from env (default 5)."""
    raw = os.getenv("FREE_DAILY_LIMIT", "5").strip()
    try:
        val = int(raw)
    except ValueError:
        val = 5
    return max(1, val)


def get_tiers_catalog() -> dict[str, dict[str, Any]]:
    """Return the simplified 2-plan INR catalog: Free (₹0) and Pro (₹299 / ₹49 Student)."""
    free_limit = get_free_daily_limit()
    return {
        "free": {
            "id": "free",
            "name": "Free",
            "price_inr": 0,
            "billing_period": "forever",
            "daily_deep_limit": free_limit,
            "highlights": [
                f"Fast Chat & up to {free_limit} Deep Research queries/day",
                "60 fps interactive HTML5 Canvas animations (always free!)",
                "Built-in RF & Telecom concept presets",
                "BYOK (Bring Your Own Gemini / Groq / OpenRouter Key)",
            ],
            "features": {
                "fast_chat": True,
                "deep_research_limited": True,
                "deep_research_unlimited": False,
                "motion_60fps": True,
                "byok": True,
                "touchstone_analyzer": False,
                "exports": False,
                "cloud_storage": False,
                "pro_skills": False,
            },
        },
        "pro": {
            "id": "pro",
            "name": "Pro Plan",
            "price_inr": PRO_STANDARD_PRICE_INR,
            "student_price_inr": PRO_STUDENT_PRICE_INR,
            "billing_period": "3 months",
            "duration_days": PRO_DURATION_DAYS,
            "daily_deep_limit": None,
            "highlights": [
                "Unlimited Deep Research with grounded web citations",
                "Touchstone .s1p / .s2p Analyzer & Live Smith Chart L-Match",
                "Ansys HFSS & PyAEDT Automation Skill + downloadable .py scripts",
                "Deep RF Research & Substrate Trade-Off Skill",
                "Unlimited on-demand PDF, DOCX, 60 fps Video, and Anki CSV exports",
            ],
            "features": {
                "fast_chat": True,
                "deep_research_limited": True,
                "deep_research_unlimited": True,
                "motion_60fps": True,
                "byok": True,
                "touchstone_analyzer": True,
                "exports": True,
                "cloud_storage": True,
                "pro_skills": True,
            },
        },
    }


def normalize_tier(tier_id: str | None) -> str | None:
    if not tier_id:
        return None
    cleaned = tier_id.strip().lower()
    if cleaned in VALID_TIERS:
        return cleaned
    return None


def get_dev_tier() -> str:
    with _DEV_LOCK:
        return _DEV_ACTIVE_TIER


def set_dev_tier(tier_id: str) -> str:
    normalized = normalize_tier(tier_id)
    if normalized is None:
        raise ValueError(f"Invalid tier {tier_id!r}. Expected one of: {', '.join(VALID_TIERS)}.")
    with _DEV_LOCK:
        global _DEV_ACTIVE_TIER
        _DEV_ACTIVE_TIER = normalized
        return _DEV_ACTIVE_TIER


def resolve_request_tier(
    header_tier: str | None = None,
    pro_code_valid: bool = False,
) -> str:
    """Resolve the active tier ('free' or 'pro') for a request.

    Priority:
      1. A valid, non-expired 90-day Pro Access Code always unlocks 'pro'.
      2. When DEV_MODE=true, honors X-Studio-Tier header ('free'|'pro') or in-memory dev tier.
      3. Otherwise defaults to 'free'.
    """
    if pro_code_valid:
        return "pro"
    if is_dev_mode():
        override = normalize_tier(header_tier)
        if override is not None:
            return override
        return get_dev_tier()
    return "free"


def has_feature(tier_id: str, feature_key: str) -> bool:
    catalog = get_tiers_catalog()
    tier = catalog.get(tier_id, catalog["free"])
    return bool(tier.get("features", {}).get(feature_key, False))


def required_tier_for_feature(feature_key: str) -> str:
    catalog = get_tiers_catalog()
    for tid in VALID_TIERS:
        if catalog[tid]["features"].get(feature_key):
            return tid
    return "pro"


def build_upgrade_payload(
    tier_id: str,
    feature_key: str,
    custom_message: str | None = None,
) -> dict[str, Any]:
    req_tier = required_tier_for_feature(feature_key)
    catalog = get_tiers_catalog()
    req_info = catalog[req_tier]
    detail = custom_message or (
        "This feature requires the Pro Plan "
        f"(₹{PRO_STANDARD_PRICE_INR} / 3 months — or ₹{PRO_STUDENT_PRICE_INR} / 3 months "
        "for Verified Students)."
    )
    return {
        "detail": detail,
        "upgrade_required": True,
        "feature": feature_key,
        "current_tier": tier_id,
        "required_tier": req_tier,
        "required_tier_name": req_info["name"],
        "price_inr": PRO_STANDARD_PRICE_INR,
        "student_price_inr": PRO_STUDENT_PRICE_INR,
        "billing_period": req_info["billing_period"],
    }
