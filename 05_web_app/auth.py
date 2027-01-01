"""Secure Email + Password Auth & 90-Day Signed HttpOnly Session Cookies.

Features:
- Password hashing using Python's built-in ``hashlib.scrypt`` (16-byte random salt,
  constant-time ``hmac.compare_digest`` verification, zero external dependencies).
- HMAC-SHA256 signed 90-day ``HttpOnly`` session cookies (``SESSION_SECRET`` or
  ``ADMIN_PASSWORD`` env var, with persisted local fallback key under ``outputs/_auth/``).
- Primary storage in Supabase ``users`` table via ``06_storage/cloud_store.py`` with
  automatic local disk fallback at ``outputs/_auth/users.json``.
- Automatic Pro plan reconciliation against both ``users`` and ``pro_codes`` so
  paid/provisional Pro access is never forgotten across refreshes, Render restarts,
  or new devices.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import importlib
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import billing_store

logger = logging.getLogger("rf_studio.auth")

WEB_APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = WEB_APP_DIR.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
AUTH_DIR = OUTPUTS_DIR / "_auth"
USERS_FILE = AUTH_DIR / "users.json"
SECRET_KEY_FILE = AUTH_DIR / "session_secret.key"

SESSION_COOKIE_NAME = "rf_session"
ADMIN_SESSION_COOKIE_NAME = "rf_admin_session"
SESSION_TTL_SECONDS = 90 * 86400
ADMIN_SESSION_TTL_SECONDS = 12 * 3600

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_AUTH_LOCK = threading.Lock()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


def _parse_iso(ts_str: str | None) -> datetime | None:
    if not ts_str or not isinstance(ts_str, str):
        return None
    try:
        cleaned = ts_str.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _get_cloud_storage() -> Any | None:
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    try:
        cloud_mod = importlib.import_module("06_storage.cloud_store")
        storage = cloud_mod.StudioStorage(OUTPUTS_DIR)
        if storage.configured:
            return storage
    except Exception:
        pass
    return None


def _get_signing_secret_with_source() -> tuple[bytes, str]:
    """Return a deterministic 32-byte HMAC secret that survives Render sleep/restart.

    Priority:
      1. ``SESSION_SECRET`` env var (hashed via SHA-256 to a fixed 32-byte key).
      2. Deterministic SHA-256 derivation from persistent env vars
         (``ADMIN_PASSWORD`` + ``SUPABASE_KEY`` + ``GEMINI_API_KEY`` + ``OPENAI_API_KEY`` + ``SUPABASE_URL``).
      3. Deterministic local-dev fallback key (never a random in-memory secret on startup).
    """
    explicit = (os.getenv("SESSION_SECRET") or "").strip()
    if explicit and explicit not in ("change_me_strong_password", "your_session_secret", "none", "null"):
        return hashlib.sha256(explicit.encode("utf-8")).digest(), "SESSION_SECRET"

    env_parts: list[str] = []
    for env_name in ("ADMIN_PASSWORD", "SUPABASE_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "SUPABASE_URL"):
        val = (os.getenv(env_name) or "").strip()
        if val and val not in ("change_me_strong_password", "your_admin_password"):
            env_parts.append(f"{env_name}={val}")

    if env_parts:
        seed = "rf_studio_hmac_v1|" + "|".join(env_parts)
        return hashlib.sha256(seed.encode("utf-8")).digest(), "derived_env"

    local_seed = f"rf_studio_local_dev_hmac_v1|{PROJECT_ROOT.name}"
    return hashlib.sha256(local_seed.encode("utf-8")).digest(), "local_dev"


def _get_signing_secret() -> bytes:
    secret, _ = _get_signing_secret_with_source()
    return secret


def log_startup_auth_health() -> dict[str, Any]:
    """Safely log Supabase ``users`` health and session-secret mode without printing secrets."""
    _, secret_source = _get_signing_secret_with_source()
    storage = _get_cloud_storage()
    if storage is None:
        info = {
            "secret_source": secret_source,
            "supabase_configured": False,
            "users_table_healthy": False,
            "detail": "Local disk auth fallback active (SUPABASE_URL/KEY not set).",
        }
        logger.info("Auth startup: secret_source=%s mode=local_disk", secret_source)
        return info

    health = storage.check_users_table_health() if hasattr(storage, "check_users_table_health") else {
        "configured": True,
        "healthy": True,
        "status_code": 200,
        "detail": "ok",
    }
    info = {
        "secret_source": secret_source,
        "supabase_configured": True,
        "users_table_healthy": bool(health.get("healthy")),
        "status_code": health.get("status_code"),
        "detail": health.get("detail"),
    }
    if info["users_table_healthy"]:
        logger.info(
            "Auth startup: secret_source=%s mode=supabase_users healthy=True status=%s",
            secret_source,
            info["status_code"],
        )
    else:
        logger.warning(
            "Auth startup: secret_source=%s mode=supabase_users healthy=False status=%s detail=%s",
            secret_source,
            info["status_code"],
            info["detail"],
        )
    return info


# ---------------------------------------------------------------------------
# Scrypt Password Hashing
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    """Hash a password with stdlib ``hashlib.scrypt`` and a 16-byte random salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    hash_b64 = base64.urlsafe_b64encode(derived).decode("ascii")
    return f"scrypt$16384$8$1${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against current b64 or legacy hex ``scrypt`` hashes."""
    if not password or not stored_hash:
        return False
    cleaned = stored_hash.strip()
    parts = cleaned.split("$")
    if len(parts) == 6 and parts[0] == "scrypt":
        try:
            n_val = int(parts[1])
            r_val = int(parts[2])
            p_val = int(parts[3])
            try:
                salt = base64.urlsafe_b64decode(parts[4].encode("ascii"))
                expected = base64.urlsafe_b64decode(parts[5].encode("ascii"))
            except Exception:
                salt = bytes.fromhex(parts[4])
                expected = bytes.fromhex(parts[5])
            derived = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=n_val,
                r=r_val,
                p=p_val,
                dklen=len(expected),
            )
            return hmac.compare_digest(derived, expected)
        except Exception:
            return False

    if ":" in cleaned:
        try:
            salt_hex, hash_hex = cleaned.split(":", 1)
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(hash_hex)
            derived = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=16384,
                r=8,
                p=1,
                dklen=len(expected),
            )
            return hmac.compare_digest(derived, expected)
        except Exception:
            return False
    return False


