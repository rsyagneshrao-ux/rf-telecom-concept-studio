"""Privacy-friendly website visitor & Free/Pro user analytics for AetherOwl Studio.

Logs ``page_view``, ``chat_free``, and ``chat_pro`` events non-blockingly into
Supabase ``public.site_events`` (or local ``outputs/_analytics/site_events.jsonl``
when Supabase is not configured) without ever storing raw IP addresses.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = PROJECT_ROOT / "outputs" / "_analytics"
EVENTS_FILE = ANALYTICS_DIR / "site_events.jsonl"
DEDUP_TTL_SECONDS = 1800.0  # 30 minutes

logger = logging.getLogger("rf_studio.analytics")

_ANALYTICS_LOCK = threading.Lock()
_PAGE_VIEW_DEDUP: dict[str, float] = {}

auth_mod = importlib.import_module("05_web_app.auth")
billing_store = importlib.import_module("05_web_app.billing_store")
cloud_mod = importlib.import_module("06_storage.cloud_store")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_utc_prefix() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _get_cloud_storage() -> Any | None:
    try:
        if (os.getenv("SUPABASE_URL") or "").strip() and (os.getenv("SUPABASE_KEY") or "").strip():
            storage = cloud_mod.StudioStorage(PROJECT_ROOT / "outputs")
            if storage.configured:
                return storage
    except Exception:
        pass
    return None


def clear_analytics_state() -> None:
    """Clear in-memory page_view deduplication cache (used in tests)."""
    with _ANALYTICS_LOCK:
        _PAGE_VIEW_DEDUP.clear()


def compute_visitor_hash(request: Any) -> str:
    """Compute a short daily SHA-256 hash of (client IP + User-Agent + salt); never stores raw IPs."""
    ip = "unknown"
    ua = ""
    try:
        headers = getattr(request, "headers", None)
        if headers is not None:
            xff = str(headers.get("x-forwarded-for") or "").strip()
            if xff:
                ip = xff.split(",")[0].strip() or "unknown"
            else:
                client = getattr(request, "client", None)
                if client and getattr(client, "host", None):
                    ip = str(client.host).strip() or "unknown"
            ua = str(headers.get("user-agent") or "").strip()
        else:
            client = getattr(request, "client", None)
            if client and getattr(client, "host", None):
                ip = str(client.host).strip() or "unknown"
    except Exception:
        pass

    day = _today_utc_prefix()
    try:
        salt = auth_mod._get_signing_secret().hex()[:16]
    except Exception:
        salt = "aetherowl-daily"
    raw = f"{day}|{ip}|{ua}|{salt}".encode("utf-8", errors="ignore")
    return hashlib.sha256(raw).hexdigest()[:16]


def _append_local_event(record: dict[str, Any]) -> None:
    with _ANALYTICS_LOCK:
        ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
        with EVENTS_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _load_local_events(limit: int = 5000) -> list[dict[str, Any]]:
    if not EVENTS_FILE.is_file():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with _ANALYTICS_LOCK:
            lines = EVENTS_FILE.read_text(encoding="utf-8").splitlines()
        for line in lines[-limit:]:
            line_s = line.strip()
            if not line_s:
                continue
            try:
                obj = json.loads(line_s)
                if isinstance(obj, dict):
                    rows.append(obj)
            except Exception:
                continue
    except Exception:
        return []
    rows.reverse()
    return rows


def _persist_event_worker(event_type: str, visitor_hash: str, plan_tier: str, path: str) -> None:
    try:
        storage = _get_cloud_storage()
        if storage is not None:
            ok = storage.insert_site_event(
                event_type=event_type,
                visitor_hash=visitor_hash,
                plan_tier=plan_tier,
                path=path,
            )
            if ok:
                return
        _append_local_event(
            {
                "event_type": event_type,
                "visitor_hash": visitor_hash,
                "plan_tier": plan_tier,
                "path": path,
                "created_at": _utc_now_iso(),
            }
        )
    except Exception as exc:
        logger.debug("Analytics background write skipped: %s", exc)


def track_event_async(
    event_type: str,
    request: Any,
    *,
    plan_tier: str = "free",
    path: str | None = None,
) -> None:
    """Log an analytics event asynchronously; never blocks or raises into user requests."""
    try:
        clean_type = str(event_type or "").strip()[:64] or "page_view"
        clean_tier = "pro" if str(plan_tier or "").strip().lower() == "pro" else "free"
        resolved_path = str(path or "/").strip()[:256] or "/"
        visitor_hash = compute_visitor_hash(request)

        if clean_type == "page_view":
            now_mono = time.monotonic()
            with _ANALYTICS_LOCK:
                last_seen = _PAGE_VIEW_DEDUP.get(visitor_hash)
                if last_seen is not None and (now_mono - last_seen) < DEDUP_TTL_SECONDS:
                    return
                _PAGE_VIEW_DEDUP[visitor_hash] = now_mono
                if len(_PAGE_VIEW_DEDUP) > 10000:
                    cutoff = now_mono - DEDUP_TTL_SECONDS
                    stale = [k for k, ts in _PAGE_VIEW_DEDUP.items() if ts < cutoff]
                    for k in stale:
                        _PAGE_VIEW_DEDUP.pop(k, None)

        t = threading.Thread(
            target=_persist_event_worker,
            args=(clean_type, visitor_hash, clean_tier, resolved_path),
            daemon=True,
        )
        t.start()
    except Exception as exc:
        logger.debug("track_event_async skipped: %s", exc)


def get_admin_analytics() -> dict[str, Any]:
    """Return live KPI metrics + registered users list (without password_hash) for /admin."""
    storage = _get_cloud_storage()
    source = "local"

    events: list[dict[str, Any]] | None = None
    if storage is not None:
        events = storage.list_site_events(limit=5000)
        if events is not None:
            source = "supabase"
    if events is None:
        events = _load_local_events(limit=5000)

    users_raw: list[dict[str, Any]] | None = None
    if storage is not None:
        users_raw = storage.list_users(limit=500, include_password_hash=False)
        if users_raw is not None:
            source = "supabase"
    if users_raw is None:
        users_raw = auth_mod._load_local_users()

    today_prefix = _today_utc_prefix()
    visitors_all: set[str] = set()
    visitors_today: set[str] = set()
    page_views_all = 0
    page_views_today = 0
    free_chats_all = 0
    free_chats_today = 0
    pro_runs_all = 0
    pro_runs_today = 0

    for ev in events:
        if not isinstance(ev, dict):
            continue
        ev_type = str(ev.get("event_type") or "").strip().lower()
        vhash = str(ev.get("visitor_hash") or "").strip()
        created = str(ev.get("created_at") or "").strip()
        is_today = created.startswith(today_prefix)

        if vhash:
            visitors_all.add(vhash)
            if is_today:
                visitors_today.add(vhash)

        if ev_type == "page_view":
            page_views_all += 1
            if is_today:
                page_views_today += 1
        elif ev_type == "chat_free":
            free_chats_all += 1
            if is_today:
                free_chats_today += 1
        elif ev_type == "chat_pro":
            pro_runs_all += 1
            if is_today:
                pro_runs_today += 1

    registered_users: list[dict[str, Any]] = []
    free_users_count = 0
    pro_users_count = 0

    for u in users_raw:
        if not isinstance(u, dict):
            continue
        email = str(u.get("email") or "").strip().lower()
        full_name = str(u.get("full_name") or u.get("name") or "").strip()
        plan_tier = "pro" if str(u.get("plan_tier") or "").strip().lower() == "pro" else "free"
        pro_expires_at = str(u.get("pro_expires_at") or "").strip() or None

        # Check live pro_codes status if user row doesn't already say pro (e.g. strict 4-col users table)
        if plan_tier != "pro" and email:
            try:
                bstat = billing_store.get_billing_status(code=u.get("pro_code"), email=email)
                if bstat.get("status") in ("active", "provisional"):
                    plan_tier = "pro"
                    pro_expires_at = bstat.get("expires_at") or pro_expires_at
            except Exception:
                pass

        if plan_tier == "pro":
            pro_users_count += 1
        else:
            free_users_count += 1

        registered_users.append(
            {
                "full_name": full_name,
                "email": email,
                "plan_tier": plan_tier,
                "pro_expires_at": pro_expires_at,
                "created_at": str(u.get("created_at") or "").strip(),
            }
        )

    registered_users.sort(key=lambda r: r.get("created_at") or "", reverse=True)

    return {
        "source": source,
        "generated_at": _utc_now_iso(),
        "unique_visitors_today": len(visitors_today),
        "unique_visitors_all_time": len(visitors_all),
        "page_views_today": page_views_today,
        "page_views_all_time": page_views_all,
        "registered_users_total": len(registered_users),
        "registered_free_users": free_users_count,
        "active_pro_users": pro_users_count,
        "chats_today": free_chats_today + pro_runs_today,
        "chats_all_time": free_chats_all + pro_runs_all,
        "free_chats_today": free_chats_today,
        "free_chats_all_time": free_chats_all,
        "pro_skill_runs_today": pro_runs_today,
        "pro_skill_runs_all_time": pro_runs_all,
        "registered_users": registered_users,
    }
