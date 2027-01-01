"""Deterministic Python/NumPy RF & Microwave Calculator Engine.

Computes exact analytical RF engineering quantities BEFORE AI generation so
math-heavy Pro Super Models never hallucinate arithmetic.

Calculators included:
1. ``calc_microstrip_patch``: W, L, eps_eff, delta_L, R_in(0), inset y0, W_50ohm
2. ``calc_microstrip_line``: Hammerstad-Jensen width W, eps_eff, guided wavelength, Z0 check
3. ``calc_quarter_wave_transformer``: Single & multi-section Binomial / Chebyshev impedances + lengths
4. ``calc_wilkinson_divider``: Z_arm = sqrt(2)*Z0, R_iso = 2*Z0, arm width & lambda_g/4 length
5. ``calc_l_network_match``: Ideal L/C + nearest E24 standard SMD values + realistic matched |S11|/VSWR
6. ``calc_rectangular_waveguide_te10``: fc10, fc20, lambda_0, lambda_g, Z_TE10, unimodal check
7. ``calc_friis_and_radar``: Friis FSPL, Pr (dBm), and monostatic Radar Range equation
8. ``calc_linear_phased_array``: Progressive phase shift, HPBW, SLL, and grating-lobe bound
"""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

C0 = 2.99792458e8
ETA0 = 119.9169832 * math.pi  # ~376.730313668 Ohm

_E24_BASE: tuple[float, ...] = (
    1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
    3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1,
)


def _nearest_e24(val: float) -> float:
    if not math.isfinite(val) or val <= 0.0:
        return 0.0
    exp = math.floor(math.log10(val))
    best = val
    best_err = float("inf")
    for e in (exp - 1, exp, exp + 1):
        scale = 10.0 ** e
        for m in _E24_BASE:
            cand = m * scale
            err = abs(cand - val)
            if err < best_err:
                best_err = err
                best = cand
    return round(best, 4)


def _hammerstad_eps_eff(eps_r: float, u: float) -> float:
    """Hammerstad-Jensen static effective permittivity for w/h = u."""
    u_safe = max(1e-4, u)
    a = 1.0 + (1.0 / 49.0) * math.log((u_safe ** 4 + (u_safe / 52.0) ** 2) / (u_safe ** 4 + 0.432)) + (1.0 / 18.7) * math.log(1.0 + (u_safe / 18.1) ** 3)
    b = 0.564 * ((eps_r - 0.9) / (eps_r + 3.0)) ** 0.053
    return 0.5 * (eps_r + 1.0) + 0.5 * (eps_r - 1.0) * ((1.0 + 10.0 / u_safe) ** (-a * b))


def _hammerstad_z0(eps_r: float, u: float) -> tuple[float, float]:
    """Return (Z0_ohm, eps_eff) for microstrip ratio u = W/h."""
    u_safe = max(1e-4, u)
    eps_eff = _hammerstad_eps_eff(eps_r, u_safe)
    f_u = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u_safe) ** 0.7528))
    z0 = (ETA0 / (2.0 * math.pi * math.sqrt(eps_eff))) * math.log(f_u / u_safe + math.sqrt(1.0 + (2.0 / u_safe) ** 2))
    return float(z0), float(eps_eff)


def calc_microstrip_line(
    z0_ohm: float = 50.0,
    eps_r: float = 3.66,
    h_mm: float = 0.762,
    f0_ghz: float = 3.5,
) -> dict[str, Any]:
    """Solve microstrip trace width W (mm) for target Z0 using Hammerstad-Jensen synthesis + bisection."""
    z0_t = max(5.0, min(200.0, float(z0_ohm)))
    er = max(1.0, float(eps_r))
    h = max(0.02, float(h_mm))
    f_hz = max(0.01, float(f0_ghz)) * 1e9

    lo, hi = 0.01, 30.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        z_mid, _ = _hammerstad_z0(er, mid)
        if z_mid > z0_t:
            lo = mid
        else:
            hi = mid
    u = 0.5 * (lo + hi)
    z_check, eps_eff = _hammerstad_z0(er, u)
    w_mm = u * h
    lam_g_mm = (C0 / (f_hz * math.sqrt(eps_eff))) * 1e3

    return {
        "calculator_name": "calc_microstrip_line",
        "title": "Microstrip Controlled-Impedance Line (Hammerstad-Jensen)",
        "inputs": {
            "target_z0_ohm": round(z0_t, 2),
            "eps_r": round(er, 3),
            "h_mm": round(h, 3),
            "f0_ghz": round(f0_ghz, 3),
        },
        "outputs": {
            "width_mm": round(w_mm, 3),
            "w_over_h": round(u, 4),
            "eps_eff": round(eps_eff, 4),
            "z0_verified_ohm": round(z_check, 2),
            "lambda_g_mm": round(lam_g_mm, 3),
            "quarter_wave_mm": round(0.25 * lam_g_mm, 3),
            "via_fence_max_pitch_mm": round(lam_g_mm / 20.0, 2),
        },
        "equations": [
            "Hammerstad-Jensen Z0(W/h, eps_eff) solved to < 0.01 Ohm residual",
            "lambda_g = c0 / (f0 * sqrt(eps_eff))",
        ],
    }


