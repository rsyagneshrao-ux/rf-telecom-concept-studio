"""Supabase Postgres REST + Storage + Clean Local Fallback for RF & Telecom Concept Studio.

Reads ``SUPABASE_URL``, ``SUPABASE_KEY``, ``SUPABASE_BUCKET`` (default ``rf-artifacts``),
and ``SUPABASE_PROOFS_BUCKET`` (default ``student-proofs``) from ``<project_root>/.env``
or environment variables. Uses ``httpx`` to talk directly to Supabase PostgREST
(``/rest/v1/``) and Supabase Storage (``/storage/v1/``) for:
- ``payment_requests`` & ``pro_codes`` tables + private ``student-proofs`` bucket
- ``study_concepts`` table + public ``rf-artifacts`` bucket

Falls back transparently to local disk storage under ``local_root`` whenever
``SUPABASE_URL`` or ``SUPABASE_KEY`` is unset or network calls fail.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
DEFAULT_BUCKET = "rf-artifacts"
DEFAULT_PROOFS_BUCKET = "student-proofs"

logger = logging.getLogger(__name__)

_PLACEHOLDER_VALUES = frozenset(
    {
        "",
        "your_supabase_url_here",
        "your_supabase_key_here",
        "your-supabase-url",
        "your-supabase-key",
        "your_supabase_anon_or_service_key",
        "your_service_role_key",
        "changeme",
        "replace_me",
        "none",
        "null",
    }
)

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_MISSING_COL_RE = re.compile(
    r"Could not find the '([^']+)' column|column \"([^\"]+)\" of relation",
    re.IGNORECASE,
)

_MIME_BY_EXT: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".csv": "text/csv; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json",
}

_SCHEMA_TTL_SEC = 300.0
_CACHE_LOCK = threading.Lock()
_SCHEMA_CACHE: dict[str, tuple[float, dict[str, dict[str, dict[str, Any]]]]] = {}
_MISSING_COLS_CACHE: dict[tuple[str, str], set[str]] = {}

_FORMAT_URL_COLUMNS: dict[str, tuple[str, ...]] = {
    "pdf": ("pdf_url",),
    "docx": ("docx_url",),
    "gif": ("gif_url",),
    "video": ("video_url", "mp4_url"),
    "csv": ("csv_url", "anki_url"),
    "md": ("md_url",),
    "motion": ("motion_url", "html_url"),
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def _normalize_object_path(path_or_url: str, bucket: str) -> str:
    """Extract a safe relative object path inside ``bucket`` from a path or Supabase URL."""
    raw = (path_or_url or "").strip()
    if not raw:
        raise ValueError("Object path cannot be empty.")

    if raw.startswith(("http://", "https://")):
        parsed = urllib.parse.urlparse(raw)
        raw = urllib.parse.unquote(parsed.path or "")

    # Remove query string if present on relative path
    if "?" in raw:
        raw = raw.split("?", 1)[0]

    raw = raw.lstrip("/")
    prefixes = (
        f"storage/v1/object/public/{bucket}/",
        f"storage/v1/object/authenticated/{bucket}/",
        f"storage/v1/object/sign/{bucket}/",
        f"storage/v1/object/{bucket}/",
        f"object/public/{bucket}/",
        f"object/authenticated/{bucket}/",
        f"object/sign/{bucket}/",
        f"object/{bucket}/",
        f"{bucket}/",
    )
    for prefix in prefixes:
        if raw.startswith(prefix):
            raw = raw[len(prefix) :]
            break

    raw = raw.strip("/")
    if not raw or "\\" in raw:
        raise ValueError(f"Invalid object path: {path_or_url!r}")

    parts = raw.split("/")
    safe_parts = [_validate_segment(part, "object path segment") for part in parts]
    return "/".join(safe_parts)


def _extract_missing_column(resp_text: str) -> str | None:
    if not resp_text:
        return None
    match = _MISSING_COL_RE.search(resp_text)
    if not match:
        return None
    return match.group(1) or match.group(2)


def _classify_rest_error(status_code: int, resp_text: str) -> str:
    """Format clear diagnostics for PostgREST/Postgres RLS, missing-table, and conflict codes."""
    code = ""
    msg = ""
    try:
        parsed = json.loads(resp_text) if resp_text else {}
        if isinstance(parsed, dict):
            code = str(parsed.get("code") or "").strip()
            msg = str(parsed.get("message") or parsed.get("error") or "").strip()
    except Exception:
        msg = (resp_text or "").strip()

    if code == "42501" or status_code in (401, 403):
        hint = "RLS/permission denied"
    elif code == "PGRST205" or status_code == 404:
        hint = "Table or resource not found"
    elif code == "23505" or status_code == 409:
        hint = "Conflict / duplicate key"
    elif code == "PGRST116":
        hint = "Row not found or multiple rows returned"
    elif code == "PGRST204":
        hint = "Unknown column in schema cache"
    else:
        hint = "PostgREST error"

    code_tag = f" [{code}]" if code else ""
    snippet = (msg or resp_text or "")[:240]
    return f"HTTP {status_code}{code_tag} ({hint}): {snippet}"


def _coerce_value_for_prop(val: Any, prop: dict[str, Any] | None) -> tuple[bool, Any]:
    """Coerce ``val`` to match a PostgREST OpenAPI property schema when known."""
    if val is None:
        return True, None
    if not prop:
        return True, val

    ptype = str(prop.get("type") or "").lower()
    pfmt = str(prop.get("format") or "").lower()

    if isinstance(val, (dict, list)):
        if ptype == "string" and pfmt in ("", "text", "character varying", "varchar"):
            return True, json.dumps(val, ensure_ascii=False)
        return True, val

    if pfmt == "uuid":
        text_val = str(val).strip()
        if _UUID_RE.match(text_val):
            return True, text_val
        return False, None

    if ptype == "integer" or pfmt in ("bigint", "integer", "smallint", "int4", "int8"):
        if isinstance(val, bool):
            return False, None
        try:
            return True, int(val)
        except (TypeError, ValueError):
            return False, None

    if ptype == "number" or pfmt in ("numeric", "double precision", "real"):
        if isinstance(val, bool):
            return False, None
        try:
            return True, float(val)
        except (TypeError, ValueError):
            return False, None

    if ptype == "boolean" or pfmt == "boolean":
        if isinstance(val, bool):
            return True, val
        if isinstance(val, str):
            return True, val.strip().lower() in ("true", "1", "yes")
        return True, bool(val)

    return True, val


def _parse_maybe_json(value: Any, expected_type: type) -> Any:
    if isinstance(value, expected_type):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            if isinstance(parsed, expected_type):
                return parsed
        except Exception:
            pass
    return expected_type()


def _infer_mime_from_path(path_str: str | None) -> str | None:
    if not path_str:
        return None
    clean = path_str.split("?", 1)[0]
    ext = Path(clean).suffix.lower()
    return _MIME_BY_EXT.get(ext)


def clear_schema_cache() -> None:
    """Clear cached OpenAPI schemas and missing-column hints (useful in tests)."""
    with _CACHE_LOCK:
        _SCHEMA_CACHE.clear()
        _MISSING_COLS_CACHE.clear()


class StudioStorage:
    """Hybrid Supabase Postgres + Storage + local filesystem store."""

    def __init__(self, local_root: Path | str) -> None:
        self.local_root = Path(local_root).resolve()
        self.local_root.mkdir(parents=True, exist_ok=True)

        _load_env_file()
        raw_url = _clean_env("SUPABASE_URL").rstrip("/")
        raw_key = _clean_env("SUPABASE_KEY")
        raw_bucket = _clean_env("SUPABASE_BUCKET") or DEFAULT_BUCKET
        raw_proofs_bucket = _clean_env("SUPABASE_PROOFS_BUCKET") or DEFAULT_PROOFS_BUCKET

        self.supabase_url = raw_url if raw_url.startswith(("http://", "https://")) else ""
        self.supabase_key = raw_key
        self.bucket = raw_bucket
        self.proofs_bucket = raw_proofs_bucket
        self.configured = bool(self.supabase_url and self.supabase_key)
        self.last_rest_error: str | None = None

    def get_status(self) -> dict[str, Any]:
        """Return active storage backend configuration status."""
        return {
            "backend": "supabase" if self.configured else "local",
            "configured": self.configured,
            "bucket": self.bucket,
            "proofs_bucket": self.proofs_bucket,
            "local_root": str(self.local_root),
        }

    # ------------------------------------------------------------------
    # Local Path & Auth Header Helpers
    # ------------------------------------------------------------------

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

    def _auth_headers(
        self,
        content_type: str | None = None,
        *,
        accept: str | None = None,
        prefer: str | None = None,
    ) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.supabase_key}",
            "apikey": self.supabase_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        if accept:
            headers["Accept"] = accept
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def _normalize_signed_url(self, raw_signed: str) -> str:
        cleaned = (raw_signed or "").strip()
        if cleaned.startswith(("http://", "https://")):
            return cleaned
        if cleaned.startswith("/storage/v1/"):
            return f"{self.supabase_url}{cleaned}"
        if cleaned.startswith("/"):
            return f"{self.supabase_url}/storage/v1{cleaned}"
        return f"{self.supabase_url}/storage/v1/{cleaned}"

    # ------------------------------------------------------------------
    # Supabase Storage REST Operations (rf-artifacts & student-proofs)
    # ------------------------------------------------------------------

    def _upload_bytes_to_bucket(
        self,
        bucket: str,
        object_path: str,
        payload: bytes,
        content_type: str,
    ) -> bool:
        if not self.configured:
            return False
        try:
            import httpx

            clean_path = _normalize_object_path(object_path, bucket)
            upload_url = f"{self.supabase_url}/storage/v1/object/{bucket}/{clean_path}"
            headers = self._auth_headers(content_type or "application/octet-stream")
            headers["x-upsert"] = "true"
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(upload_url, headers=headers, content=payload)
                if 200 <= resp.status_code < 300:
                    return True
                logger.warning(
                    "Supabase Storage upload failed (%s) for %s/%s: %s",
                    resp.status_code,
                    bucket,
                    clean_path,
                    resp.text[:300],
                )
        except Exception as exc:
            logger.warning("Supabase Storage upload error for %s/%s: %s", bucket, object_path, exc)
        return False

    def _upload_bytes_remote(
        self,
        object_path: str,
        payload: bytes,
        content_type: str,
    ) -> str | None:
        if not self.configured:
            return None
        clean_path = _normalize_object_path(object_path, self.bucket)
        ok = self._upload_bytes_to_bucket(self.bucket, clean_path, payload, content_type)
        if ok:
            return f"{self.supabase_url}/storage/v1/object/public/{self.bucket}/{clean_path}"
        return None

    def _download_bytes_from_bucket(
        self,
        bucket: str,
        object_path: str,
        *,
        try_public: bool = False,
    ) -> bytes | None:
        if not self.configured:
            return None
        try:
            import httpx

            clean_path = _normalize_object_path(object_path, bucket)
            endpoints: list[str] = []
            if try_public:
                endpoints.append(f"{self.supabase_url}/storage/v1/object/public/{bucket}/{clean_path}")
            endpoints.append(f"{self.supabase_url}/storage/v1/object/authenticated/{bucket}/{clean_path}")
            endpoints.append(f"{self.supabase_url}/storage/v1/object/{bucket}/{clean_path}")

            headers = self._auth_headers()
            with httpx.Client(timeout=25.0) as client:
                for url in endpoints:
                    resp = client.get(url, headers=headers)
                    if resp.status_code == 200:
                        return resp.content
        except Exception as exc:
            logger.warning("Supabase Storage download error for %s/%s: %s", bucket, object_path, exc)
        return None

    def _download_bytes_remote(self, object_path: str) -> bytes | None:
        return self._download_bytes_from_bucket(self.bucket, object_path, try_public=True)

    def upload_student_proof(
        self,
        object_path: str,
        payload: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict[str, Any]:
        """Upload a student ID / fee receipt to the private ``student-proofs`` bucket."""
        clean_path = _normalize_object_path(object_path, self.proofs_bucket)
        uploaded = self._upload_bytes_to_bucket(
            self.proofs_bucket,
            clean_path,
            payload,
            content_type or "application/octet-stream",
        )
        return {
            "uploaded": uploaded,
            "bucket": self.proofs_bucket,
            "object_path": clean_path,
        }

    def create_proof_signed_url(self, proof_ref: str, expires_in: int = 3600) -> str | None:
        """Generate a signed preview URL for an object in private ``student-proofs``."""
        if not self.configured or not proof_ref:
            return None
        try:
            import httpx

            clean_path = _normalize_object_path(proof_ref, self.proofs_bucket)
            sign_url = f"{self.supabase_url}/storage/v1/object/sign/{self.proofs_bucket}/{clean_path}"
            headers = self._auth_headers("application/json", accept="application/json")
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(sign_url, headers=headers, json={"expiresIn": int(expires_in)})
                if 200 <= resp.status_code < 300:
                    data = resp.json()
                    if isinstance(data, dict):
                        raw_signed = data.get("signedURL") or data.get("signedUrl") or ""
                        if raw_signed:
                            return self._normalize_signed_url(str(raw_signed))
                logger.warning(
                    "Supabase Storage sign failed (%s) for %s/%s: %s",
                    resp.status_code,
                    self.proofs_bucket,
                    clean_path,
                    resp.text[:300],
                )
        except Exception as exc:
            logger.warning("Supabase Storage sign error for %s: %s", proof_ref, exc)
        return None

    def download_student_proof(self, proof_ref: str) -> bytes | None:
        """Download raw proof bytes from private ``student-proofs`` bucket."""
        if not self.configured or not proof_ref:
            return None
        data = self._download_bytes_from_bucket(self.proofs_bucket, proof_ref, try_public=False)
        if data is not None:
            return data

        signed_url = self.create_proof_signed_url(proof_ref, expires_in=120)
        if signed_url:
            try:
                import httpx

                with httpx.Client(timeout=20.0) as client:
                    resp = client.get(signed_url)
                    if resp.status_code == 200:
                        return resp.content
            except Exception as exc:
                logger.warning("Signed proof download error for %s: %s", proof_ref, exc)
        return None

    def download_artifact_bytes(
        self,
        slug: str,
        filename: str,
        public_url: str | None = None,
    ) -> bytes | None:
        """Download an exported artifact via stored public URL or ``rf-artifacts`` bucket."""
        if public_url and public_url.startswith(("http://", "https://")):
            try:
                import httpx

                headers = (
                    self._auth_headers()
                    if self.configured and public_url.startswith(self.supabase_url)
                    else {}
                )
                with httpx.Client(timeout=25.0, follow_redirects=True) as client:
                    resp = client.get(public_url, headers=headers)
                    if resp.status_code == 200 and resp.content:
                        return resp.content
            except Exception as exc:
                logger.warning("Artifact public URL download error (%s): %s", public_url, exc)

        if not self.configured:
            return None
        safe_slug = _validate_segment(slug, "slug")
        safe_name = _validate_segment(filename, "filename")
        return self._download_bytes_from_bucket(
            self.bucket,
            f"{safe_slug}/{safe_name}",
            try_public=True,
        )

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
            "public_url": remote_url,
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

    # ------------------------------------------------------------------
    # Supabase PostgREST (/rest/v1/) Adaptive Client
    # ------------------------------------------------------------------

    def _introspect_table_columns(self, table: str) -> dict[str, dict[str, Any]] | None:
        """Read exposed column definitions for ``table`` from PostgREST OpenAPI spec."""
        if not self.configured:
            return None

        now = time.monotonic()
        with _CACHE_LOCK:
            cached = _SCHEMA_CACHE.get(self.supabase_url)
            if cached is not None and cached[0] > now:
                return cached[1].get(table)

        tables_map: dict[str, dict[str, dict[str, Any]]] = {}
        ttl = 15.0
        try:
            import httpx

            root_url = f"{self.supabase_url}/rest/v1/"
            headers = self._auth_headers(accept="application/openapi+json")
            with httpx.Client(timeout=12.0) as client:
                resp = client.get(root_url, headers=headers)
                if 200 <= resp.status_code < 300:
                    spec = resp.json()
                    if isinstance(spec, dict):
                        defs = spec.get("definitions") or {}
                        if isinstance(defs, dict):
                            for tbl_name, tbl_def in defs.items():
                                if isinstance(tbl_def, dict):
                                    props = tbl_def.get("properties")
                                    if isinstance(props, dict):
                                        tables_map[str(tbl_name)] = props
                        ttl = _SCHEMA_TTL_SEC
                else:
                    logger.debug(
                        "PostgREST OpenAPI introspection returned %s",
                        _classify_rest_error(resp.status_code, resp.text),
                    )
        except Exception as exc:
            logger.debug("PostgREST OpenAPI introspection skipped: %s", exc)

        with _CACHE_LOCK:
            _SCHEMA_CACHE[self.supabase_url] = (now + ttl, tables_map)
        return tables_map.get(table)

    def _get_missing_cols(self, table: str) -> set[str]:
        with _CACHE_LOCK:
            return set(_MISSING_COLS_CACHE.get((self.supabase_url, table), set()))

    def _record_missing_col(self, table: str, col_name: str) -> None:
        with _CACHE_LOCK:
            bucket = _MISSING_COLS_CACHE.setdefault((self.supabase_url, table), set())
            bucket.add(col_name)

    def _resolve_column_name(
        self,
        table: str,
        candidates: tuple[str, ...],
        *,
        cols: dict[str, dict[str, Any]] | None = None,
    ) -> str | None:
        missing = self._get_missing_cols(table)
        if cols is not None:
            for cand in candidates:
                if cand in cols and cand not in missing:
                    return cand
            return None
        for cand in candidates:
            if cand not in missing:
                return cand
        return None

    def _build_row_for_table(
        self,
        table: str,
        field_specs: list[tuple[tuple[str, ...], Any]],
        *,
        skip_none: bool = True,
    ) -> dict[str, Any]:
        cols = self._introspect_table_columns(table)
        missing = self._get_missing_cols(table)
        payload: dict[str, Any] = {}

        for candidates, value in field_specs:
            if skip_none and value is None:
                continue
            chosen: str | None = None
            prop: dict[str, Any] | None = None
            if cols is not None:
                for cand in candidates:
                    if cand in cols and cand not in missing:
                        chosen = cand
                        prop = cols[cand]
                        break
            else:
                for cand in candidates:
                    if cand not in missing:
                        chosen = cand
                        break

            if not chosen:
                continue
            ok, coerced = _coerce_value_for_prop(value, prop)
            if ok:
                payload[chosen] = coerced

        return payload

    def _rest_select(
        self,
        table: str,
        params: dict[str, str] | None = None,
    ) -> list[dict[str, Any]] | None:
        if not self.configured:
            return None
        self.last_rest_error = None
        try:
            import httpx

            url = f"{self.supabase_url}/rest/v1/{table}"
            headers = self._auth_headers(accept="application/json")
            with httpx.Client(timeout=20.0) as client:
                resp = client.get(url, headers=headers, params=params or {})
                if 200 <= resp.status_code < 300:
                    if not resp.content or not resp.content.strip():
                        return []
                    data = resp.json()
                    return data if isinstance(data, list) else []
                self.last_rest_error = _classify_rest_error(resp.status_code, resp.text)
                logger.warning("PostgREST SELECT %s failed: %s", table, self.last_rest_error)
        except Exception as exc:
            self.last_rest_error = str(exc)
            logger.warning("PostgREST SELECT %s error: %s", table, exc)
        return None

    def _rest_insert(
        self,
        table: str,
        field_specs: list[tuple[tuple[str, ...], Any]],
        *,
        skip_none: bool = True,
    ) -> dict[str, Any] | None:
        if not self.configured:
            return None
        self.last_rest_error = None
        try:
            import httpx

            url = f"{self.supabase_url}/rest/v1/{table}"
            headers = self._auth_headers(
                "application/json",
                accept="application/json",
                prefer="return=representation",
            )
            max_attempts = max(20, sum(len(cands) for cands, _ in field_specs) + 2)
            with httpx.Client(timeout=20.0) as client:
                for _ in range(max_attempts):
                    payload = self._build_row_for_table(table, field_specs, skip_none=skip_none)
                    if not payload:
                        return None
                    resp = client.post(url, headers=headers, json=payload)
                    if 200 <= resp.status_code < 300:
                        if resp.status_code == 204 or not resp.content or not resp.content.strip():
                            return payload
                        data = resp.json()
                        if isinstance(data, list) and data:
                            return data[0]
                        if isinstance(data, dict):
                            return data
                        return payload
                    missing_col = _extract_missing_column(resp.text)
                    if resp.status_code in (400, 404) and missing_col:
                        self._record_missing_col(table, missing_col)
                        continue
                    body_snippet = (resp.text or "").strip()[:400]
                    classified = _classify_rest_error(resp.status_code, resp.text)
                    self.last_rest_error = f"{classified} | HTTP {resp.status_code}: {body_snippet}"
                    logger.error("PostgREST INSERT %s failed: %s", table, self.last_rest_error)
                    return None
        except Exception as exc:
            self.last_rest_error = str(exc)
            logger.error("PostgREST INSERT %s error: %s", table, exc)
        return None

    def _rest_update(
        self,
        table: str,
        match_params: dict[str, str],
        field_specs: list[tuple[tuple[str, ...], Any]],
        *,
        skip_none: bool = True,
    ) -> list[dict[str, Any]] | None:
        if not self.configured:
            return None
        self.last_rest_error = None
        try:
            import httpx

            url = f"{self.supabase_url}/rest/v1/{table}"
            headers = self._auth_headers(
                "application/json",
                accept="application/json",
                prefer="return=representation",
            )
            max_attempts = max(20, sum(len(cands) for cands, _ in field_specs) + 2)
            with httpx.Client(timeout=20.0) as client:
                for _ in range(max_attempts):
                    payload = self._build_row_for_table(table, field_specs, skip_none=skip_none)
                    if not payload:
                        return []
                    resp = client.patch(url, headers=headers, params=match_params, json=payload)
                    if 200 <= resp.status_code < 300:
                        if resp.status_code == 204 or not resp.content or not resp.content.strip():
                            return [payload]
                        data = resp.json()
                        if isinstance(data, list):
                            return data
                        if isinstance(data, dict):
                            return [data]
                        return [payload]
                    missing_col = _extract_missing_column(resp.text)
                    if resp.status_code in (400, 404) and missing_col:
                        self._record_missing_col(table, missing_col)
                        continue
                    body_snippet = (resp.text or "").strip()[:400]
                    classified = _classify_rest_error(resp.status_code, resp.text)
                    self.last_rest_error = f"{classified} | HTTP {resp.status_code}: {body_snippet}"
                    logger.error("PostgREST UPDATE %s failed: %s", table, self.last_rest_error)
                    return None
        except Exception as exc:
            self.last_rest_error = str(exc)
            logger.error("PostgREST UPDATE %s error: %s", table, exc)
        return None

    def _rest_delete(
        self,
        table: str,
        match_params: dict[str, str],
    ) -> bool:
        if not self.configured or not match_params:
            return False
        self.last_rest_error = None
        try:
            import httpx

            url = f"{self.supabase_url}/rest/v1/{table}"
            headers = self._auth_headers(
                accept="application/json",
                prefer="return=minimal",
            )
            with httpx.Client(timeout=20.0) as client:
                resp = client.delete(url, headers=headers, params=match_params)
                if 200 <= resp.status_code < 300:
                    return True
                self.last_rest_error = _classify_rest_error(resp.status_code, resp.text)
                logger.warning("PostgREST DELETE %s failed: %s", table, self.last_rest_error)
        except Exception as exc:
            self.last_rest_error = str(exc)
            logger.warning("PostgREST DELETE %s error: %s", table, exc)
        return False

    # ------------------------------------------------------------------
    # Table 1: payment_requests
    # ------------------------------------------------------------------

    def _normalize_payment_row(self, row: dict[str, Any]) -> dict[str, Any]:
        raw_id = row.get("id")
        sub_id = str(row.get("submission_id") or row.get("request_id") or raw_id or "")
        raw_plan = str(row.get("plan_type") or row.get("plan") or row.get("tier") or "standard").strip().lower()
        plan_type = "student" if raw_plan in ("student", "college", "college_student", "49") else "standard"
        default_amount = 49 if plan_type == "student" else 299
        raw_amount = row.get("amount_inr")
        if raw_amount is None:
            raw_amount = row.get("amount")
        if raw_amount is None:
            raw_amount = row.get("price_inr")
        try:
            amount_inr = int(raw_amount) if raw_amount is not None else default_amount
        except (TypeError, ValueError):
            amount_inr = default_amount

        email_str = str(row.get("email") or row.get("user_email") or row.get("student_email") or "").strip()
        utr_str = str(
            row.get("utr")
            or row.get("utr_number")
            or row.get("utr_id")
            or row.get("transaction_id")
            or row.get("upi_ref")
            or ""
        ).strip()

        proof_raw = (
            row.get("proof_path")
            or row.get("proof_stored_name")
            or row.get("proof_url")
            or row.get("student_proof_path")
            or row.get("student_proof_url")
            or row.get("proof_file")
            or row.get("receipt_path")
            or row.get("receipt_url")
        )
        proof_stored_name: str | None = None
        if proof_raw:
            try:
                proof_stored_name = _normalize_object_path(str(proof_raw), self.proofs_bucket)
            except ValueError:
                proof_stored_name = str(proof_raw).strip()

        proof_orig = (
            row.get("proof_original_name")
            or row.get("proof_filename")
            or row.get("original_filename")
            or (Path(proof_stored_name).name if proof_stored_name else None)
        )
        proof_mime = (
            row.get("proof_mime")
            or row.get("proof_content_type")
            or row.get("mime_type")
            or row.get("content_type")
            or _infer_mime_from_path(proof_stored_name)
        )
        raw_size = row.get("proof_size_bytes")
        if raw_size is None:
            raw_size = row.get("file_size")
        try:
            proof_size = int(raw_size) if raw_size is not None else 0
        except (TypeError, ValueError):
            proof_size = 0

        access_code = (
            row.get("access_code")
            or row.get("pro_code")
            or row.get("generated_code")
            or row.get("code")
            or None
        )
        reject_reason = str(
            row.get("reject_reason")
            or row.get("reason")
            or row.get("admin_note")
            or ""
        ).strip()

        is_college = row.get("is_college_email")
        if is_college is None:
            is_college = row.get("college_email")
        if is_college is None:
            is_college = row.get("is_student_email")

        college_name = str(
            row.get("college_name")
            or row.get("institution_name")
            or row.get("college")
            or ""
        ).strip()
        college_verified_raw = row.get("college_verified")
        if college_verified_raw is None:
            college_verified = bool(is_college) if is_college is not None else None
        else:
            college_verified = bool(college_verified_raw)
        verification_badge = str(
            row.get("verification_badge")
            or row.get("college_badge")
            or ""
        ).strip()

        return {
            "id": raw_id,
            "submission_id": sub_id,
            "status": str(row.get("status") or "pending").strip().lower(),
            "plan_type": plan_type,
            "amount_inr": amount_inr,
            "email": email_str,
            "email_domain": str(row.get("email_domain") or row.get("domain") or "").strip(),
            "is_college_email": bool(is_college) if is_college is not None else None,
            "email_note": str(row.get("email_note") or row.get("verification_note") or "").strip(),
            "college_name": college_name,
            "college_verified": college_verified,
            "verification_badge": verification_badge,
            "utr": utr_str,
            "proof_stored_name": proof_stored_name,
            "proof_original_name": proof_orig,
            "proof_mime": proof_mime,
            "proof_size_bytes": proof_size,
            "proof_signed_url": None,
            "access_code": str(access_code).strip().upper() if access_code else None,
            "reject_reason": reject_reason,
            "created_at": str(row.get("created_at") or row.get("submitted_at") or ""),
            "reviewed_at": row.get("reviewed_at") or row.get("approved_at") or row.get("updated_at"),
        }

    def insert_payment_request(self, record: dict[str, Any]) -> dict[str, Any] | None:
        """Insert a payment verification row into ``payment_requests``."""
        if not self.configured:
            return None

        cols = self._introspect_table_columns("payment_requests")
        field_specs: list[tuple[tuple[str, ...], Any]] = [
            (("submission_id", "request_id"), record.get("submission_id")),
            (("email", "user_email", "student_email"), record.get("email")),
            (("plan_type", "plan", "tier"), record.get("plan_type")),
            (("amount_inr", "amount", "price_inr"), record.get("amount_inr")),
            (("utr", "utr_number", "utr_id", "transaction_id", "upi_ref"), record.get("utr")),
            (("status",), record.get("status", "pending")),
            (("access_code", "pro_code", "generated_code", "code"), record.get("access_code")),
            (
                (
                    "proof_path",
                    "proof_stored_name",
                    "proof_url",
                    "student_proof_path",
                    "student_proof_url",
                    "proof_file",
                    "receipt_path",
                    "receipt_url",
                ),
                record.get("proof_stored_name"),
            ),
            (("proof_original_name", "proof_filename", "original_filename"), record.get("proof_original_name")),
            (("proof_mime", "proof_content_type", "mime_type", "content_type"), record.get("proof_mime")),
            (("proof_size_bytes", "file_size"), record.get("proof_size_bytes")),
            (("is_college_email", "college_email", "is_student_email"), record.get("is_college_email")),
            (("email_domain", "domain"), record.get("email_domain")),
            (("email_note", "verification_note"), record.get("email_note")),
            (("college_name", "institution_name", "college"), record.get("college_name") or None),
            (("college_verified",), record.get("college_verified")),
            (("verification_badge", "college_badge"), record.get("verification_badge") or None),
            (("created_at", "submitted_at"), record.get("created_at") or _utc_now_iso()),
        ]

        # Only populate primary key `id` explicitly if schema shows no default and no `submission_id` column.
        if cols is not None and "id" in cols and "submission_id" not in cols and "request_id" not in cols:
            id_prop = cols["id"]
            if "default" not in id_prop:
                id_fmt = str(id_prop.get("format") or "").lower()
                if id_fmt == "uuid":
                    field_specs.insert(0, (("id",), str(uuid.uuid4())))
                elif id_fmt in ("text", "character varying", "varchar", ""):
                    field_specs.insert(0, (("id",), record.get("submission_id")))

        inserted = self._rest_insert("payment_requests", field_specs, skip_none=True)
        if inserted is None:
            return None
        return self._normalize_payment_row(inserted)

    def list_payment_requests(self, limit: int = 200) -> list[dict[str, Any]] | None:
        """Load payment submissions from ``payment_requests``, sorted newest-first."""
        if not self.configured:
            return None
        rows = self._rest_select("payment_requests", params={"limit": str(limit)})
        if rows is None:
            return None
        normalized = [self._normalize_payment_row(r) for r in rows]
        normalized.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        return normalized

    def get_payment_request(self, submission_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """Fetch a single row from ``payment_requests`` by ``submission_id`` or ``id``."""
        if not self.configured or not submission_id:
            return None
        cols = self._introspect_table_columns("payment_requests")

        # Try explicit submission_id / request_id columns first when present
        for col in ("submission_id", "request_id"):
            if cols is None or col in cols:
                rows = self._rest_select("payment_requests", params={col: f"eq.{submission_id}", "limit": "1"})
                if rows:
                    return self._normalize_payment_row(rows[0]), rows[0]

        # Next try matching `id` only if value is compatible with the `id` column type
        if cols is None or "id" in cols:
            id_prop = cols.get("id") if cols else None
            ok, coerced = _coerce_value_for_prop(submission_id, id_prop)
            if ok and coerced is not None:
                rows = self._rest_select("payment_requests", params={"id": f"eq.{coerced}", "limit": "1"})
                if rows:
                    return self._normalize_payment_row(rows[0]), rows[0]

        return None

    def find_payment_request_by_utr(self, utr: str) -> dict[str, Any] | None:
        """Look up an existing payment submission in ``payment_requests`` by 12-digit UTR."""
        if not self.configured or not utr:
            return None
        cleaned = utr.strip()
        cols = self._introspect_table_columns("payment_requests")
        utr_col = self._resolve_column_name(
            "payment_requests",
            ("utr", "utr_number", "utr_id", "transaction_id", "upi_ref"),
            cols=cols,
        )
        if not utr_col:
            return None
        rows = self._rest_select("payment_requests", params={utr_col: f"eq.{cleaned}", "limit": "5"})
        if not rows:
            return None
        normalized = [self._normalize_payment_row(r) for r in rows]
        active_dup = next(
            (r for r in normalized if r.get("status") in ("pending", "approved")),
            None,
        )
        return active_dup or normalized[0]

    def update_payment_request(
        self,
        submission_id: str,
        updates: dict[str, Any],
        raw_row: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Update status / access_code / reject_reason on ``payment_requests``."""
        if not self.configured or not submission_id:
            return None

        match_params: dict[str, str] = {}
        if raw_row is not None and raw_row.get("id") is not None:
            match_params = {"id": f"eq.{raw_row['id']}"}
        elif raw_row is not None and raw_row.get("submission_id"):
            match_params = {"submission_id": f"eq.{raw_row['submission_id']}"}
        else:
            cols = self._introspect_table_columns("payment_requests")
            if cols is not None and "submission_id" in cols:
                match_params = {"submission_id": f"eq.{submission_id}"}
            else:
                match_params = {"id": f"eq.{submission_id}"}

        field_specs: list[tuple[tuple[str, ...], Any]] = []
        if "status" in updates:
            field_specs.append((("status",), updates["status"]))
        if "access_code" in updates:
            field_specs.append((("access_code", "pro_code", "generated_code", "code"), updates["access_code"]))
        if "reject_reason" in updates:
            field_specs.append((("reject_reason", "reason", "admin_note", "notes"), updates["reject_reason"]))
        if "reviewed_at" in updates:
            field_specs.append((("reviewed_at", "approved_at", "updated_at"), updates["reviewed_at"]))

        updated = self._rest_update("payment_requests", match_params, field_specs, skip_none=True)
        if updated:
            return self._normalize_payment_row(updated[0])
        return None

    # ------------------------------------------------------------------
    # Table 2: pro_codes
    # ------------------------------------------------------------------

    def _normalize_pro_code_row(self, row: dict[str, Any]) -> dict[str, Any]:
        code_val = str(row.get("code") or row.get("pro_code") or row.get("access_code") or "").strip().upper()
        if "active" in row and row["active"] is not None:
            is_active = bool(row["active"])
        elif "is_active" in row and row["is_active"] is not None:
            is_active = bool(row["is_active"])
        elif row.get("status"):
            is_active = str(row["status"]).strip().lower() in ("active", "valid", "unused", "redeemed", "approved")
        else:
            is_active = True

        raw_redeem_count = row.get("redeem_count")
        if raw_redeem_count is None:
            raw_redeem_count = row.get("uses_count")
        if raw_redeem_count is None:
            raw_redeem_count = row.get("redemptions")
        try:
            redeem_count = int(raw_redeem_count) if raw_redeem_count is not None else (1 if row.get("redeemed_at") else 0)
        except (TypeError, ValueError):
            redeem_count = 0

        raw_days = row.get("duration_days")
        if raw_days is None:
            raw_days = row.get("validity_days")
        try:
            duration_days = int(raw_days) if raw_days is not None else 90
        except (TypeError, ValueError):
            duration_days = 90

        sub_link = row.get("submission_id")
        if sub_link is None:
            sub_link = row.get("payment_request_id")

        return {
            "code": code_val,
            "plan_type": str(row.get("plan_type") or row.get("plan") or row.get("tier") or "standard").strip().lower(),
            "email": str(row.get("email") or row.get("user_email") or row.get("assigned_email") or "").strip(),
            "submission_id": str(sub_link) if sub_link is not None else None,
            "note": str(row.get("note") or row.get("notes") or row.get("description") or "").strip(),
            "active": is_active,
            "duration_days": duration_days,
            "created_at": str(row.get("created_at") or ""),
            "expires_at": str(row.get("expires_at") or row.get("expiry_at") or row.get("valid_until") or ""),
            "redeemed_at": row.get("redeemed_at") or row.get("used_at") or row.get("last_redeemed_at"),
            "redeem_count": redeem_count,
        }

    def insert_pro_code(
        self,
        code_record: dict[str, Any],
        payment_raw_row: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Insert a 90-day ``RFPRO-XXXX-XXXX`` code into ``pro_codes``."""
        if not self.configured:
            return None

        cols = self._introspect_table_columns("pro_codes")
        field_specs: list[tuple[tuple[str, ...], Any]] = [
            (("code", "pro_code", "access_code"), code_record.get("code")),
            (("plan_type", "plan", "tier"), code_record.get("plan_type", "standard")),
            (("email", "user_email", "assigned_email"), code_record.get("email", "")),
            (("active", "is_active"), bool(code_record.get("active", True))),
            (("duration_days", "validity_days"), code_record.get("duration_days", 90)),
            (("created_at",), code_record.get("created_at") or _utc_now_iso()),
            (("expires_at", "expiry_at", "valid_until"), code_record.get("expires_at")),
            (("note", "notes", "description"), code_record.get("note", "")),
            (("redeem_count", "uses_count", "redemptions"), int(code_record.get("redeem_count", 0))),
        ]

        if cols is not None and "status" in cols:
            field_specs.append((("status",), "active"))

        # Link to payment_requests row with type-safe value matching
        raw_payment_id = payment_raw_row.get("id") if isinstance(payment_raw_row, dict) else None
        sub_id = code_record.get("submission_id")
        if cols is not None and "payment_request_id" in cols and raw_payment_id is not None:
            field_specs.append((("payment_request_id",), raw_payment_id))
        if sub_id is not None:
            field_specs.append((("submission_id",), sub_id))

        inserted = self._rest_insert("pro_codes", field_specs, skip_none=True)
        if inserted is None:
            return None
        return self._normalize_pro_code_row(inserted)

    def list_pro_codes(self, limit: int = 200) -> list[dict[str, Any]] | None:
        """Load generated Pro Access Codes from ``pro_codes``, sorted newest-first."""
        if not self.configured:
            return None
        rows = self._rest_select("pro_codes", params={"limit": str(limit)})
        if rows is None:
            return None
        normalized = [self._normalize_pro_code_row(r) for r in rows]
        normalized.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        return normalized

    def lookup_pro_code(self, code: str) -> tuple[bool, dict[str, Any] | None]:
        """Look up a code in ``pro_codes``; returns ``(reached_remote, normalized_record)``."""
        if not self.configured or not code:
            return False, None
        cleaned = code.strip().upper()
        cols = self._introspect_table_columns("pro_codes")
        code_col = self._resolve_column_name("pro_codes", ("code", "pro_code", "access_code"), cols=cols) or "code"
        rows = self._rest_select("pro_codes", params={code_col: f"eq.{cleaned}", "limit": "1"})
        if rows is None:
            return False, None
        if not rows:
            return True, None
        return True, self._normalize_pro_code_row(rows[0])

    def get_pro_code(self, code: str) -> dict[str, Any] | None:
        """Fetch a single Pro Access Code row from ``pro_codes``."""
        _, rec = self.lookup_pro_code(code)
        return rec

    def lookup_pro_codes_by_email(self, email: str) -> tuple[bool, list[dict[str, Any]]]:
        """Look up ``pro_codes`` rows by email (case-insensitive, ordered by ``expires_at.desc``).

        Returns ``(reached_remote, matching_records)``.
        """
        cleaned_email = (email or "").strip().lower()
        if not self.configured or not cleaned_email:
            return False, []
        cols = self._introspect_table_columns("pro_codes")
        email_col = (
            self._resolve_column_name("pro_codes", ("email", "user_email", "assigned_email"), cols=cols)
            or "email"
        )
        exp_col = self._resolve_column_name("pro_codes", ("expires_at", "expiry_at", "valid_until"), cols=cols)
        params: dict[str, str] = {
            email_col: f"ilike.{cleaned_email}",
            "limit": "50",
        }
        if exp_col:
            params["order"] = f"{exp_col}.desc"
        rows = self._rest_select("pro_codes", params=params)
        if rows is None:
            return False, []
        normalized = [self._normalize_pro_code_row(r) for r in rows]
        exact_matches = [
            rec for rec in normalized if str(rec.get("email") or "").strip().lower() == cleaned_email
        ]
        exact_matches.sort(
            key=lambda item: (item.get("expires_at") or "", item.get("created_at") or ""),
            reverse=True,
        )
        return True, exact_matches

    def find_pro_codes_by_email(self, email: str) -> list[dict[str, Any]]:
        """Query Supabase ``pro_codes`` by email (case-insensitive, ordered by ``expires_at.desc``)."""
        _, matches = self.lookup_pro_codes_by_email(email)
        return matches

    def mark_pro_code_redeemed(
        self,
        code: str,
        redeemed_at_iso: str,
        redeem_count: int,
    ) -> dict[str, Any] | None:
        """Record redemption timestamp & count in ``pro_codes`` while keeping code active for 90 days."""
        if not self.configured or not code:
            return None
        cleaned = code.strip().upper()
        cols = self._introspect_table_columns("pro_codes")
        code_col = self._resolve_column_name("pro_codes", ("code", "pro_code", "access_code"), cols=cols) or "code"
        field_specs: list[tuple[tuple[str, ...], Any]] = [
            (("redeemed_at", "used_at", "last_redeemed_at"), redeemed_at_iso),
            (("redeem_count", "uses_count", "redemptions"), int(redeem_count)),
        ]
        updated = self._rest_update("pro_codes", {code_col: f"eq.{cleaned}"}, field_specs, skip_none=True)
        if updated:
            return self._normalize_pro_code_row(updated[0])
        return None

    def update_pro_code(
        self,
        code: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Update ``active`` / ``expires_at`` / ``duration_days`` / ``note`` on a ``pro_codes`` row."""
        if not self.configured or not code:
            return None
        cleaned = code.strip().upper()
        cols = self._introspect_table_columns("pro_codes")
        code_col = self._resolve_column_name("pro_codes", ("code", "pro_code", "access_code"), cols=cols) or "code"
        field_specs: list[tuple[tuple[str, ...], Any]] = []
        if "active" in updates:
            is_active = bool(updates["active"])
            field_specs.append((("active", "is_active"), is_active))
            if cols is not None and "status" in cols:
                field_specs.append((("status",), "active" if is_active else "revoked"))
        if "expires_at" in updates:
            field_specs.append((("expires_at", "expiry_at", "valid_until"), updates["expires_at"]))
        if "duration_days" in updates:
            field_specs.append((("duration_days", "validity_days"), int(updates["duration_days"])))
        if "note" in updates:
            field_specs.append((("note", "notes", "description"), str(updates["note"])))
        if not field_specs:
            return None
        updated = self._rest_update("pro_codes", {code_col: f"eq.{cleaned}"}, field_specs, skip_none=True)
        if updated:
            return self._normalize_pro_code_row(updated[0])
        return None

    # ------------------------------------------------------------------
    # Table 3: study_concepts (+ rf-artifacts public URLs)
    # ------------------------------------------------------------------

    def _normalize_study_concept_row(self, row: dict[str, Any]) -> dict[str, Any]:
        slug = str(row.get("slug") or row.get("topic_slug") or "").strip()
        concept_raw = (
            row.get("concept_json")
            if row.get("concept_json") is not None
            else row.get("concept")
            if row.get("concept") is not None
            else row.get("concept_data")
            if row.get("concept_data") is not None
            else row.get("data")
            if row.get("data") is not None
            else row.get("payload")
        )
        concept = _parse_maybe_json(concept_raw, dict)
        if not slug and isinstance(concept, dict):
            slug = str(concept.get("topic_slug") or "").strip()

        chat_raw = row.get("chat_history") if row.get("chat_history") is not None else row.get("messages")
        chat_history = _parse_maybe_json(chat_raw, list)

        raw_artifacts = (
            row.get("artifact_urls")
            if row.get("artifact_urls") is not None
            else row.get("export_urls")
            if row.get("export_urls") is not None
            else row.get("exports")
            if row.get("exports") is not None
            else row.get("downloads")
        )
        artifact_urls: dict[str, str] = {}
        parsed_map = _parse_maybe_json(raw_artifacts, dict)
        for k, v in parsed_map.items():
            if isinstance(k, str) and isinstance(v, str) and v.strip():
                artifact_urls[k.strip().lower()] = v.strip()

        for fmt_key, col_names in _FORMAT_URL_COLUMNS.items():
            for col_name in col_names:
                val = row.get(col_name)
                if isinstance(val, str) and val.strip():
                    artifact_urls[fmt_key] = val.strip()
                    break

        keywords_raw = row.get("keywords")
        keywords = _parse_maybe_json(keywords_raw, list) if keywords_raw is not None else concept.get("keywords", [])
        if not isinstance(keywords, list):
            keywords = []

        topic_title = str(
            row.get("topic_title")
            or row.get("title")
            or row.get("topic")
            or concept.get("topic_title")
            or slug
        ).strip()
        domain_category = str(
            row.get("domain_category")
            or row.get("domain")
            or row.get("category")
            or concept.get("domain_category")
            or "rf_systems_general"
        ).strip()
        difficulty_level = str(
            row.get("difficulty_level")
            or row.get("difficulty")
            or concept.get("difficulty_level")
            or "graduate"
        ).strip()
        engine_type = str(
            row.get("engine_type")
            or concept.get("motion_storyboard", {}).get("engine_type")
            or "generic_rf_wave"
        ).strip()
        markdown_text = str(
            row.get("markdown_text")
            or row.get("explanation_md")
            or row.get("content")
            or row.get("summary")
            or ""
        )
        updated_at = str(row.get("updated_at") or row.get("created_at") or "")

        return {
            "id": row.get("id"),
            "slug": slug,
            "topic_title": topic_title,
            "domain_category": domain_category,
            "difficulty_level": difficulty_level,
            "engine_type": engine_type,
            "keywords": keywords,
            "concept": concept if concept else None,
            "markdown_text": markdown_text,
            "chat_history": chat_history,
            "artifact_urls": artifact_urls,
            "updated_at": updated_at,
        }

    def _find_study_concept_raw(self, slug: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        cols = self._introspect_table_columns("study_concepts")
        slug_col = self._resolve_column_name("study_concepts", ("slug", "topic_slug"), cols=cols) or "slug"
        rows = self._rest_select("study_concepts", params={slug_col: f"eq.{slug}", "limit": "1"})
        if rows:
            return self._normalize_study_concept_row(rows[0]), rows[0]
        return None

    def get_study_concept(self, slug: str) -> dict[str, Any] | None:
        """Fetch a saved concept & its artifact public URLs from ``study_concepts``."""
        if not self.configured or not slug:
            return None
        found = self._find_study_concept_raw(slug)
        return found[0] if found else None

    def list_study_concepts(self, limit: int = 100) -> list[dict[str, Any]] | None:
        """List saved study concepts from ``study_concepts``, sorted newest-first."""
        if not self.configured:
            return None
        rows = self._rest_select("study_concepts", params={"limit": str(limit)})
        if rows is None:
            return None
        normalized = [self._normalize_study_concept_row(r) for r in rows]
        normalized = [item for item in normalized if item.get("slug")]
        normalized.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return normalized

    def upsert_study_concept(
        self,
        slug: str,
        concept: dict[str, Any],
        *,
        markdown_text: str = "",
        chat_history: list[dict[str, Any]] | None = None,
        artifact_urls: dict[str, str] | None = None,
    ) -> dict[str, Any] | None:
        """Insert or update a concept row in ``study_concepts``, preserving existing artifact URLs."""
        if not self.configured or not slug:
            return None

        existing = self._find_study_concept_raw(slug)
        merged_urls: dict[str, str] = {}
        if existing is not None:
            merged_urls.update(existing[0].get("artifact_urls") or {})
        if artifact_urls:
            for k, v in artifact_urls.items():
                if k and v:
                    merged_urls[str(k).strip().lower()] = str(v).strip()

        now_iso = _utc_now_iso()
        field_specs: list[tuple[tuple[str, ...], Any]] = [
            (("slug", "topic_slug"), slug),
            (("topic_title", "title", "topic"), concept.get("topic_title", slug)),
            (("domain_category", "domain", "category"), concept.get("domain_category", "rf_systems_general")),
            (("difficulty_level", "difficulty"), concept.get("difficulty_level", "graduate")),
            (
                ("engine_type",),
                concept.get("motion_storyboard", {}).get("engine_type", "generic_rf_wave"),
            ),
            (("keywords",), concept.get("keywords", [])),
            (("concept_json", "concept", "concept_data", "data", "payload"), concept),
            (("updated_at",), now_iso),
        ]
        if markdown_text:
            field_specs.append((("markdown_text", "explanation_md", "content", "summary"), markdown_text))
        if chat_history is not None:
            field_specs.append((("chat_history", "messages"), chat_history))
        if merged_urls:
            field_specs.append((("artifact_urls", "export_urls", "exports", "downloads"), merged_urls))
            for fmt_key, col_names in _FORMAT_URL_COLUMNS.items():
                url_val = merged_urls.get(fmt_key)
                if url_val:
                    field_specs.append((col_names, url_val))

        if existing is not None:
            raw_row = existing[1]
            if raw_row.get("id") is not None:
                match_params = {"id": f"eq.{raw_row['id']}"}
            else:
                cols = self._introspect_table_columns("study_concepts")
                slug_col = self._resolve_column_name("study_concepts", ("slug", "topic_slug"), cols=cols) or "slug"
                match_params = {slug_col: f"eq.{slug}"}
            updated = self._rest_update("study_concepts", match_params, field_specs, skip_none=True)
            if updated:
                return self._normalize_study_concept_row(updated[0])
            return None

        field_specs.append((("created_at",), now_iso))
        inserted = self._rest_insert("study_concepts", field_specs, skip_none=True)
        if inserted is not None:
            return self._normalize_study_concept_row(inserted)
        return None

    def update_study_concept_artifact_url(
        self,
        slug: str,
        fmt: str,
        public_url: str,
        *,
        concept: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Persist an exported artifact's public URL (PDF/DOCX/GIF/etc.) into ``study_concepts``."""
        if not self.configured or not slug or not public_url:
            return None

        fmt_key = (fmt or "").strip().lower()
        existing = self._find_study_concept_raw(slug)
        if existing is None:
            if concept is not None:
                return self.upsert_study_concept(slug, concept, artifact_urls={fmt_key: public_url})
            return None

        merged_urls = dict(existing[0].get("artifact_urls") or {})
        merged_urls[fmt_key] = public_url

        field_specs: list[tuple[tuple[str, ...], Any]] = [
            (("artifact_urls", "export_urls", "exports", "downloads"), merged_urls),
            (("updated_at",), _utc_now_iso()),
        ]
        if fmt_key in _FORMAT_URL_COLUMNS:
            field_specs.append((_FORMAT_URL_COLUMNS[fmt_key], public_url))

        raw_row = existing[1]
        if raw_row.get("id") is not None:
            match_params = {"id": f"eq.{raw_row['id']}"}
        else:
            cols = self._introspect_table_columns("study_concepts")
            slug_col = self._resolve_column_name("study_concepts", ("slug", "topic_slug"), cols=cols) or "slug"
            match_params = {slug_col: f"eq.{slug}"}

        updated = self._rest_update("study_concepts", match_params, field_specs, skip_none=True)
        if updated:
            return self._normalize_study_concept_row(updated[0])
        return None

    # ------------------------------------------------------------------
    # Table 4: projects
    # ------------------------------------------------------------------

    def _normalize_project_row(self, row: dict[str, Any]) -> dict[str, Any]:
        proj_id = str(row.get("project_id") or row.get("id") or "").strip()
        threads_raw = (
            row.get("threads")
            if row.get("threads") is not None
            else row.get("linked_threads")
        )
        scans_raw = (
            row.get("scans")
            if row.get("scans") is not None
            else row.get("linked_scans")
        )
        scripts_raw = (
            row.get("scripts")
            if row.get("scripts") is not None
            else row.get("linked_scripts")
        )

        threads = _parse_maybe_json(threads_raw, list)
        scans = _parse_maybe_json(scans_raw, list)
        scripts = _parse_maybe_json(scripts_raw, list)

        return {
            "id": proj_id,
            "name": str(row.get("name") or row.get("title") or "Untitled RF Project").strip(),
            "description": str(row.get("description") or "").strip(),
            "substrate": str(row.get("substrate") or "Rogers RO4350B").strip(),
            "target_band": str(row.get("target_band") or "3.5 GHz (5G n78)").strip(),
            "solver": str(row.get("solver") or "Ansys HFSS").strip(),
            "instructions": str(
                row.get("instructions")
                or row.get("system_instructions")
                or ""
            ).strip(),
            "threads": threads if isinstance(threads, list) else [],
            "scans": scans if isinstance(scans, list) else [],
            "scripts": scripts if isinstance(scripts, list) else [],
            "created_at": str(row.get("created_at") or ""),
            "updated_at": str(row.get("updated_at") or row.get("created_at") or ""),
        }

    def _find_project_raw(self, project_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        if not self.configured or not project_id:
            return None
        cols = self._introspect_table_columns("projects")

        if cols is None or "project_id" in cols:
            rows = self._rest_select("projects", params={"project_id": f"eq.{project_id}", "limit": "1"})
            if rows:
                return self._normalize_project_row(rows[0]), rows[0]

        if cols is None or "id" in cols:
            id_prop = cols.get("id") if cols else None
            ok, coerced = _coerce_value_for_prop(project_id, id_prop)
            if ok and coerced is not None:
                rows = self._rest_select("projects", params={"id": f"eq.{coerced}", "limit": "1"})
                if rows:
                    return self._normalize_project_row(rows[0]), rows[0]

        return None

    def list_projects(self, limit: int = 100) -> list[dict[str, Any]] | None:
        """List workspace projects from ``projects``, sorted newest-first."""
        if not self.configured:
            return None
        rows = self._rest_select("projects", params={"limit": str(limit)})
        if rows is None:
            return None
        normalized = [self._normalize_project_row(r) for r in rows]
        normalized = [item for item in normalized if item.get("id")]
        normalized.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return normalized

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        """Fetch a single workspace project from ``projects`` by ``project_id`` or ``id``."""
        found = self._find_project_raw(project_id)
        return found[0] if found else None

    def upsert_project(self, project: dict[str, Any]) -> dict[str, Any] | None:
        """Insert or update a workspace project row in ``projects``."""
        if not self.configured or not isinstance(project, dict):
            return None
        pid = str(project.get("project_id") or project.get("id") or "").strip()
        if not pid:
            return None

        now_iso = _utc_now_iso()
        existing = self._find_project_raw(pid)
        field_specs: list[tuple[tuple[str, ...], Any]] = [
            (("project_id", "id"), pid),
            (("name", "title"), str(project.get("name") or project.get("title") or "Untitled RF Project").strip()),
            (("description",), str(project.get("description") or "").strip()),
            (("substrate",), str(project.get("substrate") or "Rogers RO4350B").strip()),
            (("target_band",), str(project.get("target_band") or "3.5 GHz (5G n78)").strip()),
            (("solver",), str(project.get("solver") or "Ansys HFSS").strip()),
            (
                ("instructions", "system_instructions"),
                str(project.get("instructions") or project.get("system_instructions") or "").strip(),
            ),
            (("threads", "linked_threads"), list(project.get("threads") or [])),
            (("scans", "linked_scans"), list(project.get("scans") or [])),
            (("scripts", "linked_scripts"), list(project.get("scripts") or [])),
            (("updated_at",), project.get("updated_at") or now_iso),
        ]

        if existing is not None:
            raw_row = existing[1]
            if raw_row.get("id") is not None:
                match_params = {"id": f"eq.{raw_row['id']}"}
            else:
                cols = self._introspect_table_columns("projects")
                id_col = self._resolve_column_name("projects", ("project_id", "id"), cols=cols) or "project_id"
                match_params = {id_col: f"eq.{pid}"}
            updated = self._rest_update("projects", match_params, field_specs, skip_none=True)
            if updated:
                return self._normalize_project_row(updated[0])
            return None

        field_specs.append((("created_at",), project.get("created_at") or now_iso))
        inserted = self._rest_insert("projects", field_specs, skip_none=True)
        if inserted is not None:
            return self._normalize_project_row(inserted)
        return None

    def delete_project(self, project_id: str) -> bool:
        """Delete a workspace project row from ``projects``."""
        if not self.configured or not project_id:
            return False
        existing = self._find_project_raw(project_id)
        if existing is not None:
            raw_row = existing[1]
            if raw_row.get("id") is not None:
                return self._rest_delete("projects", {"id": f"eq.{raw_row['id']}"})
            if raw_row.get("project_id"):
                return self._rest_delete("projects", {"project_id": f"eq.{raw_row['project_id']}"})
        cols = self._introspect_table_columns("projects")
        id_col = self._resolve_column_name("projects", ("project_id", "id"), cols=cols) or "project_id"
        return self._rest_delete("projects", {id_col: f"eq.{project_id}"})

    # ------------------------------------------------------------------
    # Table 5: custom_skills
    # ------------------------------------------------------------------

    def _normalize_custom_skill_row(self, row: dict[str, Any]) -> dict[str, Any]:
        skill_id = str(row.get("skill_id") or row.get("id") or "").strip()
        kw_raw = (
            row.get("trigger_keywords")
            if row.get("trigger_keywords") is not None
            else row.get("keywords")
        )
        keywords: list[str] = []
        if isinstance(kw_raw, list):
            keywords = [str(k).strip() for k in kw_raw if str(k).strip()]
        elif isinstance(kw_raw, str) and kw_raw.strip():
            parsed_kw = _parse_maybe_json(kw_raw, list)
            if parsed_kw:
                keywords = [str(k).strip() for k in parsed_kw if str(k).strip()]
            else:
                keywords = [part.strip() for part in re.split(r"[,\n]+", kw_raw) if part.strip()]

        if "enabled" in row and row["enabled"] is not None:
            enabled = bool(row["enabled"])
        elif "is_active" in row and row["is_active"] is not None:
            enabled = bool(row["is_active"])
        else:
            enabled = True

        return {
            "id": skill_id,
            "name": str(row.get("name") or row.get("title") or "Untitled Custom Skill").strip(),
            "description": str(row.get("description") or "").strip(),
            "trigger_keywords": keywords,
            "system_instructions": str(
                row.get("system_instructions")
                or row.get("instructions")
                or ""
            ).strip(),
            "enabled": enabled,
            "category": str(row.get("category") or "custom").strip(),
            "builtin": False,
            "tier_required": "free",
            "downloadable_ext": ".md",
            "created_at": str(row.get("created_at") or ""),
            "updated_at": str(row.get("updated_at") or row.get("created_at") or ""),
        }

    def _find_custom_skill_raw(self, skill_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        if not self.configured or not skill_id:
            return None
        cols = self._introspect_table_columns("custom_skills")

        if cols is None or "skill_id" in cols:
            rows = self._rest_select("custom_skills", params={"skill_id": f"eq.{skill_id}", "limit": "1"})
            if rows:
                return self._normalize_custom_skill_row(rows[0]), rows[0]

        if cols is None or "id" in cols:
            id_prop = cols.get("id") if cols else None
            ok, coerced = _coerce_value_for_prop(skill_id, id_prop)
            if ok and coerced is not None:
                rows = self._rest_select("custom_skills", params={"id": f"eq.{coerced}", "limit": "1"})
                if rows:
                    return self._normalize_custom_skill_row(rows[0]), rows[0]

        return None

    def list_custom_skills(self, limit: int = 100) -> list[dict[str, Any]] | None:
        """List custom RF skills from ``custom_skills``, sorted newest-first."""
        if not self.configured:
            return None
        rows = self._rest_select("custom_skills", params={"limit": str(limit)})
        if rows is None:
            return None
        normalized = [self._normalize_custom_skill_row(r) for r in rows]
        normalized = [item for item in normalized if item.get("id")]
        normalized.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return normalized

    def get_custom_skill(self, skill_id: str) -> dict[str, Any] | None:
        """Fetch a single custom RF skill from ``custom_skills`` by ``skill_id`` or ``id``."""
        found = self._find_custom_skill_raw(skill_id)
        return found[0] if found else None

    def upsert_custom_skill(self, skill: dict[str, Any]) -> dict[str, Any] | None:
        """Insert or update a custom RF skill row in ``custom_skills``."""
        if not self.configured or not isinstance(skill, dict):
            return None
        sid = str(skill.get("skill_id") or skill.get("id") or "").strip()
        if not sid:
            return None

        now_iso = _utc_now_iso()
        existing = self._find_custom_skill_raw(sid)
        keywords = skill.get("trigger_keywords")
        if keywords is None:
            keywords = skill.get("keywords") or []

        field_specs: list[tuple[tuple[str, ...], Any]] = [
            (("skill_id", "id"), sid),
            (("name", "title"), str(skill.get("name") or skill.get("title") or "Untitled Custom Skill").strip()),
            (("description",), str(skill.get("description") or "").strip()),
            (("trigger_keywords", "keywords"), list(keywords) if isinstance(keywords, list) else keywords),
            (
                ("system_instructions", "instructions"),
                str(skill.get("system_instructions") or skill.get("instructions") or "").strip(),
            ),
            (("enabled", "is_active"), bool(skill.get("enabled", True))),
            (("category",), str(skill.get("category") or "custom").strip()),
            (("updated_at",), skill.get("updated_at") or now_iso),
        ]

        if existing is not None:
            raw_row = existing[1]
            if raw_row.get("id") is not None:
                match_params = {"id": f"eq.{raw_row['id']}"}
            else:
                cols = self._introspect_table_columns("custom_skills")
                id_col = self._resolve_column_name("custom_skills", ("skill_id", "id"), cols=cols) or "skill_id"
                match_params = {id_col: f"eq.{sid}"}
            updated = self._rest_update("custom_skills", match_params, field_specs, skip_none=True)
            if updated:
                return self._normalize_custom_skill_row(updated[0])
            return None

        field_specs.append((("created_at",), skill.get("created_at") or now_iso))
        inserted = self._rest_insert("custom_skills", field_specs, skip_none=True)
        if inserted is not None:
            return self._normalize_custom_skill_row(inserted)
        return None

    def delete_custom_skill(self, skill_id: str) -> bool:
        """Delete a custom RF skill row from ``custom_skills``."""
        if not self.configured or not skill_id:
            return False
        existing = self._find_custom_skill_raw(skill_id)
        if existing is not None:
            raw_row = existing[1]
            if raw_row.get("id") is not None:
                return self._rest_delete("custom_skills", {"id": f"eq.{raw_row['id']}"})
            if raw_row.get("skill_id"):
                return self._rest_delete("custom_skills", {"skill_id": f"eq.{raw_row['skill_id']}"})
        cols = self._introspect_table_columns("custom_skills")
        id_col = self._resolve_column_name("custom_skills", ("skill_id", "id"), cols=cols) or "skill_id"
        return self._rest_delete("custom_skills", {id_col: f"eq.{skill_id}"})

    # ------------------------------------------------------------------
    # Users Account Persistence (`users` table)
    # ------------------------------------------------------------------

    @staticmethod
    def _ensure_valid_uuid4(raw_id: Any) -> str:
        candidate = str(raw_id or "").strip()
        if candidate:
            try:
                return str(uuid.UUID(candidate))
            except Exception:
                pass
        return str(uuid.uuid4())

    @staticmethod
    def _normalize_user_row(row: dict[str, Any]) -> dict[str, Any]:
        raw_id = row.get("id") or row.get("user_id") or ""
        full_name = str(row.get("full_name") or row.get("name") or "").strip()
        return {
            "id": str(raw_id),
            "user_id": str(raw_id),
            "full_name": full_name,
            "name": full_name,
            "email": str(row.get("email") or "").strip().lower(),
            "password_hash": str(row.get("password_hash") or row.get("pw_hash") or "").strip(),
            "plan_tier": str(row.get("plan_tier") or row.get("tier") or "free").strip().lower() or "free",
            "pro_code": str(row.get("pro_code") or "").strip().upper() or None,
            "pro_expires_at": str(row.get("pro_expires_at") or "").strip() or None,
            "created_at": str(row.get("created_at") or ""),
            "updated_at": str(row.get("updated_at") or row.get("created_at") or ""),
        }

    def check_users_table_health(self) -> dict[str, Any]:
        """Lightweight startup health check for Supabase ``users`` table without printing secrets."""
        if not self.configured:
            return {
                "configured": False,
                "healthy": False,
                "status_code": None,
                "detail": "Supabase env vars unset; local fallback mode active.",
            }
        try:
            import httpx

            url = f"{self.supabase_url}/rest/v1/users"
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(
                    url,
                    headers=self._auth_headers(),
                    params={"select": "email", "limit": "1"},
                )
            if 200 <= resp.status_code < 300:
                return {
                    "configured": True,
                    "healthy": True,
                    "status_code": resp.status_code,
                    "detail": "Supabase users table read/write ready.",
                }
            err_msg = self._extract_rest_error(resp)
            logger.error("Supabase users table health check failed: HTTP %s (%s)", resp.status_code, err_msg)
            return {
                "configured": True,
                "healthy": False,
                "status_code": resp.status_code,
                "detail": err_msg,
            }
        except Exception as exc:
            logger.error("Supabase users table health check error: %s", exc)
            return {
                "configured": True,
                "healthy": False,
                "status_code": None,
                "detail": str(exc),
            }

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        """Fetch a user row from Supabase ``users`` by email (case-insensitive)."""
        clean_email = (email or "").strip().lower()
        if not self.configured or not clean_email:
            return None
        rows = self._rest_select(
            "users",
            params={"email": f"ilike.{clean_email}", "limit": "5"},
        )
        if rows is None:
            logger.error("Supabase get_user_by_email failed for %s (REST select returned None)", clean_email)
            return None
        if not rows:
            return None
        for r in rows:
            if str(r.get("email") or "").strip().lower() == clean_email:
                return self._normalize_user_row(r)
        return self._normalize_user_row(rows[0])

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        """Fetch a user row from Supabase ``users`` by ``id`` (or ``user_id`` if present)."""
        clean_id = (user_id or "").strip()
        if not self.configured or not clean_id:
            return None
        cols = self._introspect_table_columns("users")
        if cols is None or "id" in cols:
            id_prop = cols.get("id") if cols else None
            ok, coerced = _coerce_value_for_prop(clean_id, id_prop)
            if ok and coerced is not None:
                rows = self._rest_select("users", params={"id": f"eq.{coerced}", "limit": "1"})
                if rows:
                    return self._normalize_user_row(rows[0])
        if isinstance(cols, dict) and "user_id" in cols:
            rows = self._rest_select("users", params={"user_id": f"eq.{clean_id}", "limit": "1"})
            if rows:
                return self._normalize_user_row(rows[0])
        return None

    def upsert_user(self, user: dict[str, Any]) -> dict[str, Any] | None:
        """Insert or update a user record in Supabase ``users``."""
        if not self.configured or not isinstance(user, dict):
            return None
        clean_email = str(user.get("email") or "").strip().lower()
        if not clean_email:
            return None

        now_iso = _utc_now_iso()
        valid_uuid = self._ensure_valid_uuid4(user.get("id") or user.get("user_id"))
        full_name = str(user.get("full_name") or user.get("name") or "").strip()
        pw_hash = str(user.get("password_hash") or "").strip()

        cols = self._introspect_table_columns("users")
        has_schema = isinstance(cols, dict) and len(cols) > 0

        existing_rows = self._rest_select(
            "users",
            params={"email": f"ilike.{clean_email}", "limit": "1"},
        )
        if existing_rows:
            raw_row = existing_rows[0]
            if raw_row.get("id") is not None:
                match_params = {"id": f"eq.{raw_row['id']}"}
            else:
                match_params = {"email": f"eq.{raw_row.get('email') or clean_email}"}
            patch_specs: list[tuple[tuple[str, ...], Any]] = [
                (("email",), clean_email),
                (("full_name",), full_name),
                (("password_hash",), pw_hash),
            ]
            if has_schema:
                if "plan_tier" in cols or "tier" in cols:
                    patch_specs.append((("plan_tier", "tier"), str(user.get("plan_tier") or "free").strip().lower()))
                if "pro_code" in cols:
                    patch_specs.append((("pro_code",), str(user.get("pro_code") or "").strip().upper() or None))
                if "pro_expires_at" in cols:
                    patch_specs.append((("pro_expires_at",), user.get("pro_expires_at") or None))
                if "updated_at" in cols:
                    patch_specs.append((("updated_at",), user.get("updated_at") or now_iso))
            updated = self._rest_update("users", match_params, patch_specs, skip_none=False)
            if updated:
                return self._normalize_user_row(updated[0])
            logger.error("Supabase upsert_user update failed for %s: %s", clean_email, self.last_rest_error)
            return None

        insert_specs: list[tuple[tuple[str, ...], Any]] = [
            (("id",), valid_uuid),
            (("email",), clean_email),
            (("full_name",), full_name),
            (("password_hash",), pw_hash),
        ]
        if has_schema:
            if "user_id" in cols:
                insert_specs.append((("user_id",), valid_uuid))
            if "plan_tier" in cols or "tier" in cols:
                insert_specs.append((("plan_tier", "tier"), str(user.get("plan_tier") or "free").strip().lower()))
            if "pro_code" in cols:
                insert_specs.append((("pro_code",), str(user.get("pro_code") or "").strip().upper() or None))
            if "pro_expires_at" in cols:
                insert_specs.append((("pro_expires_at",), user.get("pro_expires_at") or None))
            if "created_at" in cols:
                insert_specs.append((("created_at",), user.get("created_at") or now_iso))
            if "updated_at" in cols:
                insert_specs.append((("updated_at",), user.get("updated_at") or now_iso))

        inserted = self._rest_insert("users", insert_specs, skip_none=True)
        if inserted is not None:
            return self._normalize_user_row(inserted)
        logger.error("Supabase upsert_user insert failed for %s: %s", clean_email, self.last_rest_error)
        return None

    def update_user_pro_plan(
        self,
        email: str,
        *,
        plan_tier: str,
        pro_code: str | None = None,
        pro_expires_at: str | None = None,
    ) -> dict[str, Any] | None:
        """Update ``plan_tier``, ``pro_code``, and ``pro_expires_at`` on a matching user row."""
        clean_email = (email or "").strip().lower()
        if not self.configured or not clean_email:
            return None
        existing_rows = self._rest_select(
            "users",
            params={"email": f"ilike.{clean_email}", "limit": "1"},
        )
        if not existing_rows:
            return None
        raw_row = existing_rows[0]
        if raw_row.get("id") is not None:
            match_params = {"id": f"eq.{raw_row['id']}"}
        else:
            match_params = {"email": f"eq.{raw_row.get('email') or clean_email}"}

        field_specs: list[tuple[tuple[str, ...], Any]] = [
            (("plan_tier", "tier"), (plan_tier or "free").strip().lower()),
            (("pro_code",), (pro_code or "").strip().upper() or None),
            (("pro_expires_at",), pro_expires_at or None),
            (("updated_at",), _utc_now_iso()),
        ]
        updated = self._rest_update("users", match_params, field_specs, skip_none=False)
        if updated:
            return self._normalize_user_row(updated[0])
        return None

    def list_users(
        self,
        limit: int = 500,
        *,
        include_password_hash: bool = False,
    ) -> list[dict[str, Any]] | None:
        """Fetch registered users from Supabase ``users`` (never exposes password_hash by default)."""
        if not self.configured:
            return None
        rows = self._rest_select(
            "users",
            params={"limit": str(max(1, int(limit)))},
        )
        if rows is None:
            return None
        out: list[dict[str, Any]] = []
        for raw in rows:
            norm = self._normalize_user_row(raw)
            if not include_password_hash:
                norm.pop("password_hash", None)
            out.append(norm)
        return out

    # ------------------------------------------------------------------
    # Website Visitor & Chat Analytics (`site_events` table)
    # ------------------------------------------------------------------

    def insert_site_event(
        self,
        event_type: str,
        visitor_hash: str,
        plan_tier: str = "free",
        path: str = "/",
    ) -> bool:
        """Insert a lightweight analytics event into Supabase ``public.site_events``."""
        if not self.configured:
            return False
        field_specs: list[tuple[tuple[str, ...], Any]] = [
            (("event_type",), str(event_type or "page_view").strip()[:64]),
            (("visitor_hash",), str(visitor_hash or "").strip()[:64]),
            (("plan_tier",), str(plan_tier or "free").strip().lower()[:32]),
            (("path",), str(path or "/").strip()[:256] or "/"),
        ]
        inserted = self._rest_insert("site_events", field_specs, skip_none=True)
        return inserted is not None

    def list_site_events(self, limit: int = 5000) -> list[dict[str, Any]] | None:
        """Fetch recent analytics events from Supabase ``public.site_events``."""
        if not self.configured:
            return None
        lim_str = str(max(1, int(limit)))
        rows = self._rest_select(
            "site_events",
            params={
                "select": "event_type,visitor_hash,plan_tier,path,created_at",
                "order": "created_at.desc",
                "limit": lim_str,
            },
        )
        if rows is None:
            rows = self._rest_select("site_events", params={"limit": lim_str})
        return rows


__all__ = [
    "DEFAULT_BUCKET",
    "DEFAULT_PROOFS_BUCKET",
    "StudioStorage",
    "clear_schema_cache",
]
