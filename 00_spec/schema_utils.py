"""Shared schema validation, slugification, and RF notation utilities for Wave 1 contract."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import jsonschema

SPEC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SPEC_DIR.parent
SCHEMA_PATH = SPEC_DIR / "concept_schema.json"

REQUIRED_BUNDLE_FILES = (
    "explanation.md",
    "motion_interactive.html",
    "motion_clip.gif",
    "study_guide.pdf",
    "study_guide.docx",
    "cue_cards.csv",
)

KEYFRAME_FILENAMES = (
    "frame_start.png",
    "frame_mid.png",
    "frame_peak.png",
)

# Forbidden sloppy RF unit casings or ASCII substitutes in prose/units
UNIT_NOTATION_ANTI_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bdb\b"), "Use 'dB' (capital B) instead of 'db'."),
    (re.compile(r"\bDB\b"), "Use 'dB' instead of 'DB'."),
    (re.compile(r"\bdbi\b|\bdBI\b|\bDBi\b"), "Use 'dBi' (dB isotropic)."),
    (re.compile(r"\bghz\b|\bGHZ\b|\bGhz\b"), "Use 'GHz' instead of improper casing."),
    (re.compile(r"\bmhz\b|\bMHZ\b|\bMhz\b"), "Use 'MHz' instead of improper casing."),
    (re.compile(r"\bkhz\b|\bKHZ\b|\bKhz\b"), "Use 'kHz' instead of improper casing."),
    (re.compile(r"\bhz\b|\bHZ\b"), "Use 'Hz' instead of improper casing."),
]


def load_schema() -> dict[str, Any]:
    """Load the canonical concept JSON schema."""
    with SCHEMA_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def slugify_topic(topic: str) -> str:
    """Convert any RF/telecom concept title into a deterministic snake_case directory slug."""
    cleaned = topic.strip().lower()
    cleaned = cleaned.replace("&", " and ")
    cleaned = re.sub(r"[^a-z0-9]+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if len(cleaned) > 72:
        cleaned = cleaned[:72].rstrip("_")
    return cleaned or "rf_concept"


def check_balanced_latex(expr: str) -> list[str]:
    """Check balanced braces, brackets, and parentheses in a raw LaTeX equation string."""
    errors: list[str] = []
    if "$" in expr:
        errors.append("Raw equation 'latex' field must not contain '$' delimiters.")
    depth_brace = 0
    depth_paren = 0
    i = 0
    while i < len(expr):
        ch = expr[i]
        if ch == "\\" and i + 1 < len(expr):
            # Skip escaped characters like \{ or \}
            i += 2
            continue
        if ch == "{":
            depth_brace += 1
        elif ch == "}":
            depth_brace -= 1
            if depth_brace < 0:
                errors.append("Unmatched closing brace '}' in LaTeX expression.")
                break
        elif ch == "(":
            depth_paren += 1
        elif ch == ")":
            depth_paren -= 1
            if depth_paren < 0:
                errors.append("Unmatched closing parenthesis ')' in LaTeX expression.")
                break
        i += 1
    if depth_brace != 0:
        errors.append(f"Unbalanced curly braces in LaTeX expression (delta={depth_brace}).")
    if depth_paren != 0:
        errors.append(f"Unbalanced parentheses in LaTeX expression (delta={depth_paren}).")
    if "\\text{" in expr:
        errors.append("Use '\\mathrm{...}' instead of '\\text{...}' for Matplotlib mathtext compatibility.")
    return errors


def validate_concept(concept: dict[str, Any]) -> list[str]:
    """Validate concept dict against concept_schema.json plus semantic RF invariants.

    Returns a list of error strings (empty list means valid).
    """
    errors: list[str] = []
    schema = load_schema()
    validator = jsonschema.Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(concept), key=lambda e: list(e.path)):
        path = ".".join(str(p) for p in err.path) or "<root>"
        errors.append(f"Schema error at {path}: {err.message}")

    if errors:
        return errors

    # Semantic checks beyond JSON Schema
    sliders = [p for p in concept["physical_parameters"] if p["interactive_slider"]]
    if not (2 <= len(sliders) <= 3):
        errors.append(
            f"Expected 2 to 3 physical_parameters with interactive_slider=true, found {len(sliders)}."
        )

    for p in concept["physical_parameters"]:
        if not (p["min"] < p["max"]):
            errors.append(f"Parameter '{p['name']}' has min ({p['min']}) >= max ({p['max']}).")
        if not (p["min"] <= p["default"] <= p["max"]):
            errors.append(
                f"Parameter '{p['name']}' default ({p['default']}) out of [{p['min']}, {p['max']}]."
            )

    # Check equations balance and sequential step numbers
    for idx, eq in enumerate(concept["equations"], start=1):
        if eq["step_number"] != idx:
            errors.append(f"Equation '{eq['id']}' has step_number={eq['step_number']}, expected {idx}.")
        for l_err in check_balanced_latex(eq["latex"]):
            errors.append(f"Equation '{eq['id']}': {l_err}")

    # Check summary table column consistency
    n_cols = len(concept["summary_table"]["headers"])
    for r_idx, row in enumerate(concept["summary_table"]["rows"]):
        if len(row) != n_cols:
            errors.append(
                f"summary_table row {r_idx} has {len(row)} columns, expected {n_cols}."
            )

    # Check keyframe filenames match keys
    kf = concept["motion_storyboard"]["keyframe_timestamps"]
    for key_name in ("frame_start", "frame_mid", "frame_peak"):
        expected_fn = f"{key_name}.png"
        if kf[key_name]["filename"] != expected_fn:
            errors.append(
                f"motion_storyboard.keyframe_timestamps.{key_name}.filename must be '{expected_fn}'."
            )

    # Check unit notation discipline across serialized text (excluding URLs/keys)
    text_blobs: list[str] = [
        concept["topic_title"],
        concept["intuition"]["summary_30s"],
        concept["intuition"]["physical_analogy"],
        *concept["intuition"]["key_takeaways"],
        *(eq["derivation_notes"] for eq in concept["equations"]),
        *(eq["typical_value_example"] for eq in concept["equations"]),
        *(v["unit"] for eq in concept["equations"] for v in eq["variables"]),
        *(p["unit"] for p in concept["physical_parameters"]),
        *concept["hfss_lab_insights"]["ansys_hfss_setup"],
        *concept["hfss_lab_insights"]["hardware_vna_tips"],
        *(c["question"] for c in concept["cue_cards"]),
        *(c["answer"] for c in concept["cue_cards"]),
    ]
    joined = "\n".join(text_blobs)
    for pattern, msg in UNIT_NOTATION_ANTI_PATTERNS:
        if pattern.search(joined):
            errors.append(f"RF unit notation violation: {msg}")

    return errors