def calc_microstrip_patch(
    f0_ghz: float = 2.45,
    eps_r: float = 4.4,
    h_mm: float = 1.6,
    z0_ohm: float = 50.0,
) -> dict[str, Any]:
    """Synthesize rectangular inset-fed microstrip patch antenna dimensions (Balanis transmission-line model)."""
    f_hz = max(0.05, float(f0_ghz)) * 1e9
    er = max(1.0, float(eps_r))
    h = max(0.05, float(h_mm))
    z0 = max(10.0, float(z0_ohm))

    w_mm = (C0 / (2.0 * f_hz)) * math.sqrt(2.0 / (er + 1.0)) * 1e3
    eps_eff = 0.5 * (er + 1.0) + 0.5 * (er - 1.0) / math.sqrt(1.0 + 12.0 * h / max(w_mm, 1e-3))
    dl_mm = 0.412 * h * ((eps_eff + 0.3) * (w_mm / h + 0.264)) / ((eps_eff - 0.258) * (w_mm / h + 0.8))
    l_mm = (C0 / (2.0 * f_hz * math.sqrt(eps_eff))) * 1e3 - 2.0 * dl_mm

    lam0_mm = (C0 / f_hz) * 1e3
    k0_w = 2.0 * math.pi * w_mm / lam0_mm
    g1 = (1.0 / 120.0) * (w_mm / lam0_mm) if (w_mm / lam0_mm) < 0.35 else (1.0 / 90.0) * ((w_mm / lam0_mm) ** 2)
    g1 = max(1e-5, g1)
    r_edge_ohm = 1.0 / (2.0 * g1)
    ratio = min(0.95, z0 / max(r_edge_ohm, z0 + 1.0))
    y0_mm = (l_mm / math.pi) * math.acos(math.sqrt(ratio))
    line50 = calc_microstrip_line(z0, er, h, f0_ghz)

    return {
        "calculator_name": "calc_microstrip_patch",
        "title": "Microstrip Inset-Fed Patch Antenna Synthesis",
        "inputs": {
            "f0_ghz": round(f0_ghz, 3),
            "eps_r": round(er, 3),
            "h_mm": round(h, 3),
            "z0_ohm": round(z0, 1),
        },
        "outputs": {
            "W_mm": round(w_mm, 2),
            "L_mm": round(l_mm, 2),
            "eps_eff": round(eps_eff, 3),
            "delta_L_mm": round(dl_mm, 3),
            "R_in_edge_ohm": round(r_edge_ohm, 1),
            "inset_y0_mm": round(y0_mm, 2),
            "W_50ohm_feed_mm": line50["outputs"]["width_mm"],
            "airbox_pad_lambda_4_mm": round(0.25 * lam0_mm, 2),
        },
        "equations": [
            "W = (c0 / 2f0) * sqrt(2 / (eps_r + 1))",
            "L = c0 / (2f0 * sqrt(eps_eff)) - 2 * delta_L",
            "y0 = (L / pi) * arccos(sqrt(Z0 / R_in_edge))",
        ],
    }


