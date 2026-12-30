"""Thread-safe daily rate limiter for the Free tier (bypassed on Pro & BYOK)."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

from .plans import get_free_daily_limit


MAX_CLIENT_ENTRIES = 10000


class DailyRateLimiter:
    """In-memory, thread-safe per-client daily quota tracker."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[tuple[str, str], int] = {}

    @staticmethod
    def _today_utc() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    @staticmethod
    def _normalize_client_key(client_key: str | None) -> str:
        cleaned = (client_key or "anonymous").strip()
        if not cleaned:
            return "anonymous"
        return cleaned[:128]

    def _prune_stale_locked(self, today: str) -> None:
        stale = [k for k in self._counts if k[1] != today]
        for k in stale:
            del self._counts[k]
        if len(self._counts) > MAX_CLIENT_ENTRIES:
            overflow = len(self._counts) - MAX_CLIENT_ENTRIES
            for k in list(self._counts.keys())[:overflow]:
                del self._counts[k]

    def peek_usage(self, client_key: str, tier_id: str, has_byok: bool = False) -> dict[str, Any]:
        """Inspect current quota status without consuming a unit."""
        if tier_id == "pro":
            return {
                "allowed": True,
                "bypassed": True,
                "reason": "pro_plan",
                "limit": None,
                "used": 0,
                "remaining": None,
            }
        if has_byok:
            return {
                "allowed": True,
                "bypassed": True,
                "reason": "byok",
                "limit": None,
                "used": 0,
                "remaining": None,
            }

        limit = get_free_daily_limit()
        today = self._today_utc()
        key = (self._normalize_client_key(client_key), today)
        with self._lock:
            self._prune_stale_locked(today)
            used = self._counts.get(key, 0)
        remaining = max(0, limit - used)
        return {
            "allowed": used < limit,
            "bypassed": False,
            "reason": "free_daily_quota",
            "limit": limit,
            "used": used,
            "remaining": remaining,
        }

    def check_and_consume(self, client_key: str, tier_id: str, has_byok: bool = False) -> dict[str, Any]:
        """Atomically check quota and consume 1 request on Free tier without BYOK."""
        if tier_id == "pro":
            return {
                "allowed": True,
                "bypassed": True,
                "reason": "pro_plan",
                "limit": None,
                "used": 0,
                "remaining": None,
            }
        if has_byok:
            return {
                "allowed": True,
                "bypassed": True,
                "reason": "byok",
                "limit": None,
                "used": 0,
                "remaining": None,
            }

        limit = get_free_daily_limit()
        today = self._today_utc()
        key = (self._normalize_client_key(client_key), today)
        with self._lock:
            self._prune_stale_locked(today)
            used = self._counts.get(key, 0)
            if used >= limit:
                return {
                    "allowed": False,
                    "bypassed": False,
                    "reason": "free_daily_limit_exceeded",
                    "limit": limit,
                    "used": used,
                    "remaining": 0,
                }
            used += 1
            self._counts[key] = used
            return {
                "allowed": True,
                "bypassed": False,
                "reason": "free_daily_quota",
                "limit": limit,
                "used": used,
                "remaining": max(0, limit - used),
            }

    def reset_for_client(self, client_key: str) -> None:
        today = self._today_utc()
        norm_key = self._normalize_client_key(client_key)
        with self._lock:
            self._counts.pop((norm_key, today), None)


rate_limiter = DailyRateLimiter()
