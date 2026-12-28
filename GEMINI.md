---
description: Architectural guardrails, offline zero-CDN invariants, and verification commands for the RF & Telecom Motion Tutor project.
---

# RF & Telecom Motion Tutor — Project Rules

## Module Boundaries & Imports
- **Digit-prefixed packages** (`00_spec`, `01_explainer`, `02_motion`, `03_artifacts`, `04_qa`, `05_web_app`) cannot use standard dotted `from 05_web_app import ...` syntax. Always load them via `importlib.import_module(...)`.
- When launching FastAPI via Uvicorn (e.g. `start_dashboard.py`), import `05_web_app.server` via `importlib.import_module` and pass `server_mod.app` directly to `uvicorn.run(app, ...)` rather than a dotted import string.
- **Core pipeline stability**: Treat `01_explainer/`, `02_motion/`, and `03_artifacts/` as stable core modules; do not modify them during dashboard/UI work (`05_web_app/`, `start_dashboard.py`) unless explicitly requested.

## Offline-First & Thread-Safety Invariants
- **Zero external CDNs**: Never introduce `http://` or `https://` URLs for scripts, fonts, stylesheets, or images in `05_web_app/static/` or generated HTML bundles.
- **Matplotlib thread safety**: Serialize all calls to `03_artifacts.math_renderer.render_latex_to_png` and `run_tutor.run_pipeline` behind a `threading.Lock()` in FastAPI handlers, and cache rendered equation PNGs.
- **Theme sync with embedded motion lab**: Keep light/dark theme synchronized into `#motionFrame` (`motion_interactive.html`) by setting `iframe.contentDocument.documentElement.setAttribute("data-theme", theme)` on load and on toggle.

## Verification
- After editing `05_web_app/` or `start_dashboard.py`, validate JavaScript syntax and all HTTP 200 API/download/security routes in a single sandboxed run:
  ```powershell
  node --check 05_web_app\static\app.js
  & 'C:\Users\yagne\AppData\Local\Python\pythoncore-3.14-64\python.exe' 05_web_app\test_server.py
  ```