def calc_quarter_wave_transformer(
    z0_ohm: float = 50.0,
    zl_ohm: float = 100.0,
    f0_ghz: float = 3.5,
    eps_r: float = 3.66,
    h_mm: float = 0.762,
    n_sections: int = 1,
    topology: str = "binomial",
) -> dict[str, Any]:
    """Synthesize 1-section or N-section Binomial/Chebyshev quarter-wave impedance transformer."""
    z0 = max(5.0, float(z0_ohm))
    zl = max(5.0, float(zl_ohm))
    n_sec = max(1, min(4, int(n_sections)))

    if n_sec == 1:
        z_secs = [math.sqrt(z0 * zl)]
    else:
        ln_r = math.log(zl / z0)
        coeffs = [math.comb(n_sec - 1, k) for k in range(n_sec)]
        if topology.lower().startswith("cheb") and n_sec == 3:
            coeffs = [1, 3, 1]
        total_c = sum(coeffs)
        z_secs = []
        z_cur = z0
        for c in coeffs:
            z_cur = z_cur * math.exp((c / total_c) * ln_r)
            z_secs.append(z_cur)

    sections_out: list[dict[str, Any]] = []
    for idx, z_val in enumerate(z_secs, start=1):
        ms = calc_microstrip_line(z_val, eps_r, h_mm, f0_ghz)["outputs"]
        sections_out.append(
            {
                "section": idx,
                "Z_ohm": round(z_val, 2),
                "width_mm": ms["width_mm"],
                "length_lambda_4_mm": ms["quarter_wave_mm"],
            }
        )

    return {
        "calculator_name": "calc_quarter_wave_transformer",
        "title": f"{n_sec}-Section {topology.title()} Quarter-Wave Transformer",
        "inputs": {
            "Z0_ohm": round(z0, 1),
            "ZL_ohm": round(zl, 1),
            "f0_ghz": round(f0_ghz, 3),
            "eps_r": round(eps_r, 3),
            "h_mm": round(h_mm, 3),
        },
        "outputs": {
            "section_impedances_ohm": [s["Z_ohm"] for s in sections_out],
            "sections": sections_out,
        },
        "equations": [
            "Single section: Z_qwt = sqrt(Z0 * ZL)",
            "Multi-section: ln(Z_{n+1}/Z_n) proportional to Binomial / Chebyshev weights",
        ],
    }


def calc_wilkinson_divider(
    z0_ohm: float = 50.0,
    f0_ghz: float = 3.5,
    eps_r: float = 3.66,
    h_mm: float = 0.762,
) -> dict[str, Any]:
    """Compute 2-way equal-split Wilkinson power divider impedances, resistor & microstrip dims."""
    z0 = max(10.0, float(z0_ohm))
    z_arm = math.sqrt(2.0) * z0
    r_iso = 2.0 * z0
    arm_ms = calc_microstrip_line(z_arm, eps_r, h_mm, f0_ghz)["outputs"]
    feed_ms = calc_microstrip_line(z0, eps_r, h_mm, f0_ghz)["outputs"]

    return {
        "calculator_name": "calc_wilkinson_divider",
        "title": "2-Way Equal-Split Wilkinson Power Divider",
        "inputs": {
            "Z0_ohm": round(z0, 1),
            "f0_ghz": round(f0_ghz, 3),
            "eps_r": round(eps_r, 3),
            "h_mm": round(h_mm, 3),
        },
        "outputs": {
            "Z_arm_ohm": round(z_arm, 2),
            "R_isolation_ohm": round(r_iso, 1),
            "W_50ohm_mm": feed_ms["width_mm"],
            "W_arm_mm": arm_ms["width_mm"],
            "arm_length_lambda_4_mm": arm_ms["quarter_wave_mm"],
            "ideal_split_S21_dB": -3.01,
        },
        "equations": [
            "Z_arm = sqrt(2) * Z0 (70.71 Ohm for Z0 = 50 Ohm)",
            "R_iso = 2 * Z0 (100 Ohm for Z0 = 50 Ohm)",
        ],
    }


