#!/usr/bin/env python3
"""Launch the Offline-First RF & Telecom Motion Tutor FastAPI web dashboard.

Usage:
    python start_dashboard.py
    python start_dashboard.py --host 127.0.0.1 --port 8000
    python start_dashboard.py --open
"""

from __future__ import annotations

import argparse
import importlib
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

PROJECT_ROOT = Path(__file__).resolve().parent


def _configure_utf8_console() -> None:
    """Ensure UTF-8 console output on Windows PowerShell for RF symbols (Ω, λ, Γ)."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="start_dashboard.py",
        description="Start the Offline-First RF & Telecom Motion Tutor web dashboard.",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("HOST", "0.0.0.0"),
        help="Bind host address (default: 0.0.0.0 or HOST env var).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", 8000)),
        help="Bind TCP port (default: PORT env var or 8000).",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        dest="open_browser",
        help="Open the dashboard URL in the default web browser after startup.",
    )
    return parser


def _open_browser_delayed(url: str, delay_sec: float = 1.2) -> None:
    def _worker() -> None:
        time.sleep(delay_sec)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_console()
    args = build_parser().parse_args(argv)

    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))

    server_mod = importlib.import_module("05_web_app.server")

    display_host = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    url = f"http://{display_host}:{args.port}"

    print("=" * 72, flush=True)
    print("RF & Telecom Motion Tutor — Offline Web Dashboard", flush=True)
    print(f"Serving at: {url} (bind {args.host}:{args.port})", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    print("=" * 72, flush=True)

    if args.open_browser:
        _open_browser_delayed(url)

    uvicorn.run(
        server_mod.app,
        host=args.host,
        port=args.port,
        log_level="info",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
