# Wave 1 Specification Contract (`00_spec/`)

This directory defines the single source of truth shared across all swarm modules in `rf_telecom_agent/`.

## Files
- `concept_schema.json` — JSON Schema (Draft 2020-12) for the structured concept payload (`concept.json`).
- `schema_utils.py` — Validation helper (`validate_concept`), topic slugifier (`slugify_topic`), LaTeX balance checker (`check_balanced_latex`), and canonical file constants.

## Bundle Directory Layout (`outputs/<topic_slug>/`)
Every run of `python run_tutor.py "<concept>"` writes a self-contained bundle to `outputs/<topic_slug>/`:
1. `concept.json` — Validated concept payload conforming to `00_spec/concept_schema.json`.
2. `explanation.md` — Layered RF explanation (30s intuition & analogy, math/Maxwell derivation with units, Ansys HFSS & lab debugging insights, 5+ active-recall cue cards with `<details>` answers).
3. `motion_interactive.html` — Offline-safe, zero-CDN HTML5 Canvas interactive motion visualization with play/pause, speed control, 2–3 physical sliders, dark/light theme support, and live RF readouts.
4. `motion_clip.gif` — 40–60 fps (default 50 fps, 20 ms frame delay) rendered Matplotlib animation.
5. `motion_clip.mp4` — Optional H.264 MP4 rendered via `ffmpeg` when available on the host.
6. `keyframes/frame_start.png`, `keyframes/frame_mid.png`, `keyframes/frame_peak.png` — 3 high-DPI (200+ DPI) PNG keyframes referenced by `study_guide.pdf` and `study_guide.docx`.
7. `study_guide.pdf` — Publication-grade printable PDF with Matplotlib-rendered equations, embedded keyframes, summary tables, HFSS/lab tips, and cue cards.
8. `study_guide.docx` — Editable Word document (`python-docx`, 11pt body font, styled tables, embedded high-DPI keyframes & rendered equations).
9. `cue_cards.csv` — UTF-8 CSV (`Front,Back,Tags`) ready for direct Anki import.

## Module Interface Contracts
- `01_explainer/explainer.py`:
  - `generate_concept(topic: str) -> dict`
  - `lint_rf_units_and_notation(concept: dict) -> list[str]`
  - `render_explanation_markdown(concept: dict) -> str`
  - `render_cue_cards_csv(concept: dict) -> str`
- `02_motion/motion_engine.py`:
  - `build_motion_assets(concept: dict, output_dir: Path, generate_mp4: bool = True) -> dict`
    Returns `{"html_path": Path, "gif_path": Path, "mp4_path": Path | None, "keyframes": {"frame_start": Path, "frame_mid": Path, "frame_peak": Path}, "frame_count": int, "fps": int}`.
- `03_artifacts/artifact_builder.py`:
  - `build_artifacts(concept: dict, output_dir: Path, keyframe_paths: dict[str, Path] | None = None) -> dict`
    Writes `explanation.md`, `cue_cards.csv`, `study_guide.pdf`, `study_guide.docx` and returns their paths.
- `04_qa/verify_bundle.py`:
  - `verify_bundle(bundle_dir: Path) -> dict` and CLI `python 04_qa/verify_bundle.py <bundle_dir>` exiting 0 iff 100% of checks pass.

## Python & Tooling Note
On this Windows host, Python 3.14 is located at `C:\Users\yagne\AppData\Local\Python\bin\python.exe` (installed packages include `numpy`, `matplotlib`, `pillow`, `jsonschema`, `python-docx`, `reportlab`, `pypdf`), `ffmpeg.exe` is on PATH, and `node.exe` is at `C:\Program Files\nodejs\node.exe`.
