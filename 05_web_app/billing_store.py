"""Direct UPI QR generation, Student verification submissions, Admin auth, and 90-day Pro Access Codes.

When ``SUPABASE_URL`` and ``SUPABASE_KEY`` are configured, persists payment submissions to
``payment_requests``, uploads student ID / fee receipts to the private ``student-proofs``
bucket (generating signed preview URLs for ``/admin``), and mints/verifies 90-day
``RFPRO-XXXX-XXXX`` access codes against ``pro_codes`` via ``06_storage/cloud_store.py``.

When Supabase credentials are unset (local dev), falls back transparently to local disk
storage under ``outputs/_billing/`` (automatically excluded by ``.gitignore``).
Never hardcodes ``OWNER_UPI_ID`` or ``ADMIN_PASSWORD`` — both are read dynamically from the environment.
"""

from __future__ import annotations

import hmac
import importlib
import io
import json
import math
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import indian_colleges
from .plans import PRO_DURATION_DAYS, PRO_STANDARD_PRICE_INR, PRO_STUDENT_PRICE_INR

PROVISIONAL_HOURS = 24

WEB_APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = WEB_APP_DIR.parent
ENV_PATH = PROJECT_ROOT / ".env"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
BILLING_DIR = OUTPUTS_DIR / "_billing"
PROOFS_DIR = BILLING_DIR / "proofs"
SUBMISSIONS_FILE = BILLING_DIR / "submissions.json"
CODES_FILE = BILLING_DIR / "codes.json"

MAX_PROOF_BYTES = 5 * 1024 * 1024  # 5 MB

ALLOWED_PROOF_EXTS: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
}

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_UTR_RE = re.compile(r"^\d{12}$")
_CODE_RE = re.compile(r"^RFPRO-[A-Z0-9]{4}-[A-Z0-9]{4}$")
_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_\-]+$")

_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

_ACADEMIC_SUFFIXES = (
    ".edu",
    ".ac.in",
    ".edu.in",
    ".ernet.in",
    ".res.in",
    ".ac.uk",
    ".edu.au",
    ".edu.sg",
    ".ac.jp",
    ".ac.nz",
    ".ac.za",
    ".edu.cn",
    ".edu.my",
    ".edu.pk",
    ".edu.bd",
    ".edu.np",
    ".edu.lk",
)

_PERSONAL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.co.in",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "icloud.com",
        "me.com",
        "proton.me",
        "protonmail.com",
        "rediffmail.com",
        "aol.com",
    }
)

_PLACEHOLDER_UPI = frozenset({"", "yourname@upi", "your_upi_id@upi", "example@upi"})
_PLACEHOLDER_ADMIN_PW = frozenset({"", "change_me_strong_password", "your_admin_password"})

_STORE_LOCK = threading.Lock()
_ADMIN_TOKENS: dict[str, float] = {}
_ADMIN_TOKEN_TTL_SEC = 12 * 3600

_ACTIVE_CODE_CACHE_TTL_SEC = 60.0
_ACTIVE_CODE_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any] | None]] = {}


def _load_env_if_present() -> None:
    """Refresh env vars from .env without overriding already-set process env vars."""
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


def _get_cloud_storage() -> Any | None:
    """Return configured ``StudioStorage`` instance when Supabase env vars are set, else None."""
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


def _cache_active_code(supabase_url: str, cleaned_code: str, info: dict[str, Any] | None) -> None:
    with _STORE_LOCK:
        _ACTIVE_CODE_CACHE[(supabase_url, cleaned_code)] = (
            time.monotonic() + _ACTIVE_CODE_CACHE_TTL_SEC,
            info,
        )


def _get_cached_active_code(supabase_url: str, cleaned_code: str) -> tuple[bool, dict[str, Any] | None]:
    now_mono = time.monotonic()
    with _STORE_LOCK:
        entry = _ACTIVE_CODE_CACHE.get((supabase_url, cleaned_code))
        if entry is None:
            return False, None
        expires_mono, info = entry
        if expires_mono <= now_mono:
            _ACTIVE_CODE_CACHE.pop((supabase_url, cleaned_code), None)
            return False, None
        return True, info


def _invalidate_cached_code(cleaned_code: str) -> None:
    if not cleaned_code:
        return
    with _STORE_LOCK:
        stale_keys = [k for k in _ACTIVE_CODE_CACHE if k[1] == cleaned_code]
        for k in stale_keys:
            _ACTIVE_CODE_CACHE.pop(k, None)


def clear_active_code_cache() -> None:
    """Clear the in-memory active Pro code verification cache (useful in tests)."""
    with _STORE_LOCK:
        _ACTIVE_CODE_CACHE.clear()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        cleaned = ts.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _ensure_dirs() -> None:
    BILLING_DIR.mkdir(parents=True, exist_ok=True)
    PROOFS_DIR.mkdir(parents=True, exist_ok=True)