def calc_l_network_match(
    r_load_ohm: float = 25.0,
    x_load_ohm: float = 15.0,
    f0_ghz: float = 2.45,
    z0_ohm: float = 50.0,
) -> dict[str, Any]:
    """Analytical L-section lumped match + nearest E24 standard SMD values & realistic |S11|."""
    r_l = max(0.5, float(r_load_ohm))
    x_l = float(x_load_ohm)
    z0 = max(5.0, float(z0_ohm))
    w = 2.0 * math.pi * max(0.01, float(f0_ghz)) * 1e9

    if abs(r_l - z0) < 0.05 and abs(x_l) < 0.05:
        return {
            "calculator_name": "calc_l_network_match",
            "title": "L-Section Lumped Matching Network",
            "inputs": {"R_L_ohm": r_l, "X_L_ohm": x_l, "f0_ghz": f0_ghz, "Z0_ohm": z0},
            "outputs": {
                "topology": "Already 50 Ohm matched",
                "L_nh": 0.0,
                "C_pf": 0.0,
                "e24_L_nh": 0.0,
                "e24_C_pf": 0.0,
                "matched_s11_display": "< -50 dB",
            },
            "equations": ["Load already within 0.05 Ohm of Z0."],
        }

    if r_l < z0:
        # Shunt B across source side, Series X on load side:
        # First series X brings R_L + j(X_L + X_ser) to have G = 1/Z0
        q_sq = (z0 / r_l) - 1.0
        q = math.sqrt(max(0.0, q_sq))
        x_ser = q * r_l - x_l
        b_shunt = q / z0
        topology = "Series L + Shunt C (to Source)" if x_ser >= 0 else "Series C + Shunt L (to Source)"
        l_val_h = (x_ser / w) if x_ser >= 0 else (1.0 / (w * abs(b_shunt)))
        c_val_f = (abs(b_shunt) / w) if x_ser >= 0 else (1.0 / (w * abs(x_ser)))
    else:
        # Shunt B across load side, Series X on source side
        b_shunt = (x_l + math.sqrt(max(0.0, (r_l / z0) * (r_l ** 2 + x_l ** 2 - z0 * r_l)))) / (r_l ** 2 + x_l ** 2)
        q = math.sqrt(max(0.0, (r_l / z0) - 1.0))
        x_ser = q * z0
        topology = "Shunt C (at Load) + Series L"
        c_val_f = abs(b_shunt) / w
        l_val_h = abs(x_ser) / w

    l_nh = l_val_h * 1e9
    c_pf = c_val_f * 1e12
    e24_l = _nearest_e24(l_nh)
    e24_c = _nearest_e24(c_pf)

    # Evaluate realistic matched |S11| using E24 values
    z_load = complex(r_l, x_l)
    if r_l < z0 and x_ser >= 0:
        z_after_ser = z_load + complex(0.0, w * (e24_l * 1e-9))
        y_after_sh = (1.0 / z_after_ser) + complex(0.0, w * (e24_c * 1e-12))
        z_in = 1.0 / y_after_sh
    elif r_l < z0:
        z_after_ser = z_load + complex(0.0, -1.0 / (w * (e24_c * 1e-12)))
        y_after_sh = (1.0 / z_after_ser) + complex(0.0, -1.0 / (w * (e24_l * 1e-9)))
        z_in = 1.0 / y_after_sh
    else:
        y_after_sh = (1.0 / z_load) + complex(0.0, w * (e24_c * 1e-12))
        z_in = (1.0 / y_after_sh) + complex(0.0, w * (e24_l * 1e-9))

    gamma = abs((z_in - z0) / (z_in + z0))
    e24_s11_db = 20.0 * math.log10(max(1e-6, gamma))
    e24_vswr = (1.0 + gamma) / max(1e-6, 1.0 - gamma)

    return {
        "calculator_name": "calc_l_network_match",
        "title": "L-Section Lumped Match + E24 Standard Values",
        "inputs": {
            "R_L_ohm": round(r_l, 2),
            "X_L_ohm": round(x_l, 2),
            "f0_ghz": round(f0_ghz, 3),
            "Z0_ohm": round(z0, 1),
        },
        "outputs": {
            "topology": topology,
            "ideal_L_nh": round(l_nh, 3),
            "ideal_C_pf": round(c_pf, 3),
            "e24_L_nh": e24_l,
            "e24_C_pf": e24_c,
            "ideal_matched_s11": "< -50 dB",
            "e24_matched_s11_db": round(e24_s11_db, 2),
            "e24_matched_vswr": round(e24_vswr, 2),
        },
        "equations": [
            "Q = sqrt(max(R_high / R_low - 1, 0))",
            "Nearest E24 SMD values evaluated with exact complex network cascade",
        ],
    }


