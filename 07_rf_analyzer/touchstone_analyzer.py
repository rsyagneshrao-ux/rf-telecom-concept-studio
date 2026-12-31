"""Unified Touchstone Analyzer facade & standalone Python post-processing script exporter.

Re-exports Touchstone parsing, KPI/L-match solving, sample loading, and PDF report building,
and provides ``generate_postprocessing_script(analysis, raw_text=None)`` to emit an
``ast.parse()``-validated, Obsidian & Gold themed Matplotlib/scikit-rf Python script.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

from .lmatch_solver import E24_SERIES, analyze_touchstone, format_matched_s11_display, snap_to_e24
from .report_pdf import build_touchstone_pdf_report
from .touchstone_parser import list_samples, load_sample_touchstone, parse_touchstone

__all__ = [
    "E24_SERIES",
    "snap_to_e24",
    "format_matched_s11_display",
    "parse_touchstone",
    "analyze_touchstone",
    "list_samples",
    "load_sample_touchstone",
    "build_touchstone_pdf_report",
    "generate_postprocessing_script",
]


def _sanitize_stem(filename: str) -> str:
    stem = Path(filename or "touchstone.s1p").stem
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", stem).strip("_")
    return cleaned or "touchstone"


def generate_postprocessing_script(
    analysis: dict[str, Any],
    raw_text: str | None = None,
) -> tuple[str, str]:
    """Generate a standalone, AST-validated Python post-processing & plotting script.

    Parameters
    ----------
    analysis:
        Output dictionary from ``analyze_touchstone(...)``.
    raw_text:
        Optional original Touchstone file text (accepted for API symmetry; embedded
        measured sweeps from ``analysis`` provide zero-dependency fallback).

    Returns
    -------
    tuple[str, str]
        ``(script_filename, python_source)`` where ``python_source`` passes ``ast.parse()``.
    """
    _ = raw_text  # Embedded sweeps guarantee immediate execution without scikit-rf
    filename = str(analysis.get("filename") or "measurement.s1p")
    n_ports = int(analysis.get("n_ports") or 1)
    z0_ohm = float(analysis.get("z0_ohm") or 50.0)
    kpis = dict(analysis.get("kpis") or {})
    l_match = dict(analysis.get("l_match") or {})
    sweeps = dict(analysis.get("sweeps") or {})

    stem = _sanitize_stem(filename)
    script_filename = f"{stem}_postprocess.py"

    embedded_payload = {
        "filename": filename,
        "n_ports": n_ports,
        "z0_ohm": z0_ohm,
        "freqs_ghz": list(sweeps.get("freqs_ghz") or []),
        "s11_db": list(sweeps.get("s11_db") or []),
        "matched_s11_db": list(l_match.get("matched_s11_db_sweep") or []),
        "vswr": list(sweeps.get("vswr") or []),
        "s21_db": sweeps.get("s21_db"),
        "s31_db": sweeps.get("s31_db"),
        "s41_db": sweeps.get("s41_db"),
        "ecc_12": sweeps.get("ecc_12"),
        "dg_12_db": sweeps.get("dg_12_db"),
        "ecc_13": sweeps.get("ecc_13"),
        "ecc_14": sweeps.get("ecc_14"),
        "kpis": {
            "f0_ghz": kpis.get("f0_ghz", 0.0),
            "min_s11_db": kpis.get("min_s11_db", 0.0),
            "vswr_at_f0": kpis.get("vswr_at_f0", 1.0),
            "bw_10db_mhz": kpis.get("bw_10db_mhz", 0.0),
            "bw_10db_pct": kpis.get("bw_10db_pct", 0.0),
            "z_in_real_ohm": kpis.get("z_in_real_ohm", z0_ohm),
            "z_in_imag_ohm": kpis.get("z_in_imag_ohm", 0.0),
            "isolation_at_f0_db": kpis.get("isolation_at_f0_db"),
            "isolation_31_at_f0_db": kpis.get("isolation_31_at_f0_db"),
            "isolation_41_at_f0_db": kpis.get("isolation_41_at_f0_db"),
            "worst_isolation_at_f0_db": kpis.get("worst_isolation_at_f0_db"),
            "ecc_at_f0": kpis.get("ecc_at_f0"),
            "dg_at_f0_db": kpis.get("dg_at_f0_db"),
            "max_ecc_at_f0": kpis.get("max_ecc_at_f0"),
            "min_dg_at_f0_db": kpis.get("min_dg_at_f0_db"),
            "mimo_pairs": list(kpis.get("mimo_pairs") or []),
        },
        "l_match": {
            "topology": l_match.get("topology", "Direct 50 Ohm Feed"),
            "l_nh": l_match.get("l_nh", 0.0),
            "c_pf": l_match.get("c_pf", 0.0),
            "q_factor": l_match.get("q_factor", 0.0),
            "series_component": l_match.get("series_component", {"type": "L", "value": 0.0, "unit": "nH"}),
            "shunt_component": l_match.get("shunt_component", {"type": "C", "value": 0.0, "unit": "pF"}),
            "matched_s11_db_at_f0": l_match.get("matched_s11_db_at_f0", 0.0),
            "matched_s11_display": l_match.get("matched_s11_display", ""),
            "matched_vswr_at_f0": l_match.get("matched_vswr_at_f0", 1.0),
            "e24_l_nh": l_match.get("e24_l_nh", 0.0),
            "e24_c_pf": l_match.get("e24_c_pf", 0.0),
            "e24_matched_s11_db_at_f0": l_match.get("e24_matched_s11_db_at_f0", 0.0),
            "e24_matched_s11_display": l_match.get("e24_matched_s11_display", ""),
            "e24_matched_vswr_at_f0": l_match.get("e24_matched_vswr_at_f0", 1.0),
        },
    }

    embedded_json = json.dumps(embedded_payload, indent=2).replace('"""', '\\"\\"\\"')
    filename_repr = repr(filename)

    python_source = f'''#!/usr/bin/env python3
"""RF Touchstone Post-Processing & Obsidian-Gold Plotter for {filename}.

Generated by RF & Telecom Studio Touchstone Analyzer.
- Attempts to load {filename_repr} via scikit-rf (`skrf.Network`) when installed and present.
- Automatically falls back to the embedded measured sweep snapshot so this script
  executes immediately with only Matplotlib + NumPy (no scikit-rf required).

Palette (Obsidian & Gold):
- Canvas: #09090B | Panel: #111216 | Grid: #262830
- S11 Raw: #F5C518 | S21: #22D3EE | S31 / Matched S11: #34D399 | S41: #A78BFA
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np

TOUCHSTONE_FILENAME = {filename_repr}

# Obsidian & Gold RF Chart Palette
PALETTE = {{
    "canvas": "#09090B",
    "panel": "#111216",
    "border": "#262830",
    "text": "#F4F4F6",
    "muted": "#9CA3AF",
    "s11": "#F5C518",
    "s21": "#22D3EE",
    "s31": "#34D399",
    "s41": "#A78BFA",
    "matched": "#34D399",
    "spec": "#F87171",
}}

EMBEDDED_DATA: dict[str, Any] = json.loads(r"""{embedded_json}""")


def _compute_ecc_nport_np(s_mat: np.ndarray, i: int, j: int) -> np.ndarray:
    """Vectorized N-port S-parameter ECC between ports i and j across frequency."""
    num = np.abs(np.sum(np.conj(s_mat[:, :, i]) * s_mat[:, :, j], axis=1)) ** 2
    d_i = 1.0 - np.sum(np.abs(s_mat[:, :, i]) ** 2, axis=1)
    d_j = 1.0 - np.sum(np.abs(s_mat[:, :, j]) ** 2, axis=1)
    denom = d_i * d_j
    valid = (d_i > 1e-12) & (d_j > 1e-12) & (denom > 1e-12)
    out = np.where(valid, num / np.where(valid, denom, 1.0), 1.0)
    return np.clip(out, 0.0, 1.0)


def _compute_dg_db_np(ecc: np.ndarray) -> np.ndarray:
    """Diversity Gain (dB) from ECC array."""
    return 10.0 * np.sqrt(np.maximum(0.0, 1.0 - ecc ** 2))


def load_measurement(file_path: Path | None = None) -> tuple[dict[str, Any], str]:
    """Load sweeps via scikit-rf if available and file exists, else use embedded sweeps."""
    target = file_path or Path(TOUCHSTONE_FILENAME)
    data = dict(EMBEDDED_DATA)

    if target.is_file():
        try:
            import skrf as rf  # type: ignore

            ntw = rf.Network(str(target))
            freqs_ghz = ntw.f / 1e9
            s = ntw.s
            n_ports = int(ntw.nports)
            s11_mag = np.abs(s[:, 0, 0])
            s11_db = 20.0 * np.log10(np.maximum(s11_mag, 1e-9))
            vswr = np.where(s11_mag < 1.0 - 1e-6, (1.0 + s11_mag) / (1.0 - s11_mag), 99.99)

            data["filename"] = target.name
            data["n_ports"] = n_ports
            data["freqs_ghz"] = freqs_ghz.tolist()
            data["s11_db"] = s11_db.tolist()
            data["vswr"] = vswr.tolist()

            if n_ports >= 2:
                data["s21_db"] = (20.0 * np.log10(np.maximum(np.abs(s[:, 1, 0]), 1e-9))).tolist()
                ecc12 = _compute_ecc_nport_np(s, 0, 1)
                data["ecc_12"] = ecc12.tolist()
                data["dg_12_db"] = _compute_dg_db_np(ecc12).tolist()
            if n_ports >= 4:
                data["s31_db"] = (20.0 * np.log10(np.maximum(np.abs(s[:, 2, 0]), 1e-9))).tolist()
                data["s41_db"] = (20.0 * np.log10(np.maximum(np.abs(s[:, 3, 0]), 1e-9))).tolist()
                data["ecc_13"] = _compute_ecc_nport_np(s, 0, 2).tolist()
                data["ecc_14"] = _compute_ecc_nport_np(s, 0, 3).tolist()
            return data, f"scikit-rf ({{target}})"
        except Exception:
            pass

    return data, "embedded snapshot (scikit-rf fallback)"


def print_rf_summary(data: dict[str, Any], source_label: str) -> None:
    """Print KPIs, L-section matching synthesis, and MIMO metrics to stdout."""
    kpis = data["kpis"]
    lm = data["l_match"]
    n_ports = int(data["n_ports"])
    z_re = float(kpis["z_in_real_ohm"])
    z_im = float(kpis["z_in_imag_ohm"])
    sign_j = "+" if z_im >= 0.0 else "-"

    print("=" * 74)
    print(f"RF TOUCHSTONE POST-PROCESSING SUMMARY — {{data['filename']}} ({{n_ports}}-Port)")
    print(f"Data Source           : {{source_label}}")
    print("-" * 74)
    print(f"Resonant Freq (f0)    : {{kpis['f0_ghz']:.4f}} GHz")
    print(f"Min Raw |S11|         : {{kpis['min_s11_db']:.2f}} dB  (VSWR {{kpis['vswr_at_f0']:.2f}}:1)")
    print(f"-10 dB Bandwidth      : {{kpis['bw_10db_mhz']:.2f}} MHz ({{kpis['bw_10db_pct']:.2f}}%)")
    print(f"Input Impedance Z_in  : {{z_re:.2f}} {{sign_j}} j{{abs(z_im):.2f}} Ohm  (Z0 = {{data['z0_ohm']:.0f}} Ohm)")
    print("-" * 74)
    print(f"L-Match Topology      : {{lm['topology']}}")
    print(f"L-Match Components    : L = {{lm['l_nh']:.3f}} nH, C = {{lm['c_pf']:.3f}} pF  (Q = {{lm['q_factor']:.2f}})")
    print(f"Matched |S11|(f0)     : {{lm.get('matched_s11_display') or format(lm['matched_s11_db_at_f0'], '.2f') + ' dB'}}  (ideal, VSWR {{lm['matched_vswr_at_f0']:.2f}}:1)")
    if float(lm.get("e24_l_nh", 0.0)) > 0.0 and float(lm.get("e24_c_pf", 0.0)) > 0.0:
        print(f"Nearest E24 SMD       : L = {{lm['e24_l_nh']:g}} nH, C = {{lm['e24_c_pf']:g}} pF -> {{lm['e24_matched_s11_db_at_f0']:.2f}} dB  (VSWR {{lm['e24_matched_vswr_at_f0']:.2f}}:1)")

    if n_ports >= 2 and kpis.get("isolation_at_f0_db") is not None:
        print("-" * 74)
        print(f"Isolation |S21|(f0)   : {{kpis['isolation_at_f0_db']:.2f}} dB")
        if n_ports == 4 and kpis.get("isolation_31_at_f0_db") is not None:
            print(f"Isolation |S31|(f0)   : {{kpis['isolation_31_at_f0_db']:.2f}} dB")
            print(f"Isolation |S41|(f0)   : {{kpis['isolation_41_at_f0_db']:.2f}} dB")
            print(f"Worst Isolation (f0)  : {{kpis['worst_isolation_at_f0_db']:.2f}} dB")
            print(f"Max MIMO ECC (f0)     : {{kpis['max_ecc_at_f0']:.5f}}")
            print(f"Min Diversity Gain    : {{kpis['min_dg_at_f0_db']:.4f}} dB")
        else:
            print(f"MIMO ECC (f0)         : {{kpis['ecc_at_f0']:.5f}}")
            print(f"Diversity Gain (f0)   : {{kpis['dg_at_f0_db']:.4f}} dB")
    print("=" * 74)


def _style_axis(ax: Any) -> None:
    ax.set_facecolor(PALETTE["panel"])
    ax.tick_params(colors=PALETTE["muted"], labelsize=9)
    ax.xaxis.label.set_color(PALETTE["text"])
    ax.yaxis.label.set_color(PALETTE["text"])
    ax.title.set_color(PALETTE["text"])
    for spine in ax.spines.values():
        spine.set_color(PALETTE["border"])
    ax.grid(True, color=PALETTE["border"], linestyle=":", linewidth=0.8, alpha=0.85)


def plot_rf_dashboard(data: dict[str, Any], save_path: Path | None = None, show: bool = True) -> None:
    """Render Obsidian & Gold RF S-parameter, VSWR, and MIMO ECC/DG charts."""
    freqs = np.array(data["freqs_ghz"], dtype=float)
    s11_db = np.array(data["s11_db"], dtype=float)
    vswr = np.clip(np.array(data["vswr"], dtype=float), 1.0, 10.0)
    matched_s11 = data.get("matched_s11_db") or []
    n_ports = int(data["n_ports"])
    f0_ghz = float(data["kpis"]["f0_ghz"])
    lm = data["l_match"]

    is_multiport = n_ports >= 2 and data.get("s21_db") is not None

    if is_multiport:
        fig, axes = plt.subplots(2, 2, figsize=(13.0, 8.2), dpi=150)
        ax_s11, ax_iso = axes[0, 0], axes[0, 1]
        ax_vswr, ax_mimo = axes[1, 0], axes[1, 1]
    else:
        fig, (ax_s11, ax_vswr) = plt.subplots(2, 1, figsize=(9.5, 7.2), dpi=150, sharex=True)
        ax_iso = None
        ax_mimo = None

    fig.patch.set_facecolor(PALETTE["canvas"])
    fig.suptitle(
        f"{{data['filename']}} ({{n_ports}}-Port) | f0={{f0_ghz:.3f}} GHz | "
        f"L={{lm['l_nh']:.2f}} nH, C={{lm['c_pf']:.2f}} pF",
        color=PALETTE["s11"],
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )

    # Panel 1: Return Loss |S11| Raw vs L-Matched
    pt_marker = "o" if len(freqs) == 1 else None
    _style_axis(ax_s11)
    ax_s11.plot(freqs, s11_db, color=PALETTE["s11"], linewidth=2.1, marker=pt_marker, markersize=5, label="Raw |S11| (dB)")
    if len(matched_s11) == len(freqs):
        ax_s11.plot(
            freqs,
            np.array(matched_s11, dtype=float),
            color=PALETTE["matched"],
            linewidth=2.0,
            linestyle="--",
            marker=pt_marker,
            markersize=4,
            label="L-Matched |S11| (dB)",
        )
    ax_s11.axhline(-10.0, color=PALETTE["spec"], linewidth=1.0, linestyle=":", label="-10 dB Spec")
    ax_s11.axvline(f0_ghz, color=PALETTE["muted"], linewidth=0.9, linestyle="-.")
    ax_s11.set_title("Return Loss |S11| (Raw vs L-Matched)", fontsize=10.5, fontweight="bold")
    ax_s11.set_ylabel("|S11| (dB)")
    ax_s11.set_xlabel("Frequency (GHz)")
    leg1 = ax_s11.legend(facecolor=PALETTE["canvas"], edgecolor=PALETTE["border"], fontsize=8.5)
    for txt in leg1.get_texts():
        txt.set_color(PALETTE["text"])

    # Panel 2: VSWR
    _style_axis(ax_vswr)
    ax_vswr.plot(freqs, vswr, color=PALETTE["s11"], linewidth=2.0, marker=pt_marker, markersize=5, label="Raw VSWR (:1)")
    ax_vswr.axhline(2.0, color=PALETTE["spec"], linewidth=1.0, linestyle=":", label="VSWR 2.0:1 Spec")
    ax_vswr.axvline(f0_ghz, color=PALETTE["muted"], linewidth=0.9, linestyle="-.")
    ax_vswr.set_title("Voltage Standing Wave Ratio (VSWR)", fontsize=10.5, fontweight="bold")
    ax_vswr.set_ylabel("VSWR (:1)")
    ax_vswr.set_xlabel("Frequency (GHz)")
    ax_vswr.set_ylim(1.0, min(max(float(np.max(vswr)) + 0.5, 4.0), 10.5))
    leg2 = ax_vswr.legend(facecolor=PALETTE["canvas"], edgecolor=PALETTE["border"], fontsize=8.5)
    for txt in leg2.get_texts():
        txt.set_color(PALETTE["text"])

    # Panel 3 & 4 (Multi-Port): Mutual Coupling & MIMO ECC/DG
    if is_multiport and ax_iso is not None and ax_mimo is not None:
        _style_axis(ax_iso)
        ax_iso.plot(freqs, np.array(data["s21_db"], dtype=float), color=PALETTE["s21"], linewidth=2.0, marker=pt_marker, markersize=5, label="|S21| (dB)")
        if data.get("s31_db") is not None:
            ax_iso.plot(freqs, np.array(data["s31_db"], dtype=float), color=PALETTE["s31"], linewidth=2.0, marker=pt_marker, markersize=4, label="|S31| (dB)")
        if data.get("s41_db") is not None:
            ax_iso.plot(freqs, np.array(data["s41_db"], dtype=float), color=PALETTE["s41"], linewidth=2.0, marker=pt_marker, markersize=4, label="|S41| (dB)")
        ax_iso.axhline(-15.0, color=PALETTE["spec"], linewidth=1.0, linestyle=":", label="-15 dB Spec")
        ax_iso.axvline(f0_ghz, color=PALETTE["muted"], linewidth=0.9, linestyle="-.")
        ax_iso.set_title("Multi-Port Mutual Coupling & Isolation", fontsize=10.5, fontweight="bold")
        ax_iso.set_ylabel("Coupling |Sij| (dB)")
        ax_iso.set_xlabel("Frequency (GHz)")
        leg3 = ax_iso.legend(facecolor=PALETTE["canvas"], edgecolor=PALETTE["border"], fontsize=8.5)
        for txt in leg3.get_texts():
            txt.set_color(PALETTE["text"])

        _style_axis(ax_mimo)
        ecc12 = np.array(data.get("ecc_12") or np.zeros_like(freqs), dtype=float)
        dg12 = np.array(data.get("dg_12_db") or (10.0 * np.ones_like(freqs)), dtype=float)
        l1 = ax_mimo.plot(freqs, ecc12, color=PALETTE["s21"], linewidth=2.0, marker=pt_marker, markersize=5, label="ECC (1-2)")
        lines_all = list(l1)
        if data.get("ecc_13") is not None:
            lines_all.extend(ax_mimo.plot(freqs, np.array(data["ecc_13"], dtype=float), color=PALETTE["s31"], linewidth=1.7, marker=pt_marker, markersize=4, label="ECC (1-3)"))
        if data.get("ecc_14") is not None:
            lines_all.extend(ax_mimo.plot(freqs, np.array(data["ecc_14"], dtype=float), color=PALETTE["s41"], linewidth=1.7, marker=pt_marker, markersize=4, label="ECC (1-4)"))
        ax_mimo.set_title("MIMO Envelope Correlation (ECC) & Diversity Gain", fontsize=10.5, fontweight="bold")
        ax_mimo.set_ylabel("ECC (lower is better)")
        ax_mimo.set_xlabel("Frequency (GHz)")
        ax_mimo.set_ylim(0.0, max(0.08, float(np.max(ecc12)) * 1.25))

        ax_dg = ax_mimo.twinx()
        ax_dg.tick_params(colors=PALETTE["s11"], labelsize=9)
        ax_dg.yaxis.label.set_color(PALETTE["s11"])
        for spine in ax_dg.spines.values():
            spine.set_color(PALETTE["border"])
        lines_all.extend(ax_dg.plot(freqs, dg12, color=PALETTE["s11"], linewidth=1.8, linestyle="--", marker=pt_marker, markersize=4, label="DG (1-2) dB"))
        ax_dg.set_ylabel("Diversity Gain (dB)")
        ax_dg.set_ylim(min(max(0.0, float(np.min(dg12)) - 0.2), 8.5), 10.08)

        labels_all = [ln.get_label() for ln in lines_all]
        leg4 = ax_mimo.legend(lines_all, labels_all, facecolor=PALETTE["canvas"], edgecolor=PALETTE["border"], fontsize=8.0, loc="best")
        for txt in leg4.get_texts():
            txt.set_color(PALETTE["text"])

    fig.tight_layout(rect=[0.0, 0.0, 1.0, 0.95])
    if save_path is not None:
        fig.savefig(str(save_path), dpi=180, facecolor=PALETTE["canvas"])
        print(f"Saved Obsidian & Gold RF plot -> {{save_path}}")
    if show:
        plt.show()
    else:
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Post-process RF Touchstone S-parameters.")
    parser.add_argument("--file", type=Path, default=None, help="Optional path to Touchstone .s1p/.s2p/.s4p file")
    parser.add_argument("--save", type=Path, default=None, help="Optional output PNG path")
    parser.add_argument("--no-show", action="store_true", help="Skip interactive plt.show() window")
    args = parser.parse_args()

    data, source_label = load_measurement(args.file)
    print_rf_summary(data, source_label)
    plot_rf_dashboard(data, save_path=args.save, show=not args.no_show)


if __name__ == "__main__":
    main()
'''

    ast.parse(python_source, filename=script_filename)
    return script_filename, python_source