def _read_json_list_locked(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_json_locked(path: Path, data: Any) -> None:
    _ensure_dirs()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _is_record_provisional(rec: dict[str, Any], remaining_sec: float) -> bool:
    if "provisional" in rec and rec.get("provisional") is not None:
        return bool(rec.get("provisional"))
    note_l = str(rec.get("note") or "").lower()
    try:
        dur_days = int(rec.get("duration_days") or PRO_DURATION_DAYS)
    except (TypeError, ValueError):
        dur_days = PRO_DURATION_DAYS
    code_u = str(rec.get("code") or "").strip().upper()
    return (
        ("provisional" in note_l)
        or (dur_days <= 2)
        or (code_u.startswith("RFPRO-PROV-") and remaining_sec <= 48 * 3600)
    )


def _build_active_code_info(rec: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    if not rec or not rec.get("active"):
        return None
    exp = _parse_iso(rec.get("expires_at"))
    if exp is None or exp <= now:
        return None
    remaining_sec = (exp - now).total_seconds()
    days_left = max(1, int(remaining_sec // 86400) + 1)
    hours_left = max(1, int(math.ceil(remaining_sec / 3600.0)))
    is_provisional = _is_record_provisional(rec, remaining_sec)
    return {
        "code": str(rec.get("code") or "").strip().upper(),
        "plan_type": rec.get("plan_type", "standard"),
        "email": rec.get("email", ""),
        "expires_at": rec.get("expires_at"),
        "days_remaining": days_left,
        "hours_remaining": hours_left,
        "provisional": is_provisional,
    }


def _enrich_submission_email_meta(sub: dict[str, Any]) -> dict[str, Any]:
    email_val = str(sub.get("email") or "").strip()
    college_val = str(sub.get("college_name") or "").strip() or None
    if email_val:
        ver = indian_colleges.verify_student_email(email_val, college_name=college_val)
        if sub.get("is_college_email") is None:
            sub["is_college_email"] = bool(ver["verified_domain"])
        if not sub.get("email_domain"):
            sub["email_domain"] = ver["domain"]
        if not sub.get("email_note"):
            sub["email_note"] = ver["message"]
        if sub.get("college_verified") is None:
            sub["college_verified"] = bool(ver["verified_domain"])
        if not sub.get("verification_badge"):
            sub["verification_badge"] = ver["badge"]
        if not sub.get("college_name") and ver.get("matched_college"):
            sub["college_name"] = ver["matched_college"]
    if sub.get("is_college_email") is None:
        sub["is_college_email"] = False
    if sub.get("college_verified") is None:
        sub["college_verified"] = bool(sub.get("is_college_email"))
    if not sub.get("verification_badge"):
        sub["verification_badge"] = (
            "Verified College Domain" if sub.get("college_verified") else "Manual ID Review"
        )
    if sub.get("college_name") is None:
        sub["college_name"] = ""
    return sub


# ---------------------------------------------------------------------------
# Direct UPI QR Helpers
# ---------------------------------------------------------------------------


def get_owner_upi_id() -> tuple[str, bool]:
    """Return (owner_upi_id, is_configured) from OWNER_UPI_ID env var."""
    _load_env_if_present()
    raw = (os.getenv("OWNER_UPI_ID") or "").strip()
    if raw.lower() in _PLACEHOLDER_UPI:
        return (raw or "set-owner-upi-in-env@upi"), False
    return raw, True


def normalize_plan_type(plan_type: str | None) -> str:
    cleaned = (plan_type or "standard").strip().lower()
    if cleaned in ("student", "college", "college_student", "49"):
        return "student"
    if cleaned in ("standard", "regular", "pro", "299"):
        return "standard"
    raise ValueError("Invalid plan type. Expected 'standard' (₹299) or 'student' (₹49).")


def build_upi_payment_info(plan_type: str = "standard") -> dict[str, Any]:
    """Build exact UPI intent URI & payment metadata for Standard (₹299) or Student (₹49)."""
    norm = normalize_plan_type(plan_type)
    amount_inr = PRO_STUDENT_PRICE_INR if norm == "student" else PRO_STANDARD_PRICE_INR
    upi_id, configured = get_owner_upi_id()
    pa_encoded = urllib.parse.quote(upi_id, safe="@._-")
    upi_uri = (
        f"upi://pay?pa={pa_encoded}"
        f"&pn=RF%20Telecom%20Studio"
        f"&am={amount_inr}"
        f"&cu=INR"
        f"&tn=RFPro3Months"
    )
    return {
        "plan_type": norm,
        "plan_label": "College Student (₹49 / 3 months)" if norm == "student" else "Standard User (₹299 / 3 months)",
        "amount_inr": amount_inr,
        "currency": "INR",
        "duration_days": PRO_DURATION_DAYS,
        "owner_upi_id": upi_id,
        "upi_configured": configured,
        "upi_uri": upi_uri,
        "qr_url": f"/api/billing/upi-qr?plan={norm}",
    }


def render_upi_qr_png(plan_type: str = "standard") -> bytes:
    """Render a crisp, scannable ISO/IEC 18004 QR code PNG for the UPI payment URI."""
    import segno

    info = build_upi_payment_info(plan_type)
    qr = segno.make(info["upi_uri"], error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=6, border=2, dark="#0F172A", light="#FFFFFF")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Email & Proof Validation + Submission Storage
# ---------------------------------------------------------------------------


def validate_college_email(email: str) -> dict[str, Any]:
    """Validate email syntax and flag institutional / college email domains."""
    cleaned = (email or "").strip().lower()
    if not _EMAIL_RE.match(cleaned):
        return {
            "valid": False,
            "is_college_email": False,
            "domain": "",
            "note": "Please enter a valid email address.",
        }
    domain = cleaned.split("@", 1)[1]
    is_academic_suffix = any(domain.endswith(sfx) for sfx in _ACADEMIC_SUFFIXES)
    is_personal = domain in _PERSONAL_DOMAINS
    is_institutional = is_academic_suffix or (
        not is_personal
        and ("college" in domain or "univ" in domain or "iit" in domain or "nit" in domain or "iiit" in domain)
    )
    if is_institutional:
        note = f"Institutional domain detected ({domain})."
    elif is_personal:
        note = f"Personal email domain ({domain}) — admin will verify via your uploaded College ID / Fee Receipt."
    else:
        note = f"Custom domain ({domain}) — admin will verify via uploaded student proof."
    return {
        "valid": True,
        "is_college_email": is_institutional,
        "domain": domain,
        "note": note,
    }


def _detect_proof_ext(filename: str | None, content: bytes) -> tuple[str, str]:
    """Validate proof file extension & magic bytes (.jpg, .png, .pdf, <= 5 MB)."""
    if not content:
        raise ValueError("Uploaded student proof file is empty.")
    if len(content) > MAX_PROOF_BYTES:
        raise ValueError("Student proof file exceeds the 5 MB size limit.")

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_PROOF_EXTS:
        # Infer from magic bytes if filename omitted extension
        if content.startswith(b"%PDF"):
            ext = ".pdf"
        elif content.startswith(b"\x89PNG\r\n\x1a\n"):
            ext = ".png"
        elif content.startswith(b"\xff\xd8\xff"):
            ext = ".jpg"
        else:
            raise ValueError("Proof must be a .jpg, .png, or .pdf file (max 5 MB).")

    # Basic magic-byte sanity verification
    if ext == ".pdf" and not content.startswith(b"%PDF"):
        raise ValueError("Uploaded .pdf file is not a valid PDF document.")
    if ext == ".png" and not content.startswith(b"\x89PNG"):
        raise ValueError("Uploaded .png file is not a valid PNG image.")
    if ext in (".jpg", ".jpeg") and not content.startswith(b"\xff\xd8"):
        raise ValueError("Uploaded .jpg file is not a valid JPEG image.")

    return ext, ALLOWED_PROOF_EXTS[ext]


def submit_payment(
    *,
    plan_type: str,
    email: str,
    utr: str,
    proof_filename: str | None = None,
    proof_bytes: bytes | None = None,
    college_name: str | None = None,
) -> dict[str, Any]:
    """Validate and record a direct UPI payment submission (Standard ₹299 or Student ₹49)."""
    if (
        "\x00" in (plan_type or "")
        or "\x00" in (email or "")
        or "\x00" in (utr or "")
        or "\x00" in (proof_filename or "")
        or "\x00" in (college_name or "")
    ):
        raise ValueError("Input must not contain null bytes.")
    if len((email or "").strip()) > 254:
        raise ValueError("Email address exceeds maximum allowed length (254 characters).")

    norm_plan = normalize_plan_type(plan_type)
    email_clean = (email or "").strip()
    college_clean = (college_name or "").strip()[:200]
    email_check = validate_college_email(email_clean)
    if not email_check["valid"]:
        raise ValueError(email_check["note"])
    college_verify = indian_colleges.verify_student_email(email_clean, college_name=college_clean or None)
    resolved_college_name = college_clean or str(college_verify.get("matched_college") or "")
    college_verified = bool(college_verify.get("verified_domain"))
    verification_badge = str(college_verify.get("badge") or ("Verified College Domain" if college_verified else "Manual ID Review"))
    is_college_email = bool(college_verified or email_check["is_college_email"])

    utr_clean = re.sub(r"\s+", "", (utr or "").strip())
    if not _UTR_RE.match(utr_clean):
        raise ValueError("Please enter a valid 12-digit UPI UTR / Transaction Reference ID.")

    with _STORE_LOCK:
        existing_local = _read_json_list_locked(SUBMISSIONS_FILE)
        dup_local = next(
            (
                s
                for s in existing_local
                if str(s.get("utr") or "").strip() == utr_clean
                and str(s.get("status") or "pending").strip().lower() in ("pending", "approved")
            ),
            None,
        )
    if dup_local is not None:
        raise ValueError(
            f"UTR {utr_clean} has already been submitted (status: {dup_local.get('status', 'pending')})."
        )

    cloud = _get_cloud_storage()
    if cloud is not None and hasattr(cloud, "find_payment_request_by_utr"):
        dup_remote = cloud.find_payment_request_by_utr(utr_clean)
        if dup_remote is not None and str(dup_remote.get("status") or "pending").lower() in ("pending", "approved"):
            raise ValueError(
                f"UTR {utr_clean} has already been submitted (status: {dup_remote.get('status', 'pending')})."
            )

    amount_inr = PRO_STUDENT_PRICE_INR if norm_plan == "student" else PRO_STANDARD_PRICE_INR
    submission_id = f"sub_{uuid.uuid4().hex[:12]}"

    saved_proof_name: str | None = None
    proof_mime: str | None = None
    proof_size = 0
    clean_orig_name = Path((proof_filename or "").replace("\\", "/").strip()).name[:180] if (proof_filename or "").strip() else ""

    if norm_plan == "student":
        if not proof_bytes:
            raise ValueError(
                "College Student plan (₹49) requires uploading your College ID Card or Fee Receipt (.jpg, .png, or .pdf, max 5 MB)."
            )
        ext, mime = _detect_proof_ext(clean_orig_name or proof_filename, proof_bytes)
        _ensure_dirs()
        saved_proof_name = f"{submission_id}{ext}"
        (PROOFS_DIR / saved_proof_name).write_bytes(proof_bytes)
        proof_mime = mime
        proof_size = len(proof_bytes)
    elif proof_bytes:
        # Optional proof attached on standard plan — validate & store cleanly
        ext, mime = _detect_proof_ext(clean_orig_name or proof_filename, proof_bytes)
        _ensure_dirs()
        saved_proof_name = f"{submission_id}{ext}"
        (PROOFS_DIR / saved_proof_name).write_bytes(proof_bytes)
        proof_mime = mime
        proof_size = len(proof_bytes)

    now = _utc_now()
    now_iso = now.isoformat()
    prov_expires_iso = (now + timedelta(hours=PROVISIONAL_HOURS)).isoformat()

    remote_codes = (cloud.list_pro_codes() or []) if cloud is not None else []
    with _STORE_LOCK:
        local_codes = _read_json_list_locked(CODES_FILE)
        provisional_code = _mint_unique_code_locked(remote_codes + local_codes, prefix="RFPRO-PROV")

    record: dict[str, Any] = {
        "submission_id": submission_id,
        "status": "pending",
        "plan_type": norm_plan,
        "amount_inr": amount_inr,
        "email": email_clean,
        "email_domain": email_check["domain"],
        "is_college_email": is_college_email,
        "email_note": college_verify.get("message") or email_check["note"],
        "college_name": resolved_college_name,
        "college_verified": college_verified,
        "verification_badge": verification_badge,
        "utr": utr_clean,
        "proof_stored_name": saved_proof_name,
        "proof_original_name": clean_orig_name or saved_proof_name,
        "proof_mime": proof_mime,
        "proof_size_bytes": proof_size,
        "proof_signed_url": None,
        "access_code": provisional_code,
        "reject_reason": "",
        "created_at": now_iso,
        "reviewed_at": None,
    }

    synced_remote = False
    raw_payment_row: dict[str, Any] | None = None
    if cloud is not None:
        if saved_proof_name and proof_bytes:
            upload_res = cloud.upload_student_proof(
                saved_proof_name,
                proof_bytes,
                proof_mime or "application/octet-stream",
            )
            if upload_res.get("uploaded") and upload_res.get("object_path"):
                record["proof_stored_name"] = upload_res["object_path"]

        inserted = cloud.insert_payment_request(record)
        if inserted is not None:
            synced_remote = True
            db_sub_id = str(inserted.get("submission_id") or "").strip()
            if db_sub_id:
                submission_id = db_sub_id
                record["submission_id"] = db_sub_id
            if inserted.get("id") is not None:
                record["id"] = inserted["id"]
                raw_payment_row = {"id": inserted["id"]}

    prov_code_rec: dict[str, Any] = {
        "code": provisional_code,
        "plan_type": norm_plan,
        "email": email_clean,
        "submission_id": submission_id,
        "note": f"24h Provisional (UTR {utr_clean})",
        "active": True,
        "provisional": True,
        "duration_days": 1,
        "created_at": now_iso,
        "expires_at": prov_expires_iso,
        "redeemed_at": None,
        "redeem_count": 0,
    }

    if cloud is not None:
        inserted_code = cloud.insert_pro_code(prov_code_rec, payment_raw_row=raw_payment_row)
        if inserted_code is not None:
            inserted_code["provisional"] = True
            prov_code_rec = inserted_code
        _cache_active_code(cloud.supabase_url, provisional_code, _build_active_code_info(prov_code_rec, now))

    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        submissions.insert(0, record)
        _write_json_locked(SUBMISSIONS_FILE, submissions)
        codes = _read_json_list_locked(CODES_FILE)
        if not any(c.get("code") == provisional_code for c in codes):
            codes.insert(0, prov_code_rec)
            _write_json_locked(CODES_FILE, codes)

    return {
        "status": "submitted",
        "submission_id": submission_id,
        "plan_type": norm_plan,
        "amount_inr": amount_inr,
        "email": email_clean,
        "is_college_email": is_college_email,
        "email_note": college_verify.get("message") or email_check["note"],
        "college_name": resolved_college_name,
        "college_verified": college_verified,
        "verification_badge": verification_badge,
        "utr": utr_clean,
        "proof_uploaded": bool(saved_proof_name),
        "storage_backend": "supabase" if synced_remote else "local",
        "provisional_code": provisional_code,
        "access_code": provisional_code,
        "provisional_expires_at": prov_expires_iso,
        "provisional_hours": PROVISIONAL_HOURS,
        "active_tier": "pro",
        "message": (
            "Pro is unlocked right now (24h provisional)! We're verifying your UPI reference — "
            "your full 90-day access will be confirmed shortly."
        ),
    }


# ---------------------------------------------------------------------------
# Admin Password Auth (env-only, never hardcoded)
# ---------------------------------------------------------------------------


def _get_admin_password() -> str:
    _load_env_if_present()
    raw = (os.getenv("ADMIN_PASSWORD") or "").strip()
    if raw.lower() in _PLACEHOLDER_ADMIN_PW:
        return ""
    return raw


def is_admin_configured() -> bool:
    return bool(_get_admin_password())


def verify_admin_password(candidate: str | None) -> bool:
    expected = _get_admin_password()
    if not expected or not candidate:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), candidate.strip().encode("utf-8"))


def create_admin_token() -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    with _STORE_LOCK:
        expired = [k for k, exp in _ADMIN_TOKENS.items() if exp <= now]
        for k in expired:
            del _ADMIN_TOKENS[k]
        if len(_ADMIN_TOKENS) >= 256:
            oldest = sorted(_ADMIN_TOKENS.items(), key=lambda kv: kv[1])[: len(_ADMIN_TOKENS) - 255]
            for k, _ in oldest:
                _ADMIN_TOKENS.pop(k, None)
        _ADMIN_TOKENS[token] = now + _ADMIN_TOKEN_TTL_SEC
    return token


def verify_admin_token(token: str | None) -> bool:
    if not token:
        return False
    now = time.time()
    with _STORE_LOCK:
        exp = _ADMIN_TOKENS.get(token.strip())
        if exp is None:
            return False
        if exp <= now:
            _ADMIN_TOKENS.pop(token.strip(), None)
            return False
        return True


def verify_admin_credentials(token: str | None = None, password: str | None = None) -> bool:
    if verify_admin_token(token):
        return True
    if verify_admin_password(password):
        return True
    return False


# ---------------------------------------------------------------------------
# Access Code Generation (RFPRO-XXXX-XXXX, 90-day validity) & Redemption
# ---------------------------------------------------------------------------


def _mint_unique_code_locked(existing_codes: list[dict[str, Any]], *, prefix: str | None = None) -> str:
    used = {str(c.get("code") or "").strip().upper() for c in existing_codes}
    for _ in range(64):
        if prefix:
            part2 = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
            candidate = f"{prefix}-{part2}"
        else:
            part1 = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
            part2 = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
            candidate = f"RFPRO-{part1}-{part2}"
        if candidate not in used:
            return candidate
    raise RuntimeError("Could not generate a unique Pro Access Code.")


def _create_code_record_locked(
    codes: list[dict[str, Any]],
    *,
    plan_type: str,
    email: str = "",
    submission_id: str | None = None,
    note: str = "",
) -> dict[str, Any]:
    now = _utc_now()
    expires = now + timedelta(days=PRO_DURATION_DAYS)
    code_str = _mint_unique_code_locked(codes)
    rec = {
        "code": code_str,
        "plan_type": plan_type,
        "email": email,
        "submission_id": submission_id,
        "note": note,
        "active": True,
        "duration_days": PRO_DURATION_DAYS,
        "created_at": now.isoformat(),
        "expires_at": expires.isoformat(),
        "redeemed_at": None,
        "redeem_count": 0,
    }
    codes.insert(0, rec)
    return rec


def list_submissions_and_codes() -> dict[str, Any]:
    upi_id, upi_configured = get_owner_upi_id()
    cloud = _get_cloud_storage()
    if cloud is not None:
        remote_subs = cloud.list_payment_requests()
        remote_codes = cloud.list_pro_codes()
        if remote_subs is not None and remote_codes is not None:
            code_by_sub: dict[str, str] = {}
            code_by_email: dict[str, str] = {}
            for code_item in remote_codes:
                code_str = str(code_item.get("code") or "").strip().upper()
                if not code_str:
                    continue
                sub_ref = code_item.get("submission_id")
                if sub_ref and str(sub_ref) not in code_by_sub:
                    code_by_sub[str(sub_ref)] = code_str
                email_key = str(code_item.get("email") or "").strip().lower()
                if email_key and email_key not in code_by_email:
                    code_by_email[email_key] = code_str

            for sub in remote_subs:
                _enrich_submission_email_meta(sub)
                if not sub.get("access_code"):
                    sub_key = str(sub.get("submission_id") or "")
                    id_key = str(sub.get("id") or "")
                    email_key = str(sub.get("email") or "").strip().lower()
                    matched_code = (
                        code_by_sub.get(sub_key)
                        or code_by_sub.get(id_key)
                        or (code_by_email.get(email_key) if sub.get("status") == "approved" else None)
                    )
                    if matched_code:
                        sub["access_code"] = matched_code
                if sub.get("proof_stored_name"):
                    sub["proof_signed_url"] = cloud.create_proof_signed_url(
                        str(sub["proof_stored_name"]),
                        expires_in=3600,
                    )

            pending_count = sum(1 for s in remote_subs if s.get("status") == "pending")
            approved_count = sum(1 for s in remote_subs if s.get("status") == "approved")
            return {
                "submissions": remote_subs,
                "codes": remote_codes,
                "stats": {
                    "total_submissions": len(remote_subs),
                    "pending": pending_count,
                    "approved": approved_count,
                    "active_codes": sum(1 for c in remote_codes if c.get("active")),
                },
                "owner_upi_id": upi_id,
                "upi_configured": upi_configured,
                "storage_backend": "supabase",
            }

    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        codes = _read_json_list_locked(CODES_FILE)

    pending_count = sum(1 for s in submissions if s.get("status") == "pending")
    approved_count = sum(1 for s in submissions if s.get("status") == "approved")
    return {
        "submissions": submissions,
        "codes": codes,
        "stats": {
            "total_submissions": len(submissions),
            "pending": pending_count,
            "approved": approved_count,
            "active_codes": sum(1 for c in codes if c.get("active")),
        },
        "owner_upi_id": upi_id,
        "upi_configured": upi_configured,
        "storage_backend": "local",
    }


def get_proof_file(submission_id: str) -> tuple[Path, str]:
    if not submission_id or not _SAFE_ID_RE.match(submission_id):
        raise FileNotFoundError("Invalid submission ID.")

    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        target = next((s for s in submissions if str(s.get("submission_id")) == submission_id), None)

    if target is not None and target.get("proof_stored_name"):
        stored = Path(str(target["proof_stored_name"])).name
        proof_path = (PROOFS_DIR / stored).resolve()
        if proof_path.parent == PROOFS_DIR.resolve() and proof_path.is_file():
            mime = target.get("proof_mime") or ALLOWED_PROOF_EXTS.get(
                proof_path.suffix.lower(), "application/octet-stream"
            )
            return proof_path, mime

    # Fallback: fetch from Supabase private `student-proofs` bucket (e.g. after Render restart)
    cloud = _get_cloud_storage()
    if cloud is not None:
        found = cloud.get_payment_request(submission_id)
        if found is not None:
            remote_sub, _ = found
            proof_ref = remote_sub.get("proof_stored_name")
            if proof_ref:
                safe_name = Path(str(proof_ref)).name
                cached_path = (PROOFS_DIR / safe_name).resolve()
                if cached_path.parent != PROOFS_DIR.resolve():
                    raise FileNotFoundError("Invalid proof path.")
                if not cached_path.is_file():
                    raw_bytes = cloud.download_student_proof(str(proof_ref))
                    if not raw_bytes:
                        raise FileNotFoundError("Proof file could not be downloaded from student-proofs bucket.")
                    _ensure_dirs()
                    cached_path.write_bytes(raw_bytes)
                mime = remote_sub.get("proof_mime") or ALLOWED_PROOF_EXTS.get(
                    cached_path.suffix.lower(), "application/octet-stream"
                )
                return cached_path, mime

    raise FileNotFoundError("No uploaded proof file found for this submission.")


def _find_linked_code_str(
    target: dict[str, Any],
    codes: list[dict[str, Any]],
    submission_id: str,
    raw_row: dict[str, Any] | None = None,
) -> str | None:
    """Find the (provisional) Pro code linked to a payment submission."""
    direct = str(target.get("access_code") or "").strip().upper()
    if direct and _CODE_RE.match(direct):
        return direct
    match_ids = {str(submission_id)}
    if target.get("submission_id"):
        match_ids.add(str(target["submission_id"]))
    if target.get("id") is not None:
        match_ids.add(str(target["id"]))
    if raw_row is not None and raw_row.get("id") is not None:
        match_ids.add(str(raw_row["id"]))
    for c in codes:
        if c.get("submission_id") is not None and str(c.get("submission_id")) in match_ids:
            c_str = str(c.get("code") or "").strip().upper()
            if c_str and _CODE_RE.match(c_str):
                return c_str
    return None


def approve_submission(submission_id: str) -> dict[str, Any]:
    """Approve a submission: extend its provisional code to 90 days (or mint a new 90-day code)."""
    if not submission_id or not _SAFE_ID_RE.match(submission_id):
        raise ValueError("Invalid submission ID.")

    cloud = _get_cloud_storage()
    if cloud is not None:
        found = cloud.get_payment_request(submission_id)
        if found is not None:
            target, raw_row = found
            _enrich_submission_email_meta(target)
            remote_codes = cloud.list_pro_codes() or []
            with _STORE_LOCK:
                local_codes = _read_json_list_locked(CODES_FILE)
            linked_code = _find_linked_code_str(target, remote_codes + local_codes, submission_id, raw_row)

            if target.get("status") == "approved" and linked_code:
                existing_code = cloud.get_pro_code(linked_code)
                return {
                    "status": "approved",
                    "already_approved": True,
                    "submission": target,
                    "access_code": linked_code,
                    "code_record": existing_code,
                }

            now = _utc_now()
            now_iso = now.isoformat()
            expires_iso = (now + timedelta(days=PRO_DURATION_DAYS)).isoformat()
            approve_note = f"Approved UTR {target.get('utr', '')}".strip()

            final_code: dict[str, Any]
            if linked_code:
                code_str = linked_code
                updated_code = cloud.update_pro_code(
                    code_str,
                    {
                        "active": True,
                        "expires_at": expires_iso,
                        "duration_days": PRO_DURATION_DAYS,
                        "note": approve_note,
                    },
                )
                if updated_code is not None:
                    final_code = updated_code
                else:
                    final_code = {
                        "code": code_str,
                        "plan_type": target.get("plan_type", "standard"),
                        "email": target.get("email", ""),
                        "submission_id": target.get("submission_id") or submission_id,
                        "note": approve_note,
                        "active": True,
                        "duration_days": PRO_DURATION_DAYS,
                        "created_at": now_iso,
                        "expires_at": expires_iso,
                        "redeemed_at": None,
                        "redeem_count": 0,
                    }
                final_code["active"] = True
                final_code["expires_at"] = expires_iso
                final_code["duration_days"] = PRO_DURATION_DAYS
            else:
                with _STORE_LOCK:
                    code_str = _mint_unique_code_locked(remote_codes + local_codes)
                code_rec = {
                    "code": code_str,
                    "plan_type": target.get("plan_type", "standard"),
                    "email": target.get("email", ""),
                    "submission_id": target.get("submission_id") or submission_id,
                    "note": approve_note,
                    "active": True,
                    "duration_days": PRO_DURATION_DAYS,
                    "created_at": now_iso,
                    "expires_at": expires_iso,
                    "redeemed_at": None,
                    "redeem_count": 0,
                }
                inserted_code = cloud.insert_pro_code(code_rec, payment_raw_row=raw_row)
                final_code = inserted_code or code_rec
            final_code["provisional"] = False

            updated_sub = cloud.update_payment_request(
                submission_id,
                {
                    "status": "approved",
                    "access_code": code_str,
                    "reviewed_at": now_iso,
                    "reject_reason": "",
                },
                raw_row=raw_row,
            )

            final_sub = updated_sub or target
            final_sub["status"] = "approved"
            final_sub["access_code"] = code_str
            final_sub["reviewed_at"] = now_iso
            final_sub["reject_reason"] = ""

            with _STORE_LOCK:
                submissions = _read_json_list_locked(SUBMISSIONS_FILE)
                local_match = next(
                    (s for s in submissions if str(s.get("submission_id")) == submission_id),
                    None,
                )
                if local_match is not None:
                    local_match["status"] = "approved"
                    local_match["access_code"] = code_str
                    local_match["reviewed_at"] = now_iso
                    local_match["reject_reason"] = ""
                else:
                    submissions.insert(0, dict(final_sub))
                _write_json_locked(SUBMISSIONS_FILE, submissions)
                codes = _read_json_list_locked(CODES_FILE)
                local_code = next((c for c in codes if c.get("code") == code_str), None)
                if local_code is not None:
                    local_code["active"] = True
                    local_code["provisional"] = False
                    local_code["expires_at"] = expires_iso
                    local_code["duration_days"] = PRO_DURATION_DAYS
                    local_code["note"] = approve_note
                else:
                    codes.insert(0, final_code)
                _write_json_locked(CODES_FILE, codes)

            _cache_active_code(cloud.supabase_url, code_str, _build_active_code_info(final_code, now))
            return {
                "status": "approved",
                "already_approved": False,
                "submission": final_sub,
                "access_code": code_str,
                "code_record": final_code,
            }

    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        codes = _read_json_list_locked(CODES_FILE)

        target = next((s for s in submissions if str(s.get("submission_id")) == submission_id), None)
        if target is None:
            raise LookupError(f"Submission {submission_id!r} not found.")

        if target.get("status") == "approved" and target.get("access_code"):
            existing_code = next((c for c in codes if c.get("code") == target["access_code"]), None)
            return {
                "status": "approved",
                "already_approved": True,
                "submission": target,
                "access_code": target["access_code"],
                "code_record": existing_code,
            }

        now = _utc_now()
        now_iso = now.isoformat()
        expires_iso = (now + timedelta(days=PRO_DURATION_DAYS)).isoformat()
        approve_note = f"Approved UTR {target.get('utr', '')}".strip()

        linked_code = _find_linked_code_str(target, codes, submission_id)
        existing_local = next((c for c in codes if c.get("code") == linked_code), None) if linked_code else None
        if existing_local is not None:
            existing_local["active"] = True
            existing_local["provisional"] = False
            existing_local["expires_at"] = expires_iso
            existing_local["duration_days"] = PRO_DURATION_DAYS
            existing_local["note"] = approve_note
            code_rec = existing_local
        else:
            code_rec = _create_code_record_locked(
                codes,
                plan_type=target.get("plan_type", "standard"),
                email=target.get("email", ""),
                submission_id=submission_id,
                note=approve_note,
            )

        target["status"] = "approved"
        target["access_code"] = code_rec["code"]
        target["reviewed_at"] = now_iso
        target["reject_reason"] = ""

        _write_json_locked(SUBMISSIONS_FILE, submissions)
        _write_json_locked(CODES_FILE, codes)

    _invalidate_cached_code(str(code_rec["code"]))
    return {
        "status": "approved",
        "already_approved": False,
        "submission": target,
        "access_code": code_rec["code"],
        "code_record": code_rec,
    }


def reject_submission(submission_id: str, reason: str = "") -> dict[str, Any]:
    """Reject a submission and immediately revoke its provisional Pro code."""
    if not submission_id or not _SAFE_ID_RE.match(submission_id):
        raise ValueError("Invalid submission ID.")

    clean_reason = (reason or "").strip()
    now_iso = _utc_now_iso()
    revoke_note = f"Revoked (rejected): {clean_reason}" if clean_reason else "Revoked (payment rejected)"

    cloud = _get_cloud_storage()
    if cloud is not None:
        found = cloud.get_payment_request(submission_id)
        if found is not None:
            target, raw_row = found
            remote_codes = cloud.list_pro_codes() or []
            with _STORE_LOCK:
                local_codes = _read_json_list_locked(CODES_FILE)
            linked_code = _find_linked_code_str(target, remote_codes + local_codes, submission_id, raw_row)

            if linked_code:
                cloud.update_pro_code(linked_code, {"active": False, "note": revoke_note})
                _cache_active_code(cloud.supabase_url, linked_code, None)

            updated = cloud.update_payment_request(
                submission_id,
                {
                    "status": "rejected",
                    "reject_reason": clean_reason,
                    "reviewed_at": now_iso,
                },
                raw_row=raw_row,
            )
            final_sub = updated or target
            final_sub["status"] = "rejected"
            final_sub["reject_reason"] = clean_reason
            final_sub["reviewed_at"] = now_iso

            with _STORE_LOCK:
                submissions = _read_json_list_locked(SUBMISSIONS_FILE)
                local_match = next(
                    (s for s in submissions if str(s.get("submission_id")) == submission_id),
                    None,
                )
                if local_match is not None:
                    local_match["status"] = "rejected"
                    local_match["reject_reason"] = clean_reason
                    local_match["reviewed_at"] = now_iso
                else:
                    submissions.insert(0, dict(final_sub))
                _write_json_locked(SUBMISSIONS_FILE, submissions)
                if linked_code:
                    codes = _read_json_list_locked(CODES_FILE)
                    local_code = next((c for c in codes if c.get("code") == linked_code), None)
                    if local_code is not None:
                        local_code["active"] = False
                        local_code["note"] = revoke_note
                        _write_json_locked(CODES_FILE, codes)

            return {"status": "rejected", "submission": final_sub, "revoked_code": linked_code}

    revoked_code: str | None = None
    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        codes = _read_json_list_locked(CODES_FILE)
        target = next((s for s in submissions if str(s.get("submission_id")) == submission_id), None)
        if target is None:
            raise LookupError(f"Submission {submission_id!r} not found.")
        revoked_code = _find_linked_code_str(target, codes, submission_id)
        if revoked_code:
            local_code = next((c for c in codes if c.get("code") == revoked_code), None)
            if local_code is not None:
                local_code["active"] = False
                local_code["note"] = revoke_note
                _write_json_locked(CODES_FILE, codes)
        target["status"] = "rejected"
        target["reject_reason"] = clean_reason
        target["reviewed_at"] = now_iso
        _write_json_locked(SUBMISSIONS_FILE, submissions)

    if revoked_code:
        _invalidate_cached_code(revoked_code)
    return {"status": "rejected", "submission": target, "revoked_code": revoked_code}


def generate_owner_code(note: str = "Owner Pro Access", email: str = "", plan_type: str = "owner") -> dict[str, Any]:
    """Generate a standalone 90-day RFPRO-XXXX-XXXX code directly from /admin."""
    clean_plan = (plan_type or "owner").strip().lower()
    if clean_plan not in ("owner", "standard", "student"):
        raise ValueError("Invalid plan_type. Expected 'owner', 'standard', or 'student'.")
    clean_email = (email or "").strip()
    if clean_email:
        email_check = validate_college_email(clean_email)
        if not email_check["valid"]:
            raise ValueError(email_check["note"])
    clean_note = (note or "Owner generated").strip()[:200] or "Owner generated"

    cloud = _get_cloud_storage()
    if cloud is not None:
        remote_codes = cloud.list_pro_codes() or []
        now = _utc_now()
        with _STORE_LOCK:
            local_codes = _read_json_list_locked(CODES_FILE)
            code_str = _mint_unique_code_locked(remote_codes + local_codes)
        rec: dict[str, Any] = {
            "code": code_str,
            "plan_type": clean_plan,
            "email": clean_email,
            "submission_id": None,
            "note": clean_note,
            "active": True,
            "duration_days": PRO_DURATION_DAYS,
            "created_at": now.isoformat(),
            "expires_at": (now + timedelta(days=PRO_DURATION_DAYS)).isoformat(),
            "redeemed_at": None,
            "redeem_count": 0,
        }
        inserted = cloud.insert_pro_code(rec)
        final_rec = inserted or rec
        with _STORE_LOCK:
            codes = _read_json_list_locked(CODES_FILE)
            codes.insert(0, final_rec)
            _write_json_locked(CODES_FILE, codes)
        _cache_active_code(cloud.supabase_url, code_str, _build_active_code_info(final_rec, now))
        return final_rec

    with _STORE_LOCK:
        codes = _read_json_list_locked(CODES_FILE)
        rec = _create_code_record_locked(
            codes,
            plan_type=clean_plan,
            email=clean_email,
            submission_id=None,
            note=clean_note,
        )
        _write_json_locked(CODES_FILE, codes)
    return rec


def is_code_active(code: str | None) -> dict[str, Any] | None:
    """Return active code metadata if valid & unexpired, else None."""
    if not code:
        return None
    cleaned = code.strip().upper()
    if not _CODE_RE.match(cleaned):
        return None

    now = _utc_now()
    cloud = _get_cloud_storage()
    if cloud is not None:
        hit, cached_info = _get_cached_active_code(cloud.supabase_url, cleaned)
        if hit:
            if cached_info is None:
                return None
            exp = _parse_iso(cached_info.get("expires_at"))
            if exp is not None and exp > now:
                return cached_info
            # Expired since cached; fall through to re-check

        reached, rec = cloud.lookup_pro_code(cleaned)
        if reached and rec is not None:
            info = _build_active_code_info(rec, now)
            _cache_active_code(cloud.supabase_url, cleaned, info)
            return info

    with _STORE_LOCK:
        codes = _read_json_list_locked(CODES_FILE)
        rec = next((c for c in codes if c.get("code") == cleaned), None)

    info = _build_active_code_info(rec, now) if rec is not None else None
    if cloud is not None and info is None:
        _cache_active_code(cloud.supabase_url, cleaned, None)
    return info


def redeem_code(code: str) -> dict[str, Any]:
    """Validate and redeem a 90-day RFPRO-XXXX-XXXX Pro Access Code."""
    cleaned = (code or "").strip().upper()
    if not _CODE_RE.match(cleaned):
        raise ValueError("Invalid code format. Expected RFPRO-XXXX-XXXX.")

    now = _utc_now()
    cloud = _get_cloud_storage()
    if cloud is not None:
        reached, rec = cloud.lookup_pro_code(cleaned)
        if reached and rec is not None:
            if not rec.get("active"):
                _cache_active_code(cloud.supabase_url, cleaned, None)
                raise ValueError("Access code not found or no longer active.")
            exp = _parse_iso(rec.get("expires_at"))
            if exp is None or exp <= now:
                _cache_active_code(cloud.supabase_url, cleaned, None)
                raise ValueError("This Pro Access Code has expired.")

            redeemed_at = rec.get("redeemed_at") or now.isoformat()
            redeem_count = int(rec.get("redeem_count", 0)) + 1
            cloud.mark_pro_code_redeemed(cleaned, redeemed_at, redeem_count)

            info = _build_active_code_info(rec, now)
            _cache_active_code(cloud.supabase_url, cleaned, info)
            days_left = info["days_remaining"] if info else max(1, int((exp - now).total_seconds() // 86400) + 1)
            return {
                "valid": True,
                "active_tier": "pro",
                "code": cleaned,
                "plan_type": rec.get("plan_type", "standard"),
                "expires_at": rec.get("expires_at"),
                "days_remaining": days_left,
                "message": f"Pro Plan unlocked! Valid for {days_left} days.",
            }

    with _STORE_LOCK:
        codes = _read_json_list_locked(CODES_FILE)
        rec = next((c for c in codes if c.get("code") == cleaned), None)
        if rec is None or not rec.get("active"):
            raise ValueError("Access code not found or no longer active.")
        exp = _parse_iso(rec.get("expires_at"))
        if exp is None or exp <= now:
            raise ValueError("This Pro Access Code has expired.")

        if not rec.get("redeemed_at"):
            rec["redeemed_at"] = now.isoformat()
        rec["redeem_count"] = int(rec.get("redeem_count", 0)) + 1
        _write_json_locked(CODES_FILE, codes)

    days_left = max(1, int((exp - now).total_seconds() // 86400) + 1)
    return {
        "valid": True,
        "active_tier": "pro",
        "code": cleaned,
        "plan_type": rec.get("plan_type", "standard"),
        "expires_at": rec.get("expires_at"),
        "days_remaining": days_left,
        "message": f"Pro Plan unlocked! Valid for {days_left} days.",
    }


# ---------------------------------------------------------------------------
# Persistent Pro Status & Cross-Device Restore (Supabase Source-of-Truth)
# ---------------------------------------------------------------------------


def _evaluate_code_record(rec: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Evaluate a single ``pro_codes`` record into a normalized status payload."""
    code_str = str(rec.get("code") or "").strip().upper() or None
    email_str = str(rec.get("email") or "").strip() or None
    expires_at_str = str(rec.get("expires_at") or "").strip() or None
    exp = _parse_iso(expires_at_str)

    if not rec.get("active"):
        return {
            "status": "revoked",
            "active_tier": "free",
            "pro_access": None,
            "code": code_str,
            "email": email_str,
            "expires_at": expires_at_str,
            "expired_on": None,
            "expired_message": None,
            "days_remaining": 0,
            "hours_remaining": 0,
            "is_provisional": False,
        }

    if exp is None or exp <= now:
        expired_on = exp.strftime("%Y-%m-%d") if exp is not None else now.strftime("%Y-%m-%d")
        return {
            "status": "expired",
            "active_tier": "free",
            "pro_access": None,
            "code": code_str,
            "email": email_str,
            "expires_at": expires_at_str,
            "expired_on": expired_on,
            "expired_message": f"Your 90-day Pro plan expired on {expired_on} — Renew",
            "days_remaining": 0,
            "hours_remaining": 0,
            "is_provisional": False,
        }

    info = _build_active_code_info(rec, now)
    is_provisional = bool(info["provisional"]) if info else False
    days_left = int(info["days_remaining"]) if info else max(1, int((exp - now).total_seconds() // 86400) + 1)
    hours_left = int(info["hours_remaining"]) if info else max(1, int(math.ceil((exp - now).total_seconds() / 3600.0)))
    return {
        "status": "provisional" if is_provisional else "active",
        "active_tier": "pro",
        "pro_access": info,
        "code": code_str,
        "email": email_str,
        "expires_at": expires_at_str,
        "expired_on": None,
        "expired_message": None,
        "days_remaining": days_left,
        "hours_remaining": hours_left,
        "is_provisional": is_provisional,
    }


def _select_best_code_record(records: list[dict[str, Any]], now: datetime) -> dict[str, Any] | None:
    """Pick the highest-priority code record for an email (active > provisional > expired > revoked)."""
    if not records:
        return None

    active_non_prov: list[tuple[datetime, dict[str, Any]]] = []
    active_prov: list[tuple[datetime, dict[str, Any]]] = []
    expired_recs: list[tuple[datetime, dict[str, Any]]] = []
    revoked_recs: list[tuple[str, dict[str, Any]]] = []

    for rec in records:
        exp = _parse_iso(rec.get("expires_at"))
        if not rec.get("active"):
            revoked_recs.append((str(rec.get("created_at") or ""), rec))
            continue
        if exp is not None and exp > now:
            rem = (exp - now).total_seconds()
            if _is_record_provisional(rec, rem):
                active_prov.append((exp, rec))
            else:
                active_non_prov.append((exp, rec))
        else:
            fallback_dt = exp or datetime(1970, 1, 1, tzinfo=timezone.utc)
            expired_recs.append((fallback_dt, rec))

    if active_non_prov:
        active_non_prov.sort(key=lambda item: item[0], reverse=True)
        return active_non_prov[0][1]
    if active_prov:
        active_prov.sort(key=lambda item: item[0], reverse=True)
        return active_prov[0][1]
    if expired_recs:
        expired_recs.sort(key=lambda item: item[0], reverse=True)
        return expired_recs[0][1]
    if revoked_recs:
        revoked_recs.sort(key=lambda item: item[0], reverse=True)
        return revoked_recs[0][1]
    return None


def _lookup_code_record_source_of_truth(cleaned_code: str, cloud: Any | None) -> dict[str, Any] | None:
    if cloud is not None:
        reached, rec = cloud.lookup_pro_code(cleaned_code)
        if reached and rec is not None:
            return rec
    with _STORE_LOCK:
        codes = _read_json_list_locked(CODES_FILE)
        return next((c for c in codes if str(c.get("code") or "").strip().upper() == cleaned_code), None)


def _lookup_email_records_source_of_truth(cleaned_email: str, cloud: Any | None) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    if cloud is not None and hasattr(cloud, "find_pro_codes_by_email"):
        remote_recs = cloud.find_pro_codes_by_email(cleaned_email) or []
        for rec in remote_recs:
            c_key = str(rec.get("code") or "").strip().upper()
            if c_key and c_key not in seen_codes:
                seen_codes.add(c_key)
                records.append(rec)
    with _STORE_LOCK:
        local_codes = _read_json_list_locked(CODES_FILE)
    for rec in local_codes:
        if str(rec.get("email") or "").strip().lower() != cleaned_email:
            continue
        c_key = str(rec.get("code") or "").strip().upper()
        if c_key and c_key not in seen_codes:
            seen_codes.add(c_key)
            records.append(rec)
    return records


def get_billing_status(code: str | None = None, email: str | None = None) -> dict[str, Any]:
    """Check persistent Pro status against Supabase ``pro_codes`` first, with local fallback."""
    now = _utc_now()
    cleaned_code = (code or "").strip().upper()
    cleaned_email = (email or "").strip().lower()
    cloud = _get_cloud_storage()

    code_eval: dict[str, Any] | None = None
    if cleaned_code and _CODE_RE.match(cleaned_code):
        code_rec = _lookup_code_record_source_of_truth(cleaned_code, cloud)
        if code_rec is not None:
            code_eval = _evaluate_code_record(code_rec, now)
            if code_eval["status"] in ("active", "provisional"):
                if cloud is not None:
                    _cache_active_code(cloud.supabase_url, cleaned_code, code_eval["pro_access"])
                return code_eval
            if cloud is not None:
                _cache_active_code(cloud.supabase_url, cleaned_code, None)

    if cleaned_email and _EMAIL_RE.match(cleaned_email):
        email_recs = _lookup_email_records_source_of_truth(cleaned_email, cloud)
        best_rec = _select_best_code_record(email_recs, now)
        if best_rec is not None:
            email_eval = _evaluate_code_record(best_rec, now)
            if email_eval["status"] in ("active", "provisional"):
                if cloud is not None and email_eval.get("code"):
                    _cache_active_code(cloud.supabase_url, str(email_eval["code"]), email_eval["pro_access"])
                return email_eval
            if code_eval is None:
                return email_eval

    if code_eval is not None:
        return code_eval

    return {
        "status": "free",
        "active_tier": "free",
        "pro_access": None,
        "code": None,
        "email": cleaned_email or None,
        "expires_at": None,
        "expired_on": None,
        "expired_message": None,
        "days_remaining": 0,
        "hours_remaining": 0,
        "is_provisional": False,
    }


def restore_pro_access(identifier: str) -> dict[str, Any]:
    """Restore Pro membership using either an ``RFPRO-XXXX-XXXX`` code or paid email address."""
    raw = (identifier or "").strip()
    if not raw:
        raise ValueError("Please enter your RFPRO-XXXX-XXXX access code or the email address used for payment.")
    if "\x00" in raw:
        raise ValueError("Input must not contain null bytes.")

    now = _utc_now()
    cloud = _get_cloud_storage()
    rec: dict[str, Any] | None = None

    upper_ident = raw.upper()
    lower_ident = raw.lower()
    if _CODE_RE.match(upper_ident):
        rec = _lookup_code_record_source_of_truth(upper_ident, cloud)
    elif _EMAIL_RE.match(lower_ident):
        recs = _lookup_email_records_source_of_truth(lower_ident, cloud)
        rec = _select_best_code_record(recs, now)
    else:
        raise ValueError("Enter a valid RFPRO-XXXX-XXXX access code or email address.")

    if rec is None:
        raise ValueError("No Pro membership found for that access code or email address.")

    evaluated = _evaluate_code_record(rec, now)
    status = evaluated["status"]

    if status == "revoked":
        raise ValueError("This Pro access code has been revoked and is no longer active.")

    if status == "expired":
        return {
            "restored": False,
            "status": "expired",
            "code": evaluated["code"],
            "email": evaluated["email"],
            "expires_at": evaluated["expires_at"],
            "expired_on": evaluated["expired_on"],
            "expired_message": evaluated["expired_message"],
        }

    is_provisional = bool(evaluated["is_provisional"])
    days_left = int(evaluated["days_remaining"])
    hours_left = int(evaluated["hours_remaining"])
    plan_type = str(rec.get("plan_type") or "standard")
    if cloud is not None and evaluated.get("code"):
        _cache_active_code(cloud.supabase_url, str(evaluated["code"]), evaluated["pro_access"])

    message = (
        f"Pro (24h Provisional) restored — {hours_left}h remaining while UPI verification completes."
        if is_provisional
        else f"Pro Plan restored! Valid for {days_left} days."
    )
    return {
        "restored": True,
        "status": status,
        "code": evaluated["code"],
        "email": evaluated["email"],
        "expires_at": evaluated["expires_at"],
        "days_remaining": days_left,
        "hours_remaining": hours_left,
        "is_provisional": is_provisional,
        "plan_type": plan_type,
        "message": message,
    }