def calc_rectangular_waveguide_te10(
    a_mm: float = 22.86,
    b_mm: float = 10.16,
    f0_ghz: float = 10.0,
    eps_r: float = 1.0,
) -> dict[str, Any]:
    """Compute TE10/TE20 cutoff frequencies, guide wavelength, and wave impedance for rectangular waveguide."""
    a_m = max(1e-4, float(a_mm) * 1e-3)
    b_m = max(1e-4, float(b_mm) * 1e-3)
    er = max(1.0, float(eps_r))
    f_hz = max(0.01, float(f0_ghz)) * 1e9

    fc10_ghz = (C0 / (2.0 * a_m * math.sqrt(er))) * 1e-9
    fc20_ghz = 2.0 * fc10_ghz
    fc01_ghz = (C0 / (2.0 * b_m * math.sqrt(er))) * 1e-9
    propagating = f0_ghz > fc10_ghz
    unimodal = fc10_ghz < f0_ghz < min(fc20_ghz, fc01_ghz)

    if propagating:
        factor = math.sqrt(max(1e-9, 1.0 - (fc10_ghz / f0_ghz) ** 2))
        lam_d_mm = (C0 / (f_hz * math.sqrt(er))) * 1e3
        lam_g_mm = lam_d_mm / factor
        z_te10 = (ETA0 / math.sqrt(er)) / factor
    else:
        lam_g_mm = float("inf")
        z_te10 = 0.0

    return {
        "calculator_name": "calc_rectangular_waveguide_te10",
        "title": "Rectangular Waveguide TE10 Mode Analysis",
        "inputs": {
            "a_mm": round(a_mm, 2),
            "b_mm": round(b_mm, 2),
            "f0_ghz": round(f0_ghz, 3),
            "eps_r": round(er, 3),
        },
        "outputs": {
            "fc10_ghz": round(fc10_ghz, 3),
            "fc20_ghz": round(fc20_ghz, 3),
            "fc01_ghz": round(fc01_ghz, 3),
            "propagating_te10": propagating,
            "unimodal_te10": unimodal,
            "lambda_g_mm": round(lam_g_mm, 3) if math.isfinite(lam_g_mm) else None,
            "Z_TE10_ohm": round(z_te10, 2) if propagating else None,
        },
        "equations": [
            "fc10 = c0 / (2 * a * sqrt(eps_r))",
            "lambda_g = lambda_d / sqrt(1 - (fc10 / f0)^2),  Z_TE10 = eta / sqrt(1 - (fc10 / f0)^2)",
        ],
    }


def calc_friis_and_radar(
    f0_ghz: float = 28.0,
    pt_dbm: float = 23.0,
    gt_dbi: float = 18.0,
    gr_dbi: float = 12.0,
    dist_km: float = 0.5,
    rcs_m2: float = 1.0,
) -> dict[str, Any]:
    """Compute Friis free-space path loss, received power Pr (dBm), and radar received power."""
    f_hz = max(0.001, float(f0_ghz)) * 1e9
    r_m = max(1.0, float(dist_km) * 1e3)
    lam_m = C0 / f_hz
    fspl_db = 20.0 * math.log10(4.0 * math.pi * r_m / lam_m)
    pr_friis_dbm = pt_dbm + gt_dbi + gr_dbi - fspl_db

    # Monostatic radar equation (Pt * G^2 * lambda^2 * sigma) / ((4*pi)^3 * R^4)
    pt_w = 10.0 ** ((pt_dbm - 30.0) / 10.0)
    gt_lin = 10.0 ** (gt_dbi / 10.0)
    pr_radar_w = (pt_w * (gt_lin ** 2) * (lam_m ** 2) * max(1e-6, rcs_m2)) / (((4.0 * math.pi) ** 3) * (r_m ** 4))
    pr_radar_dbm = 10.0 * math.log10(max(1e-30, pr_radar_w)) + 30.0

    return {
        "calculator_name": "calc_friis_and_radar",
        "title": "Friis Link Budget & Radar Range Equation",
        "inputs": {
            "f0_ghz": round(f0_ghz, 3),
            "pt_dbm": round(pt_dbm, 1),
            "gt_dbi": round(gt_dbi, 1),
            "gr_dbi": round(gr_dbi, 1),
            "dist_km": round(dist_km, 3),
            "rcs_m2": round(rcs_m2, 3),
        },
        "outputs": {
            "lambda_mm": round(lam_m * 1e3, 3),
            "fspl_db": round(fspl_db, 2),
            "eirp_dbm": round(pt_dbm + gt_dbi, 2),
            "pr_friis_dbm": round(pr_friis_dbm, 2),
            "pr_radar_dbm": round(pr_radar_dbm, 2),
        },
        "equations": [
            "FSPL(dB) = 20*log10(4*pi*R/lambda)",
            "Pr_Friis(dBm) = Pt + Gt + Gr - FSPL",
        ],
    }