# ---------------------------------------------------------------------------
# Signed Cookie Tokens (90-day User Session + 12h Admin Session)
# ---------------------------------------------------------------------------
def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _sign_token(payload: dict[str, Any]) -> str:
    raw_json = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = _b64u_encode(raw_json)
    sig = hmac.new(_get_signing_secret(), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64u_encode(sig)}"


def _verify_token(token: str | None) -> dict[str, Any] | None:
    if not token or not isinstance(token, str) or "." not in token:
        return None
    try:
        body, sig_b64 = token.strip().split(".", 1)
        expected_sig = hmac.new(_get_signing_secret(), body.encode("ascii"), hashlib.sha256).digest()
        provided_sig = _b64u_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64u_decode(body).decode("utf-8"))
        if not isinstance(payload, dict):
            return None
        exp = float(payload.get("exp") or 0)
        if exp <= time.time():
            return None
        return payload
    except Exception:
        return None


def create_user_session_token(user_id: str, email: str) -> str:
    now_ts = int(time.time())
    return _sign_token(
        {
            "typ": "user",
            "uid": user_id,
            "email": email.strip().lower(),
            "iat": now_ts,
            "exp": now_ts + SESSION_TTL_SECONDS,
        }
    )


def create_admin_session_token() -> str:
    now_ts = int(time.time())
    return _sign_token(
        {
            "typ": "admin",
            "role": "owner",
            "iat": now_ts,
            "exp": now_ts + ADMIN_SESSION_TTL_SECONDS,
        }
    )


