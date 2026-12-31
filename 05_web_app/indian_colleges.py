"""Offline Indian College Directory & Student Email Domain Verifier.

Zero external API keys, zero network calls on startup. Loads the curated offline
directory from ``05_web_app/data/indian_colleges.json`` covering 120+ major Indian
engineering, science, and RF/telecom research institutions (all 23 IITs, NITs,
IIITs, IISc, IISERs, BITS campuses, state/deemed universities, and SAMEER/DRDO/ISRO).

Provides:
- ``search_colleges(query: str, limit: int = 12) -> list[dict[str, Any]]``
- ``verify_student_email(email: str, college_name: str | None = None) -> dict[str, Any]``
- ``refresh_colleges_from_hipo(...)`` (optional on-demand helper, never called on startup)
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

WEB_APP_DIR = Path(__file__).resolve().parent
DATA_DIR = WEB_APP_DIR / "data"
COLLEGES_JSON_PATH = DATA_DIR / "indian_colleges.json"

HIPO_UNIVERSITIES_URL = (
    "https://raw.githubusercontent.com/Hipo/university-domains-list/"
    "master/world_universities_and_domains.json"
)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

_VERIFIED_ACADEMIC_SUFFIXES: tuple[str, ...] = (
    ".ac.in",
    ".edu.in",
    ".edu",
    ".res.in",
    ".ernet.in",
)

_PERSONAL_DOMAINS: frozenset[str] = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.co.in",
        "yahoo.in",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "icloud.com",
        "me.com",
        "proton.me",
        "protonmail.com",
        "rediffmail.com",
        "aol.com",
        "zoho.com",
        "yandex.com",
    }
)

_LOAD_LOCK = threading.Lock()
_CACHED_COLLEGES: list[dict[str, Any]] | None = None
_DOMAIN_INDEX: dict[str, dict[str, Any]] | None = None


def _normalize_college_entry(raw: dict[str, Any]) -> dict[str, Any]:
    name = str(raw.get("name") or "").strip()
    short_name = str(raw.get("short_name") or name).strip()
    raw_domains = raw.get("domains") or []
    domains: list[str] = []
    if isinstance(raw_domains, list):
        for dom in raw_domains:
            cleaned = str(dom or "").strip().lower().lstrip(".")
            if cleaned and cleaned not in domains:
                domains.append(cleaned)
    state = str(raw.get("state") or "India").strip()
    category = str(raw.get("category") or "University").strip()
    return {
        "name": name,
        "short_name": short_name,
        "domains": domains,
        "state": state,
        "category": category,
    }


def _load_colleges() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    global _CACHED_COLLEGES, _DOMAIN_INDEX
    with _LOAD_LOCK:
        if _CACHED_COLLEGES is not None and _DOMAIN_INDEX is not None:
            return _CACHED_COLLEGES, _DOMAIN_INDEX

        entries: list[dict[str, Any]] = []
        if COLLEGES_JSON_PATH.is_file():
            try:
                raw_list = json.loads(COLLEGES_JSON_PATH.read_text(encoding="utf-8"))
                if isinstance(raw_list, list):
                    for item in raw_list:
                        if isinstance(item, dict) and item.get("name"):
                            entries.append(_normalize_college_entry(item))
            except Exception:
                entries = []

        dom_index: dict[str, dict[str, Any]] = {}
        for entry in entries:
            for dom in entry["domains"]:
                dom_index.setdefault(dom, entry)

        _CACHED_COLLEGES = entries
        _DOMAIN_INDEX = dom_index
        return entries, dom_index


def clear_colleges_cache() -> None:
    """Clear the in-memory college directory cache (useful after refresh or in tests)."""
    global _CACHED_COLLEGES, _DOMAIN_INDEX
    with _LOAD_LOCK:
        _CACHED_COLLEGES = None
        _DOMAIN_INDEX = None


def _match_college_by_domain(domain: str, dom_index: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Match an email domain (including subdomains like ``ece.iitm.ac.in``) to a catalog entry."""
    dom = (domain or "").strip().lower().lstrip(".")
    if not dom:
        return None
    if dom in dom_index:
        return dom_index[dom]
    parts = dom.split(".")
    for idx in range(1, len(parts) - 1):
        parent = ".".join(parts[idx:])
        if parent in dom_index:
            return dom_index[parent]
    return None


def _match_college_by_name(college_name: str | None, colleges: list[dict[str, Any]]) -> dict[str, Any] | None:
    cleaned = (college_name or "").strip().lower()
    if not cleaned:
        return None
    for item in colleges:
        if item["name"].lower() == cleaned or item["short_name"].lower() == cleaned:
            return item
    for item in colleges:
        if cleaned in item["short_name"].lower() or cleaned in item["name"].lower():
            return item
    return None


