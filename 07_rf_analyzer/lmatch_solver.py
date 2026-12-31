"""Touchstone RF KPI analyzer (1-, 2-, and 4-port MIMO) and analytical L-section matching solver."""

from __future__ import annotations

import math
import uuid
from typing import Any

from .touchstone_parser import parse_touchstone

_EPS = 1e-12
_MAX_VSWR = 99.99

E24_SERIES: tuple[float, ...] = (
    1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
    3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1,
)
MATCHED_S11_CAP_DB = -50.0


def snap_to_e24(value: float) -> float:
    """Snap a positive component value to the nearest E24 standard value (any decade)."""
    if not math.isfinite(value) or value <= 0.0:
        return 0.0
    exponent = math.floor(math.log10(value))
    mantissa = value / (10.0 ** exponent)
    candidates = list(E24_SERIES) + [10.0]
    best = min(candidates, key=lambda c: abs(math.log(c / mantissa)))
    return round(best * (10.0 ** exponent), 6)


def format_matched_s11_display(s11_db: float, cap_db: float = MATCHED_S11_CAP_DB) -> str:
    """Cap ideal (numerically perfect) matched |S11| display at '< -50 dB'."""
    if s11_db < cap_db:
        return f"< {cap_db:.0f} dB"
    return f"{s11_db:.1f} dB"


def _mag_to_db(mag: float) -> float:
    return 20.0 * math.log10(max(mag, 1e-9))


def _gamma_to_vswr(gamma: complex) -> float:
    mag = abs(gamma)
    if mag >= 1.0 - 1e-6:
        return _MAX_VSWR
    return min((1.0 + mag) / (1.0 - mag), _MAX_VSWR)


def _gamma_to_z(gamma: complex, z0: float) -> complex:
    denom = 1.0 - gamma
    if abs(denom) < _EPS:
        return complex(1e6, 0.0)
    return z0 * (1.0 + gamma) / denom


def _z_to_gamma(z: complex, z0: float) -> complex:
    denom = z + z0
    if abs(denom) < _EPS:
        return complex(-1.0, 0.0)
    return (z - z0) / denom


def _compute_bw_10db(freqs_ghz: list[float], s11_db: list[float], idx_f0: int) -> tuple[float, float]:
    """Compute interpolated continuous -10 dB return-loss bandwidth around f0."""
    threshold = -10.0
    if s11_db[idx_f0] > threshold or len(freqs_ghz) < 2:
        return 0.0, 0.0

    # Walk left from idx_f0 until crossing above -10 dB
    f_low = freqs_ghz[0]
    for i in range(idx_f0, 0, -1):
        if s11_db[i - 1] > threshold:
            y0, y1 = s11_db[i - 1], s11_db[i]
            x0, x1 = freqs_ghz[i - 1], freqs_ghz[i]
            frac = (threshold - y0) / (y1 - y0) if abs(y1 - y0) > _EPS else 0.5
            f_low = x0 + frac * (x1 - x0)
            break

    # Walk right from idx_f0 until crossing above -10 dB
    f_high = freqs_ghz[-1]
    for i in range(idx_f0, len(freqs_ghz) - 1):
        if s11_db[i + 1] > threshold:
            y0, y1 = s11_db[i], s11_db[i + 1]
            x0, x1 = freqs_ghz[i], freqs_ghz[i + 1]
            frac = (threshold - y0) / (y1 - y0) if abs(y1 - y0) > _EPS else 0.5
            f_high = x0 + frac * (x1 - x0)
            break

    bw_ghz = max(0.0, f_high - f_low)
    bw_mhz = bw_ghz * 1000.0
    f0_ghz = freqs_ghz[idx_f0]
    bw_pct = (bw_ghz / f0_ghz * 100.0) if f0_ghz > _EPS else 0.0
    return bw_mhz, bw_pct


def _compute_ecc(s11: complex, s21: complex, s12: complex, s22: complex) -> float:
    """Compute S-parameter Envelope Correlation Coefficient (ECC) for a 2-port MIMO antenna."""
    num = abs(s11.conjugate() * s12 + s21.conjugate() * s22) ** 2
    d1 = 1.0 - (abs(s11) ** 2) - (abs(s21) ** 2)
    d2 = 1.0 - (abs(s22) ** 2) - (abs(s12) ** 2)
    denom = d1 * d2
    if d1 <= 1e-12 or d2 <= 1e-12 or denom <= 1e-12:
        return 1.0
    val = num / denom
    return max(0.0, min(1.0, val)) if math.isfinite(val) else 1.0


def _compute_ecc_nport(s_mat: list[list[complex]], i: int, j: int) -> float:
    """General N-port S-parameter Envelope Correlation Coefficient (ECC) between ports i and j."""
    n = len(s_mat)
    num = abs(sum(s_mat[k][i].conjugate() * s_mat[k][j] for k in range(n))) ** 2
    d_i = 1.0 - sum(abs(s_mat[k][i]) ** 2 for k in range(n))
    d_j = 1.0 - sum(abs(s_mat[k][j]) ** 2 for k in range(n))
    denom = d_i * d_j
    if d_i <= 1e-12 or d_j <= 1e-12 or denom <= 1e-12:
        return 1.0
    val = num / denom
    return max(0.0, min(1.0, val)) if math.isfinite(val) else 1.0


