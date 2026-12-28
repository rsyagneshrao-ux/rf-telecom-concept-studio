"""Matplotlib + Pillow + ffmpeg renderer for GIF, MP4, and 220-DPI PNG keyframes."""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, Rectangle
import numpy as np
from PIL import Image

try:
    from .physics_models import (
        compute_generic_rf_state,
        compute_gpr_monocycle_state,
        compute_mimo_dgs_state,
        compute_phased_array_state,
        compute_smith_stub_state,
        compute_standing_wave_state,
        compute_waveguide_te10_state,
    )
except ImportError:
    from physics_models import (
        compute_generic_rf_state,
        compute_gpr_monocycle_state,
        compute_mimo_dgs_state,
        compute_phased_array_state,
        compute_smith_stub_state,
        compute_standing_wave_state,
        compute_waveguide_te10_state,
    )

# Clean publication-grade light palette for PDF/DOCX keyframes & GIF/MP4
BG_FIG = "#F8FAFC"
BG_AX = "#FFFFFF"
NAVY = "#0F2942"
SLATE = "#334155"
MUTED = "#64748B"
GRID_COLOR = "#E2E8F0"
BLUE = "#0284C7"      # Incident / Primary wave
AMBER = "#D97706"     # Reflected wave
CRIMSON = "#DC2626"   # Total / Envelope / Highlight
TEAL = "#0D9488"      # Secondary / Matched / H-field
VIOLET = "#7C3AED"    # Auxiliary curve


def _active_beat_text(concept: dict[str, Any], t_norm: float) -> str:
    """Return active storyboard beat narration for normalized time t_norm."""
    beats = concept.get("motion_storyboard", {}).get("beats", [])
    for beat in beats:
        if beat["t_start"] <= t_norm <= beat["t_end"]:
            return beat["narration"]
    return beats[0]["narration"] if beats else concept.get("topic_title", "")


def _canvas_to_rgb_image(fig: plt.Figure) -> Image.Image:
    """Convert drawn Matplotlib Agg figure into a standalone RGB Pillow Image."""
    fig.canvas.draw()
    w, h = fig.canvas.get_width_height()
    buf = bytes(fig.canvas.buffer_rgba())
    return Image.frombytes("RGBA", (w, h), buf).convert("RGB")


