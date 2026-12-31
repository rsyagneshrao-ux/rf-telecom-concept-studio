"""RF & Telecom Concept Explainer, Linter, and Markdown/CSV Renderer (01_explainer).

Public API:
- generate_concept(topic: str) -> dict
- lint_rf_units_and_notation(concept: dict) -> list[str]
- render_explanation_markdown(concept: dict) -> str
- render_cue_cards_csv(concept: dict) -> str
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

# Ensure 00_spec and 01_explainer are importable whether executed directly or as a package
_THIS_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _THIS_DIR.parent
_SPEC_DIR = _PROJECT_ROOT / "00_spec"
for _p in (str(_SPEC_DIR), str(_THIS_DIR), str(_PROJECT_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import schema_utils  # noqa: E402
from concept_bank import build_concept_for_topic  # noqa: E402

# Strict RF unit field anti-patterns (beyond schema_utils general prose patterns)
STRICT_UNIT_FIELD_ANTI_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bohms?\b", re.IGNORECASE), "Use 'Ω' instead of 'ohm'/'ohms' in unit fields."),
    (re.compile(r"\blambda\b", re.IGNORECASE), "Use 'λ' instead of 'lambda' in unit fields."),
    (re.compile(r"\bdb\b"), "Use 'dB' instead of 'db' in unit fields."),
    (re.compile(r"\bDB\b"), "Use 'dB' instead of 'DB' in unit fields."),
    (re.compile(r"\bdbi\b|\bdBI\b|\bDBi\b"), "Use 'dBi' in unit fields."),
    (re.compile(r"\bghz\b|\bGHZ\b|\bGhz\b"), "Use 'GHz' in unit fields."),
    (re.compile(r"\bmhz\b|\bMHZ\b|\bMhz\b"), "Use 'MHz' in unit fields."),
    (re.compile(r"\bkhz\b|\bKHZ\b|\bKhz\b"), "Use 'kHz' in unit fields."),
    (re.compile(r"\bhz\b|\bHZ\b"), "Use 'Hz' in unit fields."),
]


def generate_concept(topic: str) -> dict[str, Any]:
    """Generate a validated, offline-safe RF/telecom concept payload for any topic string."""
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Topic must be a non-empty string.")

    topic_slug = schema_utils.slugify_topic(topic)
    concept = build_concept_for_topic(topic, topic_slug)

    errors = lint_rf_units_and_notation(concept)
    if errors:
        joined = "\n  - ".join(errors)
        raise ValueError(f"Generated concept failed validation/linting:\n  - {joined}")

    return concept


def _check_mathtext_parse(expr: str) -> str | None:
    """Verify a raw LaTeX string renders cleanly via Matplotlib's Agg MathTextParser."""
    from matplotlib.mathtext import MathTextParser

    parser = MathTextParser("agg")
    try:
        parser.parse(f"${expr}$")
        return None
    except Exception as exc:  # pragma: no cover - defensive lint failure path
        return f"Matplotlib mathtext parse error: {exc}"


def _collect_all_strings(obj: Any) -> list[str]:
    """Recursively collect string leaf values from a concept payload for notation scanning."""
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            # Skip identifier/slug/hex/filename/latex keys where lowercase tokens may be structural
            if k in {"topic_slug", "id", "name", "key", "color_hex", "filename", "engine_type", "domain_category", "render_mode", "tags", "latex"}:
                continue
            out.extend(_collect_all_strings(v))
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_collect_all_strings(item))
    return out