def _compute_dg_db(ecc: float) -> float:
    """Compute Diversity Gain (dB) from S-parameter ECC."""
    return 10.0 * math.sqrt(max(0.0, 1.0 - ecc * ecc))


def _reactance_to_component(x_ohm: float, omega0: float) -> dict[str, Any]:
    """Convert series reactance X (ohms) to an L (nH) or C (pF) component dict."""
    if x_ohm >= 0.0:
        l_si = x_ohm / omega0
        l_nh = l_si * 1e9
        l_disp = round(l_nh, 3) if l_nh >= 0.005 else round(l_nh, 6)
        return {"type": "L", "value": l_disp, "unit": "nH", "_raw_si": l_si}
    c_si = -1.0 / (omega0 * x_ohm)
    c_pf = c_si * 1e12
    c_disp = round(c_pf, 3) if c_pf >= 0.005 else round(c_pf, 6)
    return {"type": "C", "value": c_disp, "unit": "pF", "_raw_si": c_si}


def _susceptance_to_component(b_siemens: float, omega0: float) -> dict[str, Any]:
    """Convert shunt susceptance B (siemens) to a C (pF) or L (nH) component dict."""
    if b_siemens >= 0.0:
        c_si = b_siemens / omega0
        c_pf = c_si * 1e12
        c_disp = round(c_pf, 3) if c_pf >= 0.005 else round(c_pf, 6)
        return {"type": "C", "value": c_disp, "unit": "pF", "_raw_si": c_si}
    l_si = -1.0 / (omega0 * b_siemens)
    l_nh = l_si * 1e9
    l_disp = round(l_nh, 3) if l_nh >= 0.005 else round(l_nh, 6)
    return {"type": "L", "value": l_disp, "unit": "nH", "_raw_si": l_si}


def _cascade_lmatch_impedance(
    z_load: complex,
    freq_ghz: float,
    topology_code: str,
    series_comp: dict[str, Any],
    shunt_comp: dict[str, Any],
) -> complex:
    """Compute matched input impedance at frequency freq_ghz for a lumped L-section."""
    omega = 2.0 * math.pi * max(freq_ghz, 1e-6) * 1e9

    if series_comp["type"] == "L":
        z_series = complex(0.0, omega * series_comp["_raw_si"])
    else:
        z_series = complex(0.0, -1.0 / max(omega * series_comp["_raw_si"], _EPS))

    if shunt_comp["type"] == "C":
        y_shunt = complex(0.0, omega * shunt_comp["_raw_si"])
    else:
        y_shunt = complex(0.0, -1.0 / max(omega * shunt_comp["_raw_si"], _EPS))

    if topology_code.startswith("shunt_load"):
        y_load = 1.0 / z_load if abs(z_load) > _EPS else complex(1e6, 0.0)
        y_mid = y_load + y_shunt
        z_mid = 1.0 / y_mid if abs(y_mid) > _EPS else complex(1e6, 0.0)
        return z_mid + z_series
    else:
        z_mid = z_load + z_series
        y_mid = 1.0 / z_mid if abs(z_mid) > _EPS else complex(1e6, 0.0)
        y_in = y_mid + y_shunt
        return 1.0 / y_in if abs(y_in) > _EPS else complex(1e6, 0.0)


def _safe_inv(val: complex) -> complex:
    return (1.0 / val) if abs(val) > _EPS else complex(1e6, 0.0)