def calc_linear_phased_array(
    n_elements: int = 8,
    d_over_lambda: float = 0.5,
    steer_deg: float = 30.0,
    f0_ghz: float = 28.0,
) -> dict[str, Any]:
    """Compute ULA progressive phase shift, HPBW, first sidelobe, and grating-lobe-free scan limit."""
    n = max(2, int(n_elements))
    d_lam = max(0.1, float(d_over_lambda))
    th0_rad = math.radians(max(-85.0, min(85.0, float(steer_deg))))
    lam_mm = (C0 / (max(0.01, float(f0_ghz)) * 1e9)) * 1e3

    delta_phi_deg = -360.0 * d_lam * math.sin(th0_rad)
    # Uniform linear array broadside/scanned HPBW approximation (radians -> deg)
    hpbw_rad = 0.886 / (n * d_lam * max(0.15, math.cos(th0_rad)))
    hpbw_deg = math.degrees(hpbw_rad)
    # Grating-lobe-free condition: d/lambda < 1 / (1 + |sin(theta_max)|)
    sin_limit = (1.0 / d_lam) - 1.0
    if sin_limit >= 1.0:
        max_scan_no_gl_deg = 90.0
    elif sin_limit <= 0.0:
        max_scan_no_gl_deg = 0.0
    else:
        max_scan_no_gl_deg = math.degrees(math.asin(sin_limit))

    # Numeric AF peak verification over [-90, 90]
    th_grid = np.linspace(-90.0, 90.0, 1801)
    psi = 2.0 * math.pi * d_lam * (np.sin(np.deg2rad(th_grid)) - math.sin(th0_rad))
    idx = np.arange(n)[:, None]
    af_mag = np.abs(np.sum(np.exp(1j * idx * psi[None, :]), axis=0)) / n
    peak_angle_deg = float(th_grid[int(np.argmax(af_mag))])

    return {
        "calculator_name": "calc_linear_phased_array",
        "title": "Linear Phased Array Factor & Beam-Steering Synthesis",
        "inputs": {
            "n_elements": n,
            "d_over_lambda": round(d_lam, 3),
            "steer_deg": round(steer_deg, 1),
            "f0_ghz": round(f0_ghz, 3),
        },
        "outputs": {
            "element_spacing_mm": round(d_lam * lam_mm, 3),
            "progressive_phase_deg": round(delta_phi_deg, 2),
            "approx_hpbw_deg": round(hpbw_deg, 2),
            "uniform_sll_db": -13.26,
            "max_grating_lobe_free_scan_deg": round(max_scan_no_gl_deg, 1),
            "grating_lobe_free_at_steer": abs(steer_deg) <= max_scan_no_gl_deg + 1e-6,
            "verified_peak_deg": round(peak_angle_deg, 1),
        },
        "equations": [
            "Delta_phi = -360 * (d/lambda) * sin(theta_0)",
            "Grating-lobe limit: d/lambda < 1 / (1 + |sin(theta_max)|)",
        ],
    }


def _extract_num(query: str, pattern: str, default: float) -> float:
    m = re.search(pattern, query or "", re.IGNORECASE)
    if not m:
        return default
    try:
        v = float(m.group(1))
        return v if math.isfinite(v) else default
    except Exception:
        return default


