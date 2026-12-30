"""Workspace Store for RF Projects, Custom Skills, Skill Toggles, and Plugins & Connectors.

Persists local state thread-safely under ``outputs/_workspaces/``:
- ``projects.json``
- ``custom_skills.json``
- ``skill_toggles.json``
- ``plugins.json``

When ``SUPABASE_URL`` and ``SUPABASE_KEY`` are configured, transparently syncs
``projects`` and ``custom_skills`` to Supabase Postgres via ``06_storage.cloud_store``
while keeping local JSON fallback always operational.
"""

from __future__ import annotations

import ast
import copy
import importlib
import io
import json
import re
import sys
import threading
import urllib.parse
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WEB_APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = WEB_APP_DIR.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
WORKSPACES_DIR = OUTPUTS_DIR / "_workspaces"
RF_ANALYSES_DIR = OUTPUTS_DIR / "_rf_analyses"
SKILL_RUNS_DIR = OUTPUTS_DIR / "_skill_runs"

PROJECTS_FILE = WORKSPACES_DIR / "projects.json"
CUSTOM_SKILLS_FILE = WORKSPACES_DIR / "custom_skills.json"
SKILL_TOGGLES_FILE = WORKSPACES_DIR / "skill_toggles.json"
PLUGINS_FILE = WORKSPACES_DIR / "plugins.json"

_LOCK = threading.Lock()
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")

# ---------------------------------------------------------------------------
# Starter Project Templates
# ---------------------------------------------------------------------------

PROJECT_STARTER_TEMPLATES: tuple[dict[str, str], ...] = (
    {
        "id": "tpl_5g_mimo_3_5ghz",
        "name": "5G MIMO 3.5 GHz",
        "description": (
            "Sub-6 GHz n78 2x2 / 4x4 MIMO microstrip patch array with DGS dumbbell "
            "decoupling for high inter-port isolation and low ECC."
        ),
        "substrate": "Rogers RO4350B (εr=3.66, tanδ=0.0037, h=0.762 mm)",
        "target_band": "3.3–3.8 GHz (5G NR n78, f0=3.5 GHz)",
        "solver": "Ansys HFSS",
        "instructions": (
            "Design for 3.5 GHz (5G NR n78) with |S11| <= -10 dB across 3.4–3.6 GHz, "
            "mutual coupling |S21| <= -20 dB, and ECC < 0.05. Always account for RO4350B "
            "dispersion, 50 Ω inset-feed matching, and lambda/4 radiation box clearance."
        ),
    },
    {
        "id": "tpl_xband_waveguide",
        "name": "X-Band Waveguide",
        "description": (
            "WR-90 rectangular waveguide TE10 mode design, coax-to-waveguide launches, "
            "and aperture/horn transitions across 8.2–12.4 GHz."
        ),
        "substrate": "Air-Filled WR-90 Copper/Aluminum (a=22.86 mm, b=10.16 mm)",
        "target_band": "8.2–12.4 GHz (X-Band WR-90, fc10=6.557 GHz)",
        "solver": "Ansys HFSS",
        "instructions": (
            "Maintain unimodal TE10 propagation (fc10 = 6.557 GHz, fc20 = 13.114 GHz) in "
            "WR-90 geometry. Use wave ports with explicit E-field integration lines, de-embed "
            "reference planes to discontinuities, and track guide wavelength and wall loss."
        ),
    },
    {
        "id": "tpl_hfss_pyaedt_automation",
        "name": "HFSS PyAEDT Automation",
        "description": (
            "Scriptable Ansys HFSS DrivenModal workflows with parameterized geometry, "
            "Optimetrics sweeps, and automated Touchstone (.s2p) export via PyAEDT."
        ),
        "substrate": "Rogers RT/duroid 5880 (εr=2.20, tanδ=0.0009, h=1.575 mm)",
        "target_band": "2.4 GHz / 10 GHz / 28 GHz Parametric",
        "solver": "Ansys HFSS (PyAEDT)",
        "instructions": (
            "Generate clean, PEP8, ast-valid PyAEDT (ansys.aedt.core.Hfss) scripts with "
            "named project variables, MaxDeltaS <= 0.01 adaptive convergence, interpolating "
            "frequency sweeps, and reproducible Touchstone S-parameter export."
        ),
    },
)

# ---------------------------------------------------------------------------
# Built-In Plugin Definitions
# ---------------------------------------------------------------------------

_BUILTIN_PLUGIN_SPECS: tuple[dict[str, Any], ...] = (
    {
        "id": "hfss_pyaedt_bridge",
        "name": "Ansys HFSS / PyAEDT Local Bridge",
        "category": "em_solver",
        "description": (
            "Generate a local PyAEDT bridge runner script to launch Ansys HFSS, run "
            "DrivenModal sweeps, and export Touchstone files directly from your workstation."
        ),
        "default_enabled": True,
        "default_config": {
            "aedt_version": "2024.2",
            "non_graphical": False,
            "num_cores": 4,
        },
    },
    {
        "id": "touchstone_vna_importer",
        "name": "Touchstone VNA / HFSS Importer",
        "category": "measurement",
        "description": (
            "Import .s1p, .s2p, and .s4p S-parameter measurements from lab VNAs or Ansys HFSS "
            "for automated return loss, VSWR, isolation, and L-match synthesis."
        ),
        "default_enabled": True,
        "default_config": {
            "default_z0_ohm": 50.0,
            "supported_formats": [".s1p", ".s2p", ".s4p"],
        },
    },
    {
        "id": "github_oss_exporter",
        "name": "GitHub Open-Source Exporter",
        "category": "export",
        "description": (
            "Package RF projects, PyAEDT scripts, and S-parameter summaries into reproducible "
            "ZIP bundles ready for GitHub repositories with README and license metadata."
        ),
        "default_enabled": True,
        "default_config": {
            "default_license": "MIT",
            "include_readme": True,
        },
    },
    {
        "id": "supabase_cloud_sync",
        "name": "Supabase Cloud Sync",
        "category": "cloud_storage",
        "description": (
            "Synchronize RF study concepts, workspace projects, custom skills, and exported "
            "study artifacts with Supabase Postgres and Storage buckets."
        ),
        "default_enabled": True,
        "default_config": {},
    },
    {
        "id": "custom_webhook_mcp",
        "name": "Custom Webhook / MCP Tool Connector",
        "category": "connector",
        "description": (
            "Connect an external REST webhook or Model Context Protocol (MCP) tool endpoint "
            "for custom RF lab instruments, solvers, or automation pipelines."
        ),
        "default_enabled": False,
        "default_config": {
            "endpoint_url": "",
            "auth_token": "",
            "protocol": "rest",
        },
    },
)

_PLUGIN_SPECS_BY_ID: dict[str, dict[str, Any]] = {
    spec["id"]: spec for spec in _BUILTIN_PLUGIN_SPECS
}


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slugify(text: str, fallback: str = "rf_item") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", (text or "").strip().lower()).strip("_")
    return cleaned[:48] if cleaned else fallback


def _validate_workspace_id(raw_id: str | None, label: str = "ID") -> str:
    cleaned = (raw_id or "").strip()
    if (
        not cleaned
        or "\x00" in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
        or not _SAFE_ID_RE.match(cleaned)
    ):
        raise ValueError(f"Invalid {label}: {raw_id!r}")
    return cleaned