def _build_smith_trajectory(
    z_load: complex,
    z0: float,
    topology_code: str,
    x_series: float,
    b_shunt: float,
    series_comp: dict[str, Any],
    shunt_comp: dict[str, Any],
    steps_per_arc: int = 12,
) -> list[dict[str, Any]]:
    """Trace smooth Smith Chart arcs from Load Z_L -> Intermediate -> Matched Z0."""
    traj: list[dict[str, Any]] = []
    z_eff = complex(max(z_load.real, 1e-3), z_load.imag)

    if topology_code.startswith("shunt_load"):
        y_load = _safe_inv(z_eff)
        # Arc 1: constant conductance circle (shunt element at load)
        for k in range(steps_per_arc + 1):
            frac = k / steps_per_arc
            y_cur = y_load + complex(0.0, frac * b_shunt)
            g_cur = _z_to_gamma(_safe_inv(y_cur), z0)
            if k == 0:
                label = "Load Z_L"
            elif k == steps_per_arc:
                label = f"After Shunt {shunt_comp['type']} ({shunt_comp['value']:.2f} {shunt_comp['unit']})"
            else:
                label = ""
            traj.append({"re": round(g_cur.real, 5), "im": round(g_cur.imag, 5), "label": label})

        z_mid = _safe_inv(y_load + complex(0.0, b_shunt))
        # Arc 2: constant resistance circle (series element toward source)
        for k in range(1, steps_per_arc + 1):
            frac = k / steps_per_arc
            z_cur = z_mid + complex(0.0, frac * x_series)
            g_cur = _z_to_gamma(z_cur, z0)
            label = f"Matched ({z0:.0f} Ω)" if k == steps_per_arc else ""
            traj.append({"re": round(g_cur.real, 5), "im": round(g_cur.imag, 5), "label": label})
    else:
        # Arc 1: constant resistance circle (series element at load)
        for k in range(steps_per_arc + 1):
            frac = k / steps_per_arc
            z_cur = z_eff + complex(0.0, frac * x_series)
            g_cur = _z_to_gamma(z_cur, z0)
            if k == 0:
                label = "Load Z_L"
            elif k == steps_per_arc:
                label = f"After Series {series_comp['type']} ({series_comp['value']:.2f} {series_comp['unit']})"
            else:
                label = ""
            traj.append({"re": round(g_cur.real, 5), "im": round(g_cur.imag, 5), "label": label})

        y_mid = _safe_inv(z_eff + complex(0.0, x_series))
        # Arc 2: constant conductance circle (shunt element toward source)
        for k in range(1, steps_per_arc + 1):
            frac = k / steps_per_arc
            y_cur = y_mid + complex(0.0, frac * b_shunt)
            g_cur = _z_to_gamma(_safe_inv(y_cur), z0)
            label = f"Matched ({z0:.0f} Ω)" if k == steps_per_arc else ""
            traj.append({"re": round(g_cur.real, 5), "im": round(g_cur.imag, 5), "label": label})

    return traj