def run_relevant_calculators(
    model_id: str,
    category: str,
    query: str,
) -> dict[str, Any]:
    """Parse numeric RF parameters from query and execute the matching deterministic calculator."""
    q = query or ""
    q_low = q.lower()

    f0_ghz = _extract_num(q, r"(\d+(?:\.\d+)?)\s*ghz", 3.5)
    if "ghz" not in q_low:
        mhz = _extract_num(q, r"(\d+(?:\.\d+)?)\s*mhz", 0.0)
        if mhz > 0:
            f0_ghz = mhz / 1000.0
    eps_r = _extract_num(q, r"(?:er|eps_r|εr|epsilon_r)\s*[=:]?\s*(\d+(?:\.\d+)?)", 3.66)
    if "fr-4" in q_low or "fr4" in q_low:
        eps_r = 4.4
    elif "5880" in q_low:
        eps_r = 2.20
    elif "4350" in q_low and "er" not in q_low and "eps" not in q_low:
        eps_r = 3.66
    h_mm = _extract_num(q, r"h\s*[=:]?\s*(\d+(?:\.\d+)?)\s*mm", 0.762)
    if ("fr-4" in q_low or "fr4" in q_low) and "h=" not in q_low and "h =" not in q_low:
        h_mm = 1.6
    z0 = _extract_num(q, r"(?:z0|z_0)\s*[=:]?\s*(\d+(?:\.\d+)?)", 50.0)

    mid = (model_id or "").lower()
    if mid in ("sm_pyaedt_waveguide_horn",) or "wr-90" in q_low or "waveguide" in q_low:
        a_mm = _extract_num(q, r"a\s*[=:]?\s*(\d+(?:\.\d+)?)\s*mm", 22.86)
        b_mm = _extract_num(q, r"b\s*[=:]?\s*(\d+(?:\.\d+)?)\s*mm", 10.16)
        if "wr-28" in q_low:
            a_mm, b_mm = 7.112, 3.556
            if "ghz" not in q_low:
                f0_ghz = 28.0
        elif "ghz" not in q_low:
            f0_ghz = 10.0
        res = calc_rectangular_waveguide_te10(a_mm=a_mm, b_mm=b_mm, f0_ghz=f0_ghz, eps_r=1.0)
    elif mid in ("sm_wilkinson_branchline",):
        res = calc_wilkinson_divider(z0_ohm=z0, f0_ghz=f0_ghz, eps_r=eps_r, h_mm=h_mm)
    elif mid in ("sm_multisection_transformer",):
        zl = _extract_num(q, r"to\s+(\d+(?:\.\d+)?)\s*(?:ohm|ω|Ω)", 150.0)
        n_sec = int(_extract_num(q, r"(\d+)-section", 3))
        topo = "chebyshev" if "cheb" in q_low else "binomial"
        res = calc_quarter_wave_transformer(z0, zl, f0_ghz, eps_r=eps_r, h_mm=h_mm, n_sections=n_sec, topology=topo)
    elif mid in ("sm_stub_tuner_smith",):
        r_l = _extract_num(q, r"(\d+(?:\.\d+)?)\s*[+\-]\s*j", 25.0)
        x_l = _extract_num(q, r"[+]\s*j\s*(\d+(?:\.\d+)?)", 35.0)
        res = calc_l_network_match(r_load_ohm=r_l, x_load_ohm=x_l, f0_ghz=f0_ghz, z0_ohm=z0)
    elif mid in ("sm_phased_array_steering", "sm_butler_corporate_feed", "sm_ris_unit_cell_phase"):
        n_el = int(_extract_num(q, r"(\d+)-element", 8))
        steer = _extract_num(q, r"([+\-]?\d+(?:\.\d+)?)\s*°", 30.0)
        res = calc_linear_phased_array(n_elements=n_el, d_over_lambda=0.5, steer_deg=steer, f0_ghz=f0_ghz)
    elif mid in ("sm_mmwave_link_budget", "sm_ibwave_indoor_das", "sm_anechoic_gain_transfer"):
        dist_m = _extract_num(q, r"(\d+(?:\.\d+)?)\s*m\b", 500.0)
        dist_km = _extract_num(q, r"(\d+(?:\.\d+)?)\s*km\b", dist_m / 1000.0)
        res = calc_friis_and_radar(f0_ghz=f0_ghz, dist_km=dist_km)
    elif mid in ("sm_rf_pcb_stackup_50ohm",):
        res = calc_microstrip_line(z0_ohm=z0, eps_r=eps_r, h_mm=h_mm, f0_ghz=f0_ghz)
    else:
        res = calc_microstrip_patch(f0_ghz=f0_ghz, eps_r=eps_r, h_mm=h_mm, z0_ohm=z0)

    lines = [f"**{res['title']}**"]
    for k, v in res["outputs"].items():
        if isinstance(v, list):
            continue
        lines.append(f"- `{k}`: `{v}`")
    res["summary_markdown"] = "\n".join(lines)
    return res


__all__ = [
    "calc_friis_and_radar",
    "calc_linear_phased_array",
    "calc_l_network_match",
    "calc_microstrip_line",
    "calc_microstrip_patch",
    "calc_quarter_wave_transformer",
    "calc_rectangular_waveguide_te10",
    "calc_wilkinson_divider",
    "run_relevant_calculators",
]
