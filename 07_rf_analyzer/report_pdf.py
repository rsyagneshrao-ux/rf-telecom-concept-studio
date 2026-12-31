"""Publication-grade PDF measurement & L-match report builder (Matplotlib + ReportLab)."""

from __future__ import annotations

import html
import math
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

_MPL_LOCK = threading.Lock()


def _draw_smith_grid(ax: Any) -> None:
    """Draw a clean normalized Smith Chart background grid."""
    theta = np.linspace(0.0, 2.0 * np.pi, 360)
    ax.plot(np.cos(theta), np.sin(theta), color="#1e293b", linewidth=1.4, zorder=1)
    ax.axhline(0.0, color="#64748b", linewidth=0.7, zorder=1)

    # Constant resistance circles
    for r in (0.2, 0.5, 1.0, 2.0, 5.0):
        cx = r / (1.0 + r)
        rad = 1.0 / (1.0 + r)
        lw = 1.0 if r == 1.0 else 0.55
        col = "#475569" if r == 1.0 else "#cbd5e1"
        ax.plot(cx + rad * np.cos(theta), rad * np.sin(theta), color=col, linewidth=lw, zorder=1)

    # Constant reactance arcs (clipped to unit circle)
    for x in (0.2, 0.5, 1.0, 2.0, 5.0):
        for sign in (+1.0, -1.0):
            xs = sign * x
            rad = 1.0 / abs(xs)
            cy = 1.0 / xs
            ang = np.linspace(0.0, 2.0 * np.pi, 500)
            px = 1.0 + rad * np.cos(ang)
            py = cy + rad * np.sin(ang)
            mask = (px * px + py * py) <= 1.0005
            px_m = np.where(mask, px, np.nan)
            py_m = np.where(mask, py, np.nan)
            ax.plot(px_m, py_m, color="#cbd5e1", linewidth=0.55, zorder=1)

    # Reference center marker (Z0)
    ax.scatter([0.0], [0.0], color="#0f172a", s=18, zorder=4)
    ax.text(0.04, -0.08, "50 Ω", fontsize=7.5, color="#334155")

    ax.set_aspect("equal", "box")
    ax.set_xlim(-1.08, 1.08)
    ax.set_ylim(-1.08, 1.08)
    ax.axis("off")