def _sanitize_zip_entry_name(raw_name: str | None, fallback: str = "artifact") -> str:
    leaf = (raw_name or "").replace("\\", "/").split("/")[-1].strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", leaf).lstrip(".")
    if not cleaned or cleaned in (".", ".."):
        return fallback
    return cleaned[:96]


def _ensure_project_root_in_path() -> None:
    root_str = str(PROJECT_ROOT)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)


def _get_storage_instance() -> Any | None:
    """Return a ``StudioStorage`` instance (configured or local), or None on import error."""
    _ensure_project_root_in_path()
    try:
        cloud_mod = importlib.import_module("06_storage.cloud_store")
        return cloud_mod.StudioStorage(OUTPUTS_DIR)
    except Exception:
        return None


def _get_cloud_storage() -> Any | None:
    """Return a configured ``StudioStorage`` instance when Supabase env vars are set."""
    storage = _get_storage_instance()
    if storage is not None and getattr(storage, "configured", False):
        return storage
    return None


def _read_json_file(path: Path, default: Any) -> Any:
    if not path.is_file():
        return copy.deepcopy(default)
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(parsed, type(default)):
            return parsed
    except Exception:
        pass
    return copy.deepcopy(default)


def _write_json_file(path: Path, data: Any) -> None:
    WORKSPACES_DIR.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(data, indent=2, ensure_ascii=False)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(serialized, encoding="utf-8")
    tmp_path.replace(path)


def _normalize_keywords(raw: list[str] | str | None) -> list[str]:
    items: list[str] = []
    if isinstance(raw, list):
        candidates = [str(item) for item in raw]
    elif isinstance(raw, str):
        candidates = re.split(r"[,\n;]+", raw)
    else:
        candidates = []

    seen: set[str] = set()
    for cand in candidates:
        cleaned = cand.strip()
        lower = cleaned.lower()
        if cleaned and lower not in seen:
            seen.add(lower)
            items.append(cleaned)
    return items


def _normalize_project_dict(raw: dict[str, Any]) -> dict[str, Any]:
    pid = str(raw.get("id") or raw.get("project_id") or "").strip()
    created_at = str(raw.get("created_at") or _utc_now_iso())
    updated_at = str(raw.get("updated_at") or created_at)
    return {
        "id": pid,
        "name": str(raw.get("name") or "Untitled RF Project").strip(),
        "description": str(raw.get("description") or "").strip(),
        "substrate": str(raw.get("substrate") or "Rogers RO4350B").strip(),
        "target_band": str(raw.get("target_band") or "3.5 GHz (5G n78)").strip(),
        "solver": str(raw.get("solver") or "Ansys HFSS").strip(),
        "instructions": str(raw.get("instructions") or "").strip(),
        "threads": list(raw.get("threads") or []) if isinstance(raw.get("threads"), list) else [],
        "scans": list(raw.get("scans") or []) if isinstance(raw.get("scans"), list) else [],
        "scripts": list(raw.get("scripts") or []) if isinstance(raw.get("scripts"), list) else [],
        "created_at": created_at,
        "updated_at": updated_at,
    }


def _normalize_custom_skill_dict(raw: dict[str, Any]) -> dict[str, Any]:
    sid = str(raw.get("id") or raw.get("skill_id") or "").strip()
    created_at = str(raw.get("created_at") or _utc_now_iso())
    updated_at = str(raw.get("updated_at") or created_at)
    return {
        "id": sid,
        "name": str(raw.get("name") or "Untitled Custom Skill").strip(),
        "description": str(raw.get("description") or "").strip(),
        "trigger_keywords": _normalize_keywords(raw.get("trigger_keywords")),
        "system_instructions": str(raw.get("system_instructions") or "").strip(),
        "enabled": bool(raw.get("enabled", True)),
        "category": str(raw.get("category") or "custom").strip() or "custom",
        "builtin": False,
        "tier_required": "free",
        "downloadable_ext": ".md",
        "created_at": created_at,
        "updated_at": updated_at,
    }


# ---------------------------------------------------------------------------
# 1. Projects CRUD, Linking, Context Prompt & ZIP Export
# ---------------------------------------------------------------------------


def _load_local_projects_locked() -> list[dict[str, Any]]:
    raw_list = _read_json_file(PROJECTS_FILE, [])
    projects = [
        _normalize_project_dict(item)
        for item in raw_list
        if isinstance(item, dict) and (item.get("id") or item.get("project_id"))
    ]
    projects.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
    return projects


def _save_local_projects_locked(projects: list[dict[str, Any]]) -> None:
    projects_sorted = sorted(
        [_normalize_project_dict(p) for p in projects if p.get("id")],
        key=lambda item: item.get("updated_at") or "",
        reverse=True,
    )
    _write_json_file(PROJECTS_FILE, projects_sorted)


def list_projects() -> dict[str, Any]:
    """List workspace projects with starter templates and active storage backend."""
    cloud = _get_cloud_storage()
    if cloud is not None:
        remote_rows = cloud.list_projects(limit=200)
        if remote_rows is not None:
            projects = [_normalize_project_dict(r) for r in remote_rows]
            projects.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
            with _LOCK:
                _save_local_projects_locked(projects)
            return {
                "projects": projects,
                "templates": [dict(tpl) for tpl in PROJECT_STARTER_TEMPLATES],
                "storage_backend": "supabase",
            }

    with _LOCK:
        projects = _load_local_projects_locked()
    return {
        "projects": projects,
        "templates": [dict(tpl) for tpl in PROJECT_STARTER_TEMPLATES],
        "storage_backend": "local",
    }


def get_project(project_id: str) -> dict[str, Any] | None:
    """Return a single workspace project by ID, or None if not found."""
    pid = _validate_workspace_id(project_id, "project_id")

    cloud = _get_cloud_storage()
    if cloud is not None:
        remote = cloud.get_project(pid)
        if remote is not None:
            return _normalize_project_dict(remote)

    with _LOCK:
        for proj in _load_local_projects_locked():
            if proj["id"] == pid:
                return copy.deepcopy(proj)
    return None


def create_project(
    *,
    name: str,
    description: str = "",
    substrate: str = "Rogers RO4350B",
    target_band: str = "3.5 GHz (5G n78)",
    solver: str = "Ansys HFSS",
    instructions: str = "",
) -> dict[str, Any]:
    """Create and persist a new RF workspace project."""
    if any("\x00" in (val or "") for val in (name, description, substrate, target_band, solver, instructions)):
        raise ValueError("Project fields must not contain null bytes.")
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Project name cannot be empty.")

    now_iso = _utc_now_iso()
    project = _normalize_project_dict(
        {
            "id": f"proj_{uuid.uuid4().hex[:10]}",
            "name": clean_name,
            "description": (description or "").strip(),
            "substrate": (substrate or "Rogers RO4350B").strip(),
            "target_band": (target_band or "3.5 GHz (5G n78)").strip(),
            "solver": (solver or "Ansys HFSS").strip(),
            "instructions": (instructions or "").strip(),
            "threads": [],
            "scans": [],
            "scripts": [],
            "created_at": now_iso,
            "updated_at": now_iso,
        }
    )

    with _LOCK:
        projects = _load_local_projects_locked()
        projects.insert(0, project)
        _save_local_projects_locked(projects)

    cloud = _get_cloud_storage()
    if cloud is not None:
        synced = cloud.upsert_project(project)
        if synced is not None:
            return _normalize_project_dict(synced)

    return copy.deepcopy(project)


