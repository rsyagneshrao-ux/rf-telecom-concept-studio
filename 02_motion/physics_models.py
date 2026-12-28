"""Pure-NumPy RF physics models and parameter resolution for all 7 motion engines."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

C0 = 2.99792458e8  # Speed of light in vacuum (m/s)


def extract_param_map(concept: dict[str, Any]) -> tuple[dict[str, float], list[dict[str, Any]]]:
    """Extract parameter values by name and return ordered interactive sliders."""
    params = concept.get("physical_parameters", [])
    by_name: dict[str, float] = {}
    sliders: list[dict[str, Any]] = []
    for p in params:
        by_name[p["name"]] = float(p["default"])
        if p.get("interactive_slider", False):
            sliders.append(p)
    return by_name, sliders


def resolve_param(
    by_name: dict[str, float],
    sliders: list[dict[str, Any]],
    candidate_names: tuple[str, ...],
    fallback_idx: int,
    default_val: float,
) -> float:
    """Resolve a parameter by candidate names, falling back to interactive slider index."""
    for name in candidate_names:
        if name in by_name:
            return float(by_name[name])
    if 0 <= fallback_idx < len(sliders):
        return float(sliders[fallback_idx]["default"])
    return float(default_val)


def compute_standing_wave_state(
    concept: dict[str, Any], t_norm: float
) -> dict[str, Any]:
    """Compute standing wave spatial arrays, phasor state, and RF telemetry."""
    by_name, sliders = extract_param_map(concept)
    gamma_mag = float(
        np.clip(
            resolve_param(by_name, sliders, ("gamma_mag", "reflection_mag", "rho"), 0, 0.55),
            0.0,
            0.98,
        )
    )
    freq_ghz = max(
        0.1,
        resolve_param(by_name, sliders, ("frequency_ghz", "freq_ghz", "f_ghz"), 1, 2.4),
    )
    gamma_phase_deg = resolve_param(
        by_name, sliders, ("gamma_phase_deg", "phase_deg", "theta_gamma"), 2, 0.0
    )
    z0_ohm = max(1.0, float(by_name.get("z0_ohm", 50.0)))
    eps_r = max(1.0, float(by_name.get("eps_r", 2.2)))

    theta_g = math.radians(gamma_phase_deg)
    omega_t = 2.0 * math.pi * t_norm
    # Position along line: z in [-1.5*lambda, 0], load at z = 0
    n_pts = 400
    z_lam = np.linspace(-1.5, 0.0, n_pts)
    beta_z = 2.0 * math.pi * z_lam  # since beta * z = (2*pi/lam) * (z_lam * lam)

    # Instantaneous real-time waves (V0+ = 1.0 V normalized)
    v_plus = np.cos(omega_t - beta_z)
    v_minus = gamma_mag * np.cos(omega_t + beta_z + theta_g)
    v_total = v_plus + v_minus
    envelope = np.sqrt(1.0 + gamma_mag**2 + 2.0 * gamma_mag * np.cos(2.0 * beta_z + theta_g))

    # Locate nearest V_max and V_min in [-1.25, -0.05] for clean bracket annotation
    # Max occurs where 2*beta*z + theta_g = -2*pi*m -> z_lam = (-theta_g - 2*pi*m) / (4*pi)
    z_max_candidates = [(-theta_g - 2.0 * math.pi * m) / (4.0 * math.pi) for m in range(-2, 5)]
    z_max_candidates = [z for z in z_max_candidates if -1.4 <= z <= -0.05]
    z_vmax = max(z_max_candidates) if z_max_candidates else -0.5
    z_vmin = z_vmax - 0.25 if z_vmax - 0.25 >= -1.45 else z_vmax + 0.25

    vswr = (1.0 + gamma_mag) / max(1e-6, 1.0 - gamma_mag)
    rl_db = -20.0 * math.log10(max(1e-6, gamma_mag)) if gamma_mag > 1e-6 else 99.9
    ml_db = -10.0 * math.log10(max(1e-6, 1.0 - gamma_mag**2))
    lam_mm = (C0 / (freq_ghz * 1e9 * math.sqrt(eps_r))) * 1e3
    p_refl_pct = (gamma_mag**2) * 100.0
    p_deliv_pct = 100.0 - p_refl_pct

    # Load impedance Z_L = Z_0 * (1 + Gamma) / (1 - Gamma)
    gamma_c = complex(gamma_mag * math.cos(theta_g), gamma_mag * math.sin(theta_g))
    zl_c = z0_ohm * (1.0 + gamma_c) / (1.0 - gamma_c) if abs(1.0 - gamma_c) > 1e-6 else complex(9999.0, 0.0)

    return {
        "gamma_mag": gamma_mag,
        "freq_ghz": freq_ghz,
        "gamma_phase_deg": gamma_phase_deg,
        "theta_g": theta_g,
        "z0_ohm": z0_ohm,
        "eps_r": eps_r,
        "z_lam": z_lam,
        "v_plus": v_plus,
        "v_minus": v_minus,
        "v_total": v_total,
        "envelope": envelope,
        "z_vmax": z_vmax,
        "z_vmin": z_vmin,
        "v_max": 1.0 + gamma_mag,
        "v_min": 1.0 - gamma_mag,
        "vswr": vswr,
        "rl_db": rl_db,
        "ml_db": ml_db,
        "lam_mm": lam_mm,
        "p_refl_pct": p_refl_pct,
        "p_deliv_pct": p_deliv_pct,
        "gamma_c": gamma_c,
        "zl_c": zl_c,
        "omega_t": omega_t,
    }


def compute_waveguide_te10_state(
    concept: dict[str, Any], t_norm: float
) -> dict[str, Any]:
    """Compute TE10 rectangular waveguide field, cutoff status, and dispersion metrics."""
    by_name, sliders = extract_param_map(concept)
    freq_ghz = max(0.5, resolve_param(by_name, sliders, ("frequency_ghz", "freq_ghz"), 0, 10.0))
    width_a_mm = max(5.0, resolve_param(by_name, sliders, ("width_a_mm", "a_mm", "width_mm"), 1, 22.86))
    eps_r = max(1.0, resolve_param(by_name, sliders, ("eps_r", "dielectric_eps_r"), 2, 1.0))

    a_m = width_a_mm * 1e-3
    f_hz = freq_ghz * 1e9
    fc_hz = C0 / (2.0 * a_m * math.sqrt(eps_r))
    fc_ghz = fc_hz / 1e9
    propagating = freq_ghz > fc_ghz

    omega_t = 2.0 * math.pi * t_norm
    nx, nz = 120, 220
    x_norm = np.linspace(0.0, 1.0, nx)
    z_m = np.linspace(0.0, 0.12, nz)  # 120 mm waveguide section
    X, Z = np.meshgrid(x_norm, z_m, indexing="ij")
    transverse = np.sin(math.pi * X)

    if propagating:
        ratio = fc_hz / f_hz
        root = math.sqrt(max(1e-9, 1.0 - ratio**2))
        k0 = 2.0 * math.pi * f_hz * math.sqrt(eps_r) / C0
        beta = k0 * root
        lambda_g_mm = (2.0 * math.pi / beta) * 1e3
        vp_over_c = 1.0 / (math.sqrt(eps_r) * root)
        vg_over_c = root / math.sqrt(eps_r)
        z_te = (376.73 / math.sqrt(eps_r)) / root
        ey_2d = transverse * np.cos(omega_t - beta * Z)
        alpha_np_m = 0.0
    else:
        ratio = f_hz / fc_hz
        k_c = math.pi / a_m
        alpha_np_m = k_c * math.sqrt(max(1e-9, 1.0 - ratio**2))
        lambda_g_mm = float("inf")
        vp_over_c = float("inf")
        vg_over_c = 0.0
        z_te = 0.0
        ey_2d = transverse * np.exp(-alpha_np_m * Z) * math.cos(omega_t)

    return {
        "freq_ghz": freq_ghz,
        "width_a_mm": width_a_mm,
        "eps_r": eps_r,
        "fc_ghz": fc_ghz,
        "propagating": propagating,
        "lambda_g_mm": lambda_g_mm,
        "vp_over_c": vp_over_c,
        "vg_over_c": vg_over_c,
        "z_te": z_te,
        "alpha_np_m": alpha_np_m,
        "x_norm": x_norm,
        "z_mm": z_m * 1e3,
        "ey_2d": ey_2d,
        "transverse_1d": np.sin(math.pi * x_norm),
        "omega_t": omega_t,
    }


def compute_smith_stub_state(
    concept: dict[str, Any], t_norm: float
) -> dict[str, Any]:
    """Compute normalized load, admittance, stub matching rotation, and susceptance arc."""
    by_name, sliders = extract_param_map(concept)
    r_norm = max(0.05, resolve_param(by_name, sliders, ("r_norm", "r_l", "rl_norm"), 0, 1.6))
    x_norm = resolve_param(by_name, sliders, ("x_norm", "x_l", "xl_norm"), 1, 1.2)
    freq_ghz = max(0.1, resolve_param(by_name, sliders, ("frequency_ghz", "freq_ghz"), 2, 2.4))

    z_l = complex(r_norm, x_norm)
    gamma_l = (z_l - 1.0) / (z_l + 1.0)
    gamma_mag = abs(gamma_l)
    vswr = (1.0 + gamma_mag) / max(1e-6, 1.0 - gamma_mag)
    y_l = 1.0 / z_l
    gamma_y = -gamma_l  # Admittance point on Smith chart is opposite z_L

    # Solve g = 1 circle intersection on constant |Gamma| circle:
    # For y = 1 + j*b, Gamma = -j*b / (2 + j*b) => |Gamma| = |b| / sqrt(4 + b^2)
    # => |b| = 2*|Gamma| / sqrt(1 - |Gamma|^2)
    b_mag = (2.0 * gamma_mag) / math.sqrt(max(1e-6, 1.0 - gamma_mag**2))
    # First solution y_1 = 1 + j*b_mag (capacitive)
    y_match = complex(1.0, b_mag)
    gamma_g1 = (1.0 - y_match) / (1.0 + y_match)  # in Z-chart convention, y -> (1-y)/(1+y)

    # Rotation angle toward generator (clockwise on Smith chart: decreasing angle)
    ang_y = math.atan2(gamma_y.imag, gamma_y.real)
    ang_g1 = math.atan2(gamma_g1.imag, gamma_g1.real)
    cw_delta = (ang_y - ang_g1) % (2.0 * math.pi)
    d_lambda = cw_delta / (4.0 * math.pi)
    # Open shunt stub length to provide -j*b_mag: tan(beta*l) = -b_mag
    beta_l = math.atan(-b_mag) % math.pi
    l_stub_lambda = beta_l / (2.0 * math.pi)

    return {
        "r_norm": r_norm,
        "x_norm": x_norm,
        "freq_ghz": freq_ghz,
        "z_l": z_l,
        "y_l": y_l,
        "gamma_l": gamma_l,
        "gamma_y": gamma_y,
        "gamma_g1": gamma_g1,
        "gamma_mag": gamma_mag,
        "vswr": vswr,
        "b_stub": -b_mag,
        "d_lambda": d_lambda,
        "l_stub_lambda": l_stub_lambda,
        "cw_delta": cw_delta,
        "ang_y": ang_y,
        "t_norm": t_norm,
    }


def compute_phased_array_state(
    concept: dict[str, Any], t_norm: float
) -> dict[str, Any]:
    """Compute ULA 2D radiating interference field and polar array factor."""
    by_name, sliders = extract_param_map(concept)
    steer_deg = float(
        np.clip(
            resolve_param(by_name, sliders, ("steer_angle_deg", "theta0_deg", "scan_angle_deg"), 0, 25.0),
            -60.0,
            60.0,
        )
    )
    d_lam = float(
        np.clip(
            resolve_param(by_name, sliders, ("element_spacing_lambda", "d_lambda", "spacing_lambda"), 1, 0.5),
            0.2,
            1.2,
        )
    )
    n_elem = int(
        round(
            np.clip(
                resolve_param(by_name, sliders, ("num_elements", "n_elements", "elements"), 2, 8),
                2,
                16,
            )
        )
    )

    theta0 = math.radians(steer_deg)
    delta_phi = -2.0 * math.pi * d_lam * math.sin(theta0)
    omega_t = 2.0 * math.pi * t_norm

    # Polar AF(theta) for theta in [-pi/2, pi/2]
    theta = np.linspace(-math.pi / 2.0, math.pi / 2.0, 361)
    psi = 2.0 * math.pi * d_lam * np.sin(theta) + delta_phi
    denom = np.sin(psi / 2.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        af = np.where(np.abs(denom) < 1e-6, 1.0, np.abs(np.sin(n_elem * psi / 2.0) / (n_elem * denom)))

    # Grating lobe threshold: d/lambda < 1 / (1 + |sin(theta0)|)
    d_max = 1.0 / (1.0 + abs(math.sin(theta0)))
    grating_lobe = d_lam >= d_max

    # Approximate broadside/steered ULA directivity: D ≈ 2 * N * d/lambda (clipped conservatively)
    directivity_lin = max(1.0, 2.0 * n_elem * min(d_lam, 0.95) * math.cos(theta0))
    directivity_dbi = 10.0 * math.log10(directivity_lin)

    # 2D interference field (x lateral, y forward radiation, in wavelengths)
    gx = np.linspace(-4.5, 4.5, 160)
    gy = np.linspace(0.15, 6.0, 140)
    X, Y = np.meshgrid(gx, gy)
    x_elems = (np.arange(n_elem) - 0.5 * (n_elem - 1)) * d_lam
    field = np.zeros_like(X)
    for idx, xe in enumerate(x_elems):
        r = np.sqrt((X - xe) ** 2 + Y**2)
        phase = omega_t - 2.0 * math.pi * r + idx * delta_phi
        field += np.cos(phase) / np.sqrt(r + 0.35)
    field /= max(1.0, math.sqrt(n_elem))

    return {
        "steer_deg": steer_deg,
        "d_lam": d_lam,
        "n_elem": n_elem,
        "delta_phi_deg": math.degrees(delta_phi),
        "grating_lobe": grating_lobe,
        "d_max": d_max,
        "directivity_dbi": directivity_dbi,
        "theta": theta,
        "af": af,
        "gx": gx,
        "gy": gy,
        "x_elems": x_elems,
        "field": field,
    }


def compute_mimo_dgs_state(
    concept: dict[str, Any], t_norm: float
) -> dict[str, Any]:
    """Compute 2-element 5G MIMO patch surface wave coupling with DGS stopband attenuation."""
    by_name, sliders = extract_param_map(concept)
    dgs_depth_db = float(
        np.clip(resolve_param(by_name, sliders, ("dgs_depth_db", "isolation_boost_db"), 0, 18.0), 0.0, 35.0)
    )
    spacing_lam = float(
        np.clip(resolve_param(by_name, sliders, ("spacing_lambda", "d_lambda"), 1, 0.35), 0.15, 1.0)
    )
    freq_ghz = max(0.5, resolve_param(by_name, sliders, ("frequency_ghz", "freq_ghz"), 2, 3.5))

    # Baseline coupling without DGS worsens as spacing shrinks
    base_s21_db = -10.5 - 16.0 * (spacing_lam - 0.15)
    s21_db = base_s21_db - dgs_depth_db
    s21_lin = 10.0 ** (s21_db / 20.0)
    s11_db = -16.5 - 0.1 * dgs_depth_db
    s11_lin = 10.0 ** (s11_db / 20.0)
    # Approximate ECC from S-parameters (lossless antenna approximation)
    ecc_num = abs(s11_lin * s21_lin * 2.0) ** 2
    ecc_den = max(1e-6, (1.0 - s11_lin**2 - s21_lin**2) ** 2)
    ecc = min(0.5, ecc_num / ecc_den)

    omega_t = 2.0 * math.pi * t_norm
    nx, ny = 180, 100
    x = np.linspace(-1.0, 1.0, nx)
    y = np.linspace(-0.55, 0.55, ny)
    X, Y = np.meshgrid(x, y)

    # Port 1 patch at x = -0.52, Port 2 patch at x = +0.52, DGS slot at x in [-0.08, 0.08]
    r1 = np.sqrt((X + 0.52) ** 2 + Y**2)
    k = 2.0 * math.pi * 2.2 * (freq_ghz / 3.5)
    atten = np.where(X > 0.0, 10.0 ** (-dgs_depth_db / 28.0) * np.exp(-1.5 * X), 1.0)
    # Smooth transition across DGS slot at x=0
    sig = 1.0 / (1.0 + np.exp(-28.0 * X))
    dgs_factor = (1.0 - sig) + sig * (10.0 ** (-dgs_depth_db / 28.0))
    field = np.cos(omega_t - k * r1) * np.exp(-1.1 * r1) * dgs_factor

    return {
        "dgs_depth_db": dgs_depth_db,
        "spacing_lam": spacing_lam,
        "freq_ghz": freq_ghz,
        "base_s21_db": base_s21_db,
        "s21_db": s21_db,
        "s11_db": s11_db,
        "ecc": ecc,
        "x": x,
        "y": y,
        "field": field,
        "omega_t": omega_t,
    }


def compute_gpr_monocycle_state(
    concept: dict[str, Any], t_norm: float
) -> dict[str, Any]:
    """Compute Gaussian monocycle pulse propagation into soil and target reflection echo."""
    by_name, sliders = extract_param_map(concept)
    soil_eps_r = float(
        np.clip(resolve_param(by_name, sliders, ("soil_eps_r", "eps_r"), 0, 9.0), 1.0, 30.0)
    )
    target_depth_m = float(
        np.clip(resolve_param(by_name, sliders, ("target_depth_m", "depth_m"), 1, 1.2), 0.2, 4.0)
    )
    center_freq_ghz = float(
        np.clip(resolve_param(by_name, sliders, ("center_freq_ghz", "frequency_ghz"), 2, 0.8), 0.1, 3.0)
    )

    v_soil = C0 / math.sqrt(soil_eps_r)
    t_2way_ns = (2.0 * target_depth_m / v_soil) * 1e9
    # Pulse width sigma inversely proportional to center freq
    sigma_z = max(0.06, 0.18 * (0.8 / center_freq_ghz) / math.sqrt(soil_eps_r / 4.0))

    # Animate pulse going down (t_norm 0..0.5) and reflecting back up (t_norm 0.5..1.0)
    depth_axis = np.linspace(0.0, max(2.2, target_depth_m * 1.45), 320)
    total_path = 2.0 * target_depth_m
    s = t_norm * total_path
    if s <= target_depth_m:
        z_pulse = s
        amp = 1.0
        direction = 1.0
    else:
        z_pulse = 2.0 * target_depth_m - s
        amp = -0.72  # Phase-inverted target echo
        direction = -1.0

    arg = (depth_axis - z_pulse) / sigma_z
    # First-derivative Gaussian monocycle
    wave_1d = amp * direction * (-2.0 * arg) * np.exp(-(arg**2)) * 1.16

    # Also build A-scan trace versus time (ns)
    t_ns_max = max(30.0, t_2way_ns * 1.5)
    t_ns = np.linspace(0.0, t_ns_max, 320)
    sigma_t = max(0.3, 0.45 / center_freq_ghz)
    tx_arg = (t_ns - 2.0) / sigma_t
    rx_arg = (t_ns - (2.0 + t_2way_ns)) / sigma_t
    a_scan = (-2.0 * tx_arg * np.exp(-(tx_arg**2)) * 1.16) + (
        -0.68 * (-2.0 * rx_arg * np.exp(-(rx_arg**2)) * 1.16)
    )

    return {
        "soil_eps_r": soil_eps_r,
        "target_depth_m": target_depth_m,
        "center_freq_ghz": center_freq_ghz,
        "v_soil_m_ns": v_soil / 1e9,
        "t_2way_ns": t_2way_ns,
        "z_pulse": z_pulse,
        "direction": direction,
        "depth_axis": depth_axis,
        "wave_1d": wave_1d,
        "t_ns": t_ns,
        "a_scan": a_scan,
        "t_cursor_ns": min(t_ns_max, t_norm * (t_2way_ns + 4.0)),
    }


def compute_generic_rf_state(
    concept: dict[str, Any], t_norm: float
) -> dict[str, Any]:
    """Compute coupled E(z,t) and H(z,t) electromagnetic wave driven by concept sliders."""
    _, sliders = extract_param_map(concept)
    p1 = float(sliders[0]["default"]) if len(sliders) >= 1 else 2.4
    p2 = float(sliders[1]["default"]) if len(sliders) >= 2 else 1.0
    p3 = float(sliders[2]["default"]) if len(sliders) >= 3 else 0.0

    # Derive normalized visual frequency, dielectric/attenuation, and impedance factor
    freq_ghz = max(0.2, p1 if p1 > 0 else 2.4)
    eps_r = max(1.0, min(16.0, p2 if p2 >= 1.0 else 2.2))
    att_db = max(0.0, min(6.0, abs(p3) * 0.05))
    eta = 376.73 / math.sqrt(eps_r)
    lam_mm = (C0 / (freq_ghz * 1e9 * math.sqrt(eps_r))) * 1e3
    vp_over_c = 1.0 / math.sqrt(eps_r)

    z = np.linspace(0.0, 2.5, 360)
    omega_t = 2.0 * math.pi * t_norm
    alpha = att_db * 0.15
    env = np.exp(-alpha * z)
    e_wave = env * np.cos(omega_t - 2.0 * math.pi * z)
    h_wave = 0.72 * env * np.cos(omega_t - 2.0 * math.pi * z - 0.12)

    return {
        "freq_ghz": freq_ghz,
        "eps_r": eps_r,
        "eta_ohm": eta,
        "lam_mm": lam_mm,
        "vp_over_c": vp_over_c,
        "z": z,
        "e_wave": e_wave,
        "h_wave": h_wave,
        "env": env,
        "omega_t": omega_t,
    }