def _build_standing_wave_plotter(
    concept: dict[str, Any], fig: plt.Figure
) -> Callable[[float, str | None], None]:
    """Create reusable Matplotlib artists for standing_wave_tline."""
    gs = fig.add_gridspec(1, 2, width_ratios=[1.68, 1.0], wspace=0.22, left=0.07, right=0.97, top=0.82, bottom=0.14)
    ax = fig.add_subplot(gs[0, 0])
    ax_p = fig.add_subplot(gs[0, 1])

    st0 = compute_standing_wave_state(concept, 0.0)
    z_lam = st0["z_lam"]
    y_lim = 2.35

    ax.set_facecolor(BG_AX)
    ax.grid(True, color=GRID_COLOR, linestyle="--", linewidth=0.8)
    ax.axhline(0.0, color=MUTED, linewidth=0.9)
    ax.axvline(0.0, color=NAVY, linewidth=2.4, zorder=4)
    ax.text(-0.025, y_lim - 0.14, "Load\n$z=0$", ha="right", va="top", fontsize=8.5, fontweight="bold", color=NAVY,
            bbox=dict(boxstyle="round,pad=0.2", facecolor="#E0F2FE", edgecolor=BLUE, lw=0.8))
    ax.annotate("Source", xy=(-1.18, y_lim - 0.16), xytext=(-1.46, y_lim - 0.16),
                arrowprops=dict(arrowstyle="->", color=SLATE, lw=1.5), fontsize=8.5, fontweight="bold", color=SLATE, va="center")

    # Static envelope & Vmax/Vmin annotations
    env = st0["envelope"]
    ax.fill_between(z_lam, -env, env, color=CRIMSON, alpha=0.09, label="Envelope $\\pm|V(z)|$")
    ax.plot(z_lam, env, color=CRIMSON, linestyle=":", linewidth=1.2, alpha=0.8)
    ax.plot(z_lam, -env, color=CRIMSON, linestyle=":", linewidth=1.2, alpha=0.8)

    ax.axhline(st0["v_max"], color=TEAL, linestyle="--", linewidth=0.9, alpha=0.65)
    ax.axhline(st0["v_min"], color=VIOLET, linestyle="--", linewidth=0.9, alpha=0.65)
    ax.text(-1.47, st0["v_max"] + 0.05, f"$V_{{max}}={st0['v_max']:.2f}$", fontsize=8, color=TEAL, fontweight="bold")
    ax.text(-1.47, st0["v_min"] + 0.05, f"$V_{{min}}={st0['v_min']:.2f}$", fontsize=8, color=VIOLET, fontweight="bold")

    # Quarter-wavelength bracket placed cleanly above upper envelope away from legend & corner labels
    z1, z2 = min(st0["z_vmax"], st0["z_vmin"]), max(st0["z_vmax"], st0["z_vmin"])
    y_br = min(st0["v_max"] + 0.18, y_lim - 0.28)
    ax.annotate("", xy=(z1, y_br), xytext=(z2, y_br), arrowprops=dict(arrowstyle="<->", color=NAVY, lw=1.3))
    ax.text(0.5 * (z1 + z2), y_br + 0.07, "$\\lambda/4$ spacing", ha="center", va="bottom", fontsize=8, color=NAVY, fontweight="bold")

    line_vp, = ax.plot(z_lam, st0["v_plus"], color=BLUE, linewidth=1.5, linestyle="--", alpha=0.85, label="Incident $V^+(z,t)$")
    line_vm, = ax.plot(z_lam, st0["v_minus"], color=AMBER, linewidth=1.5, linestyle="-.", alpha=0.9, label="Reflected $V^-(z,t)$")
    line_vt, = ax.plot(z_lam, st0["v_total"], color=CRIMSON, linewidth=2.5, label="Total $V(z,t)$")

    ax.set_xlim(-1.52, 0.06)
    ax.set_ylim(-y_lim, y_lim)
    ax.set_xlabel("Normalized Position $z / \\lambda$ (toward load at $z=0$)", fontsize=9.5, color=SLATE, fontweight="bold")
    ax.set_ylabel("Normalized Voltage $V / V_0^+$", fontsize=9.5, color=SLATE, fontweight="bold")
    ax.set_title("Standing Wave & Traveling Components", fontsize=10.5, color=NAVY, fontweight="bold", pad=8)
    ax.legend(loc="lower left", fontsize=7.8, framealpha=0.92, ncol=2)

    # Right panel: Complex Gamma-plane + Telemetry box
    ax_p.set_facecolor(BG_AX)
    ax_p.set_aspect("equal", adjustable="box")
    ax_p.set_xlim(-1.22, 1.22)
    ax_p.set_ylim(-1.62, 1.22)
    ax_p.axis("off")

    unit_c = Circle((0, 0), 1.0, fill=False, edgecolor=NAVY, linewidth=1.6)
    ax_p.add_patch(unit_c)
    for r_ring in (0.33, 0.66):
        ax_p.add_patch(Circle((0, 0), r_ring, fill=False, edgecolor=GRID_COLOR, linewidth=0.8, linestyle="--"))
    vswr_c = Circle((0, 0), max(0.01, st0["gamma_mag"]), fill=False, edgecolor=AMBER, linewidth=1.6, linestyle="--")
    ax_p.add_patch(vswr_c)
    ax_p.plot([-1.05, 1.05], [0, 0], color=GRID_COLOR, linewidth=0.9)
    ax_p.plot([0, 0], [-1.05, 1.05], color=GRID_COLOR, linewidth=0.9)
    ax_p.text(1.06, 0.0, "Re($\\Gamma$)", fontsize=8, color=MUTED, va="center")
    ax_p.text(0.03, 1.07, "Im($\\Gamma$)", fontsize=8, color=MUTED, ha="left")
    ax_p.set_title("Complex $\\Gamma$-Plane & Telemetry", fontsize=10.5, color=NAVY, fontweight="bold", pad=8)

    phasor_line, = ax_p.plot([0.0, st0["gamma_c"].real], [0.0, st0["gamma_c"].imag], color=CRIMSON, linewidth=2.4, marker="o", markevery=[1], markersize=6)
    load_dot, = ax_p.plot([st0["gamma_c"].real], [st0["gamma_c"].imag], marker="s", color=NAVY, markersize=6, label="$\\Gamma_L$")

    tel_text = (
        f"$|\\Gamma| = {st0['gamma_mag']:.2f}$   VSWR $= {st0['vswr']:.2f}:1$\n"
        f"RL $= {st0['rl_db']:.1f}$ dB   ML $= {st0['ml_db']:.2f}$ dB\n"
        f"$\\lambda = {st0['lam_mm']:.1f}$ mm ($f={st0['freq_ghz']:.2f}$ GHz)\n"
        f"$P_{{refl}}={st0['p_refl_pct']:.1f}\\%$   $P_{{deliv}}={st0['p_deliv_pct']:.1f}\\%$"
    )
    ax_p.text(
        0.0, -1.36, tel_text, ha="center", va="center", fontsize=8.3, color=NAVY,
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#F1F5F9", edgecolor=SLATE, lw=0.9),
    )

    sup = fig.suptitle(concept.get("topic_title", "Standing Waves & VSWR"), fontsize=12.5, fontweight="bold", color=NAVY, y=0.96)
    sub = fig.text(0.5, 0.90, "", ha="center", va="center", fontsize=9.2, color=SLATE)
    banner = fig.text(0.5, 0.03, "", ha="center", va="center", fontsize=8.8, fontweight="bold", color=NAVY,
                      bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF3C7", edgecolor=AMBER, lw=1.0), visible=False)

    def update(t_norm: float, annotation: str | None = None) -> None:
        st = compute_standing_wave_state(concept, t_norm)
        line_vp.set_ydata(st["v_plus"])
        line_vm.set_ydata(st["v_minus"])
        line_vt.set_ydata(st["v_total"])
        # Rotate Gamma(z) phasor smoothly around constant-VSWR circle with omega*t
        ang = st["theta_g"] - 2.0 * math.pi * t_norm
        gx = st["gamma_mag"] * math.cos(ang)
        gy = st["gamma_mag"] * math.sin(ang)
        phasor_line.set_data([0.0, gx], [0.0, gy])
        sub.set_text(_active_beat_text(concept, t_norm))
        if annotation:
            banner.set_text(annotation)
            banner.set_visible(True)
        else:
            banner.set_visible(False)

    return update


def _build_waveguide_plotter(
    concept: dict[str, Any], fig: plt.Figure
) -> Callable[[float, str | None], None]:
    """Create reusable Matplotlib artists for waveguide_te10."""
    gs = fig.add_gridspec(1, 2, width_ratios=[1.75, 1.0], wspace=0.25, left=0.07, right=0.97, top=0.82, bottom=0.14)
    ax = fig.add_subplot(gs[0, 0])
    ax_t = fig.add_subplot(gs[0, 1])

    st0 = compute_waveguide_te10_state(concept, 0.0)
    im = ax.imshow(
        st0["ey_2d"],
        extent=[st0["z_mm"][0], st0["z_mm"][-1], 0.0, st0["width_a_mm"]],
        origin="lower",
        aspect="auto",
        cmap="RdBu_r",
        vmin=-1.0,
        vmax=1.0,
    )
    ax.set_xlabel("Propagation Distance $z$ (mm)", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.set_ylabel("Waveguide Width $x$ (mm)", fontsize=9.5, fontweight="bold", color=SLATE)
    mode_tag = "PROPAGATING" if st0["propagating"] else "CUTOFF EVANESCENT"
    ax.set_title(f"$TE_{{10}}$ $E_y(x,z,t)$ Field — {mode_tag}", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)

    ax_t.set_facecolor(BG_AX)
    ax_t.grid(True, color=GRID_COLOR, linestyle="--", linewidth=0.8)
    ax_t.plot(st0["transverse_1d"], st0["x_norm"] * st0["width_a_mm"], color=BLUE, linewidth=2.5, label="$\\sin(\\pi x/a)$")
    ax_t.set_xlim(-0.08, 1.12)
    ax_t.set_ylim(0.0, st0["width_a_mm"])
    ax_t.set_xlabel("Normalized $|E_y|$", fontsize=9.5, fontweight="bold", color=SLATE)
    ax_t.set_title("Transverse Profile & Metrics", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)

    lg_str = f"{st0['lambda_g_mm']:.1f} mm" if math.isfinite(st0["lambda_g_mm"]) else "Cutoff (∞)"
    vp_str = f"{st0['vp_over_c']:.2f}c" if math.isfinite(st0["vp_over_c"]) else "∞"
    tel = (
        f"$f = {st0['freq_ghz']:.2f}$ GHz | $f_c = {st0['fc_ghz']:.2f}$ GHz\n"
        f"$\\lambda_g =$ {lg_str} | $Z_{{TE}} = {st0['z_te']:.0f}\\,\\Omega$\n"
        f"$v_p =$ {vp_str} | $v_g = {st0['vg_over_c']:.2f}c$"
    )
    ax_t.text(0.5, 0.14, tel, transform=ax_t.transAxes, ha="center", va="center", fontsize=8.3, color=NAVY,
              bbox=dict(boxstyle="round,pad=0.35", facecolor="#F1F5F9", edgecolor=SLATE, lw=0.9))

    fig.suptitle(concept.get("topic_title", "TE10 Waveguide Mode"), fontsize=12.5, fontweight="bold", color=NAVY, y=0.96)
    sub = fig.text(0.5, 0.90, "", ha="center", va="center", fontsize=9.2, color=SLATE)
    banner = fig.text(0.5, 0.03, "", ha="center", va="center", fontsize=8.8, fontweight="bold", color=NAVY,
                      bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF3C7", edgecolor=AMBER, lw=1.0), visible=False)

    def update(t_norm: float, annotation: str | None = None) -> None:
        st = compute_waveguide_te10_state(concept, t_norm)
        im.set_data(st["ey_2d"])
        sub.set_text(_active_beat_text(concept, t_norm))
        if annotation:
            banner.set_text(annotation)
            banner.set_visible(True)
        else:
            banner.set_visible(False)

    return update


def _build_smith_stub_plotter(
    concept: dict[str, Any], fig: plt.Figure
) -> Callable[[float, str | None], None]:
    """Create reusable Matplotlib artists for smith_stub_matching."""
    gs = fig.add_gridspec(1, 2, width_ratios=[1.35, 1.0], wspace=0.18, left=0.05, right=0.97, top=0.82, bottom=0.14)
    ax = fig.add_subplot(gs[0, 0])
    ax_info = fig.add_subplot(gs[0, 1])

    st0 = compute_smith_stub_state(concept, 0.0)
    ax.set_facecolor(BG_AX)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(-1.12, 1.12)
    ax.set_ylim(-1.12, 1.12)
    ax.axis("off")

    # Constant-r circles
    for r_val, lw, col in ((0.0, 1.5, NAVY), (0.5, 0.7, GRID_COLOR), (1.0, 1.4, TEAL), (2.0, 0.7, GRID_COLOR)):
        cx = r_val / (1.0 + r_val)
        rad = 1.0 / (1.0 + r_val)
        ax.add_patch(Circle((cx, 0.0), rad, fill=False, edgecolor=col, linewidth=lw))
    # g=1 circle (left-shifted mirror of r=1 circle)
    ax.add_patch(Circle((-0.5, 0.0), 0.5, fill=False, edgecolor=TEAL, linewidth=1.6, linestyle="--"))
    ax.plot([-1.0, 1.0], [0.0, 0.0], color=MUTED, linewidth=0.9)

    # Constant-VSWR circle
    ax.add_patch(Circle((0.0, 0.0), st0["gamma_mag"], fill=False, edgecolor=AMBER, linewidth=1.7, linestyle=":"))

    # Plot z_L, y_L, y_g1, and matched center
    ax.plot([st0["gamma_l"].real], [st0["gamma_l"].imag], "o", color=BLUE, markersize=8, label="$z_L$ (Load)")
    ax.plot([st0["gamma_y"].real], [st0["gamma_y"].imag], "s", color=AMBER, markersize=7, label="$y_L = 1/z_L$")
    ax.plot([st0["gamma_l"].real, st0["gamma_y"].real], [st0["gamma_l"].imag, st0["gamma_y"].imag], "--", color=MUTED, lw=0.9)
    ax.plot([st0["gamma_g1"].real], [st0["gamma_g1"].imag], "^", color=TEAL, markersize=8, label="$g=1$ intersection")
    ax.plot([0.0], [0.0], "*", color=CRIMSON, markersize=11, label="Matched $(1+j0)$")

    # Rotation arc from y_L to g=1
    th_arc = np.linspace(st0["ang_y"], st0["ang_y"] - st0["cw_delta"], 60)
    ax.plot(st0["gamma_mag"] * np.cos(th_arc), st0["gamma_mag"] * np.sin(th_arc), color=AMBER, linewidth=2.2)
    # Stub cancellation line from g=1 intersection to origin
    ax.plot([st0["gamma_g1"].real, 0.0], [st0["gamma_g1"].imag, 0.0], color=CRIMSON, linewidth=2.2)

    cursor, = ax.plot([st0["gamma_y"].real], [st0["gamma_y"].imag], "o", color=CRIMSON, markersize=9, zorder=6)
    ax.set_title("Smith Chart Single-Stub Matching Trajectory", fontsize=10.5, fontweight="bold", color=NAVY, pad=6)
    ax.legend(loc="lower left", fontsize=7.6, framealpha=0.92)

    ax_info.axis("off")
    info_txt = (
        f"Normalized Load:\n"
        f"  $z_L = {st0['r_norm']:.2f} + j{st0['x_norm']:+.2f}$\n"
        f"  $y_L = {st0['y_l'].real:.2f} {st0['y_l'].imag:+.2f}j$\n\n"
        f"Mismatch Metrics:\n"
        f"  $|\\Gamma| = {st0['gamma_mag']:.3f}$\n"
        f"  VSWR $= {st0['vswr']:.2f}:1$\n\n"
        f"Shunt Open-Stub Solution:\n"
        f"  Distance $d = {st0['d_lambda']:.3f}\\,\\lambda$\n"
        f"  Stub Length $l = {st0['l_stub_lambda']:.3f}\\,\\lambda$\n"
        f"  Susceptance $b_s = {st0['b_stub']:+.2f}$"
    )
    ax_info.text(0.08, 0.52, info_txt, va="center", ha="left", fontsize=9.2, color=NAVY,
                 bbox=dict(boxstyle="round,pad=0.55", facecolor="#F1F5F9", edgecolor=SLATE, lw=1.0))

    fig.suptitle(concept.get("topic_title", "Smith Chart Stub Matching"), fontsize=12.5, fontweight="bold", color=NAVY, y=0.96)
    sub = fig.text(0.5, 0.90, "", ha="center", va="center", fontsize=9.2, color=SLATE)
    banner = fig.text(0.5, 0.03, "", ha="center", va="center", fontsize=8.8, fontweight="bold", color=NAVY,
                      bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF3C7", edgecolor=AMBER, lw=1.0), visible=False)

    def update(t_norm: float, annotation: str | None = None) -> None:
        st = compute_smith_stub_state(concept, t_norm)
        if t_norm < 0.55:
            frac = t_norm / 0.55
            ang = st["ang_y"] - frac * st["cw_delta"]
            cx = st["gamma_mag"] * math.cos(ang)
            cy = st["gamma_mag"] * math.sin(ang)
        else:
            frac = (t_norm - 0.55) / 0.45
            cx = st["gamma_g1"].real * (1.0 - frac)
            cy = st["gamma_g1"].imag * (1.0 - frac)
        cursor.set_data([cx], [cy])
        sub.set_text(_active_beat_text(concept, t_norm))
        if annotation:
            banner.set_text(annotation)
            banner.set_visible(True)
        else:
            banner.set_visible(False)

    return update


def _build_phased_array_plotter(
    concept: dict[str, Any], fig: plt.Figure
) -> Callable[[float, str | None], None]:
    """Create reusable Matplotlib artists for phased_array_steering."""
    gs = fig.add_gridspec(1, 2, width_ratios=[1.45, 1.0], wspace=0.22, left=0.07, right=0.97, top=0.82, bottom=0.14)
    ax = fig.add_subplot(gs[0, 0])
    ax_pol = fig.add_subplot(gs[0, 1], projection="polar")

    st0 = compute_phased_array_state(concept, 0.0)
    im = ax.imshow(
        st0["field"],
        extent=[st0["gx"][0], st0["gx"][-1], st0["gy"][0], st0["gy"][-1]],
        origin="lower",
        aspect="auto",
        cmap="coolwarm",
        vmin=-1.4,
        vmax=1.4,
    )
    ax.scatter(st0["x_elems"], np.full_like(st0["x_elems"], 0.22), color=NAVY, s=36, zorder=5, label="ULA Elements")
    th0 = math.radians(st0["steer_deg"])
    ax.plot([0.0, 5.2 * math.sin(th0)], [0.22, 0.22 + 5.2 * math.cos(th0)], "--", color="#111827", lw=1.6, label=f"Steer $\\theta_0={st0['steer_deg']:.0f}^\\circ$")
    ax.set_xlabel("Lateral $x / \\lambda$", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.set_ylabel("Forward Range $y / \\lambda$", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.set_title("2D Radiating Wavefront Interference", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)
    ax.legend(loc="upper right", fontsize=8.0)

    ax_pol.set_theta_zero_location("N")
    ax_pol.set_theta_direction(-1)
    ax_pol.set_thetamin(-90)
    ax_pol.set_thetamax(90)
    ax_pol.plot(st0["theta"], st0["af"], color=CRIMSON, linewidth=2.2)
    ax_pol.fill(st0["theta"], st0["af"], color=CRIMSON, alpha=0.14)
    ax_pol.set_ylim(0, 1.05)
    gl_txt = "GRATING LOBE ACTIVE!" if st0["grating_lobe"] else "No Grating Lobe"
    ax_pol.set_title(f"Array Factor $|AF(\\theta)|$\n$D\\approx{st0['directivity_dbi']:.1f}$ dBi ({gl_txt})", fontsize=9.5, fontweight="bold", color=NAVY, pad=10)

    fig.suptitle(concept.get("topic_title", "Phased Array Beam Steering"), fontsize=12.5, fontweight="bold", color=NAVY, y=0.96)
    sub = fig.text(0.5, 0.90, "", ha="center", va="center", fontsize=9.2, color=SLATE)
    banner = fig.text(0.5, 0.03, "", ha="center", va="center", fontsize=8.8, fontweight="bold", color=NAVY,
                      bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF3C7", edgecolor=AMBER, lw=1.0), visible=False)

    def update(t_norm: float, annotation: str | None = None) -> None:
        st = compute_phased_array_state(concept, t_norm)
        im.set_data(st["field"])
        sub.set_text(_active_beat_text(concept, t_norm))
        if annotation:
            banner.set_text(annotation)
            banner.set_visible(True)
        else:
            banner.set_visible(False)

    return update


def _build_mimo_dgs_plotter(
    concept: dict[str, Any], fig: plt.Figure
) -> Callable[[float, str | None], None]:
    """Create reusable Matplotlib artists for mimo_dgs_isolation."""
    gs = fig.add_gridspec(1, 2, width_ratios=[1.6, 1.0], wspace=0.22, left=0.07, right=0.97, top=0.82, bottom=0.14)
    ax = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])

    st0 = compute_mimo_dgs_state(concept, 0.0)
    im = ax.imshow(
        st0["field"],
        extent=[st0["x"][0], st0["x"][-1], st0["y"][0], st0["y"][-1]],
        origin="lower",
        aspect="auto",
        cmap="RdBu_r",
        vmin=-1.0,
        vmax=1.0,
    )
    ax.add_patch(Rectangle((-0.72, -0.24), 0.40, 0.48, fill=False, edgecolor=NAVY, lw=2.0))
    ax.text(-0.52, 0.30, "Port 1 (Tx)", ha="center", fontsize=8.5, fontweight="bold", color=NAVY)
    ax.add_patch(Rectangle((0.32, -0.24), 0.40, 0.48, fill=False, edgecolor=TEAL, lw=2.0))
    ax.text(0.52, 0.30, "Port 2 (Rx)", ha="center", fontsize=8.5, fontweight="bold", color=TEAL)
    ax.add_patch(Rectangle((-0.05, -0.35), 0.10, 0.70, facecolor="#1E293B", alpha=0.85, edgecolor="#F59E0B", lw=1.4))
    ax.text(0.0, 0.41, "DGS Stopband Slot", ha="center", fontsize=8.2, fontweight="bold", color=AMBER)
    ax.set_xlabel("Substrate $x$-axis (normalized)", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.set_ylabel("Substrate $y$-axis", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.set_title("Surface-Wave Coupling Attenuation Across DGS", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)

    ax_b.set_facecolor(BG_AX)
    ax_b.grid(True, axis="y", color=GRID_COLOR, linestyle="--", linewidth=0.8)
    bars = ax_b.bar(["No DGS\n$|S_{21}|$", "With DGS\n$|S_{21}|$", "Return Loss\n$|S_{11}|$"],
                    [abs(st0["base_s21_db"]), abs(st0["s21_db"]), abs(st0["s11_db"])],
                    color=[AMBER, TEAL, BLUE], width=0.52)
    ax_b.set_ylabel("Attenuation / Isolation (dB)", fontsize=9.5, fontweight="bold", color=SLATE)
    ax_b.set_ylim(0, max(45.0, abs(st0["s21_db"]) + 8.0))
    ax_b.set_title("Isolation & MIMO Telemetry", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)
    for b in bars:
        h = b.get_height()
        ax_b.text(b.get_x() + b.get_width() / 2, h + 0.8, f"-{h:.1f} dB", ha="center", fontsize=8.2, fontweight="bold", color=NAVY)
    ax_b.text(0.5, 0.86, f"ECC = {st0['ecc']:.4f}  |  $f = {st0['freq_ghz']:.2f}$ GHz",
              transform=ax_b.transAxes, ha="center", fontsize=8.5, fontweight="bold", color=NAVY,
              bbox=dict(boxstyle="round,pad=0.3", facecolor="#F1F5F9", edgecolor=SLATE, lw=0.8))

    fig.suptitle(concept.get("topic_title", "5G MIMO DGS Isolation"), fontsize=12.5, fontweight="bold", color=NAVY, y=0.96)
    sub = fig.text(0.5, 0.90, "", ha="center", va="center", fontsize=9.2, color=SLATE)
    banner = fig.text(0.5, 0.03, "", ha="center", va="center", fontsize=8.8, fontweight="bold", color=NAVY,
                      bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF3C7", edgecolor=AMBER, lw=1.0), visible=False)

    def update(t_norm: float, annotation: str | None = None) -> None:
        st = compute_mimo_dgs_state(concept, t_norm)
        im.set_data(st["field"])
        sub.set_text(_active_beat_text(concept, t_norm))
        if annotation:
            banner.set_text(annotation)
            banner.set_visible(True)
        else:
            banner.set_visible(False)

    return update


def _build_gpr_plotter(
    concept: dict[str, Any], fig: plt.Figure
) -> Callable[[float, str | None], None]:
    """Create reusable Matplotlib artists for gpr_monocycle_pulse."""
    gs = fig.add_gridspec(1, 2, width_ratios=[1.15, 1.25], wspace=0.25, left=0.07, right=0.97, top=0.82, bottom=0.14)
    ax = fig.add_subplot(gs[0, 0])
    ax_a = fig.add_subplot(gs[0, 1])

    st0 = compute_gpr_monocycle_state(concept, 0.0)
    ax.set_facecolor("#F5EFE6")
    ax.grid(True, color="#E7DCC8", linestyle="--", linewidth=0.8)
    ax.axhline(st0["target_depth_m"], color=CRIMSON, linewidth=2.2, linestyle="--", label=f"Buried Target ($d={st0['target_depth_m']:.2f}$ m)")
    line_pulse, = ax.plot(st0["wave_1d"], st0["depth_axis"], color=BLUE, linewidth=2.4, label="Monocycle $E(z,t)$")
    ax.invert_yaxis()
    ax.set_xlim(-1.2, 1.2)
    ax.set_ylim(st0["depth_axis"][-1], 0.0)
    ax.set_xlabel("Normalized Pulse Amplitude", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.set_ylabel("Subsurface Depth $z$ (m)", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.set_title(f"Soil Propagation ($\\varepsilon_r={st0['soil_eps_r']:.1f}$)", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)
    ax.legend(loc="lower right", fontsize=8.0)

    ax_a.set_facecolor(BG_AX)
    ax_a.grid(True, color=GRID_COLOR, linestyle="--", linewidth=0.8)
    ax_a.plot(st0["t_ns"], st0["a_scan"], color=NAVY, linewidth=2.0, label="Rx A-Scan Trace")
    cursor_line = ax_a.axvline(st0["t_cursor_ns"], color=AMBER, linewidth=1.8, linestyle="-.")
    ax_a.set_xlim(st0["t_ns"][0], st0["t_ns"][-1])
    ax_a.set_ylim(-1.25, 1.25)
    ax_a.set_xlabel("Two-Way Time $t$ (ns)", fontsize=9.5, fontweight="bold", color=SLATE)
    ax_a.set_ylabel("Normalized Echo", fontsize=9.5, fontweight="bold", color=SLATE)
    ax_a.set_title(f"A-Scan Echo ($t_{{2way}}={st0['t_2way_ns']:.1f}$ ns)", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)
    ax_a.text(0.5, 0.14, f"$v_{{soil}} = {st0['v_soil_m_ns']:.3f}$ m/ns | $f_c = {st0['center_freq_ghz']:.2f}$ GHz",
              transform=ax_a.transAxes, ha="center", fontsize=8.4, color=NAVY,
              bbox=dict(boxstyle="round,pad=0.3", facecolor="#F1F5F9", edgecolor=SLATE, lw=0.8))

    fig.suptitle(concept.get("topic_title", "GPR Monocycle Pulse"), fontsize=12.5, fontweight="bold", color=NAVY, y=0.96)
    sub = fig.text(0.5, 0.90, "", ha="center", va="center", fontsize=9.2, color=SLATE)
    banner = fig.text(0.5, 0.03, "", ha="center", va="center", fontsize=8.8, fontweight="bold", color=NAVY,
                      bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF3C7", edgecolor=AMBER, lw=1.0), visible=False)

    def update(t_norm: float, annotation: str | None = None) -> None:
        st = compute_gpr_monocycle_state(concept, t_norm)
        line_pulse.set_xdata(st["wave_1d"])
        cursor_line.set_xdata([st["t_cursor_ns"], st["t_cursor_ns"]])
        sub.set_text(_active_beat_text(concept, t_norm))
        if annotation:
            banner.set_text(annotation)
            banner.set_visible(True)
        else:
            banner.set_visible(False)

    return update


def _build_generic_plotter(
    concept: dict[str, Any], fig: plt.Figure
) -> Callable[[float, str | None], None]:
    """Create reusable Matplotlib artists for generic_rf_wave."""
    gs = fig.add_gridspec(1, 2, width_ratios=[1.65, 1.0], wspace=0.22, left=0.07, right=0.97, top=0.82, bottom=0.14)
    ax = fig.add_subplot(gs[0, 0])
    ax_p = fig.add_subplot(gs[0, 1])

    st0 = compute_generic_rf_state(concept, 0.0)
    ax.set_facecolor(BG_AX)
    ax.grid(True, color=GRID_COLOR, linestyle="--", linewidth=0.8)
    ax.plot(st0["z"], st0["env"], ":", color=MUTED, linewidth=1.2, label="Attenuation Envelope")
    ax.plot(st0["z"], -st0["env"], ":", color=MUTED, linewidth=1.2)
    line_e, = ax.plot(st0["z"], st0["e_wave"], color=BLUE, linewidth=2.4, label="$E(z,t)$ Field")
    line_h, = ax.plot(st0["z"], st0["h_wave"], color=TEAL, linewidth=1.9, linestyle="--", label="$H(z,t)$ Field")
    ax.set_xlim(0.0, 2.5)
    ax.set_ylim(-1.25, 1.25)
    ax.set_xlabel("Normalized Propagation $z / \\lambda$", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.set_ylabel("Normalized Amplitude", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.set_title("Coupled RF Wave Propagation", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)
    ax.legend(loc="upper right", fontsize=8.2)

    ax_p.set_facecolor(BG_AX)
    ax_p.set_aspect("equal", adjustable="box")
    ax_p.set_xlim(-1.2, 1.2)
    ax_p.set_ylim(-1.55, 1.2)
    ax_p.axis("off")
    ax_p.add_patch(Circle((0, 0), 1.0, fill=False, edgecolor=NAVY, lw=1.5))
    ax_p.plot([-1.05, 1.05], [0, 0], color=GRID_COLOR, lw=0.9)
    ax_p.plot([0, 0], [-1.05, 1.05], color=GRID_COLOR, lw=0.9)
    phasor, = ax_p.plot([0.0, 1.0], [0.0, 0.0], color=CRIMSON, lw=2.4, marker="o", markevery=[1], markersize=6)
    ax_p.set_title("Time-Harmonic Phasor & Metrics", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)
    tel = (
        f"$f = {st0['freq_ghz']:.2f}$ GHz | $\\lambda = {st0['lam_mm']:.1f}$ mm\n"
        f"$\\eta = {st0['eta_ohm']:.1f}\\,\\Omega$ | $v_p = {st0['vp_over_c']:.2f}c$"
    )
    ax_p.text(0.0, -1.32, tel, ha="center", va="center", fontsize=8.5, color=NAVY,
              bbox=dict(boxstyle="round,pad=0.35", facecolor="#F1F5F9", edgecolor=SLATE, lw=0.9))

    fig.suptitle(concept.get("topic_title", "RF Wave Propagation"), fontsize=12.5, fontweight="bold", color=NAVY, y=0.96)
    sub = fig.text(0.5, 0.90, "", ha="center", va="center", fontsize=9.2, color=SLATE)
    banner = fig.text(0.5, 0.03, "", ha="center", va="center", fontsize=8.8, fontweight="bold", color=NAVY,
                      bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF3C7", edgecolor=AMBER, lw=1.0), visible=False)

    def update(t_norm: float, annotation: str | None = None) -> None:
        st = compute_generic_rf_state(concept, t_norm)
        line_e.set_ydata(st["e_wave"])
        line_h.set_ydata(st["h_wave"])
        ang = 2.0 * math.pi * t_norm
        phasor.set_data([0.0, math.cos(ang)], [0.0, math.sin(ang)])
        sub.set_text(_active_beat_text(concept, t_norm))
        if annotation:
            banner.set_text(annotation)
            banner.set_visible(True)
        else:
            banner.set_visible(False)

    return update


_PLOTTERS = {
    "standing_wave_tline": _build_standing_wave_plotter,
    "waveguide_te10": _build_waveguide_plotter,
    "smith_stub_matching": _build_smith_stub_plotter,
    "phased_array_steering": _build_phased_array_plotter,
    "mimo_dgs_isolation": _build_mimo_dgs_plotter,
    "gpr_monocycle_pulse": _build_gpr_plotter,
    "generic_rf_wave": _build_generic_plotter,
}


def render_animation_and_keyframes(
    concept: dict[str, Any],
    output_dir: Path,
    generate_mp4: bool = True,
) -> dict[str, Any]:
    """Render motion_clip.gif, optional motion_clip.mp4, and 3 high-DPI PNG keyframes."""
    output_dir.mkdir(parents=True, exist_ok=True)
    keyframes_dir = output_dir / "keyframes"
    keyframes_dir.mkdir(parents=True, exist_ok=True)

    storyboard = concept["motion_storyboard"]
    engine_type = storyboard["engine_type"]
    fps = max(40, min(60, int(storyboard.get("fps", 50))))
    total_frames = max(48, min(120, int(storyboard.get("total_frames", 80))))

    builder = _PLOTTERS.get(engine_type, _build_generic_plotter)

    # 1. Render animated frames for GIF & MP4 (even dimensions: 960 x 520 at 100 DPI)
    fig = plt.figure(figsize=(9.6, 5.2), dpi=100, facecolor=BG_FIG)
    update_fn = builder(concept, fig)

    frames_rgb: list[Image.Image] = []
    frames_p: list[Image.Image] = []
    for idx in range(total_frames):
        t_norm = idx / float(total_frames)
        update_fn(t_norm, None)
        rgb_img = _canvas_to_rgb_image(fig)
        frames_rgb.append(rgb_img)
        frames_p.append(rgb_img.quantize(colors=128, method=Image.Quantize.FASTOCTREE))
    plt.close(fig)

    gif_path = output_dir / "motion_clip.gif"
    duration_ms = int(round(1000.0 / fps))
    frames_p[0].save(
        gif_path,
        save_all=True,
        append_images=frames_p[1:],
        duration=duration_ms,
        loop=0,
        optimize=False,
    )

    # 2. Optional MP4 via ffmpeg rawvideo stdin pipe (no temp PNG files left behind)
    mp4_path: Path | None = None
    ffmpeg_bin = shutil.which("ffmpeg")
    if generate_mp4 and ffmpeg_bin:
        candidate_mp4 = output_dir / "motion_clip.mp4"
        w, h = frames_rgb[0].size
        cmd = [
            ffmpeg_bin,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{w}x{h}",
            "-r", str(fps),
            "-i", "-",
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(candidate_mp4),
        ]
        proc = subprocess.run(
            cmd,
            input=b"".join(img.tobytes() for img in frames_rgb),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if proc.returncode == 0 and candidate_mp4.exists() and candidate_mp4.stat().st_size > 0:
            mp4_path = candidate_mp4

    # 3. Render 3 high-DPI (220 DPI) publication PNG keyframes (>= 1200 px wide)
    kf_fig = plt.figure(figsize=(10.5, 5.6), dpi=220, facecolor=BG_FIG)
    kf_update = builder(concept, kf_fig)
    kf_specs = storyboard["keyframe_timestamps"]
    keyframe_paths: dict[str, Path] = {}
    for kf_key in ("frame_start", "frame_mid", "frame_peak"):
        spec = kf_specs[kf_key]
        t_kf = float(spec["t_norm"])
        annot = f"{kf_key.replace('_', ' ').upper()} (t={t_kf:.2f}): {spec['annotation']}"
        kf_update(t_kf, annot)
        out_png = keyframes_dir / spec["filename"]
        kf_fig.savefig(out_png, dpi=220, facecolor=BG_FIG)
        keyframe_paths[kf_key] = out_png
    plt.close(kf_fig)

    return {
        "gif_path": gif_path,
        "mp4_path": mp4_path,
        "keyframes": keyframe_paths,
        "frame_count": len(frames_rgb),
        "fps": fps,
    }


def render_keyframes_only(
    concept: dict[str, Any],
    output_dir: Path,
) -> dict[str, Path]:
    """Render only the 3 high-DPI PNG keyframes (used for fast multi-engine checks)."""
    keyframes_dir = output_dir / "keyframes"
    keyframes_dir.mkdir(parents=True, exist_ok=True)
    storyboard = concept["motion_storyboard"]
    builder = _PLOTTERS.get(storyboard["engine_type"], _build_generic_plotter)
    kf_fig = plt.figure(figsize=(10.5, 5.6), dpi=220, facecolor=BG_FIG)
    kf_update = builder(concept, kf_fig)
    kf_specs = storyboard["keyframe_timestamps"]
    keyframe_paths: dict[str, Path] = {}
    for kf_key in ("frame_start", "frame_mid", "frame_peak"):
        spec = kf_specs[kf_key]
        t_kf = float(spec["t_norm"])
        annot = f"{kf_key.replace('_', ' ').upper()} (t={t_kf:.2f}): {spec['annotation']}"
        kf_update(t_kf, annot)
        out_png = keyframes_dir / spec["filename"]
        kf_fig.savefig(out_png, dpi=220, facecolor=BG_FIG)
        keyframe_paths[kf_key] = out_png
    plt.close(kf_fig)
    return keyframe_paths