def update_project(project_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    """Update an existing workspace project; raises LookupError if not found."""
    pid = _validate_workspace_id(project_id, "project_id")
    if not isinstance(updates, dict):
        raise ValueError("Updates must be a dictionary.")

    existing = get_project(pid)
    if existing is None:
        raise LookupError(f"Project {pid!r} not found.")

    merged = dict(existing)
    if "name" in updates and updates["name"] is not None:
        raw_name = str(updates["name"])
        if "\x00" in raw_name:
            raise ValueError("Project name must not contain null bytes.")
        new_name = raw_name.strip()
        if not new_name:
            raise ValueError("Project name cannot be empty.")
        merged["name"] = new_name

    for str_field in ("description", "substrate", "target_band", "solver", "instructions"):
        if str_field in updates and updates[str_field] is not None:
            raw_val = str(updates[str_field])
            if "\x00" in raw_val:
                raise ValueError(f"Project {str_field} must not contain null bytes.")
            merged[str_field] = raw_val.strip()

    for list_field in ("threads", "scans", "scripts"):
        if list_field in updates and isinstance(updates[list_field], list):
            merged[list_field] = list(updates[list_field])

    merged["updated_at"] = _utc_now_iso()
    normalized = _normalize_project_dict(merged)

    with _LOCK:
        projects = _load_local_projects_locked()
        replaced = False
        for idx, item in enumerate(projects):
            if item["id"] == pid:
                projects[idx] = normalized
                replaced = True
                break
        if not replaced:
            projects.insert(0, normalized)
        _save_local_projects_locked(projects)

    cloud = _get_cloud_storage()
    if cloud is not None:
        synced = cloud.upsert_project(normalized)
        if synced is not None:
            return _normalize_project_dict(synced)

    return copy.deepcopy(normalized)


def delete_project(project_id: str) -> bool:
    """Delete a workspace project by ID; raises LookupError if not found."""
    pid = _validate_workspace_id(project_id, "project_id")

    found_local = False
    with _LOCK:
        projects = _load_local_projects_locked()
        remaining = [p for p in projects if p["id"] != pid]
        if len(remaining) != len(projects):
            found_local = True
            _save_local_projects_locked(remaining)

    found_remote = False
    cloud = _get_cloud_storage()
    if cloud is not None:
        existing_remote = cloud.get_project(pid)
        if existing_remote is not None:
            found_remote = True
            cloud.delete_project(pid)

    if not found_local and not found_remote:
        raise LookupError(f"Project {pid!r} not found.")
    return True


def link_project_item(project_id: str, item_type: str, item: dict[str, Any]) -> dict[str, Any]:
    """Link a study thread, Touchstone scan, or skill script to a project (deduplicated)."""
    norm_type = (item_type or "").strip().lower()
    type_map = {
        "thread": ("threads", ("slug", "id")),
        "scan": ("scans", ("analysis_id", "id")),
        "script": ("scripts", ("run_id", "id", "filename")),
    }
    if norm_type not in type_map:
        raise ValueError(
            f"Unsupported item_type {item_type!r}. Expected one of: 'thread', 'scan', 'script'."
        )
    if not isinstance(item, dict) or not item:
        raise ValueError("Linked item payload must be a non-empty dictionary.")

    existing = get_project(project_id)
    if existing is None:
        raise LookupError(f"Project {project_id!r} not found.")

    list_key, dedupe_keys = type_map[norm_type]
    dedupe_val = ""
    for key in dedupe_keys:
        val = item.get(key)
        if val is not None and str(val).strip():
            dedupe_val = str(val).strip()
            break
    if not dedupe_val:
        raise ValueError(
            f"Linked {norm_type} item must include one of {dedupe_keys}."
        )

    entry = dict(item)
    entry.setdefault("linked_at", _utc_now_iso())

    items_list = list(existing.get(list_key) or [])
    matched_idx: int | None = None
    for idx, current in enumerate(items_list):
        if not isinstance(current, dict):
            continue
        cur_val = ""
        for key in dedupe_keys:
            val = current.get(key)
            if val is not None and str(val).strip():
                cur_val = str(val).strip()
                break
        if cur_val and cur_val == dedupe_val:
            matched_idx = idx
            break

    if matched_idx is not None:
        merged_entry = dict(items_list[matched_idx])
        merged_entry.update(entry)
        items_list[matched_idx] = merged_entry
    else:
        items_list.insert(0, entry)

    return update_project(project_id, {list_key: items_list})


def build_project_context_prompt(project_id: str | None) -> str:
    """Format active RF project metadata and instructions for LLM ``extra_context``."""
    if not project_id:
        return ""
    project = get_project(project_id)
    if project is None:
        return ""

    lines = [
        f"Active RF Workspace Project: {project['name']} (`{project['id']}`)",
        f"- Substrate / Dielectric: {project['substrate']}",
        f"- Target Frequency Band: {project['target_band']}",
        f"- Primary EM Solver / Flow: {project['solver']}",
    ]
    if project.get("description"):
        lines.append(f"- Project Description: {project['description']}")
    if project.get("instructions"):
        lines.append(f"- Custom RF Engineering Instructions: {project['instructions']}")
    return "\n".join(lines)


def _safe_child_path(base_dir: Path, *parts: str) -> Path | None:
    try:
        base_resolved = base_dir.resolve()
        candidate = base_resolved
        for part in parts:
            cleaned = (part or "").strip()
            if not cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned:
                return None
            if not _SAFE_ID_RE.match(cleaned):
                return None
            candidate = (candidate / cleaned).resolve()
        candidate.relative_to(base_resolved)
        return candidate
    except Exception:
        return None


def _summarize_scan_markdown(analysis_id: str, data: dict[str, Any]) -> str:
    filename = str(data.get("filename") or f"{analysis_id}.s2p")
    n_ports = data.get("ports") or data.get("n_ports") or "N/A"
    z0 = data.get("z0_ohm") or data.get("z0") or 50.0
    freq_range = data.get("freq_range_ghz") or data.get("frequency_range_ghz") or ""
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}

    lines = [
        f"# Touchstone S-Parameter Scan Summary — `{filename}`",
        "",
        f"- **Analysis ID:** `{analysis_id}`",
        f"- **Ports:** {n_ports}",
        f"- **Reference Impedance ($Z_0$):** {z0} Ω",
    ]
    if freq_range:
        lines.append(f"- **Frequency Range:** {freq_range}")
    if summary:
        lines.append("")
        lines.append("## Key RF Metrics")
        for key, val in summary.items():
            lines.append(f"- **{key}:** {val}")
    return "\n".join(lines) + "\n"


