"""Domain-verified RF & Telecom concept presets and intelligent fallback synthesizer.

Contains six canonical graduate/practitioner-grade RF/telecom concept builders plus
a physics-aware generic synthesizer so arbitrary RF, antenna, microwave, or telecom
topics produce rich, numerically consistent, schema-valid concept payloads offline.
"""

from __future__ import annotations

import math
import re
from typing import Any


def classify_topic(topic: str) -> str:
    """Classify an arbitrary RF/telecom topic string into one of the 7 engine types."""
    t = topic.lower()

    def _has_word(word: str) -> bool:
        return re.search(rf"\b{re.escape(word)}\b", t) is not None

    # Check more specific domain signatures first with word-boundary safety for short tokens
    if (
        _has_word("gpr")
        or any(k in t for k in ("ground penetrating", "monocycle", "subsurface radar", "buried target"))
    ):
        return "gpr_monocycle_pulse"

    if (
        _has_word("dgs")
        or _has_word("mimo")
        or _has_word("n78")
        or any(k in t for k in ("defected ground", "mimo isolation", "mutual coupling"))
    ):
        return "mimo_dgs_isolation"

    if (
        _has_word("ula")
        or any(k in t for k in ("phased array", "beam steering", "beamforming", "array factor", "grating lobe"))
    ):
        return "phased_array_steering"

    if any(k in t for k in ("smith chart", "stub matching", "single-stub", "single stub", "shunt stub", "g=1 circle")):
        return "smith_stub_matching"

    if (
        _has_word("te10")
        or _has_word("te_10")
        or _has_word("wr90")
        or any(k in t for k in ("waveguide", "wr-90", "cutoff frequency", "rectangular guide"))
    ):
        return "waveguide_te10"

    if (
        _has_word("vswr")
        or _has_word("swr")
        or any(
            k in t
            for k in (
                "standing wave",
                "reflection coefficient",
                "return loss",
                "mismatch loss",
                "transmission line",
            )
        )
    ):
        return "standing_wave_tline"

    if (
        _has_word("rhcp")
        or _has_word("lhcp")
        or any(
            k in t
            for k in (
                "circular polarization",
                "circularly polarized",
                "axial ratio",
                "elliptical polarization",
                "lissajous",
                "polarization animation",
            )
        )
    ):
        return "circular_polarization"

    if (
        _has_word("ofdm")
        or _has_word("ifft")
        or any(k in t for k in ("subcarrier", "cyclic prefix", "orthogonal frequency"))
    ):
        return "ofdm_subcarriers"

    if (
        _has_word("doppler")
        or _has_word("fresnel")
        or _has_word("radar")
        or any(k in t for k in ("fresnel zone", "radar range", "doppler shift"))
    ):
        return "radar_doppler_fresnel"

    if (
        _has_word("dipole")
        or any(
            k in t
            for k in (
                "radiation pattern",
                "patch radiation",
                "microstrip patch radiation",
                "antenna radiation",
                "dipole radiation",
                "monopole radiation",
                "e-plane",
                "h-plane",
            )
        )
    ):
        return "dipole_patch_radiation"

    return "generic_rf_wave"


