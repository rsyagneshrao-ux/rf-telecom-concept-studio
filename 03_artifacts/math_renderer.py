"""High-DPI LaTeX equation renderer using Matplotlib mathtext (STIX fontset)."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import Tuple

import matplotlib

matplotlib.use("Agg")

from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from PIL import Image  # noqa: E402


@dataclass(frozen=True)
class MathRenderResult:
    """Rendered equation PNG bytes and exact pixel dimensions."""

    png_bytes: bytes
    width_px: int
    height_px: int


_TEXT_CMD_RE = re.compile(r"\\text\s*\{")
_DFRAC_RE = re.compile(r"\\dfrac\b")
_TFRAC_RE = re.compile(r"\\tfrac\b")
_BOLD_SYM_RE = re.compile(r"\\boldsymbol\s*\{")
_OPNAME_RE = re.compile(r"\\operatorname\s*\{")


def _normalize_latex_for_mathtext(latex: str) -> str:
    """Normalize common LaTeX macros into Matplotlib mathtext-compatible syntax."""
    expr = latex.strip()
    if expr.startswith("$$") and expr.endswith("$$") and len(expr) >= 4:
        expr = expr[2:-2].strip()
    elif expr.startswith("$") and expr.endswith("$") and len(expr) >= 2:
        expr = expr[1:-1].strip()

    expr = _TEXT_CMD_RE.sub(r"\\mathrm{", expr)
    expr = _DFRAC_RE.sub(r"\\frac", expr)
    expr = _TFRAC_RE.sub(r"\\frac", expr)
    expr = _BOLD_SYM_RE.sub(r"\\mathbf{", expr)
    expr = _OPNAME_RE.sub(r"\\mathrm{", expr)
    expr = expr.replace(r"\implies", r"\Rightarrow")
    expr = expr.replace(r"\iff", r"\Leftrightarrow")
    expr = expr.replace(r"\lt", "<").replace(r"\gt", ">")
    expr = expr.replace(r"\,", r"\ ")
    return expr


def _render_text_block(
    text: str,
    *,
    dpi: int,
    fontsize: int,
    color: str,
    background: str | None,
    pad_inches: float,
    fontset: str,
    family: str,
) -> bytes:
    """Render a Matplotlib text/mathtext string tightly cropped into PNG bytes."""
    rc_overrides = {
        "mathtext.fontset": fontset,
        "font.family": family,
        "text.usetex": False,
    }
    with matplotlib.rc_context(rc_overrides):
        fig = Figure(figsize=(10.0, 2.5), dpi=dpi)
        canvas = FigureCanvasAgg(fig)
        if background is None or background.lower() == "transparent":
            fig.patch.set_alpha(0.0)
            transparent = True
            facecolor = "none"
        else:
            fig.patch.set_facecolor(background)
            fig.patch.set_alpha(1.0)
            transparent = False
            facecolor = background

        fig.text(
            0.5,
            0.5,
            text,
            fontsize=fontsize,
            color=color,
            ha="center",
            va="center",
        )
        canvas.draw()

        buf = io.BytesIO()
        fig.savefig(
            buf,
            format="png",
            dpi=dpi,
            bbox_inches="tight",
            pad_inches=pad_inches,
            transparent=transparent,
            facecolor=facecolor,
        )
        buf.seek(0)
        return buf.getvalue()


def _crop_and_measure_png(png_bytes: bytes, pad_px: int = 4) -> Tuple[bytes, int, int]:
    """Tightly trim excess transparent/uniform border if needed and return (bytes, w, h)."""
    with Image.open(io.BytesIO(png_bytes)) as img:
        rgba = img.convert("RGBA")
        # Crop to non-transparent pixels when transparent background is present
        alpha = rgba.getchannel("A")
        bbox = alpha.getbbox()
        if bbox is not None:
            left = max(0, bbox[0] - pad_px)
            top = max(0, bbox[1] - pad_px)
            right = min(rgba.width, bbox[2] + pad_px)
            bottom = min(rgba.height, bbox[3] + pad_px)
            # Only re-save if cropping actually reduces padding significantly
            if (left > 2 or top > 2 or rgba.width - right > 2 or rgba.height - bottom > 2):
                cropped = rgba.crop((left, top, right, bottom))
                out = io.BytesIO()
                cropped.save(out, format="PNG")
                return out.getvalue(), cropped.width, cropped.height
        return png_bytes, rgba.width, rgba.height


def render_latex_to_png(
    latex: str,
    *,
    dpi: int = 260,
    fontsize: int = 16,
    color: str = "#0F2942",
    background: str | None = "transparent",
    pad_inches: float = 0.06,
) -> tuple[bytes, int, int]:
    """Render a raw LaTeX math string into a crisp high-DPI PNG in memory.

    Returns ``(png_bytes, width_px, height_px)`` suitable for proportional embedding
    in both ReportLab PDF and python-docx documents.
    """
    if not (240 <= dpi <= 300):
        dpi = max(240, min(300, int(dpi)))

    normalized = _normalize_latex_for_mathtext(latex)
    if not normalized:
        normalized = r"\ "

    attempts = [
        (f"${normalized}$", "stix", "STIXGeneral"),
        (f"${normalized}$", "cm", "DejaVu Serif"),
        # Plain-text fallback only if mathtext parser fails on an unexpected symbol
        (latex.strip() or " ", "dejavusans", "DejaVu Sans"),
    ]

    last_error: Exception | None = None
    for text_expr, fontset, family in attempts:
        try:
            raw_png = _render_text_block(
                text_expr,
                dpi=dpi,
                fontsize=fontsize,
                color=color,
                background=background,
                pad_inches=pad_inches,
                fontset=fontset,
                family=family,
            )
            return _crop_and_measure_png(raw_png, pad_px=4)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue

    raise RuntimeError(f"Failed to render equation '{latex}': {last_error}") from last_error