def build_project_export_zip(project_id: str) -> tuple[str, bytes]:
    """Build an in-memory ZIP bundle for a workspace project.

    Includes ``README.md``, ``project_spec.json``, linked scripts from
    ``outputs/_skill_runs/``, and linked scan summaries from ``outputs/_rf_analyses/``.
    """
    project = get_project(project_id)
    if project is None:
        raise LookupError(f"Project {project_id!r} not found.")

    plugins_by_id = {p["id"]: p for p in list_plugins()}
    oss_cfg = (plugins_by_id.get("github_oss_exporter") or {}).get("config") or {}
    default_license = str(oss_cfg.get("default_license") or "MIT")

    safe_proj_id = _sanitize_zip_entry_name(project["id"], "project")
    zip_filename = _sanitize_zip_entry_name(f"{_slugify(project['name'], 'rf_project')}_{safe_proj_id}.zip", "rf_project.zip")
    buf = io.BytesIO()

    included_scripts: list[str] = []
    included_scans: list[str] = []

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 1. Collect linked scripts from outputs/_skill_runs/<run_id>/
        for script_entry in project.get("scripts") or []:
            if not isinstance(script_entry, dict):
                continue
            run_id = str(script_entry.get("run_id") or script_entry.get("id") or "").strip()
            added_for_entry = False
            if run_id:
                run_dir = _safe_child_path(SKILL_RUNS_DIR, run_id)
                if run_dir is not None and run_dir.is_dir():
                    meta_path = run_dir / "meta.json"
                    candidate_files: list[Path] = []
                    if meta_path.is_file():
                        try:
                            meta = json.loads(meta_path.read_text(encoding="utf-8"))
                            art_name = meta.get("artifact_filename")
                            if art_name:
                                leaf_art = _sanitize_zip_entry_name(str(art_name), "")
                                p = _safe_child_path(run_dir, leaf_art) if leaf_art else None
                                if p is not None and p.is_file():
                                    candidate_files.append(p)
                        except Exception:
                            pass
                    for child in sorted(run_dir.iterdir()):
                        if (
                            child.is_file()
                            and child.name != "meta.json"
                            and child.suffix.lower() in (".py", ".md", ".txt", ".json")
                            and child not in candidate_files
                        ):
                            candidate_files.append(child)
                    for fpath in candidate_files:
                        safe_run = _sanitize_zip_entry_name(run_id, "run")
                        safe_leaf = _sanitize_zip_entry_name(fpath.name, "script.py")
                        arcname = f"scripts/{safe_run}_{safe_leaf}"
                        zf.writestr(arcname, fpath.read_bytes())
                        included_scripts.append(arcname)
                        added_for_entry = True

            if not added_for_entry and script_entry.get("content") and script_entry.get("filename"):
                safe_fname = _sanitize_zip_entry_name(str(script_entry["filename"]), "script.py")
                arcname = f"scripts/{safe_fname}"
                zf.writestr(arcname, str(script_entry["content"]).encode("utf-8"))
                included_scripts.append(arcname)

        # 2. Collect linked scan summaries from outputs/_rf_analyses/<analysis_id>.json
        for scan_entry in project.get("scans") or []:
            if not isinstance(scan_entry, dict):
                continue
            analysis_id = str(scan_entry.get("analysis_id") or scan_entry.get("id") or "").strip()
            if not analysis_id:
                continue
            scan_json_path = _safe_child_path(RF_ANALYSES_DIR, f"{analysis_id}.json")
            if scan_json_path is not None and scan_json_path.is_file():
                try:
                    raw_text = scan_json_path.read_text(encoding="utf-8")
                    scan_data = json.loads(raw_text)
                    safe_aid = _sanitize_zip_entry_name(analysis_id, "scan")
                    arc_json = f"scans/{safe_aid}_summary.json"
                    arc_md = f"scans/{safe_aid}_summary.md"
                    zf.writestr(arc_json, raw_text.encode("utf-8"))
                    zf.writestr(
                        arc_md,
                        _summarize_scan_markdown(analysis_id, scan_data).encode("utf-8"),
                    )
                    included_scans.append(arc_json)
                except Exception:
                    pass

        # 3. project_spec.json
        spec_payload = {
            **project,
            "license": default_license,
            "exported_at": _utc_now_iso(),
            "included_scripts": included_scripts,
            "included_scans": included_scans,
        }
        zf.writestr(
            "project_spec.json",
            json.dumps(spec_payload, indent=2, ensure_ascii=False).encode("utf-8"),
        )

        # 4. README.md
        thread_lines = [
            f"- `{t.get('slug') or t.get('id')}` — {t.get('title') or t.get('slug') or 'Study Thread'}"
            for t in (project.get("threads") or [])
            if isinstance(t, dict)
        ]
        scan_lines = [
            f"- `{s.get('analysis_id') or s.get('id')}` — {s.get('filename') or s.get('title') or 'Touchstone Scan'}"
            for s in (project.get("scans") or [])
            if isinstance(s, dict)
        ]
        script_lines = [
            f"- `{sc.get('run_id') or sc.get('id')}` — {sc.get('filename') or sc.get('title') or 'RF Script'}"
            for sc in (project.get("scripts") or [])
            if isinstance(sc, dict)
        ]

        readme_sections = [
            f"# {project['name']}",
            "",
            project.get("description") or "RF & Telecom Concept Studio engineering project bundle.",
            "",
            "## RF Engineering Specification",
            f"- **Project ID:** `{project['id']}`",
            f"- **Substrate:** {project['substrate']}",
            f"- **Target Frequency Band:** {project['target_band']}",
            f"- **EM Solver / Workflow:** {project['solver']}",
            f"- **License:** {default_license}",
            "",
            "## Custom Design Instructions",
            project.get("instructions") or "_No custom instructions specified._",
            "",
            "## Linked Study Threads",
            "\n".join(thread_lines) if thread_lines else "_No study threads linked yet._",
            "",
            "## Linked Touchstone Scans",
            "\n".join(scan_lines) if scan_lines else "_No Touchstone scans linked yet._",
            "",
            "## Linked Automation Scripts",
            "\n".join(script_lines) if script_lines else "_No scripts linked yet._",
            "",
            "## Bundle Contents",
            "- `README.md` — Project overview and RF design specification",
            "- `project_spec.json` — Machine-readable workspace metadata",
            f"- `scripts/` — {len(included_scripts)} exported automation script(s)",
            f"- `scans/` — {len(included_scans)} Touchstone scan summary bundle(s)",
            "",
        ]
        zf.writestr("README.md", "\n".join(readme_sections).encode("utf-8"))

    return zip_filename, buf.getvalue()


# ---------------------------------------------------------------------------
# 2. Skills Hub: Custom Skills CRUD, Built-In/Custom Toggles & Execution
# ---------------------------------------------------------------------------


def _load_local_custom_skills_locked() -> list[dict[str, Any]]:
    raw_list = _read_json_file(CUSTOM_SKILLS_FILE, [])
    skills = [
        _normalize_custom_skill_dict(item)
        for item in raw_list
        if isinstance(item, dict) and (item.get("id") or item.get("skill_id"))
    ]
    skills.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
    return skills


