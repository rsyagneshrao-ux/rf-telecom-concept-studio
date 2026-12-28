# RF & Telecom Concept Studio

An **offline-first, Gemini-style RF, microwave, antenna, and telecommunications engineering studio** combining interactive 60 fps HTML5 Canvas physics simulations, a real-time Touchstone (`.s1p / .s2p`) Smith Chart & L-match network analyzer, Ansys HFSS PyAEDT script automation, multi-provider AI reasoning with grounded citations, and on-demand publication-grade exports.

---

## Key Features

- **Fast Chat First + Good-Teacher AI Router (`01_explainer/`)**
  - Multi-provider free router supporting **Google Gemini Thinking Mode** (with optional Google Search Grounding & clickable web citations), **Groq** fast fallback, **OpenRouter** reasoning fallback, and transparent **Offline RF Synthesis** when no API key is configured.
  - **BYOK (Bring Your Own Key):** Users can enter `GEMINI_API_KEY`, `GROQ_API_KEY`, or `OPENROUTER_API_KEY` directly in the browser (`localStorage` only — never logged or written to disk).
  - Collapsible **"Show thinking"** drawer, Maxwell/RF derivations with strict SI/RF units (`GHz`, `MHz`, `dB`, `dBi`, `Ω`, `λ`), Ansys HFSS & VNA bench tips, and flip-to-reveal active-recall cue cards.
- **Interactive 60 fps Motion Lab (`02_motion/`)**
  - Zero-CDN, self-contained HTML5 Canvas simulators across 7 physics engines (`standing_wave_tline`, `waveguide_te10`, `smith_stub_matching`, `phased_array_steering`, `mimo_dgs_isolation`, `gpr_monocycle_pulse`, `generic_rf_wave`).
  - Includes `0.5x / 1x / 2x` speed presets, parameter sliders, live RF telemetry, dark/light theme sync, and **"Play Guided Steps"** chapter walkthrough mode.
- **Touchstone `.s1p / .s2p` Analyzer & L-Match Solver (`07_rf_analyzer/`)**
  - Upload `.s1p` or `.s2p` VNA measurements (or test instantly with built-in **2.4 GHz Mismatched Patch** and **3.5 GHz 5G MIMO** samples).
  - Interactive HiDPI Canvas **Smith Chart** with constant-$r$ / constant-$x$ grid, hover tooltips ($f$, $Z_{in}$, $|S_{11}|$, VSWR), animated **"Show L-Match Path"** trajectory, and frequency sweep comparison ($|S_{11}|$ raw vs. matched, $|S_{21}|$ isolation, ECC).
  - One-click **Export PDF Report** powered by Matplotlib + ReportLab.
- **Pro RF & Telecom Skills (`08_skills/`)**
  - **Ansys HFSS & PyAEDT Automation (`hfss_pyaedt`):** Synthesizes geometry dimensions (microstrip patch, n78 MIMO DGS, or rectangular waveguide), generates `ast.parse()`-validated PyAEDT Python scripts with Optimetrics & PSO optimization hooks, and provides one-click `.py` download.
  - **Deep RF Research & Trade-Off (`deep_research`):** Substrate trade-off matrices (Rogers RT/duroid 5880, RO4350B, FR-4), fabrication tolerance sensitivity, and VNA lab debugging checklists.
- **On-Demand Single-Format Exports (`03_artifacts/`)**
  - Export **PDF Study Guide**, **Editable Word DOCX**, **60 fps MP4 Video** (with automatic GIF fallback if `ffmpeg` is absent), **Anki CSV Cue Cards**, or **Copy Markdown** on demand — never slowing down chat turns.

---

## Quarterly INR Plans & Tier Architecture

| Tier | Quarterly Price | Included Capabilities |
| :--- | :--- | :--- |
| **Free** | **₹0** / forever | Fast Chat, up to 5 Deep Research queries/day, 60 fps HTML5 Canvas animations, built-in presets, unlimited BYOK |
| **Student Plus** | **₹49** / 3 months *(env `STUDENT_PLUS_PRICE_INR` 30–50)* | Unlimited Deep Research + citations, Touchstone `.s1p/.s2p` Analyzer & L-Match, unlimited PDF/DOCX/60fps Video/Anki CSV exports, Supabase cloud history |
| **RF Pro & Automation** | **₹100** / 3 months | Everything in Student Plus + Ansys HFSS & PyAEDT Automation (`.py` scripts), Deep RF Research & Trade-Off Skill, future skill packs |

> **Local Development (`DEV_MODE=true`):** Defaults the active tier to `rf_pro` and exposes a **Dev Tier Switcher** in the header (`free` / `student_plus` / `rf_pro`) so access gating and Razorpay/UPI checkout placeholders can be tested locally. Production `Dockerfile` sets `DEV_MODE=false`.

---

## System Architecture

```text
rf_telecom_agent/
├── 00_spec/           # Canonical JSON schema, studio_contract.json & validators
├── 01_explainer/      # Concept bank, model_router.py (Gemini/Groq/OpenRouter/Offline), linters
├── 02_motion/         # Analytical RF models, 60fps HTML5 Canvas generator, MP4/GIF/keyframe renderer
├── 03_artifacts/      # ReportLab PDF, python-docx DOCX & Matplotlib LaTeX equation renderer
├── 04_qa/             # Automated end-to-end bundle verifier (verify_bundle.py)
├── 05_web_app/        # FastAPI backend, plans/rate-limiter & zero-CDN Gemini-style web UI
├── 06_storage/        # Supabase Storage REST sync with automatic local outputs/ fallback
├── 07_rf_analyzer/    # Pure-Python Touchstone parser, L-match solver & PDF measurement reports
├── 08_skills/         # Extensible Pro RF skill registry (PyAEDT HFSS + Deep Research)
├── start_dashboard.py # Web studio launcher (uvicorn)
├── run_tutor.py       # Single-command CLI bundle generator
└── Dockerfile         # Production container (Python 3.11 + ffmpeg + DejaVu fonts)
```

---

## Quickstart (Local)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional) Configure AI / Supabase / Razorpay keys
cp .env.example .env

# 3. Launch the Web Studio
python start_dashboard.py --open
```

Open `http://localhost:8000` in your browser (best experienced on a laptop or desktop `>= 1024px`).

### CLI Bundle Generator

```bash
python run_tutor.py "TE10 rectangular waveguide mode" --verify
```

---

## Docker & Hugging Face Spaces Deployment

```bash
docker build -t rf-telecom-studio .
docker run -p 7860:7860 -e PORT=7860 -e GEMINI_API_KEY=your_key rf-telecom-studio
```

The container runs with `DEV_MODE=false`, includes `ffmpeg` for 60 fps MP4 video rendering, and binds `0.0.0.0:${PORT:-7860}`.
