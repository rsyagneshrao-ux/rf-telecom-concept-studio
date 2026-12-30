"""RF & Microwave Deep Research & Trade-Off Analyzer Skill (`deep_research`).

Produces publication-grade Markdown architectural trade-off reports tailored to the
user's target frequency and RF/microwave subsystem, including:
1. Quantitative substrate & topology trade-off matrix (Rogers RT/duroid 5880 vs RO4350B vs FR-4)
2. Fabrication tolerance & sensitivity analysis (±0.05 mm etching, ±2% Δε_r, SMA parasitics, thermal drift)
3. Practical VNA & Ansys HFSS lab debugging checklist (SOLT/TRL cal, TDR gating, cable loss masking, mesh convergence)
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

if __package__:
    from .skill_registry import BaseRFSkill, SkillMetadata
else:
    from skill_registry import BaseRFSkill, SkillMetadata  # type: ignore

C0_M_S = 299_792_458.0
MU0 = 4.0 * math.pi * 1e-7
SIGMA_CU = 5.8e7  # S/m for annealed copper


def _extract_freq_ghz(query: str, params: Optional[Dict[str, Any]] = None) -> float:
    if params:
        for key in ("freq_ghz", "frequency_ghz", "f0_ghz", "f0"):
            if params.get(key) is not None:
                val = float(params[key])
                if val > 0:
                    return val

    m_ghz = re.search(r"(\d+(?:\.\d+)?)\s*ghz\b", query, flags=re.IGNORECASE)
    if m_ghz:
        val = float(m_ghz.group(1))
        if val > 0.0:
            return val
    m_mhz = re.search(r"(\d+(?:\.\d+)?)\s*mhz\b", query, flags=re.IGNORECASE)
    if m_mhz:
        val = float(m_mhz.group(1))
        if val > 0.0:
            return round(val / 1000.0, 4)

    q = query.lower()
    if "n78" in q or "3.5" in q:
        return 3.5
    if "mmwave" in q or "28" in q or "n257" in q:
        return 28.0
    if "x-band" in q or "wr-90" in q or "radar" in q:
        return 10.0
    if "5.8" in q or "wi-fi" in q or "wifi" in q:
        return 5.8
    return 2.4


def _detect_topic_focus(query: str, params: Optional[Dict[str, Any]] = None) -> str:
    if params and params.get("topic"):
        return str(params["topic"])
    q = query.lower()
    if any(k in q for k in ("mimo", "isolation", "dgs", "ecc", "mutual coupling")):
        return "2-Element / Multi-Port MIMO Array"
    if any(k in q for k in ("waveguide", "wr-90", "te10", "horn")):
        return "Rectangular Waveguide / Transition"
    if any(k in q for k in ("filter", "coupled-line", "hairpin", "bandpass")):
        return "Planar Microstrip Bandpass Filter"
    if any(k in q for k in ("pa", "lna", "amplifier", "matching", "smith")):
        return "RF Front-End & Impedance Matching Network"
    return "Microstrip Patch & Planar Radiator"


def _compute_substrate_metrics(freq_ghz: float) -> List[Dict[str, Any]]:
    """Compute quantitative RF loss, wavelength, bandwidth, and tolerance metrics at f0."""
    f0_hz = freq_ghz * 1e9
    lambda0_mm = (C0_M_S / f0_hz) * 1000.0
    h_mm = 0.508 if freq_ghz >= 18.0 else (0.762 if freq_ghz >= 6.0 else 1.575)

    specs = [
        {
            "name": "Rogers RT/duroid 5880",
            "er": 2.20,
            "tan_d": 0.0009,
            "tcdk_ppm": -125,
            "cost_tier": "High ($$$$)",
            "power_handling": "High (low dielectric heating)",
            "mech_note": "Soft PTFE; requires careful drilling/handling",
        },
        {
            "name": "Rogers RO4350B",
            "er": 3.66,
            "tan_d": 0.0037,
            "tcdk_ppm": 50,
            "cost_tier": "Medium ($$)",
            "power_handling": "High (0.69 W/m·K thermal cond.)",
            "mech_note": "FR-4-compatible hydrocarbon/ceramic process",
        },
        {
            "name": "FR-4 Epoxy (Standard)",
            "er": 4.40,
            "tan_d": 0.0200,
            "tcdk_ppm": 300,
            "cost_tier": "Low ($)",
            "power_handling": "Low–Moderate (high tan δ loss)",
            "mech_note": "Glass-weave skew & batch-to-batch ε_r drift",
        },
    ]

    rows: List[Dict[str, Any]] = []
    for s in specs:
        er = s["er"]
        tan_d = s["tan_d"]
        # Patch width & effective permittivity estimate
        w_mm = (C0_M_S / (2.0 * f0_hz)) * math.sqrt(2.0 / (er + 1.0)) * 1000.0
        eps_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) * ((1.0 + 12.0 * (h_mm / w_mm)) ** -0.5)
        lambda_g_mm = lambda0_mm / math.sqrt(eps_eff)
        patch_l_mm = max(1.0, 0.49 * lambda_g_mm)

        # Dielectric attenuation alpha_d (dB/cm)
        alpha_d_db_per_m = (
            (27.3 / (lambda0_mm / 1000.0))
            * (er * (eps_eff - 1.0) * tan_d)
            / (math.sqrt(eps_eff) * (er - 1.0))
        )
        alpha_d_db_per_cm = alpha_d_db_per_m / 100.0

        # Estimated fractional bandwidth (VSWR <= 2) & radiation efficiency
        bw_pct = max(1.2, min(14.0, 3.77 * ((er - 1.0) / (er ** 2)) * (w_mm / patch_l_mm) * (h_mm / lambda0_mm) * 100.0 * 3.5))
        # Efficiency drops with dielectric loss tangent and frequency
        q_rad = max(8.0, 1.0 / (bw_pct / 100.0))
        q_d = 1.0 / tan_d
        eta_rad_pct = 100.0 * (1.0 / q_rad) / ((1.0 / q_rad) + (1.0 / q_d) + 0.008 * math.sqrt(freq_ghz))
        eta_rad_pct = max(32.0, min(96.0, eta_rad_pct))

        # Estimated realized patch gain (dBi)
        directivity_dbi = 7.4 if er < 2.6 else (6.7 if er < 4.0 else 6.1)
        realized_gain_dbi = directivity_dbi + 10.0 * math.log10(eta_rad_pct / 100.0)

        # Fabrication sensitivity at f0
        # 1) ±0.05 mm etching undercut/over-etch shift: df/f = -dL/L
        df_etch_mhz = abs(freq_ghz * 1000.0 * (0.05 / patch_l_mm))
        # 2) ±2% substrate er shift: df/f ≈ -0.5 * (d_er / er)
        df_er_mhz = abs(freq_ghz * 1000.0 * 0.5 * 0.02)
        # 3) Thermal drift over ΔT = 60 °C: df/f ≈ -0.5 * TCDk * ΔT
        df_temp_mhz = abs(freq_ghz * 1000.0 * 0.5 * abs(s["tcdk_ppm"]) * 1e-6 * 60.0)

        rows.append(
            {
                **s,
                "h_mm": h_mm,
                "eps_eff": round(eps_eff, 3),
                "lambda_g_mm": round(lambda_g_mm, 2),
                "patch_l_mm": round(patch_l_mm, 2),
                "alpha_d_db_per_cm": round(alpha_d_db_per_cm, 4),
                "bw_pct": round(bw_pct, 2),
                "eta_rad_pct": round(eta_rad_pct, 1),
                "gain_dbi": round(realized_gain_dbi, 2),
                "df_etch_mhz": round(df_etch_mhz, 2),
                "df_er_mhz": round(df_er_mhz, 2),
                "df_temp_mhz": round(df_temp_mhz, 2),
            }
        )
    return rows


class DeepResearchSkill(BaseRFSkill):
    """Multi-step RF & microwave trade-off, sensitivity, and lab debugging analyzer."""

    metadata = SkillMetadata(
        id="deep_research",
        name="Deep EMFT & Datasheet Analyzer",
        category="Research & Design Trade-Offs",
        tier_required="rf_pro",
        description=(
            "Produces publication-grade RF architecture trade-off matrices (Rogers 5880 vs "
            "RO4350B vs FR-4), quantitative fabrication tolerance & sensitivity modeling, "
            "and practical VNA + Ansys HFSS lab debugging checklists."
        ),
        downloadable_ext=".md",
    )

    _KEYWORDS: Tuple[Tuple[str, float], ...] = (
        ("trade-off", 5.0),
        ("tradeoff", 5.0),
        ("compare", 4.5),
        ("comparison", 4.5),
        ("deep research", 5.5),
        ("research", 4.0),
        ("substrate", 3.5),
        ("rogers", 3.0),
        ("fr-4", 3.0),
        ("fr4", 3.0),
        ("ro4350", 3.0),
        ("5880", 3.0),
        ("tolerance", 4.0),
        ("sensitivity", 4.0),
        ("etching", 3.5),
        ("vna", 3.5),
        ("solt", 3.5),
        ("tdr", 3.5),
        ("debug", 3.0),
        ("why", 2.0),
        ("explain", 2.0),
        ("architecture", 3.0),
        ("efficiency", 2.5),
        ("bandwidth", 2.0),
    )

    def match_score(self, query: str) -> float:
        q = query.lower()
        score = 0.0
        for kw, weight in self._KEYWORDS:
            if kw in q:
                score += weight
        return score

    def run(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        freq_ghz = _extract_freq_ghz(query, params=params)
        topic_focus = _detect_topic_focus(query, params=params)
        sub_rows = _compute_substrate_metrics(freq_ghz)

        f0_hz = freq_ghz * 1e9
        skin_depth_um = math.sqrt(1.0 / (math.pi * f0_hz * MU0 * SIGMA_CU)) * 1e6
        sma_lp_nh = 0.45  # typical edge-launch SMA pin + pad series inductance
        sma_xl_ohm = 2.0 * math.pi * f0_hz * (sma_lp_nh * 1e-9)

        freq_tag = f"{freq_ghz:.2f}".rstrip("0").rstrip(".").replace(".", "p")
        artifact_filename = f"rf_deep_research_{freq_tag}ghz.md"
        title = f"RF & Microwave Deep Research Report — {topic_focus} at {freq_ghz} GHz"

        # Recommendation logic by frequency
        if freq_ghz >= 10.0:
            recommended = "Rogers RT/duroid 5880 (or RO4350B for cost-sensitive multi-layer builds)"
        elif freq_ghz >= 3.0:
            recommended = "Rogers RO4350B (optimal balance of low loss, FR-4 process compatibility, and +50 ppm/°C thermal stability)"
        else:
            recommended = "Rogers RO4350B for production performance, or FR-4 only when ≥2–3 dB efficiency penalty and ±5% ε_r lot spread are acceptable"

        thinking_summary = (
            f"Analyzed '{topic_focus}' at f0={freq_ghz} GHz (copper skin depth {skin_depth_um:.2f} µm, "
            f"SMA launch parasitic reactance +{sma_xl_ohm:.1f} Ω for 0.45 nH). Built quantitative substrate "
            f"trade-off matrix (RT/duroid 5880 vs RO4350B vs FR-4), ±0.05 mm etching / ±2% ε_r / ΔT=60°C "
            f"detuning budget, and VNA + HFSS verification checklist."
        )

        # Build Markdown tables
        sub_table_lines = [
            "| Substrate | $\\varepsilon_r$ / $\\tan\\delta$ | Guided $\\lambda_g$ (mm) | Est. Patch $L$ (mm) | $\\alpha_d$ (dB/cm) | Est. BW (%) | Rad. Eff. $\\eta$ (%) | Est. Gain (dBi) | Cost & Power Handling |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for r in sub_rows:
            sub_table_lines.append(
                f"| **{r['name']}** | `{r['er']}` / `{r['tan_d']}` | `{r['lambda_g_mm']}` | `{r['patch_l_mm']}` | "
                f"`{r['alpha_d_db_per_cm']}` | `{r['bw_pct']}%` | `{r['eta_rad_pct']}%` | `{r['gain_dbi']}` | "
                f"{r['cost_tier']} — {r['power_handling']} |"
            )

        tol_table_lines = [
            "| Substrate | $\\pm 0.05\\text{ mm}$ Etch Shift $\\Delta f_0$ | $\\pm 2\\%$ $\\Delta\\varepsilon_r$ Detuning | $\\Delta T = 60^\\circ\\text{C}$ Thermal Drift | Combined RSS Detuning |",
            "|---|---|---|---|---|",
        ]
        for r in sub_rows:
            rss = math.sqrt(r["df_etch_mhz"] ** 2 + r["df_er_mhz"] ** 2 + r["df_temp_mhz"] ** 2)
            tol_table_lines.append(
                f"| **{r['name']}** | `±{r['df_etch_mhz']} MHz` | `±{r['df_er_mhz']} MHz` | `±{r['df_temp_mhz']} MHz` (TCDk `{r['tcdk_ppm']} ppm/°C`) | `±{rss:.2f} MHz` |"
            )

        checklist = [
            "Step 1 — VNA Calibration & Reference Plane: Perform full 2-port SOLT (or TRL for microstrip fixtures) at the exact coaxial reference plane using an 8 in-lb SMA torque wrench.",
            "Step 2 — Port De-Embedding & TDR Gating: Apply VNA Port Extension / TDR gating to separate the SMA launch discontinuity from the intrinsic antenna/filter response, and audit cable loss (1.5 dB uncalibrated loss fakes 3.0 dB better |S11|).",
            "Step 3 — Adaptive Mesh & Surface Roughness: In Ansys HFSS, enforce DrivenModal `MaxDeltaS <= 0.01` (>= 2 converged passes), >= lambda/4 airbox, and enable Huray/Groisse roughness (`Rq ≈ 0.4–1.5 µm`) since copper skin depth is "
            f"`δ_s = {skin_depth_um:.2f} µm` at `{freq_ghz} GHz`.",
            "Step 4 — Passivity, Causality & Smith Phase Check: Verify `|S11| <= 0 dB` across the band and compare complex Smith chart locus (not just scalar |S11| dB) to distinguish SMA pin series inductance from resonant length detuning.",
            "Step 5 — Error Recovery (if `|S11| > 0 dB`, non-convergence, or f0 shift): Re-torque connectors / tighten `MaxDeltaS` to `0.005` if `|S11| > 0 dB`, and compensate ±0.05 mm etch or ±2% `ε_r` drift via inset/stub tuning.",
        ]

        checklist_md = "\n".join(f"- [ ] {item}" for item in checklist)

        markdown = f"""## {title}

