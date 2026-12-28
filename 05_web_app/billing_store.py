"""Direct UPI QR generation, Student verification submissions, Admin auth, and 90-day Pro Access Codes.

All persistent state is stored under ``outputs/_billing/`` (automatically excluded by ``.gitignore``).
Never hardcodes ``OWNER_UPI_ID`` or ``ADMIN_PASSWORD`` — both are read dynamically from the environment.
"""

from __future__ import annotations

import hmac
import io
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .plans import PRO_DURATION_DAYS, PRO_STANDARD_PRICE_INR, PRO_STUDENT_PRICE_INR

WEB_APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = WEB_APP_DIR.parent
ENV_PATH = PROJECT_ROOT / ".env"
BILLING_DIR = PROJECT_ROOT / "outputs" / "_billing"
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
    is_institutional = is_academic_suffix or (not is_personal and ("college" in domain or "univ" in domain or "iit" in domain or "nit" in domain or "iiit" in domain))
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
) -> dict[str, Any]:
    """Validate and record a direct UPI payment submission (Standard ₹299 or Student ₹49)."""
    norm_plan = normalize_plan_type(plan_type)
    email_clean = (email or "").strip()
    email_check = validate_college_email(email_clean)
    if not email_check["valid"]:
        raise ValueError(email_check["note"])

    utr_clean = re.sub(r"\s+", "", (utr or "").strip())
    if not _UTR_RE.match(utr_clean):
        raise ValueError("Please enter a valid 12-digit UPI UTR / Transaction Reference ID.")

    amount_inr = PRO_STUDENT_PRICE_INR if norm_plan == "student" else PRO_STANDARD_PRICE_INR
    submission_id = f"sub_{uuid.uuid4().hex[:12]}"

    saved_proof_name: str | None = None
    proof_mime: str | None = None
    proof_size = 0

    if norm_plan == "student":
        if not proof_bytes:
            raise ValueError(
                "College Student plan (₹49) requires uploading your College ID Card or Fee Receipt (.jpg, .png, or .pdf, max 5 MB)."
            )
        ext, mime = _detect_proof_ext(proof_filename, proof_bytes)
        _ensure_dirs()
        saved_proof_name = f"{submission_id}{ext}"
        (PROOFS_DIR / saved_proof_name).write_bytes(proof_bytes)
        proof_mime = mime
        proof_size = len(proof_bytes)
    elif proof_bytes:
        # Optional proof attached on standard plan — validate & store cleanly
        ext, mime = _detect_proof_ext(proof_filename, proof_bytes)
        _ensure_dirs()
        saved_proof_name = f"{submission_id}{ext}"
        (PROOFS_DIR / saved_proof_name).write_bytes(proof_bytes)
        proof_mime = mime
        proof_size = len(proof_bytes)

    record: dict[str, Any] = {
        "submission_id": submission_id,
        "status": "pending",
        "plan_type": norm_plan,
        "amount_inr": amount_inr,
        "email": email_clean,
        "email_domain": email_check["domain"],
        "is_college_email": email_check["is_college_email"],
        "email_note": email_check["note"],
        "utr": utr_clean,
        "proof_stored_name": saved_proof_name,
        "proof_original_name": (proof_filename or "").strip() or saved_proof_name,
        "proof_mime": proof_mime,
        "proof_size_bytes": proof_size,
        "access_code": None,
        "reject_reason": "",
        "created_at": _utc_now_iso(),
        "reviewed_at": None,
    }

    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        submissions.insert(0, record)
        _write_json_locked(SUBMISSIONS_FILE, submissions)

    return {
        "status": "submitted",
        "submission_id": submission_id,
        "plan_type": norm_plan,
        "amount_inr": amount_inr,
        "email": email_clean,
        "is_college_email": email_check["is_college_email"],
        "email_note": email_check["note"],
        "utr": utr_clean,
        "proof_uploaded": bool(saved_proof_name),
        "message": (
            "Payment verification submitted! Once approved in the owner panel, "
            "you will receive your 90-day RFPRO access code by email."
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

def _mint_unique_code_locked(existing_codes: list[dict[str, Any]]) -> str:
    used = {c.get("code") for c in existing_codes}
    for _ in range(64):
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
    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        codes = _read_json_list_locked(CODES_FILE)

    pending_count = sum(1 for s in submissions if s.get("status") == "pending")
    approved_count = sum(1 for s in submissions if s.get("status") == "approved")
    upi_id, upi_configured = get_owner_upi_id()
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
    }


def get_proof_file(submission_id: str) -> tuple[Path, str]:
    if not submission_id or not _SAFE_ID_RE.match(submission_id):
        raise FileNotFoundError("Invalid submission ID.")
    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        target = next((s for s in submissions if s.get("submission_id") == submission_id), None)
    if target is None or not target.get("proof_stored_name"):
        raise FileNotFoundError("No uploaded proof file found for this submission.")

    stored = str(target["proof_stored_name"])
    proof_path = (PROOFS_DIR / stored).resolve()
    if proof_path.parent != PROOFS_DIR.resolve() or not proof_path.is_file():
        raise FileNotFoundError("Proof file is missing on disk.")
    mime = target.get("proof_mime") or ALLOWED_PROOF_EXTS.get(proof_path.suffix.lower(), "application/octet-stream")
    return proof_path, mime


def approve_submission(submission_id: str) -> dict[str, Any]:
    """Approve a pending submission and mint a unique 90-day RFPRO-XXXX-XXXX code."""
    if not submission_id or not _SAFE_ID_RE.match(submission_id):
        raise ValueError("Invalid submission ID.")

    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        codes = _read_json_list_locked(CODES_FILE)

        target = next((s for s in submissions if s.get("submission_id") == submission_id), None)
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

        code_rec = _create_code_record_locked(
            codes,
            plan_type=target.get("plan_type", "standard"),
            email=target.get("email", ""),
            submission_id=submission_id,
            note=f"Approved UTR {target.get('utr', '')}",
        )
        target["status"] = "approved"
        target["access_code"] = code_rec["code"]
        target["reviewed_at"] = _utc_now_iso()
        target["reject_reason"] = ""

        _write_json_locked(SUBMISSIONS_FILE, submissions)
        _write_json_locked(CODES_FILE, codes)

    return {
        "status": "approved",
        "already_approved": False,
        "submission": target,
        "access_code": code_rec["code"],
        "code_record": code_rec,
    }


def reject_submission(submission_id: str, reason: str = "") -> dict[str, Any]:
    if not submission_id or not _SAFE_ID_RE.match(submission_id):
        raise ValueError("Invalid submission ID.")

    with _STORE_LOCK:
        submissions = _read_json_list_locked(SUBMISSIONS_FILE)
        target = next((s for s in submissions if s.get("submission_id") == submission_id), None)
        if target is None:
            raise LookupError(f"Submission {submission_id!r} not found.")
        target["status"] = "rejected"
        target["reject_reason"] = (reason or "").strip()
        target["reviewed_at"] = _utc_now_iso()
        _write_json_locked(SUBMISSIONS_FILE, submissions)

    return {"status": "rejected", "submission": target}


def generate_owner_code(note: str = "Owner Pro Access", email: str = "", plan_type: str = "owner") -> dict[str, Any]:
    """Generate a standalone 90-day RFPRO-XXXX-XXXX code directly from /admin."""
    with _STORE_LOCK:
        codes = _read_json_list_locked(CODES_FILE)
        rec = _create_code_record_locked(
            codes,
            plan_type=plan_type,
            email=(email or "").strip(),
            submission_id=None,
            note=(note or "Owner generated").strip(),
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

    with _STORE_LOCK:
        codes = _read_json_list_locked(CODES_FILE)
        rec = next((c for c in codes if c.get("code") == cleaned), None)

    if rec is None or not rec.get("active"):
        return None

    exp = _parse_iso(rec.get("expires_at"))
    now = _utc_now()
    if exp is None or exp <= now:
        return None

    days_left = max(1, int((exp - now).total_seconds() // 86400) + 1)
    return {
        "code": cleaned,
        "plan_type": rec.get("plan_type", "standard"),
        "email": rec.get("email", ""),
        "expires_at": rec.get("expires_at"),
        "days_remaining": days_left,
    }


def redeem_code(code: str) -> dict[str, Any]:
    """Validate and redeem a 90-day RFPRO-XXXX-XXXX Pro Access Code."""
    cleaned = (code or "").strip().upper()
    if not _CODE_RE.match(cleaned):
        raise ValueError("Invalid code format. Expected RFPRO-XXXX-XXXX.")

    now = _utc_now()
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