def _render_figures(analysis: dict[str, Any], tmp_dir: Path) -> tuple[Path, Path]:
    """Render Smith Chart + S-parameter comparison figures under _MPL_LOCK."""
    smith_path = tmp_dir / "smith_chart.png"
    sweep_path = tmp_dir / "s_param_sweeps.png"

    kpis = analysis["kpis"]
    l_match = analysis["l_match"]
    sweeps = analysis["sweeps"]
    freqs = np.array(sweeps["freqs_ghz"], dtype=float)
    s11_raw = np.array(sweeps["s11_db"], dtype=float)
    s11_matched = np.array(l_match["matched_s11_db_sweep"], dtype=float)
    vswr_raw = np.array(sweeps["vswr"], dtype=float)
    s21_db = sweeps.get("s21_db")
    s31_db = sweeps.get("s31_db")
    s41_db = sweeps.get("s41_db")

    with _MPL_LOCK:
        # 1. Smith Chart Figure
        fig_s, ax_s = plt.subplots(figsize=(5.4, 5.1), dpi=220)
        _draw_smith_grid(ax_s)

        raw_re = [pt["re"] for pt in sweeps["smith_raw"]]
        raw_im = [pt["im"] for pt in sweeps["smith_raw"]]
        ax_s.plot(raw_re, raw_im, color="#2563eb", linewidth=1.8, label="Raw S11 Sweep", zorder=3)
        ax_s.scatter(
            [kpis["gamma_real"]],
            [kpis["gamma_imag"]],
            color="#dc2626",
            s=46,
            zorder=5,
            label=f"Load Z_L @ {kpis['f0_ghz']:.3f} GHz",
        )

        traj = l_match.get("smith_trajectory") or []
        if len(traj) >= 2:
            t_re = [pt["re"] for pt in traj]
            t_im = [pt["im"] for pt in traj]
            ax_s.plot(t_re, t_im, color="#16a34a", linewidth=2.2, linestyle="-", label="L-Match Trajectory", zorder=6)
            ax_s.scatter([t_re[-1]], [t_im[-1]], color="#15803d", marker="*", s=95, zorder=7, label="Matched Input")

        ax_s.set_title(
            f"Normalized Smith Chart (Z0 = {analysis['z0_ohm']:.0f} Ω)",
            fontsize=10.5,
            fontweight="bold",
            color="#0f172a",
            pad=8,
        )
        ax_s.legend(loc="lower center", bbox_to_anchor=(0.5, -0.09), ncol=2, fontsize=7.5, frameon=True)
        fig_s.tight_layout()
        fig_s.savefig(smith_path, dpi=220, bbox_inches="tight")
        plt.close(fig_s)

        # 2. Return Loss + VSWR / S21 Figure
        fig_w, (ax1, ax2) = plt.subplots(2, 1, figsize=(6.6, 5.2), dpi=220, sharex=True)
        pt_marker = "o" if len(freqs) == 1 else None
        safe_name = str(analysis["filename"])

        # Top panel: |S11| raw vs L-matched
        ax1.plot(freqs, s11_raw, color="#2563eb", linewidth=1.8, marker=pt_marker, markersize=4, label="Raw |S11| (dB)")
        ax1.plot(freqs, s11_matched, color="#16a34a", linewidth=1.8, linestyle="--", marker=pt_marker, markersize=4, label="L-Matched |S11| (dB)")
        ax1.axhline(-10.0, color="#dc2626", linewidth=0.9, linestyle=":", label="-10 dB Spec")
        ax1.axvline(kpis["f0_ghz"], color="#64748b", linewidth=0.8, linestyle="-.")
        ax1.set_ylabel("|S11| (dB)", fontsize=9, fontweight="bold")
        ax1.set_title(
            f"Frequency Response — {safe_name}",
            fontsize=10.5,
            fontweight="bold",
            color="#0f172a",
        )
        y_min = min(float(np.min(s11_raw)), float(np.min(s11_matched)), -30.0)
        y_max = max(1.5, float(np.max(s11_raw)) + 1.0, float(np.max(s11_matched)) + 1.0)
        ax1.set_ylim(max(y_min - 3.0, -50.0), y_max)
        ax1.grid(True, linestyle=":", alpha=0.55)
        ax1.legend(loc="lower right", fontsize=7.5, frameon=True)

        # Bottom panel: S21/S31/S41 isolation (multi-port) or VSWR (1-port)
        if s21_db is not None and analysis["n_ports"] >= 2:
            ax2.plot(freqs, np.array(s21_db, dtype=float), color="#0284c7", linewidth=1.8, marker=pt_marker, markersize=4, label="|S21| (dB)")
            if s31_db is not None:
                ax2.plot(freqs, np.array(s31_db, dtype=float), color="#059669", linewidth=1.6, marker=pt_marker, markersize=4, label="|S31| (dB)")
            if s41_db is not None:
                ax2.plot(freqs, np.array(s41_db, dtype=float), color="#7c3aed", linewidth=1.6, marker=pt_marker, markersize=4, label="|S41| (dB)")
            ax2.axhline(-15.0, color="#d97706", linewidth=0.9, linestyle=":", label="-15 dB Isolation Ref")
            ax2.axvline(kpis["f0_ghz"], color="#64748b", linewidth=0.8, linestyle="-.")
            ax2.set_ylabel("Coupling |Sij| (dB)", fontsize=9, fontweight="bold")
            ax2.grid(True, linestyle=":", alpha=0.55)
            ax2.legend(loc="lower right", ncol=2, fontsize=7.2, frameon=True)
        else:
            vswr_clipped = np.clip(vswr_raw, 1.0, 10.0)
            ax2.plot(freqs, vswr_clipped, color="#ea580c", linewidth=1.8, marker=pt_marker, markersize=4, label="Raw VSWR")
            ax2.axhline(2.0, color="#dc2626", linewidth=0.9, linestyle=":", label="VSWR 2.0:1 Spec")
            ax2.axvline(kpis["f0_ghz"], color="#64748b", linewidth=0.8, linestyle="-.")
            ax2.set_ylabel("VSWR (:1)", fontsize=9, fontweight="bold")
            ax2.set_ylim(1.0, min(max(float(np.max(vswr_clipped)) + 0.5, 4.0), 10.5))
            ax2.grid(True, linestyle=":", alpha=0.55)
            ax2.legend(loc="upper right", fontsize=7.5, frameon=True)

        ax2.set_xlabel("Frequency (GHz)", fontsize=9, fontweight="bold")
        fig_w.tight_layout()
        fig_w.savefig(sweep_path, dpi=220, bbox_inches="tight")
        plt.close(fig_w)

    return smith_path, sweep_path