> **Query Analyzed:** {query.strip()}
> **Primary Recommendation at {freq_ghz} GHz:** {recommended}

---

### 1. Substrate & Architectural Trade-Off Matrix ({freq_ghz} GHz, $h = {sub_rows[0]['h_mm']}\\text{{ mm}}$)

{chr(10).join(sub_table_lines)}

#### Competing Topology Trade-Offs
| Architecture / Topology | Typical Gain | Fractional BW | Complexity & Footprint | Best Use Case |
|---|---|---|---|---|
| **Inset-Fed Single Microstrip Patch** | `6–8 dBi` | `2–5%` | Low, single-layer PCB | Compact narrowband IoT, GPS, ISM |
| **Aperture-Coupled / Stacked Patch** | `7–9 dBi` | `12–25%` | Medium, multi-layer stackup | Wideband 5G n78/n79, radar sub-arrays |
| **2-Element MIMO + DGS Dumbbell Slot** | `6–7.5 dBi/port` | `3–7%` | Medium, etched ground slot | 5G MIMO requiring $|S_{{21}}| < -20\\text{{ dB}}$, $\\text{{ECC}} < 0.05$ |
| **TE10 Rectangular Waveguide / Horn** | `10–20 dBi` | `35–45%` | High, machined metal | High-power X-band/mmWave with minimal loss |