def search_colleges(query: str, limit: int = 12) -> list[dict[str, Any]]:
    """Search offline Indian colleges by name, short name, domain, state, or category."""
    colleges, _ = _load_colleges()
    safe_limit = max(1, min(int(limit or 12), 50))
    q = (query or "").strip().lower()
    if not q:
        return [dict(item) for item in colleges[:safe_limit]]

    tokens = [tok for tok in re.split(r"[\s,.\-_/()]+", q) if tok]
    scored: list[tuple[int, int, dict[str, Any]]] = []

    for idx, item in enumerate(colleges):
        name_l = item["name"].lower()
        short_l = item["short_name"].lower()
        state_l = item["state"].lower()
        cat_l = item["category"].lower()
        domains_l = " ".join(item["domains"])
        haystack = f"{short_l} {name_l} {domains_l} {state_l} {cat_l}"

        score = 0
        if short_l == q or name_l == q:
            score = 100
        elif short_l.startswith(q):
            score = 90
        elif name_l.startswith(q):
            score = 82
        elif any(d == q or d.startswith(q) for d in item["domains"]):
            score = 80
        elif q in short_l:
            score = 72
        elif q in name_l:
            score = 64
        elif q in domains_l:
            score = 56
        elif q in state_l or q in cat_l:
            score = 45
        elif tokens and all(tok in haystack for tok in tokens):
            score = 50
            if all(tok in short_l or tok in name_l for tok in tokens):
                score = 60

        if score > 0:
            scored.append((score, -idx, item))

    scored.sort(key=lambda tup: (tup[0], tup[1]), reverse=True)
    return [dict(tup[2]) for tup in scored[:safe_limit]]


def verify_student_email(email: str, college_name: str | None = None) -> dict[str, Any]:
    """Verify student email domain against academic TLDs and the Indian college catalog.

    Recognizes ``.ac.in``, ``.edu.in``, ``.edu``, ``.res.in``, ``.ernet.in``, and
    matched institution domains. Gmail/personal emails from smaller colleges remain
    allowed with ``allowed_with_id_proof=True``, ``requires_id_proof=True``, and
    ``badge="Manual ID Review"``.
    """
    cleaned_email = (email or "").strip().lower()
    cleaned_college = (college_name or "").strip()

    if not cleaned_email or not _EMAIL_RE.match(cleaned_email):
        return {
            "valid_format": False,
            "email": cleaned_email,
            "domain": "",
            "verified_domain": False,
            "matched_college": None,
            "badge": "Invalid Email",
            "requires_id_proof": True,
            "allowed_with_id_proof": False,
            "message": "Please enter a valid email address.",
        }

    domain = cleaned_email.split("@", 1)[1]
    colleges, dom_index = _load_colleges()

    matched_entry = _match_college_by_domain(domain, dom_index)
    is_academic_suffix = any(domain.endswith(sfx) for sfx in _VERIFIED_ACADEMIC_SUFFIXES)
    is_personal = domain in _PERSONAL_DOMAINS
    verified_domain = (matched_entry is not None) or (is_academic_suffix and not is_personal)

    matched_college_name: str | None = None
    if matched_entry is not None:
        matched_college_name = matched_entry["name"]
    elif cleaned_college:
        by_name = _match_college_by_name(cleaned_college, colleges)
        matched_college_name = by_name["name"] if by_name is not None else cleaned_college

    if verified_domain:
        if matched_entry is not None:
            msg = f"Verified College Domain ({domain}) — {matched_entry['short_name']} recognized."
        else:
            msg = f"Verified College Domain ({domain}) — academic/research domain recognized."
        return {
            "valid_format": True,
            "email": cleaned_email,
            "domain": domain,
            "verified_domain": True,
            "matched_college": matched_college_name,
            "badge": "Verified College Domain",
            "requires_id_proof": False,
            "allowed_with_id_proof": True,
            "message": msg,
        }

    if is_personal:
        msg = (
            f"Personal email ({domain}) — allowed for ₹49 Student Plan. "
            "Upload your College ID Card or Fee Receipt for manual review."
        )
    else:
        msg = (
            f"Unlisted college/custom domain ({domain}) — allowed for ₹49 Student Plan. "
            "Upload your College ID Card or Fee Receipt for manual review."
        )

    return {
        "valid_format": True,
        "email": cleaned_email,
        "domain": domain,
        "verified_domain": False,
        "matched_college": matched_college_name,
        "badge": "Manual ID Review",
        "requires_id_proof": True,
        "allowed_with_id_proof": True,
        "message": msg,
    }


def refresh_colleges_from_hipo(*, save: bool = False, timeout: float = 20.0) -> list[dict[str, Any]]:
    """Optional helper: fetch Hipo/university-domains-list filtered to India.

    Never called on startup or import. Merges new Indian institutions into the
    curated list (preserving curated short names, states, and research centers).
    """
    import httpx

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(HIPO_UNIVERSITIES_URL)
        resp.raise_for_status()
        payload = resp.json()

    if not isinstance(payload, list):
        raise ValueError("Unexpected payload from Hipo university-domains-list.")

    existing, dom_index = _load_colleges()
    merged = [dict(item) for item in existing]
    seen_names = {item["name"].lower() for item in merged}
    seen_domains = set(dom_index.keys())

    for row in payload:
        if not isinstance(row, dict):
            continue
        if str(row.get("country") or "").strip().lower() != "india":
            continue
        name = str(row.get("name") or "").strip()
        if not name or name.lower() in seen_names:
            continue
        raw_domains = row.get("domains") or []
        domains = [
            str(d).strip().lower().lstrip(".")
            for d in raw_domains
            if isinstance(d, str) and str(d).strip()
        ]
        if any(d in seen_domains for d in domains):
            continue
        state = str(row.get("state-province") or "India").strip() or "India"
        entry = {
            "name": name,
            "short_name": name,
            "domains": domains,
            "state": state,
            "category": "University",
        }
        merged.append(entry)
        seen_names.add(name.lower())
        seen_domains.update(domains)

    if save:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        COLLEGES_JSON_PATH.write_text(
            json.dumps(merged, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        clear_colleges_cache()

    return merged


__all__ = [
    "COLLEGES_JSON_PATH",
    "search_colleges",
    "verify_student_email",
    "refresh_colleges_from_hipo",
    "clear_colleges_cache",
]
