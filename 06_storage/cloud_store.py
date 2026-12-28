"""Supabase Storage + Clean Local Fallback for RF & Telecom Concept Studio.

Reads ``SUPABASE_URL``, ``SUPABASE_KEY``, and ``SUPABASE_BUCKET`` (default
``rf-studio-bundles``) from ``<project_root>/.env`` or environment variables. Uses the
Supabase Storage REST API via ``httpx`` when configured, and falls back transparently to
local disk storage under ``local_root`` whenever credentials are unset or network calls fail.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
DEFAULT_BUCKET = "rf-studio-bundles"

_PLACEHOLDER_VALUES = frozenset(
    {
        "",
        "your_supabase_url_here",
        "your_supabase_key_here",
        "your-supabase-url",
        "your-supabase-key",
        "changeme",
        "replace_me",
        "none",
        "null",
    }
)

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _load_env_file() -> None:
    """Load <project_root>/.env without overwriting explicit environment variables."""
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


def _clean_env(name: str) -> str:
    raw = (os.environ.get(name) or "").strip()
    if raw.lower() in _PLACEHOLDER_VALUES:
        return ""
    return raw


def _validate_segment(value: str, label: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned or not _SAFE_SEGMENT_RE.match(cleaned):
        raise ValueError(f"Invalid {label}: {value!r}")
    return cleaned


class StudioStorage:
    """Hybrid Supabase Storage + local filesystem bundle store."""

    def __init__(self, local_root: Path | str) -> None:
        self.local_root = Path(local_root).resolve()
        self.local_root.mkdir(parents=True, exist_ok=True)

        _load_env_file()
        raw_url = _clean_env("SUPABASE_URL").rstrip("/")
        raw_key = _clean_env("SUPABASE_KEY")
        raw_bucket = _clean_env("SUPABASE_BUCKET") or DEFAULT_BUCKET

        self.supabase_url = raw_url if raw_url.startswith(("http://", "https://")) else ""
        self.supabase_key = raw_key
        self.bucket = raw_bucket
        self.configured = bool(self.supabase_url and self.supabase_key)

    def get_status(self) -> dict[str, Any]:
        """Return active storage backend configuration status."""
        return {
            "backend": "supabase" if self.configured else "local",
            "configured": self.configured,
            "bucket": self.bucket,
            "local_root": str(self.local_root),
        }

    def _bundle_dir(self, slug: str, *, create: bool = True) -> Path:
        safe_slug = _validate_segment(slug, "slug")
        bundle_dir = (self.local_root / safe_slug).resolve()
        if bundle_dir.parent != self.local_root:
            raise ValueError(f"Invalid slug path traversal: {slug!r}")
        if create:
            bundle_dir.mkdir(parents=True, exist_ok=True)
        return bundle_dir

    def _local_file_path(self, slug: str, filename: str, *, create: bool = True) -> Path:
        safe_name = _validate_segment(filename, "filename")
        bundle_dir = self._bundle_dir(slug, create=create)
        target = (bundle_dir / safe_name).resolve()
        if target.parent != bundle_dir:
            raise ValueError(f"Invalid filename path traversal: {filename!r}")
        return target

    def _auth_headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.supabase_key}",
            "apikey": self.supabase_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def _upload_bytes_remote(
        self,
        object_path: str,
        payload: bytes,
        content_type: str,
    ) -> str | None:
        if not self.configured:
            return None
        try:
            import httpx

            upload_url = f"{self.supabase_url}/storage/v1/object/{self.bucket}/{object_path}"
            headers = self._auth_headers(content_type)
            headers["x-upsert"] = "true"
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(upload_url, headers=headers, content=payload)
                if 200 <= resp.status_code < 300:
                    return f"{self.supabase_url}/storage/v1/object/public/{self.bucket}/{object_path}"
        except Exception:
            return None
        return None

    def _download_bytes_remote(self, object_path: str) -> bytes | None:
        if not self.configured:
            return None
        try:
            import httpx

            endpoints = (
                f"{self.supabase_url}/storage/v1/object/authenticated/{self.bucket}/{object_path}",
                f"{self.supabase_url}/storage/v1/object/{self.bucket}/{object_path}",
            )
            headers = self._auth_headers()
            with httpx.Client(timeout=20.0) as client:
                for url in endpoints:
                    resp = client.get(url, headers=headers)
                    if resp.status_code == 200:
                        return resp.content
        except Exception:
            return None
        return None

    def save_json(self, slug: str, filename: str, data: Any) -> Path:
        """Persist JSON locally and best-effort sync to Supabase Storage if configured."""
        local_path = self._local_file_path(slug, filename)
        serialized = json.dumps(data, indent=2, ensure_ascii=False)
        local_path.write_text(serialized, encoding="utf-8")

        if self.configured:
            object_path = f"{local_path.parent.name}/{local_path.name}"
            self._upload_bytes_remote(
                object_path,
                serialized.encode("utf-8"),
                "application/json",
            )
        return local_path

    def load_json(self, slug: str, filename: str) -> Any | None:
        """Load JSON from local disk, falling back to Supabase Storage when missing locally."""
        local_path = self._local_file_path(slug, filename, create=False)
        if local_path.is_file():
            try:
                return json.loads(local_path.read_text(encoding="utf-8"))
            except Exception:
                return None

        if self.configured:
            object_path = f"{local_path.parent.name}/{local_path.name}"
            raw_bytes = self._download_bytes_remote(object_path)
            if raw_bytes:
                try:
                    parsed = json.loads(raw_bytes.decode("utf-8"))
                    local_path.parent.mkdir(parents=True, exist_ok=True)
                    local_path.write_bytes(raw_bytes)
                    return parsed
                except Exception:
                    return None
        return None

    def sync_file(
        self,
        slug: str,
        file_path: Path | str,
        content_type: str = "application/octet-stream",
    ) -> dict[str, Any]:
        """Ensure file exists under the local bundle directory and sync to Supabase if configured."""
        src = Path(file_path).resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Cannot sync missing file: {src}")

        dest = self._local_file_path(slug, src.name)
        if src != dest:
            shutil.copy2(src, dest)

        remote_url: str | None = None
        synced = False
        if self.configured:
            object_path = f"{dest.parent.name}/{dest.name}"
            remote_url = self._upload_bytes_remote(
                object_path,
                dest.read_bytes(),
                content_type or "application/octet-stream",
            )
            synced = remote_url is not None

        return {
            "local_path": str(dest),
            "remote_url": remote_url,
            "synced": synced,
        }

    def list_saved_slugs(self) -> list[str]:
        """Return sorted list of saved bundle slugs from local storage (merged with Supabase if configured)."""
        slugs: set[str] = set()
        if self.local_root.is_dir():
            for entry in self.local_root.iterdir():
                if not entry.is_dir() or entry.name.startswith((".", "_")):
                    continue
                if any(child.is_file() for child in entry.iterdir()):
                    slugs.add(entry.name)

        if self.configured:
            try:
                import httpx

                list_url = f"{self.supabase_url}/storage/v1/object/list/{self.bucket}"
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(
                        list_url,
                        headers=self._auth_headers("application/json"),
                        json={"prefix": "", "limit": 200, "offset": 0},
                    )
                    if 200 <= resp.status_code < 300:
                        items = resp.json()
                        if isinstance(items, list):
                            for item in items:
                                name = (item.get("name") or "").strip("/")
                                if name and _SAFE_SEGMENT_RE.match(name) and not name.startswith((".", "_")):
                                    slugs.add(name)
            except Exception:
                pass

        return sorted(slugs)


__all__ = ["DEFAULT_BUCKET", "StudioStorage"]