---

### 2. Fabrication Tolerance & Sensitivity Analysis ({freq_ghz} GHz)

{chr(10).join(tol_table_lines)}

#### Key Physical Detuning Mechanisms
1. **Copper Etching Tolerance ($\\pm 0.05\\text{{ mm}}$)**: Undercut shortens physical resonant length $L$, shifting $f_0$ upward by $\\Delta f / f_0 \\approx -\\Delta L / L$. At higher frequencies where $L$ shrinks, $\\pm 0.05\\text{{ mm}}$ rapidly dominates the error budget.
2. **Substrate Permittivity Spread ($\\pm 2\\%$ $\\Delta\\varepsilon_r$)**: Shifts resonance by $\\Delta f / f_0 \\approx -\\frac{{1}}{{2}} (\\Delta\\varepsilon_{{\\text{{eff}}}} / \\varepsilon_{{\\text{{eff}}}})$. Standard FR-4 exhibits up to $\\pm 5\\%$ lot-to-lot variation plus glass-weave skew.
3. **SMA Edge-Launch Parasitics**: A typical edge-launch SMA center pin + solder fillet introduces $L_p \\approx {sma_lp_nh}\\text{{ nH}}$, producing series inductive reactance $X_L = 2\\pi f_0 L_p \\approx +{sma_xl_ohm:.1f}\\ \\Omega$ at {freq_ghz} GHz. Mitigate with ground-coplanar (GCPW) antipad cutouts and tapered launch pads.
4. **Conductor Skin Depth & Roughness**: At {freq_ghz} GHz, annealed copper skin depth is $\\delta_s = {skin_depth_um:.2f}\\ \\mu\\text{{m}}$. When $\\delta_s$ approaches copper foil RMS roughness ($R_q \\approx 0.5\\text{{--}}1.5\\ \\mu\\text{{m}}$), effective conductor loss increases by 30–60% (enable Huray/Groisse roughness in HFSS).

---

### 3. Practical VNA & Ansys HFSS Lab Debugging Checklist

{checklist_md}
"""

        parameters: Dict[str, Any] = {
            "f0_ghz": freq_ghz,
            "topic_focus": topic_focus,
            "skin_depth_um": round(skin_depth_um, 3),
            "sma_parasitic_xl_ohm": round(sma_xl_ohm, 2),
            "substrates_compared": [r["name"] for r in sub_rows],
            "substrate_metrics": sub_rows,
        }

        return {
            "skill_id": self.metadata.id,
            "skill_name": self.metadata.name,
            "title": title,
            "thinking_summary": thinking_summary,
            "markdown": markdown,
            "artifact_filename": artifact_filename,
            "artifact_content": markdown,
            "artifact_media_type": "text/markdown",
            "parameters": parameters,
            "checklist": checklist,
        }