def verify_admin_session_token(token: str | None) -> bool:
    payload = _verify_token(token)
    return bool(payload and payload.get("typ") == "admin" and payload.get("role") == "owner")


# ---------------------------------------------------------------------------
# Local Disk Users Store (Fallback & Cache)
# ---------------------------------------------------------------------------
def _load_local_users() -> list[dict[str, Any]]:
    if not USERS_FILE.is_file():
        return []
    try:
        data = json.loads(USERS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_local_users(users: list[dict[str, Any]]) -> None:
    AUTH_DIR.mkdir(parents=True, exist_ok=True)
    USERS_FILE.write_text(
        json.dumps(users, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _find_local_user_by_email(email: str) -> dict[str, Any] | None:
    clean = email.strip().lower()
    for u in _load_local_users():
        if str(u.get("email") or "").strip().lower() == clean:
            return dict(u)
    return None


def _find_local_user_by_id(user_id: str) -> dict[str, Any] | None:
    clean = user_id.strip()
    for u in _load_local_users():
        if str(u.get("user_id") or u.get("id") or "").strip() == clean:
            return dict(u)
    return None


def _upsert_local_user(user: dict[str, Any]) -> dict[str, Any]:
    clean_email = str(user.get("email") or "").strip().lower()
    with _AUTH_LOCK:
        users = _load_local_users()
        replaced = False
        for idx, existing in enumerate(users):
            if str(existing.get("email") or "").strip().lower() == clean_email:
                users[idx] = dict(user)
                replaced = True
                break
        if not replaced:
            users.append(dict(user))
        _save_local_users(users)
    return dict(user)


def _load_user_by_email(email: str) -> dict[str, Any] | None:
    clean_email = (email or "").strip().lower()
    if not clean_email:
        return None
    storage = _get_cloud_storage()
    if storage is not None:
        return storage.get_user_by_email(clean_email)
    return _find_local_user_by_email(clean_email)


def _load_user_by_id(user_id: str) -> dict[str, Any] | None:
    clean_id = (user_id or "").strip()
    if not clean_id:
        return None
    storage = _get_cloud_storage()
    if storage is not None:
        return storage.get_user_by_id(clean_id)
    return _find_local_user_by_id(clean_id)


# ---------------------------------------------------------------------------
# Live Pro Status Reconciliation & Public Session Payload
# ---------------------------------------------------------------------------
def _public_user_dict(user: dict[str, Any], *, plan_tier: str, pro_code: str | None, pro_expires_at: str | None) -> dict[str, Any]:
    uid = str(user.get("id") or user.get("user_id") or "")
    clean_full_name = str(user.get("full_name") or user.get("name") or "").strip()
    return {
        "id": uid,
        "full_name": clean_full_name,
        "name": clean_full_name,
        "email": str(user.get("email") or "").strip().lower(),
        "plan_tier": plan_tier,
        "pro_code": pro_code,
        "pro_expires_at": pro_expires_at,
        "created_at": str(user.get("created_at") or ""),
    }


def _reconcile_user_pro_status(user: dict[str, Any]) -> dict[str, Any]:
    """Reconcile a user's live Pro status against ``pro_codes`` and ``users``."""
    email = str(user.get("email") or "").strip().lower()
    user_code = str(user.get("pro_code") or "").strip().upper() or None

    billing = billing_store.get_billing_status(code=user_code, email=email)
    b_status = str(billing.get("status") or "free").lower()

    if b_status in ("active", "provisional"):
        resolved_code = billing.get("code") or user_code
        resolved_exp = billing.get("expires_at") or user.get("pro_expires_at")
        days_left = int(billing.get("days_remaining") or 0)
        hours_left = int(billing.get("hours_remaining") or 0)
        is_prov = bool(billing.get("is_provisional"))
        if (
            user.get("plan_tier") != "pro"
            or user.get("pro_code") != resolved_code
            or user.get("pro_expires_at") != resolved_exp
        ):
            sync_user_pro_plan(
                email,
                plan_tier="pro",
                pro_code=resolved_code,
                pro_expires_at=resolved_exp,
            )
        return {
            "authenticated": True,
            "user": _public_user_dict(
                user,
                plan_tier="pro",
                pro_code=resolved_code,
                pro_expires_at=resolved_exp,
            ),
            "plan_tier": "pro",
            "status": b_status,
            "pro_code": resolved_code,
            "pro_expires_at": resolved_exp,
            "days_left": days_left,
            "hours_left": hours_left,
            "is_provisional": is_prov,
            "expired_message": None,
            "pro_access": billing.get("pro_access"),
        }

    # If pro_codes didn't have an active entry, check user's own stored pro_expires_at
    # (unless explicitly revoked in pro_codes)
    if b_status != "revoked" and str(user.get("plan_tier") or "").lower() == "pro":
        exp_dt = _parse_iso(user.get("pro_expires_at"))
        now = _utc_now()
        if exp_dt is not None and exp_dt > now:
            rem_sec = max(0, int((exp_dt - now).total_seconds()))
            days_left = max(1, (rem_sec + 86399) // 86400)
            hours_left = max(1, (rem_sec + 3599) // 3600)
            is_prov = bool(user_code and user_code.startswith("RFPRO-PROV-"))
            pro_access = {
                "code": user_code,
                "email": email,
                "expires_at": exp_dt.isoformat(),
                "days_remaining": days_left,
                "hours_remaining": hours_left,
                "provisional": is_prov,
                "is_provisional": is_prov,
            }
            return {
                "authenticated": True,
                "user": _public_user_dict(
                    user,
                    plan_tier="pro",
                    pro_code=user_code,
                    pro_expires_at=exp_dt.isoformat(),
                ),
                "plan_tier": "pro",
                "status": "provisional" if is_prov else "active",
                "pro_code": user_code,
                "pro_expires_at": exp_dt.isoformat(),
                "days_left": days_left,
                "hours_left": hours_left,
                "is_provisional": is_prov,
                "expired_message": None,
                "pro_access": pro_access,
            }

    if b_status == "expired":
        if str(user.get("plan_tier") or "").lower() == "pro":
            sync_user_pro_plan(email, plan_tier="free", pro_code=user_code, pro_expires_at=billing.get("expires_at"))
        return {
            "authenticated": True,
            "user": _public_user_dict(
                user,
                plan_tier="free",
                pro_code=user_code,
                pro_expires_at=billing.get("expires_at"),
            ),
            "plan_tier": "free",
            "status": "expired",
            "pro_code": user_code,
            "pro_expires_at": billing.get("expires_at"),
            "days_left": 0,
            "hours_left": 0,
            "is_provisional": False,
            "expired_message": billing.get("expired_message"),
            "pro_access": None,
        }

    return {
        "authenticated": True,
        "user": _public_user_dict(
            user,
            plan_tier="free",
            pro_code=None,
            pro_expires_at=None,
        ),
        "plan_tier": "free",
        "status": "revoked" if b_status == "revoked" else "free",
        "pro_code": None,
        "pro_expires_at": None,
        "days_left": 0,
        "hours_left": 0,
        "is_provisional": False,
        "expired_message": None,
        "pro_access": None,
    }


def register_user(full_name: str, email: str, password: str) -> tuple[dict[str, Any], str]:
    """Create a new user account, link any existing Pro code for that email, and return (session, token)."""
    clean_name = re.sub(r"\s+", " ", (full_name or "").strip())
    clean_email = (email or "").strip().lower()
    if len(clean_name) < 2:
        raise ValueError("Please enter your full name (at least 2 characters).")
    if not _EMAIL_RE.match(clean_email):
        raise ValueError("Please enter a valid email address.")
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")

    existing = _load_user_by_email(clean_email)
    if existing is not None:
        raise FileExistsError("An account with this email already exists. Please Sign In.")

    # Auto-link any existing active/provisional Pro code for this email
    billing = billing_store.get_billing_status(email=clean_email)
    is_pro = billing.get("status") in ("active", "provisional")

    now_iso = _utc_now_iso()
    user_id = str(uuid.uuid4())
    user_rec = {
        "id": user_id,
        "user_id": user_id,
        "full_name": clean_name[:120],
        "email": clean_email,
        "password_hash": hash_password(password),
        "plan_tier": "pro" if is_pro else "free",
        "pro_code": billing.get("code") if is_pro else None,
        "pro_expires_at": billing.get("expires_at") if is_pro else None,
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    storage = _get_cloud_storage()
    if storage is not None:
        remote_saved = storage.upsert_user(user_rec)
        if remote_saved is None:
            err_detail = getattr(storage, "last_rest_error", None) or "unknown Supabase REST error"
            logger.error("Supabase users insert failed for %s: %s", clean_email, err_detail)
            raise RuntimeError(f"Could not persist user account to Supabase users table ({err_detail}).")
        user_rec = {**user_rec, **remote_saved}
    _upsert_local_user(user_rec)

    session_payload = _reconcile_user_pro_status(user_rec)
    token = create_user_session_token(session_payload["user"]["id"], clean_email)
    return session_payload, token


def authenticate_user(email: str, password: str) -> tuple[dict[str, Any], str]:
    """Verify email + password and return (live session payload, 90-day token)."""
    clean_email = (email or "").strip().lower()
    if not _EMAIL_RE.match(clean_email) or not password:
        raise PermissionError("Invalid email or password.")

    user = _load_user_by_email(clean_email)
    if user is None or not verify_password(password, str(user.get("password_hash") or "")):
        raise PermissionError("Invalid email or password.")

    session_payload = _reconcile_user_pro_status(user)
    token = create_user_session_token(session_payload["user"]["id"], clean_email)
    return session_payload, token


def get_session_info(token: str | None) -> dict[str, Any] | None:
    """Validate a signed ``rf_session`` cookie token and return live user + Pro status."""
    payload = _verify_token(token)
    if not payload or payload.get("typ") != "user":
        return None
    uid = str(payload.get("uid") or "").strip()
    email = str(payload.get("email") or "").strip().lower()
    user = _load_user_by_email(email) if email else None
    if user is None and uid:
        user = _load_user_by_id(uid)
    if user is None:
        return None
    return _reconcile_user_pro_status(user)


def sync_user_pro_plan(
    email: str | None,
    *,
    plan_tier: str,
    pro_code: str | None = None,
    pro_expires_at: str | None = None,
) -> None:
    """Sync Pro tier/code/expiry onto matching user row in Supabase ``users`` & local store."""
    clean_email = (email or "").strip().lower()
    if not clean_email:
        return

    norm_tier = "pro" if (plan_tier or "").strip().lower() == "pro" else "free"
    norm_code = (pro_code or "").strip().upper() or None
    now_iso = _utc_now_iso()

    local_user = _find_local_user_by_email(clean_email)
    if local_user is not None:
        local_user["plan_tier"] = norm_tier
        local_user["pro_code"] = norm_code
        local_user["pro_expires_at"] = pro_expires_at
        local_user["updated_at"] = now_iso
        _upsert_local_user(local_user)

    storage = _get_cloud_storage()
    if storage is not None:
        storage.update_user_pro_plan(
            clean_email,
            plan_tier=norm_tier,
            pro_code=norm_code,
            pro_expires_at=pro_expires_at,
        )


__all__ = [
    "ADMIN_SESSION_COOKIE_NAME",
    "ADMIN_SESSION_TTL_SECONDS",
    "SESSION_COOKIE_NAME",
    "SESSION_TTL_SECONDS",
    "authenticate_user",
    "create_admin_session_token",
    "create_user_session_token",
    "get_session_info",
    "hash_password",
    "log_startup_auth_health",
    "register_user",
    "sync_user_pro_plan",
    "verify_admin_session_token",
    "verify_password",
]