def lint_rf_units_and_notation(concept: dict[str, Any]) -> list[str]:
    """Run canonical schema validation plus strict RF unit, mathtext, and structural linting.

    Returns an empty list if all checks pass.
    """
    errors: list[str] = list(schema_utils.validate_concept(concept))
    if errors:
        return errors

    # 1. Verify cue cards count >= 5 and unique IDs
    cue_cards = concept.get("cue_cards", [])
    if len(cue_cards) < 5:
        errors.append(f"Expected at least 5 cue cards, found {len(cue_cards)}.")
    seen_card_ids: set[str] = set()
    for card in cue_cards:
        cid = card["id"]
        if cid in seen_card_ids:
            errors.append(f"Duplicate cue card id '{cid}'.")
        seen_card_ids.add(cid)

    # 2. Verify unique parameter names and equation IDs
    seen_params: set[str] = set()
    for p in concept["physical_parameters"]:
        if p["name"] in seen_params:
            errors.append(f"Duplicate physical_parameter name '{p['name']}'.")
        seen_params.add(p["name"])

    seen_eq_ids: set[str] = set()
    for eq in concept["equations"]:
        if eq["id"] in seen_eq_ids:
            errors.append(f"Duplicate equation id '{eq['id']}'.")
        seen_eq_ids.add(eq["id"])
        mt_err = _check_mathtext_parse(eq["latex"])
        if mt_err:
            errors.append(f"Equation '{eq['id']}' failed Matplotlib mathtext: {mt_err}")

    # 3. Strict RF unit field audit across parameters, equation variables, and readout metrics
    unit_entries: list[tuple[str, str]] = []
    for p in concept["physical_parameters"]:
        unit_entries.append((f"physical_parameters.{p['name']}.unit", p["unit"]))
    for eq in concept["equations"]:
        for v in eq["variables"]:
            unit_entries.append((f"equations.{eq['id']}.variables.{v['symbol']}.unit", v["unit"]))
    for rm in concept["motion_storyboard"]["readout_metrics"]:
        unit_entries.append((f"motion_storyboard.readout_metrics.{rm['key']}.unit", rm["unit"]))

    for loc, unit_val in unit_entries:
        for pat, msg in STRICT_UNIT_FIELD_ANTI_PATTERNS:
            if pat.search(unit_val):
                errors.append(f"Strict RF unit violation at {loc} ('{unit_val}'): {msg}")

    # 4. Extended prose notation scan across every user-facing string (tables, storyboard, glossary, misconceptions)
    all_prose = "\n".join(_collect_all_strings(concept))
    for pat, msg in schema_utils.UNIT_NOTATION_ANTI_PATTERNS:
        if pat.search(all_prose):
            errors.append(f"RF prose notation violation: {msg}")

    # 5. Storyboard FPS / frame count / beat ordering hygiene
    sb = concept["motion_storyboard"]
    if not (40 <= sb["fps"] <= 60):
        errors.append(f"motion_storyboard.fps ({sb['fps']}) must be in [40, 60].")
    if sb["total_frames"] < 48:
        errors.append(f"motion_storyboard.total_frames ({sb['total_frames']}) should be >= 48.")
    for idx, beat in enumerate(sb["beats"]):
        if not (beat["t_start"] < beat["t_end"]):
            errors.append(f"motion_storyboard.beats[{idx}] has t_start >= t_end.")

    kf = sb["keyframe_timestamps"]
    t_vals = [kf["frame_start"]["t_norm"], kf["frame_mid"]["t_norm"], kf["frame_peak"]["t_norm"]]
    if len(set(t_vals)) < 3:
        errors.append(f"Keyframe t_norm timestamps should be distinct; got {t_vals}.")

    return errors