def _build_standing_wave_tline(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Flagship preset: Standing Waves, Reflection Coefficient, and VSWR on a Transmission Line."""
    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "transmission_lines",
        "difficulty_level": "graduate",
        "keywords": [
            "standing waves",
            "reflection coefficient",
            "VSWR",
            "return loss",
            "mismatch loss",
            "transmission line",
            "quarter-wavelength",
        ],
        "intuition": {
            "summary_30s": (
                "When an RF signal travels down a transmission line of characteristic impedance Z_0 "
                "and hits a load Z_L != Z_0, part of the incident electromagnetic wave cannot be absorbed "
                "and bounces back toward the source. The forward wave V^+(z,t) and reflected wave V^-(z,t) "
                "continuously interfere along the line, creating a stationary voltage envelope with fixed "
                "maxima (V_max) and minima (V_min) spaced exactly λ/4 apart. The reflection coefficient "
                "Γ quantifies the complex echo ratio, while VSWR = V_max / V_min measures the standing-wave "
                "ripple severity directly observable on a VNA or slotted line."
            ),
            "physical_analogy": (
                "Picture flicking a heavy jump rope tied to a rigid brick wall (an open/short mismatch) "
                "versus tied to an identical rope extending to infinity (a matched Z_L = Z_0 load). Against "
                "the wall, your outgoing ripple reflects back and locks into stationary crests and dead-still "
                "nodes; against the matched rope, every pulse vanishes smoothly forward with zero bounce and "
                "a flat envelope (VSWR = 1:1)."
            ),
            "key_takeaways": [
                "A lossless line has constant |Γ| everywhere, while the reflection phase rotates by -2βz toward the generator.",
                "VSWR = (1 + |Γ|) / (1 - |Γ|) ranges from 1:1 (perfect match, |Γ| = 0) to ∞:1 (total reflection, |Γ| = 1).",
                "Adjacent voltage maxima (or minima) repeat every λ/2, and the distance from any V_max to the nearest V_min is strictly λ/4.",
                "Return Loss RL = -20 log10|Γ| measures echo suppression in dB, whereas Mismatch Loss ML = -10 log10(1 - |Γ|^2) measures actual transmitted power lost.",
                "Voltage maxima coincide with current minima because the reflected current carries a minus sign relative to reflected voltage.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "A 10 dB Return Loss means 90% of the power is reflected back to the transmitter.",
                    "correction": (
                        "False: RL = 10 dB corresponds to |Γ| = 0.316 and |Γ|^2 = 0.10, meaning only 10% of "
                        "incident power is reflected while 90% is delivered to the load (Mismatch Loss = 0.46 dB)."
                    ),
                },
                {
                    "misconception": "Standing waves mean zero real power is flowing down the transmission line.",
                    "correction": (
                        "Only when |Γ| = 1 (pure short, open, or lossless reactance) is net active power zero. "
                        "For 0 < |Γ| < 1, a partial standing wave still delivers P_del = P_inc (1 - |Γ|^2) to the load."
                    ),
                },
                {
                    "misconception": "Voltage maxima and minima are separated by half a wavelength (λ/2).",
                    "correction": (
                        "Adjacent maxima are separated by λ/2, and adjacent minima are separated by λ/2, "
                        "so the spacing from a voltage maximum to its neighboring voltage minimum is λ/4."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Forward and Reflected Voltage Phasors on a Lossless Line",
                "latex": r"V(z) = V_0^+ e^{-j \beta z} + V_0^- e^{+j \beta z} = V_0^+ \left( e^{-j \beta z} + \Gamma_L e^{+j \beta z} \right)",
                "derivation_notes": (
                    "Solving the lossless telegrapher's Helmholtz equation d^2V/dz^2 + β^2 V = 0 yields two "
                    "counter-propagating traveling waves. Taking z = 0 at the load plane and z < 0 toward the "
                    "generator, the e^{-jβz} term propagates in +z toward the load while e^{+jβz} propagates "
                    "in -z back toward the source."
                ),
                "variables": [
                    {"symbol": "V(z)", "meaning": "Total voltage phasor at position z along the line", "unit": "V"},
                    {"symbol": "V_0^+", "meaning": "Incident forward voltage wave amplitude at z = 0", "unit": "V"},
                    {"symbol": "V_0^-", "meaning": "Reflected backward voltage wave amplitude at z = 0", "unit": "V"},
                    {"symbol": "β", "meaning": "Phase propagation constant (2π / λ)", "unit": "rad/m"},
                    {"symbol": "Γ_L", "meaning": "Complex load voltage reflection coefficient", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "At f = 2.4 GHz on Rogers RT/duroid 5880 (ε_r = 2.2), λ = 84.22 mm and β = 74.60 rad/m; "
                    "with V_0^+ = 1.0 V and Γ_L = 0.55 ∠ 0°, |V(0)| = 1.55 V at the load plane."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Line Current Phasor and Opposite Reflected Polarity",
                "latex": r"I(z) = \frac{V_0^+}{Z_0} \left( e^{-j \beta z} - \Gamma_L e^{+j \beta z} \right)",
                "derivation_notes": (
                    "Applying the telegrapher's relation I(z) = (-1 / jωL) dV/dz with Z_0 = sqrt(L/C) introduces "
                    "a minus sign on the backward-traveling wave. Consequently, whenever voltage waves add "
                    "constructively (V_max), current waves subtract destructively (I_min), shifting current "
                    "antinodes by λ/4 relative to voltage antinodes."
                ),
                "variables": [
                    {"symbol": "I(z)", "meaning": "Total line current phasor at position z", "unit": "A"},
                    {"symbol": "Z_0", "meaning": "Line characteristic impedance", "unit": "Ω"},
                    {"symbol": "Γ_L", "meaning": "Complex load reflection coefficient", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "For Z_0 = 50 Ω, V_0^+ = 1.0 V, and Γ_L = +0.55, the load voltage is 1.55 V (maximum) "
                    "while the load current is (1.0 / 50)(1 - 0.55) = 9.0 mA (minimum), giving Z_L = 1.55 / 0.009 = 172.2 Ω."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Complex Load Reflection Coefficient",
                "latex": r"\Gamma_L = \frac{V_0^-}{V_0^+} = \frac{Z_L - Z_0}{Z_L + Z_0} = |\Gamma_L| e^{j \theta_{\Gamma}}",
                "derivation_notes": (
                    "Enforcing Ohm's boundary condition Z_L = V(0)/I(0) at the load termination z = 0 directly "
                    "relates the wave ratio V_0^-/V_0^+ to the impedance discontinuity. Passive loads satisfy "
                    "|Γ_L| <= 1, mapping the entire right-half impedance plane inside the unit circle of the Smith chart."
                ),
                "variables": [
                    {"symbol": "Γ_L", "meaning": "Complex voltage reflection coefficient at z = 0", "unit": "dimensionless"},
                    {"symbol": "Z_L", "meaning": "Complex load termination impedance", "unit": "Ω"},
                    {"symbol": "Z_0", "meaning": "Transmission line characteristic impedance", "unit": "Ω"},
                    {"symbol": "θ_Γ", "meaning": "Phase angle of the reflection coefficient", "unit": "°"},
                ],
                "typical_value_example": (
                    "With Z_0 = 50 Ω and resistive load Z_L = 172.22 Ω, Γ_L = (172.22 - 50)/(172.22 + 50) = +0.550 ∠ 0°. "
                    "For a standard 100 Ω load on 50 Ω, Γ_L = +0.333 ∠ 0°."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Standing Wave Envelope and VSWR",
                "latex": r"\mathrm{VSWR} = \frac{|V|_{\mathrm{max}}}{|V|_{\mathrm{min}}} = \frac{1 + |\Gamma_L|}{1 - |\Gamma_L|}",
                "derivation_notes": (
                    "Taking the magnitude |V(z)| = |V_0^+| |1 + |Γ_L| e^{j(2βz + θ_Γ)}| shows that the voltage "
                    "amplitude oscillates between a maximum |V_0^+|(1 + |Γ_L|) when 2βz + θ_Γ = 2nπ and a minimum "
                    "|V_0^+|(1 - |Γ_L|) when 2βz + θ_Γ = (2n + 1)π. The ratio of these envelope extremes is the VSWR."
                ),
                "variables": [
                    {"symbol": "VSWR", "meaning": "Voltage Standing Wave Ratio", "unit": "dimensionless"},
                    {"symbol": "|V|_max", "meaning": "Peak standing-wave voltage envelope", "unit": "V"},
                    {"symbol": "|V|_min", "meaning": "Null standing-wave voltage envelope", "unit": "V"},
                    {"symbol": "|Γ_L|", "meaning": "Magnitude of load reflection coefficient", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "At the default |Γ_L| = 0.55, VSWR = (1 + 0.55)/(1 - 0.55) = 3.44:1. "
                    "At the common 2:1 antenna spec threshold, |Γ_L| = 0.333."
                ),
            },
            {
                "id": "eq5",
                "step_number": 5,
                "title": "Return Loss and Mismatch Loss in Decibels",
                "latex": r"\mathrm{RL}_{\mathrm{dB}} = -20 \log_{10} |\Gamma_L|, \quad \mathrm{ML}_{\mathrm{dB}} = -10 \log_{10} \left( 1 - |\Gamma_L|^2 \right)",
                "derivation_notes": (
                    "Time-averaged net power delivered to the load is P_L = (|V_0^+|^2 / 2Z_0)(1 - |Γ_L|^2). "
                    "Return Loss expresses the reflected wave amplitude below the incident wave as a positive dB "
                    "number (equal to -|S11|_dB on a calibrated VNA), while Mismatch Loss expresses the insertion "
                    "penalty incurred by reflected power failing to enter the load."
                ),
                "variables": [
                    {"symbol": "RL_dB", "meaning": "Return Loss (positive dB value)", "unit": "dB"},
                    {"symbol": "ML_dB", "meaning": "Mismatch Loss due to reflection", "unit": "dB"},
                    {"symbol": "|Γ_L|^2", "meaning": "Fraction of incident power reflected", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "For |Γ_L| = 0.55: RL = -20 log10(0.55) = 5.19 dB, reflected power is 30.25%, delivered power "
                    "is 69.75%, and ML = -10 log10(0.6975) = 1.56 dB."
                ),
            },
            {
                "id": "eq6",
                "step_number": 6,
                "title": "Standing-Wave Periodicity and Quarter-Wave Max-to-Min Spacing",
                "latex": r"\Delta z_{\mathrm{max-max}} = \frac{\lambda}{2}, \quad \Delta z_{\mathrm{max-min}} = \frac{\lambda}{4}, \quad \lambda = \frac{c}{f \sqrt{\varepsilon_r}}",
                "derivation_notes": (
                    "Because the interference phase factor e^{j2βz} advances twice as fast as a single traveling "
                    "wave, the envelope |V(z)| repeats every Δz = π/β = λ/2 rather than λ. Shifting by half a "
                    "standing-wave period (λ/4) transforms a voltage maximum into a voltage minimum and inverts "
                    "normalized impedance z_in -> 1/z_L."
                ),
                "variables": [
                    {"symbol": "λ", "meaning": "Guided wavelength along the transmission line", "unit": "m"},
                    {"symbol": "c", "meaning": "Speed of light in vacuum (2.998e8 m/s)", "unit": "m/s"},
                    {"symbol": "f", "meaning": "RF operating frequency", "unit": "Hz"},
                    {"symbol": "ε_r", "meaning": "Effective relative permittivity of the line dielectric", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "At f = 2.4 GHz with ε_r = 2.2, λ = 84.22 mm, so adjacent voltage peaks are spaced by "
                    "λ/2 = 42.11 mm and each V_max to V_min span is λ/4 = 21.05 mm."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "gamma_mag",
                "label": "Reflection Magnitude",
                "symbol": "|Γ|",
                "unit": "dimensionless",
                "min": 0.0,
                "max": 0.98,
                "default": 0.55,
                "step": 0.01,
                "description": "Magnitude of load reflection coefficient |Γ_L| controlling VSWR ripple depth.",
                "interactive_slider": True,
            },
            {
                "name": "frequency_ghz",
                "label": "Operating Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": 0.5,
                "max": 10.0,
                "default": 2.4,
                "step": 0.1,
                "description": "RF carrier frequency setting guided wavelength λ and spatial standing-wave period.",
                "interactive_slider": True,
            },
            {
                "name": "gamma_phase_deg",
                "label": "Reflection Phase",
                "symbol": "θ_Γ",
                "unit": "°",
                "min": -180,
                "max": 180,
                "default": 0,
                "step": 5,
                "description": "Complex reflection phase angle at z = 0 shifting V_max and V_min positions along z.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "Characteristic Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25,
                "max": 100,
                "default": 50,
                "step": 1,
                "description": "Reference characteristic impedance of the uniform transmission line.",
                "interactive_slider": False,
            },
            {
                "name": "eps_r",
                "label": "Effective Permittivity",
                "symbol": "ε_r",
                "unit": "dimensionless",
                "min": 1.0,
                "max": 10.2,
                "default": 2.2,
                "step": 0.1,
                "description": "Effective relative permittivity slowing guided phase velocity v_p = c / sqrt(ε_r).",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "Reference Mapping Between |Γ|, VSWR, Return Loss, Mismatch Loss, and Reflected Power",
            "headers": ["|Γ|", "VSWR", "Return Loss (dB)", "Mismatch Loss (dB)", "Reflected Power (%)", "Engineering Grade"],
            "rows": [
                ["0.000", "1.00:1", "∞ dB", "0.00 dB", "0.0%", "Ideal conjugate match"],
                ["0.100", "1.22:1", "20.00 dB", "0.04 dB", "1.0%", "Precision lab / metrological port"],
                ["0.200", "1.50:1", "13.98 dB", "0.18 dB", "4.0%", "High-performance RF front-end"],
                ["0.316", "1.92:1", "10.00 dB", "0.46 dB", "10.0%", "Standard 10 dB antenna bandwidth"],
                ["0.333", "2.00:1", "9.54 dB", "0.51 dB", "11.1%", "Classic 2:1 VSWR wireless spec"],
                ["0.550", "3.44:1", "5.19 dB", "1.56 dB", "30.3%", "Default demo (severe mismatch)"],
                ["1.000", "∞:1", "0.00 dB", "∞ dB", "100.0%", "Total reflection (open/short)"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Use a Driven Modal Wave Port sized at least 5x trace width horizontally and 4x substrate height vertically so higher-order evanescent modes do not corrupt the extracted Z_0 and S11.",
                "Apply Port De-embedding to shift the reference plane from the SMA launch footprint directly to the DUT load plane z = 0; otherwise electrical line length rotates θ_Γ without changing |Γ|.",
                "Enable broadband adaptive meshing at the highest sweep frequency (or multi-frequency meshing) and verify Port-Only Z_0 converges within ±0.5 Ω of 50 Ω before trusting VSWR curves.",
                "Plot Mag(E) on a longitudinal cross-section over phase (0° to 360°) in HFSS Field Overlays to visually inspect V_max/V_min positions and confirm λ/4 quarter-wave spacing.",
            ],
            "hardware_vna_tips": [
                "Perform a full 1-port SOL (Short-Open-Load) or 2-port SOLT calibration right at the SMA/2.92 mm cable tip using torque-wrenched connectors (8 in-lb for SMA) before measuring S11.",
                "Switch the VNA trace to Time-Domain Reflectometry (TDR) or Gating mode to isolate connector launch discontinuities from the actual load reflection plane.",
                "Always read Return Loss as a positive number (RL = -20 log10|S11| in dB) while noting VNA S11 log-mag displays negative dB; verify VSWR format directly against Smith Chart radius.",
                "Remember cable attenuation 2αL masks a bad load on a long coax run: a 3 dB cable makes an open circuit look like 6 dB Return Loss at the VNA port unless port-extension loss is calibrated.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Measured |S11| oscillates rapidly with frequency ripples (comb-like VSWR pattern)",
                    "likely_cause": "Multiple impedance discontinuities (e.g., bad SMA transition plus mismatched load) forming a Fabry-Perot standing-wave cavity.",
                    "fix": "Compute Δf between adjacent ripple peaks to locate spacing L = c / (2 Δf sqrt(ε_r)), then inspect that physical connector or via transition via TDR.",
                },
                {
                    "symptom": "Smith Chart trace spirals inward with increasing frequency on a short-circuited line",
                    "likely_cause": "Conductor skin-effect and dielectric tanδ attenuation (e^{-2αL}) reducing reflected amplitude along a lossy feed line.",
                    "fix": "De-embed the feed line loss or apply VNA port extension with loss compensation (dB/ns) to recover true load impedance Z_L.",
                },
                {
                    "symptom": "HFSS reports S11 > 0 dB (|Γ| > 1) on a passive transmission line",
                    "likely_cause": "Under-converged mesh, poorly sized wave port touching radiation boundaries, or inaccurate interpolating frequency sweep.",
                    "fix": "Tighten Max Delta S <= 0.01, enforce >= 2 consecutive converged passes, enlarge airbox >= λ/4 from traces, and verify with a Discrete sweep point.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "standing_wave_tline",
            "render_mode": "canvas_2d",
            "title": "Transmission Line Standing Wave & Complex Γ Phasor",
            "subtitle": "Forward V^+, reflected V^-, total standing wave V(z,t), ±|V(z)| envelope, and Smith-plane Γ rotation",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "v_total",
                    "label": "Total Wave V(z,t)",
                    "color_hex": "#2563EB",
                    "description": "Instantaneous superposition V^+(z,t) + V^-(z,t) pulsating inside the stationary envelope.",
                },
                {
                    "id": "v_envelope",
                    "label": "Envelope ±|V(z)|",
                    "color_hex": "#DC2626",
                    "description": "Time-invariant standing-wave bounds highlighting V_max, V_min, and λ/4 spacing.",
                },
                {
                    "id": "v_forward",
                    "label": "Incident Wave V^+(z,t)",
                    "color_hex": "#059669",
                    "description": "Forward-traveling wave propagating from source toward the load plane z = 0.",
                },
                {
                    "id": "v_reflected",
                    "label": "Reflected Wave V^-(z,t)",
                    "color_hex": "#D97706",
                    "description": "Echo wave scaled by |Γ| and phase-shifted by θ_Γ traveling back toward the source.",
                },
            ],
            "readout_metrics": [
                {"key": "gamma_mag", "label": "|Γ|", "unit": "dimensionless", "formula_note": "|(Z_L - Z_0)/(Z_L + Z_0)|"},
                {"key": "vswr", "label": "VSWR", "unit": "dimensionless", "formula_note": "(1 + |Γ|) / (1 - |Γ|)"},
                {"key": "return_loss_db", "label": "Return Loss", "unit": "dB", "formula_note": "-20 log10(|Γ|)"},
                {"key": "mismatch_loss_db", "label": "Mismatch Loss", "unit": "dB", "formula_note": "-10 log10(1 - |Γ|^2)"},
                {"key": "wavelength_mm", "label": "Guided λ", "unit": "mm", "formula_note": "c / (f sqrt(ε_r))"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "RF cycle start (ωt = 0): incident and reflected waves constructively reinforce at V_max locations along the line.",
                    "annotation": "ωt = 0° | Constructive Peak Alignment at V_max",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.25,
                    "caption": "Quarter-cycle (ωt = 90°): voltage passes through quadrature while traveling component carries net active power (1 - |Γ|^2) to Z_L.",
                    "annotation": "ωt = 90° | Quadrature Energy Exchange (V -> I)",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.5,
                    "caption": "Half-cycle (ωt = 180°): total standing wave hits the inverted ±|V(z)| envelope, clearly illustrating V_max, V_min, and λ/4 separation.",
                    "annotation": "ωt = 180° | Full Envelope Touch & λ/4 Max-to-Min Span",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.33,
                    "narration": "Incident wave V^+ propagates right toward load Z_L while reflected wave V^- rebounds left at speed v_p.",
                    "highlight": "Counter-propagating V^+ and V^- waves",
                },
                {
                    "t_start": 0.33,
                    "t_end": 0.67,
                    "narration": "Superposition locks into fixed V_max antinodes and V_min nodes spaced exactly λ/4 apart along the line.",
                    "highlight": "Fixed ±|V(z)| envelope and λ/4 spacing",
                },
                {
                    "t_start": 0.67,
                    "t_end": 1.0,
                    "narration": "In the complex Γ plane, moving toward the generator rotates Γ(z) clockwise along the constant-VSWR circle.",
                    "highlight": "Constant-VSWR circle and Return Loss telemetry",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "A 50 Ω coaxial line terminates in a 150 Ω resistive load. What are Γ_L, VSWR, Return Loss (dB), and percentage of reflected power?",
                "answer": "Γ_L = (150 - 50)/(150 + 50) = +0.50; VSWR = (1 + 0.5)/(1 - 0.5) = 3.00:1; RL = -20 log10(0.5) = 6.02 dB; reflected power = |Γ_L|^2 = 25% (75% delivered).",
                "tags": ["transmission_lines", "vswr", "return_loss"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "What is the exact physical distance between a voltage maximum (V_max) and the nearest voltage minimum (V_min) on a lossless transmission line, and why?",
                "answer": "λ/4 (quarter guided wavelength). The standing-wave interference term depends on 2βz, so a full envelope period is λ/2 and half a period (max to min) is λ/4.",
                "tags": ["standing_waves", "wavelength", "phase"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "How do Return Loss (RL) and Mismatch Loss (ML) differ for an antenna meeting the standard 10 dB Return Loss spec?",
                "answer": "At RL = 10 dB, |Γ| = 0.316 so 10% of power reflects and 90% transmits. Thus RL = 10.0 dB describes reflection suppression, while ML = -10 log10(0.90) = 0.46 dB is the actual insertion power loss.",
                "tags": ["return_loss", "mismatch_loss", "antenna_spec"],
                "difficulty": "applied",
            },
            {
                "id": "Q4",
                "question": "At a position z where the standing-wave voltage reaches V_max, what is happening to the line current I(z) and the local input impedance Z_in(z)?",
                "answer": "Current is at its minimum I_min because reflected current is 180° out of phase with reflected voltage. Local impedance is purely real and maximal: Z_in = Z_0 * VSWR.",
                "tags": ["impedance", "current_nodes", "standing_waves"],
                "difficulty": "core",
            },
            {
                "id": "Q5",
                "question": "Why does a long, lossy coaxial cable attached to an open-circuited antenna make VNA Return Loss appear artificially improved?",
                "answer": "The wave attenuates by αL going out and αL returning, so the VNA measures |Γ_in| = |Γ_L| e^{-2αL}, adding 2 * Loss_dB to the apparent Return Loss. Always calibrate or de-embed the feed cable.",
                "tags": ["vna", "deembedding", "lab_debug"],
                "difficulty": "lab_debug",
            },
            {
                "id": "Q6",
                "question": "In Ansys HFSS, how does shifting a Wave Port reference plane via De-embedding affect |S11| and phase ∠S11 on a lossless 50 Ω microstrip?",
                "answer": "De-embedding by length Δl leaves |S11| (and VSWR) unchanged on a lossless line, while advancing ∠S11 by +2βΔl to remove the phase delay of the feed line.",
                "tags": ["hfss", "deembedding", "s_parameters"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "Γ", "name": "Voltage Reflection Coefficient", "convention": "Complex dimensionless ratio V_0^-/V_0^+ with |Γ| <= 1 for passive loads."},
            {"symbol": "VSWR", "name": "Voltage Standing Wave Ratio", "convention": "Dimensionless ratio >= 1.0, conventionally written as X.XX:1."},
            {"symbol": "dB", "name": "Decibel", "convention": "Logarithmic power ratio 10 log10(P_2/P_1) or voltage ratio 20 log10(|V_2|/|V_1|); always lowercase d, capital B."},
            {"symbol": "Ω", "name": "Ohm", "convention": "SI unit of impedance Z_0 and Z_L; standard RF systems use 50 Ω."},
            {"symbol": "λ", "name": "Guided Wavelength", "convention": "Spatial wavelength along the line λ = c / (f sqrt(ε_r)), reported in m or mm."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "10^9 Hz RF frequency unit; always capital G, capital H, lowercase z."},
        ],
    }


def _build_waveguide_te10(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Preset 2: TE10 Rectangular Waveguide Mode (WR-90)."""
    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "waveguides",
        "difficulty_level": "graduate",
        "keywords": [
            "TE10 mode",
            "rectangular waveguide",
            "WR-90",
            "cutoff frequency",
            "guide wavelength",
            "phase velocity",
            "group velocity",
        ],
        "intuition": {
            "summary_30s": (
                "A hollow metallic rectangular waveguide cannot support a TEM wave because it has only a "
                "single conductor; instead, electromagnetic energy bounces diagonally between the narrow "
                "sidewalls (spaced by broad-wall width a) as a Transverse Electric TE10 mode. Exactly one "
                "half-sinusoid of vertical electric field E_y fits across width a, acting like a sharp "
                "high-pass filter with cutoff frequency f_c = c / (2a sqrt(ε_r)). Above f_c the wave "
                "propagates with low loss and dispersive guide wavelength λ_g > λ_0; below f_c it decays "
                "exponentially as an evanescent field."
            ),
            "physical_analogy": (
                "Imagine two ocean waves crisscrossing diagonally down a concrete canal of width a, bouncing "
                "off the vertical walls. Near cutoff they bounce almost straight side-to-side, making slow "
                "forward progress (low group velocity v_g) even though the crest intersection races along the "
                "wall faster than c (phase velocity v_p > c)."
            ),
            "key_takeaways": [
                "The dominant TE10 mode has the lowest cutoff f_c10 = c / (2a sqrt(ε_r)), completely independent of narrow-wall height b.",
                "Standard WR-90 (a = 22.86 mm, b = 10.16 mm) has f_c10 = 6.56 GHz and TE20 at 13.11 GHz, providing clean single-mode X-band operation across 8.2–12.4 GHz.",
                "Phase velocity v_p exceeds c in air-filled guides, while signal/energy velocity v_g is always strictly below c, obeying v_p * v_g = c^2 / ε_r.",
                "Guide wavelength λ_g = λ / sqrt(1 - (f_c/f)^2) stretches toward infinity as f approaches f_c from above.",
                "Below cutoff (f < f_c), propagation constant γ = α becomes purely real and fields decay exponentially without transporting net active power.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "Because phase velocity v_p > c in a rectangular waveguide, information travels faster than light.",
                    "correction": (
                        "Phase velocity tracks the geometric intersection of oblique wavefronts with the wall and "
                        "carries no modulation; information and power travel at the group velocity v_g = c sqrt(1 - (f_c/f)^2) < c."
                    ),
                },
                {
                    "misconception": "Making narrow-wall height b larger lowers the TE10 cutoff frequency.",
                    "correction": (
                        "TE10 has n = 0 variation along y, so f_c10 depends solely on broad-wall width a. "
                        "Height b sets power-handling breakdown limit and the TE01 cutoff f_c01 = c / (2b sqrt(ε_r))."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "TE10 Transverse Electric Field Distribution",
                "latex": r"E_y(x, z, t) = E_0 \sin\left(\frac{\pi x}{a}\right) \cos(\omega t - \beta z)",
                "derivation_notes": (
                    "Satisfying tangential electric field boundary conditions E_y = 0 on the conducting sidewalls "
                    "x = 0 and x = a requires k_x = mπ/a with m = 1 for the dominant mode, while E_z = 0 everywhere "
                    "(Transverse Electric) and no variation occurs along height y (n = 0)."
                ),
                "variables": [
                    {"symbol": "E_y", "meaning": "Vertical electric field component across guide height", "unit": "V/m"},
                    {"symbol": "E_0", "meaning": "Peak electric field amplitude at guide center x = a/2", "unit": "V/m"},
                    {"symbol": "a", "meaning": "Broad-wall inner waveguide width", "unit": "m"},
                    {"symbol": "β", "meaning": "Guided longitudinal propagation constant", "unit": "rad/m"},
                ],
                "typical_value_example": (
                    "In WR-90 (a = 22.86 mm), E_y peaks at x = 11.43 mm and drops smoothly to zero at x = 0 and x = 22.86 mm."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Dominant TE10 Cutoff Frequency",
                "latex": r"f_{c10} = \frac{c}{2 a \sqrt{\varepsilon_r}}",
                "derivation_notes": (
                    "At cutoff, the longitudinal wavenumber β = sqrt(k^2 - (π/a)^2) vanishes, meaning half a "
                    "material wavelength fits across the broad wall (a = λ_c / 2). Filling the guide with "
                    "dielectric ε_r reduces f_c10 by 1/sqrt(ε_r), enabling compact dielectric-loaded guides."
                ),
                "variables": [
                    {"symbol": "f_c10", "meaning": "TE10 dominant mode cutoff frequency", "unit": "Hz"},
                    {"symbol": "c", "meaning": "Speed of light in vacuum", "unit": "m/s"},
                    {"symbol": "a", "meaning": "Broad-wall dimension", "unit": "m"},
                    {"symbol": "ε_r", "meaning": "Relative permittivity of waveguide fill", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "For air-filled WR-90 (a = 22.86 mm, ε_r = 1.0), f_c10 = 6.56 GHz and the second mode TE20 cuts on at 13.11 GHz."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Propagation Constant and Guide Wavelength",
                "latex": r"\beta = k_0 \sqrt{\varepsilon_r} \sqrt{1 - \left(\frac{f_{c10}}{f}\right)^2}, \quad \lambda_g = \frac{2\pi}{\beta} = \frac{\lambda_0 / \sqrt{\varepsilon_r}}{\sqrt{1 - (f_{c10}/f)^2}}",
                "derivation_notes": (
                    "Because part of the total wavenumber k is spent transversely (k_x = π/a), the remaining "
                    "axial wavenumber β is smaller than k, stretching the axial wavelength λ_g beyond the "
                    "unbounded plane-wave wavelength λ_0 / sqrt(ε_r)."
                ),
                "variables": [
                    {"symbol": "β", "meaning": "Longitudinal phase constant", "unit": "rad/m"},
                    {"symbol": "k_0", "meaning": "Free-space wavenumber 2πf / c", "unit": "rad/m"},
                    {"symbol": "λ_g", "meaning": "Guide wavelength along z", "unit": "m"},
                    {"symbol": "f", "meaning": "Operating frequency", "unit": "Hz"},
                ],
                "typical_value_example": (
                    "At f = 10.0 GHz in air-filled WR-90 (f_c10 = 6.56 GHz), sqrt(1 - (f_c/f)^2) = 0.755, "
                    "yielding β = 158.2 rad/m and λ_g = 39.71 mm (vs. λ_0 = 29.98 mm)."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Phase Velocity vs. Group Velocity Dispersion",
                "latex": r"v_p = \frac{\omega}{\beta} = \frac{c / \sqrt{\varepsilon_r}}{\sqrt{1 - (f_{c10}/f)^2}}, \quad v_g = \frac{d\omega}{d\beta} = \frac{c}{\sqrt{\varepsilon_r}} \sqrt{1 - \left(\frac{f_{c10}}{f}\right)^2}",
                "derivation_notes": (
                    "Differentiating the dispersion curve ω(β) shows strong frequency dispersion near cutoff. "
                    "The geometric mean of phase and group velocity remains invariant: v_p * v_g = c^2 / ε_r."
                ),
                "variables": [
                    {"symbol": "v_p", "meaning": "Phase velocity of constant-phase planes", "unit": "m/s"},
                    {"symbol": "v_g", "meaning": "Group velocity of modulated signal energy", "unit": "m/s"},
                    {"symbol": "ω", "meaning": "Angular frequency 2πf", "unit": "rad/s"},
                ],
                "typical_value_example": (
                    "At 10.0 GHz in WR-90: v_p = 1.325 c (3.97e8 m/s) while v_g = 0.755 c (2.26e8 m/s), "
                    "confirming v_p * v_g = 1.000 c^2."
                ),
            },
            {
                "id": "eq5",
                "step_number": 5,
                "title": "TE10 Wave Impedance",
                "latex": r"Z_{\mathrm{TE10}} = \frac{E_y}{H_x} = \frac{\eta_0 / \sqrt{\varepsilon_r}}{\sqrt{1 - (f_{c10}/f)^2}}",
                "derivation_notes": (
                    "The transverse E/H ratio exceeds the intrinsic medium impedance η = η_0 / sqrt(ε_r) and "
                    "diverges toward infinity at cutoff, making waveguide-to-coax transitions strongly frequency "
                    "sensitive near f_c10."
                ),
                "variables": [
                    {"symbol": "Z_TE10", "meaning": "TE10 modal wave impedance", "unit": "Ω"},
                    {"symbol": "η_0", "meaning": "Free-space intrinsic impedance (376.73 Ω)", "unit": "Ω"},
                ],
                "typical_value_example": (
                    "At 10.0 GHz in air-filled WR-90, Z_TE10 = 376.73 / 0.755 = 499.0 Ω (rising to 624 Ω at 8.2 GHz)."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "frequency_ghz",
                "label": "Operating Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": 5.0,
                "max": 15.0,
                "default": 10.0,
                "step": 0.1,
                "description": "Excitation frequency; sweep below f_c10 to observe evanescent cutoff decay.",
                "interactive_slider": True,
            },
            {
                "name": "width_a_mm",
                "label": "Broad Wall Width",
                "symbol": "a",
                "unit": "mm",
                "min": 15.0,
                "max": 35.0,
                "default": 22.86,
                "step": 0.2,
                "description": "Inner broad-wall width (22.86 mm = standard WR-90 X-band waveguide).",
                "interactive_slider": True,
            },
            {
                "name": "eps_r",
                "label": "Fill Permittivity",
                "symbol": "ε_r",
                "unit": "dimensionless",
                "min": 1.0,
                "max": 4.0,
                "default": 1.0,
                "step": 0.1,
                "description": "Dielectric constant filling the guide (1.0 = hollow air-filled metal guide).",
                "interactive_slider": True,
            },
            {
                "name": "height_b_mm",
                "label": "Narrow Wall Height",
                "symbol": "b",
                "unit": "mm",
                "min": 5.0,
                "max": 15.0,
                "default": 10.16,
                "step": 0.2,
                "description": "Inner narrow-wall height (10.16 mm for WR-90, roughly a/2).",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "WR-90 Rectangular Waveguide (a = 22.86 mm, b = 10.16 mm, ε_r = 1.0) TE10 Parameters vs. Frequency",
            "headers": ["Frequency (GHz)", "Regime", "λ_g (mm)", "v_p / c", "v_g / c", "Z_TE10 (Ω)"],
            "rows": [
                ["5.5", "Below cutoff (evanescent)", "∞", "Imaginary", "0.00", "Imaginary"],
                ["6.56", "TE10 cutoff (f_c10)", "∞", "∞", "0.00", "∞"],
                ["8.2", "Lower X-band edge", "60.9", "1.67", "0.60", "627.9"],
                ["10.0", "X-band center", "39.7", "1.32", "0.76", "499.0"],
                ["12.4", "Upper X-band edge", "28.5", "1.18", "0.85", "443.4"],
                ["13.11", "TE20 onset (multimode)", "26.4", "1.15", "0.87", "434.8"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Assign a Wave Port flush on each rectangular end face with Number of Modes >= 2 so you can verify TE20 stays evanescent (|S21(2,2)| < -40 dB) across your operating band.",
                "Set an Integration Line strictly vertical across the center of the broad wall (x = a/2, y = 0 -> b) to lock TE10 polarity consistently between Port 1 and Port 2.",
                "Use Finite Conductivity (copper σ = 5.8e7 S/m or aluminum) rather than PEC on the inner walls when predicting insertion loss in dB/m and cavity unloaded Q.",
            ],
            "hardware_vna_tips": [
                "Calibrate waveguide DUTs using TRL (Thru-Reflect-Line) with a quarter-guide-wavelength shim at band center instead of coaxial SOLT to eliminate coax-to-waveguide adapter ripples.",
                "Inspect mating flange flatness and alignment dowel pins carefully; even a 0.1 mm flange step at X-band introduces noticeable S11 spikes.",
                "Never cut a radiating or probe slot transverse to wall currents without verifying surface current flow; a centered longitudinal broad-wall slot is non-radiating for TE10.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Sharp transmission notch (S21 dip) appears inside upper X-band around 12.5–13.5 GHz",
                    "likely_cause": "Asymmetric probe or iris exciting trapped TE20 higher-order mode resonance.",
                    "fix": "Center the coax probe symmetrically at x = a/2 and verify a is within WR-90 tolerance (22.86 mm).",
                },
                {
                    "symptom": "HFSS reports S21 ≈ -60 dB across the entire sweep",
                    "likely_cause": "Sweep frequency is below f_c10 or the waveguide width a was entered in the wrong unit (e.g., 2.286 mm instead of 22.86 mm).",
                    "fix": "Check Port-Only Gamma (α vs β) report to confirm β > 0 and verify model dimensions.",
                },
                {
                    "symptom": "Measured coax-to-waveguide adapter S11 is worse than -10 dB",
                    "likely_cause": "Backshort spacing from probe is not tuned to λ_g/4 (approx. 9.9 mm at 10.0 GHz in WR-90).",
                    "fix": "Adjust sliding backshort position and probe insertion depth while monitoring Smith Chart centering.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "waveguide_te10",
            "render_mode": "canvas_2d",
            "title": "TE10 Rectangular Waveguide Field & Cutoff Dispersion",
            "subtitle": "Top-down E_y(x,z,t) field map, sin(πx/a) transverse profile, and evanescent cutoff transition",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "ey_field",
                    "label": "Electric Field E_y(x,z,t)",
                    "color_hex": "#2563EB",
                    "description": "2D color-mapped vertical electric field propagating down the rectangular channel.",
                },
                {
                    "id": "transverse_profile",
                    "label": "Transverse sin(πx/a)",
                    "color_hex": "#059669",
                    "description": "Half-sine field amplitude peaking at x = a/2 and vanishing at conducting sidewalls.",
                },
                {
                    "id": "guide_walls",
                    "label": "Conducting Sidewalls",
                    "color_hex": "#D97706",
                    "description": "Metallic guide boundaries at x = 0 and x = a enforcing tangential E_y = 0.",
                },
            ],
            "readout_metrics": [
                {"key": "fc_ghz", "label": "Cutoff f_c10", "unit": "GHz", "formula_note": "c / (2 a sqrt(ε_r))"},
                {"key": "lambda_g_mm", "label": "Guide λ_g", "unit": "mm", "formula_note": "λ / sqrt(1 - (f_c/f)^2)"},
                {"key": "vp_over_c", "label": "Phase v_p / c", "unit": "dimensionless", "formula_note": "1 / (sqrt(ε_r) sqrt(1 - (f_c/f)^2))"},
                {"key": "vg_over_c", "label": "Group v_g / c", "unit": "dimensionless", "formula_note": "sqrt(1 - (f_c/f)^2) / sqrt(ε_r)"},
                {"key": "z_te_ohm", "label": "Wave Z_TE10", "unit": "Ω", "formula_note": "η / sqrt(1 - (f_c/f)^2)"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "Cycle start (ωt = 0): TE10 wavefront enters the WR-90 guide with sin(πx/a) transverse peak along the centerline.",
                    "annotation": "ωt = 0° | TE10 Half-Sine Field Launch",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.25,
                    "caption": "Quarter-cycle advance: positive and negative E_y lobes translate by λ_g/4 along z at phase velocity v_p = 1.32 c.",
                    "annotation": "ωt = 90° | λ_g/4 Axial Phase Progression",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.5,
                    "caption": "Half-cycle advance: full polarity inversion showcasing guide wavelength λ_g = 39.7 mm and sidewall zero boundary conditions.",
                    "annotation": "ωt = 180° | Guide Wavelength λ_g & Dispersion Telemetry",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.34,
                    "narration": "E_y forms a single half-sine arch across width a, peaking at the center and hitting zero on both copper sidewalls.",
                    "highlight": "sin(πx/a) boundary condition",
                },
                {
                    "t_start": 0.34,
                    "t_end": 0.68,
                    "narration": "Above f_c10 = 6.56 GHz, wavefronts advance with stretched guide wavelength λ_g > λ_0 and superluminal phase velocity v_p > c.",
                    "highlight": "Dispersive λ_g and v_p vs v_g",
                },
                {
                    "t_start": 0.68,
                    "t_end": 1.0,
                    "narration": "Lowering frequency below f_c10 collapses β to zero and triggers rapid exponential evanescent decay down the tube.",
                    "highlight": "Cutoff transition and Z_TE10 divergence",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "Calculate the TE10 cutoff frequency of standard air-filled WR-90 waveguide (a = 22.86 mm, b = 10.16 mm).",
                "answer": "f_c10 = c / (2a) = 2.998e8 / (2 * 0.02286) = 6.56 GHz.",
                "tags": ["waveguides", "wr90", "cutoff"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "Why is the recommended operating band of WR-90 8.2–12.4 GHz instead of 6.56–13.11 GHz?",
                "answer": "Staying ~25% above f_c10 avoids severe attenuation, impedance divergence, and group-delay dispersion near cutoff, while staying below TE20 (13.11 GHz) guarantees clean single-mode propagation.",
                "tags": ["waveguides", "single_mode", "dispersion"],
                "difficulty": "applied",
            },
            {
                "id": "Q3",
                "question": "If v_p = 1.325 c in WR-90 at 10.0 GHz, what is the group velocity v_g?",
                "answer": "Using v_p * v_g = c^2 (for ε_r = 1), v_g = c / 1.325 = 0.755 c (2.26e8 m/s).",
                "tags": ["phase_velocity", "group_velocity", "dispersion"],
                "difficulty": "core",
            },
            {
                "id": "Q4",
                "question": "How does filling a rectangular waveguide with PTFE (ε_r = 2.1) change its TE10 cutoff frequency?",
                "answer": "Cutoff scales as 1 / sqrt(ε_r), dropping by a factor of sqrt(2.1) = 1.449 (for WR-90, f_c10 falls from 6.56 GHz to 4.53 GHz).",
                "tags": ["dielectric_loading", "cutoff"],
                "difficulty": "applied",
            },
            {
                "id": "Q5",
                "question": "In a TE10 waveguide-to-coax launcher, why is the shorting backwall placed approximately λ_g/4 behind the probe rather than λ_0/4?",
                "answer": "The wave inside the guide travels with guide wavelength λ_g, not free-space λ_0; a λ_g/4 shorted stub presents an open circuit in parallel with the probe so energy launches forward.",
                "tags": ["hfss", "transitions", "lab_debug"],
                "difficulty": "lab_debug",
            },
            {
                "id": "Q6",
                "question": "Why is TRL calibration preferred over coaxial SOLT when measuring waveguide filters on a VNA?",
                "answer": "TRL uses simple waveguide thru, flush short, and λ_g/4 line standards to establish the reference plane directly inside the waveguide flange, fully removing coax-to-waveguide adapter errors.",
                "tags": ["vna", "trl_calibration", "lab_debug"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "f_c", "name": "Cutoff Frequency", "convention": "Lowest propagating frequency of a waveguide mode, given in GHz or MHz."},
            {"symbol": "λ_g", "name": "Guide Wavelength", "convention": "Axial distance for 2π phase shift inside the waveguide (λ_g > λ_0 in air), in mm or m."},
            {"symbol": "β", "name": "Phase Constant", "convention": "Imaginary part of propagation constant γ = α + jβ, expressed in rad/m."},
            {"symbol": "Z_TE", "name": "TE Wave Impedance", "convention": "Ratio of transverse E to transverse H for a TE mode, in Ω."},
            {"symbol": "dB", "name": "Decibel", "convention": "Logarithmic power/S-parameter ratio; always written dB."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "10^9 Hz microwave frequency unit."},
        ],
    }


def _build_smith_stub_matching(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Preset 3: Smith Chart Single-Stub Impedance Matching."""
    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "impedance_matching",
        "difficulty_level": "graduate",
        "keywords": [
            "Smith chart",
            "stub matching",
            "normalized impedance",
            "admittance",
            "g=1 circle",
            "shunt stub",
            "susceptance",
        ],
        "intuition": {
            "summary_30s": (
                "Single-stub matching transforms any mismatched passive load impedance Z_L into a perfect "
                "50 Ω match (Γ = 0) at the target frequency using only two pieces of transmission line: a "
                "series line length d and a shunt open- or short-circuited stub of length l. On the Smith "
                "chart, you first normalize z_L = Z_L / Z_0, flip 180° through the origin to admittance y_L, "
                "rotate clockwise along the constant-VSWR circle until you hit the unity conductance circle "
                "g = 1 (where y = 1 + jb), and finally add a shunt stub supplying exact opposite susceptance -jb "
                "to slide directly into the chart center (1 + j0)."
            ),
            "physical_analogy": (
                "Think of parking a boat on a swirling circular whirlpool (the constant-VSWR circle) so you "
                "can step cleanly onto a dock at the center: first you coast clockwise around the ring for "
                "distance d until you align with the dock's radial rail (the g = 1 circle), then a single "
                "sideways thruster push (the shunt stub susceptance -jb) slides you straight into dead center."
            ),
            "key_takeaways": [
                "Shunt stubs add directly in admittance (Y_total = Y_in + jB_stub), which is why working on the admittance Smith chart makes stub design visual and exact.",
                "Every constant-VSWR circle intersects the g = 1 circle at exactly two points (1 + jb and 1 - jb), giving two valid (d, l) matching solutions.",
                "Choosing the shorter line distance d and shorter stub length l generally yields wider matching bandwidth and smaller PCB footprint.",
                "Open stubs are easier to fabricate on microstrip (no ground via inductance), while shorted stubs are compact and easier in coax or waveguide.",
                "Single-stub matching is exact at the design frequency f_0; bandwidth narrows as initial load VSWR increases.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "Adding a shunt stub changes the real part (conductance g) of the admittance on the Smith chart.",
                    "correction": (
                        "A lossless shunt stub is purely reactive (y_stub = j b_stub), so it moves strictly along "
                        "a constant-conductance circle (g = 1) without altering the real conductance part."
                    ),
                },
                {
                    "misconception": "Moving toward the generator on the Smith chart means rotating counterclockwise.",
                    "correction": (
                        "Moving toward the generator (WTG) ALWAYS rotates CLOCKWISE on the Smith chart, with one "
                        "full 360° revolution corresponding to exactly 0.5 λ."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Normalized Load Impedance and Admittance Conversion",
                "latex": r"z_L = \frac{Z_L}{Z_0} = r_L + j x_L, \quad y_L = \frac{1}{z_L} = g_L + j b_L",
                "derivation_notes": (
                    "Normalizing by Z_0 makes the Smith chart universal for any system impedance. Converting "
                    "to normalized admittance y_L corresponds geometrically to reflecting z_L by 180° across "
                    "the center of the Smith chart (same |Γ|, opposite sign Γ_y = -Γ_z)."
                ),
                "variables": [
                    {"symbol": "z_L", "meaning": "Normalized complex load impedance", "unit": "dimensionless"},
                    {"symbol": "y_L", "meaning": "Normalized complex load admittance", "unit": "dimensionless"},
                    {"symbol": "Z_0", "meaning": "Reference characteristic impedance", "unit": "Ω"},
                ],
                "typical_value_example": (
                    "For Z_L = 20 + j40 Ω on Z_0 = 50 Ω: z_L = 0.40 + j0.80, |Γ_L| = 0.620 (VSWR = 4.27:1), "
                    "and y_L = 1 / (0.40 + j0.80) = 0.50 - j1.00."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Admittance Transformation Along Line Length d to the g = 1 Circle",
                "latex": r"y_{\mathrm{in}}(d) = \frac{y_L + j \tan(\beta d)}{1 + j y_L \tan(\beta d)} = 1 + j b_{\mathrm{in}}",
                "derivation_notes": (
                    "Rotating clockwise along the constant-VSWR circle by electrical length βd transforms y_L "
                    "until Re{y_in(d)} = 1. Setting t = tan(βd) yields a quadratic equation whose two real roots "
                    "give the two intersections with the unity conductance circle."
                ),
                "variables": [
                    {"symbol": "y_in(d)", "meaning": "Normalized admittance at distance d from load", "unit": "dimensionless"},
                    {"symbol": "d", "meaning": "Transmission line spacing from load to stub junction", "unit": "m"},
                    {"symbol": "b_in", "meaning": "Residual normalized susceptance at the g = 1 crossing", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "For y_L = 0.50 - j1.00, the first g = 1 crossing occurs at d = 0.3131 λ with y_in = 1.00 + j1.581 "
                    "(second solution at d = 0.4567 λ with y_in = 1.00 - j1.581)."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Shunt Stub Susceptance Cancellation Condition",
                "latex": r"y_{\mathrm{total}} = y_{\mathrm{in}}(d) + j b_{\mathrm{stub}} = 1 + j 0 \Rightarrow b_{\mathrm{stub}} = -b_{\mathrm{in}}",
                "derivation_notes": (
                    "Connecting a lossless stub in parallel at distance d adds purely imaginary susceptance "
                    "j b_stub. Choosing b_stub = -b_in cancels the residual reactance and lands directly at "
                    "y_total = 1 + j0 (Z_in = Z_0, Γ = 0)."
                ),
                "variables": [
                    {"symbol": "b_stub", "meaning": "Required normalized shunt stub susceptance", "unit": "dimensionless"},
                    {"symbol": "y_total", "meaning": "Matched normalized input admittance (1 + j0)", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "At the d = 0.3131 λ junction where y_in = 1.00 + j1.581, the shunt stub must supply b_stub = -1.581."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Open-Circuit and Short-Circuit Shunt Stub Lengths",
                "latex": r"l_{\mathrm{open}} = \frac{\lambda}{2\pi} \arctan(b_{\mathrm{stub}}), \quad l_{\mathrm{short}} = \frac{\lambda}{2\pi} \arctan\left(-\frac{1}{b_{\mathrm{stub}}}\right)",
                "derivation_notes": (
                    "An open stub of length l presents y_open = +j tan(βl) starting from y = 0 at the left edge "
                    "of the admittance Smith chart, while a shorted stub presents y_short = -j cot(βl) starting "
                    "from y = ∞ at the right edge. Add λ/2 whenever arctan yields a negative length."
                ),
                "variables": [
                    {"symbol": "l_open", "meaning": "Physical length of open-circuited shunt stub", "unit": "m"},
                    {"symbol": "l_short", "meaning": "Physical length of short-circuited shunt stub", "unit": "m"},
                    {"symbol": "λ", "meaning": "Guided wavelength at matching frequency f", "unit": "m"},
                ],
                "typical_value_example": (
                    "To synthesize b_stub = -1.581: l_short = 0.0898 λ (compact, 7.56 mm at 2.4 GHz on ε_r = 2.2) "
                    "or l_open = 0.3398 λ (28.62 mm). For the alternate d = 0.4567 λ point, l_open = 0.1602 λ."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "r_norm",
                "label": "Normalized Resistance",
                "symbol": "r_L",
                "unit": "dimensionless",
                "min": 0.2,
                "max": 3.0,
                "default": 0.4,
                "step": 0.05,
                "description": "Real part of normalized load impedance z_L = R_L / Z_0.",
                "interactive_slider": True,
            },
            {
                "name": "x_norm",
                "label": "Normalized Reactance",
                "symbol": "x_L",
                "unit": "dimensionless",
                "min": -2.5,
                "max": 2.5,
                "default": 0.8,
                "step": 0.05,
                "description": "Imaginary part of normalized load impedance z_L = X_L / Z_0.",
                "interactive_slider": True,
            },
            {
                "name": "frequency_ghz",
                "label": "Matching Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": 0.5,
                "max": 10.0,
                "default": 2.4,
                "step": 0.1,
                "description": "Center frequency where single-stub cancellation achieves Γ = 0.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "Reference Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25,
                "max": 100,
                "default": 50,
                "step": 1,
                "description": "System normalization impedance defining the Smith chart center.",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "Comparison of Single-Stub Matching Topologies for z_L = 0.40 + j0.80 (Z_L = 20 + j40 Ω)",
            "headers": ["Solution", "Line d (λ)", "Junction y_in", "Required b_stub", "Open Stub l (λ)", "Short Stub l (λ)"],
            "rows": [
                ["Solution 1 (Shorter d)", "0.3131 λ", "1.00 + j1.581", "-1.581", "0.3398 λ", "0.0898 λ"],
                ["Solution 2 (Longer d)", "0.4567 λ", "1.00 - j1.581", "+1.581", "0.1602 λ", "0.4102 λ"],
                ["Matched Center", "After stub", "1.00 + j0.00", "0.000", "VSWR = 1.00:1", "RL -> ∞ dB"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Model the microstrip T-junction explicitly in 3D HFSS rather than trusting ideal transmission-line lengths alone, because junction fringing capacitance shifts the effective electrical length.",
                "Trim open-circuited microstrip stubs by the end-effect extension Δl_open (typically 0.3–0.5 times substrate height h) so the open-end fringing capacitance does not detune the match downward in frequency.",
                "If using a shorted shunt stub on PCB, model the actual plated-through via barrel and pad inductance (0.2–0.5 nH per via); use dual/triple vias to keep ground inductance minimal above 3 GHz.",
            ],
            "hardware_vna_tips": [
                "Measure the bare load impedance Z_L first on a VNA with Port Extension aligned exactly to the planned stub T-junction plane before cutting any copper.",
                "For bench prototyping on FR-4 or Rogers, fabricate an oversized open stub and trim 0.5 mm at a time with a hobby knife while watching the Smith chart dot glide along the g = 1 circle into the center.",
                "Use a radial stub instead of a straight rectangular open stub when you need a broader low-impedance RF shunt and lower sensitivity to fabrication etching tolerances.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Best Return Loss notch appears 5–10% lower in frequency than designed",
                    "likely_cause": "Uncompensated open-stub fringing capacitance Δl_open and T-junction parasitic reactance making the stub electrically too long.",
                    "fix": "Shorten the open stub length incrementally in HFSS/layout or apply Hammerstad open-end correction.",
                },
                {
                    "symptom": "Smith chart trace passes close to center but misses (1 + j0) sideways (minimum VSWR ≈ 1.6:1)",
                    "likely_cause": "Distance d from load to stub is slightly off, so the trace intersects g != 1 before the stub kicks in.",
                    "fix": "Shift the stub attachment point along the feed line (or use a double-stub tuner) to re-intersect the g = 1 circle.",
                },
                {
                    "symptom": "Measured match bandwidth is much narrower than expected",
                    "likely_cause": "Selected the longer (d, l) stub solution or matched a high-Q load with excessive initial VSWR (> 6:1).",
                    "fix": "Switch to the minimum-length (d, l) solution or use a two-section quarter-wave / multi-stub matching network.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "smith_stub_matching",
            "render_mode": "canvas_2d",
            "title": "Interactive Smith Chart Single-Stub Matching Trajectory",
            "subtitle": "Load z_L -> admittance y_L -> clockwise constant-VSWR rotation to g = 1 -> shunt stub arc to center",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "vswr_circle",
                    "label": "Constant-VSWR Circle",
                    "color_hex": "#2563EB",
                    "description": "Circular trajectory of y(d) rotating clockwise toward the generator to meet g = 1.",
                },
                {
                    "id": "g1_circle",
                    "label": "Unity Conductance g = 1",
                    "color_hex": "#059669",
                    "description": "Target circle where Re(y_in) = 1 so a purely reactive shunt stub can reach center.",
                },
                {
                    "id": "stub_arc",
                    "label": "Shunt Stub Susceptance Arc",
                    "color_hex": "#DC2626",
                    "description": "Movement along g = 1 adding -j b_in to cancel residual susceptance into (1 + j0).",
                },
            ],
            "readout_metrics": [
                {"key": "gamma_mag", "label": "Initial |Γ_L|", "unit": "dimensionless", "formula_note": "|(z_L - 1)/(z_L + 1)|"},
                {"key": "vswr", "label": "Initial VSWR", "unit": "dimensionless", "formula_note": "(1 + |Γ_L|)/(1 - |Γ_L|)"},
                {"key": "stub_d_lambda", "label": "Line Distance d", "unit": "λ", "formula_note": "WTG arc from y_L to g = 1"},
                {"key": "stub_l_lambda", "label": "Stub Length l", "unit": "λ", "formula_note": "Open/short stub cancelling b_in"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "Step 1: Normalized load z_L = 0.40 + j0.80 plotted and inverted 180° through origin to admittance y_L = 0.50 - j1.00.",
                    "annotation": "Step 1 | Plot z_L & Invert to Admittance y_L",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.5,
                    "caption": "Step 2: Clockwise rotation along constant-VSWR circle by d = 0.313 λ reaches the g = 1 circle at y_in = 1.00 + j1.58.",
                    "annotation": "Step 2 | Rotate WTG by d to g = 1 Circle",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.95,
                    "caption": "Step 3: Shunt stub supplies b_stub = -1.58, sweeping along g = 1 directly into matched center (1 + j0, VSWR = 1:1).",
                    "annotation": "Step 3 | Shunt Stub Arc Reaches Matched Center (Γ = 0)",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.33,
                    "narration": "Normalize Z_L to z_L and reflect across the Smith chart origin to obtain load admittance y_L.",
                    "highlight": "z_L to y_L 180-degree inversion",
                },
                {
                    "t_start": 0.33,
                    "t_end": 0.67,
                    "narration": "Rotate clockwise toward the generator along the constant-VSWR circle for distance d until intersecting g = 1.",
                    "highlight": "Constant-VSWR arc to g = 1 circle",
                },
                {
                    "t_start": 0.67,
                    "t_end": 1.0,
                    "narration": "Add the open or shorted shunt stub of susceptance -j b_in to slide along g = 1 straight into matched center (1 + j0).",
                    "highlight": "Stub cancellation into Γ = 0",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "Why do we convert z_L to admittance y_L before designing a shunt-stub matching network on the Smith chart?",
                "answer": "Because parallel elements add directly in admittance (y_total = y_in + y_stub). Converting z_L -> y_L is a simple 180° reflection across the Smith chart center.",
                "tags": ["smith_chart", "admittance", "stub_matching"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "How much physical transmission line length corresponds to one full 360° clockwise revolution around the Smith chart?",
                "answer": "Exactly 0.5 λ (half a guided wavelength), because Γ(z) rotates by e^{-j 2 β d}.",
                "tags": ["smith_chart", "wavelength"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "What is the purpose of rotating along the constant-VSWR circle until intersecting the g = 1 circle?",
                "answer": "At the g = 1 circle, normalized admittance has unity real part (y = 1 + j b_in). Since a lossless shunt stub only alters imaginary susceptance, landing on g = 1 guarantees the stub can move directly to 1 + j0.",
                "tags": ["g1_circle", "matching_theory"],
                "difficulty": "core",
            },
            {
                "id": "Q4",
                "question": "Given two valid single-stub solutions (d_1, l_1) and (d_2, l_2), which one is normally preferred for wideband PCB RF design?",
                "answer": "Usually the solution with the shorter total line distance d and shorter stub length l, because shorter electrical lengths exhibit slower phase dispersion with frequency and therefore wider 10 dB Return Loss bandwidth.",
                "tags": ["bandwidth", "pcb_rf"],
                "difficulty": "applied",
            },
            {
                "id": "Q5",
                "question": "Why does an open-circuited microstrip stub resonate slightly lower in frequency than predicted by ideal l = (λ/2π) arctan(b_stub)?",
                "answer": "Electric field fringing beyond the physical open end adds shunt capacitance, acting like an extra electrical extension Δl_open ≈ 0.3–0.5 h that must be trimmed from the layout.",
                "tags": ["microstrip", "hfss", "lab_debug"],
                "difficulty": "lab_debug",
            },
            {
                "id": "Q6",
                "question": "When measuring a mismatched PA output impedance before stub design, why is VNA Port Extension critical?",
                "answer": "Any uncalibrated feed trace between the SMA connector and the planned stub junction rotates the measured impedance clockwise on the Smith chart, causing an erroneous stub position d.",
                "tags": ["vna", "port_extension", "lab_debug"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "z_L", "name": "Normalized Impedance", "convention": "Dimensionless ratio Z_L / Z_0 plotted on the impedance Smith chart."},
            {"symbol": "y_L", "name": "Normalized Admittance", "convention": "Dimensionless ratio Y_L / Y_0 = 1 / z_L plotted on the admittance Smith chart."},
            {"symbol": "λ", "name": "Guided Wavelength", "convention": "Electrical length scale on the Smith chart perimeter (1 full turn = 0.5 λ)."},
            {"symbol": "Ω", "name": "Ohm", "convention": "Reference impedance Z_0 (typically 50 Ω)."},
            {"symbol": "dB", "name": "Decibel", "convention": "Return Loss and S11 magnitude unit; always dB."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "Matching center frequency unit (10^9 Hz)."},
        ],
    }


def _build_phased_array_steering(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Preset 4: Phased Array Beam Steering and Grating Lobes."""
    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "antennas_arrays",
        "difficulty_level": "graduate",
        "keywords": [
            "phased array",
            "beam steering",
            "array factor",
            "progressive phase shift",
            "grating lobes",
            "directivity",
            "ULA",
        ],
        "intuition": {
            "summary_30s": (
                "An N-element Uniform Linear Array (ULA) steers a focused radio beam electronically in "
                "microseconds with zero moving parts by applying a linear progressive phase shift Δφ between "
                "neighboring antennas. Wavefronts from all N elements arrive perfectly in phase along the "
                "desired scan angle θ_0 where Δφ cancels the geometric path delay k d sin(θ_0), boosting peak "
                "directivity proportionally to N. However, if element spacing d exceeds λ / (1 + |sin θ_0|), "
                "waves also align in phase along a false angle, spawning full-power grating lobes that waste "
                "energy and create radar/5G interference."
            ),
            "physical_analogy": (
                "Imagine a row of swimmers tapping a still pool simultaneously: their ripples merge into a "
                "strong straight wave heading dead ahead (θ_0 = 0°). If each swimmer taps a split-second "
                "later than the neighbor to their left, the merged wave tilts smoothly off to the right—just "
                "like electronic phase shifters tilting a 5G mmWave or AESA radar beam."
            ),
            "key_takeaways": [
                "Pattern multiplication states Total Pattern = Element Pattern × Array Factor AF(θ), separating single-antenna physics from array geometry.",
                "Steering to angle θ_0 requires progressive inter-element phase Δφ = -2π (d/λ) sin(θ_0).",
                "For a half-wavelength ULA (d = 0.5 λ), broadside directivity scales linearly as D ≈ N (10 log10 N dBi for isotropic elements) and half-power beamwidth narrows as ≈ 50.8° / (N d/λ).",
                "To prevent grating lobes over scan range ±θ_max, element spacing must strictly satisfy d/λ < 1 / (1 + |sin θ_max|).",
                "Scanning off broadside broadens the main beam by approximately 1 / cos(θ_0) due to reduced projected aperture.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "Keeping element spacing at d = 0.5 λ guarantees zero sidelobes.",
                    "correction": (
                        "d = 0.5 λ eliminates grating lobes for all scan angles up to ±90°, but a uniformly "
                        "excited ULA still has a -13.26 dB first sidelobe; reducing sidelobes requires amplitude "
                        "tapering (e.g., Taylor or Dolph-Chebyshev weighting)."
                    ),
                },
                {
                    "misconception": "Phase-shifter steering works over arbitrarily wide fractional bandwidth without beam squinting.",
                    "correction": (
                        "Constant phase shifters only hold exact Δφ at one frequency; across wide bandwidth, "
                        "the beam angle drifts ('beam squint') unless True-Time-Delay (TTD) lines are used."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Normalized Uniform Linear Array Factor AF(θ)",
                "latex": r"\mathrm{AF}(\theta) = \frac{1}{N} \frac{\sin\left( \frac{N \psi}{2} \right)}{\sin\left( \frac{\psi}{2} \right)}, \quad \psi = k d \sin\theta + \Delta\phi",
                "derivation_notes": (
                    "Summing N equal-amplitude far-field contributions with inter-element spacing d and phase "
                    "progression Δφ produces a geometric series whose closed-form magnitude is the Dirichlet "
                    "sinc kernel. The main beam peaks whenever total phase ψ = 0."
                ),
                "variables": [
                    {"symbol": "AF(θ)", "meaning": "Normalized array factor magnitude vs. angle θ", "unit": "dimensionless"},
                    {"symbol": "N", "meaning": "Number of antenna elements in the ULA", "unit": "elements"},
                    {"symbol": "d", "meaning": "Center-to-center inter-element spacing", "unit": "m"},
                    {"symbol": "Δφ", "meaning": "Progressive phase shift between adjacent elements", "unit": "rad"},
                ],
                "typical_value_example": (
                    "For N = 8, d = 0.5 λ, and broadside Δφ = 0, AF(0°) = 1.0 (0 dB) and the first sidelobe "
                    "sits at -12.80 dB (approaching -13.26 dB for large N)."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Progressive Phase Shift for Main-Beam Steering",
                "latex": r"\Delta\phi = -k d \sin\theta_0 = -2\pi \left(\frac{d}{\lambda}\right) \sin\theta_0",
                "derivation_notes": (
                    "Setting ψ = 0 at the target scan angle θ = θ_0 determines the required inter-element phase "
                    "command sent to each RF phase shifter. Negative Δφ delays downstream elements to tilt the "
                    "equiphase wavefront toward +θ_0."
                ),
                "variables": [
                    {"symbol": "Δφ", "meaning": "Inter-element progressive phase increment", "unit": "rad"},
                    {"symbol": "θ_0", "meaning": "Desired main-beam steering angle from broadside", "unit": "°"},
                    {"symbol": "d/λ", "meaning": "Electrical element spacing in wavelengths", "unit": "λ"},
                ],
                "typical_value_example": (
                    "To steer a d = 0.5 λ array to θ_0 = 30°, Δφ = -2π(0.5)(0.5) = -π/2 = -90.0° per element "
                    "(element phases: 0°, -90°, -180°, -270°, ...)."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Grating-Lobe-Free Spacing Criterion",
                "latex": r"\frac{d}{\lambda} < \frac{1}{1 + |\sin\theta_0|}",
                "derivation_notes": (
                    "Secondary principal maxima (grating lobes) enter visible space |sin θ| <= 1 whenever "
                    "|ψ| reaches 2π. Constraining |k d (sin θ - sin θ_0)| < 2π for all visible θ yields the "
                    "fundamental upper bound on electrical element spacing."
                ),
                "variables": [
                    {"symbol": "d/λ", "meaning": "Maximum allowable element spacing", "unit": "λ"},
                    {"symbol": "θ_0", "meaning": "Maximum required electronic scan angle", "unit": "°"},
                ],
                "typical_value_example": (
                    "At θ_0 = 30°, grating lobes appear if d/λ >= 0.667 λ. For a wide ±60° 5G panel scan, "
                    "spacing must stay below 0.536 λ (typically 0.50 λ)."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Array Directivity and Scanned Beamwidth",
                "latex": r"D_{\mathrm{dBi}} \approx 10 \log_{10}\left( 2 N \frac{d}{\lambda} \right), \quad \mathrm{HPBW}(\theta_0) \approx \frac{0.886 \, \lambda}{N d \cos\theta_0}",
                "derivation_notes": (
                    "For isotropic elements at d = 0.5 λ, broadside directivity equals N (10 log10 N dBi) and "
                    "adds directly in dB to the single-element gain G_elem (dBi). Scanning to θ_0 shrinks "
                    "projected aperture by cos(θ_0), widening the 3 dB beamwidth and reducing scan gain."
                ),
                "variables": [
                    {"symbol": "D_dBi", "meaning": "Isotropic ULA directivity in dBi", "unit": "dBi"},
                    {"symbol": "HPBW", "meaning": "Half-power (-3 dB) main-beam width", "unit": "rad"},
                    {"symbol": "N", "meaning": "Element count", "unit": "elements"},
                ],
                "typical_value_example": (
                    "An N = 8, d = 0.5 λ ULA achieves D = 9.03 dBi (plus ~6 dBi patch gain = 15.0 dBi total), "
                    "broadside HPBW = 12.7°, widening to 14.7° at θ_0 = 30°."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "steer_angle_deg",
                "label": "Scan Angle",
                "symbol": "θ_0",
                "unit": "°",
                "min": -60,
                "max": 60,
                "default": 30,
                "step": 1,
                "description": "Electronic beam steering angle relative to array broadside (0°).",
                "interactive_slider": True,
            },
            {
                "name": "element_spacing_lambda",
                "label": "Element Spacing",
                "symbol": "d/λ",
                "unit": "λ",
                "min": 0.25,
                "max": 1.2,
                "default": 0.5,
                "step": 0.05,
                "description": "Inter-element pitch in wavelengths; push above 0.67 λ at 30° to trigger grating lobes.",
                "interactive_slider": True,
            },
            {
                "name": "num_elements",
                "label": "Number of Elements",
                "symbol": "N",
                "unit": "elements",
                "min": 2,
                "max": 16,
                "default": 8,
                "step": 1,
                "description": "Total elements in the uniform linear phased array.",
                "interactive_slider": True,
            },
            {
                "name": "frequency_ghz",
                "label": "Carrier Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": 1.0,
                "max": 40.0,
                "default": 28.0,
                "step": 0.5,
                "description": "Nominal 5G FR2 / radar operating frequency setting physical pitch d.",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "Uniform Linear Array Performance Across Scan Angle and Spacing (N = 8 Elements)",
            "headers": ["d/λ", "Scan θ_0 (°)", "Phase Δφ (°)", "ULA Directivity (dBi)", "HPBW (°)", "Grating Lobe Status"],
            "rows": [
                ["0.50 λ", "0°", "0.0°", "9.03 dBi", "12.7°", "None (safe)"],
                ["0.50 λ", "30°", "-90.0°", "9.03 dBi", "14.7°", "None (safe < 0.67 λ)"],
                ["0.50 λ", "60°", "-155.9°", "9.03 dBi", "25.4°", "None (safe < 0.54 λ)"],
                ["0.75 λ", "30°", "-135.0°", "Grating split", "9.8°", "ACTIVE at -56.4°!"],
                ["1.00 λ", "0°", "0.0°", "Grating split", "6.4°", "ACTIVE at ±90.0°!"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Use HFSS Unit-Cell Primary/Secondary (Master/Slave) boundaries with a Floquet Port to sweep Active Scan S11 across θ_0 and detect scan blindness caused by surface-wave resonances.",
                "Follow unit-cell analysis with a Finite Array Domain Decomposition Method (FADDM) simulation to capture edge-element impedance deviations and true sidelobe levels.",
                "Inspect Active VSWR (not passive single-element S11!) via Edit Sources with progressive phase excitation Δφ, because mutual coupling shifts element impedance during scanning.",
            ],
            "hardware_vna_tips": [
                "Measure all embedded element patterns and full N×N S-parameter matrix on a multi-port VNA (or 2-port VNA with matched 50 Ω loads on all unused ports) to compute exact Active S-parameters.",
                "Verify phase shifter quantization errors (e.g., 5-bit = 11.25° step or 6-bit = 5.625° step); phase quantization raises peak sidelobes and causes slight beam pointing error.",
                "Perform near-field-to-far-field (NF2FF) chamber calibration or over-the-air (OTA) alignment of per-channel phase/gain offsets before evaluating sidelobe taper.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Sudden drop in realized gain and Active VSWR spike (> 4:1) at a specific scan angle (e.g., 42°)",
                    "likely_cause": "Array scan blindness due to Floquet mode coupling into a grounded dielectric surface wave.",
                    "fix": "Reduce substrate thickness or permittivity ε_r, tighten element pitch d/λ, or add metallic cavity walls between elements.",
                },
                {
                    "symptom": "Measured sidelobes are 5–8 dB higher than theoretical Taylor taper predictions",
                    "likely_cause": "Amplitude/phase imbalance across TRM channels or uncalibrated feed-network trace length mismatch.",
                    "fix": "Run per-element phase/amplitude loopback calibration and verify RMS phase error < 5° and gain error < 0.5 dB.",
                },
                {
                    "symptom": "Second main beam appears on the opposite side of broadside when scanning past 25°",
                    "likely_cause": "Physical element spacing exceeds grating-lobe limit d/λ >= 1 / (1 + |sin θ_0|).",
                    "fix": "Reduce inter-element spacing toward 0.5 λ or use a triangular lattice to push grating lobes further out.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "phased_array_steering",
            "render_mode": "canvas_2d",
            "title": "Phased Array Wavefront Interference & Polar AF(θ)",
            "subtitle": "2D radiated wavefront superposition paired with live polar radiation pattern and grating-lobe monitor",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "wavefronts",
                    "label": "Radiated Wavefront Field",
                    "color_hex": "#2563EB",
                    "description": "Coherent 2D spherical wave interference from N elements forming a steered planar beam.",
                },
                {
                    "id": "af_polar",
                    "label": "Polar Array Factor AF(θ)",
                    "color_hex": "#DC2626",
                    "description": "Far-field radiation pattern showing main lobe, sidelobes, nulls, and any grating lobe.",
                },
                {
                    "id": "steer_vector",
                    "label": "Target Scan Axis θ_0",
                    "color_hex": "#059669",
                    "description": "Reference vector indicating desired electronic steering angle from broadside.",
                },
            ],
            "readout_metrics": [
                {"key": "delta_phi_deg", "label": "Progressive Δφ", "unit": "°", "formula_note": "-360 (d/λ) sin(θ_0)"},
                {"key": "directivity_dbi", "label": "ULA Directivity", "unit": "dBi", "formula_note": "10 log10(2 N d/λ)"},
                {"key": "hpbw_deg", "label": "3 dB Beamwidth", "unit": "°", "formula_note": "50.8 / (N (d/λ) cos θ_0)"},
                {"key": "grating_margin", "label": "Grating Limit d/λ", "unit": "λ", "formula_note": "1 / (1 + |sin θ_0|)"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "Phase cycle start (ωt = 0): N = 8 elements launch staggered spherical waves with Δφ = -90° progressive shift.",
                    "annotation": "ωt = 0° | Progressive Phase Launch (Δφ = -90°)",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.35,
                    "caption": "Mid-propagation: constructive interference planes tilt cleanly toward θ_0 = 30° while cancelling along sidelobe nulls.",
                    "annotation": "ωt = 126° | Constructive Wavefront Tilt to θ_0 = 30°",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.7,
                    "caption": "Peak far-field alignment: polar AF(θ) displays 9.03 dBi directivity, 14.7° beamwidth, and zero grating lobes at d = 0.5 λ.",
                    "annotation": "ωt = 252° | Main Lobe Lock & Grating-Lobe Margin",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.34,
                    "narration": "Each antenna radiates circular wavefronts offset by progressive phase Δφ = -2π(d/λ) sin(θ_0).",
                    "highlight": "Element progressive phase excitations",
                },
                {
                    "t_start": 0.34,
                    "t_end": 0.68,
                    "narration": "Individual circles merge tangentially into a steered equiphase beam heading along θ_0.",
                    "highlight": "Constructive wavefront steering",
                },
                {
                    "t_start": 0.68,
                    "t_end": 1.0,
                    "narration": "Polar AF(θ) tracks beamwidth, directivity in dBi, and flags grating lobes whenever d/λ exceeds 1 / (1 + |sin θ_0|).",
                    "highlight": "Polar pattern and grating lobe threshold",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "What progressive phase shift Δφ is needed to steer a d = 0.5 λ ULA to θ_0 = +30°?",
                "answer": "Δφ = -360° × (0.5) × sin(30°) = -90.0° per adjacent element.",
                "tags": ["phased_array", "beam_steering", "phase_shift"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "Calculate the maximum element spacing d/λ allowed without grating lobes for a 5G array scanning to ±60°.",
                "answer": "d/λ < 1 / (1 + sin 60°) = 1 / 1.866 = 0.536 λ (practically designed at 0.50 λ).",
                "tags": ["grating_lobes", "array_design"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "If you double the number of elements in a 0.5 λ ULA from N = 8 to N = 16, how do directivity (dBi) and HPBW change?",
                "answer": "Directivity increases by +3.01 dB (from 9.03 dBi to 12.04 dBi for isotropic elements), and the 3 dB beamwidth cuts in half (from 12.7° to 6.35° at broadside).",
                "tags": ["directivity", "beamwidth"],
                "difficulty": "applied",
            },
            {
                "id": "Q4",
                "question": "Why does the main beam widen when scanned away from broadside toward endfire?",
                "answer": "The effective projected array aperture seen along angle θ_0 shrinks by cos(θ_0), broadening HPBW approximately as HPBW(0°) / cos(θ_0).",
                "tags": ["scan_loss", "beamwidth"],
                "difficulty": "core",
            },
            {
                "id": "Q5",
                "question": "What is 'scan blindness' in a printed microstrip phased array, and how do you catch it in HFSS?",
                "answer": "Scan blindness is a sharp drop in radiated power (|Active S11| -> 1) at a specific scan angle when a Floquet mode couples into a substrate surface wave. Catch it using an HFSS Unit-Cell Floquet port scan sweep.",
                "tags": ["hfss", "scan_blindness", "lab_debug"],
                "difficulty": "lab_debug",
            },
            {
                "id": "Q6",
                "question": "Why must Active S-parameters rather than passive S11 be checked when designing a phased array?",
                "answer": "When all N ports radiate simultaneously with phase progression Δφ, mutually coupled waves S_mn add coherently at port m, altering its effective input impedance as scan angle changes.",
                "tags": ["active_s_parameters", "mutual_coupling", "lab_debug"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "dBi", "name": "Decibels Isotropic", "convention": "Antenna directivity or gain referenced to an ideal isotropic radiator; always dBi."},
            {"symbol": "dB", "name": "Decibel", "convention": "Relative power ratio for sidelobe level and scan loss; always dB."},
            {"symbol": "λ", "name": "Free-Space Wavelength", "convention": "Wavelength c / f used to normalize element spacing d/λ."},
            {"symbol": "°", "name": "Degree", "convention": "Angular measure for scan angle θ_0, HPBW, and progressive phase Δφ."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "Operating carrier frequency (e.g., 28.0 GHz 5G FR2)."},
            {"symbol": "Ω", "name": "Ohm", "convention": "Active port reference impedance (50 Ω)."},
        ],
    }


def _build_mimo_dgs_isolation(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Preset 5: 5G MIMO Antenna Isolation Using Defected Ground Structures (DGS)."""
    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "mimo_isolation",
        "difficulty_level": "practitioner",
        "keywords": [
            "5G MIMO",
            "n78 band",
            "defected ground structure",
            "DGS",
            "S21 isolation",
            "surface wave suppression",
            "ECC",
        ],
        "intuition": {
            "summary_30s": (
                "Packing multiple 3.5 GHz (5G NR n78) patch antennas tightly on a smartphone or CPE PCB "
                "causes strong mutual coupling (|S21| around -10 to -12 dB) via shared ground-plane currents "
                "and dielectric surface waves, degrading MIMO throughput and Envelope Correlation Coefficient "
                "(ECC). Etching a resonant Defected Ground Structure (DGS)—such as a dumbbell or meander slot—"
                "into the ground plane between the elements creates a localized LC band-stop filter tuned to "
                "3.5 GHz. That stopband chokes off ground currents and surface waves, pushing |S21| below "
                "-25 to -30 dB and driving ECC below 0.01 without increasing antenna spacing."
            ),
            "physical_analogy": (
                "Picture two violin strings mounted close together on the same wooden soundboard: plucking "
                "string 1 vibrates string 2 right through the wood (mutual coupling S21). Cutting a precision "
                "acoustic moat tuned to that exact note between them (the DGS slot) stops the board vibration "
                "dead in its tracks so both strings stay completely independent."
            ),
            "key_takeaways": [
                "Mutual coupling between closely spaced patches travels through two paths: near-field space waves and substrate/ground-plane surface currents.",
                "A dumbbell DGS slot acts as a parallel LC tank in series with the ground current path, introducing a sharp stopband pole at f_0 = 1 / (2π sqrt(L_d C_d)).",
                "Improving isolation |S21| from -12 dB to -28 dB at 3.5 GHz dramatically lowers ECC and restores MIMO diversity gain toward the ideal 10 dB ceiling.",
                "Total Active Reflection Coefficient (TARC) and radiation-pattern ECC must be checked alongside |S21|, because oversized DGS cutouts can leak back-lobe radiation.",
                "Properly tuned DGS preserves |S11| < -10 dB across the 3.3–3.8 GHz n78 band while maintaining high radiation efficiency.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "S-parameter ECC is always exact for real lossy PCB MIMO antennas.",
                    "correction": (
                        "The S-parameter ECC formula assumes 100% lossless antennas; for lossy FR-4 or "
                        "resistor-loaded decouplers, always compute ECC from full 3D complex far-field patterns."
                    ),
                },
                {
                    "misconception": "Making the DGS cutout bigger always improves MIMO performance.",
                    "correction": (
                        "Excessively large ground slots degrade front-to-back ratio (FBR), radiate backward into "
                        "RF shielding cans or user hands, and shift the patch resonant frequency."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "DGS Equivalent Parallel LC Stopband Resonance",
                "latex": r"f_{0} = \frac{1}{2\pi \sqrt{L_d C_d}}, \quad Z_{\mathrm{DGS}}(\omega) = \frac{j \omega L_d}{1 - \omega^2 L_d C_d}",
                "derivation_notes": (
                    "Deflecting ground currents around the etched dumbbell heads adds series inductance L_d, "
                    "while electric fields across the narrow connecting slot add parallel capacitance C_d. "
                    "At resonance f_0, Z_DGS spikes toward infinity, blocking surface currents between ports."
                ),
                "variables": [
                    {"symbol": "f_0", "meaning": "DGS stopband center frequency", "unit": "Hz"},
                    {"symbol": "L_d", "meaning": "Equivalent etched-head inductance", "unit": "H"},
                    {"symbol": "C_d", "meaning": "Equivalent narrow-slot capacitance", "unit": "F"},
                    {"symbol": "Z_DGS", "meaning": "Effective surface impedance of the DGS slot", "unit": "Ω"},
                ],
                "typical_value_example": (
                    "For L_d = 2.58 nH and C_d = 0.80 pF, the DGS stopband centers cleanly at f_0 = 3.50 GHz "
                    "(mid-band of 5G NR n78, 3.3–3.8 GHz)."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Port-to-Port Isolation Improvement in Decibels",
                "latex": r"\mathrm{Isolation}_{\mathrm{dB}} = -20 \log_{10} |S_{21}|, \quad |S_{21}|_{\mathrm{dB}}^{\mathrm{DGS}} = |S_{21}|_{\mathrm{dB}}^{\mathrm{ref}} - \Delta S_{21}",
                "derivation_notes": (
                    "Mutual coupling is quantified by transmission coefficient S21 between Antenna 1 and Antenna 2. "
                    "Adding a resonant DGS adds stopband suppression ΔS21 (typically 12–20 dB) around the n78 target band."
                ),
                "variables": [
                    {"symbol": "S_21", "meaning": "Mutual coupling transmission coefficient between ports", "unit": "dimensionless"},
                    {"symbol": "ΔS_21", "meaning": "Additional isolation depth contributed by DGS", "unit": "dB"},
                ],
                "typical_value_example": (
                    "At spacing d = 0.45 λ (38.5 mm at 3.5 GHz), baseline coupling |S21| = -12.0 dB improves by "
                    "ΔS_21 = 16.0 dB with DGS to |S21| = -28.0 dB (only 0.16% power coupled)."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Envelope Correlation Coefficient (ECC) From S-Parameters",
                "latex": r"\rho_e = \frac{\left| S_{11}^* S_{12} + S_{21}^* S_{22} \right|^2}{\left(1 - |S_{11}|^2 - |S_{21}|^2\right)\left(1 - |S_{22}|^2 - |S_{12}|^2\right)}",
                "derivation_notes": (
                    "Under the uniform isotropic propagation environment and high-efficiency lossless assumption, "
                    "pattern correlation reduces directly to port S-parameters. Both good matching (|S11| < -10 dB) "
                    "and strong isolation (|S21| < -20 dB) are needed for ultra-low ECC."
                ),
                "variables": [
                    {"symbol": "ρ_e", "meaning": "Envelope Correlation Coefficient (target < 0.05)", "unit": "dimensionless"},
                    {"symbol": "S_11", "meaning": "Port 1 input reflection coefficient", "unit": "dimensionless"},
                    {"symbol": "S_21", "meaning": "Mutual coupling from Port 1 to Port 2", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "With |S11| = |S22| = -18 dB (0.126) and DGS-isolated |S21| = -28 dB (0.040), worst-case "
                    "S-parameter ECC <= 0.00010, well below the 5G MIMO benchmark ECC < 0.05."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "MIMO Diversity Gain (DG)",
                "latex": r"\mathrm{DG}_{\mathrm{dB}} = 10 \sqrt{1 - \rho_e^2}",
                "derivation_notes": (
                    "Diversity Gain measures the effective SNR boost obtained from uncorrelated MIMO branches "
                    "in a Rayleigh fading channel, approaching the theoretical maximum of 10.0 dB as ρ_e -> 0."
                ),
                "variables": [
                    {"symbol": "DG_dB", "meaning": "Apparent MIMO diversity gain", "unit": "dB"},
                    {"symbol": "ρ_e", "meaning": "Envelope Correlation Coefficient", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "With ρ_e = 0.00010 after DGS decoupling, DG = 9.999 dB (essentially full 10 dB diversity gain)."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "dgs_depth_db",
                "label": "DGS Suppression Depth",
                "symbol": "ΔS_21",
                "unit": "dB",
                "min": 0.0,
                "max": 25.0,
                "default": 16.0,
                "step": 0.5,
                "description": "Additional stopband isolation provided by the etched DGS slot at 3.5 GHz.",
                "interactive_slider": True,
            },
            {
                "name": "spacing_lambda",
                "label": "Element Spacing",
                "symbol": "d/λ",
                "unit": "λ",
                "min": 0.2,
                "max": 1.0,
                "default": 0.45,
                "step": 0.05,
                "description": "Center-to-center spacing between adjacent 5G MIMO patches in wavelengths.",
                "interactive_slider": True,
            },
            {
                "name": "frequency_ghz",
                "label": "5G n78 Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": 3.3,
                "max": 3.8,
                "default": 3.5,
                "step": 0.05,
                "description": "Operating frequency inside the 5G NR n78 sub-6 GHz band (3.3–3.8 GHz).",
                "interactive_slider": True,
            },
            {
                "name": "eps_r",
                "label": "Substrate Permittivity",
                "symbol": "ε_r",
                "unit": "dimensionless",
                "min": 2.2,
                "max": 4.4,
                "default": 4.4,
                "step": 0.1,
                "description": "PCB dielectric constant (4.4 = standard FR-4; 3.55 = Rogers RO4003C).",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "5G n78 (3.5 GHz) 2-Element MIMO Patch Comparison: Reference vs. DGS Decoupled (d = 0.45 λ)",
            "headers": ["Metric", "Without DGS (Ref)", "With Dumbbell DGS", "5G MIMO Target", "Impact"],
            "rows": [
                ["|S11| at 3.5 GHz", "-16.5 dB", "-18.0 dB", "< -10 dB", "Maintained impedance match"],
                ["|S21| Isolation", "-12.0 dB", "-28.0 dB", "< -20 dB", "+16.0 dB coupling suppression"],
                ["Coupled Power", "6.31%", "0.16%", "< 1.0%", "40x lower port leakage"],
                ["ECC (ρ_e)", "0.048", "< 0.001", "< 0.05", "Near-orthogonal MIMO channels"],
                ["Diversity Gain", "9.99 dB", "10.00 dB", "> 9.95 dB", "Full Rayleigh fading margin"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Plot Surface Current J_surf on the bottom ground plane with Port 1 excited (1 W) and Port 2 terminated in 50 Ω to confirm currents concentrate along the DGS perimeter instead of reaching Port 2.",
                "Always compute ECC from 3D far-field radiation patterns in HFSS Fields Calculator (not S-parameters alone) and verify Radiation Efficiency stays > 75% (to ensure isolation is not fake dielectric loss!).",
                "Check the Front-to-Back Ratio (FBR) after etching the DGS; keep slot widths narrow (< λ_g / 20) so the ground defect acts as a reactive choke rather than a backward-radiating slot antenna.",
            ],
            "hardware_vna_tips": [
                "Use a calibrated 2-port SOLT VNA setup with ferrite beads or quarter-wave sleeves on the coax cables, because stray outer-shield currents on small MIMO PCBs can artificially couple ports by -18 dB.",
                "Measure in an anechoic or reverberation chamber (or clear wooden fixture > 2 λ from metallic benches), since placing a DGS board flat on a metal lab bench shorts out the ground slot!",
                "Check all 4 S-parameters (S11, S22, S21, S12) for reciprocity (S21 ≈ S12) and symmetry across 3.3–3.8 GHz before computing TARC and ECC.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Measured |S21| drops nicely to -28 dB, but measured antenna gain drops by 3 dB",
                    "likely_cause": "DGS slot is acting as a lossy or backward-radiating slot antenna, stealing power from the front beam.",
                    "fix": "Narrow the DGS slot width, switch to a meandered slow-wave DGS, or verify radiation efficiency in HFSS.",
                },
                {
                    "symptom": "DGS isolation notch misses 3.5 GHz and lands at 3.1 GHz",
                    "likely_cause": "Actual PCB ε_r is higher than modeled or dumbbell head area (L_d) is oversized.",
                    "fix": "Trim dumbbell head dimensions (reduces L_d) or slightly widen the central slot gap (reduces C_d) to shift f_0 upward.",
                },
                {
                    "symptom": "Adding DGS detunes patch S11 resonance upward by 150 MHz",
                    "likely_cause": "DGS cutout sits too close under the patch radiating edge, disturbing fringing capacitance.",
                    "fix": "Center the DGS symmetrically in the inter-element gap away from patch edges and re-tune inset feed length.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "mimo_dgs_isolation",
            "render_mode": "canvas_2d",
            "title": "5G n78 MIMO Surface-Wave Suppression via DGS Stopband",
            "subtitle": "Port 1 excitation, coupled ground current attenuation across etched DGS moat, and live |S21|/ECC telemetry",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "patch1_field",
                    "label": "Driven Patch (Port 1)",
                    "color_hex": "#2563EB",
                    "description": "Active 3.5 GHz MIMO patch radiating main energy and launching surface waves.",
                },
                {
                    "id": "dgs_slot",
                    "label": "DGS Stopband Moat",
                    "color_hex": "#DC2626",
                    "description": "Etched dumbbell ground defect creating a resonant high-impedance barrier at 3.5 GHz.",
                },
                {
                    "id": "patch2_coupled",
                    "label": "Victim Patch (Port 2)",
                    "color_hex": "#059669",
                    "description": "Adjacent MIMO element showing dramatically reduced coupled current when DGS is active.",
                },
            ],
            "readout_metrics": [
                {"key": "s21_db", "label": "Mutual Coupling |S21|", "unit": "dB", "formula_note": "Ref coupling - ΔS_21"},
                {"key": "isolation_db", "label": "Port Isolation", "unit": "dB", "formula_note": "-20 log10(|S21|)"},
                {"key": "ecc", "label": "MIMO ECC (ρ_e)", "unit": "dimensionless", "formula_note": "S-param correlation"},
                {"key": "diversity_gain_db", "label": "Diversity Gain", "unit": "dB", "formula_note": "10 sqrt(1 - ρ_e^2)"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "Excitation onset: Port 1 radiates at 3.5 GHz and launches outward substrate surface waves toward Port 2.",
                    "annotation": "ωt = 0° | Port 1 Launch & Ground Current Wavefront",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.4,
                    "caption": "DGS interaction: surface currents encounter the resonant dumbbell slot, circulating locally and reflecting back.",
                    "annotation": "ωt = 144° | DGS LC Stopband Blocks Surface Currents",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.8,
                    "caption": "Steady-state isolation: coupled field at Port 2 drops to -28 dB with ECC < 0.001 and 10.0 dB diversity gain.",
                    "annotation": "ωt = 288° | -28 dB Isolation & Quiet Port 2",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.34,
                    "narration": "Exciting Port 1 at 3.5 GHz drives strong ground-plane surface currents toward the neighboring MIMO element.",
                    "highlight": "Surface-wave coupling from Port 1",
                },
                {
                    "t_start": 0.34,
                    "t_end": 0.67,
                    "narration": "The resonant DGS dumbbell slot acts as an LC band-stop barrier, trapping and attenuating surface waves by 16 dB.",
                    "highlight": "DGS resonant stopband choking",
                },
                {
                    "t_start": 0.67,
                    "t_end": 1.0,
                    "narration": "Port 2 stays quiet below -28 dB |S21|, driving Envelope Correlation Coefficient below 0.001 for clean 5G MIMO.",
                    "highlight": "Low ECC and high diversity gain",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "What are the two physical mechanisms causing mutual coupling |S21| between closely spaced microstrip MIMO patches?",
                "answer": "Near-field space-wave radiation above the substrate and surface-wave / shared ground-plane currents traveling through the dielectric and copper ground.",
                "tags": ["mimo", "mutual_coupling", "surface_waves"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "How is a dumbbell Defected Ground Structure (DGS) modeled as a lumped circuit, and what sets its stopband frequency?",
                "answer": "As a parallel LC tank in series with the ground current path: etched heads provide inductance L_d and the narrow gap provides capacitance C_d, resonating at f_0 = 1 / (2π sqrt(L_d C_d)).",
                "tags": ["dgs", "equivalent_circuit"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "What typical |S21| and ECC values are targeted for 5G NR n78 (3.3–3.8 GHz) MIMO antenna arrays?",
                "answer": "Typically |S21| < -20 dB (ideally < -25 dB), |S11| < -10 dB across 3.3–3.8 GHz, and ECC < 0.05 (hard minimum spec < 0.5).",
                "tags": ["5g_n78", "ecc", "mimo_specs"],
                "difficulty": "applied",
            },
            {
                "id": "Q4",
                "question": "Why can S-parameter ECC give misleadingly optimistic results on a lossy FR-4 DGS antenna?",
                "answer": "S-parameter ECC ignores dielectric and ohmic dissipation; a lossy decoupler absorbs power (making |S21| look small) while ruining radiation efficiency. Always verify ECC from 3D far-field patterns.",
                "tags": ["ecc", "radiation_efficiency", "hfss"],
                "difficulty": "applied",
            },
            {
                "id": "Q5",
                "question": "What happens if you place a PCB containing a DGS ground slot flat on a metallic workbench while measuring S21 on a VNA?",
                "answer": "The metal bench electrically shorts across the etched ground slot, destroying the DGS stopband and reverting |S21| back to poor baseline coupling.",
                "tags": ["vna", "dgs", "lab_debug"],
                "difficulty": "lab_debug",
            },
            {
                "id": "Q6",
                "question": "What trade-off must be monitored in HFSS when enlarging a DGS slot to widen the isolation bandwidth?",
                "answer": "Monitor Front-to-Back Ratio (FBR) and backward radiation; an overly wide DGS behaves like a slot antenna radiating energy behind the ground plane.",
                "tags": ["hfss", "fbr", "lab_debug"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "dB", "name": "Decibel", "convention": "Logarithmic scale for S11, S21 isolation, and diversity gain; always dB."},
            {"symbol": "ECC", "name": "Envelope Correlation Coefficient", "convention": "Dimensionless correlation metric ρ_e in [0, 1]; lower indicates better MIMO independence."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "5G NR n78 carrier frequency unit (3.3–3.8 GHz)."},
            {"symbol": "λ", "name": "Free-Space Wavelength", "convention": "85.65 mm at 3.5 GHz, used to normalize MIMO inter-element spacing."},
            {"symbol": "Ω", "name": "Ohm", "convention": "Port reference impedance (50 Ω) and DGS stopband impedance."},
            {"symbol": "dBi", "name": "Decibels Isotropic", "convention": "Realized MIMO element gain reference."},
        ],
    }


def _build_gpr_monocycle_pulse(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Preset 6: Ground Penetrating Radar (GPR) Gaussian Monocycle Pulse."""
    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "radar_gpr_pulses",
        "difficulty_level": "practitioner",
        "keywords": [
            "GPR",
            "Gaussian monocycle",
            "UWB pulse",
            "soil permittivity",
            "two-way travel time",
            "attenuation",
            "range resolution",
        ],
        "intuition": {
            "summary_30s": (
                "Ground Penetrating Radar (GPR) fires ultra-short, zero-DC Gaussian monocycle pulses "
                "(the first time derivative of a Gaussian bell curve) into the earth to image buried pipes, "
                "rebar, or cavities without digging. Soil relative permittivity ε_r slows the electromagnetic "
                "pulse to v = c / sqrt(ε_r), while soil conductivity σ attenuates it exponentially with depth. "
                "Whenever the pulse hits a buried dielectric contrast, an echo bounces back to the receiver "
                "after a two-way travel time t_twt = 2d / v, letting engineers pinpoint target depth d to "
                "centimeter precision."
            ),
            "physical_analogy": (
                "GPR works like shouting a single crisp hand-clap into a foggy underground canyon: the sharper "
                "your clap (higher center frequency f_c), the finer the details you resolve, but thicker fog "
                "(wet conductive clay) muffles high-pitched claps much faster than a low booming thump."
            ),
            "key_takeaways": [
                "A Gaussian monocycle has zero DC spectral content, allowing UWB bowtie or Vivaldi antennas to radiate it efficiently without ringing.",
                "Subsurface propagation speed drops sharply in wet soil: from ~0.15 m/ns in dry sand (ε_r = 4) to ~0.06 m/ns in saturated clay (ε_r = 25).",
                "Target depth follows directly from two-way travel time: d = v * t_twt / 2 = c * t_twt / (2 sqrt(ε_r)).",
                "Vertical range resolution ΔR ≈ v / (2 B) improves with higher center frequency f_c, creating a strict trade-off against conductive attenuation α.",
                "Echo polarity flips (phase inversion) when transitioning from lower-ε_r soil into a higher-ε_r target (e.g., water pipe or metal rebar, Γ < 0).",
            ],
            "common_misconceptions": [
                {
                    "misconception": "Higher GPR frequency always lets you see deeper underground.",
                    "correction": (
                        "Higher frequency improves spatial resolution ΔR, but dielectric relaxation and scattering "
                        "losses increase sharply with frequency, severely reducing penetration depth."
                    ),
                },
                {
                    "misconception": "A raw Gaussian pulse can be radiated cleanly by a practical GPR antenna.",
                    "correction": (
                        "A unipolar Gaussian pulse peaks at DC (0 Hz), which no antenna can radiate; differentiating "
                        "it once yields the zero-DC Gaussian monocycle matched to real UWB antenna passbands."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "First-Derivative Gaussian Monocycle Waveform",
                "latex": r"s(t) = -A \left(\frac{t}{\tau}\right) \exp\left( \frac{1}{2} - \frac{t^2}{2 \tau^2} \right), \quad f_c = \frac{1}{2\pi \tau}",
                "derivation_notes": (
                    "Differentiating a Gaussian envelope exp(-t^2 / 2τ^2) creates a symmetric bipolar wavelet "
                    "normalized to unit peak ±A at t = ±τ. Its Fourier spectrum |S(f)| vanishes at DC and peaks "
                    "at center frequency f_c = 1 / (2π τ) with ~100% fractional bandwidth."
                ),
                "variables": [
                    {"symbol": "s(t)", "meaning": "Instantaneous transmitted monocycle electric field", "unit": "V/m"},
                    {"symbol": "τ", "meaning": "Pulse width scaling constant", "unit": "s"},
                    {"symbol": "f_c", "meaning": "Peak spectral center frequency", "unit": "Hz"},
                ],
                "typical_value_example": (
                    "For a 1.0 GHz concrete-inspection GPR monocycle, τ = 1 / (2π × 10^9) = 0.159 ns, giving "
                    "peak-to-peak lobe separation 2τ = 0.318 ns."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Soil Wave Velocity and Two-Way Target Travel Time",
                "latex": r"v = \frac{c}{\sqrt{\varepsilon_r}}, \quad t_{\mathrm{twt}} = \frac{2 d}{v} = \frac{2 d \sqrt{\varepsilon_r}}{c}",
                "derivation_notes": (
                    "In low-loss non-magnetic soils (μ_r = 1), phase velocity slows by sqrt(ε_r). Because the "
                    "pulse travels down to depth d and reflects back to the surface receiver, total delay is "
                    "twice the one-way transit time."
                ),
                "variables": [
                    {"symbol": "v", "meaning": "Electromagnetic pulse velocity in soil", "unit": "m/s"},
                    {"symbol": "ε_r", "meaning": "Soil relative permittivity", "unit": "dimensionless"},
                    {"symbol": "d", "meaning": "Buried target depth below ground surface", "unit": "m"},
                    {"symbol": "t_twt", "meaning": "Measured two-way echo arrival time", "unit": "s"},
                ],
                "typical_value_example": (
                    "In moist loam (ε_r = 9.0), v = 0.100 m/ns; a target buried at d = 1.20 m returns its echo "
                    "at t_twt = 2 × 1.20 / 0.100 = 24.0 ns."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Low-Loss Soil Attenuation Constant",
                "latex": r"\alpha \approx \frac{\sigma}{2} \sqrt{\frac{\mu_0}{\varepsilon_0 \varepsilon_r}} = \frac{\sigma \eta_0}{2 \sqrt{\varepsilon_r}}, \quad \alpha_{\mathrm{dB}} = 8.686 \, \alpha",
                "derivation_notes": (
                    "Ohmic soil conductivity σ dissipates pulse energy as exp(-α z) along the path. Converting "
                    "from Np/m to dB/m via 20 log10(e) = 8.686 quantifies two-way conductive loss 2 α_dB d "
                    "in addition to 1/r^2 geometric spreading."
                ),
                "variables": [
                    {"symbol": "α", "meaning": "Attenuation constant in Nepers per meter", "unit": "Np/m"},
                    {"symbol": "α_dB", "meaning": "Attenuation rate in dB per meter", "unit": "dB/m"},
                    {"symbol": "σ", "meaning": "Bulk soil electrical conductivity", "unit": "S/m"},
                ],
                "typical_value_example": (
                    "For σ = 5.0 mS/m (0.005 S/m) and ε_r = 9.0: α = 0.314 Np/m = 2.73 dB/m, producing "
                    "6.55 dB of two-way conductive attenuation to a 1.20 m target."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Subsurface Fresnel Reflection and Range Resolution",
                "latex": r"\Gamma_{\mathrm{target}} = \frac{\sqrt{\varepsilon_{r1}} - \sqrt{\varepsilon_{r2}}}{\sqrt{\varepsilon_{r1}} + \sqrt{\varepsilon_{r2}}}, \quad \Delta R \approx \frac{v}{2 B}",
                "derivation_notes": (
                    "Normal-incidence reflection strength depends on dielectric contrast between host soil ε_r1 "
                    "and target ε_r2 (metallic targets give Γ = -1). Vertical resolution ΔR narrows as soil "
                    "velocity decreases or usable monocycle bandwidth B ≈ f_c increases."
                ),
                "variables": [
                    {"symbol": "Γ_target", "meaning": "Normal-incidence reflection coefficient at target", "unit": "dimensionless"},
                    {"symbol": "ΔR", "meaning": "Minimum resolvable vertical target separation", "unit": "m"},
                    {"symbol": "B", "meaning": "Effective UWB pulse bandwidth", "unit": "Hz"},
                ],
                "typical_value_example": (
                    "A hollow air void (ε_r2 = 1) in ε_r1 = 9 soil gives Γ = +0.50 (-6.02 dB). At f_c ≈ B = 1.0 GHz "
                    "and v = 0.100 m/ns, range resolution is ΔR = 0.050 m (5.0 cm)."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "soil_eps_r",
                "label": "Soil Permittivity",
                "symbol": "ε_r",
                "unit": "dimensionless",
                "min": 2.0,
                "max": 25.0,
                "default": 9.0,
                "step": 0.5,
                "description": "Relative permittivity of host soil (4 = dry sand, 9 = moist loam, 25 = wet clay).",
                "interactive_slider": True,
            },
            {
                "name": "target_depth_m",
                "label": "Target Depth",
                "symbol": "d",
                "unit": "m",
                "min": 0.2,
                "max": 3.0,
                "default": 1.2,
                "step": 0.1,
                "description": "Burial depth of subsurface reflector determining two-way echo delay t_twt.",
                "interactive_slider": True,
            },
            {
                "name": "center_freq_ghz",
                "label": "Pulse Center Freq",
                "symbol": "f_c",
                "unit": "GHz",
                "min": 0.2,
                "max": 2.5,
                "default": 1.0,
                "step": 0.1,
                "description": "Peak spectral frequency of Gaussian monocycle controlling resolution vs. penetration.",
                "interactive_slider": True,
            },
            {
                "name": "soil_conductivity_ms_m",
                "label": "Soil Conductivity",
                "symbol": "σ",
                "unit": "mS/m",
                "min": 0.1,
                "max": 50.0,
                "default": 5.0,
                "step": 0.5,
                "description": "Bulk electrical conductivity governing subsurface attenuation α_dB.",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "Typical GPR Subsurface Media Parameters (at d = 1.20 m, f_c = 1.0 GHz)",
            "headers": ["Medium", "ε_r", "Velocity v (m/ns)", "t_twt at 1.2 m (ns)", "Typical σ (mS/m)", "Attenuation (dB/m)"],
            "rows": [
                ["Dry Sand", "4.0", "0.150", "16.0 ns", "0.5", "0.41 dB/m"],
                ["Dry Concrete", "6.0", "0.122", "19.6 ns", "2.0", "1.34 dB/m"],
                ["Moist Loam (Default)", "9.0", "0.100", "24.0 ns", "5.0", "2.73 dB/m"],
                ["Wet Silt", "16.0", "0.075", "32.0 ns", "15.0", "6.14 dB/m"],
                ["Saturated Clay", "25.0", "0.060", "40.0 ns", "40.0", "13.09 dB/m"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Simulate GPR antennas (resistively loaded bowtie or tapered slot) using HFSS Transient Solver with an explicit Gaussian monocycle excitation so late-time antenna ringing is visible directly in the time domain.",
                "Place the antenna within 1–2 cm of a dispersive dielectric soil half-space (Debye or Cole-Cole ε_r(f) model) bounded by PMLs, because soil loading lowers the antenna's resonant frequency and broadens impedance match.",
                "Evaluate pulse fidelity factor (normalized cross-correlation between transmitted E-field and ideal monocycle derivative) across bore-sight angles to confirm minimal waveform dispersion.",
            ],
            "hardware_vna_tips": [
                "When building a stepped-frequency SFCW GPR on a VNA, verify the frequency step Δf satisfies unambiguous range R_max = v / (2 Δf) so deep echoes do not alias onto shallow targets.",
                "Apply background subtraction (averaging A-scans across a clear patch of soil) to strip out the huge direct air/ground-coupled Tx-to-Rx wave before looking for weak buried echoes.",
                "Calibrate true soil ε_r on-site by fitting the hyperbolic B-scan diffraction tail over a pipe of known diameter rather than guessing permittivity from textbooks.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Late-time oscillatory tail ('ringing') obscures shallow buried targets right after t = 0",
                    "likely_cause": "End reflections on an unloaded dipole/bowtie antenna bouncing back and forth along the arms.",
                    "fix": "Apply Wu-King resistive tapering (chip resistors along bowtie arms) and add an absorber-backed shield cavity.",
                },
                {
                    "symptom": "Estimated pipe depth is off by 30–40% compared to ground truth",
                    "likely_cause": "Assumed dry-soil ε_r = 4 when actual moisture raised ε_r to ~9, slowing wave velocity v.",
                    "fix": "Extract actual velocity v directly via hyperbola fitting in B-scan or CMP (Common Mid-Point) measurement.",
                },
                {
                    "symptom": "Zero target echo visible past 0.5 m in wet clay",
                    "likely_cause": "Severe conductive attenuation (> 12 dB/m) at 1.0 GHz exceeding system dynamic range.",
                    "fix": "Switch to a lower-frequency GPR antenna (200–400 MHz) and increase coherent stack averaging.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "gpr_monocycle_pulse",
            "render_mode": "canvas_2d",
            "title": "GPR Gaussian Monocycle Subsurface Propagation & Target Echo",
            "subtitle": "Downward UWB monocycle pulse entering dielectric soil (ε_r), attenuating, and returning target echo at t_twt",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "tx_pulse",
                    "label": "Downward Monocycle Pulse",
                    "color_hex": "#2563EB",
                    "description": "Zero-DC first-derivative Gaussian wavelet propagating down into soil at v = c/sqrt(ε_r).",
                },
                {
                    "id": "rx_echo",
                    "label": "Reflected Target Echo",
                    "color_hex": "#DC2626",
                    "description": "Attenuated return echo bouncing upward from buried reflector at depth d.",
                },
                {
                    "id": "soil_target",
                    "label": "Buried Dielectric Target",
                    "color_hex": "#D97706",
                    "description": "Subsurface interface generating Fresnel reflection Γ_target.",
                },
            ],
            "readout_metrics": [
                {"key": "velocity_m_ns", "label": "Soil Velocity v", "unit": "m/ns", "formula_note": "0.2998 / sqrt(ε_r)"},
                {"key": "twt_ns", "label": "Two-Way Time", "unit": "ns", "formula_note": "2 d / v"},
                {"key": "atten_db_m", "label": "Soil Loss α_dB", "unit": "dB/m", "formula_note": "8.686 σ η_0 / (2 sqrt(ε_r))"},
                {"key": "range_res_cm", "label": "Resolution ΔR", "unit": "cm", "formula_note": "100 v / (2 f_c)"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.05,
                    "caption": "Pulse launch: bipolar Gaussian monocycle exits the surface Tx antenna and slows to v = 0.100 m/ns in soil.",
                    "annotation": "t = 1.2 ns | Zero-DC Monocycle Enters Soil (ε_r = 9)",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.5,
                    "caption": "Target strike (t = 12.0 ns): attenuated monocycle hits buried target at d = 1.20 m and launches reflected echo.",
                    "annotation": "t = 12.0 ns | Buried Target Impact & Reflection",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.92,
                    "caption": "Echo arrival (t_twt = 24.0 ns): reflected monocycle reaches surface Rx A-scan trace with two-way delay marker.",
                    "annotation": "t = 24.0 ns | A-Scan Echo Detection at t_twt",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.45,
                    "narration": "A crisp bipolar Gaussian monocycle penetrates the soil at reduced speed v = c / sqrt(ε_r) while attenuating by α_dB.",
                    "highlight": "Downward monocycle propagation and loss",
                },
                {
                    "t_start": 0.45,
                    "t_end": 0.72,
                    "narration": "At buried depth d, the dielectric contrast reflects a scaled (or inverted) monocycle echo back toward the surface.",
                    "highlight": "Fresnel target reflection",
                },
                {
                    "t_start": 0.72,
                    "t_end": 1.0,
                    "narration": "The surface Rx records the echo peak at two-way time t_twt = 2d/v, resolving depth to ΔR ≈ v / (2 f_c).",
                    "highlight": "A-scan echo timing and range resolution",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "Why does GPR transmit a Gaussian monocycle (1st derivative) instead of a standard Gaussian bell pulse?",
                "answer": "A Gaussian pulse contains peak energy at DC (0 Hz), which antennas cannot radiate; taking the first derivative yields a zero-DC bipolar monocycle matching UWB antenna passbands.",
                "tags": ["gpr", "monocycle", "uwb"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "A GPR echo arrives at t_twt = 24.0 ns in moist loam (ε_r = 9.0). How deep is the buried pipe?",
                "answer": "v = c / sqrt(9) = 0.100 m/ns; depth d = v * t_twt / 2 = 0.100 × 24.0 / 2 = 1.20 m.",
                "tags": ["gpr", "two_way_time", "velocity"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "How does doubling soil conductivity σ affect low-loss attenuation in dB/m?",
                "answer": "Since α_dB ≈ 8.686 × (σ η_0) / (2 sqrt(ε_r)), doubling soil conductivity doubles attenuation in dB/m, sharply limiting maximum penetration depth.",
                "tags": ["attenuation", "soil_loss"],
                "difficulty": "applied",
            },
            {
                "id": "Q4",
                "question": "What happens to the polarity of the reflected GPR monocycle when hitting a buried metallic pipe compared to a dry air void?",
                "answer": "A metallic pipe acts as a short circuit (Γ = -1), inverting the monocycle polarity, whereas an air void (ε_r2 < ε_r1) gives Γ > 0 with non-inverted polarity.",
                "tags": ["fresnel_reflection", "polarity"],
                "difficulty": "applied",
            },
            {
                "id": "Q5",
                "question": "In a GPR bowtie antenna, how do engineers suppress late-time ringing that masks shallow targets?",
                "answer": "By applying Wu-King resistive loading along the antenna arms (and absorber-backed shielding) to dissipate end reflections instead of letting them bounce back to the feed.",
                "tags": ["hfss", "bowtie", "lab_debug"],
                "difficulty": "lab_debug",
            },
            {
                "id": "Q6",
                "question": "When using a VNA for stepped-frequency GPR, why must the frequency step Δf be kept sufficiently small?",
                "answer": "Unambiguous depth range is R_max = v / (2 Δf); too coarse a Δf causes deep target echoes to alias back into the shallow time window.",
                "tags": ["vna", "sfcw_gpr", "lab_debug"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "ns", "name": "Nanosecond", "convention": "10^-9 s time scale for GPR pulse width τ and two-way travel time t_twt."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "GPR monocycle peak spectral frequency f_c (e.g., 0.2–2.5 GHz)."},
            {"symbol": "dB", "name": "Decibel", "convention": "Attenuation (dB/m) and dynamic range unit; always dB."},
            {"symbol": "mS/m", "name": "Millisiemens per Meter", "convention": "Soil bulk electrical conductivity σ (1 mS/m = 0.001 S/m)."},
            {"symbol": "ε_r", "name": "Relative Permittivity", "convention": "Dimensionless dielectric constant controlling subsurface speed v = c / sqrt(ε_r)."},
            {"symbol": "Ω", "name": "Ohm", "convention": "Wave impedance η = η_0 / sqrt(ε_r) and UWB antenna feed impedance."},
        ],
    }


# Canonical RF/microwave laminate catalog for dynamic query extraction & synthesis
SUBSTRATE_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "name": "Rogers RO4350B",
        "aliases": ("ro4350b", "rogers 4350b", "ro4350", "4350b"),
        "eps_r": 3.48,
        "tan_d": 0.0037,
        "h_mm": 0.762,
    },
    {
        "name": "Rogers RO4003C",
        "aliases": ("ro4003c", "rogers 4003c", "ro4003", "4003c"),
        "eps_r": 3.55,
        "tan_d": 0.0027,
        "h_mm": 0.813,
    },
    {
        "name": "Rogers RT/duroid 5880",
        "aliases": ("rt/duroid 5880", "rt5880", "duroid 5880", "rogers 5880", "5880"),
        "eps_r": 2.20,
        "tan_d": 0.0009,
        "h_mm": 0.787,
    },
    {
        "name": "Rogers RT/duroid 6010",
        "aliases": ("rt/duroid 6010", "rt6010", "duroid 6010", "6010lm", "ro6010"),
        "eps_r": 10.20,
        "tan_d": 0.0023,
        "h_mm": 0.635,
    },
    {
        "name": "Rogers RO3003",
        "aliases": ("ro3003", "rogers 3003", "3003"),
        "eps_r": 3.00,
        "tan_d": 0.0010,
        "h_mm": 0.750,
    },
    {
        "name": "FR-4",
        "aliases": ("fr-4", "fr4"),
        "eps_r": 4.40,
        "tan_d": 0.0200,
        "h_mm": 1.600,
    },
    {
        "name": "Alumina (Al2O3)",
        "aliases": ("alumina", "al2o3"),
        "eps_r": 9.80,
        "tan_d": 0.0002,
        "h_mm": 0.635,
    },
    {
        "name": "Taconic TLY-5",
        "aliases": ("tly-5", "tly5", "taconic"),
        "eps_r": 2.20,
        "tan_d": 0.0009,
        "h_mm": 0.787,
    },
)

_FREQ_RE = re.compile(r"(?<![a-zA-Z0-9_.-])(\d+(?:\.\d+)?)\s*(ghz|mhz|khz|hz)\b", re.IGNORECASE)
_EPS_RE = re.compile(r"(?:\b(?:eps_r|er|dk)|ε_?r)\s*[=:]\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_HEIGHT_MM_RE = re.compile(r"\b(?:h|height|thickness)\s*[=:]\s*(\d+(?:\.\d+)?)\s*(mm|mil)\b", re.IGNORECASE)
_DIST_RE = re.compile(r"(?<![a-zA-Z0-9_.-])(\d+(?:\.\d+)?)\s*(km|meters?|m)\b", re.IGNORECASE)
_Z0_RE = re.compile(r"(?<![a-zA-Z0-9_.-])(\d+(?:\.\d+)?)\s*(?:Ω|ohms?)\b", re.IGNORECASE)


def _freq_bounds(center_ghz: float, *, floor_min: float = 0.1) -> tuple[float, float, float]:
    """Compute schema-valid slider (min, max, step) bracketing any carrier frequency in GHz."""
    c = float(center_ghz)
    if c <= 0.0:
        c = floor_min
    if c < floor_min:
        prec = 9 if c < 1e-4 else (6 if c < 1e-2 else 4)
        f_min = round(c * 0.25, prec)
        if f_min > c:
            f_min = c
        f_max = round(max(c * 2.5, c + 10.0 ** (-prec)), prec)
        if f_max <= f_min:
            f_max = f_min + max(c, 1e-6)
        step = round((f_max - f_min) / 60.0, prec)
        if step <= 0.0:
            step = max(1e-9, (f_max - f_min) / 60.0)
        return f_min, f_max, step

    f_min = round(max(floor_min, c * 0.4), 3)
    if f_min > c:
        f_min = round(c, 6)
    f_max = round(max(f_min + 1.0, c * 1.6), 3)
    if f_max < c:
        f_max = round(c * 1.2, 6)
    step = round(max(0.01, (f_max - f_min) / 60.0), 3)
    return f_min, f_max, step


def _microstrip_50ohm_width_mm(eps_r: float, h_mm: float, z0: float = 50.0) -> float:
    """Hammerstad-Jensen closed-form microstrip trace width for target Z_0 in mm."""
    a_val = (z0 / 60.0) * math.sqrt((eps_r + 1.0) / 2.0) + ((eps_r - 1.0) / (eps_r + 1.0)) * (
        0.23 + 0.11 / eps_r
    )
    b_val = (377.0 * math.pi) / (2.0 * z0 * math.sqrt(eps_r))
    if a_val > 1.52:
        w_over_h = (8.0 * math.exp(a_val)) / (math.exp(2.0 * a_val) - 2.0)
    else:
        w_over_h = (2.0 / math.pi) * (
            b_val - 1.0 - math.log(max(1.01, 2.0 * b_val - 1.0))
            + ((eps_r - 1.0) / (2.0 * eps_r)) * (math.log(max(1.01, b_val - 1.0)) + 0.39 - 0.61 / eps_r)
        )
    return max(0.05, w_over_h * h_mm)


def extract_rf_query_params(text: str) -> dict[str, Any]:
    """Extract RF frequency, substrate, distance, Z_0, and domain subtopic from any prompt."""
    raw = (text or "").strip()
    lower = raw.lower()

    freq_ghz: float | None = None
    f_match = _FREQ_RE.search(raw)
    if f_match:
        val = float(f_match.group(1))
        unit = f_match.group(2).lower()
        if unit == "ghz":
            freq_ghz = val
        elif unit == "mhz":
            freq_ghz = round(val / 1000.0, 6)
        elif unit == "khz":
            freq_ghz = round(val / 1_000_000.0, 9)
        else:
            freq_ghz = round(val / 1_000_000_000.0, 12)

    substrate_name: str | None = None
    eps_r: float | None = None
    tan_d: float | None = None
    h_mm: float | None = None
    for entry in SUBSTRATE_CATALOG:
        if any(alias in lower for alias in entry["aliases"]):
            substrate_name = entry["name"]
            eps_r = float(entry["eps_r"])
            tan_d = float(entry["tan_d"])
            h_mm = float(entry["h_mm"])
            break

    eps_match = _EPS_RE.search(raw)
    if eps_match:
        eps_r = max(1.0, min(30.0, float(eps_match.group(1))))

    h_match = _HEIGHT_MM_RE.search(raw)
    if h_match:
        h_val = float(h_match.group(1))
        h_mm = h_val * 0.0254 if h_match.group(2).lower() == "mil" else h_val

    distance_km: float | None = None
    d_match = _DIST_RE.search(raw)
    if d_match and not re.search(r"\d+(?:\.\d+)?\s*mm\b", lower):
        d_val = float(d_match.group(1))
        d_unit = d_match.group(2).lower()
        distance_km = d_val if d_unit == "km" else round(d_val / 1000.0, 6)
    elif d_match:
        # Prefer explicit km match over substrate mm matches
        for m in _DIST_RE.finditer(raw):
            if m.group(2).lower() == "km":
                distance_km = float(m.group(1))
                break

    z0_ohm = 50.0
    z_match = _Z0_RE.search(raw)
    if z_match:
        z_cand = float(z_match.group(1))
        if 10.0 <= z_cand <= 300.0:
            z0_ohm = z_cand

    has_ebg = any(
        k in lower
        for k in (
            "ebg",
            "metamaterial",
            "high-impedance surface",
            "high impedance surface",
            "mushroom cell",
            "bandgap",
            "band gap",
            "surface wave",
            "surface waves",
        )
    )
    has_hfss_port = (
        any(k in lower for k in ("hfss", "pyaedt", "aedt", "lumped port", "wave port"))
        and any(k in lower for k in ("port", "s11", "s21", "negative", "positive", "passivity", "de-embed", "mesh", "renormal"))
    ) or ("negative s11" in lower or "positive s11" in lower)
    has_wilkinson = any(k in lower for k in ("wilkinson", "power divider", "odd/even", "odd-even", "even-odd", "odd and even"))
    has_link_budget = any(k in lower for k in ("link budget", "fspl", "friis", "backhaul", "path loss", "eirp", "fade margin"))
    has_patch = any(
        k in lower
        for k in (
            "patch",
            "inset",
            "microstrip antenna",
            "dipole",
            "horn",
            "antenna",
            "bandwidth",
            "radiation",
            "monopole",
            "yagi",
            "slot",
        )
    )

    if has_ebg:
        subtopic = "ebg_metamaterial"
    elif has_hfss_port:
        subtopic = "hfss_port_s11"
    elif has_wilkinson:
        subtopic = "wilkinson_divider"
    elif has_link_budget:
        subtopic = "link_budget"
    elif has_patch:
        subtopic = "inset_patch" if any(k in lower for k in ("inset", "design", "patch")) else "patch_general"
    else:
        subtopic = "general_rf"

    return {
        "frequency_ghz": freq_ghz,
        "substrate_name": substrate_name,
        "eps_r": eps_r,
        "tan_d": tan_d,
        "substrate_h_mm": h_mm,
        "distance_km": distance_km,
        "z0_ohm": z0_ohm,
        "subtopic": subtopic,
    }


def compute_patch_design(freq_ghz: float, eps_r: float, h_mm: float, z0_ohm: float = 50.0) -> dict[str, float]:
    """Compute rectangular inset-fed microstrip patch dimensions and input resistance."""
    c0 = 2.99792458e8
    f_hz = max(0.05, freq_ghz) * 1e9
    lam0_mm = (c0 / f_hz) * 1e3
    w_mm = (c0 / (2.0 * f_hz)) * math.sqrt(2.0 / (eps_r + 1.0)) * 1e3
    eps_eff = (eps_r + 1.0) / 2.0 + ((eps_r - 1.0) / 2.0) / math.sqrt(1.0 + 12.0 * (h_mm / w_mm))
    delta_l_mm = (
        0.412
        * h_mm
        * ((eps_eff + 0.3) * ((w_mm / h_mm) + 0.264))
        / ((eps_eff - 0.258) * ((w_mm / h_mm) + 0.8))
    )
    l_eff_mm = (c0 / (2.0 * f_hz * math.sqrt(eps_eff))) * 1e3
    l_mm = max(0.5, l_eff_mm - 2.0 * delta_l_mm)
    k0_h = (2.0 * math.pi / lam0_mm) * h_mm
    g1 = (w_mm / (120.0 * lam0_mm)) * max(0.1, 1.0 - (k0_h**2) / 24.0)
    r_in_edge = 1.0 / (2.0 * g1)
    ratio = min(0.99, max(0.02, z0_ohm / max(z0_ohm + 1.0, r_in_edge)))
    y0_mm = (l_mm / math.pi) * math.acos(math.sqrt(ratio))
    w50_mm = _microstrip_50ohm_width_mm(eps_r, h_mm, z0_ohm)
    h_over_lam0 = h_mm / lam0_mm
    fbw_pct = 3.77 * ((eps_r - 1.0) / (eps_r**2)) * (w_mm / max(0.1, l_eff_mm)) * h_over_lam0 * 100.0
    q_total = 1.0 / (math.sqrt(2.0) * max(1e-4, fbw_pct / 100.0))
    bw_mhz = freq_ghz * 1000.0 * (fbw_pct / 100.0)
    return {
        "lam0_mm": lam0_mm,
        "w_mm": w_mm,
        "eps_eff": eps_eff,
        "delta_l_mm": delta_l_mm,
        "l_eff_mm": l_eff_mm,
        "l_mm": l_mm,
        "r_in_edge_ohm": r_in_edge,
        "y0_mm": y0_mm,
        "w50_mm": w50_mm,
        "h_over_lam0": h_over_lam0,
        "fbw_pct": fbw_pct,
        "q_total": q_total,
        "bw_mhz": bw_mhz,
    }


def _assemble_generic_concept(
    *,
    topic_title: str,
    topic_slug: str,
    domain_category: str,
    keywords: list[str],
    intuition: dict[str, Any],
    equations: list[dict[str, Any]],
    physical_parameters: list[dict[str, Any]],
    summary_table: dict[str, Any],
    hfss_lab_insights: dict[str, Any],
    storyboard_title: str,
    storyboard_subtitle: str,
    visual_elements: list[dict[str, str]],
    readout_metrics: list[dict[str, str]],
    keyframes: dict[str, dict[str, Any]],
    beats: list[dict[str, Any]],
    cue_cards: list[dict[str, Any]],
    units_glossary: list[dict[str, str]],
) -> dict[str, Any]:
    """Assemble a schema-compliant generic_rf_wave concept bundle without duplicating boilerplate."""
    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": domain_category,
        "difficulty_level": "graduate",
        "keywords": keywords,
        "intuition": intuition,
        "equations": equations,
        "physical_parameters": physical_parameters,
        "summary_table": summary_table,
        "hfss_lab_insights": hfss_lab_insights,
        "motion_storyboard": {
            "engine_type": "generic_rf_wave",
            "render_mode": "canvas_2d",
            "title": storyboard_title,
            "subtitle": storyboard_subtitle,
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": visual_elements,
            "readout_metrics": readout_metrics,
            "keyframe_timestamps": keyframes,
            "beats": beats,
        },
        "cue_cards": cue_cards,
        "units_glossary": units_glossary,
    }


def _build_wilkinson_concept(topic_title: str, topic_slug: str, parsed: dict[str, Any]) -> dict[str, Any]:
    """Dynamic builder for Wilkinson Power Divider & Odd/Even Mode Analysis."""
    f_ghz = parsed["frequency_ghz"] or 2.4
    sub_name = parsed["substrate_name"] or "Rogers RO4350B"
    eps_r = parsed["eps_r"] or 3.48
    h_mm = parsed["substrate_h_mm"] or 0.762
    z0 = parsed["z0_ohm"]
    z_arm = z0 * math.sqrt(2.0)
    r_iso = 2.0 * z0
    eps_eff = (eps_r + 1.0) / 2.0 + ((eps_r - 1.0) / 2.0) / math.sqrt(1.0 + 12.0 * (h_mm / 1.5))
    c0 = 2.99792458e8
    lam_g_mm = (c0 / (f_ghz * 1e9 * math.sqrt(eps_eff))) * 1e3
    qw_mm = lam_g_mm / 4.0
    f_min, f_max, f_step = _freq_bounds(f_ghz)

    return _assemble_generic_concept(
        topic_title=topic_title,
        topic_slug=topic_slug,
        domain_category="impedance_matching",
        keywords=[
            "Wilkinson power divider",
            "odd-even mode analysis",
            "quarter-wave transformer",
            "port isolation",
            "S-parameters",
            sub_name,
        ],
        intuition={
            "summary_30s": (
                f"{topic_title} splits an input signal into two equal, in-phase outputs (S21 = S31 = -3.01 dB) "
                f"while maintaining high output-to-output isolation (S23 -> 0) and matched {z0:.0f} Ω ports. "
                "Because a lossless 3-port reciprocal network cannot be matched at all ports simultaneously, "
                f"the Wilkinson divider adds a {r_iso:.1f} Ω isolation resistor across its λ_g/4 branches "
                f"({z_arm:.2f} Ω each). By odd/even mode superposition, even-mode waves leave the resistor open "
                "(zero loss!), while odd-mode reflections are completely absorbed by the resistor."
            ),
            "physical_analogy": (
                "Think of a symmetric Y-fork in a water channel bridged by a sponge damper between the two exit "
                "branches: when an equal flow enters from the stem (even mode), water pressure is identical on "
                "both sides of the sponge so zero water crosses or wastes energy in it; when a back-splash pushes "
                "into only one exit (odd mode), pressure differs across the bridge and the sponge absorbs the echo."
            ),
            "key_takeaways": [
                f"Each quarter-wave branch has characteristic impedance Z_arm = sqrt(2) Z_0 = {z_arm:.2f} Ω and length λ_g/4 = {qw_mm:.2f} mm at {f_ghz:.2f} GHz on {sub_name}.",
                f"The bridging isolation resistor R_iso = 2 Z_0 = {r_iso:.1f} Ω dissipates zero power during ideal equal in-phase power division.",
                "Even-mode excitation turns the symmetry plane into a Magnetic Wall (open circuit), splitting R_iso -> open and transforming 2 Z_0 -> Z_arm^2 / (2 Z_0) = Z_0.",
                "Odd-mode excitation turns the symmetry plane into an Electric Wall (virtual ground), placing R_iso / 2 = Z_0 directly across each output port for S22 = S33 = 0 and S23 = 0.",
                "Usable 20 dB isolation bandwidth of a single-section Wilkinson is roughly 20–30% around f_0; multi-section topologies widen it to multi-octave coverage.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "Half the input power is burned inside the 100 Ω isolation resistor during normal power splitting.",
                    "correction": (
                        "In normal Port 1 excitation (pure even mode), voltages at Port 2 and Port 3 are equal in "
                        "amplitude and phase, so zero current flows through R_iso and insertion loss is ideally 3.01 dB."
                    ),
                },
                {
                    "misconception": "Any resistive 3-port tee gives the same isolation and 3 dB split as a Wilkinson divider.",
                    "correction": (
                        "A resistive 3-port tee wastes 50% of input power in resistors (6 dB insertion loss per port) "
                        "and has only 6 dB isolation, whereas a Wilkinson achieves 3.01 dB split and > 20 dB isolation."
                    ),
                },
            ],
        },
        equations=[
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Wilkinson Branch Impedance & Isolation Resistor",
                "latex": r"Z_{\mathrm{arm}} = \sqrt{2}\, Z_0, \quad R_{\mathrm{iso}} = 2 Z_0, \quad l = \frac{\lambda_g}{4} = \frac{c}{4 f_0 \sqrt{\varepsilon_{\mathrm{eff}}}}",
                "derivation_notes": (
                    "Quarter-wave impedance inversion maps each 2 Z_0 even-mode termination back to Z_0 in parallel "
                    "at the input junction, while odd-mode virtual ground places R_iso / 2 = Z_0 at each output."
                ),
                "variables": [
                    {"symbol": "Z_arm", "meaning": "Quarter-wave branch impedance", "unit": "Ω"},
                    {"symbol": "R_iso", "meaning": "Isolation resistor across output ports", "unit": "Ω"},
                    {"symbol": "Z_0", "meaning": "System port impedance", "unit": "Ω"},
                    {"symbol": "λ_g", "meaning": "Guided microstrip wavelength", "unit": "m"},
                ],
                "typical_value_example": (
                    f"For Z_0 = {z0:.0f} Ω at {f_ghz:.2f} GHz on {sub_name} (ε_r = {eps_r:.2f}): "
                    f"Z_arm = {z_arm:.2f} Ω, R_iso = {r_iso:.1f} Ω, and quarter-wave arm length = {qw_mm:.2f} mm."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Even-Mode Input Match Condition (Symmetry Plane Open)",
                "latex": r"Z_{\mathrm{in,even}} = \frac{Z_{\mathrm{arm}}^2}{Z_{\mathrm{term,even}}} = \frac{2 Z_0^2}{Z_0} = 2 Z_0 \Rightarrow Z_{\mathrm{in,1}} = \frac{2 Z_0}{2} = Z_0",
                "derivation_notes": (
                    "Bisecting the symmetric circuit with equal in-phase sources at Ports 2 and 3 places an open "
                    "circuit on the centerline: Port 1 splits into 2 Z_0 per half-circuit and R_iso carries zero current."
                ),
                "variables": [
                    {"symbol": "Z_in,even", "meaning": "Input impedance of one even-mode half-circuit", "unit": "Ω"},
                    {"symbol": "Z_in,1", "meaning": "Parallel combination at Port 1", "unit": "Ω"},
                ],
                "typical_value_example": (
                    f"Each {z_arm:.2f} Ω quarter-wave line transforms {z0:.0f} Ω to {2*z0:.0f} Ω; "
                    f"in parallel at Port 1, ({2*z0:.0f} || {2*z0:.0f}) = {z0:.0f} Ω (S11 = 0)."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Odd-Mode Output Match & Port Isolation (Virtual Ground)",
                "latex": r"Z_{\mathrm{in,odd}} = \left(\frac{R_{\mathrm{iso}}}{2}\right) \parallel \left(j Z_{\mathrm{arm}} \tan\frac{\pi}{2}\right) = \frac{R_{\mathrm{iso}}}{2} = Z_0",
                "derivation_notes": (
                    "Applying antisymmetric +1 V / -1 V excitations at Ports 2 and 3 creates a virtual short at "
                    "Port 1 and the center of R_iso. A shorted λ_g/4 stub acts as an open circuit, leaving R_iso/2."
                ),
                "variables": [
                    {"symbol": "Z_in,odd", "meaning": "Odd-mode input impedance looking into Port 2 or 3", "unit": "Ω"},
                    {"symbol": "R_iso/2", "meaning": "Half-resistor to virtual ground", "unit": "Ω"},
                ],
                "typical_value_example": (
                    f"With R_iso = {r_iso:.1f} Ω, each port sees {r_iso/2:.1f} Ω in parallel with an open-circuited "
                    f"shorted λ_g/4 stub at {f_ghz:.2f} GHz, yielding Γ_odd = 0."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Ideal 3-Port Scattering Matrix at Design Frequency",
                "latex": r"S_{11} = S_{22} = S_{33} = S_{23} = 0, \quad S_{21} = S_{31} = \frac{-j}{\sqrt{2}}, \quad |S_{21}|_{\mathrm{dB}} = -3.01\,\mathrm{dB}",
                "derivation_notes": (
                    "Combining Γ_even = 0 and Γ_odd = 0 yields matched ports (S11 = S22 = S33 = 0), ideal isolation "
                    "S23 = (Γ_even - Γ_odd)/2 = 0, and -90° quarter-wave transmission phase to Ports 2 and 3."
                ),
                "variables": [
                    {"symbol": "S_21", "meaning": "Forward transmission to Port 2", "unit": "dimensionless"},
                    {"symbol": "S_23", "meaning": "Isolation between output Ports 2 and 3", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "At center frequency f_0, |S21| = |S31| = -3.01 dB (-3.2 dB including microstrip copper/dielectric loss) and |S23| < -25 dB."
                ),
            },
        ],
        physical_parameters=[
            {
                "name": "frequency_ghz",
                "label": "Center Frequency",
                "symbol": "f_0",
                "unit": "GHz",
                "min": f_min,
                "max": f_max,
                "default": f_ghz,
                "step": f_step,
                "description": "Quarter-wave resonance frequency setting arm length λ_g/4 and isolation peak.",
                "interactive_slider": True,
            },
            {
                "name": "eps_r",
                "label": "Substrate Permittivity",
                "symbol": "ε_r",
                "unit": "dimensionless",
                "min": 1.2,
                "max": 10.5,
                "default": eps_r,
                "step": 0.1,
                "description": f"Dielectric permittivity ({sub_name} default ε_r = {eps_r:.2f}) scaling guided wavelength.",
                "interactive_slider": True,
            },
            {
                "name": "attenuation_db_m",
                "label": "Branch Loss Rate",
                "symbol": "α_dB",
                "unit": "dB/m",
                "min": 0.0,
                "max": 10.0,
                "default": 1.5,
                "step": 0.2,
                "description": "Microstrip trace attenuation along the quarter-wave branches.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "System Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25.0,
                "max": 100.0,
                "default": z0,
                "step": 1.0,
                "description": f"Nominal port impedance ({z0:.0f} Ω -> Z_arm = {z_arm:.2f} Ω, R_iso = {r_iso:.0f} Ω).",
                "interactive_slider": False,
            },
        ],
        summary_table={
            "caption": f"Wilkinson Divider Design Parameters at {f_ghz:.2f} GHz on {sub_name} (Z_0 = {z0:.0f} Ω)",
            "headers": ["Parameter", "Formula", "Computed Value", "Mode / Role"],
            "rows": [
                ["Branch Impedance Z_arm", "sqrt(2) * Z_0", f"{z_arm:.2f} Ω", "Even-mode λ_g/4 match"],
                ["Isolation Resistor R_iso", "2 * Z_0", f"{r_iso:.1f} Ω", "Odd-mode termination"],
                ["Arm Electrical Length", "λ_g / 4", f"{qw_mm:.2f} mm", "90° phase shift at f_0"],
                ["Ideal Split Loss |S21|", "-10 log10(2)", "-3.01 dB", "Equal in-phase division"],
            ],
        },
        hfss_lab_insights={
            "ansys_hfss_setup": [
                "Model the 100 Ω isolation resistor as a small Lumped RLC boundary sheet (e.g., 0402 pad gap) bridging the two 70.71 Ω output tips rather than an ideal zero-length point, so parasitic gap reactance is captured.",
                "Keep the gap between the two curved/mitered 70.71 Ω arms small enough to fit a 0402/0603 chip resistor without adding inductive lead stubs at GHz frequencies.",
                "Plot odd- and even-mode S-parameters (or driven Ports 1, 2, 3) and verify |S23| < -20 dB and |S11| < -20 dB align at the exact same center frequency f_0.",
            ],
            "hardware_vna_tips": [
                "On a 2-port VNA, always terminate the unused third port in a precision 50 Ω calibration load when measuring S21, S31, or S23 isolation!",
                "Use an RF-rated thin-film 100 Ω 0402 resistor (low parasitic inductance/capacitance) rather than a thick-film wirewound or oversized 1206 part above 2 GHz.",
                "Check phase balance |∠S21 - ∠S31| (should be < 2°) alongside amplitude balance |S21 - S31| (< 0.2 dB) across the band.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Port 2-to-3 isolation S23 peaks at a higher or lower frequency than input return loss S11",
                    "likely_cause": "Parasitic series inductance of the 100 Ω resistor footprint or junction T-discontinuity shifts odd-mode resonance relative to even-mode length.",
                    "fix": "Add symmetric chamfering at the Port 1 Y-junction and tune branch length/resistor pad spacing in HFSS Optimetrics.",
                },
                {
                    "symptom": "Insertion loss S21 is -4.5 dB instead of -3.2 dB with poor S23 isolation (-10 dB)",
                    "likely_cause": "Wrong resistor value soldered (e.g., 50 Ω instead of 100 Ω) or cold solder joint leaving R_iso open.",
                    "fix": "Verify R_iso = 100 Ω DC resistance across pads (accounting for DC isolation if DC-blocked) and reflow solder joint.",
                },
                {
                    "symptom": "Asymmetric split between Port 2 and Port 3 (> 0.5 dB imbalance)",
                    "likely_cause": "Asymmetric PCB trace routing or unequal SMA launch soldering.",
                    "fix": "Enforce strict mirror symmetry in layout and check connector launches with VNA TDR.",
                },
            ],
        },
        storyboard_title=f"{topic_title} — Even/Odd Wave & Quarter-Wave Splitting",
        storyboard_subtitle=f"70.71 Ω quarter-wave arms at {f_ghz:.2f} GHz on {sub_name} with 100 Ω odd-mode isolation",
        visual_elements=[
            {"id": "e_wave", "label": "Even-Mode Wave", "color_hex": "#2563EB", "description": "In-phase signal splitting equally into both 70.71 Ω branches."},
            {"id": "h_wave", "label": "Odd-Mode Wave", "color_hex": "#DC2626", "description": "Antisymmetric reflection absorbed cleanly by R_iso = 100 Ω."},
            {"id": "atten_env", "label": "Branch Envelope", "color_hex": "#059669", "description": "Quarter-wave standing/traveling profile along the arms."},
        ],
        readout_metrics=[
            {"key": "frequency_ghz", "label": "Center Freq f_0", "unit": "GHz", "formula_note": "Design frequency"},
            {"key": "lambda_g_mm", "label": "Guided λ_g", "unit": "mm", "formula_note": "c / (f_0 sqrt(ε_eff))"},
            {"key": "vp_over_c", "label": "Speed v_p / c", "unit": "dimensionless", "formula_note": "1 / sqrt(ε_r)"},
            {"key": "eta_ohm", "label": "Impedance η", "unit": "Ω", "formula_note": "376.73 / sqrt(ε_r)"},
        ],
        keyframes={
            "frame_start": {"filename": "frame_start.png", "t_norm": 0.0, "caption": f"Cycle start at {f_ghz:.2f} GHz: input wave enters Port 1 matched to {z0:.0f} Ω.", "annotation": "ωt = 0° | Input Match (Even Mode)"},
            "frame_mid": {"filename": "frame_mid.png", "t_norm": 0.25, "caption": f"Quarter-wave delay along {qw_mm:.2f} mm ({z_arm:.2f} Ω) arms produces 90° phase shift.", "annotation": "ωt = 90° | λ_g/4 Transformation"},
            "frame_peak": {"filename": "frame_peak.png", "t_norm": 0.5, "caption": f"Balanced -3.01 dB outputs at Ports 2 & 3 with {r_iso:.0f} Ω odd-mode isolation.", "annotation": "ωt = 180° | Isolated Output Split"},
        },
        beats=[
            {"t_start": 0.0, "t_end": 0.34, "narration": f"Even-mode signals enter Port 1 and split equally down twin {z_arm:.2f} Ω quarter-wave arms.", "highlight": "Even-mode 3.01 dB power division"},
            {"t_start": 0.34, "t_end": 0.67, "narration": "Zero voltage difference across R_iso during balanced operation keeps insertion loss minimal.", "highlight": "Virtual open across 100 Ω resistor"},
            {"t_start": 0.67, "t_end": 1.0, "narration": f"Odd-mode reflections see a virtual ground and dissipate cleanly in R_iso/2 = {z0:.0f} Ω.", "highlight": "Odd-mode port isolation"},
        ],
        cue_cards=[
            {"id": "Q1", "question": f"For a {z0:.0f} Ω Wilkinson divider, what are the required branch impedance Z_arm and isolation resistor R_iso?", "answer": f"Z_arm = sqrt(2) * {z0:.0f} = {z_arm:.2f} Ω and R_iso = 2 * {z0:.0f} = {r_iso:.1f} Ω.", "tags": ["wilkinson", "impedance"], "difficulty": "core"},
            {"id": "Q2", "question": "Why does an ideal Wilkinson divider not lose half its power in the 100 Ω resistor when fed at Port 1?", "answer": "Port 1 excites pure even mode: Ports 2 and 3 have equal voltage and phase, so zero voltage drops across R_iso and zero power is dissipated.", "tags": ["even_mode", "wilkinson"], "difficulty": "core"},
            {"id": "Q3", "question": "In odd-mode analysis (+1 V at Port 2, -1 V at Port 3), what boundary condition appears along the center symmetry plane?", "answer": "An electric wall (virtual ground, V = 0) appears at Port 1 and at the midpoint of R_iso, terminating each half-circuit in R_iso/2 = 50 Ω.", "tags": ["odd_mode", "isolation"], "difficulty": "core"},
            {"id": "Q4", "question": "What happens to the shorted quarter-wave transmission line stub seen at Port 2 during odd-mode excitation at f_0?", "answer": "A λ_g/4 line terminated in a virtual short at Port 1 transforms to an infinite open-circuit impedance at Port 2, leaving only R_iso/2 = 50 Ω.", "tags": ["quarter_wave", "odd_mode"], "difficulty": "applied"},
            {"id": "Q5", "question": "On a 2-port VNA, what is the critical setup rule when measuring S21 or S23 of a 3-port Wilkinson divider?", "answer": "Terminate the unused third port with a precision 50 Ω load; leaving it open reflects energy back and corrupts both S21 and S23.", "tags": ["vna", "lab_debug"], "difficulty": "lab_debug"},
        ],
        units_glossary=[
            {"symbol": "Ω", "name": "Ohm", "convention": f"System ({z0:.0f} Ω), branch ({z_arm:.2f} Ω), and isolation ({r_iso:.0f} Ω) impedance."},
            {"symbol": "dB", "name": "Decibel", "convention": "Logarithmic S-parameter scale (-3.01 dB split, > 20 dB isolation)."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "Center operating frequency unit."},
            {"symbol": "λ", "name": "Guided Wavelength", "convention": "Microstrip wavelength setting quarter-wave arm length λ_g/4."},
        ],
    )


def _build_hfss_port_s11_concept(topic_title: str, topic_slug: str, parsed: dict[str, Any]) -> dict[str, Any]:
    """Dynamic builder for HFSS Lumped Port / Negative S11 & Passivity Diagnostics."""
    f_ghz = parsed["frequency_ghz"] or 2.4
    eps_r = parsed["eps_r"] or 3.48
    z0 = parsed["z0_ohm"]
    f_min, f_max, f_step = _freq_bounds(f_ghz)

    return _assemble_generic_concept(
        topic_title=topic_title,
        topic_slug=topic_slug,
        domain_category="transmission_lines",
        keywords=[
            "HFSS lumped port",
            "negative S11",
            "passivity",
            "integration line",
            "return loss",
            "port renormalization",
        ],
        intuition={
            "summary_30s": (
                f"When diagnosing '{topic_title}', first separate log-magnitude dB from linear/real S11! "
                "In decibels, S11 (dB) = 20 log10(|Γ|) MUST be negative (e.g., -10 dB to -30 dB) for any passive "
                "antenna or circuit because |Γ| <= 1; positive S11 (dB) > 0 dB is non-physical and signals a mesh "
                "or port-boundary error. Conversely, if linear complex S11 has a negative real part (Re(Γ) < 0), "
                "the port sees Z_in < Z_0, a capacitive reactance, or a reversed/oversized lumped-port integration line."
            ),
            "physical_analogy": (
                "Think of S11 in dB like an echo volume meter relative to your shout: a softer echo is always a "
                "negative dB number (-15 dB means almost no echo). A positive dB echo would mean the wall created "
                "free energy out of nowhere—a sure sign the measurement microphone (HFSS lumped port) is miswired."
            ),
            "key_takeaways": [
                "S11 in dB = 20 log10(|Γ|) is ALWAYS <= 0 dB for passive structures; -10 dB means 10% power reflected (90% accepted), and -20 dB means 1% reflected.",
                "If S11 in dB rises above 0 dB (|S11| > 1), HFSS has violated passivity due to under-converged meshing, an airbox closer than λ_0/4, or a lumped port intersecting PEC.",
                "If linear Re(S11) < 0 (Γ < 0, phase near 180°), the load impedance is lower than Z_0 (Z_in < 50 Ω) or the lumped-port integration line / de-embedding phase is shifted.",
                "Every HFSS lumped port must span cleanly between signal trace and reference ground, with its integration line pointing strictly from ground to signal and width <= λ_g/10.",
                "Always verify Passivity (|S11|^2 + |S21|^2 <= 1) and run a Discrete frequency point when an Interpolating sweep produces spikes > 0 dB.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "A negative S11 value in dB (like -18 dB) indicates an error or negative resistance in HFSS.",
                    "correction": (
                        "False: passive reflection magnitude satisfies 0 <= |S11| <= 1, so 20 log10(|S11|) is always "
                        "negative (or 0 dB for total reflection). More negative dB means better impedance matching."
                    ),
                },
                {
                    "misconception": "A lumped port can be placed anywhere as an arbitrary huge sheet without affecting impedance.",
                    "correction": (
                        "An oversized lumped port sheet acts as an unintended radiating/inductive aperture and couples "
                        "parasitic shunt capacitance, skewing both Re(S11) and resonant frequency."
                    ),
                },
            ],
        },
        equations=[
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Passive Reflection Coefficient & Negative dB Convention",
                "latex": r"S_{11,\mathrm{dB}} = 20 \log_{10} |\Gamma| \leq 0\,\mathrm{dB}, \quad |\Gamma| = \left|\frac{Z_{\mathrm{in}} - Z_0}{Z_{\mathrm{in}} + Z_0}\right| \leq 1",
                "derivation_notes": (
                    "Energy conservation requires reflected power |Γ|^2 P_inc <= P_inc for passive networks, forcing "
                    "log-magnitude S11 (dB) to be negative everywhere except lossless open/short extremes (0 dB)."
                ),
                "variables": [
                    {"symbol": "S_11,dB", "meaning": "Input reflection coefficient in decibels", "unit": "dB"},
                    {"symbol": "Γ", "meaning": "Complex linear reflection coefficient", "unit": "dimensionless"},
                    {"symbol": "Z_in", "meaning": "Simulated port input impedance", "unit": "Ω"},
                    {"symbol": "Z_0", "meaning": "Port renormalization impedance", "unit": "Ω"},
                ],
                "typical_value_example": (
                    f"At Z_0 = {z0:.0f} Ω, a matched antenna with Z_in = 45 + j3 Ω gives Γ = -0.051 + j0.033 "
                    "(negative real part!) and S11 = 20 log10(0.061) = -24.3 dB."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Linear Negative Real S11 When Z_in < Z_0",
                "latex": r"\mathrm{Re}(\Gamma) < 0 \Leftrightarrow |Z_{\mathrm{in}}|^2 < Z_0^2 \quad (\mathrm{e.g.,}\; R_{\mathrm{in}} < Z_0)",
                "derivation_notes": (
                    "Expanding Γ = (Z_in - Z_0)/(Z_in + Z_0) shows its real part is (|Z_in|^2 - Z_0^2)/|Z_in + Z_0|^2, "
                    "which turns negative whenever the DUT presents lower impedance than the 50 Ω port reference."
                ),
                "variables": [
                    {"symbol": "Re(Γ)", "meaning": "Real part of linear complex S11", "unit": "dimensionless"},
                    {"symbol": "|Z_in|", "meaning": "Magnitude of port input impedance", "unit": "Ω"},
                ],
                "typical_value_example": (
                    "A 25 Ω load on a 50 Ω lumped port yields linear S11 = -0.333 ∠ 180° and S11 = -9.54 dB."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "HFSS Passivity & Unitarity Check",
                "latex": r"\sum_{i=1}^{N} |S_{i1}|^2 \leq 1 \quad (\mathrm{1-port:}\; |S_{11}| \leq 1)",
                "derivation_notes": (
                    "Checking passivity across all sweep points immediately flags numerical errors from coarse meshes, "
                    "poor radiation boundaries, or unstable interpolating sweeps."
                ),
                "variables": [
                    {"symbol": "|S_i1|^2", "meaning": "Normalized power scattered into port i from port 1", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "If HFSS plots S11 = +0.4 dB (|Γ| = 1.047), |S11|^2 = 1.096 > 1 indicates numerical non-passivity."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Lumped Port Parasitic Inductance & Airbox Clearance",
                "latex": r"d_{\mathrm{airbox}} \geq \frac{\lambda_0}{4} = \frac{c}{4 f_{\mathrm{min}}}, \quad w_{\mathrm{port}} \ll \frac{\lambda_g}{10}",
                "derivation_notes": (
                    "Placing a radiation boundary closer than λ_0/4 corrupts reactive near fields and port impedance; "
                    "keeping the lumped port sheet compact avoids excess parasitic inductance L_port."
                ),
                "variables": [
                    {"symbol": "d_airbox", "meaning": "Minimum spacing from radiator to radiation/PML box", "unit": "m"},
                    {"symbol": "w_port", "meaning": "Lumped port sheet width", "unit": "m"},
                ],
                "typical_value_example": (
                    f"At f = {f_ghz:.2f} GHz, λ_0/4 = {299.792458 / (4.0 * f_ghz):.1f} mm minimum airbox clearance."
                ),
            },
        ],
        physical_parameters=[
            {
                "name": "frequency_ghz",
                "label": "Sweep Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": f_min,
                "max": f_max,
                "default": f_ghz,
                "step": f_step,
                "description": "Simulation frequency for checking airbox λ_0/4 clearance and port electrical size.",
                "interactive_slider": True,
            },
            {
                "name": "eps_r",
                "label": "Substrate Permittivity",
                "symbol": "ε_r",
                "unit": "dimensionless",
                "min": 1.0,
                "max": 10.5,
                "default": eps_r,
                "step": 0.1,
                "description": "Substrate permittivity governing trace impedance and guided wavelength λ_g.",
                "interactive_slider": True,
            },
            {
                "name": "attenuation_db_m",
                "label": "Line Loss Rate",
                "symbol": "α_dB",
                "unit": "dB/m",
                "min": 0.0,
                "max": 10.0,
                "default": 1.2,
                "step": 0.2,
                "description": "Feed attenuation damping reflected port amplitude.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "Port Renorm Z_0",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25.0,
                "max": 100.0,
                "default": z0,
                "step": 1.0,
                "description": "HFSS Lumped Port renormalization impedance.",
                "interactive_slider": False,
            },
        ],
        summary_table={
            "caption": "Interpreting S11 Signs & Values in Ansys HFSS Lumped Port Reports",
            "headers": ["Report Quantity", "Observed Value", "Physical Meaning", "Action Needed"],
            "rows": [
                ["dB(S(1,1))", "-15 dB to -30 dB", "Good 50 Ω match (|Γ| = 0.03–0.18)", "Normal passive behavior; none"],
                ["dB(S(1,1))", "-2 dB to -0.1 dB", "High reflection / mismatch", "Check feed position or matching"],
                ["dB(S(1,1))", "> 0.0 dB (positive!)", "Passivity violation (|Γ| > 1)", "Tighten Max Delta S <= 0.01 & check airbox"],
                ["re(S(1,1)) linear", "< 0 (e.g. -0.35)", "Z_in < Z_0 or reversed phase", "Check trace width & port integration line"],
            ],
        },
        hfss_lab_insights={
            "ansys_hfss_setup": [
                "Verify the Lumped Port rectangle matches the microstrip trace width (or coax gap) and touches both the signal conductor and ground plane without overlapping PEC side walls.",
                "Draw the Integration Line straight from ground (lower potential) to signal trace (higher potential), set Full Port Impedance to 50 Ω, and check 'Renormalize All Modes'.",
                "Set Solution Setup Max Delta S <= 0.01 with Minimum Converged Passes >= 2, and keep Radiation airbox >= λ_0/4 away from all conductors.",
            ],
            "hardware_vna_tips": [
                "Compare HFSS dB(S11) directly against VNA Log-Mag S11 (also negative dB) and verify Smith Chart impedance Z_in = R + jX matches physical intuition.",
                "If VNA S11 is shifted relative to HFSS, check SMA launch solder fillet and use VNA port extension or TDR gating to separate launch inductance.",
                "Confirm Return Loss (positive dB = -S11_dB) vs. S11 log-magnitude (negative dB) in test reports so teams never confuse sign conventions.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "dB(S11) shows positive values (+0.2 to +2 dB) near a sharp spike",
                    "likely_cause": "Interpolating frequency sweep polynomial overshoot or poorly converged tetrahedral mesh.",
                    "fix": "Switch sweep type to Discrete at the spike frequency and tighten Max Delta S to 0.005–0.01.",
                },
                {
                    "symptom": "Linear S11 phase is 180° inverted or real(S11) is negative across all frequencies",
                    "likely_cause": "Z_in < 50 Ω (trace too wide) or integration line orientation / de-embedding distance mismatch.",
                    "fix": "Plot Active Z(1) / Port Zo(1) in HFSS to verify trace Z_0 ≈ 50 Ω and inspect integration line arrow.",
                },
                {
                    "symptom": "Lumped port warning: 'Port touches non-manifold edge or PEC boundary'",
                    "likely_cause": "Port sheet extends past the dielectric substrate into surrounding metal or airbox face.",
                    "fix": "Trim port height strictly to substrate thickness h and ensure only the top/bottom edges contact signal and ground.",
                },
            ],
        },
        storyboard_title=f"{topic_title} — Lumped Port Wave & Reflection Phase",
        storyboard_subtitle=f"Passivity check |Γ| <= 1, negative dB(S11) convention, and Z_in vs. {z0:.0f} Ω boundary at {f_ghz:.2f} GHz",
        visual_elements=[
            {"id": "e_wave", "label": "Incident Port Wave", "color_hex": "#2563EB", "description": "Excitation launched from the HFSS lumped port into the feed."},
            {"id": "h_wave", "label": "Reflected Wave Γ", "color_hex": "#DC2626", "description": "Reflected signal whose negative dB magnitude measures match quality."},
            {"id": "atten_env", "label": "Passivity Bound", "color_hex": "#059669", "description": "Passive boundary |Γ| <= 1 ensuring S11_dB <= 0 dB."},
        ],
        readout_metrics=[
            {"key": "frequency_ghz", "label": "Test Freq f", "unit": "GHz", "formula_note": "HFSS sweep point"},
            {"key": "lambda_g_mm", "label": "Guided λ_g", "unit": "mm", "formula_note": "c / (f sqrt(ε_r))"},
            {"key": "vp_over_c", "label": "Speed v_p / c", "unit": "dimensionless", "formula_note": "1 / sqrt(ε_r)"},
            {"key": "eta_ohm", "label": "Medium η", "unit": "Ω", "formula_note": "376.73 / sqrt(ε_r)"},
        ],
        keyframes={
            "frame_start": {"filename": "frame_start.png", "t_norm": 0.0, "caption": "Lumped port launches incident wave with integration line ground -> signal.", "annotation": "ωt = 0° | Lumped Port Excitation"},
            "frame_mid": {"filename": "frame_mid.png", "t_norm": 0.25, "caption": "Impedance discontinuity Z_in vs. Z_0 sets linear Γ sign and negative dB(S11).", "annotation": "ωt = 90° | Port Boundary Reflection"},
            "frame_peak": {"filename": "frame_peak.png", "t_norm": 0.5, "caption": "Converged passive mesh guarantees |S11| <= 1 (S11 <= 0 dB).", "annotation": "ωt = 180° | Passivity Verified"},
        },
        beats=[
            {"t_start": 0.0, "t_end": 0.34, "narration": "A properly sized lumped port injects TEM-like energy along the integration line from ground to signal.", "highlight": "Lumped port excitation"},
            {"t_start": 0.34, "t_end": 0.67, "narration": "Any passive match yields |Γ| < 1, so S11 in dB is inherently negative (e.g., -18 dB).", "highlight": "Negative dB convention"},
            {"t_start": 0.67, "t_end": 1.0, "narration": "If linear Re(S11) < 0, Z_in is below 50 Ω; if dB(S11) > 0, fix mesh convergence or airbox spacing.", "highlight": "HFSS port debugging"},
        ],
        cue_cards=[
            {"id": "Q1", "question": "Is a negative value like S11 = -18 dB in HFSS normal for a passive antenna, and what |Γ| does it correspond to?", "answer": "Yes—completely normal and desired! |Γ| = 10^(-18/20) = 0.126, meaning only 1.6% of power is reflected and 98.4% enters the antenna.", "tags": ["s11", "hfss", "return_loss"], "difficulty": "core"},
            {"id": "Q2", "question": "When does HFSS report a positive S11 (dB > 0 dB) on a passive structure, and how do you fix it?", "answer": "Positive dB(S11) violates passivity due to under-converged adaptive meshing, an airbox < λ_0/4, or interpolating sweep overshoot. Tighten Max Delta S <= 0.01 and verify with a Discrete point.", "tags": ["passivity", "hfss", "lab_debug"], "difficulty": "lab_debug"},
            {"id": "Q3", "question": "What does a negative REAL part of linear complex S11 (e.g., Γ = -0.33 + j0) physically tell you about Z_in?", "answer": "It means |Z_in| < Z_0 (for purely real load, R_in < 50 Ω, e.g. 25 Ω gives Γ = -0.333) or the electrical reference plane shifted phase by 180°.", "tags": ["reflection_coefficient", "impedance"], "difficulty": "applied"},
            {"id": "Q4", "question": "How should the integration line of an HFSS Lumped Port on a microstrip feed be drawn?", "answer": "Draw it vertically from the reference ground conductor to the signal trace conductor, centered along the port sheet, with renormalization set to 50 Ω.", "tags": ["lumped_port", "hfss"], "difficulty": "core"},
            {"id": "Q5", "question": "Why should a lumped port sheet width never be much wider than the microstrip trace?", "answer": "An overly wide lumped port sheet introduces spurious shunt capacitance and parallel-plate radiation modes that distort S11 and resonant frequency.", "tags": ["lumped_port", "parasitics"], "difficulty": "lab_debug"},
        ],
        units_glossary=[
            {"symbol": "dB", "name": "Decibel", "convention": "Log-magnitude S11 unit: S11_dB = 20 log10(|Γ|) <= 0 dB for passive ports."},
            {"symbol": "Ω", "name": "Ohm", "convention": "Port renormalization and input impedance unit (50 Ω)."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "HFSS frequency sweep unit."},
            {"symbol": "λ", "name": "Wavelength", "convention": "Used to size radiation airbox (>= λ_0/4) and port dimensions (<< λ_g/10)."},
        ],
    )


def _build_link_budget_concept(topic_title: str, topic_slug: str, parsed: dict[str, Any]) -> dict[str, Any]:
    """Dynamic builder for Friis / mmWave Backhaul Link Budget calculations."""
    f_ghz = parsed["frequency_ghz"] or 28.0
    d_km = parsed["distance_km"] or 1.2
    c0 = 2.99792458e8
    lam0_mm = (c0 / (f_ghz * 1e9)) * 1e3
    fspl_db = 20.0 * math.log10(max(1e-4, d_km)) + 20.0 * math.log10(max(0.01, f_ghz)) + 92.45
    # Realistic backhaul parameters scaled for mmWave vs sub-6
    p_tx_dbm = 23.0 if f_ghz >= 10.0 else 30.0
    g_tx_dbi = 34.0 if f_ghz >= 10.0 else 18.0
    g_rx_dbi = 34.0 if f_ghz >= 10.0 else 18.0
    l_misc_db = 2.0
    l_atm_rain_db = round(4.2 * d_km, 2) if f_ghz >= 20.0 else round(0.5 * d_km, 2)
    bw_mhz = 400.0 if f_ghz >= 10.0 else 100.0
    nf_db = 5.0
    eirp_dbm = p_tx_dbm + g_tx_dbi - 1.0
    p_rx_dbm = p_tx_dbm + g_tx_dbi + g_rx_dbi - fspl_db - l_misc_db - l_atm_rain_db
    noise_dbm = -174.0 + 10.0 * math.log10(bw_mhz * 1e6) + nf_db
    snr_db = p_rx_dbm - noise_dbm
    f_min, f_max, f_step = _freq_bounds(f_ghz)

    return _assemble_generic_concept(
        topic_title=topic_title,
        topic_slug=topic_slug,
        domain_category="rf_systems_general",
        keywords=[
            "link budget",
            "Friis equation",
            "FSPL",
            "mmWave backhaul",
            "EIRP",
            "rain fade margin",
        ],
        intuition={
            "summary_30s": (
                f"{topic_title} tracks every dB of RF power from the transmitter PA through antenna gains, "
                f"geometric spreading loss (FSPL = {fspl_db:.2f} dB at {f_ghz:.2f} GHz over {d_km:.2f} km), "
                f"and atmospheric/rain attenuation ({l_atm_rain_db:.2f} dB) down to the receiver thermal noise floor "
                f"({noise_dbm:.2f} dBm). Because effective isotropic antenna area shrinks as λ^2, doubling "
                "frequency quadruples FSPL (+6.02 dB), which mmWave links overcome using high-gain directional antennas."
            ),
            "physical_analogy": (
                "Think of shining a flashlight across a misty valley: a wide bare bulb fades rapidly over 1.2 km "
                "(isotropic FSPL), whereas focusing the beam with a parabolic reflector (34 dBi backhaul dish/array) "
                "concentrates energy onto the distant receiver dish even through moderate rain mist."
            ),
            "key_takeaways": [
                f"At f = {f_ghz:.2f} GHz and d = {d_km:.2f} km (λ_0 = {lam0_mm:.2f} mm), Free-Space Path Loss is FSPL = 20 log10(d_km) + 20 log10(f_GHz) + 92.45 = {fspl_db:.2f} dB.",
                f"For a representative {bw_mhz:.0f} MHz channel with NF = {nf_db:.1f} dB, thermal noise floor is N = -174 + 10 log10(B) + NF = {noise_dbm:.2f} dBm.",
                f"With P_tx = +{p_tx_dbm:.0f} dBm and G_tx = G_rx = {g_tx_dbi:.0f} dBi (EIRP = +{eirp_dbm:.1f} dBm), P_rx = {p_rx_dbm:.2f} dBm yields SNR = {snr_db:.2f} dB.",
                "At 28 GHz, oxygen absorption is modest (~0.1–0.2 dB/km), whereas heavy rain (25–50 mm/h) adds 3–8 dB/km attenuation—requiring explicit fade margin.",
                "Friis FSPL assumes Line-of-Sight (LOS) with clear first Fresnel zone (60% clearance); obstructions add severe diffraction loss.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "Higher carrier frequency physically loses energy faster in empty vacuum than lower frequency.",
                    "correction": (
                        "Vacuum does not absorb RF energy; FSPL rises with f^2 because an isotropic receive antenna's "
                        "effective capture aperture A_eff = λ^2 / (4π) shrinks as frequency rises."
                    ),
                },
                {
                    "misconception": "Increasing transmitter bandwidth B improves link SNR by letting more energy in.",
                    "correction": (
                        "Wider bandwidth admits proportionally more thermal noise (-174 dBm/Hz × B), lowering SNR by "
                        "10 log10(B) unless transmit power or antenna gain increases."
                    ),
                },
            ],
        },
        equations=[
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Free-Space Path Loss (FSPL) in dB",
                "latex": r"\mathrm{FSPL}_{\mathrm{dB}} = 20 \log_{10}(d_{\mathrm{km}}) + 20 \log_{10}(f_{\mathrm{GHz}}) + 92.45",
                "derivation_notes": (
                    "Derived from Friis transmission formula (4πd/λ)^2 with d converted to km and f to GHz, "
                    "where 20 log10(4π × 10^12 / c) = 92.45 dB."
                ),
                "variables": [
                    {"symbol": "FSPL_dB", "meaning": "Free-space path loss", "unit": "dB"},
                    {"symbol": "d_km", "meaning": "Link distance in kilometers", "unit": "km"},
                    {"symbol": "f_GHz", "meaning": "Carrier frequency in GHz", "unit": "GHz"},
                ],
                "typical_value_example": (
                    f"At d = {d_km:.2f} km and f = {f_ghz:.2f} GHz: "
                    f"FSPL = {20*math.log10(d_km):.2f} + {20*math.log10(f_ghz):.2f} + 92.45 = {fspl_db:.2f} dB."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Received Power & EIRP Link Equation",
                "latex": r"P_{\mathrm{rx,dBm}} = \mathrm{EIRP}_{\mathrm{dBm}} - \mathrm{FSPL}_{\mathrm{dB}} - L_{\mathrm{rain}} + G_{\mathrm{rx,dBi}} - L_{\mathrm{rx,dB}}",
                "derivation_notes": (
                    "Summing gains and subtracting losses in decibels maps transmitter output power P_tx + G_tx - L_tx "
                    "to received power at the LNA input."
                ),
                "variables": [
                    {"symbol": "P_rx,dBm", "meaning": "Received signal power", "unit": "dBm"},
                    {"symbol": "EIRP_dBm", "meaning": "Effective Isotropic Radiated Power", "unit": "dBm"},
                    {"symbol": "G_rx,dBi", "meaning": "Receiver antenna gain", "unit": "dBi"},
                    {"symbol": "L_rain", "meaning": "Atmospheric and rain fade loss", "unit": "dB"},
                ],
                "typical_value_example": (
                    f"With EIRP = {eirp_dbm:.1f} dBm, FSPL = {fspl_db:.2f} dB, L_rain = {l_atm_rain_db:.2f} dB, "
                    f"G_rx = {g_rx_dbi:.0f} dBi, L_rx = 1.0 dB -> P_rx = {p_rx_dbm:.2f} dBm."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Receiver Thermal Noise Floor & Link SNR",
                "latex": r"N_{\mathrm{dBm}} = -174 + 10 \log_{10}(B_{\mathrm{Hz}}) + \mathrm{NF}_{\mathrm{dB}}, \quad \mathrm{SNR}_{\mathrm{dB}} = P_{\mathrm{rx,dBm}} - N_{\mathrm{dBm}}",
                "derivation_notes": (
                    "Room-temperature thermal noise density kT_0 = -174 dBm/Hz integrates across channel bandwidth B "
                    "and degrades by the receiver front-end noise figure NF."
                ),
                "variables": [
                    {"symbol": "N_dBm", "meaning": "Receiver noise floor", "unit": "dBm"},
                    {"symbol": "B_Hz", "meaning": "Occupied RF channel bandwidth", "unit": "Hz"},
                    {"symbol": "NF_dB", "meaning": "Receiver system noise figure", "unit": "dB"},
                    {"symbol": "SNR_dB", "meaning": "Signal-to-noise ratio before modulation margin", "unit": "dB"},
                ],
                "typical_value_example": (
                    f"For B = {bw_mhz:.0f} MHz and NF = {nf_db:.1f} dB: N = {noise_dbm:.2f} dBm and "
                    f"SNR = {p_rx_dbm:.2f} - ({noise_dbm:.2f}) = {snr_db:.2f} dB."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "First Fresnel Zone Clearance Radius",
                "latex": r"r_1 = \frac{1}{2} \sqrt{\lambda_0 \, d_{\mathrm{m}}} = 8.657 \sqrt{\frac{d_{\mathrm{km}}}{f_{\mathrm{GHz}}}}",
                "derivation_notes": (
                    "Maintaining at least 60% of the mid-path first Fresnel zone radius r_1 free of buildings or "
                    "terrain prevents knife-edge diffraction loss above FSPL."
                ),
                "variables": [
                    {"symbol": "r_1", "meaning": "Mid-link first Fresnel zone radius", "unit": "m"},
                    {"symbol": "λ_0", "meaning": "Free-space wavelength", "unit": "m"},
                ],
                "typical_value_example": (
                    f"Over d = {d_km:.2f} km at {f_ghz:.2f} GHz, r_1 = {8.657 * math.sqrt(d_km / f_ghz):.2f} m "
                    f"(60% clearance = {0.6 * 8.657 * math.sqrt(d_km / f_ghz):.2f} m)."
                ),
            },
        ],
        physical_parameters=[
            {
                "name": "frequency_ghz",
                "label": "Carrier Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": f_min,
                "max": f_max,
                "default": f_ghz,
                "step": f_step,
                "description": f"Backhaul carrier frequency ({f_ghz:.2f} GHz -> λ_0 = {lam0_mm:.2f} mm).",
                "interactive_slider": True,
            },
            {
                "name": "eps_r",
                "label": "Radome / Medium ε_r",
                "symbol": "ε_r",
                "unit": "dimensionless",
                "min": 1.0,
                "max": 4.0,
                "default": 1.0,
                "step": 0.1,
                "description": "Propagation medium effective permittivity (1.0 = free-space air).",
                "interactive_slider": True,
            },
            {
                "name": "attenuation_db_m",
                "label": "Atmospheric/Rain Loss",
                "symbol": "α_rain",
                "unit": "dB/km",
                "min": 0.0,
                "max": 15.0,
                "default": round(l_atm_rain_db / max(0.1, d_km), 2),
                "step": 0.2,
                "description": "Specific rain + atmospheric fade rate in dB/km.",
                "interactive_slider": True,
            },
            {
                "name": "distance_km",
                "label": "Link Distance",
                "symbol": "d",
                "unit": "km",
                "min": 0.1,
                "max": max(5.0, round(d_km * 3.0, 1)),
                "default": d_km,
                "step": 0.1,
                "description": "Line-of-sight hop distance between Tx and Rx backhaul towers.",
                "interactive_slider": False,
            },
        ],
        summary_table={
            "caption": f"Computed {f_ghz:.2f} GHz Link Budget Summary Over {d_km:.2f} km",
            "headers": ["Link Stage", "Assumption / Formula", "Value", "Running Power / Margin"],
            "rows": [
                ["Tx Power + Antenna Gain", f"P_tx={p_tx_dbm:.0f} dBm, G_tx={g_tx_dbi:.0f} dBi, L_tx=1 dB", f"+{eirp_dbm:.1f} dBm", "EIRP"],
                ["Free-Space Path Loss", f"{d_km:.2f} km @ {f_ghz:.2f} GHz", f"-{fspl_db:.2f} dB", f"{eirp_dbm - fspl_db:.2f} dBm"],
                ["Rain + Misc Loss", f"L_rain={l_atm_rain_db:.2f} dB, L_rx=1 dB", f"-{l_atm_rain_db + 1.0:.2f} dB", f"{p_rx_dbm - g_rx_dbi:.2f} dBm"],
                ["Rx Gain & Thermal Noise", f"G_rx={g_rx_dbi:.0f} dBi; B={bw_mhz:.0f} MHz, NF={nf_db:.1f} dB", f"N={noise_dbm:.2f} dBm", f"P_rx={p_rx_dbm:.2f} dBm (SNR {snr_db:.1f} dB)"],
            ],
        },
        hfss_lab_insights={
            "ansys_hfss_setup": [
                "Use HFSS + SBR+ (Shooting and Bouncing Rays) to simulate antenna-to-radome sidelobes and rooftop multipath reflections across the 28 GHz urban canyon.",
                "Verify array/horn cross-polarization discrimination (> 25 dB) and sidelobe envelope against ETSI Class 3/4 backhaul masks.",
                "Include radome thickness (~λ_g/2) and rain-film water layer sensitivity in parametric sweeps to prevent wet-radome gain collapse.",
            ],
            "hardware_vna_tips": [
                "Verify Tx/Rx phased-array or parabolic feed VSWR (< 1.5:1 / S11 < -14 dB) at 28 GHz using calibrated 2.92 mm (K-type) connectors.",
                "Measure PA 1 dB compression (P1dB) and EVM backoff (~6–8 dB for 256-QAM OFDM) rather than driving the link at saturated CW output power.",
                "Align narrow-beam (~2°–3° HPBW) backhaul antennas with optical/RSSI peaking so pointing error stays below 0.5 dB.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Link drops completely during heavy rainstorms despite clear-sky SNR > 40 dB",
                    "likely_cause": "Underestimated ITU-R P.838 specific rain attenuation at 28 GHz plus wet-radome film loss.",
                    "fix": "Allocate >= 10–15 dB rain fade margin, enable Adaptive Coding & Modulation (ACM), and use hydrophobic radomes.",
                },
                {
                    "symptom": "Received power is 8–12 dB lower than Friis calculation even in dry clear sky",
                    "likely_cause": "Antenna pointing misalignment (2° off boresight on a 34 dBi beam) or Fresnel zone obstruction.",
                    "fix": "Re-align azimuth/elevation for peak RSSI and verify 60% first Fresnel clearance along the path profile.",
                },
                {
                    "symptom": "High-order 256-QAM constellation shows error floor despite high RSSI",
                    "likely_cause": "PA nonlinearity (insufficient OBO) or LO phase noise at 28 GHz.",
                    "fix": "Back off Tx power by 2–3 dB and verify ACLR/EVM on a spectrum analyzer.",
                },
            ],
        },
        storyboard_title=f"{topic_title} — Wave Spreading & Path Loss",
        storyboard_subtitle=f"{f_ghz:.2f} GHz propagation over {d_km:.2f} km (FSPL = {fspl_db:.2f} dB, λ_0 = {lam0_mm:.2f} mm)",
        visual_elements=[
            {"id": "e_wave", "label": "Tx Carrier Wave", "color_hex": "#2563EB", "description": "28 GHz carrier launched with high directional EIRP."},
            {"id": "h_wave", "label": "Magnetic Component", "color_hex": "#DC2626", "description": "Coupled orthogonal magnetic field in free space."},
            {"id": "atten_env", "label": "Path + Rain Decay", "color_hex": "#059669", "description": "Combined FSPL spreading and rain attenuation envelope."},
        ],
        readout_metrics=[
            {"key": "frequency_ghz", "label": "Carrier Freq f", "unit": "GHz", "formula_note": "Backhaul RF band"},
            {"key": "lambda_g_mm", "label": "Wavelength λ_0", "unit": "mm", "formula_note": "c / f"},
            {"key": "vp_over_c", "label": "Speed v_p / c", "unit": "dimensionless", "formula_note": "1.0 in air"},
            {"key": "eta_ohm", "label": "Free-Space η_0", "unit": "Ω", "formula_note": "376.73 Ω"},
        ],
        keyframes={
            "frame_start": {"filename": "frame_start.png", "t_norm": 0.0, "caption": f"Tx aperture launches +{eirp_dbm:.1f} dBm EIRP at {f_ghz:.2f} GHz.", "annotation": "t = 0 | High-Gain mmWave Launch"},
            "frame_mid": {"filename": "frame_mid.png", "t_norm": 0.25, "caption": f"Wavefront spreads across {d_km:.2f} km encountering FSPL = {fspl_db:.2f} dB and rain fade.", "annotation": "Mid-Hop | FSPL & Rain Fade"},
            "frame_peak": {"filename": "frame_peak.png", "t_norm": 0.5, "caption": f"Rx aperture recovers P_rx = {p_rx_dbm:.2f} dBm ({snr_db:.1f} dB SNR over {noise_dbm:.2f} dBm noise).", "annotation": "Rx Aperture | Link Margin"},
        },
        beats=[
            {"t_start": 0.0, "t_end": 0.34, "narration": f"A {g_tx_dbi:.0f} dBi directional antenna focuses +{p_tx_dbm:.0f} dBm Tx power into +{eirp_dbm:.1f} dBm EIRP.", "highlight": "Directional mmWave EIRP"},
            {"t_start": 0.34, "t_end": 0.67, "narration": f"Across {d_km:.2f} km at {f_ghz:.2f} GHz, FSPL reaches {fspl_db:.2f} dB plus rain attenuation.", "highlight": "Friis path loss & rain fade"},
            {"t_start": 0.67, "t_end": 1.0, "narration": f"Receiver gain recovers {p_rx_dbm:.2f} dBm, delivering {snr_db:.1f} dB SNR above thermal noise.", "highlight": "Thermal noise floor & SNR"},
        ],
        cue_cards=[
            {"id": "Q1", "question": f"Calculate the exact Free-Space Path Loss (FSPL) at {f_ghz:.2f} GHz over {d_km:.2f} km.", "answer": f"FSPL = 20 log10({d_km:.2f}) + 20 log10({f_ghz:.2f}) + 92.45 = {fspl_db:.2f} dB.", "tags": ["fspl", "link_budget"], "difficulty": "core"},
            {"id": "Q2", "question": "By how many dB does FSPL increase if carrier frequency doubles from 14 GHz to 28 GHz at fixed distance?", "answer": "20 log10(2) = 6.02 dB higher FSPL, because receive aperture area shrinks as λ^2.", "tags": ["friis", "mmwave"], "difficulty": "core"},
            {"id": "Q3", "question": f"What is the thermal noise floor in a {bw_mhz:.0f} MHz channel with a {nf_db:.1f} dB receiver noise figure?", "answer": f"N = -174 + 10 log10({bw_mhz:.0f}e6) + {nf_db:.1f} = {noise_dbm:.2f} dBm.", "tags": ["noise_floor", "receiver"], "difficulty": "applied"},
            {"id": "Q4", "question": "Why must mmWave 28 GHz backhaul links reserve a larger rain fade margin than 2.4 GHz links?", "answer": "Raindrop diameters (~1–4 mm) approach the 10.7 mm wavelength at 28 GHz, causing strong Mie scattering and absorption (several dB/km).", "tags": ["rain_fade", "propagation"], "difficulty": "applied"},
            {"id": "Q5", "question": "Why can two 34 dBi parabolic antennas restore link margin at 28 GHz compared to 2.4 GHz?", "answer": "For fixed physical dish diameter D, gain G = η_ap (π D / λ)^2 scales as f^2 (+6 dB per octave per dish), more than offsetting the +6 dB FSPL increase.", "tags": ["antenna_gain", "mmwave"], "difficulty": "lab_debug"},
        ],
        units_glossary=[
            {"symbol": "dBm", "name": "Decibel-Milliwatt", "convention": "Absolute RF power relative to 1 mW (0 dBm = 1 mW)."},
            {"symbol": "dBi", "name": "Decibels Isotropic", "convention": "Directional antenna gain relative to an isotropic radiator."},
            {"symbol": "dB", "name": "Decibel", "convention": "Path loss, noise figure, SNR, and fade margin unit."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "Carrier frequency unit."},
            {"symbol": "km", "name": "Kilometer", "convention": "Hop distance unit in FSPL."},
        ],
    )


def _build_ebg_metamaterial_concept(topic_title: str, topic_slug: str, parsed: dict[str, Any]) -> dict[str, Any]:
    """Dynamic builder for EBG / High-Impedance Surface (HIS) Metamaterial Surface-Wave Suppression."""
    f_ghz = parsed["frequency_ghz"] or 5.8
    sub_name = parsed["substrate_name"] or "Rogers RO4350B"
    eps_r = parsed["eps_r"] or 3.48
    h_mm = parsed["substrate_h_mm"] or 1.524
    c0 = 2.99792458e8
    mu0 = 4.0 * math.pi * 1e-7
    eps0 = 8.854187817e-12
    lam0_mm = (c0 / (f_ghz * 1e9)) * 1e3
    # Sievenpiper mushroom EBG analytical sizing targeting f_0
    l_h = mu0 * (h_mm * 1e-3)  # H
    c_req_pf = (1.0 / (((2.0 * math.pi * f_ghz * 1e9) ** 2) * l_h)) * 1e12
    period_mm = round(lam0_mm / 8.0, 2)
    gap_mm = max(0.2, round(period_mm * 0.08, 2))
    patch_w_mm = round(period_mm - gap_mm, 2)
    c_est_pf = (
        (patch_w_mm * 1e-3 * eps0 * (1.0 + eps_r) / math.pi)
        * math.acosh(max(1.1, period_mm / gap_mm))
        * 1e12
    )
    fbw_his_pct = (1.0 / 376.73) * math.sqrt(l_h / max(1e-15, c_req_pf * 1e-12)) * 100.0
    f_min, f_max, f_step = _freq_bounds(f_ghz)

    return _assemble_generic_concept(
        topic_title=topic_title,
        topic_slug=topic_slug,
        domain_category="mimo_isolation",
        keywords=[
            "EBG metamaterial",
            "surface wave suppression",
            "high-impedance surface",
            "Sievenpiper mushroom",
            "patch array coupling",
            sub_name,
        ],
        intuition={
            "summary_30s": (
                f"{topic_title} uses a sub-wavelength periodic lattice of metal patches (with or without grounding vias) "
                "to create an electromagnetic bandgap (EBG) that blocks lateral TM_0 / TE_1 surface waves inside the "
                "antenna substrate. Each mushroom cell acts as a parallel LC tank whose surface impedance Z_s -> ∞ "
                f"at resonance f_0 = {f_ghz:.2f} GHz (Artificial Magnetic Conductor behavior). Blocking surface waves "
                "cuts mutual coupling |S21| between neighboring patch elements by 10–25 dB and eliminates edge diffraction ripples."
            ),
            "physical_analogy": (
                "Think of placing tuned Helmholtz acoustic resonators in the floor between two microphones on a drumhead: "
                "sound vibrations trying to crawl sideways through the board get trapped and reflected back by the "
                "resonator bandgap, leaving each microphone isolated while still hearing sound from open air above."
            ),
            "key_takeaways": [
                "The dominant TM_0 surface mode in any grounded dielectric slab has ZERO cutoff frequency (f_c = 0), so thick/high-ε_r substrates always launch lateral surface waves.",
                "In a Sievenpiper mushroom EBG, vertical vias provide sheet inductance L ≈ μ_0 h while narrow gaps g between adjacent patches provide sheet capacitance C.",
                "Within the parallel-LC stopband around f_0 = 1 / (2π sqrt(LC)), surface impedance Z_s = jωL / (1 - ω^2 LC) suppresses both TM and TE bound surface waves.",
                "Placing 2–3 rows of EBG cells between patch array elements at λ_0/2 spacing typically improves port isolation (-|S21|) by 10–25 dB and prevents phased-array scan blindness.",
                "An EBG also acts as an Artificial Magnetic Conductor (AMC, reflection phase 0° instead of 180°), allowing low-profile antennas within λ_0/20 of the ground.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "EBG cells must be half a free-space wavelength (λ_0/2) wide like Bragg photonic crystals.",
                    "correction": (
                        "Sub-wavelength LC mushroom EBG cells are typically only λ_0/10 to λ_0/6 wide—compact enough "
                        "to fit 2–3 rows cleanly inside a λ_0/2 patch-array element pitch."
                    ),
                },
                {
                    "misconception": "Adding EBG cells between patches improves isolation without affecting element resonant frequency.",
                    "correction": (
                        "Nearby EBG metallization adds reactive loading to patch fringing edges; keep >= λ_0/10 clearance "
                        "from radiating edges or slightly re-tune patch length L in HFSS."
                    ),
                },
            ],
        },
        equations=[
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Effective LC Surface Impedance of a Mushroom EBG",
                "latex": r"Z_s(\omega) = \frac{j \omega L}{1 - \omega^2 L C}, \quad f_0 = \frac{1}{2\pi \sqrt{L C}}",
                "derivation_notes": (
                    "Modeling the periodic array as a shunt LC tank over the ground plane yields an inductive "
                    "surface below f_0 (supporting TM waves) and a capacitive surface above f_0, opening a high-impedance bandgap near f_0."
                ),
                "variables": [
                    {"symbol": "Z_s", "meaning": "Effective surface impedance of EBG layer", "unit": "Ω"},
                    {"symbol": "L", "meaning": "Effective sheet inductance from via height h", "unit": "H"},
                    {"symbol": "C", "meaning": "Effective gap capacitance between patches", "unit": "F"},
                    {"symbol": "f_0", "meaning": "Center frequency of EBG bandgap", "unit": "Hz"},
                ],
                "typical_value_example": (
                    f"On {sub_name} (h = {h_mm:.2f} mm), L ≈ μ_0 h = {l_h*1e9:.2f} nH; targeting f_0 = {f_ghz:.2f} GHz "
                    f"requires C ≈ {c_req_pf:.3f} pF."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Sievenpiper Mushroom Inductance & Gap Capacitance",
                "latex": r"L = \mu_0 h, \quad C = \frac{w \varepsilon_0 (1 + \varepsilon_r)}{\pi} \cosh^{-1}\left(\frac{w + g}{g}\right)",
                "derivation_notes": (
                    "Magnetic flux looping between neighboring patches through the ground vias sets L = μ_0 h, while "
                    "conformal mapping across the narrow slot g sets fringing capacitance C."
                ),
                "variables": [
                    {"symbol": "h", "meaning": "Substrate thickness (via height)", "unit": "m"},
                    {"symbol": "w", "meaning": "EBG square patch width", "unit": "m"},
                    {"symbol": "g", "meaning": "Gap width between adjacent EBG cells", "unit": "m"},
                ],
                "typical_value_example": (
                    f"For period a = {period_mm:.2f} mm (w = {patch_w_mm:.2f} mm, g = {gap_mm:.2f} mm) on "
                    f"{sub_name} (ε_r = {eps_r:.2f}), analytical C ≈ {c_est_pf:.3f} pF."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "High-Impedance Bandgap Fractional Bandwidth",
                "latex": r"\mathrm{FBW}_{\mathrm{EBG}} \approx \frac{1}{\eta_0} \sqrt{\frac{L}{C}}, \quad \eta_0 = 376.73\,\Omega",
                "derivation_notes": (
                    "Thicker substrates (larger L = μ_0 h) and wider gaps (smaller C) increase sqrt(L/C), widening "
                    "the stopband where surface waves cannot propagate."
                ),
                "variables": [
                    {"symbol": "FBW_EBG", "meaning": "Fractional AMC/surface-wave stopband width", "unit": "dimensionless"},
                    {"symbol": "η_0", "meaning": "Free-space wave impedance", "unit": "Ω"},
                ],
                "typical_value_example": (
                    f"With L = {l_h*1e9:.2f} nH and C = {c_req_pf:.3f} pF, theoretical AMC bandwidth is ~{fbw_his_pct:.1f}% around {f_ghz:.2f} GHz."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "TM_0 Surface-Wave Cutoff & Mutual Coupling Suppression",
                "latex": r"\Delta \mathrm{Iso}_{\mathrm{dB}} = |S_{21,\mathrm{ref}}|_{\mathrm{dB}} - |S_{21,\mathrm{EBG}}|_{\mathrm{dB}}, \quad f_{c,\mathrm{TM_0}} = 0\,\mathrm{Hz}",
                "derivation_notes": (
                    "Because TM_0 propagates at all frequencies on an unpatterned slab, inserting EBG cells attenuates "
                    "the lateral surface wave exponentially as exp(-α_ebg N a) across N cell rows."
                ),
                "variables": [
                    {"symbol": "ΔIso_dB", "meaning": "Mutual coupling isolation improvement", "unit": "dB"},
                    {"symbol": "S_21", "meaning": "Inter-element array coupling coefficient", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "Three mushroom EBG rows between λ_0/2-spaced patches typically suppress S21 from -16 dB down to -32 dB (16 dB gain in isolation)."
                ),
            },
        ],
        physical_parameters=[
            {
                "name": "frequency_ghz",
                "label": "Bandgap Center f_0",
                "symbol": "f_0",
                "unit": "GHz",
                "min": f_min,
                "max": f_max,
                "default": f_ghz,
                "step": f_step,
                "description": "Target surface-wave stopband frequency matching the patch array operating band.",
                "interactive_slider": True,
            },
            {
                "name": "eps_r",
                "label": "Substrate Permittivity",
                "symbol": "ε_r",
                "unit": "dimensionless",
                "min": 1.5,
                "max": 10.5,
                "default": eps_r,
                "step": 0.1,
                "description": f"Host substrate permittivity ({sub_name} default ε_r = {eps_r:.2f}).",
                "interactive_slider": True,
            },
            {
                "name": "attenuation_db_m",
                "label": "Stopband Decay",
                "symbol": "α_EBG",
                "unit": "dB/m",
                "min": 0.0,
                "max": 12.0,
                "default": 8.0,
                "step": 0.5,
                "description": "Evanescent surface-wave attenuation across the periodic EBG lattice.",
                "interactive_slider": True,
            },
            {
                "name": "substrate_h_mm",
                "label": "Via / Substrate Height",
                "symbol": "h",
                "unit": "mm",
                "min": 0.4,
                "max": 4.0,
                "default": h_mm,
                "step": 0.1,
                "description": "Dielectric thickness setting via inductance L = μ_0 h.",
                "interactive_slider": False,
            },
        ],
        summary_table={
            "caption": f"EBG Unit-Cell Synthesis at {f_ghz:.2f} GHz on {sub_name} (h = {h_mm:.2f} mm)",
            "headers": ["Design Quantity", "Expression", "Nominal Value", "Physical Effect"],
            "rows": [
                ["Unit-Cell Period a", "~ λ_0 / 8", f"{period_mm:.2f} mm", "Sub-wavelength lattice spacing"],
                ["Patch Width w & Gap g", "a = w + g", f"w={patch_w_mm:.2f} mm, g={gap_mm:.2f} mm", "Sets fringing gap capacitance C"],
                ["Via Inductance L", "μ_0 * h", f"{l_h*1e9:.2f} nH", "Ground-via shunt inductance"],
                ["Stopband Isolation Gain", "2–3 EBG rows", "10–25 dB Δ|S21|", "Suppresses TM_0 array coupling"],
            ],
        },
        hfss_lab_insights={
            "ansys_hfss_setup": [
                "Run a single EBG unit cell in HFSS Eigenmode Solver with Master/Slave (Linked) Periodic Boundaries sweeping the irreducible Brillouin zone (Γ -> X -> M -> Γ) to confirm a complete surface-wave bandgap overlapping f_0.",
                "Also run a Floquet-port Driven Modal reflection-phase sweep on the unit cell to verify reflection phase crosses 0° (AMC band) with ±90° boundaries matching the array band.",
                "In the full patch array simulation, compare |S21| and active S-parameters vs. scan angle with and without 2–3 EBG rows to verify elimination of E-plane scan blindness.",
            ],
            "hardware_vna_tips": [
                "Measure |S21| between two small monopole probes or patches separated by the EBG slab on a calibrated 2-port VNA to directly observe the surface-wave transmission notch.",
                "Check via drill diameter and plating continuity across every mushroom cell; missing or high-inductance vias collapse the bandgap.",
                "Maintain tight PCB etching tolerance on gap g (typically 0.2–0.4 mm), because gap variation shifts C and moves the stopband center frequency.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Bandgap center frequency in full-wave HFSS is 15–20% lower than analytical LC formula",
                    "likely_cause": "Analytical formula neglects finite via self-inductance (thin vias add inductance) and higher-order Floquet mode capacitance.",
                    "fix": "Use HFSS Eigenmode dispersion diagram (Γ-X-M) to fine-tune patch width w and gap g numerically.",
                },
                {
                    "symptom": "S21 drops by 12 dB at f_0, but patch S11 detunes upward by 150 MHz",
                    "likely_cause": "EBG patches placed too close to radiating patch edges alter fringing capacitance.",
                    "fix": "Increase gap between patch radiating edge and first EBG row to >= 0.1 λ_0 or re-optimize patch length L.",
                },
                {
                    "symptom": "TM_0 suppression is weak even inside the AMC reflection-phase band",
                    "likely_cause": "Insufficient number of EBG rows (only 1 row) or via-less uniplanar EBG having weaker TM_0 stopband.",
                    "fix": "Use at least 2–3 rows of via-grounded mushroom cells along the E-plane coupling axis.",
                },
            ],
        },
        storyboard_title=f"{topic_title} — Surface-Wave Bandgap Suppression",
        storyboard_subtitle=f"Periodic LC mushroom cells creating an evanescent TM_0 stopband at {f_ghz:.2f} GHz on {sub_name}",
        visual_elements=[
            {"id": "e_wave", "label": "Surface Wave TM_0", "color_hex": "#2563EB", "description": "Lateral substrate wave suppressed exponentially across EBG rows."},
            {"id": "h_wave", "label": "Coupled Field", "color_hex": "#DC2626", "description": "Residual transverse field attenuated by high surface impedance Z_s."},
            {"id": "atten_env", "label": "Bandgap Decay Envelope", "color_hex": "#059669", "description": "Exponential stopband decay isolating neighboring patch elements."},
        ],
        readout_metrics=[
            {"key": "frequency_ghz", "label": "Bandgap f_0", "unit": "GHz", "formula_note": "1 / (2π sqrt(LC))"},
            {"key": "lambda_g_mm", "label": "Guided λ_g", "unit": "mm", "formula_note": "c / (f_0 sqrt(ε_r))"},
            {"key": "vp_over_c", "label": "Speed v_p / c", "unit": "dimensionless", "formula_note": "1 / sqrt(ε_r)"},
            {"key": "eta_ohm", "label": "Medium η", "unit": "Ω", "formula_note": "376.73 / sqrt(ε_r)"},
        ],
        keyframes={
            "frame_start": {"filename": "frame_start.png", "t_norm": 0.0, "caption": f"Patch 1 launches TM_0 surface waves into the {sub_name} slab.", "annotation": "ωt = 0° | Surface Wave Launch"},
            "frame_mid": {"filename": "frame_mid.png", "t_norm": 0.25, "caption": f"Sub-wavelength LC cells ({period_mm:.2f} mm pitch) present high impedance Z_s -> ∞.", "annotation": "ωt = 90° | LC Bandgap Reflection"},
            "frame_peak": {"filename": "frame_peak.png", "t_norm": 0.5, "caption": "Exponential evanescent decay isolates Patch 2 by 10–25 dB.", "annotation": "ωt = 180° | Array Coupling Suppressed"},
        },
        beats=[
            {"t_start": 0.0, "t_end": 0.34, "narration": "TM_0 surface waves have zero cutoff and travel laterally from Patch 1 toward neighboring elements.", "highlight": "Unbound TM_0 surface wave"},
            {"t_start": 0.34, "t_end": 0.67, "narration": f"Mushroom EBG cells resonate as parallel LC tanks at {f_ghz:.2f} GHz, creating a stopband.", "highlight": "High-impedance LC resonance"},
            {"t_start": 0.67, "t_end": 1.0, "narration": "Surface-wave amplitude decays exponentially across 2–3 rows, cutting S21 coupling and scan blindness.", "highlight": "Array isolation & scan stability"},
        ],
        cue_cards=[
            {"id": "Q1", "question": "Why do grounded dielectric patch substrates support surface waves even when thin?", "answer": "The dominant TM_0 surface-wave mode on a grounded dielectric slab has zero cutoff frequency (f_c = 0 Hz), so it is excited at every operating frequency.", "tags": ["surface_waves", "tm0"], "difficulty": "core"},
            {"id": "Q2", "question": "In a Sievenpiper mushroom EBG cell, what physical structures determine L and C?", "answer": "The vertical shorting via height h sets inductance L ≈ μ_0 h, while the narrow gap g between adjacent top patches sets fringing capacitance C.", "tags": ["ebg", "metamaterial"], "difficulty": "core"},
            {"id": "Q3", "question": "How does an EBG high-impedance surface prevent phased-array scan blindness?", "answer": "By opening a surface-wave stopband at the array frequency, it stops coherent Floquet surface-wave resonance along the substrate at wide scan angles.", "tags": ["phased_array", "scan_blindness"], "difficulty": "applied"},
            {"id": "Q4", "question": "Which HFSS solver setup directly computes the EBG surface-wave bandgap dispersion diagram?", "answer": "An Eigenmode unit-cell simulation with Master/Slave periodic boundaries swept along the Brillouin zone contour Γ -> X -> M -> Γ.", "tags": ["hfss", "eigenmode"], "difficulty": "lab_debug"},
            {"id": "Q5", "question": "Why do EBG structures improve antenna front-to-back ratio even for a single patch on a finite ground plane?", "answer": "By blocking surface waves before they reach the PCB edges, EBG cells eliminate edge diffraction that otherwise radiates into the back hemisphere.", "tags": ["diffraction", "patch_antenna"], "difficulty": "applied"},
        ],
        units_glossary=[
            {"symbol": "GHz", "name": "Gigahertz", "convention": "EBG stopband center frequency unit."},
            {"symbol": "dB", "name": "Decibel", "convention": "Mutual coupling |S21| suppression unit."},
            {"symbol": "Ω", "name": "Ohm", "convention": "Effective surface impedance Z_s and free-space η_0."},
            {"symbol": "mm", "name": "Millimeter", "convention": "Unit-cell period a, patch width w, gap g, and substrate height h."},
        ],
    )


def _build_generic_rf_wave(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Smart domain-aware synthesizer for ANY arbitrary RF, antenna, microwave, or telecom concept."""
    parsed = extract_rf_query_params(topic_title)
    subtopic = parsed["subtopic"]

    if subtopic == "ebg_metamaterial":
        return _build_ebg_metamaterial_concept(topic_title, topic_slug, parsed)
    if subtopic == "hfss_port_s11":
        return _build_hfss_port_s11_concept(topic_title, topic_slug, parsed)
    if subtopic == "wilkinson_divider":
        return _build_wilkinson_concept(topic_title, topic_slug, parsed)
    if subtopic == "link_budget":
        return _build_link_budget_concept(topic_title, topic_slug, parsed)

    if subtopic in ("inset_patch", "patch_general"):
        domain_cat = "antennas_arrays"
        default_freq = parsed["frequency_ghz"] or 2.45
        sub_name = parsed["substrate_name"] or ("Rogers RO4350B" if subtopic == "inset_patch" else "FR-4")
        default_eps_r = parsed["eps_r"] or (3.48 if sub_name == "Rogers RO4350B" else 4.4)
        default_h_mm = parsed["substrate_h_mm"] or (0.762 if sub_name == "Rogers RO4350B" else 1.6)
        z0 = parsed["z0_ohm"]
        tan_d = parsed["tan_d"] or (0.0037 if sub_name == "Rogers RO4350B" else 0.02)
        p = compute_patch_design(default_freq, default_eps_r, default_h_mm, z0)
        f_min, f_max, f_step = _freq_bounds(default_freq, floor_min=0.4)
        is_inset = subtopic == "inset_patch"

        inset_sentence = (
            f" Using an inset feed cut depth y_0 = {p['y0_mm']:.2f} mm inside the L = {p['l_mm']:.2f} mm × "
            f"W = {p['w_mm']:.2f} mm patch on {sub_name} (ε_r = {default_eps_r:.2f}, h = {default_h_mm:.2f} mm) "
            f"steps the edge input resistance R_in(0) ≈ {p['r_in_edge_ohm']:.1f} Ω down via cos^2(π y_0 / L) "
            f"to a {z0:.0f} Ω microstrip feed line (width W_50 = {p['w50_mm']:.2f} mm)."
            if is_inset
            else ""
        )

        return {
            "schema_version": "1.0.0",
            "topic_title": topic_title,
            "topic_slug": topic_slug,
            "domain_category": domain_cat,
            "difficulty_level": "graduate",
            "keywords": [
                topic_title[:32].strip(),
                "microstrip patch",
                "inset feed" if is_inset else "impedance bandwidth",
                sub_name,
                "quality factor Q",
                "VSWR 2:1",
                "return loss",
            ],
            "intuition": {
                "summary_30s": (
                    f"{topic_title} is governed by how tightly electromagnetic energy is stored inside a "
                    "resonant radiating cavity versus how rapidly it escapes into free space. A thin, "
                    "high-permittivity dielectric traps fields tightly beneath the copper radiator (high total "
                    "quality factor Q_t), producing a sharp, narrow 10 dB Return Loss notch. Thickening the "
                    "substrate (increasing h/λ_0) or lowering ε_r loosens field confinement, dropping Q_t and "
                    f"expanding usable VSWR <= 2:1 bandwidth.{inset_sentence}"
                ),
                "physical_analogy": (
                    "Think of a tuning fork ringing in air versus a wooden drumhead: a dense, rigid metal fork "
                    "(high-Q thin high-ε_r substrate) rings purely at one razor-sharp pitch with narrow bandwidth, "
                    "while a thicker, looser drumhead (low-Q thick low-ε_r substrate) responds strongly across a "
                    "much wider band of frequencies."
                ),
                "key_takeaways": [
                    "Impedance bandwidth is inversely proportional to total quality factor Q_t: FBW = (VSWR - 1) / (Q_t sqrt(VSWR)).",
                    "Increasing substrate height h/λ_0 and lowering relative permittivity ε_r are the two primary physical levers to widen resonant bandwidth.",
                    "A classic 10 dB Return Loss spec corresponds to VSWR = 1.92:1 (approx. 2:1), where 90% of incident RF power enters the radiator.",
                    "Thickening the substrate beyond h ≈ 0.05 λ_0 excites dielectric surface waves that lower radiation efficiency and distort patterns.",
                    "Wideband techniques such as U-slots, stacked parasitic patches, or L-probe feeds couple two adjacent resonances to double or triple fractional bandwidth.",
                ],
                "common_misconceptions": [
                    {
                        "misconception": "High dielectric loss (tanδ) is a good way to get wider antenna impedance bandwidth.",
                        "correction": (
                            "Although dielectric loss lowers Q_t and widens the S11 < -10 dB curve, it turns RF "
                            "power into heat instead of radiation, severely degrading realized gain and efficiency."
                        ),
                    },
                    {
                        "misconception": "Impedance bandwidth guarantees constant radiation pattern and gain across the entire band.",
                        "correction": (
                            "Good S11 only guarantees power enters the port; engineers must independently verify "
                            "pattern bandwidth, cross-polarization, and realized gain (dBi) over the band."
                        ),
                    },
                ],
            },
            "equations": [
                {
                    "id": "eq1",
                    "step_number": 1,
                    "title": "Fractional Impedance Bandwidth vs. Quality Factor and VSWR",
                    "latex": r"\mathrm{FBW} = \frac{f_H - f_L}{f_0} = \frac{\mathrm{VSWR} - 1}{Q_t \sqrt{\mathrm{VSWR}}}",
                    "derivation_notes": (
                        "Modeling the resonant radiator near f_0 as a series/parallel RLC tank with total quality "
                        "factor Q_t directly links the VSWR <= S bandwidth to Q_t. At the standard VSWR = 2:1 "
                        "threshold, FBW = 0.707 / Q_t."
                    ),
                    "variables": [
                        {"symbol": "FBW", "meaning": "Fractional impedance bandwidth (Δf / f_0)", "unit": "dimensionless"},
                        {"symbol": "Q_t", "meaning": "Total loaded quality factor of the resonant radiator", "unit": "dimensionless"},
                        {"symbol": "VSWR", "meaning": "Maximum allowable Voltage Standing Wave Ratio", "unit": "dimensionless"},
                    ],
                    "typical_value_example": (
                        f"At f_0 = {default_freq:.2f} GHz on {sub_name} (ε_r = {default_eps_r:.2f}, h = {default_h_mm:.2f} mm) "
                        f"with Q_t = {p['q_total']:.1f} and VSWR <= 2.0:1, FBW = {p['fbw_pct']:.2f}% (Δf = {p['bw_mhz']:.1f} MHz)."
                    ),
                },
                {
                    "id": "eq2",
                    "step_number": 2,
                    "title": "Total Quality Factor Decomposition",
                    "latex": r"\frac{1}{Q_t} = \frac{1}{Q_{\mathrm{rad}}} + \frac{1}{Q_c} + \frac{1}{Q_d} + \frac{1}{Q_{\mathrm{sw}}}",
                    "derivation_notes": (
                        "Total Q combines useful radiation damping (Q_rad) with unwanted conductor loss (Q_c), "
                        "dielectric loss (Q_d = 1 / tanδ), and surface-wave loss (Q_sw). Radiation efficiency equals "
                        "Q_t / Q_rad, so high-efficiency wideband designs lower Q_rad rather than Q_d."
                    ),
                    "variables": [
                        {"symbol": "Q_rad", "meaning": "Radiation quality factor", "unit": "dimensionless"},
                        {"symbol": "Q_c", "meaning": "Conductor ohmic loss quality factor", "unit": "dimensionless"},
                        {"symbol": "Q_d", "meaning": "Dielectric loss quality factor (1 / tanδ)", "unit": "dimensionless"},
                        {"symbol": "Q_sw", "meaning": "Surface-wave loss quality factor", "unit": "dimensionless"},
                    ],
                    "typical_value_example": (
                        f"On {sub_name} (tanδ = {tan_d:.4f}), Q_d = {1.0/max(1e-5, tan_d):.0f}; low-loss laminates preserve "
                        "radiation efficiency above 85% compared to FR-4 (Q_d ≈ 50)."
                    ),
                },
                {
                    "id": "eq3",
                    "step_number": 3,
                    "title": "Patch Width, Effective Permittivity & Half-Wave Resonant Length",
                    "latex": r"W = \frac{c}{2 f_0}\sqrt{\frac{2}{\varepsilon_r + 1}}, \quad \varepsilon_{\mathrm{eff}} = \frac{\varepsilon_r + 1}{2} + \frac{\varepsilon_r - 1}{2}\left(1 + 12 \frac{h}{W}\right)^{-1/2}, \quad L = \frac{c}{2 f_0 \sqrt{\varepsilon_{\mathrm{eff}}}} - 2\Delta L",
                    "derivation_notes": (
                        "Fringing electric fields partially travel through air above the dielectric, producing "
                        "an effective permittivity ε_eff between 1 and ε_r and lengthening each radiating edge by ΔL."
                    ),
                    "variables": [
                        {"symbol": "W", "meaning": "Radiating patch width", "unit": "m"},
                        {"symbol": "ε_eff", "meaning": "Effective microstrip relative permittivity", "unit": "dimensionless"},
                        {"symbol": "h", "meaning": "Dielectric substrate thickness", "unit": "m"},
                        {"symbol": "L", "meaning": "Physical resonant patch length", "unit": "m"},
                    ],
                    "typical_value_example": (
                        f"At {default_freq:.2f} GHz on {default_h_mm:.2f} mm {sub_name} (ε_r = {default_eps_r:.2f}): "
                        f"W = {p['w_mm']:.2f} mm, ε_eff = {p['eps_eff']:.3f}, ΔL = {p['delta_l_mm']:.3f} mm, "
                        f"and physical L = {p['l_mm']:.2f} mm."
                    ),
                },
                {
                    "id": "eq4",
                    "step_number": 4,
                    "title": "Inset-Fed 50 Ω Impedance Match & Substrate Bandwidth Scaling",
                    "latex": r"R_{\mathrm{in}}(y_0) \approx R_{\mathrm{in}}(0) \cos^2\left(\frac{\pi y_0}{L}\right) \Rightarrow y_0 = \frac{L}{\pi} \arccos\left(\sqrt{\frac{Z_0}{R_{\mathrm{in}}(0)}}\right)",
                    "derivation_notes": (
                        "Inside a TM_100 patch cavity, electric field varies as cos(π y / L), dropping input resistance "
                        "from high edge impedance R_in(0) down to Z_0 = 50 Ω at inset notch depth y_0."
                    ),
                    "variables": [
                        {"symbol": "y_0", "meaning": "Inset feed notch depth from radiating edge", "unit": "m"},
                        {"symbol": "R_in(0)", "meaning": "Radiating edge input resistance", "unit": "Ω"},
                        {"symbol": "Z_0", "meaning": "Target microstrip feedline impedance", "unit": "Ω"},
                    ],
                    "typical_value_example": (
                        f"With R_in(0) ≈ {p['r_in_edge_ohm']:.1f} Ω and Z_0 = {z0:.0f} Ω on {sub_name}, "
                        f"inset depth y_0 = {p['y0_mm']:.2f} mm and {z0:.0f} Ω feed width W_feed = {p['w50_mm']:.2f} mm."
                    ),
                },
            ],
            "physical_parameters": [
                {
                    "name": "frequency_ghz",
                    "label": "Resonant Frequency",
                    "symbol": "f_0",
                    "unit": "GHz",
                    "min": f_min,
                    "max": f_max,
                    "default": default_freq,
                    "step": f_step,
                    "description": "Target resonant center frequency of the radiator.",
                    "interactive_slider": True,
                },
                {
                    "name": "eps_r",
                    "label": "Substrate Permittivity",
                    "symbol": "ε_r",
                    "unit": "dimensionless",
                    "min": 1.2,
                    "max": 10.5,
                    "default": default_eps_r,
                    "step": 0.05,
                    "description": f"Relative permittivity ({sub_name} default ε_r = {default_eps_r:.2f}) controlling patch size and Q_rad.",
                    "interactive_slider": True,
                },
                {
                    "name": "substrate_h_mm",
                    "label": "Substrate Thickness",
                    "symbol": "h",
                    "unit": "mm",
                    "min": 0.25,
                    "max": 6.0,
                    "default": default_h_mm,
                    "step": 0.05,
                    "description": "Dielectric height h; thicker substrates lower Q_t and widen impedance bandwidth.",
                    "interactive_slider": True,
                },
                {
                    "name": "z0_ohm",
                    "label": "Feed Impedance",
                    "symbol": "Z_0",
                    "unit": "Ω",
                    "min": 25,
                    "max": 100,
                    "default": z0,
                    "step": 1,
                    "description": "Reference transmission-line impedance at the antenna feed port.",
                    "interactive_slider": False,
                },
            ],
            "summary_table": {
                "caption": f"{topic_title}: Computed Design & Substrate Trade-Offs at {default_freq:.2f} GHz",
                "headers": ["Substrate / Metric", "ε_r", "Height h (mm)", "Patch W × L (mm)", "Inset y_0 / BW", "Typical Gain (dBi)"],
                "rows": [
                    [f"{sub_name} (Target)", f"{default_eps_r:.2f}", f"{default_h_mm:.2f} mm", f"{p['w_mm']:.2f} × {p['l_mm']:.2f}", f"y_0={p['y0_mm']:.2f} mm ({p['fbw_pct']:.1f}%)", "6.8 dBi"],
                    ["Standard FR-4", "4.40", "1.60 mm", f"{compute_patch_design(default_freq, 4.4, 1.6, z0)['w_mm']:.1f} × {compute_patch_design(default_freq, 4.4, 1.6, z0)['l_mm']:.1f}", f"FBW {compute_patch_design(default_freq, 4.4, 1.6, z0)['fbw_pct']:.1f}%", "5.2 dBi"],
                    ["Rogers RO4003C", "3.55", "1.52 mm", f"{compute_patch_design(default_freq, 3.55, 1.52, z0)['w_mm']:.1f} × {compute_patch_design(default_freq, 3.55, 1.52, z0)['l_mm']:.1f}", f"FBW {compute_patch_design(default_freq, 3.55, 1.52, z0)['fbw_pct']:.1f}%", "6.5 dBi"],
                    ["Rogers RT5880", "2.20", "1.57 mm", f"{compute_patch_design(default_freq, 2.2, 1.57, z0)['w_mm']:.1f} × {compute_patch_design(default_freq, 2.2, 1.57, z0)['l_mm']:.1f}", f"FBW {compute_patch_design(default_freq, 2.2, 1.57, z0)['fbw_pct']:.1f}%", "7.3 dBi"],
                ],
            },
            "hfss_lab_insights": {
                "ansys_hfss_setup": [
                    "Extend the Radiation or PML airbox at least λ_0/4 away from every radiating face and verify mesh convergence at f_0 with Max Delta S <= 0.01 before reading 10 dB Return Loss bandwidth.",
                    "Always include substrate loss tangent tanδ and finite copper conductivity (σ = 5.8e7 S/m) so HFSS does not overestimate Q_t or hide efficiency drops.",
                    "Use an inset feed or coaxial probe sweep in Optimetrics to center the impedance loop squarely around 50 Ω on the Smith chart, maximizing symmetric VSWR <= 2:1 bandwidth.",
                ],
                "hardware_vna_tips": [
                    "Measure S11 on a 1-port SOL-calibrated VNA with the antenna suspended away from metal desks and hands, because nearby dielectrics detune narrowband high-Q patches immediately.",
                    "Inspect the Smith chart resonance loop size: an over-coupled loop crossing slightly to the right of center often gives wider 10 dB Return Loss bandwidth than a critically matched tangent loop.",
                    "Pair VNA S11 bandwidth tests with an anechoic gain sweep to ensure efficiency and realized gain (dBi) stay flat across the full matched band.",
                ],
                "debugging_checklist": [
                    {
                        "symptom": "Measured resonant frequency is 4–6% lower than HFSS simulation on FR-4",
                        "likely_cause": "Batch-to-batch FR-4 ε_r variation (often 4.6–4.8 instead of 4.4) or etched patch oversize.",
                        "fix": "Measure actual substrate ε_r with a ring resonator coupon and trim patch length L proportionally.",
                    },
                    {
                        "symptom": "Probe-fed thick patch (> 3 mm) never reaches S11 < -10 dB on the Smith chart",
                        "likely_cause": "Long coaxial feed pin introduces excess series inductance (+jωL_probe), shifting the loop into the upper inductive hemisphere.",
                        "fix": "Add a series capacitive annular gap around the probe pad or switch to an L-probe / aperture-coupled feed.",
                    },
                    {
                        "symptom": "S11 bandwidth looks wide (6%), yet measured realized gain is 3 dB below expectation",
                        "likely_cause": "High substrate tanδ or thin oxidized copper artificially lowering Q_t via thermal dissipation.",
                        "fix": "Switch from FR-4 (tanδ ≈ 0.02) to low-loss PTFE/hydrocarbon laminate (tanδ <= 0.0027).",
                    },
                ],
            },
            "motion_storyboard": {
                "engine_type": "generic_rf_wave",
                "render_mode": "canvas_2d",
                "title": f"{topic_title} — Coupled E/H Field & Resonance Dynamics",
                "subtitle": "Propagating electromagnetic wave, cavity dispersion, phasor rotation, and live bandwidth/wavelength telemetry",
                "duration_sec": 2.0,
                "fps": 50,
                "total_frames": 100,
                "visual_elements": [
                    {
                        "id": "e_wave",
                        "label": "Electric Field E(z,t)",
                        "color_hex": "#2563EB",
                        "description": "Primary oscillating electric field wave governed by f_0 and substrate ε_r.",
                    },
                    {
                        "id": "h_wave",
                        "label": "Magnetic Field H(z,t)",
                        "color_hex": "#DC2626",
                        "description": "Coupled orthogonal magnetic field wave scaling with wave impedance η.",
                    },
                    {
                        "id": "envelope",
                        "label": "Resonant Envelope",
                        "color_hex": "#059669",
                        "description": "Field confinement envelope illustrating Q-factor and radiation coupling.",
                    },
                ],
                "readout_metrics": [
                    {"key": "frequency_ghz", "label": "Center Freq f_0", "unit": "GHz", "formula_note": "Resonant carrier frequency"},
                    {"key": "lambda_g_mm", "label": "Guided λ_g", "unit": "mm", "formula_note": "c / (f_0 sqrt(ε_r))"},
                    {"key": "fbw_pct", "label": "Est. Bandwidth", "unit": "%", "formula_note": "(VSWR - 1) / (Q_t sqrt(VSWR))"},
                    {"key": "eta_ohm", "label": "Medium η", "unit": "Ω", "formula_note": "376.73 / sqrt(ε_r)"},
                ],
                "keyframe_timestamps": {
                    "frame_start": {
                        "filename": "frame_start.png",
                        "t_norm": 0.0,
                        "caption": f"Cycle start (ωt = 0): coupled E and H fields establish resonant phase along the {topic_title} structure.",
                        "annotation": "ωt = 0° | Coupled E/H Field & Phasor Reference",
                    },
                    "frame_mid": {
                        "filename": "frame_mid.png",
                        "t_norm": 0.25,
                        "caption": "Quarter-cycle (ωt = 90°): phase advances by λ_g/4 as stored electric energy exchanges with magnetic flux.",
                        "annotation": "ωt = 90° | Quarter-Wave Phase Progression",
                    },
                    "frame_peak": {
                        "filename": "frame_peak.png",
                        "t_norm": 0.5,
                        "caption": "Half-cycle (ωt = 180°): full polarity reversal highlighting guided wavelength λ_g and bandwidth scaling.",
                        "annotation": "ωt = 180° | Peak Field Inversion & Telemetry",
                    },
                },
                "beats": [
                    {
                        "t_start": 0.0,
                        "t_end": 0.34,
                        "narration": "Electromagnetic E and H waves propagate in phase at reduced dielectric velocity v_p = c / sqrt(ε_r).",
                        "highlight": "Coupled E(z,t) and H(z,t) wave propagation",
                    },
                    {
                        "t_start": 0.34,
                        "t_end": 0.67,
                        "narration": "Lower ε_r and greater substrate thickness h/λ_0 reduce cavity Q_t, directly expanding VSWR <= 2:1 bandwidth.",
                        "highlight": "Permittivity and substrate height trade-off",
                    },
                    {
                        "t_start": 0.67,
                        "t_end": 1.0,
                        "narration": "Live phasor rotation and telemetry connect guided wavelength λ_g, wave impedance, and Return Loss bandwidth.",
                        "highlight": "Rotating phasor and RF telemetry readouts",
                    },
                ],
            },
            "cue_cards": [
                {
                    "id": "Q1",
                    "question": "Write the exact relationship between fractional impedance bandwidth (FBW), total quality factor Q_t, and maximum VSWR.",
                    "answer": "FBW = (VSWR - 1) / (Q_t * sqrt(VSWR)). For VSWR = 2:1, FBW = 0.707 / Q_t.",
                    "tags": ["impedance_bandwidth", "quality_factor", "vswr"],
                    "difficulty": "core",
                },
                {
                    "id": "Q2",
                    "question": "What are the two fastest substrate changes to widen a microstrip patch antenna's impedance bandwidth?",
                    "answer": "Increase substrate thickness h (raising h/λ_0) and decrease substrate relative permittivity ε_r (e.g., switching from FR-4 ε_r = 4.4 to Rogers ε_r = 2.2 or foam).",
                    "tags": ["microstrip_patch", "substrate", "bandwidth"],
                    "difficulty": "core",
                },
                {
                    "id": "Q3",
                    "question": "Why does a lossy FR-4 substrate make S11 bandwidth look wider than on Rogers RT5880 of the same thickness, and what is the catch?",
                    "answer": "High dielectric loss tanδ lowers Q_d and therefore total Q_t, widening the S11 < -10 dB notch, but the extra bandwidth comes from heat dissipation—severely cutting radiation efficiency and realized gain.",
                    "tags": ["efficiency", "fr4", "loss_tangent"],
                    "difficulty": "applied",
                },
                {
                    "id": "Q4",
                    "question": "What happens if a patch antenna substrate is made too thick (h > 0.05 λ_0) with a coaxial probe feed?",
                    "answer": "Two issues occur: dielectric surface waves degrade efficiency/patterns, and the long coaxial probe pin adds large series inductance that prevents matching unless compensated.",
                    "tags": ["surface_waves", "probe_inductance"],
                    "difficulty": "applied",
                },
                {
                    "id": "Q5",
                    "question": "How can you double or triple a patch's impedance bandwidth without making the board unreasonably thick?",
                    "answer": "Introduce a second tightly coupled resonance—such as cutting a U-slot in the patch, adding a stacked parasitic patch, or using an L-probe / aperture-coupled feed.",
                    "tags": ["wideband_patch", "hfss"],
                    "difficulty": "lab_debug",
                },
                {
                    "id": "Q6",
                    "question": "On a VNA Smith chart, why is a slightly over-coupled impedance loop sometimes preferred over a single point touching exact 50 Ω?",
                    "answer": "Looping tightly around the VSWR = 2:1 circle center keeps |S11| < -10 dB across a wider continuous frequency span than a critically coupled trace that only dips below -10 dB briefly.",
                    "tags": ["vna", "smith_chart", "lab_debug"],
                    "difficulty": "lab_debug",
                },
            ],
            "units_glossary": [
                {"symbol": "GHz", "name": "Gigahertz", "convention": "Carrier resonant frequency unit (10^9 Hz)."},
                {"symbol": "MHz", "name": "Megahertz", "convention": "Absolute impedance bandwidth unit Δf = f_H - f_L."},
                {"symbol": "dB", "name": "Decibel", "convention": "Return Loss and S11 magnitude unit; always dB."},
                {"symbol": "dBi", "name": "Decibels Isotropic", "convention": "Realized antenna gain referenced to an isotropic radiator."},
                {"symbol": "λ", "name": "Wavelength", "convention": "Free-space or guided wavelength used to normalize substrate thickness h/λ."},
                {"symbol": "Ω", "name": "Ohm", "convention": "Antenna feed port characteristic impedance (50 Ω)."},
            ],
        }

    # General RF / Microwave / Telecom fallback synthesizer (dynamically scales with extracted f, substrate, Z_0)
    gen_freq = parsed["frequency_ghz"] or 2.4
    gen_sub = parsed["substrate_name"] or "Rogers RT/duroid 5880"
    gen_eps_r = parsed["eps_r"] or 2.2
    gen_z0 = parsed["z0_ohm"]
    gf_min, gf_max, gf_step = _freq_bounds(gen_freq)
    c0 = 2.99792458e8
    gen_vp_c = 1.0 / math.sqrt(gen_eps_r)
    gen_lam_mm = (c0 / (gen_freq * 1e9 * math.sqrt(gen_eps_r))) * 1e3
    gen_beta = (2.0 * math.pi) / (gen_lam_mm * 1e-3)
    gen_eta = 376.73 / math.sqrt(gen_eps_r)
    is_filter_or_passive = any(
        k in topic_title.lower()
        for k in ("filter", "coupler", "balun", "resonator", "cavity", "hybrid", "circulator", "transformer")
    )
    domain_cat = "rf_systems_general" if not is_filter_or_passive else "impedance_matching"
    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": domain_cat,
        "difficulty_level": "graduate",
        "keywords": [
            topic_title[:36].strip(),
            "electromagnetic propagation",
            "S-parameters",
            "phase velocity",
            "wave impedance",
            gen_sub,
        ],
        "intuition": {
            "summary_30s": (
                f"{topic_title} operates in the distributed electromagnetic regime at {gen_freq:.2f} GHz on "
                f"{gen_sub} (ε_r = {gen_eps_r:.2f}), where guided wavelength is λ = {gen_lam_mm:.2f} mm "
                f"(quarter-wave = {gen_lam_mm/4.0:.2f} mm). Instead of lumped voltages and currents, RF engineers "
                f"analyze coupled E(z,t) and H(z,t) waves, phase delay βz (β = {gen_beta:.1f} rad/m), attenuation α, "
                f"and scattering parameters (S11, S21) referenced to {gen_z0:.0f} Ω ports."
            ),
            "physical_analogy": (
                "Think of guiding ripples through a tuned acoustic channel: smooth impedance transitions let "
                "sound flow forward with minimal echo (low |S11|, high |S21|), whereas abrupt steps or lossy "
                "walls reflect energy back and dampen the signal before it reaches the output."
            ),
            "key_takeaways": [
                "Once circuit dimensions exceed roughly λ/10, distributed wave propagation and phase constant β = 2π/λ must replace lumped assumptions.",
                "Complex propagation constant γ = α + jβ captures both exponential amplitude decay (α in Np/m or dB/m) and spatial phase delay (β in rad/m).",
                "Intrinsic wave impedance η = η_0 / sqrt(ε_r) fixes the E/H field ratio and sets boundary reflection strength at material interfaces.",
                "Scattering parameters S11 (return loss) and S21 (insertion loss/gain) provide complete black-box characterization on a 50 Ω VNA.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "A 3 dB drop in S21 means the signal voltage has dropped by half.",
                    "correction": (
                        "3 dB corresponds to half the POWER (50% power, 0.707 voltage ratio); half the voltage "
                        "amplitude corresponds to a 6.02 dB power drop."
                    ),
                },
                {
                    "misconception": "Signal speed in a PCB dielectric equals the free-space speed of light c.",
                    "correction": (
                        "Dielectric polarization slows phase velocity to v_p = c / sqrt(ε_eff)—roughly 0.48 c on "
                        "FR-4 (ε_r = 4.4) and 0.67 c on Rogers RT/duroid 5880 (ε_r = 2.2)."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Lossy Time-Harmonic Wave Propagation",
                "latex": r"E(z, t) = E_0 e^{-\alpha z} \cos(\omega t - \beta z), \quad H(z, t) = \frac{E_0}{\eta} e^{-\alpha z} \cos(\omega t - \beta z)",
                "derivation_notes": (
                    "Solving Maxwell's curl equations in a homogeneous medium with permittivity ε_r and loss "
                    "attenuation α gives coupled orthogonal E and H waves propagating along +z at phase velocity "
                    "v_p = ω / β."
                ),
                "variables": [
                    {"symbol": "E(z,t)", "meaning": "Instantaneous electric field amplitude", "unit": "V/m"},
                    {"symbol": "H(z,t)", "meaning": "Instantaneous magnetic field amplitude", "unit": "A/m"},
                    {"symbol": "α", "meaning": "Attenuation constant", "unit": "Np/m"},
                    {"symbol": "β", "meaning": "Phase constant (2π / λ)", "unit": "rad/m"},
                    {"symbol": "η", "meaning": "Medium intrinsic wave impedance", "unit": "Ω"},
                ],
                "typical_value_example": (
                    f"At f = {gen_freq:.2f} GHz on {gen_sub} (ε_r = {gen_eps_r:.2f}), λ = {gen_lam_mm:.2f} mm, "
                    f"β = {gen_beta:.2f} rad/m, and η = 376.73 / sqrt({gen_eps_r:.2f}) = {gen_eta:.1f} Ω."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Guided Wavelength and Phase Velocity",
                "latex": r"v_p = \frac{c}{\sqrt{\varepsilon_r}}, \quad \lambda = \frac{v_p}{f} = \frac{c}{f \sqrt{\varepsilon_r}}",
                "derivation_notes": (
                    "Higher relative permittivity shortens physical wavelength by 1/sqrt(ε_r), enabling compact "
                    "distributed microwave circuits while simultaneously tightening mechanical fabrication tolerances."
                ),
                "variables": [
                    {"symbol": "v_p", "meaning": "Electromagnetic phase velocity", "unit": "m/s"},
                    {"symbol": "λ", "meaning": "Guided wavelength", "unit": "m"},
                    {"symbol": "f", "meaning": "RF operating frequency", "unit": "Hz"},
                    {"symbol": "ε_r", "meaning": "Effective relative permittivity", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    f"At {gen_freq:.2f} GHz on {gen_sub} (ε_r = {gen_eps_r:.2f}), v_p = {gen_vp_c:.3f} c and "
                    f"λ = {gen_lam_mm:.2f} mm (quarter-wave = {gen_lam_mm/4.0:.2f} mm)."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Two-Port Insertion Loss and Return Loss in dB",
                "latex": r"\mathrm{IL}_{\mathrm{dB}} = -20 \log_{10} |S_{21}|, \quad \mathrm{RL}_{\mathrm{dB}} = -20 \log_{10} |S_{11}|",
                "derivation_notes": (
                    "In 50 Ω RF systems, Insertion Loss quantifies throughput attenuation from Port 1 to Port 2 "
                    "while Return Loss quantifies reflected echo suppression at Port 1."
                ),
                "variables": [
                    {"symbol": "IL_dB", "meaning": "Insertion Loss in decibels", "unit": "dB"},
                    {"symbol": "RL_dB", "meaning": "Return Loss in decibels", "unit": "dB"},
                    {"symbol": "S_21", "meaning": "Forward transmission scattering parameter", "unit": "dimensionless"},
                    {"symbol": "S_11", "meaning": "Input reflection scattering parameter", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "A low-loss microwave network with |S21| = 0.891 and |S11| = 0.100 exhibits IL = 1.00 dB and RL = 20.0 dB."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Attenuation Rate Conversion (Np/m to dB/m)",
                "latex": r"\alpha_{\mathrm{dB}} = 20 \log_{10}(e) \, \alpha \approx 8.686 \, \alpha",
                "derivation_notes": (
                    "Converting exponential decay e^{-αz} into decibels per meter makes cascade link budgets "
                    "purely additive across cables, traces, filters, and connectors."
                ),
                "variables": [
                    {"symbol": "α_dB", "meaning": "Attenuation constant in dB per meter", "unit": "dB/m"},
                    {"symbol": "α", "meaning": "Attenuation constant in Nepers per meter", "unit": "Np/m"},
                ],
                "typical_value_example": (
                    "An attenuation rate α = 0.25 Np/m equals 2.17 dB/m, yielding 0.43 dB loss over a 20 cm trace."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "frequency_ghz",
                "label": "Operating Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": gf_min,
                "max": gf_max,
                "default": gen_freq,
                "step": gf_step,
                "description": "RF signal frequency governing wavelength λ and phase constant β.",
                "interactive_slider": True,
            },
            {
                "name": "eps_r",
                "label": "Effective Permittivity",
                "symbol": "ε_r",
                "unit": "dimensionless",
                "min": 1.0,
                "max": 10.5,
                "default": gen_eps_r,
                "step": 0.1,
                "description": f"Relative permittivity ({gen_sub} default ε_r = {gen_eps_r:.2f}) controlling wave speed and η.",
                "interactive_slider": True,
            },
            {
                "name": "attenuation_db_m",
                "label": "Attenuation Rate",
                "symbol": "α_dB",
                "unit": "dB/m",
                "min": 0.0,
                "max": 12.0,
                "default": 2.0,
                "step": 0.2,
                "description": "Propagation loss in dB/m damping wave amplitude along z.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "System Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25,
                "max": 100,
                "default": gen_z0,
                "step": 1,
                "description": "Reference port impedance for S-parameter characterization.",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": f"{topic_title}: Key RF Propagation Benchmarks at {gen_freq:.2f} GHz",
            "headers": ["Dielectric", "ε_r", "Phase Speed v_p / c", "Guided λ (mm)", "Quarter-Wave λ/4 (mm)", "Intrinsic η (Ω)"],
            "rows": [
                ["Air / Vacuum", "1.0", "1.000", f"{(c0/(gen_freq*1e9))*1e3:.1f} mm", f"{(c0/(gen_freq*1e9))*1e3/4:.1f} mm", "376.7 Ω"],
                ["Rogers RT5880", "2.2", "0.674", f"{(c0/(gen_freq*1e9*math.sqrt(2.2)))*1e3:.1f} mm", f"{(c0/(gen_freq*1e9*math.sqrt(2.2)))*1e3/4:.1f} mm", "254.0 Ω"],
                ["Rogers RO4350B", "3.48", "0.536", f"{(c0/(gen_freq*1e9*math.sqrt(3.48)))*1e3:.1f} mm", f"{(c0/(gen_freq*1e9*math.sqrt(3.48)))*1e3/4:.1f} mm", "201.9 Ω"],
                ["Standard FR-4", "4.4", "0.477", f"{(c0/(gen_freq*1e9*math.sqrt(4.4)))*1e3:.1f} mm", f"{(c0/(gen_freq*1e9*math.sqrt(4.4)))*1e3/4:.1f} mm", "179.6 Ω"],
                ["Alumina Ceramic", "9.8", "0.319", f"{(c0/(gen_freq*1e9*math.sqrt(9.8)))*1e3:.1f} mm", f"{(c0/(gen_freq*1e9*math.sqrt(9.8)))*1e3/4:.1f} mm", "120.3 Ω"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Confirm Wave Port or Lumped Port reference impedance matches 50 Ω and de-embed feed launch extensions before comparing S11/S21 against analytical models.",
                "Include finite metal conductivity (plus surface roughness Groisse/Huray model above 10 GHz) and substrate tanδ for realistic insertion loss predictions.",
                "Verify passivity (|S11|^2 + |S21|^2 <= 1) and adaptive convergence (Max Delta S <= 0.01 over 2+ passes) before finalizing sweeps.",
            ],
            "hardware_vna_tips": [
                "Run a full 2-port SOLT or TRL calibration at the exact test-fixture reference plane using calibrated torque wrenches.",
                "Verify IF bandwidth (1 kHz or lower) and port power (-10 dBm to 0 dBm) so noise floor stays well below -80 dB without saturating active stages.",
                "Use VNA Time-Domain mode to pinpoint which physical connector, via, or stub causes unexpected reflections.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Measured insertion loss is higher than simulated S21 across the band",
                    "likely_cause": "Copper foil surface roughness, solder-mask dielectric loss, or underestimated connector launch loss.",
                    "fix": "Add Huray roughness and solder-mask layer to the HFSS stackup and measure a thru-line coupon to de-embed SMA launches.",
                },
                {
                    "symptom": "S11 shows unexpected resonance dips outside the intended passband",
                    "likely_cause": "Unintended ground-plane cavity or enclosure box modes excited by loose via stitching.",
                    "fix": "Add ground-stitching vias spaced <= λ_g / 10 along RF traces and check enclosure cutoff frequencies.",
                },
                {
                    "symptom": "Phase response deviates linearly from simulation with frequency",
                    "likely_cause": "Effective substrate ε_r differs slightly from datasheet nominal value.",
                    "fix": "Extract true ε_eff from a reference transmission line's unwrapped ∠S21 slope and update the design model.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "generic_rf_wave",
            "render_mode": "canvas_2d",
            "title": f"{topic_title} — Electromagnetic Wave & Phasor Dynamics",
            "subtitle": "Coupled E(z,t) and H(z,t) traveling waves, attenuation envelope, and rotating RF phasor",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "e_wave",
                    "label": "Electric Field E(z,t)",
                    "color_hex": "#2563EB",
                    "description": "Primary traveling electric field damped by α_dB along z.",
                },
                {
                    "id": "h_wave",
                    "label": "Magnetic Field H(z,t)",
                    "color_hex": "#DC2626",
                    "description": "In-phase orthogonal magnetic field scaled by intrinsic impedance η.",
                },
                {
                    "id": "atten_env",
                    "label": "Attenuation Envelope",
                    "color_hex": "#059669",
                    "description": "Exponential decay envelope exp(-αz) bounding wave amplitude over distance.",
                },
            ],
            "readout_metrics": [
                {"key": "frequency_ghz", "label": "Frequency f", "unit": "GHz", "formula_note": "RF carrier frequency"},
                {"key": "lambda_g_mm", "label": "Guided λ", "unit": "mm", "formula_note": "c / (f sqrt(ε_r))"},
                {"key": "vp_over_c", "label": "Speed v_p / c", "unit": "dimensionless", "formula_note": "1 / sqrt(ε_r)"},
                {"key": "eta_ohm", "label": "Impedance η", "unit": "Ω", "formula_note": "376.73 / sqrt(ε_r)"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": f"Cycle start (ωt = 0): coupled E and H waves launch into the medium at speed v_p = c / sqrt(ε_r).",
                    "annotation": "ωt = 0° | Coupled E & H Wave Launch",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.25,
                    "caption": "Quarter-cycle (ωt = 90°): crests translate forward by λ/4 while exponential envelope exp(-αz) bounds peak amplitude.",
                    "annotation": "ωt = 90° | λ/4 Forward Phase Translation",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.5,
                    "caption": "Half-cycle (ωt = 180°): inverted waveform highlights guided wavelength λ and intrinsic impedance telemetry.",
                    "annotation": "ωt = 180° | Full Wavelength & Attenuation Profile",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.34,
                    "narration": "Electric and magnetic waves travel together at phase speed v_p = c / sqrt(ε_r) with fixed ratio E/H = η.",
                    "highlight": "Coupled E and H wave propagation",
                },
                {
                    "t_start": 0.34,
                    "t_end": 0.67,
                    "narration": "Increasing permittivity ε_r compresses guided wavelength λ and lowers wave impedance η.",
                    "highlight": "Dielectric wavelength compression",
                },
                {
                    "t_start": 0.67,
                    "t_end": 1.0,
                    "narration": "Attenuation α_dB damps wave peaks exponentially along distance while the phasor tracks instantaneous phase.",
                    "highlight": "Attenuation envelope and rotating phasor",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "How does substrate relative permittivity ε_r affect guided wavelength λ and phase velocity v_p?",
                "answer": "Both scale inversely with sqrt(ε_r): v_p = c / sqrt(ε_r) and λ = λ_0 / sqrt(ε_r).",
                "tags": ["wavelength", "permittivity"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "How do you convert attenuation α in Np/m to α_dB in dB/m?",
                "answer": "Multiply by 20 log10(e) ≈ 8.686, so α_dB = 8.686 α.",
                "tags": ["attenuation", "decibels"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "What power ratio corresponds to 3 dB, 10 dB, and 20 dB?",
                "answer": "3 dB ≈ 2x (half power for -3 dB), 10 dB = 10x (10% power for -10 dB), and 20 dB = 100x (1% power for -20 dB).",
                "tags": ["decibels", "rf_fundamentals"],
                "difficulty": "core",
            },
            {
                "id": "Q4",
                "question": "Why are S-parameters preferred over Z- or Y-parameters at microwave frequencies?",
                "answer": "Open and short circuits are hard to realize cleanly at GHz frequencies and can make active devices oscillate; S-parameters use broadband 50 Ω matched terminations.",
                "tags": ["s_parameters", "microwave"],
                "difficulty": "applied",
            },
            {
                "id": "Q5",
                "question": "What is the passivity check for a lossless or lossy 2-port passive RF network in HFSS?",
                "answer": "|S11|^2 + |S21|^2 <= 1 across all frequencies (strictly equal to 1 only if completely lossless and non-radiating).",
                "tags": ["hfss", "passivity", "lab_debug"],
                "difficulty": "lab_debug",
            },
            {
                "id": "Q6",
                "question": "How can you separate SMA connector launch reflections from DUT reflections during a VNA test?",
                "answer": "Use a thru-line calibration coupon (TRL/de-embedding) or VNA Time-Domain Reflectometry / Time Gating to isolate the launch plane.",
                "tags": ["vna", "tdr", "lab_debug"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "GHz", "name": "Gigahertz", "convention": "10^9 Hz RF carrier frequency unit."},
            {"symbol": "dB", "name": "Decibel", "convention": "Logarithmic power/S-parameter ratio; always dB."},
            {"symbol": "Ω", "name": "Ohm", "convention": "Characteristic and intrinsic wave impedance unit (e.g., 50 Ω, 376.73 Ω)."},
            {"symbol": "λ", "name": "Wavelength", "convention": "Spatial period of the RF wave in m or mm."},
            {"symbol": "rad/m", "name": "Radians per Meter", "convention": "Unit of phase constant β = 2π / λ."},
            {"symbol": "dB/m", "name": "Decibels per Meter", "convention": "Distributed transmission attenuation rate α_dB."},
        ],
    }


def _build_dipole_patch_radiation(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Dedicated preset: Dipole & Microstrip Patch Antenna Radiation Patterns and Oscillating Current."""
    parsed = extract_rf_query_params(topic_title)
    freq_ghz = parsed["frequency_ghz"] or 2.45
    is_patch_prompt = "patch" in topic_title.lower()
    default_mode = 1 if is_patch_prompt else 0
    f_min, f_max, f_step = _freq_bounds(freq_ghz, floor_min=0.3)
    c0 = 2.99792458e8
    lam_mm = (c0 / (freq_ghz * 1e9)) * 1e3

    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "antennas_arrays",
        "difficulty_level": "graduate",
        "keywords": [
            "dipole radiation",
            "microstrip patch radiation",
            "E-plane pattern",
            "H-plane pattern",
            "radiation resistance",
            "directivity dBi",
            "far-field",
        ],
        "intuition": {
            "summary_30s": (
                "An antenna launches electromagnetic waves into free space whenever time-varying electric "
                "currents accelerate along a conducting structure. On a half-wave dipole (L = λ/2), sinusoidal "
                "current peaks at the center feed and vanishes at the open tips, carving a figure-eight E-plane "
                "pattern with an omnidirectional H-plane ring (2.15 dBi). Placing a half-wave microstrip patch "
                "over a ground plane turns its two fringing edges into in-phase radiating slots that focus "
                "energy into a single broadside hemisphere (~7 dBi)."
            ),
            "physical_analogy": (
                "Imagine oscillating a vertical wooden dowel up and down in a calm pond: ripples radiate "
                "strongest outward along the water surface (broadside) and zero straight up along the dowel "
                "axis. Backing the radiator with a solid wall (the patch ground plane) reflects backward "
                "ripples forward to double broadside intensity."
            ),
            "key_takeaways": [
                "A resonant half-wave dipole (L = λ/2) exhibits 2.15 dBi directivity, 78° E-plane HPBW, and 73.1 + j42.5 Ω feedpoint impedance (trimmed to ~0.48 λ for pure resonance).",
                "Lengthening a dipole past 1.0 λ creates phase reversals along the wire that split the E-plane main beam into multiple lobes.",
                "A TM_100 microstrip patch radiates from two λ/2-spaced fringing slots above a ground plane, achieving ~6.5–7.5 dBi broadside directivity.",
                "E-plane contains the electric field vector and maximum radiation direction; H-plane is orthogonal and contains the magnetic field vector.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "A vertical dipole radiates strongest straight off its top and bottom tips.",
                    "correction": (
                        "A linear dipole has exact radiation nulls along its wire axis (θ = 0° and 180°) because "
                        "far-field E_θ is proportional to sin(θ) and projected current vanishes end-on."
                    ),
                },
                {
                    "misconception": "A microstrip patch antenna radiates primarily from the copper center of the patch.",
                    "correction": (
                        "The patch center is a voltage node (current maximum); radiation actually originates from "
                        "the fringing electric fields at the two open-circuited radiating edges."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Sinusoidal Standing-Wave Current on a Center-Fed Dipole",
                "latex": r"I(z, t) = I_0 \sin\left(k \left(\frac{L}{2} - |z|\right)\right) \cos(\omega t)",
                "derivation_notes": (
                    "Open-circuit boundary conditions force current to zero at the dipole tips z = ±L/2, "
                    "creating a standing-wave current envelope with wavenumber k = 2π / λ."
                ),
                "variables": [
                    {"symbol": "I(z,t)", "meaning": "Instantaneous wire current at axial position z", "unit": "A"},
                    {"symbol": "I_0", "meaning": "Peak sinusoidal current amplitude", "unit": "A"},
                    {"symbol": "L", "meaning": "Total physical dipole length", "unit": "m"},
                    {"symbol": "k", "meaning": "Free-space wavenumber 2π / λ", "unit": "rad/m"},
                ],
                "typical_value_example": (
                    f"At f = {freq_ghz:.2f} GHz, λ_0 = {lam_mm:.1f} mm so a half-wave dipole has L = {lam_mm * 0.5:.1f} mm "
                    "with peak current at the center feed (z = 0)."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Normalized Far-Field Dipole E-Plane Pattern",
                "latex": r"F(\theta) = \left| \frac{\cos\left(\frac{k L}{2} \cos\theta\right) - \cos\left(\frac{k L}{2}\right)}{\sin\theta} \right|",
                "derivation_notes": (
                    "Integrating the vector magnetic potential A_z over the sinusoidal wire current yields "
                    "the exact thin-wire elevation pattern. For L = λ/2, F(θ) simplifies to |cos((π/2) cosθ) / sinθ|."
                ),
                "variables": [
                    {"symbol": "F(θ)", "meaning": "Normalized far-field electric field amplitude pattern", "unit": "dimensionless"},
                    {"symbol": "θ", "meaning": "Polar elevation angle measured from the dipole axis", "unit": "°"},
                ],
                "typical_value_example": (
                    "For L = 0.5 λ, F(90°) = 1.0 (broadside peak), F(0°) = 0 (axial null), and F(51°) = 0.707 (-3 dB HPBW = 78°)."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Radiation Resistance, Directivity & Realized Gain",
                "latex": r"P_{\mathrm{rad}} = \frac{1}{2} |I_0|^2 R_{\mathrm{rad}}, \quad G_{\mathrm{dBi}} = 10 \log_{10}\left(\eta_{\mathrm{rad}} D\right)",
                "derivation_notes": (
                    "Radiation resistance R_rad represents the equivalent resistance that would dissipate the "
                    "total radiated power P_rad. Realized gain scales directivity D by radiation efficiency η_rad."
                ),
                "variables": [
                    {"symbol": "R_rad", "meaning": "Antenna radiation resistance", "unit": "Ω"},
                    {"symbol": "D", "meaning": "Peak linear directivity", "unit": "dimensionless"},
                    {"symbol": "G_dBi", "meaning": "Antenna gain relative to isotropic radiator", "unit": "dBi"},
                ],
                "typical_value_example": (
                    "A lossless half-wave dipole has R_rad = 73.1 Ω and D = 1.643 (2.15 dBi); a microstrip patch "
                    "with D = 5.0 and η_rad = 0.90 achieves G = 6.53 dBi."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Fraunhofer Far-Field Distance Boundary",
                "latex": r"R_{\mathrm{ff}} = \frac{2 D_{\mathrm{max}}^2}{\lambda_0}",
                "derivation_notes": (
                    "Far-field E-plane and H-plane radiation patterns stabilize once spherical wavefront phase "
                    "error across maximum antenna aperture D_max drops below π/8 (22.5°)."
                ),
                "variables": [
                    {"symbol": "R_ff", "meaning": "Minimum Fraunhofer far-field measurement distance", "unit": "m"},
                    {"symbol": "D_max", "meaning": "Largest physical dimension of the radiator", "unit": "m"},
                    {"symbol": "λ_0", "meaning": "Free-space operating wavelength", "unit": "m"},
                ],
                "typical_value_example": (
                    f"At {freq_ghz:.2f} GHz (λ_0 = {lam_mm:.1f} mm), a 0.5 λ dipole has D_max = {lam_mm * 0.5:.1f} mm "
                    f"and transitions into the far field beyond R_ff ≈ {max(lam_mm, 2 * (lam_mm * 0.5)**2 / lam_mm):.1f} mm."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "electrical_length_lambda",
                "label": "Electrical Length",
                "symbol": "L/λ",
                "unit": "λ",
                "min": 0.1,
                "max": 1.5,
                "default": 0.5,
                "step": 0.05,
                "description": "Normalized radiator length (0.5 λ = half-wave dipole; > 1.0 λ creates multi-lobe patterns).",
                "interactive_slider": True,
            },
            {
                "name": "frequency_ghz",
                "label": "Operating Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": f_min,
                "max": f_max,
                "default": freq_ghz,
                "step": f_step,
                "description": "Carrier frequency determining free-space wavelength λ_0 and physical radiator length.",
                "interactive_slider": True,
            },
            {
                "name": "antenna_mode",
                "label": "Radiator Mode (0=Dipole, 1=Patch)",
                "symbol": "Mode",
                "unit": "dimensionless",
                "min": 0,
                "max": 1,
                "default": default_mode,
                "step": 1,
                "description": "Toggle between Free-Space Center-Fed Dipole (0) and Microstrip Patch over GND (1).",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "Feed Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25,
                "max": 100,
                "default": 50,
                "step": 1,
                "description": "Reference transmission-line impedance at the feed port.",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "Canonical Dipole vs. Microstrip Patch Radiation Metrics",
            "headers": ["Radiator Type", "Electrical Length", "Directivity (dBi)", "E-Plane HPBW", "Feed R_rad (Ω)", "H-Plane Shape"],
            "rows": [
                ["Hertzian Short Dipole", "L << 0.1 λ", "1.76 dBi", "90°", "< 2 Ω", "Omnidirectional circle"],
                ["Half-Wave Dipole", "L = 0.50 λ", "2.15 dBi", "78°", "73.1 Ω", "Omnidirectional circle"],
                ["Full-Wave Dipole", "L = 1.00 λ", "3.82 dBi", "47°", "199 Ω", "Omnidirectional circle"],
                ["Microstrip Patch (TM_100)", "L ≈ 0.49 λ_g", "6.8–7.4 dBi", "65°–72°", "50 Ω (inset)", "Broadside cos(θ) lobe"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Surround the dipole or patch with a Radiation or PML airbox spaced at least λ_0/4 from every radiating surface so far-field integration stays accurate.",
                "Define an Infinite Sphere setup with φ = 0° (E-plane) and φ = 90° (H-plane) at 2° θ increments to plot clean 2D polar gain cuts.",
                "For a center-fed dipole in HFSS, size the lumped-port gap <= λ_0/50 and verify that shortening L to ~0.475 λ cancels the +j42.5 Ω reactance.",
            ],
            "hardware_vna_tips": [
                "Always insert a quarter-wave sleeve balun or ferrite choke on the coax feeding a balanced dipole; otherwise outer-shield currents tilt the radiation pattern.",
                "In an anechoic chamber, verify far-field separation R >= 2 D_max^2 / λ_0 and align Tx/Rx polarizations carefully before recording E-plane and H-plane cuts.",
                "Keep metallic tripods and cables behind the ground plane of a microstrip patch to prevent back-lobe ripple.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Measured dipole E-plane pattern is severely asymmetric (squinted lobe)",
                    "likely_cause": "Unbalanced coaxial feed cable carrying common-mode sheath current that radiates alongside the dipole.",
                    "fix": "Add a bazooka/sleeve balun or RF choke beads right at the feedpoint and route the coax perpendicular to the dipole arms.",
                },
                {
                    "symptom": "Patch antenna shows unexpectedly large back-lobe radiation (< 8 dB front-to-back ratio)",
                    "likely_cause": "Finite ground plane is too small (< λ_0/2 beyond patch edges), causing edge diffraction.",
                    "fix": "Extend the ground plane by at least 0.25 λ_0 past the patch edges on all sides or add an EBG choke.",
                },
                {
                    "symptom": "Dipole resonant frequency is lower than f = c / (2L)",
                    "likely_cause": "Finite wire diameter creates capacitive end-fringing effect that electrically lengthens the dipole.",
                    "fix": "Trim physical dipole length to roughly 0.47–0.48 λ_0 and re-verify Im(Z_in) = 0 on the Smith chart.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "dipole_patch_radiation",
            "render_mode": "canvas_2d",
            "title": f"{topic_title} — Oscillating Current & E/H-Plane Radiation",
            "subtitle": "Live sinusoidal current I(z,t), expanding wavefronts, and polar E-plane / H-plane radiation cuts",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "e_plane",
                    "label": "E-Plane Pattern",
                    "color_hex": "#DC2626",
                    "description": "Elevation far-field electric field radiation cut showing main lobes and nulls.",
                },
                {
                    "id": "h_plane",
                    "label": "H-Plane Pattern",
                    "color_hex": "#0D9488",
                    "description": "Orthogonal magnetic-plane radiation cut (omnidirectional for dipole, broadside for patch).",
                },
                {
                    "id": "wavefronts",
                    "label": "Radiated Wavefronts",
                    "color_hex": "#2563EB",
                    "description": "Expanding electromagnetic wavefronts weighted by angular radiation gain.",
                },
                {
                    "id": "current",
                    "label": "Surface/Wire Current I(z,t)",
                    "color_hex": "#D97706",
                    "description": "Time-harmonic oscillating current distribution driving far-field radiation.",
                },
            ],
            "readout_metrics": [
                {"key": "directivity_dbi", "label": "Directivity", "unit": "dBi", "formula_note": "Peak broadside gain"},
                {"key": "r_rad_ohm", "label": "Rad. Resistance", "unit": "Ω", "formula_note": "2 P_rad / |I_0|^2"},
                {"key": "hpbw_deg", "label": "E-Plane HPBW", "unit": "°", "formula_note": "-3 dB beamwidth"},
                {"key": "wavelength_mm", "label": "Wavelength λ_0", "unit": "mm", "formula_note": "c / f"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "Peak positive current cycle (ωt = 0): dipole/patch current reaches maximum and launches a positive E-field wavefront.",
                    "annotation": "ωt = 0° | Peak Current & Broadside Wavefront Launch",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.25,
                    "caption": "Quarter-cycle (ωt = 90°): current passes zero while charge accumulates at the tips/edges and wavefronts expand outward.",
                    "annotation": "ωt = 90° | Charge Reversal & Wavefront Expansion",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.5,
                    "caption": "Half-cycle (ωt = 180°): reversed current launches opposite-polarity wavefronts tracing the E-plane and H-plane lobes.",
                    "annotation": "ωt = 180° | Polarity Reversal & Full E/H-Plane Cut",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.34,
                    "narration": "Sinusoidal current I(z,t) oscillates along the conductor, launching outward-expanding electromagnetic wavefronts.",
                    "highlight": "Oscillating radiator current and wavefront launch",
                },
                {
                    "t_start": 0.34,
                    "t_end": 0.67,
                    "narration": "Sweep electrical length L/λ from 0.5 λ to 1.25 λ to see the E-plane pattern narrow and split into sidelobes.",
                    "highlight": "Electrical length L/λ vs. E-plane lobe formation",
                },
                {
                    "t_start": 0.67,
                    "t_end": 1.0,
                    "narration": "Toggle Radiator Mode to compare the omnidirectional dipole (2.15 dBi) against the ground-backed microstrip patch (~7 dBi).",
                    "highlight": "Dipole vs. Microstrip Patch directivity and H-plane cut",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "What are the theoretical directivity, E-plane HPBW, and feedpoint impedance of an ideal thin half-wave (0.5 λ) dipole?",
                "answer": "Directivity = 2.15 dBi (1.643 linear), E-plane HPBW = 78°, and Z_in = 73.1 + j42.5 Ω.",
                "tags": ["dipole", "directivity", "radiation_resistance"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "Where are the radiation nulls of a vertical center-fed half-wave dipole located?",
                "answer": "Directly along the wire axis (θ = 0° and θ = 180°), forming a donut-shaped 3D radiation pattern.",
                "tags": ["dipole", "radiation_pattern"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "Why does a microstrip patch antenna achieve ~7 dBi directivity compared to a dipole's 2.15 dBi?",
                "answer": "Its ground plane reflects backward radiation into the upper hemisphere (+3 dB) and its two radiating edges form a two-element broadside array (+1.5–2 dB).",
                "tags": ["microstrip_patch", "directivity"],
                "difficulty": "applied",
            },
            {
                "id": "Q4",
                "question": "What happens to a center-fed dipole's E-plane radiation pattern when its electrical length increases to L = 1.5 λ?",
                "answer": "Out-of-phase current segments appear along the wire, splitting the single broadside beam into multiple angled lobes with deeper nulls.",
                "tags": ["dipole", "sidelobes"],
                "difficulty": "applied",
            },
            {
                "id": "Q5",
                "question": "Why must a balun be placed at the feedpoint of a coax-fed half-wave dipole during VNA and chamber measurements?",
                "answer": "A coaxial cable is unbalanced while a dipole is balanced; without a balun, common-mode current flows down the outer coax braid and distorts both S11 and the radiation pattern.",
                "tags": ["balun", "lab_debug", "vna"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "dBi", "name": "Decibels Isotropic", "convention": "Antenna gain or directivity relative to an ideal isotropic radiator."},
            {"symbol": "λ", "name": "Wavelength", "convention": "Free-space wavelength λ_0 = c / f normalizing radiator length L/λ."},
            {"symbol": "Ω", "name": "Ohm", "convention": "Radiation resistance R_rad and feedpoint impedance Z_in."},
            {"symbol": "°", "name": "Degree", "convention": "Angular coordinate θ and half-power beamwidth HPBW."},
        ],
    }


def _build_circular_polarization(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Dedicated preset: Circular Polarization (RHCP / LHCP), Rotating E-Field Helix & Axial Ratio."""
    parsed = extract_rf_query_params(topic_title)
    freq_ghz = parsed["frequency_ghz"] or 1.575
    is_lhcp = "lhcp" in topic_title.lower() or "left-hand" in topic_title.lower() or "left hand" in topic_title.lower()
    default_lag = 90 if is_lhcp else -90
    f_min, f_max, f_step = _freq_bounds(freq_ghz, floor_min=0.5)
    c0 = 2.99792458e8
    lam_mm = (c0 / (freq_ghz * 1e9)) * 1e3

    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "antennas_arrays",
        "difficulty_level": "graduate",
        "keywords": [
            "circular polarization",
            "RHCP",
            "LHCP",
            "axial ratio",
            "Lissajous ellipse",
            "cross-polarization discrimination",
            "GPS antenna",
        ],
        "intuition": {
            "summary_30s": (
                "Circular polarization occurs when two orthogonal linear electric field components E_x and E_y "
                "have equal amplitude (E_y / E_x = 1) and an exact 90° phase quadrature offset (Δφ = ±90°). "
                "Instead of oscillating in a single plane, the resultant E-field vector maintains constant "
                "magnitude while rotating smoothly in a 3D corkscrew helix along the propagation axis +z. "
                "IEEE right-hand circular polarization (RHCP) rotates clockwise when receding from the viewer "
                "(Δφ = -90°), making satellite and GNSS links immune to Faraday rotation and roll alignment."
            ),
            "physical_analogy": (
                "Think of turning a corkscrew forward into a bottle: the tip traces a circular loop in the "
                "cross-sectional plane while advancing linearly along +z. If the vertical and horizontal "
                "strokes become unequal or shift off 90°, the circle flattens into an ellipse (nonzero Axial Ratio)."
            ),
            "key_takeaways": [
                "Pure circular polarization requires BOTH |E_y| = |E_x| and Δφ = ±90°, yielding an ideal Axial Ratio AR = 0 dB (1:1).",
                "Standard GNSS/satellite specifications define circularly polarized bandwidth as the frequency span where AR <= 3 dB.",
                "A single reflection off a conducting plane reverses handedness (RHCP reflects as LHCP), providing natural multipath rejection for GPS receivers.",
                "Cross-Polarization Discrimination XPD = 20 log10((AR_lin + 1) / (AR_lin - 1)) directly translates Axial Ratio into RHCP/LHCP isolation in dB.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "An Axial Ratio of 3 dB means half the power is lost to cross-polarization.",
                    "correction": (
                        "AR = 3 dB corresponds to a linear axis ratio of 1.41:1 and XPD = 15.3 dB, meaning "
                        "cross-polar power is still 15.3 dB below the co-polar component (< 3% polarization mismatch)."
                    ),
                },
                {
                    "misconception": "Receiving an RHCP wave with a linear dipole incurs infinite polarization loss.",
                    "correction": (
                        "A linear antenna captures exactly half the power of a circularly polarized wave "
                        "(3.01 dB Polarization Loss Factor) regardless of its roll angle."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Orthogonal Traveling-Wave Electric Field Vector",
                "latex": r"\vec{E}(z, t) = \hat{x} E_{x0} \cos(\omega t - k z) + \hat{y} E_{y0} \cos(\omega t - k z + \Delta\phi)",
                "derivation_notes": (
                    "Superposing two orthogonal linearly polarized plane waves traveling along +z with relative "
                    "phase Δφ produces linear (Δφ = 0°, 180°), elliptical, or circular (E_x0 = E_y0, Δφ = ±90°) polarization."
                ),
                "variables": [
                    {"symbol": "E_x0", "meaning": "Amplitude of x-polarized field component", "unit": "V/m"},
                    {"symbol": "E_y0", "meaning": "Amplitude of y-polarized field component", "unit": "V/m"},
                    {"symbol": "Δφ", "meaning": "Phase offset of E_y relative to E_x (-90° = RHCP, +90° = LHCP)", "unit": "°"},
                    {"symbol": "k", "meaning": "Free-space wavenumber 2π / λ_0", "unit": "rad/m"},
                ],
                "typical_value_example": (
                    f"At GPS L1 (f = {freq_ghz:.3f} GHz, λ_0 = {lam_mm:.1f} mm), E_x0 = E_y0 = 1 V/m with Δφ = -90° "
                    "produces pure RHCP whose tip rotates 360° every λ_0 along +z."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Axial Ratio (AR) in Linear and Decibel Forms",
                "latex": r"\mathrm{AR}_{\mathrm{dB}} = 20 \log_{10}\left(\frac{E_{\mathrm{major}}}{E_{\mathrm{minor}}}\right) \geq 0 \, \mathrm{dB}",
                "derivation_notes": (
                    "The ratio of the polarization ellipse's major axis to minor axis quantifies circular purity: "
                    "0 dB is a perfect circle, 3 dB is the standard CP spec limit, and ∞ dB is linear polarization."
                ),
                "variables": [
                    {"symbol": "AR_dB", "meaning": "Axial Ratio expressed in decibels", "unit": "dB"},
                    {"symbol": "E_major", "meaning": "Semi-major axis of the polarization ellipse", "unit": "V/m"},
                    {"symbol": "E_minor", "meaning": "Semi-minor axis of the polarization ellipse", "unit": "V/m"},
                ],
                "typical_value_example": (
                    "When E_y / E_x = 1.0 and Δφ = -75°, AR_lin = 1.30 and AR_dB = 2.30 dB (within the 3 dB CP spec)."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Cross-Polarization Discrimination (XPD) from Axial Ratio",
                "latex": r"\mathrm{XPD}_{\mathrm{dB}} = 20 \log_{10}\left(\frac{\mathrm{AR}_{\mathrm{lin}} + 1}{\mathrm{AR}_{\mathrm{lin}} - 1}\right)",
                "derivation_notes": (
                    "Decomposing an elliptical wave into co-polarized (RHCP) and cross-polarized (LHCP) circular "
                    "components directly yields the isolation ratio XPD in dB."
                ),
                "variables": [
                    {"symbol": "XPD_dB", "meaning": "Co-pol to cross-pol isolation ratio", "unit": "dB"},
                    {"symbol": "AR_lin", "meaning": "Linear Axial Ratio E_major / E_minor", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "An antenna with AR = 1.0 dB (AR_lin = 1.122) achieves XPD = 24.8 dB; at AR = 3.0 dB, XPD = 15.3 dB."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Polarization Loss Factor (PLF)",
                "latex": r"\mathrm{PLF} = |\hat{\rho}_w \cdot \hat{\rho}_a^*|^2, \quad \mathrm{PLF}_{\mathrm{dB}} = 10 \log_{10}(\mathrm{PLF})",
                "derivation_notes": (
                    "The inner product of the incoming wave unit polarization vector and the receiving antenna "
                    "polarization vector sets received power efficiency: 0 dB for matched RHCP-to-RHCP, -3 dB "
                    "for CP-to-linear, and -∞ dB for ideal RHCP-to-LHCP."
                ),
                "variables": [
                    {"symbol": "PLF", "meaning": "Polarization Loss Factor (0 to 1)", "unit": "dimensionless"},
                    {"symbol": "PLF_dB", "meaning": "Polarization mismatch loss in dB", "unit": "dB"},
                ],
                "typical_value_example": (
                    "An ideal RHCP GPS satellite signal received by a linear dipole suffers PLF = 0.5 (-3.01 dB)."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "phase_lag_deg",
                "label": "Phase Lag Δφ (Ey vs Ex)",
                "symbol": "Δφ",
                "unit": "°",
                "min": -180,
                "max": 180,
                "default": default_lag,
                "step": 5,
                "description": "Relative phase between Ey and Ex (-90° = RHCP, +90° = LHCP, 0°/180° = Linear).",
                "interactive_slider": True,
            },
            {
                "name": "amp_ratio",
                "label": "Amplitude Ratio Ey / Ex",
                "symbol": "Ey/Ex",
                "unit": "dimensionless",
                "min": 0.1,
                "max": 2.0,
                "default": 1.0,
                "step": 0.05,
                "description": "Ratio of orthogonal electric field amplitudes (1.0 gives pure circular at Δφ = ±90°).",
                "interactive_slider": True,
            },
            {
                "name": "frequency_ghz",
                "label": "Carrier Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": f_min,
                "max": f_max,
                "default": freq_ghz,
                "step": f_step,
                "description": "RF carrier frequency setting free-space helix pitch wavelength λ_0.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "System Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25,
                "max": 100,
                "default": 50,
                "step": 1,
                "description": "Reference 50 Ω port impedance for 90° hybrid feed networks.",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "Polarization State, Axial Ratio, and Cross-Polarization Isolation Benchmarks",
            "headers": ["Δφ (°)", "Ey / Ex", "Polarization State", "Axial Ratio (dB)", "XPD (dB)", "Typical Application"],
            "rows": [
                ["-90°", "1.00", "Pure RHCP", "0.00 dB", "∞ dB", "GPS L1/L2, Satcom downlink"],
                ["+90°", "1.00", "Pure LHCP", "0.00 dB", "∞ dB", "Dual-pol satcom, RFID"],
                ["-75°", "1.00", "RH Elliptical", "2.30 dB", "17.6 dB", "Within 3 dB CP spec"],
                ["-90°", "1.41", "RH Elliptical", "3.00 dB", "15.3 dB", "Standard CP band-edge limit"],
                ["0°", "1.00", "Linear (45°)", "∞ dB", "0.0 dB", "Slant-45 cellular MIMO"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Plot `dB(AxialRatioValue)` at broadside (θ = 0°, φ = 0°) versus frequency in HFSS Far-Field Reports to directly read your 3 dB AR bandwidth.",
                "Verify handedness by comparing `dB(GainRHCP)` against `dB(GainLHCP)` at θ = 0°; a clean CP patch should show >= 15 dB separation.",
                "For dual-feed CP patches, excite Ports 1 and 2 with equal amplitude and ±90° phase via Edit Sources, or model the 90° branch-line hybrid explicitly.",
            ],
            "hardware_vna_tips": [
                "Measure Axial Ratio in an anechoic chamber using a spinning linear horn antenna: the peak-to-trough ripple in dB on the polar plot equals AR directly.",
                "Check phase balance (90° ± 3°) and amplitude balance (±0.3 dB) of your 90° quadrature hybrid on a 4-port VNA before soldering it to the patch.",
                "Verify that corner-truncated single-feed CP patches are measured on their final enclosure ground plane because housing proximity shifts the two degenerate modes.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Single-feed truncated-corner patch has great S11 (-20 dB) but poor Axial Ratio (AR > 6 dB)",
                    "likely_cause": "Corner truncation area ΔS is over- or under-perturbing the two orthogonal TM_100 / TM_010 modes so their phase split is not 90°.",
                    "fix": "Sweep truncation length in HFSS while watching the Smith chart cusp and minimum Axial Ratio frequency.",
                },
                {
                    "symptom": "Simulated GainLHCP is stronger than GainRHCP when RHCP was intended",
                    "likely_cause": "The +90° and -90° feed ports (or truncated corners) were placed on the opposite diagonal.",
                    "fix": "Swap the 90° phase lag between the x- and y-feed ports or mirror the corner truncation diagonal.",
                },
                {
                    "symptom": "Axial Ratio degrades rapidly off-broadside (|θ| > 40°)",
                    "likely_cause": "E-plane and H-plane beamwidths of the radiator differ at wide elevation angles.",
                    "fix": "Use a symmetric 4-feed sequential-rotation array or choke-ring ground plane to equalize wide-angle E/H patterns.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "circular_polarization",
            "render_mode": "canvas_2d",
            "title": f"{topic_title} — Rotating E-Field Helix & Lissajous Tip",
            "subtitle": "3D corkscrew E-field vector helix, orthogonal Ex/Ey components, and end-on Lissajous ellipse",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "helix",
                    "label": "Total E-Field Helix",
                    "color_hex": "#DC2626",
                    "description": "3D corkscrew locus traced by the resultant electric field vector along +z.",
                },
                {
                    "id": "ex_comp",
                    "label": "Vertical Ex(z,t)",
                    "color_hex": "#2563EB",
                    "description": "Reference vertical electric field component.",
                },
                {
                    "id": "ey_comp",
                    "label": "Horizontal Ey(z,t)",
                    "color_hex": "#0D9488",
                    "description": "Orthogonal electric field component shifted by Δφ and scaled by Ey/Ex.",
                },
                {
                    "id": "tip_vec",
                    "label": "Rotating Vector Tip",
                    "color_hex": "#D97706",
                    "description": "Instantaneous E(0,t) vector sweeping the Lissajous polarization ellipse.",
                },
            ],
            "readout_metrics": [
                {"key": "sense", "label": "Sense", "unit": "dimensionless", "formula_note": "RHCP / LHCP / Linear"},
                {"key": "ar_db", "label": "Axial Ratio", "unit": "dB", "formula_note": "20 log10(E_major / E_minor)"},
                {"key": "xpd_db", "label": "XPD", "unit": "dB", "formula_note": "20 log10((AR+1)/(AR-1))"},
                {"key": "wavelength_mm", "label": "Helix Pitch λ_0", "unit": "mm", "formula_note": "c / f"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "Cycle start (ωt = 0°): E_x peaks while quadrature E_y crosses zero, launching the rotating helix.",
                    "annotation": "ωt = 0° | Ex Peak & Quadrature Helix Start",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.25,
                    "caption": "Quarter-cycle (ωt = 90°): vector tip rotates 90° along the Lissajous circle as E_y reaches peak amplitude.",
                    "annotation": "ωt = 90° | 90° Vector Tip Rotation",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.5,
                    "caption": "Half-cycle (ωt = 180°): vector rotates 180° with constant magnitude, confirming 0 dB Axial Ratio.",
                    "annotation": "ωt = 180° | Constant-Magnitude Circular Locus",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.34,
                    "narration": "Orthogonal Ex and Ey waves in 90° quadrature combine into a constant-amplitude corkscrew helix along +z.",
                    "highlight": "3D rotating E-field helix propagation",
                },
                {
                    "t_start": 0.34,
                    "t_end": 0.67,
                    "narration": "Sweep Phase Lag Δφ from -90° (RHCP) through 0° (Linear) to +90° (LHCP) to watch the Lissajous tip flip handedness.",
                    "highlight": "RHCP to Linear to LHCP phase transition",
                },
                {
                    "t_start": 0.67,
                    "t_end": 1.0,
                    "narration": "Adjust Ey/Ex amplitude ratio away from 1.0 to see Axial Ratio rise above 0 dB and XPD isolation drop.",
                    "highlight": "Axial Ratio (dB) and XPD telemetry",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "What two conditions must orthogonal Ex and Ey plane waves satisfy to produce pure circular polarization (AR = 0 dB)?",
                "answer": "Equal amplitudes (|Ey| = |Ex|) and an exact ±90° phase difference (Δφ = -90° for IEEE RHCP, +90° for LHCP).",
                "tags": ["circular_polarization", "axial_ratio"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "What happens to the handedness of an RHCP wave after a single reflection off a smooth metallic building or ground?",
                "answer": "It reverses handedness from RHCP to LHCP, allowing an RHCP GPS receiver antenna to naturally reject single-bounce multipath.",
                "tags": ["rhcp", "lhcp", "multipath"],
                "difficulty": "applied",
            },
            {
                "id": "Q3",
                "question": "How much Polarization Loss Factor (PLF) occurs when a linear dipole receives an ideal RHCP satellite signal?",
                "answer": "3.01 dB (50% power loss), independent of the dipole's rotational orientation in the plane transverse to propagation.",
                "tags": ["plf", "polarization"],
                "difficulty": "core",
            },
            {
                "id": "Q4",
                "question": "What Cross-Polarization Discrimination (XPD) in dB corresponds to the standard 3.0 dB Axial Ratio specification?",
                "answer": "AR_lin = 10^(3/20) = 1.413, giving XPD = 20 log10((1.413 + 1)/(1.413 - 1)) = 15.3 dB.",
                "tags": ["axial_ratio", "xpd"],
                "difficulty": "applied",
            },
            {
                "id": "Q5",
                "question": "How is Axial Ratio measured in an anechoic chamber using a linearly polarized transmit horn?",
                "answer": "Spin the linear horn through 360° around the boresight axis while recording received power; the peak-to-minimum ripple in dB equals the Axial Ratio.",
                "tags": ["anechoic_chamber", "lab_debug"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "dB", "name": "Decibel", "convention": "Used for Axial Ratio (AR_dB >= 0 dB) and Cross-Pol Discrimination (XPD)."},
            {"symbol": "°", "name": "Degree", "convention": "Phase offset Δφ between orthogonal Ex and Ey field components."},
            {"symbol": "GHz", "name": "Gigahertz", "convention": "RF carrier frequency unit (e.g., 1.575 GHz GPS L1)."},
            {"symbol": "mm", "name": "Millimeter", "convention": "Free-space wavelength λ_0 setting one full 360° helix turn."},
        ],
    }


def _build_ofdm_subcarriers(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Dedicated preset: OFDM Orthogonal Sinc Subcarriers, IFFT Time-Domain Symbol & Cyclic Prefix."""
    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "rf_systems_general",
        "difficulty_level": "graduate",
        "keywords": [
            "OFDM",
            "orthogonal subcarriers",
            "sinc spectrum",
            "IFFT",
            "cyclic prefix",
            "PAPR",
            "5G NR numerology",
        ],
        "intuition": {
            "summary_30s": (
                "Orthogonal Frequency-Division Multiplexing (OFDM) packs dozens to thousands of narrowband "
                "subcarriers tightly together by spacing them at exact Δf = 1 / T_u, where T_u is the useful "
                "IFFT symbol duration. Although each subcarrier's sinc spectrum overlaps its neighbors heavily, "
                "every neighbor crosses exact zero at the peak of every other subcarrier—eliminating inter-carrier "
                "interference (ICI). Prepending a Cyclic Prefix (CP) copied from the symbol's tail absorbs "
                "multipath delay spread and turns linear channel convolution into simple per-subcarrier equalization."
            ),
            "physical_analogy": (
                "Imagine an orchestra where every instrument plays an exact integer harmonic over a fixed "
                "musical measure T_u: when you integrate over the full measure with an FFT, each note isolates "
                "cleanly with zero bleed from the others, and adding a short guard repeat (CP) absorbs room echoes."
            ),
            "key_takeaways": [
                "Subcarrier orthogonality requires Δf = 1 / T_u (e.g., 5G NR Δf = 30 kHz yields T_u = 33.33 μs).",
                "At the center frequency of subcarrier k, all other sinc subcarriers have exact zero amplitude, giving zero ICI in an ideal channel.",
                "The Cyclic Prefix copies the last T_CP microseconds of the IFFT output to the front, preventing ISI whenever T_CP >= channel maximum delay spread τ_max.",
                "Summing N_sc independent subcarriers in the IFFT creates occasional constructive voltage spikes (high PAPR, often 8–11 dB), requiring RF power amplifier backoff.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "OFDM subcarriers do not overlap in frequency because they have guard bands between them.",
                    "correction": (
                        "OFDM subcarriers DO overlap extensively in frequency! Orthogonality relies on exact "
                        "sinc zero-crossings spaced by Δf = 1/T_u, achieving nearly 2x higher spectral efficiency than FDM."
                    ),
                },
                {
                    "misconception": "The Cyclic Prefix is just dead silence (zero padding) between OFDM symbols.",
                    "correction": (
                        "The CP is an exact copy of the symbol's tail, not silence; copying the tail preserves "
                        "circular convolution so the receiver FFT sees a clean single-tap frequency response H(k)."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "OFDM Orthogonality Condition & Useful Symbol Duration",
                "latex": r"\Delta f = \frac{1}{T_u}, \quad \int_0^{T_u} e^{j 2\pi k \Delta f t} e^{-j 2\pi m \Delta f t} \, dt = T_u \, \delta_{km}",
                "derivation_notes": (
                    "Integrating the product of two subcarriers over one useful symbol period T_u = 1/Δf "
                    "vanishes whenever k != m, guaranteeing zero inter-carrier interference after FFT demodulation."
                ),
                "variables": [
                    {"symbol": "Δf", "meaning": "Subcarrier spacing in frequency", "unit": "kHz"},
                    {"symbol": "T_u", "meaning": "Useful OFDM IFFT symbol duration", "unit": "μs"},
                    {"symbol": "δ_km", "meaning": "Kronecker delta (1 if k = m, else 0)", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "In 5G NR numerology μ = 1 (n78 mid-band), Δf = 30 kHz yields T_u = 33.33 μs; with 7% normal CP, "
                    "T_CP = 2.34 μs and total symbol duration T_sym = 35.67 μs."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "Time-Domain IFFT Baseband OFDM Symbol Synthesis",
                "latex": r"s[n] = \frac{1}{\sqrt{N}} \sum_{k=0}^{N-1} X[k] \, e^{j \frac{2\pi k n}{N}}, \quad n = 0, 1, \ldots, N-1",
                "derivation_notes": (
                    "Instead of N hardware oscillators, an N-point Inverse FFT synthesizes all orthogonal "
                    "modulated QAM/QPSK subcarriers X[k] simultaneously in digital baseband."
                ),
                "variables": [
                    {"symbol": "s[n]", "meaning": "Discrete time-domain IFFT baseband sample", "unit": "V"},
                    {"symbol": "X[k]", "meaning": "Complex QAM/QPSK symbol on subcarrier k", "unit": "V"},
                    {"symbol": "N", "meaning": "FFT/IFFT transform size", "unit": "dimensionless"},
                ],
                "typical_value_example": (
                    "An 8-subcarrier OFDM burst with Δf = 30 kHz occupies B = 8 × 30 kHz = 240 kHz."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Frequency-Domain Sinc Subcarrier Spectrum",
                "latex": r"S_k(f) = T_u \, \mathrm{sinc}\left((f - k \Delta f) T_u\right) = T_u \frac{\sin\left(\pi (f - k \Delta f) T_u\right)}{\pi (f - k \Delta f) T_u}",
                "derivation_notes": (
                    "Windowing each continuous sinusoid to duration T_u produces a sinc(x) spectrum whose "
                    "zeros fall on every integer multiple m Δf (m != k)."
                ),
                "variables": [
                    {"symbol": "S_k(f)", "meaning": "Frequency spectrum of subcarrier k", "unit": "V/Hz"},
                    {"symbol": "f", "meaning": "Baseband frequency offset", "unit": "kHz"},
                ],
                "typical_value_example": (
                    "Subcarrier k = 0 peaks at 0 kHz and crosses exact zero at ±30 kHz, ±60 kHz, ±90 kHz, etc."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Peak-to-Average Power Ratio (PAPR)",
                "latex": r"\mathrm{PAPR}_{\mathrm{dB}} = 10 \log_{10}\left( \frac{\max_t |s(t)|^2}{\mathrm{E}[|s(t)|^2]} \right)",
                "derivation_notes": (
                    "When many subcarriers momentarily align in phase, instantaneous envelope power spikes "
                    "far above average power, driving RF power amplifiers into nonlinear compression and ACLR regrowth."
                ),
                "variables": [
                    {"symbol": "PAPR_dB", "meaning": "Peak-to-Average Power Ratio in dB", "unit": "dB"},
                    {"symbol": "s(t)", "meaning": "Composite time-domain OFDM baseband waveform", "unit": "V"},
                ],
                "typical_value_example": (
                    "An 8-subcarrier OFDM waveform typically exhibits 6–9 dB PAPR, requiring 6+ dB PA output backoff or CFR/DPD."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "num_subcarriers",
                "label": "Subcarrier Count",
                "symbol": "N_sc",
                "unit": "dimensionless",
                "min": 4,
                "max": 16,
                "default": 8,
                "step": 1,
                "description": "Number of orthogonal sinc subcarriers summed in the IFFT symbol.",
                "interactive_slider": True,
            },
            {
                "name": "subcarrier_spacing_khz",
                "label": "Subcarrier Spacing",
                "symbol": "Δf",
                "unit": "kHz",
                "min": 15,
                "max": 120,
                "default": 30,
                "step": 15,
                "description": "5G NR numerology subcarrier spacing (15, 30, 60, 120 kHz) setting T_u = 1/Δf.",
                "interactive_slider": True,
            },
            {
                "name": "cp_ratio_pct",
                "label": "Cyclic Prefix Ratio",
                "symbol": "CP",
                "unit": "%",
                "min": 0,
                "max": 25,
                "default": 7,
                "step": 1,
                "description": "Guard interval percentage copied from symbol tail to absorb multipath delay spread.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "RF Port Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25,
                "max": 100,
                "default": 50,
                "step": 1,
                "description": "Reference 50 Ω impedance for RF transmitter EVM and ACLR testing.",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "5G NR OFDM Numerology Scaling (μ = 0 to 3)",
            "headers": ["Numerology μ", "Spacing Δf (kHz)", "Useful T_u (μs)", "Normal CP (~7%)", "Max Cell Delay", "Typical Band"],
            "rows": [
                ["μ = 0", "15 kHz", "66.67 μs", "4.69 μs", "Large macro cells", "Sub-1 GHz / LTE"],
                ["μ = 1", "30 kHz", "33.33 μs", "2.34 μs", "Urban macro/micro", "3.5 GHz n78 5G"],
                ["μ = 2", "60 kHz", "16.67 μs", "1.17 μs", "Small cells / indoor", "C-band / FR1"],
                ["μ = 3", "120 kHz", "8.33 μs", "0.59 μs", "Short-range LOS", "28 GHz mmWave FR2"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Ensure antenna and filter group delay ripple stays flat across the full OFDM channel bandwidth (e.g., 100 MHz in n78) so edge subcarriers do not experience phase distortion.",
                "Check wideband S11 <= -10 dB across all active subcarriers; a narrowband antenna notch selectively attenuates subcarriers near the band edge and degrades EVM.",
                "Export touchstone `.s2p` files into Ansys Circuit / SystemVue to run co-simulation of OFDM PAPR, PA compression, and ACLR spectral regrowth.",
            ],
            "hardware_vna_tips": [
                "Measure RF power amplifier AM-AM and AM-PM compression with a VNA/VSA at least 8–10 dB below P1dB to accommodate OFDM PAPR peaks without failing 3GPP ACLR.",
                "Verify local oscillator (LO) phase noise closely around Δf offsets (15–120 kHz), because close-in phase noise smears subcarrier orthogonality and raises common phase error (CPE).",
                "Check EVM vs. subcarrier index on a Vector Signal Analyzer: a U-shaped EVM curve points to RF filter/antenna roll-off or IQ imbalance.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "OFDM constellation blurs evenly across all subcarriers even at high SNR",
                    "likely_cause": "Carrier frequency offset (CFO) or LO phase noise breaking exact Δf = 1/T_u orthogonality (ICI).",
                    "fix": "Lock Tx/Rx to a shared 10 MHz reference, widen Δf numerology, or lower VCO close-in phase noise.",
                },
                {
                    "symptom": "Adjacent Channel Leakage Ratio (ACLR) fails mask when transmitting 64-QAM OFDM",
                    "likely_cause": "High OFDM PAPR peaks clipping inside the RF power amplifier.",
                    "fix": "Apply Crest Factor Reduction (CFR), Digital Pre-Distortion (DPD), or increase PA output backoff by 2–3 dB.",
                },
                {
                    "symptom": "Severe ISI occurs in a long-range outdoor multipath channel",
                    "likely_cause": "Channel delay spread τ_max exceeds the Cyclic Prefix duration T_CP.",
                    "fix": "Switch to extended CP (25%) or select a smaller subcarrier spacing Δf to lengthen T_CP.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "ofdm_subcarriers",
            "render_mode": "canvas_2d",
            "title": f"{topic_title} — Orthogonal Sinc Subcarriers & IFFT + CP",
            "subtitle": "Overlapping frequency-domain sinc subcarriers with zero-ICI peaks and time-domain IFFT symbol with Cyclic Prefix",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "sinc_sc",
                    "label": "Orthogonal Sinc Subcarriers",
                    "color_hex": "#2563EB",
                    "description": "Individual sinc spectra spaced by Δf = 1/T_u with zero crossings at all neighbor peaks.",
                },
                {
                    "id": "active_peak",
                    "label": "Zero-ICI Sample Peak",
                    "color_hex": "#DC2626",
                    "description": "Active subcarrier sampling line showing zero interference from neighboring carriers.",
                },
                {
                    "id": "cp_guard",
                    "label": "Cyclic Prefix (CP)",
                    "color_hex": "#D97706",
                    "description": "Guard interval at symbol start copied from the symbol tail.",
                },
                {
                    "id": "cp_tail",
                    "label": "Copied Symbol Tail",
                    "color_hex": "#0D9488",
                    "description": "End segment of the useful IFFT symbol duplicated into the CP.",
                },
            ],
            "readout_metrics": [
                {"key": "bw_khz", "label": "Channel BW", "unit": "kHz", "formula_note": "N_sc * Δf"},
                {"key": "tu_us", "label": "Useful T_u", "unit": "μs", "formula_note": "1 / Δf"},
                {"key": "tcp_us", "label": "Cyclic Prefix", "unit": "μs", "formula_note": "CP% * T_u"},
                {"key": "papr_db", "label": "PAPR", "unit": "dB", "formula_note": "10 log10(Peak / Avg)"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "Symbol start: Cyclic Prefix guard interval transmits the copied tail while subcarrier 0 highlights zero-ICI alignment.",
                    "annotation": "t = 0 | Cyclic Prefix & Subcarrier 0 Peak",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.25,
                    "caption": "Mid-symbol: composite IFFT waveform sums all N_sc carriers while the active probe steps across orthogonal sinc peaks.",
                    "annotation": "t = T/4 | Composite IFFT Superposition & PAPR",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.5,
                    "caption": "Second half of symbol: tail segment matches the prepended CP, preserving circular convolution in multipath.",
                    "annotation": "t = T/2 | Tail-to-CP Continuity & Orthogonality",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.34,
                    "narration": "Each subcarrier has a sinc spectrum peaking at kΔf while crossing exact zero at every other subcarrier center.",
                    "highlight": "Orthogonal sinc zero-crossings (zero ICI)",
                },
                {
                    "t_start": 0.34,
                    "t_end": 0.67,
                    "narration": "The IFFT combines all subcarriers into a single time-domain burst s(t) with high instantaneous PAPR peaks.",
                    "highlight": "Time-domain IFFT waveform and PAPR",
                },
                {
                    "t_start": 0.67,
                    "t_end": 1.0,
                    "narration": "The shaded Cyclic Prefix copies the symbol tail to the front, absorbing multipath echoes without ISI.",
                    "highlight": "Cyclic Prefix guard interval vs. Δf numerology",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "Why does an OFDM receiver experience zero Inter-Carrier Interference (ICI) even though adjacent sinc subcarriers overlap?",
                "answer": "Because subcarriers are spaced at Δf = 1/T_u, placing the peak of subcarrier k directly on the exact zero-crossings of every other subcarrier's sinc spectrum.",
                "tags": ["ofdm", "orthogonality", "sinc"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "Calculate the useful symbol duration T_u for 5G NR numerology μ = 1 (Δf = 30 kHz).",
                "answer": "T_u = 1 / Δf = 1 / 30,000 Hz = 33.33 μs.",
                "tags": ["5g_nr", "ofdm", "numerology"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "What are the two main roles of the Cyclic Prefix (CP) in an OFDM symbol?",
                "answer": "1) Prevents Inter-Symbol Interference (ISI) when T_CP >= multipath delay spread; 2) converts linear channel convolution into circular convolution for simple 1-tap FFT equalization.",
                "tags": ["cyclic_prefix", "multipath"],
                "difficulty": "core",
            },
            {
                "id": "Q4",
                "question": "Why do OFDM transmitters require significant RF power amplifier backoff or DPD compared to constant-envelope FM/GMSK?",
                "answer": "Constructive summation of many independent subcarriers creates high PAPR (8–11 dB); driving a PA near saturation clips peaks and causes severe ACLR and EVM degradation.",
                "tags": ["papr", "pa_linearity", "aclr"],
                "difficulty": "applied",
            },
            {
                "id": "Q5",
                "question": "Why does 28 GHz mmWave 5G NR use wider subcarrier spacing (120 kHz) instead of 15 kHz?",
                "answer": "Higher carrier frequencies have stronger oscillator phase noise and larger Doppler shifts; wider Δf = 120 kHz reduces sensitivity to both phase noise and Doppler-induced ICI.",
                "tags": ["mmwave", "phase_noise", "lab_debug"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "kHz", "name": "Kilohertz", "convention": "Subcarrier spacing Δf and narrowband channel width."},
            {"symbol": "μs", "name": "Microsecond", "convention": "Useful symbol time T_u = 1/Δf and Cyclic Prefix T_CP."},
            {"symbol": "dB", "name": "Decibel", "convention": "PAPR, ACLR, and EVM power ratio metrics."},
            {"symbol": "%", "name": "Percent", "convention": "Cyclic Prefix overhead ratio T_CP / T_u."},
        ],
    }


def _build_radar_doppler_fresnel(topic_title: str, topic_slug: str) -> dict[str, Any]:
    """Dedicated preset: Radar Doppler Shift & 1st Fresnel Zone Line-of-Sight Propagation."""
    parsed = extract_rf_query_params(topic_title)
    freq_ghz = parsed["frequency_ghz"] or 5.8
    dist_km = parsed["distance_km"] or 4.0
    f_min, f_max, f_step = _freq_bounds(freq_ghz, floor_min=0.5)
    c0 = 2.99792458e8
    lam_m = c0 / (freq_ghz * 1e9)
    r1_m = 0.5 * math.sqrt(lam_m * dist_km * 1000.0)
    fd_45_hz = (2.0 * 45.0 * freq_ghz * 1e9) / c0

    return {
        "schema_version": "1.0.0",
        "topic_title": topic_title,
        "topic_slug": topic_slug,
        "domain_category": "radar_gpr_pulses",
        "difficulty_level": "graduate",
        "keywords": [
            "Doppler shift",
            "Fresnel zone",
            "radar propagation",
            "free-space path loss",
            "radial velocity",
            "60% clearance",
        ],
        "intuition": {
            "summary_30s": (
                "In wireless links and radar systems, electromagnetic energy does not travel along an "
                "infinitely thin laser line—it fills a prolate ellipsoid around the line of sight called the "
                "1st Fresnel Zone, whose radius peaks at r_1 = 0.5 sqrt(λ D) at midpoint. Keeping at least "
                "60% of the 1st Fresnel zone clear of terrain prevents severe diffraction fading. When a "
                "radar target moves at radial velocity v_r, the reflected wavefronts compress (approaching) "
                "or stretch (receding), shifting the return echo frequency by f_d = 2 v_r f_0 / c."
            ),
            "physical_analogy": (
                "Think of an ambulance siren echoing off a moving car inside a canyon: the car's motion "
                "raises or lowers the echo pitch (Doppler shift), while trees jutting too close to the sound "
                "corridor (the Fresnel ellipsoid) cast acoustic shadows even if you can still visually see the car."
            ),
            "key_takeaways": [
                "Monostatic radar Doppler shift carries a factor of 2 (f_d = 2 v_r f_0 / c) because the wave experiences Doppler compression both arriving at and reflecting from the target.",
                "The 1st Fresnel zone midpoint radius r_1 = 0.5 sqrt(λ D) shrinks at higher frequencies and expands on longer links.",
                "Clearing >= 60% of the 1st Fresnel zone (0.6 r_1) ensures near free-space path loss with < 1 dB diffraction penalty.",
                "Radar received power falls as 1 / R^4 (two-way spherical spreading), whereas one-way communication FSPL falls as 1 / D^2.",
            ],
            "common_misconceptions": [
                {
                    "misconception": "Visual line of sight (seeing the distant tower) guarantees zero Fresnel diffraction loss.",
                    "correction": (
                        "Even with an unobstructed optical line of sight, an obstacle grazing the LOS axis blocks "
                        "half the 1st Fresnel zone and introduces ~6 dB of knife-edge diffraction loss."
                    ),
                },
                {
                    "misconception": "Radar Doppler shift is f_d = v_r / λ, the same as one-way communications.",
                    "correction": (
                        "Monostatic radar is a two-way path, so Doppler shift is doubled: f_d = 2 v_r / λ = 2 v_r f_0 / c."
                    ),
                },
            ],
        },
        "equations": [
            {
                "id": "eq1",
                "step_number": 1,
                "title": "Two-Way Monostatic Radar Doppler Frequency Shift",
                "latex": r"f_d = \frac{2 v_r f_0}{c} = \frac{2 v_r}{\lambda_0}",
                "derivation_notes": (
                    "For a target moving at radial velocity v_r << c toward (+v_r) or away from (-v_r) the radar, "
                    "the two-way phase rate d(2kR)/dt produces a frequency shift proportional to carrier f_0."
                ),
                "variables": [
                    {"symbol": "f_d", "meaning": "Two-way Doppler frequency shift", "unit": "Hz"},
                    {"symbol": "v_r", "meaning": "Radial target velocity (+ approaching, - receding)", "unit": "m/s"},
                    {"symbol": "f_0", "meaning": "Transmitted carrier frequency", "unit": "Hz"},
                    {"symbol": "λ_0", "meaning": "Free-space carrier wavelength", "unit": "m"},
                ],
                "typical_value_example": (
                    f"At f_0 = {freq_ghz:.1f} GHz and v_r = +45 m/s, f_d = +{fd_45_hz:.1f} Hz ({fd_45_hz/1000.0:.2f} kHz)."
                ),
            },
            {
                "id": "eq2",
                "step_number": 2,
                "title": "1st Fresnel Zone Radius Along a Line-of-Sight Path",
                "latex": r"r_1(d_1, d_2) = \sqrt{\frac{\lambda_0 d_1 d_2}{d_1 + d_2}}, \quad r_{1,\mathrm{max}} = \frac{1}{2}\sqrt{\lambda_0 D}",
                "derivation_notes": (
                    "Points on the 1st Fresnel ellipsoid have total path length d_1 + d_2 = D + λ_0/2, so "
                    "reflections inside this boundary add constructively while grazing obstructions cause destructive interference."
                ),
                "variables": [
                    {"symbol": "r_1", "meaning": "1st Fresnel zone radius at position d_1", "unit": "m"},
                    {"symbol": "D", "meaning": "Total link distance d_1 + d_2", "unit": "m"},
                    {"symbol": "λ_0", "meaning": "Free-space wavelength c / f_0", "unit": "m"},
                ],
                "typical_value_example": (
                    f"At {freq_ghz:.1f} GHz over D = {dist_km:.1f} km, midpoint r_1 = {r1_m:.1f} m and 60% clearance = {0.6 * r1_m:.1f} m."
                ),
            },
            {
                "id": "eq3",
                "step_number": 3,
                "title": "Free-Space Path Loss (FSPL) & Round-Trip Radar Delay",
                "latex": r"\mathrm{FSPL}_{\mathrm{dB}} = 32.45 + 20 \log_{10}(f_{\mathrm{MHz}}) + 20 \log_{10}(D_{\mathrm{km}}), \quad \tau = \frac{2 D}{c}",
                "derivation_notes": (
                    "One-way free-space attenuation grows by 6 dB per doubling of distance or frequency, while "
                    "two-way radar pulse echo delay τ = 2D/c gives ~6.67 μs per km of range."
                ),
                "variables": [
                    {"symbol": "FSPL_dB", "meaning": "One-way Free-Space Path Loss", "unit": "dB"},
                    {"symbol": "D_km", "meaning": "Path length in kilometers", "unit": "km"},
                    {"symbol": "τ", "meaning": "Two-way radar echo round-trip delay", "unit": "s"},
                ],
                "typical_value_example": (
                    f"At {freq_ghz:.1f} GHz and D = {dist_km:.1f} km, FSPL = {32.45 + 20*math.log10(freq_ghz*1000) + 20*math.log10(dist_km):.1f} dB "
                    f"and radar round-trip delay τ = {(2 * dist_km * 1000 / c0) * 1e6:.1f} μs."
                ),
            },
            {
                "id": "eq4",
                "step_number": 4,
                "title": "Monostatic Radar Range Equation",
                "latex": r"P_r = \frac{P_t G^2 \lambda_0^2 \sigma}{(4\pi)^3 R^4}",
                "derivation_notes": (
                    "Combining outbound spreading (1 / 4πR^2), target radar cross-section σ, and return "
                    "spreading (1 / 4πR^2) yields the classic R^4 radar power falloff."
                ),
                "variables": [
                    {"symbol": "P_r", "meaning": "Received echo power", "unit": "W"},
                    {"symbol": "σ", "meaning": "Target Radar Cross-Section (RCS)", "unit": "m^2"},
                    {"symbol": "R", "meaning": "Slant range to target", "unit": "m"},
                ],
                "typical_value_example": (
                    "Doubling radar range R drops received echo power by 16x (-12.04 dB) due to 1/R^4 spreading."
                ),
            },
        ],
        "physical_parameters": [
            {
                "name": "frequency_ghz",
                "label": "Carrier / Radar Frequency",
                "symbol": "f_0",
                "unit": "GHz",
                "min": f_min,
                "max": max(f_max, 24.0),
                "default": freq_ghz,
                "step": f_step,
                "description": "Operating frequency scaling Doppler shift f_d, FSPL, and Fresnel zone radius r_1.",
                "interactive_slider": True,
            },
            {
                "name": "target_velocity_mps",
                "label": "Radial Target Velocity",
                "symbol": "v_r",
                "unit": "m/s",
                "min": -150,
                "max": 150,
                "default": 45,
                "step": 5,
                "description": "Target radial speed (+ approaching compresses wavefronts, - receding stretches them).",
                "interactive_slider": True,
            },
            {
                "name": "link_distance_km",
                "label": "Range / Link Distance",
                "symbol": "D",
                "unit": "km",
                "min": 0.2,
                "max": 20.0,
                "default": min(20.0, max(0.2, dist_km)),
                "step": 0.2,
                "description": "Distance from Tx to Target/Rx controlling Fresnel radius r_1, FSPL, and echo delay τ.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "RF Port Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 25,
                "max": 100,
                "default": 50,
                "step": 1,
                "description": "Reference 50 Ω RF transceiver front-end impedance.",
                "interactive_slider": False,
            },
        ],
        "summary_table": {
            "caption": "Doppler Shift (at v_r = 45 m/s) and Midpoint 1st Fresnel Radius (at D = 4 km) Across Bands",
            "headers": ["Frequency (GHz)", "Wavelength λ_0", "Doppler f_d (45 m/s)", "1st Fresnel r_1 (4 km)", "60% Clearance", "FSPL (4 km)"],
            "rows": [
                ["0.9 GHz", "333.1 mm", "+270 Hz", "18.3 m", "11.0 m", "103.6 dB"],
                ["2.4 GHz", "124.9 mm", "+720 Hz", "11.2 m", "6.7 m", "112.1 dB"],
                ["5.8 GHz", "51.7 mm", "+1.74 kHz", "7.2 m", "4.3 m", "119.8 dB"],
                ["10.0 GHz", "30.0 mm", "+3.00 kHz", "5.5 m", "3.3 m", "124.5 dB"],
                ["24.0 GHz", "12.5 mm", "+7.20 kHz", "3.5 m", "2.1 m", "132.1 dB"],
            ],
        },
        "hfss_lab_insights": {
            "ansys_hfss_setup": [
                "Use HFSS SBR+ (Shooting and Bouncing Rays) for electrically large radar cross-section (RCS) and urban Fresnel obstruction studies where full FEM meshes are impractical.",
                "Verify narrow-beam antenna sidelobe levels (<= -20 dB) in HFSS Far-Field plots to suppress ground clutter returns at zero Doppler.",
                "Include radome dielectric thickness (~λ_g/2) in HFSS when modeling 24 GHz or 77 GHz automotive Doppler radars to avoid beam squint and loss.",
            ],
            "hardware_vna_tips": [
                "In CW Doppler radar testing, keep Tx-to-Rx isolation high (>= 35 dB) so direct leakage does not saturate the LNA or mixer before weak target echoes arrive.",
                "Measure link path clearance accounting for earth curvature bulge (k = 4/3 effective earth radius) plus 60% of r_1 plus tree/building height.",
                "Check receiver phase noise at the expected Doppler offset f_d (hundreds of Hz to tens of kHz) because LO phase noise sets the minimum detectable moving target.",
            ],
            "debugging_checklist": [
                {
                    "symptom": "Microwave backhaul link experiences 8–12 dB unexplained fade despite clear visual LOS",
                    "likely_cause": "Terrain ridge or building intrudes inside 60% of the 1st Fresnel zone, causing knife-edge diffraction.",
                    "fix": "Raise antenna mast heights to clear >= 0.6 r_1 or move to a higher frequency band with a narrower Fresnel ellipsoid.",
                },
                {
                    "symptom": "Doppler radar reports wrong speed sign or aliased velocities",
                    "likely_cause": "Single-channel (real) mixer cannot distinguish +f_d from -f_d, or PRF is below 2 f_d,max.",
                    "fix": "Use a quadrature I/Q receiver to resolve approach vs. recede sign and raise PRF above Nyquist 2 f_d,max.",
                },
                {
                    "symptom": "Moving target echo is buried under stationary clutter near 0 Hz",
                    "likely_cause": "Strong static reflections (walls/ground) leak phase noise into low-Doppler bins.",
                    "fix": "Apply a Moving Target Indicator (MTI) high-pass clutter filter and lower transmitter LO phase noise.",
                },
            ],
        },
        "motion_storyboard": {
            "engine_type": "radar_doppler_fresnel",
            "render_mode": "canvas_2d",
            "title": f"{topic_title} — Doppler Wavefronts & 1st Fresnel Ellipsoid",
            "subtitle": "Outbound vs. Doppler-shifted echo wavefronts, 1st Fresnel 60% clearance zone, and live Doppler spectrum",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 100,
            "visual_elements": [
                {
                    "id": "tx_wave",
                    "label": "Outbound Tx Wavefronts",
                    "color_hex": "#2563EB",
                    "description": "Constant-wavelength wavefronts radiated from the transmitter at carrier f_0.",
                },
                {
                    "id": "rx_echo",
                    "label": "Doppler Echo Wavefronts",
                    "color_hex": "#DC2626",
                    "description": "Reflected wavefronts compressed (+v_r) or stretched (-v_r) by target motion.",
                },
                {
                    "id": "fresnel_zone",
                    "label": "1st Fresnel Ellipsoid (r_1)",
                    "color_hex": "#0D9488",
                    "description": "Primary electromagnetic clearance corridor around the line of sight.",
                },
                {
                    "id": "clearance_60",
                    "label": "60% Clearance Boundary",
                    "color_hex": "#D97706",
                    "description": "Minimum obstacle-free zone (0.6 r_1) for near free-space propagation.",
                },
            ],
            "readout_metrics": [
                {"key": "fd_hz", "label": "Doppler Shift f_d", "unit": "Hz", "formula_note": "2 v_r f_0 / c"},
                {"key": "r1_m", "label": "1st Fresnel r_1", "unit": "m", "formula_note": "0.5 sqrt(λ_0 D)"},
                {"key": "fspl_db", "label": "Free-Space Loss", "unit": "dB", "formula_note": "32.45 + 20 log10(f_MHz D_km)"},
                {"key": "tau_us", "label": "Echo Delay τ", "unit": "μs", "formula_note": "2 D / c"},
            ],
            "keyframe_timestamps": {
                "frame_start": {
                    "filename": "frame_start.png",
                    "t_norm": 0.0,
                    "caption": "Wavefront launch: outbound Tx arcs fill the 1st Fresnel ellipsoid toward the moving target.",
                    "annotation": "t = 0 | Outbound Wavefronts & 1st Fresnel Ellipsoid",
                },
                "frame_mid": {
                    "filename": "frame_mid.png",
                    "t_norm": 0.25,
                    "caption": "Mid-cycle: reflected wavefronts compress/stretch with radial velocity v_r while the Doppler peak offsets from f_0.",
                    "annotation": "t = T/4 | Doppler Wavefront Compression & Spectrum",
                },
                "frame_peak": {
                    "filename": "frame_peak.png",
                    "t_norm": 0.5,
                    "caption": "Half-cycle: full 60% Fresnel clearance and round-trip radar delay readouts stabilize.",
                    "annotation": "t = T/2 | Fresnel Clearance & Live Radar Telemetry",
                },
            },
            "beats": [
                {
                    "t_start": 0.0,
                    "t_end": 0.34,
                    "narration": "Outbound wavefronts propagate within the 1st Fresnel zone ellipsoid whose radius peaks at 0.5 sqrt(λ D).",
                    "highlight": "1st Fresnel zone and 60% clearance corridor",
                },
                {
                    "t_start": 0.34,
                    "t_end": 0.67,
                    "narration": "Sweep Radial Target Velocity v_r positive or negative to watch reflected wavefronts compress (+f_d) or stretch (-f_d).",
                    "highlight": "Doppler wavefront compression and spectrum shift",
                },
                {
                    "t_start": 0.67,
                    "t_end": 1.0,
                    "narration": "Increasing frequency f_0 narrows the Fresnel ellipsoid while raising both Doppler sensitivity and FSPL.",
                    "highlight": "Frequency scaling of Fresnel radius, f_d, and FSPL",
                },
            ],
        },
        "cue_cards": [
            {
                "id": "Q1",
                "question": "Write the two-way monostatic radar Doppler frequency shift equation and explain the factor of 2.",
                "answer": "f_d = 2 v_r f_0 / c = 2 v_r / λ_0. The factor of 2 arises because target motion shifts both the wave arriving at the target and the wave reflected back to the radar.",
                "tags": ["doppler", "radar"],
                "difficulty": "core",
            },
            {
                "id": "Q2",
                "question": "What is the midpoint radius r_1 of the 1st Fresnel zone for a 5.8 GHz link over D = 4 km?",
                "answer": "λ_0 = 0.0517 m, so r_1 = 0.5 * sqrt(0.0517 * 4000) = 7.19 m (60% clearance = 4.31 m).",
                "tags": ["fresnel_zone", "propagation"],
                "difficulty": "core",
            },
            {
                "id": "Q3",
                "question": "Why do microwave link engineers require at least 60% clearance of the 1st Fresnel zone?",
                "answer": "Keeping obstacles outside 0.6 r_1 limits diffraction loss to roughly 0 dB (free-space behavior); grazing the LOS axis (0% clearance) adds ~6 dB diffraction loss.",
                "tags": ["fresnel_zone", "diffraction"],
                "difficulty": "applied",
            },
            {
                "id": "Q4",
                "question": "By how many dB does received monostatic radar echo power drop when target range R doubles?",
                "answer": "12.04 dB (a factor of 16), because radar power follows an inverse fourth-power 1/R^4 law.",
                "tags": ["radar_equation", "path_loss"],
                "difficulty": "core",
            },
            {
                "id": "Q5",
                "question": "Why does a coherent Doppler radar use an I/Q quadrature receiver instead of a single real mixer?",
                "answer": "A single real mixer folds +f_d and -f_d onto the same baseband frequency, whereas an I/Q receiver preserves phase sign to distinguish approaching from receding targets.",
                "tags": ["doppler", "iq_receiver", "lab_debug"],
                "difficulty": "lab_debug",
            },
        ],
        "units_glossary": [
            {"symbol": "Hz", "name": "Hertz", "convention": "Doppler frequency shift f_d (or kHz for fast/high-frequency targets)."},
            {"symbol": "m/s", "name": "Meters per Second", "convention": "Target radial velocity v_r (+ approaching, - receding)."},
            {"symbol": "m", "name": "Meter", "convention": "1st Fresnel zone radius r_1 and 60% clearance height."},
            {"symbol": "dB", "name": "Decibel", "convention": "Free-Space Path Loss (FSPL) and diffraction loss."},
            {"symbol": "μs", "name": "Microsecond", "convention": "Two-way radar echo delay τ = 2D/c (~6.67 μs per km)."},
        ],
    }


PRESET_BUILDERS = {
    "standing_wave_tline": _build_standing_wave_tline,
    "waveguide_te10": _build_waveguide_te10,
    "smith_stub_matching": _build_smith_stub_matching,
    "phased_array_steering": _build_phased_array_steering,
    "mimo_dgs_isolation": _build_mimo_dgs_isolation,
    "gpr_monocycle_pulse": _build_gpr_monocycle_pulse,
    "dipole_patch_radiation": _build_dipole_patch_radiation,
    "circular_polarization": _build_circular_polarization,
    "ofdm_subcarriers": _build_ofdm_subcarriers,
    "radar_doppler_fresnel": _build_radar_doppler_fresnel,
    "generic_rf_wave": _build_generic_rf_wave,
}


def build_concept_for_topic(topic: str, topic_slug: str) -> dict[str, Any]:
    """Select the matching canonical preset or generic RF synthesizer and build the concept dict."""
    cleaned_title = re.sub(r"\s+", " ", topic.strip())
    if len(cleaned_title) < 5:
        cleaned_title = f"RF Concept: {cleaned_title}"
    engine_type = classify_topic(cleaned_title)
    builder = PRESET_BUILDERS[engine_type]
    return builder(cleaned_title, topic_slug)
