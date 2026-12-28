#!/usr/bin/env python3
"""Unified CLI orchestrator for the Offline-First RF & Telecom Motion Tutor.

Usage:
    python run_tutor.py "<concept>"
    python run_tutor.py --list-topics
    python run_tutor.py "TE10 rectangular waveguide mode" --no-mp4 --verify
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent

PRESET_TOPICS: tuple[tuple[str, str, str], ...] = (
    (
        "Standing Waves, Reflection Coefficient, and VSWR on a Transmission Line",
        "standing_wave_tline",
        "Forward/reflected waves, |Γ|, VSWR, return loss, and λ/4 standing-wave envelopes",
    ),
    (
        "TE10 rectangular waveguide mode",
        "waveguide_te10",
        "WR-90 cutoff frequency, β_g, guide wavelength λ_g, wave impedance Z_TE, and E_y field",
    ),
    (
        "Smith chart stub matching",
        "smith_stub_matching",
        "Γ-plane trajectory, g=1 admittance circle rotation, and open/short shunt stub length",
    ),
    (
        "Phased array beam steering",
        "phased_array_steering",
        "Uniform linear array factor, progressive phase shift Δφ, main lobe & grating lobes",
    ),
    (
        "5G MIMO DGS isolation",
        "mimo_dgs_isolation",
        "3.5 GHz n78 dual-patch mutual coupling |S21|, defected ground stopband, and ECC",
    ),
    (
        "GPR Gaussian monocycle pulse",
        "gpr_monocycle_pulse",
        "Subsurface monocycle propagation, ε_r delay, attenuation, and buried-target echo",
    ),
)


def _configure_utf8_console() -> None:
    """Ensure UTF-8 console output on Windows PowerShell (avoids cp1252 errors on Ω, λ, Γ)."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _ensure_project_on_path() -> None:
    root_str = str(PROJECT_ROOT)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def _evaluate_qa_result(qa_res: Any) -> tuple[bool, str]:
    """Interpret return value from 04_qa.verify_bundle.verify_bundle(bundle_dir)."""
    if isinstance(qa_res, bool):
        return qa_res, "passed" if qa_res else "failed"
    if isinstance(qa_res, dict):
        for key in ("passed", "all_passed", "ok", "success"):
            if key in qa_res and isinstance(qa_res[key], bool):
                ok = qa_res[key]
                detail = qa_res.get("summary") or f"{key}={ok}"
                return ok, str(detail)
        if "failed" in qa_res and isinstance(qa_res["failed"], int):
            ok = qa_res["failed"] == 0
            return ok, f"failed={qa_res['failed']}"
        for key in ("failures", "errors"):
            if key in qa_res and isinstance(qa_res[key], (list, tuple)):
                ok = len(qa_res[key]) == 0
                return ok, f"{key}={len(qa_res[key])}"
        if "checks" in qa_res and isinstance(qa_res["checks"], list):
            failed_checks = [
                c for c in qa_res["checks"] if isinstance(c, dict) and not c.get("passed", True)
            ]
            ok = len(failed_checks) == 0
            return ok, f"{len(qa_res['checks']) - len(failed_checks)}/{len(qa_res['checks'])} checks passed"
    return True, str(qa_res)


def _print_topics() -> None:
    print("Supported Rich RF & Telecom Domain Presets:")
    print("-" * 78)
    for idx, (title, engine, summary) in enumerate(PRESET_TOPICS, start=1):
        print(f"  {idx}. {title}")
        print(f"     Engine : {engine}")
        print(f"     Covers : {summary}")
    print("-" * 78)
    print(
        "Custom Topics: ANY arbitrary RF, microwave, antenna, or telecom topic also works!\n"
        "Unmatched topics automatically use the physics-aware generic synthesizer (generic_rf_wave).\n"
        'Example: python run_tutor.py "Quarter-Wave Transformer Impedance Matching"'
    )


def _print_summary_table(
    concept: dict[str, Any],
    bundle_dir: Path,
    motion_res: dict[str, Any],
    artifact_res: dict[str, Any],
    elapsed_s: float,
    qa_status: str | None,
) -> None:
    ordered_entries: list[tuple[str, Path | None]] = [
        ("concept.json", bundle_dir / "concept.json"),
        ("explanation.md", artifact_res.get("explanation_md")),
        ("motion_interactive.html", motion_res.get("html_path")),
        ("motion_clip.gif", motion_res.get("gif_path")),
        ("motion_clip.mp4", motion_res.get("mp4_path")),
        ("keyframes/frame_start.png", motion_res.get("keyframes", {}).get("frame_start")),
        ("keyframes/frame_mid.png", motion_res.get("keyframes", {}).get("frame_mid")),
        ("keyframes/frame_peak.png", motion_res.get("keyframes", {}).get("frame_peak")),
        ("study_guide.pdf", artifact_res.get("study_guide_pdf")),
        ("study_guide.docx", artifact_res.get("study_guide_docx")),
        ("cue_cards.csv", artifact_res.get("cue_cards_csv")),
    ]

    print()
    print("=" * 78)
    print(f"RF & Telecom Motion Tutor Bundle Ready: {concept['topic_title']}")
    print(f"Engine: {concept['motion_storyboard']['engine_type']} | Bundle: {bundle_dir}")
    print("=" * 78)
    print(f"{'Artifact':<32} {'Size':>12}   {'Status'}")
    print("-" * 78)

    total_bytes = 0
    for label, path in ordered_entries:
        if path is not None and Path(path).is_file():
            size = Path(path).stat().st_size
            total_bytes += size
            print(f"{label:<32} {_format_size(size):>12}   OK")
        elif label == "motion_clip.mp4":
            print(f"{label:<32} {'-':>12}   SKIPPED")
        else:
            print(f"{label:<32} {'-':>12}   MISSING")

    print("-" * 78)
    fps = motion_res.get("fps", "-")
    frames = motion_res.get("frame_count", "-")
    print(
        f"Total Size: {_format_size(total_bytes)} | Animation: {frames} frames @ {fps} fps | "
        f"Elapsed: {elapsed_s:.2f}s"
    )
    if qa_status is not None:
        print(f"QA Verification: {qa_status}")
    html_path = Path(motion_res["html_path"]).resolve()
    print(f"Interactive HTML: {html_path}")
    print("=" * 78)