def _escape_md_cell(text: str) -> str:
    """Escape pipe characters and newlines for clean Markdown tables."""
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def render_explanation_markdown(concept: dict[str, Any]) -> str:
    """Render the complete 4-layer RF study explanation (`explanation.md`)."""
    lines: list[str] = []

    title = concept["topic_title"]
    domain = concept["domain_category"].replace("_", " ").title()
    level = concept["difficulty_level"].title()
    keywords = ", ".join(concept["keywords"])

    lines.append(f"# {title}")
    lines.append("")
    lines.append(
        f"**Domain:** {domain} | **Level:** {level} | **Engine:** `{concept['motion_storyboard']['engine_type']}`  "
    )
    lines.append(f"**Keywords:** {keywords}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Layer 1: 30-Second Physical Intuition & Analogy
    intuition = concept["intuition"]
    lines.append("## 1. 30-Second Physical Intuition & Analogy")
    lines.append("")
    lines.append(intuition["summary_30s"])
    lines.append("")
    lines.append("### Physical Analogy")
    lines.append("")
    lines.append(f"> {intuition['physical_analogy']}")
    lines.append("")
    lines.append("### Key Takeaways")
    lines.append("")
    for item in intuition["key_takeaways"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("### Common Misconceptions vs. RF Reality")
    lines.append("")
    lines.append("| Common Misconception | Physical Correction |")
    lines.append("| :--- | :--- |")
    for m in intuition["common_misconceptions"]:
        lines.append(
            f"| {_escape_md_cell(m['misconception'])} | {_escape_md_cell(m['correction'])} |"
        )
    lines.append("")

    # Layer 2: Step-by-Step Mathematical, Maxwell & RF Derivation
    lines.append("## 2. Step-by-Step Mathematical & RF Derivation")
    lines.append("")
    for eq in concept["equations"]:
        lines.append(f"### Step {eq['step_number']}: {eq['title']}")
        lines.append("")
        lines.append("$$")
        lines.append(eq["latex"])
        lines.append("$$")
        lines.append("")
        lines.append(eq["derivation_notes"])
        lines.append("")
        lines.append("| Symbol | Physical Meaning | Unit |")
        lines.append("| :--- | :--- | :--- |")
        for var in eq["variables"]:
            lines.append(
                f"| `{_escape_md_cell(var['symbol'])}` | {_escape_md_cell(var['meaning'])} | {_escape_md_cell(var['unit'])} |"
            )
        lines.append("")
        lines.append(f"**Worked Numerical Example:** {eq['typical_value_example']}")
        lines.append("")

    # Engineering Summary Table
    st = concept["summary_table"]
    lines.append("### Engineering Reference Summary")
    lines.append("")
    lines.append(f"*{st['caption']}*")
    lines.append("")
    lines.append("| " + " | ".join(_escape_md_cell(h) for h in st["headers"]) + " |")
    lines.append("| " + " | ".join(":---" for _ in st["headers"]) + " |")
    for row in st["rows"]:
        lines.append("| " + " | ".join(_escape_md_cell(cell) for cell in row) + " |")
    lines.append("")

    # Interactive Physical Parameters Table
    lines.append("### Interactive Simulation Parameters")
    lines.append("")
    lines.append("| Parameter | Symbol | Default | Range | Unit | Control | Description |")
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
    for p in concept["physical_parameters"]:
        ctrl = "Interactive Slider" if p["interactive_slider"] else "Reference Constant"
        rng = f"{p['min']} to {p['max']} (step {p['step']})"
        lines.append(
            f"| {_escape_md_cell(p['label'])} (`{p['name']}`) | `{_escape_md_cell(p['symbol'])}` "
            f"| {p['default']} | {rng} | {_escape_md_cell(p['unit'])} | {ctrl} "
            f"| {_escape_md_cell(p['description'])} |"
        )
    lines.append("")

    # Units & Notation Glossary
    lines.append("### RF Units & Notation Glossary")
    lines.append("")
    lines.append("| Symbol | Quantity / Unit | Engineering Convention |")
    lines.append("| :--- | :--- | :--- |")
    for g in concept["units_glossary"]:
        lines.append(
            f"| `{_escape_md_cell(g['symbol'])}` | {_escape_md_cell(g['name'])} | {_escape_md_cell(g['convention'])} |"
        )
    lines.append("")

    # Layer 3: Ansys HFSS Setup, Hardware/VNA Tips, and Lab Debugging Checklist
    lab = concept["hfss_lab_insights"]
    lines.append("## 3. Practical Ansys HFSS Setup, VNA Tips & Lab Debugging")
    lines.append("")
    lines.append("### Ansys HFSS Simulation Setup")
    lines.append("")
    for tip in lab["ansys_hfss_setup"]:
        lines.append(f"- {tip}")
    lines.append("")
    lines.append("### Hardware & VNA Measurement Tips")
    lines.append("")
    for tip in lab["hardware_vna_tips"]:
        lines.append(f"- {tip}")
    lines.append("")
    lines.append("### Lab & Simulation Debugging Checklist")
    lines.append("")
    lines.append("| Observed Symptom | Likely Root Cause | Engineering Fix |")
    lines.append("| :--- | :--- | :--- |")
    for dbg in lab["debugging_checklist"]:
        lines.append(
            f"| {_escape_md_cell(dbg['symptom'])} | {_escape_md_cell(dbg['likely_cause'])} | {_escape_md_cell(dbg['fix'])} |"
        )
    lines.append("")

    # Layer 4: Active-Recall Cue Questions
    lines.append("## 4. Active-Recall Cue Questions")
    lines.append("")
    lines.append(
        "Test your mastery before opening each answer. All cards below are also exported to `cue_cards.csv` for Anki."
    )
    lines.append("")
    for card in concept["cue_cards"]:
        tags_str = ", ".join(f"`{t}`" for t in card["tags"])
        lines.append(f"### {card['id']} ({card['difficulty']}) — {tags_str}")
        lines.append("")
        lines.append(f"**Question:** {card['question']}")
        lines.append("")
        lines.append("<details>")
        lines.append("<summary>Reveal Answer</summary>")
        lines.append("")
        lines.append(card["answer"])
        lines.append("")
        lines.append("</details>")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_cue_cards_csv(concept: dict[str, Any]) -> str:
    """Render UTF-8 RFC-4180 CSV with header `Front,Back,Tags` ready for Anki import."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["Front", "Back", "Tags"])

    topic_tag = f"topic:{concept['topic_slug']}"
    domain_tag = f"domain:{concept['domain_category']}"
    for card in concept["cue_cards"]:
        front = f"[{concept['topic_title']} | {card['id']}] {card['question']}"
        back = card["answer"]
        raw_tags = [*card["tags"], f"difficulty:{card['difficulty']}", domain_tag, topic_tag]
        # Anki tags are space-delimited without internal spaces
        cleaned_tags = " ".join(re.sub(r"\s+", "_", t.strip()) for t in raw_tags if t.strip())
        writer.writerow([front, back, cleaned_tags])

    return buf.getvalue()


def _run_self_test() -> int:
    """Validate all 10 canonical RF presets plus 1 custom RF topic end-to-end."""
    test_topics = [
        ("Standing Waves, Reflection Coefficient, and VSWR on a Transmission Line", "standing_wave_tline"),
        ("TE10 rectangular waveguide mode", "waveguide_te10"),
        ("Smith chart stub matching", "smith_stub_matching"),
        ("Phased array beam steering", "phased_array_steering"),
        ("5G MIMO DGS isolation", "mimo_dgs_isolation"),
        ("GPR Gaussian monocycle pulse", "gpr_monocycle_pulse"),
        ("Dipole radiation animation", "dipole_patch_radiation"),
        ("Circular polarization animation (RHCP / LHCP)", "circular_polarization"),
        ("OFDM subcarriers animation", "ofdm_subcarriers"),
        ("Radar Doppler shift and Fresnel zone", "radar_doppler_fresnel"),
        ("Microstrip Patch Antenna Impedance Bandwidth", "generic_rf_wave"),
    ]

    all_ok = True
    total = len(test_topics)
    print("=" * 76)
    print(f"01_explainer SELF-TEST ({total} Canonical + Custom RF Topics)")
    print("=" * 76)

    for idx, (topic, expected_engine) in enumerate(test_topics, start=1):
        concept = generate_concept(topic)
        lint_errors = lint_rf_units_and_notation(concept)
        md_text = render_explanation_markdown(concept)
        csv_text = render_cue_cards_csv(concept)

        # Verify engine classification, Markdown layers, and CSV parseability
        engine = concept["motion_storyboard"]["engine_type"]
        if engine != expected_engine:
            lint_errors.append(f"Expected engine_type='{expected_engine}', got '{engine}'.")
        if concept["topic_title"] != topic:
            lint_errors.append(f"topic_title mismatch: '{concept['topic_title']}' != '{topic}'.")
        if concept["topic_slug"] != schema_utils.slugify_topic(topic):
            lint_errors.append("topic_slug mismatch.")
        if "<details>" not in md_text or "<summary>Reveal Answer</summary>" not in md_text:
            lint_errors.append("Markdown missing <details><summary>Reveal Answer</summary> blocks.")
        if "$$" not in md_text:
            lint_errors.append("Markdown missing display math $$ delimiters.")

        parsed_rows = list(csv.reader(io.StringIO(csv_text)))
        if not parsed_rows or parsed_rows[0] != ["Front", "Back", "Tags"]:
            lint_errors.append("CSV header mismatch (expected Front,Back,Tags).")
        if len(parsed_rows) - 1 < 5:
            lint_errors.append(f"CSV has fewer than 5 cards ({len(parsed_rows) - 1}).")

        sliders = [p["name"] for p in concept["physical_parameters"] if p["interactive_slider"]]
        refs = [p["name"] for p in concept["physical_parameters"] if not p["interactive_slider"]]
        status = "PASS" if not lint_errors else "FAIL"
        print(
            f"[{idx}/{total}] {status} | engine={engine:22s} | eqs={len(concept['equations'])} "
            f"| cards={len(concept['cue_cards'])} | sliders={sliders} | refs={refs} "
            f"| md={len(md_text)}B | csv={len(parsed_rows)-1} rows"
        )
        if lint_errors:
            all_ok = False
            for err in lint_errors:
                print(f"       ERROR: {err}")

    print("=" * 76)
    print("OVERALL RESULT:", f"ALL {total} TOPICS PASSED WITH 0 ERRORS" if all_ok else "FAILED")
    return 0 if all_ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RF & Telecom Concept Explainer CLI")
    parser.add_argument("--self-test", action="store_true", help="Run full validation suite on 6 presets + 1 custom topic.")
    parser.add_argument("--topic", type=str, help="Generate and print concept JSON for a given RF topic.")
    args = parser.parse_args(argv)

    if args.self_test:
        return _run_self_test()
    if args.topic:
        concept = generate_concept(args.topic)
        print(json.dumps(concept, indent=2, ensure_ascii=False))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