def build_touchstone_pdf_report(analysis: dict[str, Any], output_path: Path | str) -> Path:
    """Build a publication-grade PDF RF measurement & L-match report."""
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    kpis = analysis["kpis"]
    l_match = analysis["l_match"]
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "RFTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        textColor=colors.HexColor("#ffffff"),
        leading=20,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "RFSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        textColor=colors.HexColor("#cbd5e1"),
        leading=12,
    )
    h2_style = ParagraphStyle(
        "RFH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=10,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "RFBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.2,
        textColor=colors.HexColor("#1e293b"),
        leading=13,
        spaceAfter=4,
    )

    with tempfile.TemporaryDirectory(prefix="rf_report_") as tmp:
        smith_png, sweep_png = _render_figures(analysis, Path(tmp))

        doc = SimpleDocTemplate(
            str(out_path),
            pagesize=letter,
            leftMargin=0.6 * inch,
            rightMargin=0.6 * inch,
            topMargin=0.55 * inch,
            bottomMargin=0.55 * inch,
            title=f"RF Touchstone Report - {analysis['filename']}",
            author="RF Telecom AI Studio",
        )

        story: list[Any] = []

        # Header banner table
        ts_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        banner_data = [
            [
                Paragraph("RF Touchstone Measurement &amp; L-Match Report", title_style),
            ],
            [
                Paragraph(
                    f"File: {html.escape(str(analysis['filename']))} &nbsp;|&nbsp; Ports: {analysis['n_ports']} &nbsp;|&nbsp; "
                    f"Z0: {analysis['z0_ohm']:.0f} Ω &nbsp;|&nbsp; Analysis ID: {html.escape(str(analysis['analysis_id']))} &nbsp;|&nbsp; {ts_str}",
                    subtitle_style,
                )
            ],
        ]
        banner = Table(banner_data, colWidths=[7.3 * inch])
        banner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0f172a")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 12),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                    ("TOPPADDING", (0, 0), (0, 0), 10),
                    ("BOTTOMPADDING", (0, 1), (0, 1), 10),
                ]
            )
        )
        story.append(banner)
        story.append(Spacer(1, 0.14 * inch))

        # KPI Table
        story.append(Paragraph("1. Measured RF Key Performance Indicators", h2_style))
        sign_x = "+" if kpis["z_in_imag_ohm"] >= 0 else "-"
        kpi_rows = [
            ["Metric", "Measured Value", "Metric", "Measured Value"],
            [
                "Resonant Frequency (f0)",
                f"{kpis['f0_ghz']:.4f} GHz",
                "Min Return Loss |S11|",
                f"{kpis['min_s11_db']:.2f} dB",
            ],
            [
                "VSWR at f0",
                f"{kpis['vswr_at_f0']:.2f} : 1",
                "-10 dB Bandwidth",
                f"{kpis['bw_10db_mhz']:.1f} MHz ({kpis['bw_10db_pct']:.2f}%)",
            ],
            [
                "Input Impedance Z_in(f0)",
                f"{kpis['z_in_real_ohm']:.2f} {sign_x} j{abs(kpis['z_in_imag_ohm']):.2f} Ω",
                "Reflection Coeff Γ(f0)",
                f"{kpis['gamma_real']:+.4f} {kpis['gamma_imag']:+.4f}j",
            ],
        ]
        if analysis["n_ports"] == 2 and kpis.get("isolation_at_f0_db") is not None:
            dg_txt = f" | DG: {kpis['dg_at_f0_db']:.3f} dB" if kpis.get("dg_at_f0_db") is not None else ""
            kpi_rows.append(
                [
                    "Port Isolation at f0",
                    f"{kpis['isolation_at_f0_db']:.2f} dB (min S21: {kpis['min_s21_db']:.2f} dB)",
                    "MIMO ECC / DG at f0",
                    f"{kpis['ecc_at_f0']:.5f}{dg_txt}",
                ]
            )
        elif analysis["n_ports"] == 4 and kpis.get("worst_isolation_at_f0_db") is not None:
            kpi_rows.append(
                [
                    "4-Port Isolations (f0)",
                    f"S21 {kpis['isolation_at_f0_db']:.1f} / S31 {kpis['isolation_31_at_f0_db']:.1f} / S41 {kpis['isolation_41_at_f0_db']:.1f} dB",
                    "Worst Iso / Max ECC",
                    f"{kpis['worst_isolation_at_f0_db']:.2f} dB / {kpis['max_ecc_at_f0']:.5f}",
                ]
            )
            kpi_rows.append(
                [
                    "Min Diversity Gain (f0)",
                    f"{kpis['min_dg_at_f0_db']:.4f} dB",
                    "ECC (1-2) / DG (1-2)",
                    f"{kpis['ecc_at_f0']:.5f} / {kpis['dg_at_f0_db']:.4f} dB",
                ]
            )

        kpi_table = Table(kpi_rows, colWidths=[1.85 * inch, 1.8 * inch, 1.85 * inch, 1.8 * inch])
        kpi_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.6),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc"), colors.white]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(kpi_table)
        story.append(Spacer(1, 0.12 * inch))

        # L-Match Table
        story.append(Paragraph("2. Synthesized L-Section Matching Network", h2_style))
        sc = l_match["series_component"]
        pc = l_match["shunt_component"]
        lm_rows = [
            ["Topology", "Series Element", "Shunt Element", "L (nH) / C (pF)", "Q-Factor", "Matched |S11| / VSWR"],
            [
                l_match["topology"],
                f"{sc['type']} = {sc['value']:.3f} {sc['unit']}",
                f"{pc['type']} = {pc['value']:.3f} {pc['unit']}",
                f"{l_match['l_nh']:.3f} nH / {l_match['c_pf']:.3f} pF",
                f"{l_match['q_factor']:.2f}",
                f"{l_match.get('matched_s11_display') or format(l_match['matched_s11_db_at_f0'], '.1f') + ' dB'} / {l_match['matched_vswr_at_f0']:.2f}:1"
                + (
                    f"  (E24: {l_match['e24_l_nh']:g} nH / {l_match['e24_c_pf']:g} pF -> "
                    f"{l_match['e24_matched_s11_db_at_f0']:.1f} dB)"
                    if l_match.get("e24_l_nh", 0.0) > 0 and l_match.get("e24_c_pf", 0.0) > 0
                    else ""
                ),
            ],
        ]
        lm_table = Table(
            lm_rows,
            colWidths=[2.15 * inch, 1.05 * inch, 1.05 * inch, 1.2 * inch, 0.65 * inch, 1.2 * inch],
        )
        lm_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#065f46")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#ecfdf5")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(lm_table)
        story.append(Spacer(1, 0.14 * inch))

        # Charts side-by-side
        story.append(Paragraph("3. Smith Chart Trajectory &amp; S-Parameter Sweeps", h2_style))
        img_smith = RLImage(str(smith_png), width=3.35 * inch, height=3.25 * inch)
        img_sweep = RLImage(str(sweep_png), width=3.85 * inch, height=3.1 * inch)
        chart_table = Table([[img_smith, img_sweep]], colWidths=[3.4 * inch, 3.9 * inch])
        chart_table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 2),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        story.append(chart_table)
        story.append(Spacer(1, 0.12 * inch))

        # RF Lab Advice
        story.append(Paragraph("4. RF Lab Matching Recommendations", h2_style))
        for bullet in analysis.get("matching_advice", []):
            safe_text = bullet.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            story.append(Paragraph(f"&bull;&nbsp; {safe_text}", body_style))

        doc.build(story)

    return out_path
