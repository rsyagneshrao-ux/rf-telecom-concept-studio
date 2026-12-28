"""Subscription tier catalog, DEV_MODE switching, feature gating, and Razorpay/UPI helpers."""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
import uuid
from typing import Any

VALID_TIERS: tuple[str, ...] = ("free", "student_plus", "rf_pro")

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})

_DEV_LOCK = threading.Lock()
_DEV_ACTIVE_TIER: str = "rf_pro"


def is_dev_mode() -> bool:
    """Return True when DEV_MODE is enabled (defaults to True locally if unset)."""
    raw = os.getenv("DEV_MODE")
    if raw is None or not raw.strip():
        return True
    cleaned = raw.strip().lower()
    if cleaned in _FALSE_VALUES:
        return False
    return cleaned in _TRUE_VALUES


def get_student_plus_price_inr() -> int:
    """Read STUDENT_PLUS_PRICE_INR from env, clamped safely to [30, 50] INR."""
    raw = os.getenv("STUDENT_PLUS_PRICE_INR", "49").strip()
    try:
        val = int(float(raw))
    except ValueError:
        val = 49
    return max(30, min(50, val))


def get_free_daily_limit() -> int:
    """Read FREE_DAILY_LIMIT from env (default 5)."""
    raw = os.getenv("FREE_DAILY_LIMIT", "5").strip()
    try:
        val = int(raw)
    except ValueError:
        val = 5
    return max(1, val)


def get_tiers_catalog() -> dict[str, dict[str, Any]]:
    """Return the quarterly INR tier catalog matching 00_spec/studio_contract.json."""
    student_price = get_student_plus_price_inr()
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
                "Interactive 60 fps HTML5 Canvas physics animations",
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
        "student_plus": {
            "id": "student_plus",
            "name": "Student Plus",
            "price_inr": student_price,
            "price_inr_range": [30, 50],
            "billing_period": "3 months",
            "daily_deep_limit": None,
            "highlights": [
                "Unlimited Deep Research + live grounded web citations",
                "Touchstone (.s1p / .s2p) Analyzer & Interactive Smith Chart L-Match",
                "Unlimited on-demand PDF, DOCX, 60 fps Video & Anki CSV exports",
                "Supabase cloud study history & bundle sync",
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
                "pro_skills": False,
            },
        },
        "rf_pro": {
            "id": "rf_pro",
            "name": "RF Pro & Automation",
            "price_inr": 100,
            "billing_period": "3 months",
            "daily_deep_limit": None,
            "highlights": [
                "Everything in Student Plus",
                "Ansys HFSS & PyAEDT Automation Skill + downloadable .py scripts",
                "Deep RF Research & Substrate Trade-Off Skill",
                "Priority access to future RF & Telecom skill packs",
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


def resolve_request_tier(header_tier: str | None = None) -> str:
    """Resolve the active tier for a request.

    When DEV_MODE=true:
      1. Honors valid X-Studio-Tier request header if provided.
      2. Otherwise returns the in-memory dev tier (defaulting to 'rf_pro').
    When DEV_MODE=false:
      Always returns 'free' unless an authenticated billing session layer overrides it.
    """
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
    return "rf_pro"


def build_upgrade_payload(tier_id: str, feature_key: str, custom_message: str | None = None) -> dict[str, Any]:
    req_tier = required_tier_for_feature(feature_key)
    catalog = get_tiers_catalog()
    req_info = catalog[req_tier]
    detail = custom_message or (
        f"This feature requires the {req_info['name']} plan "
        f"(₹{req_info['price_inr']} / {req_info['billing_period']})."
    )
    return {
        "detail": detail,
        "upgrade_required": True,
        "feature": feature_key,
        "current_tier": tier_id,
        "required_tier": req_tier,
        "required_tier_name": req_info["name"],
        "price_inr": req_info["price_inr"],
        "billing_period": req_info["billing_period"],
    }


def create_razorpay_checkout(
    tier_id: str,
    customer_email: str | None = None,
    upi_id: str | None = None,
) -> dict[str, Any]:
    """Create a clean Razorpay / UPI checkout payload placeholder for quarterly INR billing."""
    normalized = normalize_tier(tier_id)
    if normalized not in ("student_plus", "rf_pro"):
        raise ValueError("Checkout is only available for paid tiers: 'student_plus' or 'rf_pro'.")

    catalog = get_tiers_catalog()
    tier = catalog[normalized]
    amount_inr = int(tier["price_inr"])
    amount_paise = amount_inr * 100
    razorpay_key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    configured = bool(razorpay_key_id and not razorpay_key_id.startswith("your_"))

    order_id = f"order_rf_{uuid.uuid4().hex[:14]}"
    upi_vpa = (upi_id or "rfstudio@upi").strip()
    note = f"RF Studio {tier['name']} (3 months)"
    upi_uri = (
        f"upi://pay?pa={upi_vpa}&pn=RF%20Telecom%20Studio"
        f"&am={amount_inr}&cu=INR&tn={note.replace(' ', '%20')}"
    )

    return {
        "status": "checkout_ready" if configured else "placeholder_sandbox",
        "configured": configured,
        "provider": "razorpay_upi",
        "order_id": order_id,
        "razorpay_key_id": razorpay_key_id if configured else "rzp_test_placeholder",
        "tier_id": normalized,
        "tier_name": tier["name"],
        "amount_inr": amount_inr,
        "amount_paise": amount_paise,
        "currency": "INR",
        "billing_period": tier["billing_period"],
        "customer_email": customer_email or "",
        "upi_intent_uri": upi_uri,
        "message": (
            "Razorpay order initialized for UPI / Card / NetBanking checkout."
            if configured
            else "Razorpay placeholder ready. Set RAZORPAY_KEY_ID and RAZORPAY_WEBHOOK_SECRET in .env to enable live UPI payments."
        ),
    }


def verify_razorpay_webhook(body_bytes: bytes, signature_header: str | None) -> dict[str, Any]:
    """Verify Razorpay webhook HMAC-SHA256 signature (with clean placeholder behavior)."""
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    if not secret or secret.startswith("your_"):
        return {
            "verified": False,
            "configured": False,
            "status": "placeholder_ignored",
            "message": "RAZORPAY_WEBHOOK_SECRET is not configured; webhook accepted as sandbox placeholder.",
        }

    if not signature_header:
        return {
            "verified": False,
            "configured": True,
            "status": "missing_signature",
            "message": "Missing X-Razorpay-Signature header.",
        }

    expected = hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
    matched = hmac.compare_digest(expected, signature_header.strip())
    return {
        "verified": matched,
        "configured": True,
        "status": "verified" if matched else "invalid_signature",
        "message": "Webhook signature verified." if matched else "Invalid Razorpay webhook signature.",
    }