def _save_local_custom_skills_locked(skills: list[dict[str, Any]]) -> None:
    skills_sorted = sorted(
        [_normalize_custom_skill_dict(s) for s in skills if s.get("id")],
        key=lambda item: item.get("updated_at") or "",
        reverse=True,
    )
    _write_json_file(CUSTOM_SKILLS_FILE, skills_sorted)


def _load_toggles_locked() -> dict[str, bool]:
    raw = _read_json_file(SKILL_TOGGLES_FILE, {})
    return {str(k): bool(v) for k, v in raw.items() if str(k).strip()}


def get_skill_toggles() -> dict[str, bool]:
    """Return mapping of ``skill_id -> enabled`` for built-in and custom skills."""
    with _LOCK:
        return _load_toggles_locked()


def list_custom_skills() -> list[dict[str, Any]]:
    """List user-created custom RF skills (Supabase if configured, else local JSON)."""
    cloud = _get_cloud_storage()
    skills: list[dict[str, Any]] | None = None
    if cloud is not None:
        remote = cloud.list_custom_skills(limit=200)
        if remote is not None:
            skills = [_normalize_custom_skill_dict(r) for r in remote]
            skills.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
            with _LOCK:
                _save_local_custom_skills_locked(skills)

    with _LOCK:
        if skills is None:
            skills = _load_local_custom_skills_locked()
        toggles = _load_toggles_locked()

    result: list[dict[str, Any]] = []
    for skill in skills:
        entry = copy.deepcopy(skill)
        if entry["id"] in toggles:
            entry["enabled"] = bool(toggles[entry["id"]])
        result.append(entry)
    return result


def get_custom_skill(skill_id: str) -> dict[str, Any] | None:
    """Fetch a single custom RF skill by ID, or return None if not found."""
    sid = _validate_workspace_id(skill_id, "skill_id")

    skill: dict[str, Any] | None = None
    cloud = _get_cloud_storage()
    if cloud is not None:
        remote = cloud.get_custom_skill(sid)
        if remote is not None:
            skill = _normalize_custom_skill_dict(remote)

    with _LOCK:
        if skill is None:
            for item in _load_local_custom_skills_locked():
                if item["id"] == sid:
                    skill = copy.deepcopy(item)
                    break
        toggles = _load_toggles_locked()

    if skill is not None and skill["id"] in toggles:
        skill["enabled"] = bool(toggles[skill["id"]])
    return skill


def create_custom_skill(
    *,
    name: str,
    description: str,
    trigger_keywords: list[str] | str,
    system_instructions: str,
    enabled: bool = True,
    category: str = "custom",
) -> dict[str, Any]:
    """Create and persist a custom RF skill."""
    if any("\x00" in (val or "") for val in (name, description, system_instructions, category)):
        raise ValueError("Custom skill fields must not contain null bytes.")
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Custom skill name cannot be empty.")
    clean_instructions = (system_instructions or "").strip()
    if not clean_instructions:
        raise ValueError("Custom skill system_instructions cannot be empty.")

    now_iso = _utc_now_iso()
    skill = _normalize_custom_skill_dict(
        {
            "id": f"skill_{uuid.uuid4().hex[:10]}",
            "name": clean_name,
            "description": (description or "").strip(),
            "trigger_keywords": _normalize_keywords(trigger_keywords),
            "system_instructions": clean_instructions,
            "enabled": bool(enabled),
            "category": (category or "custom").strip() or "custom",
            "created_at": now_iso,
            "updated_at": now_iso,
        }
    )

    with _LOCK:
        skills = _load_local_custom_skills_locked()
        skills.insert(0, skill)
        _save_local_custom_skills_locked(skills)
        toggles = _load_toggles_locked()
        toggles[skill["id"]] = bool(skill["enabled"])
        _write_json_file(SKILL_TOGGLES_FILE, toggles)

    cloud = _get_cloud_storage()
    if cloud is not None:
        synced = cloud.upsert_custom_skill(skill)
        if synced is not None:
            return _normalize_custom_skill_dict(synced)

    return copy.deepcopy(skill)