def _solve_l_match(
    z_load: complex,
    f0_ghz: float,
    z0: float,
    freqs_ghz: list[float],
    z_sweep: list[complex],
    min_s11_db: float,
) -> dict[str, Any]:
    """Compute exact analytical L-section matching network at f0 and sweep across frequency."""
    r_l = max(z_load.real, 1e-3)
    x_l = z_load.imag
    z_eff = complex(r_l, x_l)
    omega0 = 2.0 * math.pi * max(f0_ghz, 1e-9) * 1e9

    y_load = 1.0 / z_eff
    g_l = y_load.real
    b_l = y_load.imag

    candidates: list[dict[str, Any]] = []

    # Topology A: Shunt B at Load -> Series X toward Source (valid whenever G_L < 1/Z0)
    if g_l < (1.0 / z0) - 1e-9:
        rad_a = g_l * ((1.0 / z0) - g_l)
        b_mag = math.sqrt(max(rad_a, 0.0))
        q_a = math.sqrt(max((1.0 / (g_l * z0)) - 1.0, 0.0))
        for sign in (+1.0, -1.0):
            b_tot = sign * b_mag
            b_shunt = b_tot - b_l
            x_series = z0 * (b_tot / g_l)
            if abs(b_shunt) < 1e-12 or abs(x_series) < 1e-12:
                continue
            s_comp = _reactance_to_component(x_series, omega0)
            p_comp = _susceptance_to_component(b_shunt, omega0)
            is_lc = s_comp["type"] != p_comp["type"]
            is_lp = s_comp["type"] == "L" and p_comp["type"] == "C"
            topo_suffix = "lowpass" if is_lp else ("highpass" if is_lc else "same_type")
            topo_label = (
                f"Shunt {p_comp['type']} (Load) -> Series {s_comp['type']} (Source)"
                + (" [Low-Pass]" if is_lp else (" [High-Pass]" if is_lc else ""))
            )
            candidates.append(
                {
                    "topology": topo_label,
                    "topology_code": f"shunt_load_series_src_{topo_suffix}",
                    "x_series": x_series,
                    "b_shunt": b_shunt,
                    "series_comp": s_comp,
                    "shunt_comp": p_comp,
                    "q_factor": q_a,
                    "is_lc": is_lc,
                    "is_lp": is_lp,
                    "primary_case": r_l >= z0,
                }
            )

    # Topology B: Series X at Load -> Shunt B toward Source (valid whenever R_L < Z0)
    if r_l < z0 - 1e-9:
        rad_b = r_l * (z0 - r_l)
        x_mag = math.sqrt(max(rad_b, 0.0))
        q_b = math.sqrt(max((z0 / r_l) - 1.0, 0.0))
        for sign in (+1.0, -1.0):
            x_tot = sign * x_mag
            x_series = x_tot - x_l
            b_shunt = x_tot / (r_l * z0)
            if abs(b_shunt) < 1e-12 or abs(x_series) < 1e-12:
                continue
            s_comp = _reactance_to_component(x_series, omega0)
            p_comp = _susceptance_to_component(b_shunt, omega0)
            is_lc = s_comp["type"] != p_comp["type"]
            is_lp = s_comp["type"] == "L" and p_comp["type"] == "C"
            topo_suffix = "lowpass" if is_lp else ("highpass" if is_lc else "same_type")
            topo_label = (
                f"Series {s_comp['type']} (Load) -> Shunt {p_comp['type']} (Source)"
                + (" [Low-Pass]" if is_lp else (" [High-Pass]" if is_lc else ""))
            )
            candidates.append(
                {
                    "topology": topo_label,
                    "topology_code": f"series_load_shunt_src_{topo_suffix}",
                    "x_series": x_series,
                    "b_shunt": b_shunt,
                    "series_comp": s_comp,
                    "shunt_comp": p_comp,
                    "q_factor": q_b,
                    "is_lc": is_lc,
                    "is_lp": is_lp,
                    "primary_case": r_l < z0,
                }
            )

    # Fallback if load is already virtually exact Z0
    if not candidates:
        matched_sweep = [round(_mag_to_db(abs(_z_to_gamma(z, z0))), 3) for z in z_sweep]
        g_l_pt = _z_to_gamma(z_load, z0)
        return {
            "needed": False,
            "topology": "Direct 50 Ω Feed (Already Matched)",
            "topology_code": "direct_matched",
            "series_component": {"type": "L", "value": 0.0, "unit": "nH"},
            "shunt_component": {"type": "C", "value": 0.0, "unit": "pF"},
            "l_nh": 0.0,
            "c_pf": 0.0,
            "q_factor": 0.0,
            "matched_s11_db_at_f0": round(min_s11_db, 3),
            "matched_s11_display": format_matched_s11_display(min_s11_db),
            "matched_vswr_at_f0": round(_gamma_to_vswr(g_l_pt), 3),
            "e24_series_component": {"type": "L", "value": 0.0, "unit": "nH"},
            "e24_shunt_component": {"type": "C", "value": 0.0, "unit": "pF"},
            "e24_l_nh": 0.0,
            "e24_c_pf": 0.0,
            "e24_matched_s11_db_at_f0": round(min_s11_db, 3),
            "e24_matched_s11_display": format_matched_s11_display(min_s11_db),
            "e24_matched_vswr_at_f0": round(_gamma_to_vswr(g_l_pt), 3),
            "e24_matched_s11_db_sweep": list(matched_sweep),
            "smith_trajectory": [
                {"re": round(g_l_pt.real, 5), "im": round(g_l_pt.imag, 5), "label": "Load Z_L (Matched)"}
            ],
            "matched_s11_db_sweep": matched_sweep,
        }

    # Rank candidates:
    # 1. Must have one L and one C (is_lc=True)
    # 2. Prefer primary topology for R_L vs Z0
    # 3. Prefer Low-Pass (harmonic rejection) when component values are practical
    # 4. Prefer lower Q (wider matching bandwidth)
    candidates.sort(
        key=lambda c: (
            0 if c["is_lc"] else 1,
            0 if c["primary_case"] else 1,
            0 if c["is_lp"] else 1,
            c["q_factor"],
        )
    )
    best = candidates[0]

    s_comp = best["series_comp"]
    p_comp = best["shunt_comp"]
    if s_comp["type"] == "L":
        l_nh = s_comp["value"]
        c_pf = p_comp["value"] if p_comp["type"] == "C" else 0.0
    else:
        c_pf = s_comp["value"]
        l_nh = p_comp["value"] if p_comp["type"] == "L" else 0.0

    # Verify analytically at f0 and across entire frequency sweep
    z_matched_f0 = _cascade_lmatch_impedance(z_eff, f0_ghz, best["topology_code"], s_comp, p_comp)
    gamma_matched_f0 = _z_to_gamma(z_matched_f0, z0)
    matched_s11_db_f0 = _mag_to_db(abs(gamma_matched_f0))
    matched_vswr_f0 = _gamma_to_vswr(gamma_matched_f0)

    matched_s11_sweep: list[float] = []
    for f_ghz, z_f in zip(freqs_ghz, z_sweep):
        z_f_eff = complex(max(z_f.real, 1e-3), z_f.imag)
        z_m = _cascade_lmatch_impedance(z_f_eff, f_ghz, best["topology_code"], s_comp, p_comp)
        g_m = _z_to_gamma(z_m, z0)
        matched_s11_sweep.append(round(_mag_to_db(abs(g_m)), 3))

    # Nearest E24 standard SMD values and their realistic matched |S11|
    def _e24_component(comp: dict[str, Any]) -> dict[str, Any]:
        snapped = snap_to_e24(float(comp["value"]))
        scale = 1e-9 if comp["unit"] == "nH" else 1e-12
        return {"type": comp["type"], "value": snapped, "unit": comp["unit"], "_raw_si": snapped * scale}

    e24_s = _e24_component(s_comp)
    e24_p = _e24_component(p_comp)
    if e24_s["_raw_si"] > 0.0 and e24_p["_raw_si"] > 0.0:
        z_e24_f0 = _cascade_lmatch_impedance(z_eff, f0_ghz, best["topology_code"], e24_s, e24_p)
        g_e24_f0 = _z_to_gamma(z_e24_f0, z0)
        e24_s11_f0 = _mag_to_db(abs(g_e24_f0))
        e24_vswr_f0 = _gamma_to_vswr(g_e24_f0)
        e24_sweep: list[float] = []
        for f_ghz, z_f in zip(freqs_ghz, z_sweep):
            z_f_eff = complex(max(z_f.real, 1e-3), z_f.imag)
            z_m = _cascade_lmatch_impedance(z_f_eff, f_ghz, best["topology_code"], e24_s, e24_p)
            e24_sweep.append(round(_mag_to_db(abs(_z_to_gamma(z_m, z0))), 3))
    else:
        e24_s11_f0 = matched_s11_db_f0
        e24_vswr_f0 = matched_vswr_f0
        e24_sweep = list(matched_s11_sweep)
    if e24_s["type"] == "L":
        e24_l_nh = e24_s["value"]
        e24_c_pf = e24_p["value"] if e24_p["type"] == "C" else 0.0
    else:
        e24_c_pf = e24_s["value"]
        e24_l_nh = e24_p["value"] if e24_p["type"] == "L" else 0.0

    smith_traj = _build_smith_trajectory(
        z_load=z_eff,
        z0=z0,
        topology_code=best["topology_code"],
        x_series=best["x_series"],
        b_shunt=best["b_shunt"],
        series_comp=s_comp,
        shunt_comp=p_comp,
    )

    return {
        "needed": bool(min_s11_db > -18.0),
        "topology": best["topology"],
        "topology_code": best["topology_code"],
        "series_component": {"type": s_comp["type"], "value": round(s_comp["value"], 3), "unit": s_comp["unit"]},
        "shunt_component": {"type": p_comp["type"], "value": round(p_comp["value"], 3), "unit": p_comp["unit"]},
        "l_nh": round(l_nh, 3),
        "c_pf": round(c_pf, 3),
        "q_factor": round(best["q_factor"], 3),
        "matched_s11_db_at_f0": round(matched_s11_db_f0, 3),
        "matched_s11_display": format_matched_s11_display(matched_s11_db_f0),
        "matched_vswr_at_f0": round(matched_vswr_f0, 3),
        "e24_series_component": {"type": e24_s["type"], "value": e24_s["value"], "unit": e24_s["unit"]},
        "e24_shunt_component": {"type": e24_p["type"], "value": e24_p["value"], "unit": e24_p["unit"]},
        "e24_l_nh": round(e24_l_nh, 6),
        "e24_c_pf": round(e24_c_pf, 6),
        "e24_matched_s11_db_at_f0": round(e24_s11_f0, 3),
        "e24_matched_s11_display": format_matched_s11_display(e24_s11_f0),
        "e24_matched_vswr_at_f0": round(e24_vswr_f0, 3),
        "e24_matched_s11_db_sweep": e24_sweep,
        "smith_trajectory": smith_traj,
        "matched_s11_db_sweep": matched_s11_sweep,
    }