def run_pipeline(
    concept_str: str,
    output_root: Path,
    generate_mp4: bool = True,
    verify: bool = False,
    quiet: bool = False,
) -> int:
    """Execute the full concept -> motion -> artifacts -> optional QA pipeline."""
    _ensure_project_on_path()
    t0 = time.perf_counter()

    def log(msg: str) -> None:
        if not quiet:
            print(msg, flush=True)

    schema_utils = importlib.import_module("00_spec.schema_utils")
    explainer = importlib.import_module("01_explainer.explainer")
    motion_engine = importlib.import_module("02_motion.motion_engine")
    artifact_builder = importlib.import_module("03_artifacts.artifact_builder")

    # Step 1 & 2: Generate + lint concept and prepare outputs/<topic_slug>/
    topic_slug = schema_utils.slugify_topic(concept_str)
    bundle_dir = (output_root / topic_slug).resolve()
    bundle_dir.mkdir(parents=True, exist_ok=True)

    log(f"[1/4] Generating & validating RF concept for: {concept_str!r}")
    concept = explainer.generate_concept(concept_str)
    lint_errors = explainer.lint_rf_units_and_notation(concept)
    if lint_errors:
        print("Concept validation/linting failed:", file=sys.stderr)
        for err in lint_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    # Re-align directory if explainer returned a differing slug
    if concept.get("topic_slug") and concept["topic_slug"] != topic_slug:
        bundle_dir = (output_root / concept["topic_slug"]).resolve()
        bundle_dir.mkdir(parents=True, exist_ok=True)

    concept_path = bundle_dir / "concept.json"
    concept_path.write_text(
        json.dumps(concept, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Step 3: Build interactive HTML, GIF, optional MP4, and 3 PNG keyframes
    log(
        f"[2/4] Rendering motion assets ({'GIF + MP4' if generate_mp4 else 'GIF only, no MP4'}) "
        f"-> {bundle_dir}"
    )
    motion_res = motion_engine.build_motion_assets(
        concept,
        bundle_dir,
        generate_mp4=generate_mp4,
    )

    # Step 4: Build explanation.md, cue_cards.csv, study_guide.pdf, study_guide.docx
    log("[3/4] Packaging Markdown, Anki CSV, PDF, and DOCX artifacts...")
    artifact_res = artifact_builder.build_artifacts(
        concept,
        bundle_dir,
        keyframe_paths=motion_res["keyframes"],
    )

    # Step 5: Optional QA verification via 04_qa/verify_bundle.py
    qa_status: str | None = None
    if verify:
        verify_script = PROJECT_ROOT / "04_qa" / "verify_bundle.py"
        if not verify_script.is_file():
            qa_status = "SKIPPED (04_qa/verify_bundle.py not found)"
            log(f"[4/4] {qa_status}")
        else:
            log("[4/4] Running QA bundle verification (04_qa/verify_bundle.py)...")
            verify_mod = importlib.import_module("04_qa.verify_bundle")
            qa_res = verify_mod.verify_bundle(bundle_dir)
            passed, detail = _evaluate_qa_result(qa_res)
            qa_status = f"{'PASS' if passed else 'FAIL'} ({detail})"
            if not passed:
                print(f"QA verification failed: {qa_status}", file=sys.stderr)
                return 1
    else:
        log("[4/4] Skipping QA verification (pass --verify to run 04_qa/verify_bundle.py).")

    elapsed_s = time.perf_counter() - t0

    if quiet:
        html_path = Path(motion_res["html_path"]).resolve()
        print(f"OK | {bundle_dir} | {html_path} | {elapsed_s:.2f}s")
    else:
        _print_summary_table(
            concept=concept,
            bundle_dir=bundle_dir,
            motion_res=motion_res,
            artifact_res=artifact_res,
            elapsed_s=elapsed_s,
            qa_status=qa_status,
        )

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run_tutor.py",
        description="Offline-first RF & Telecom Motion Tutor bundle generator.",
    )
    parser.add_argument(
        "concept",
        nargs="?",
        help='RF/telecom concept to teach (e.g. "TE10 rectangular waveguide mode").',
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=PROJECT_ROOT / "outputs",
        help="Root output directory; bundle is written to <output-root>/<topic_slug>/ (default: ./outputs).",
    )
    parser.add_argument(
        "--no-mp4",
        action="store_true",
        help="Skip ffmpeg MP4 encoding for faster runs (GIF and interactive HTML are still generated).",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Run 04_qa/verify_bundle.py after generation and exit with code 1 if any check fails.",
    )
    parser.add_argument(
        "--list-topics",
        action="store_true",
        help="List supported rich RF/telecom domain presets and exit.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Print minimal output.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_console()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_topics:
        _print_topics()
        return 0

    if not args.concept or not args.concept.strip():
        parser.error("Please provide a concept string or pass --list-topics.")

    return run_pipeline(
        concept_str=args.concept.strip(),
        output_root=args.output_root,
        generate_mp4=not args.no_mp4,
        verify=args.verify,
        quiet=args.quiet,
    )


if __name__ == "__main__":
    raise SystemExit(main())