def update_custom_skill(skill_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    """Update an existing custom RF skill; raises LookupError if missing."""
    sid = _validate_workspace_id(skill_id, "skill_id")
    if not isinstance(updates, dict):
        raise ValueError("Updates must be a dictionary.")

    existing = get_custom_skill(sid)
    if existing is None:
        raise LookupError(f"Custom skill {sid!r} not found.")

    merged = dict(existing)
    if "name" in updates and updates["name"] is not None:
        raw_name = str(updates["name"])
        if "\x00" in raw_name:
            raise ValueError("Custom skill name must not contain null bytes.")
        new_name = raw_name.strip()
        if not new_name:
            raise ValueError("Custom skill name cannot be empty.")
        merged["name"] = new_name

    if "system_instructions" in updates and updates["system_instructions"] is not None:
        raw_inst = str(updates["system_instructions"])
        if "\x00" in raw_inst:
            raise ValueError("Custom skill system_instructions must not contain null bytes.")
        new_inst = raw_inst.strip()
        if not new_inst:
            raise ValueError("Custom skill system_instructions cannot be empty.")
        merged["system_instructions"] = new_inst

    if "description" in updates and updates["description"] is not None:
        merged["description"] = str(updates["description"]).strip()

    if "category" in updates and updates["category"] is not None:
        merged["category"] = str(updates["category"]).strip() or "custom"

    if "trigger_keywords" in updates and updates["trigger_keywords"] is not None:
        merged["trigger_keywords"] = _normalize_keywords(updates["trigger_keywords"])

    if "enabled" in updates and updates["enabled"] is not None:
        merged["enabled"] = bool(updates["enabled"])

    merged["updated_at"] = _utc_now_iso()
    normalized = _normalize_custom_skill_dict(merged)

    with _LOCK:
        skills = _load_local_custom_skills_locked()
        replaced = False
        for idx, item in enumerate(skills):
            if item["id"] == sid:
                skills[idx] = normalized
                replaced = True
                break
        if not replaced:
            skills.insert(0, normalized)
        _save_local_custom_skills_locked(skills)
        toggles = _load_toggles_locked()
        toggles[sid] = bool(normalized["enabled"])
        _write_json_file(SKILL_TOGGLES_FILE, toggles)

    cloud = _get_cloud_storage()
    if cloud is not None:
        synced = cloud.upsert_custom_skill(normalized)
        if synced is not None:
            return _normalize_custom_skill_dict(synced)

    return copy.deepcopy(normalized)


def delete_custom_skill(skill_id: str) -> bool:
    """Delete a custom RF skill; raises LookupError if missing."""
    sid = _validate_workspace_id(skill_id, "skill_id")

    found_local = False
    with _LOCK:
        skills = _load_local_custom_skills_locked()
        remaining = [s for s in skills if s["id"] != sid]
        if len(remaining) != len(skills):
            found_local = True
            _save_local_custom_skills_locked(remaining)
        toggles = _load_toggles_locked()
        if sid in toggles:
            del toggles[sid]
            _write_json_file(SKILL_TOGGLES_FILE, toggles)

    found_remote = False
    cloud = _get_cloud_storage()
    if cloud is not None:
        existing_remote = cloud.get_custom_skill(sid)
        if existing_remote is not None:
            found_remote = True
            cloud.delete_custom_skill(sid)

    if not found_local and not found_remote:
        raise LookupError(f"Custom skill {sid!r} not found.")
    return True


def set_skill_enabled(skill_id: str, enabled: bool) -> dict[str, Any]:
    """Enable or disable any built-in or custom skill by ID."""
    sid = _validate_workspace_id(skill_id, "skill_id")

    flag = bool(enabled)
    updated_custom: dict[str, Any] | None = None

    with _LOCK:
        toggles = _load_toggles_locked()
        toggles[sid] = flag
        _write_json_file(SKILL_TOGGLES_FILE, toggles)

        skills = _load_local_custom_skills_locked()
        for idx, item in enumerate(skills):
            if item["id"] == sid:
                item["enabled"] = flag
                item["updated_at"] = _utc_now_iso()
                skills[idx] = item
                updated_custom = copy.deepcopy(item)
                _save_local_custom_skills_locked(skills)
                break

    if updated_custom is not None:
        cloud = _get_cloud_storage()
        if cloud is not None:
            cloud.upsert_custom_skill(updated_custom)

    return {
        "skill_id": sid,
        "enabled": flag,
        "toggles": get_skill_toggles(),
    }


def execute_custom_skill(
    skill: dict[str, Any],
    query: str,
    byok_keys: dict[str, str] | None = None,
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
) -> dict[str, Any]:
    """Execute a custom RF skill via ``01_explainer.model_router.route_chat``."""
    if not isinstance(skill, dict) or not skill.get("name"):
        raise ValueError("Invalid custom skill definition.")
    clean_query = (query or "").strip()
    if not clean_query:
        raise ValueError("Query cannot be empty when executing a custom skill.")

    _ensure_project_root_in_path()
    router = importlib.import_module("01_explainer.model_router")

    skill_id = str(skill.get("id") or _slugify(skill["name"], "custom_skill"))
    skill_name = str(skill["name"]).strip()
    description = str(skill.get("description") or "").strip()
    instructions = str(skill.get("system_instructions") or "").strip()
    keywords = _normalize_keywords(skill.get("trigger_keywords"))
    category = str(skill.get("category") or "custom").strip()

    extra_lines = [
        f"Custom RF Skill Active: {skill_name} (`{skill_id}`)",
        f"Category: {category}",
    ]
    if description:
        extra_lines.append(f"Skill Objective: {description}")
    if keywords:
        extra_lines.append("Trigger Keywords: " + ", ".join(keywords))
    if instructions:
        extra_lines.append("Mandatory Custom Skill Instructions:\n" + instructions)
    extra_context = "\n".join(extra_lines)

    chat_res = router.route_chat(
        clean_query,
        mode="pro_skills",
        byok_keys=byok_keys,
        extra_context=extra_context,
        preferred_provider=preferred_provider,
        preferred_model=preferred_model,
    )

    answer_md = str(chat_res.get("answer_markdown") or "").strip()
    thinking = str(
        chat_res.get("thinking_summary")
        or f"Executed custom RF skill '{skill_name}' via {chat_res.get('provider', 'offline')}."
    ).strip()

    short_query = clean_query if len(clean_query) <= 72 else clean_query[:69].rstrip() + "..."
    title = f"{skill_name}: {short_query}"
    artifact_filename = f"{_slugify(skill_name, 'custom_skill')}_report.md"

    artifact_header = "\n".join(
        [
            f"# {title}",
            "",
            f"- **Skill ID:** `{skill_id}`",
            f"- **Category:** `{category}`",
            f"- **AI Provider / Model:** `{chat_res.get('provider', 'offline')}` / `{chat_res.get('model', 'offline_rf_synthesizer')}`",
            f"- **Query:** {clean_query}",
            "",
            "---",
            "",
        ]
    )
    artifact_content = artifact_header + answer_md + "\n"

    checklist = [
        f"Confirm output satisfies custom skill '{skill_name}' engineering constraints.",
        "Verify all RF quantities use strict SI/RF units (GHz, MHz, dB, dBi, Ω, λ).",
        "Cross-check boundary, port impedance (50 Ω), and tolerance assumptions in Ansys HFSS or on a calibrated VNA.",
    ]

    return {
        "skill_id": skill_id,
        "skill_name": skill_name,
        "title": title,
        "thinking_summary": thinking,
        "markdown": answer_md,
        "artifact_filename": artifact_filename,
        "artifact_content": artifact_content,
        "artifact_media_type": "text/markdown; charset=utf-8",
        "parameters": {
            "query": clean_query,
            "category": category,
            "trigger_keywords": keywords,
            "provider": chat_res.get("provider", "offline"),
            "model": chat_res.get("model", "offline_rf_synthesizer"),
        },
        "checklist": checklist,
        "provider": chat_res.get("provider", "offline"),
        "model": chat_res.get("model", "offline_rf_synthesizer"),
        "citations": list(chat_res.get("citations") or []),
    }


# ---------------------------------------------------------------------------
# 3. Plugins & Connectors
# ---------------------------------------------------------------------------


def _load_plugin_overrides_locked() -> dict[str, dict[str, Any]]:
    raw = _read_json_file(PLUGINS_FILE, {})
    return {
        str(k): dict(v)
        for k, v in raw.items()
        if isinstance(v, dict) and str(k) in _PLUGIN_SPECS_BY_ID
    }


def _get_live_supabase_status() -> dict[str, Any]:
    storage = _get_storage_instance()
    if storage is not None:
        try:
            return dict(storage.get_status())
        except Exception:
            pass
    return {
        "backend": "local",
        "configured": False,
        "bucket": "rf-artifacts",
        "proofs_bucket": "student-proofs",
        "local_root": str(OUTPUTS_DIR),
    }


def _build_public_plugin_view(
    spec: dict[str, Any],
    override: dict[str, Any] | None,
    supabase_status: dict[str, Any],
) -> dict[str, Any]:
    pid = spec["id"]
    ov = override if isinstance(override, dict) else {}
    raw_cfg = copy.deepcopy(spec["default_config"])
    if isinstance(ov.get("config"), dict):
        raw_cfg.update(ov["config"])

    enabled = bool(ov.get("enabled", spec["default_enabled"]))
    updated_at = str(ov.get("updated_at") or "")

    if pid == "supabase_cloud_sync":
        is_configured = bool(supabase_status.get("configured"))
        enabled = bool(ov.get("enabled", is_configured))
        config_view: dict[str, Any] = {
            "backend": supabase_status.get("backend", "local"),
            "configured": is_configured,
            "bucket": supabase_status.get("bucket", "rf-artifacts"),
            "proofs_bucket": supabase_status.get("proofs_bucket", "student-proofs"),
            "buckets": [
                supabase_status.get("bucket", "rf-artifacts"),
                supabase_status.get("proofs_bucket", "student-proofs"),
            ],
            "tables": [
                "payment_requests",
                "pro_codes",
                "study_concepts",
                "projects",
                "custom_skills",
            ],
        }
        status = "connected" if (enabled and is_configured) else "standby"
    elif pid == "custom_webhook_mcp":
        raw_token = str(raw_cfg.get("auth_token") or "").strip()
        endpoint_url = str(raw_cfg.get("endpoint_url") or "").strip()
        protocol = str(raw_cfg.get("protocol") or "rest").strip().lower()
        if protocol not in ("rest", "mcp"):
            protocol = "rest"
        config_view = {
            "endpoint_url": endpoint_url,
            "auth_token": "",
            "has_auth_token": bool(raw_token),
            "protocol": protocol,
        }
        url_ok = _is_valid_http_url(endpoint_url)
        status = "connected" if (enabled and url_ok) else ("standby" if enabled else "disabled")
    else:
        config_view = raw_cfg
        status = "connected" if enabled else "disabled"

    return {
        "id": pid,
        "name": spec["name"],
        "category": spec["category"],
        "description": spec["description"],
        "enabled": enabled,
        "status": status,
        "config": config_view,
        "updated_at": updated_at,
    }


def list_plugins() -> list[dict[str, Any]]:
    """Return all 5 built-in plugins & connectors with masked secrets and live Supabase status."""
    with _LOCK:
        overrides = _load_plugin_overrides_locked()
    supabase_status = _get_live_supabase_status()
    return [
        _build_public_plugin_view(spec, overrides.get(spec["id"]), supabase_status)
        for spec in _BUILTIN_PLUGIN_SPECS
    ]


def update_plugin(
    plugin_id: str,
    *,
    enabled: bool | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Update a plugin's enabled state and/or configuration, returning masked public view."""
    pid = (plugin_id or "").strip()
    if pid not in _PLUGIN_SPECS_BY_ID:
        raise LookupError(f"Unknown plugin {pid!r}.")
    spec = _PLUGIN_SPECS_BY_ID[pid]

    with _LOCK:
        overrides = _load_plugin_overrides_locked()
        current = overrides.get(pid, {})
        merged_cfg = copy.deepcopy(spec["default_config"])
        if isinstance(current.get("config"), dict):
            merged_cfg.update(current["config"])

        if isinstance(config, dict):
            if pid == "hfss_pyaedt_bridge":
                if "aedt_version" in config and config["aedt_version"] is not None:
                    merged_cfg["aedt_version"] = str(config["aedt_version"]).strip() or "2024.2"
                if "non_graphical" in config and config["non_graphical"] is not None:
                    merged_cfg["non_graphical"] = bool(config["non_graphical"])
                if "num_cores" in config and config["num_cores"] is not None:
                    cores = int(config["num_cores"])
                    if cores < 1 or cores > 256:
                        raise ValueError("num_cores must be between 1 and 256.")
                    merged_cfg["num_cores"] = cores
            elif pid == "touchstone_vna_importer":
                if "default_z0_ohm" in config and config["default_z0_ohm"] is not None:
                    z0 = float(config["default_z0_ohm"])
                    if z0 <= 0:
                        raise ValueError("default_z0_ohm must be positive.")
                    merged_cfg["default_z0_ohm"] = round(z0, 4)
                if "supported_formats" in config and isinstance(config["supported_formats"], list):
                    fmts = [str(f).strip().lower() for f in config["supported_formats"] if str(f).strip()]
                    if fmts:
                        merged_cfg["supported_formats"] = fmts
            elif pid == "github_oss_exporter":
                if "default_license" in config and config["default_license"] is not None:
                    merged_cfg["default_license"] = str(config["default_license"]).strip() or "MIT"
                if "include_readme" in config and config["include_readme"] is not None:
                    merged_cfg["include_readme"] = bool(config["include_readme"])
            elif pid == "custom_webhook_mcp":
                if "endpoint_url" in config and config["endpoint_url"] is not None:
                    raw_ep = str(config["endpoint_url"])
                    if "\x00" in raw_ep or len(raw_ep.strip()) > 2048:
                        raise ValueError("endpoint_url is invalid or exceeds 2048 characters.")
                    merged_cfg["endpoint_url"] = raw_ep.strip()
                if "protocol" in config and config["protocol"] is not None:
                    proto = str(config["protocol"]).strip().lower()
                    if proto not in ("rest", "mcp"):
                        raise ValueError("protocol must be 'rest' or 'mcp'.")
                    merged_cfg["protocol"] = proto
                if config.get("clear_auth_token") is True:
                    merged_cfg["auth_token"] = ""
                elif "auth_token" in config and config["auth_token"] is not None:
                    incoming_token = str(config["auth_token"]).strip()
                    if incoming_token:
                        merged_cfg["auth_token"] = incoming_token
            else:
                for key, val in config.items():
                    merged_cfg[key] = val

        new_enabled = (
            bool(enabled)
            if enabled is not None
            else bool(current.get("enabled", spec["default_enabled"]))
        )
        overrides[pid] = {
            "enabled": new_enabled,
            "config": merged_cfg,
            "updated_at": _utc_now_iso(),
        }
        _write_json_file(PLUGINS_FILE, overrides)
        saved_override = copy.deepcopy(overrides[pid])

    supabase_status = _get_live_supabase_status()
    return _build_public_plugin_view(spec, saved_override, supabase_status)


def generate_pyaedt_bridge_script(
    config: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Generate an ``ast.parse()``-validated local Ansys HFSS / PyAEDT bridge runner script."""
    with _LOCK:
        overrides = _load_plugin_overrides_locked()

    merged_cfg = copy.deepcopy(_PLUGIN_SPECS_BY_ID["hfss_pyaedt_bridge"]["default_config"])
    saved_cfg = (overrides.get("hfss_pyaedt_bridge") or {}).get("config")
    if isinstance(saved_cfg, dict):
        merged_cfg.update(saved_cfg)
    if isinstance(config, dict):
        merged_cfg.update(config)

    aedt_version = str(merged_cfg.get("aedt_version") or "2024.2").strip() or "2024.2"
    non_graphical = bool(merged_cfg.get("non_graphical", False))
    try:
        num_cores = max(1, min(256, int(merged_cfg.get("num_cores", 4))))
    except (TypeError, ValueError):
        num_cores = 4

    filename = "hfss_pyaedt_local_bridge.py"
    script_lines = [
        '"""RF & Telecom Concept Studio — Ansys HFSS / PyAEDT Local Bridge Runner.',
        "",
        "Executes a studio-generated PyAEDT design script or runs a quick HFSS connectivity",
        "check on your local Ansys Electronics Desktop workstation, then exports Touchstone",
        "(.s1p / .s2p) S-parameter results for re-import into the Studio Touchstone Analyzer.",
        "",
        "Usage:",
        "    python hfss_pyaedt_local_bridge.py --script my_patch_hfss.py --export-dir ./exports",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "import argparse",
        "import runpy",
        "import sys",
        "from pathlib import Path",
        "",
        f"DEFAULT_AEDT_VERSION = {aedt_version!r}",
        f"DEFAULT_NON_GRAPHICAL = {non_graphical!r}",
        f"DEFAULT_NUM_CORES = {num_cores!r}",
        "",
        "",
        "def _require_pyaedt():",
        "    try:",
        "        from ansys.aedt.core import Hfss",
        "        return Hfss",
        "    except ImportError as exc:",
        '        raise SystemExit(',
        '            "PyAEDT (ansys.aedt.core) is not installed in this Python environment. "',
        '            "Install with: pip install pyaedt"',
        "        ) from exc",
        "",
        "",
        "def run_bridge(",
        "    *,",
        "    script_path: Path | None,",
        "    aedt_version: str,",
        "    non_graphical: bool,",
        "    num_cores: int,",
        "    export_dir: Path,",
        ") -> int:",
        '    """Launch Ansys HFSS via PyAEDT, solve setups, and export Touchstone results."""',
        "    export_dir.mkdir(parents=True, exist_ok=True)",
        "    if script_path is not None:",
        "        if not script_path.is_file():",
        '            raise FileNotFoundError(f"PyAEDT script not found: {script_path}")',
        '        print(f"[HFSS Bridge] Executing PyAEDT script: {script_path}")',
        '        runpy.run_path(str(script_path), run_name="__main__")',
        '        print("[HFSS Bridge] Script execution completed.")',
        "        return 0",
        "",
        "    Hfss = _require_pyaedt()",
        '    print(',
        '        f"[HFSS Bridge] Connecting to Ansys HFSS {aedt_version} "',
        '        f"(non_graphical={non_graphical}, cores={num_cores})..."',
        "    )",
        "    hfss = Hfss(",
        "        version=aedt_version,",
        "        non_graphical=non_graphical,",
        "        new_desktop=True,",
        "        project=str(export_dir / 'studio_bridge_session.aedt'),",
        '        design="RF_Studio_Bridge",',
        '        solution_type="Modal",',
        "    )",
        "    try:",
        '        print(f"[HFSS Bridge] Connected to project: {hfss.project_name} / {hfss.design_name}")',
        "        setups = list(hfss.setup_names or [])",
        "        if setups:",
        "            for setup_name in setups:",
        '                print(f"[HFSS Bridge] Solving setup {setup_name!r} with {num_cores} cores...")',
        "                hfss.analyze_setup(setup_name, cores=num_cores)",
        "                out_s2p = export_dir / f'{hfss.design_name}_{setup_name}.s2p'",
        "                hfss.export_touchstone(setup=setup_name, output_file=str(out_s2p))",
        '                print(f"[HFSS Bridge] Exported Touchstone: {out_s2p}")',
        "        else:",
        '            print("[HFSS Bridge] Session ready. Pass --script <generated_script.py> to build and solve.")',
        "    finally:",
        "        hfss.release_desktop(close_projects=False, close_desktop=False)",
        "    return 0",
        "",
        "",
        "def main(argv: list[str] | None = None) -> int:",
        '    parser = argparse.ArgumentParser(description="Ansys HFSS / PyAEDT Local Bridge Runner")',
        '    parser.add_argument("--script", type=Path, default=None, help="Generated PyAEDT .py script to execute")',
        '    parser.add_argument("--version", default=DEFAULT_AEDT_VERSION, help="Ansys AEDT version (e.g. 2024.2)")',
        "    parser.add_argument(",
        '        "--non-graphical",',
        '        action="store_true",',
        "        default=DEFAULT_NON_GRAPHICAL,",
        '        help="Run HFSS headless without GUI",',
        "    )",
        '    parser.add_argument("--cores", type=int, default=DEFAULT_NUM_CORES, help="Number of solver CPU cores")',
        '    parser.add_argument("--export-dir", type=Path, default=Path("hfss_exports"), help="Touchstone output folder")',
        "    args = parser.parse_args(argv)",
        "    return run_bridge(",
        "        script_path=args.script,",
        "        aedt_version=args.version,",
        "        non_graphical=bool(args.non_graphical),",
        "        num_cores=max(1, int(args.cores)),",
        "        export_dir=args.export_dir,",
        "    )",
        "",
        "",
        'if __name__ == "__main__":',
        "    sys.exit(main())",
        "",
    ]
    script_source = "\n".join(script_lines)
    ast.parse(script_source, filename=filename)
    return filename, script_source


def _is_valid_http_url(raw_url: str) -> bool:
    cleaned = (raw_url or "").strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return False
    try:
        parsed = urllib.parse.urlparse(cleaned)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc) and bool(parsed.hostname)
    except ValueError:
        return False


def validate_webhook_connector() -> dict[str, Any]:
    """Validate Custom Webhook / MCP Tool Connector URL syntax and readiness without leaking secrets."""
    with _LOCK:
        overrides = _load_plugin_overrides_locked()

    spec = _PLUGIN_SPECS_BY_ID["custom_webhook_mcp"]
    ov = overrides.get("custom_webhook_mcp") or {}
    cfg = copy.deepcopy(spec["default_config"])
    if isinstance(ov.get("config"), dict):
        cfg.update(ov["config"])

    enabled = bool(ov.get("enabled", spec["default_enabled"]))
    endpoint_url = str(cfg.get("endpoint_url") or "").strip()
    raw_token = str(cfg.get("auth_token") or "").strip()
    protocol = str(cfg.get("protocol") or "rest").strip().lower()

    issues: list[str] = []
    parsed: urllib.parse.ParseResult | None = None
    parsed_host = ""
    parsed_scheme = ""

    if not endpoint_url:
        issues.append("Endpoint URL is empty. Enter an http:// or https:// endpoint.")
    else:
        if any(ch.isspace() for ch in endpoint_url):
            issues.append("Endpoint URL must not contain whitespace.")
        try:
            parsed = urllib.parse.urlparse(endpoint_url)
            parsed_scheme = parsed.scheme
            parsed_host = parsed.hostname or ""
        except ValueError:
            issues.append("Endpoint URL is malformed.")
        if parsed is None or parsed_scheme not in ("http", "https"):
            issues.append("Endpoint URL must begin with http:// or https://.")
        if not parsed_host:
            issues.append("Endpoint URL is missing a valid hostname.")

    if protocol not in ("rest", "mcp"):
        issues.append("Protocol must be 'rest' or 'mcp'.")

    valid = len(issues) == 0
    ready = bool(enabled and valid)
    if ready:
        message = f"Custom {protocol.upper()} connector targeting {parsed_host} is valid and ready."
    elif valid and not enabled:
        message = "Endpoint URL syntax is valid; enable the connector to activate dispatch."
    else:
        message = " ".join(issues)

    return {
        "plugin_id": "custom_webhook_mcp",
        "ok": ready,
        "enabled": enabled,
        "valid": valid,
        "ready": ready,
        "protocol": protocol if protocol in ("rest", "mcp") else "rest",
        "endpoint_url": endpoint_url,
        "has_auth_token": bool(raw_token),
        "scheme": parsed_scheme if endpoint_url else "",
        "host": parsed_host if endpoint_url else "",
        "issues": issues,
        "message": message,
    }


__all__ = [
    "PROJECT_STARTER_TEMPLATES",
    "build_project_context_prompt",
    "build_project_export_zip",
    "create_custom_skill",
    "create_project",
    "delete_custom_skill",
    "delete_project",
    "execute_custom_skill",
    "generate_pyaedt_bridge_script",
    "get_custom_skill",
    "get_project",
    "get_skill_toggles",
    "link_project_item",
    "list_custom_skills",
    "list_plugins",
    "list_projects",
    "set_skill_enabled",
    "update_custom_skill",
    "update_plugin",
    "update_project",
    "validate_webhook_connector",
]