def analyze_touchstone(text: str, filename: str = "upload.s1p") -> dict[str, Any]:
    """Analyze a Touchstone v1.0 (.s1p/.s2p/.s4p) file and synthesize an exact L-section network.

    Return dictionary conforms to ``studio_contract.json`` while adding 4-port MIMO KPIs
    (S31/S41 isolation, N-port ECC, Diversity Gain, and pairwise ``mimo_pairs``).
    """
    parsed = parse_touchstone(text, filename=filename)
    freqs_ghz: list[float] = parsed["freqs_ghz"]
    s11: list[complex] = parsed["s11"]
    s21: list[complex] | None = parsed["s21"]
    s31: list[complex] | None = parsed["s31"]
    s41: list[complex] | None = parsed["s41"]
    s_matrix: list[list[list[complex]]] = parsed["s_matrix"]
    z0: float = parsed["z0_ohm"]
    n_ports: int = parsed["n_ports"]

    s11_db = [_mag_to_db(abs(g)) for g in s11]
    vswr = [_gamma_to_vswr(g) for g in s11]
    z_sweep = [_gamma_to_z(g, z0) for g in s11]

    idx_f0 = min(range(len(s11_db)), key=lambda i: s11_db[i])
    f0_ghz = freqs_ghz[idx_f0]
    min_s11_db = s11_db[idx_f0]
    vswr_at_f0 = vswr[idx_f0]
    gamma_f0 = s11[idx_f0]
    z_f0 = z_sweep[idx_f0]

    bw_10db_mhz, bw_10db_pct = _compute_bw_10db(freqs_ghz, s11_db, idx_f0)

    # Multi-port MIMO metrics (2-port and 4-port)
    s21_db_list: list[float] | None = None
    s31_db_list: list[float] | None = None
    s41_db_list: list[float] | None = None
    ecc_12_sweep: list[float] | None = None
    dg_12_db_sweep: list[float] | None = None
    ecc_13_sweep: list[float] | None = None
    ecc_14_sweep: list[float] | None = None

    min_s21_db: float | None = None
    min_s31_db: float | None = None
    min_s41_db: float | None = None
    isolation_at_f0_db: float | None = None
    isolation_31_at_f0_db: float | None = None
    isolation_41_at_f0_db: float | None = None
    worst_isolation_at_f0_db: float | None = None
    ecc_at_f0: float | None = None
    dg_at_f0_db: float | None = None
    max_ecc_at_f0: float | None = None
    min_dg_at_f0_db: float | None = None
    mimo_pairs: list[dict[str, Any]] = []

    if n_ports >= 2 and s21 is not None:
        s21_db_list = [round(_mag_to_db(abs(val)), 3) for val in s21]
        min_s21_db = round(min(s21_db_list), 3)
        isolation_at_f0_db = round(-_mag_to_db(abs(s21[idx_f0])), 3)

        ecc_12_raw = [_compute_ecc_nport(mat, 0, 1) for mat in s_matrix]
        ecc_12_sweep = [round(e, 5) for e in ecc_12_raw]
        dg_12_db_sweep = [round(_compute_dg_db(e), 4) for e in ecc_12_raw]

        ecc_at_f0 = round(ecc_12_raw[idx_f0], 5)
        dg_at_f0_db = round(_compute_dg_db(ecc_12_raw[idx_f0]), 4)

        mimo_pairs.append(
            {
                "pair": "1-2",
                "isolation_db": isolation_at_f0_db,
                "ecc": ecc_at_f0,
                "dg_db": dg_at_f0_db,
            }
        )

        if n_ports == 4 and s31 is not None and s41 is not None:
            s31_db_list = [round(_mag_to_db(abs(val)), 3) for val in s31]
            s41_db_list = [round(_mag_to_db(abs(val)), 3) for val in s41]
            min_s31_db = round(min(s31_db_list), 3)
            min_s41_db = round(min(s41_db_list), 3)
            isolation_31_at_f0_db = round(-_mag_to_db(abs(s31[idx_f0])), 3)
            isolation_41_at_f0_db = round(-_mag_to_db(abs(s41[idx_f0])), 3)

            ecc_13_raw = [_compute_ecc_nport(mat, 0, 2) for mat in s_matrix]
            ecc_14_raw = [_compute_ecc_nport(mat, 0, 3) for mat in s_matrix]
            ecc_13_sweep = [round(e, 5) for e in ecc_13_raw]
            ecc_14_sweep = [round(e, 5) for e in ecc_14_raw]

            ecc_13_f0 = round(ecc_13_raw[idx_f0], 5)
            dg_13_f0 = round(_compute_dg_db(ecc_13_raw[idx_f0]), 4)
            ecc_14_f0 = round(ecc_14_raw[idx_f0], 5)
            dg_14_f0 = round(_compute_dg_db(ecc_14_raw[idx_f0]), 4)

            mimo_pairs.append(
                {
                    "pair": "1-3",
                    "isolation_db": isolation_31_at_f0_db,
                    "ecc": ecc_13_f0,
                    "dg_db": dg_13_f0,
                }
            )
            mimo_pairs.append(
                {
                    "pair": "1-4",
                    "isolation_db": isolation_41_at_f0_db,
                    "ecc": ecc_14_f0,
                    "dg_db": dg_14_f0,
                }
            )

        worst_isolation_at_f0_db = round(min(p["isolation_db"] for p in mimo_pairs), 3)
        max_ecc_at_f0 = round(max(p["ecc"] for p in mimo_pairs), 5)
        min_dg_at_f0_db = round(min(p["dg_db"] for p in mimo_pairs), 4)

    l_match = _solve_l_match(
        z_load=z_f0,
        f0_ghz=f0_ghz,
        z0=z0,
        freqs_ghz=freqs_ghz,
        z_sweep=z_sweep,
        min_s11_db=min_s11_db,
    )

    smith_raw = [
        {
            "f_ghz": round(f_val, 9) if f_val >= 1e-6 else float(f_val),
            "re": round(g_val.real, 5),
            "im": round(g_val.imag, 5),
            "z_re": round(z_val.real, 3),
            "z_im": round(z_val.imag, 3),
            "s11_db": round(s_db, 3),
            "vswr": round(v_val, 3),
        }
        for f_val, g_val, z_val, s_db, v_val in zip(freqs_ghz, s11, z_sweep, s11_db, vswr)
    ]

    # Actionable RF lab matching advice
    advice: list[str] = []
    if min_s11_db > -10.0:
        advice.append(
            f"Unmatched return loss at {f0_ghz:.3f} GHz is {min_s11_db:.2f} dB (VSWR {vswr_at_f0:.2f}:1), "
            f"which fails the standard -10 dB (VSWR <= 2.0) threshold; impedance matching is required."
        )
    elif min_s11_db > -15.0:
        advice.append(
            f"Antenna meets -10 dB at {f0_ghz:.3f} GHz ({min_s11_db:.2f} dB, BW {bw_10db_mhz:.1f} MHz), "
            f"and an L-section network can further tighten the match to {l_match['matched_s11_display']}."
        )
    else:
        advice.append(
            f"Port 1 is well-matched at {f0_ghz:.3f} GHz ({min_s11_db:.2f} dB, VSWR {vswr_at_f0:.2f}:1)."
        )

    sign_x = "+" if z_f0.imag >= 0 else "-"
    react_desc = "inductive" if z_f0.imag > 1.0 else ("capacitive" if z_f0.imag < -1.0 else "nearly purely resistive")
    cmp_sym = "<" if z_f0.real < z0 else ">"
    advice.append(
        f"Measured load impedance at f0 is Z_in = {z_f0.real:.2f} {sign_x} j{abs(z_f0.imag):.2f} Ω "
        f"({react_desc}, R_L {cmp_sym} {z0:.0f} Ω)."
    )

    if l_match["l_nh"] > 0.0 and l_match["c_pf"] > 0.0:
        sc = l_match["series_component"]
        pc = l_match["shunt_component"]
        advice.append(
            f"Recommended L-match ({l_match['topology']}): place Series {sc['type']} = {sc['value']:.2f} {sc['unit']} "
            f"and Shunt {pc['type']} = {pc['value']:.2f} {pc['unit']} (loaded Q = {l_match['q_factor']:.2f}), "
            f"giving an ideal S11(f0) of {l_match['matched_s11_display']} (VSWR {l_match['matched_vswr_at_f0']:.2f}:1)."
        )
        e24s = l_match["e24_series_component"]
        e24p = l_match["e24_shunt_component"]
        advice.append(
            f"Nearest E24 standard SMD values: Series {e24s['type']} = {e24s['value']:g} {e24s['unit']}, "
            f"Shunt {e24p['type']} = {e24p['value']:g} {e24p['unit']} -> realistic matched S11(f0) = "
            f"{l_match['e24_matched_s11_db_at_f0']:.1f} dB (VSWR {l_match['e24_matched_vswr_at_f0']:.2f}:1) "
            f"before component tolerance and parasitics."
        )
        advice.append(
            f"Use high-Q 0402/0603 RF SMD components (SRF > {max(2.5 * f0_ghz, 6.0):.1f} GHz) placed within "
            f"lambda/20 of the antenna feed point to minimize parasitic phase shift."
        )

    if n_ports == 2 and isolation_at_f0_db is not None and ecc_at_f0 is not None and dg_at_f0_db is not None:
        iso_status = "strong (> 15 dB)" if isolation_at_f0_db >= 15.0 else "marginal (< 15 dB — consider neutralization line or DGS)"
        ecc_status = "excellent (< 0.05)" if ecc_at_f0 < 0.05 else ("acceptable (< 0.5)" if ecc_at_f0 < 0.5 else "high (>= 0.5)")
        advice.append(
            f"2-Port MIMO Isolation at {f0_ghz:.3f} GHz is {isolation_at_f0_db:.2f} dB ({iso_status}), "
            f"S-parameter ECC = {ecc_at_f0:.4f} ({ecc_status}), and Diversity Gain DG = {dg_at_f0_db:.3f} dB."
        )
    elif (
        n_ports == 4
        and worst_isolation_at_f0_db is not None
        and max_ecc_at_f0 is not None
        and min_dg_at_f0_db is not None
    ):
        iso_status = "strong (>= 18 dB)" if worst_isolation_at_f0_db >= 18.0 else (
            "acceptable (>= 15 dB)" if worst_isolation_at_f0_db >= 15.0 else "tight (< 15 dB — consider DGS or decoupling stub)"
        )
        ecc_status = "excellent (< 0.05)" if max_ecc_at_f0 < 0.05 else (
            "acceptable (< 0.5)" if max_ecc_at_f0 < 0.5 else "high (>= 0.5)"
        )
        advice.append(
            f"4-Port MIMO Isolations at {f0_ghz:.3f} GHz: S21 = {isolation_at_f0_db:.2f} dB, "
            f"S31 = {isolation_31_at_f0_db:.2f} dB, S41 = {isolation_41_at_f0_db:.2f} dB "
            f"(worst {worst_isolation_at_f0_db:.2f} dB, {iso_status}); "
            f"max ECC = {max_ecc_at_f0:.5f} ({ecc_status}), min Diversity Gain = {min_dg_at_f0_db:.3f} dB."
        )

    # Summary Markdown
    md_lines = [
        f"### RF Touchstone Analysis — `{parsed['filename']}`",
        "",
        f"- **Resonant Frequency ($f_0$):** `{f0_ghz:.4f} GHz`",
        f"- **Min $|S_{{11}}|$:** `{min_s11_db:.2f} dB` (VSWR `{vswr_at_f0:.2f}:1`)",
        f"- **$-10\\text{{ dB}}$ Bandwidth:** `{bw_10db_mhz:.1f} MHz` (`{bw_10db_pct:.2f}%`)",
        f"- **Input Impedance $Z_{{\\text{{in}}}}(f_0)$:** `{z_f0.real:.2f} {sign_x} j{abs(z_f0.imag):.2f} Ω` ($Z_0 = {z0:.0f}\\,\\Omega$)",
    ]
    if n_ports == 2 and isolation_at_f0_db is not None and ecc_at_f0 is not None and dg_at_f0_db is not None:
        md_lines.append(
            f"- **2-Port Isolation / ECC / DG:** `{isolation_at_f0_db:.2f} dB` / `ECC = {ecc_at_f0:.5f}` / `DG = {dg_at_f0_db:.3f} dB`"
        )
    elif n_ports == 4 and worst_isolation_at_f0_db is not None and max_ecc_at_f0 is not None and min_dg_at_f0_db is not None:
        md_lines.append(
            f"- **4-Port Isolations at $f_0$:** `S21: {isolation_at_f0_db:.2f} dB`, `S31: {isolation_31_at_f0_db:.2f} dB`, `S41: {isolation_41_at_f0_db:.2f} dB` (worst `{worst_isolation_at_f0_db:.2f} dB`)"
        )
        md_lines.append(
            f"- **4-Port MIMO ECC / Diversity Gain:** `max ECC = {max_ecc_at_f0:.5f}` / `min DG = {min_dg_at_f0_db:.3f} dB`"
        )

    md_lines.extend(
        [
            "",
            "#### L-Section Matching Network",
            f"- **Topology:** {l_match['topology']}",
            f"- **Components:** `L = {l_match['l_nh']:.3f} nH`, `C = {l_match['c_pf']:.3f} pF` ($Q = {l_match['q_factor']:.2f}$)",
            f"- **Matched Performance at $f_0$ (ideal):** `$|S_{{11}}|$ {l_match['matched_s11_display']}` (VSWR `{l_match['matched_vswr_at_f0']:.2f}:1`)",
            f"- **Nearest E24 SMD:** `L = {l_match['e24_l_nh']:g} nH`, `C = {l_match['e24_c_pf']:g} pF` -> realistic `$|S_{{11}}|$ = {l_match['e24_matched_s11_db_at_f0']:.1f} dB` (VSWR `{l_match['e24_matched_vswr_at_f0']:.2f}:1`)",
        ]
    )

    kpis = {
        "f0_ghz": round(f0_ghz, 9) if f0_ghz >= 1e-6 else float(f0_ghz),
        "min_s11_db": round(min_s11_db, 3),
        "vswr_at_f0": round(vswr_at_f0, 3),
        "bw_10db_mhz": round(bw_10db_mhz, 2),
        "bw_10db_pct": round(bw_10db_pct, 3),
        "z_in_real_ohm": round(z_f0.real, 3),
        "z_in_imag_ohm": round(z_f0.imag, 3),
        "gamma_real": round(gamma_f0.real, 5),
        "gamma_imag": round(gamma_f0.imag, 5),
        "min_s21_db": min_s21_db,
        "min_s31_db": min_s31_db,
        "min_s41_db": min_s41_db,
        "isolation_at_f0_db": isolation_at_f0_db,
        "isolation_31_at_f0_db": isolation_31_at_f0_db,
        "isolation_41_at_f0_db": isolation_41_at_f0_db,
        "worst_isolation_at_f0_db": worst_isolation_at_f0_db,
        "ecc_at_f0": ecc_at_f0,
        "dg_at_f0_db": dg_at_f0_db,
        "max_ecc_at_f0": max_ecc_at_f0,
        "min_dg_at_f0_db": min_dg_at_f0_db,
        "mimo_pairs": mimo_pairs,
    }

    return {
        "analysis_id": uuid.uuid4().hex[:12],
        "filename": parsed["filename"],
        "n_ports": n_ports,
        "z0_ohm": z0,
        "kpis": kpis,
        "l_match": l_match,
        "sweeps": {
            "freqs_ghz": [round(f, 9) if f >= 1e-6 else float(f) for f in freqs_ghz],
            "s11_db": [round(v, 3) for v in s11_db],
            "vswr": [round(v, 3) for v in vswr],
            "s21_db": s21_db_list,
            "s31_db": s31_db_list,
            "s41_db": s41_db_list,
            "ecc_12": ecc_12_sweep,
            "dg_12_db": dg_12_db_sweep,
            "ecc_13": ecc_13_sweep,
            "ecc_14": ecc_14_sweep,
            "smith_raw": smith_raw,
        },
        "matching_advice": advice,
        "summary_markdown": "\n".join(md_lines),
    }
