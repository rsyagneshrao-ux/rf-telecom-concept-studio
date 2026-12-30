"""Ansys HFSS & PyAEDT 3D EM Automation Skill (`hfss_pyaedt`).

Synthesizes physically accurate initial dimensions for:
1. Microstrip Patch Antenna (`patch`) — Hammerstad/Balanis synthesis, inset feed, lambda/4 airbox
2. 2-Element MIMO Patch Antenna with DGS Dumbbell Slot (`mimo`) — n78 / sub-6 / mmWave decoupling
3. Rectangular Waveguide (`waveguide`) — WR-90 / standard WR bands / scaled TE10 unimodal synthesis

Generates a complete, cleanly commented, runnable PyAEDT (`ansys.aedt.core.Hfss`) Python script
with project variables, 3D geometry, boundaries, ports, DrivenModal setup (`MaxDeltaS=0.01`),
Optimetrics parametric sweep, and a Particle Swarm Optimization (PSO) hook.
Every generated script is validated with `ast.parse()` before being returned.
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

if __package__:
    from .skill_registry import BaseRFSkill, SkillMetadata
else:
    from skill_registry import BaseRFSkill, SkillMetadata  # type: ignore

C0_M_S = 299_792_458.0


@dataclass(frozen=True)
class SubstrateSpec:
    name: str
    aedt_material: str
    er: float
    tan_d: float
    default_h_mm: float
    copper_t_mm: float = 0.035


SUBSTRATE_LIBRARY: Dict[str, SubstrateSpec] = {
    "rogers_5880": SubstrateSpec(
        name="Rogers RT/duroid 5880",
        aedt_material="Rogers RT/duroid 5880 (tm)",
        er=2.2,
        tan_d=0.0009,
        default_h_mm=1.575,
    ),
    "ro4350b": SubstrateSpec(
        name="Rogers RO4350B",
        aedt_material="Rogers RO4350 (tm)",
        er=3.66,
        tan_d=0.0037,
        default_h_mm=0.762,
    ),
    "ro4003c": SubstrateSpec(
        name="Rogers RO4003C",
        aedt_material="Rogers RO4003 (tm)",
        er=3.55,
        tan_d=0.0027,
        default_h_mm=0.813,
    ),
    "fr4": SubstrateSpec(
        name="FR-4 Epoxy",
        aedt_material="FR4_epoxy",
        er=4.4,
        tan_d=0.020,
        default_h_mm=1.6,
    ),
}

# Standard rectangular waveguide dimensions (a_mm, b_mm, f_min_ghz, f_max_ghz, f_center_ghz)
STANDARD_WAVEGUIDES: Dict[str, Tuple[float, float, float, float, float]] = {
    "WR-112": (28.499, 12.624, 7.05, 10.0, 8.5),
    "WR-90": (22.860, 10.160, 8.2, 12.4, 10.0),
    "WR-75": (19.050, 9.525, 10.0, 15.0, 12.5),
    "WR-62": (15.799, 7.899, 12.4, 18.0, 15.0),
    "WR-42": (10.668, 4.318, 18.0, 26.5, 22.0),
    "WR-28": (7.112, 3.556, 26.5, 40.0, 33.0),
}


def _detect_geometry(query: str, params: Optional[Dict[str, Any]] = None) -> str:
    if params:
        raw = str(
            params.get("geometry_type")
            or params.get("geometry")
            or params.get("topology")
            or ""
        ).lower().strip()
        if raw in ("patch", "mimo", "waveguide"):
            return raw

    q = query.lower()
    if any(k in q for k in ("waveguide", "wr-90", "wr90", "wr-75", "wr-62", "wr-42", "wr-28", "wr-112", "te10", "te_10")):
        return "waveguide"
    if any(k in q for k in ("mimo", "dgs", "defected ground", "dumbbell", "2-element", "2x1", "dual-port", "isolation", "decoupl", "n78", "array")):
        return "mimo"
    return "patch"


def _detect_standard_wr(query: str) -> Optional[str]:
    m = re.search(r"\bwr[-\s]?(\d{2,3})\b", query, flags=re.IGNORECASE)
    if m:
        key = f"WR-{m.group(1)}"
        if key in STANDARD_WAVEGUIDES:
            return key
    return None


def _detect_frequency_ghz(query: str, geometry: str, params: Optional[Dict[str, Any]] = None) -> float:
    if params:
        for key in ("freq_ghz", "frequency_ghz", "f0_ghz", "f0"):
            if params.get(key) is not None:
                val = float(params[key])
                if val > 0:
                    return val

    # Explicit GHz mention
    m_ghz = re.search(r"(\d+(?:\.\d+)?)\s*ghz\b", query, flags=re.IGNORECASE)
    if m_ghz:
        val = float(m_ghz.group(1))
        if val > 0.0:
            return val

    # Explicit MHz mention
    m_mhz = re.search(r"(\d+(?:\.\d+)?)\s*mhz\b", query, flags=re.IGNORECASE)
    if m_mhz:
        val = float(m_mhz.group(1))
        if val > 0.0:
            return round(val / 1000.0, 4)

    q = query.lower()
    wr = _detect_standard_wr(query)
    if wr:
        return STANDARD_WAVEGUIDES[wr][4]
    if "n78" in q:
        return 3.5
    if "n79" in q:
        return 4.9
    if "n257" in q or "n258" in q or "mmwave" in q:
        return 28.0
    if "x-band" in q or "x band" in q:
        return 10.0
    if "wi-fi 6e" in q or "6 ghz" in q:
        return 6.0
    if "5.8" in q or "ism 5" in q:
        return 5.8
    if geometry == "waveguide":
        return 10.0
    if geometry == "mimo":
        return 3.5
    return 2.4


def _detect_substrate(query: str, freq_ghz: float, params: Optional[Dict[str, Any]] = None) -> Tuple[SubstrateSpec, float]:
    q = query.lower()
    sub_hint = str((params or {}).get("substrate") or "").lower()
    combined = f"{q} {sub_hint}"

    if any(k in combined for k in ("5880", "duroid")):
        spec = SUBSTRATE_LIBRARY["rogers_5880"]
    elif any(k in combined for k in ("4350", "ro4350")):
        spec = SUBSTRATE_LIBRARY["ro4350b"]
    elif any(k in combined for k in ("4003", "ro4003")):
        spec = SUBSTRATE_LIBRARY["ro4003c"]
    elif any(k in combined for k in ("fr-4", "fr4")):
        spec = SUBSTRATE_LIBRARY["fr4"]
    else:
        # Sensible engineering default by frequency band
        if freq_ghz >= 10.0:
            spec = SUBSTRATE_LIBRARY["rogers_5880"]
        elif freq_ghz >= 3.0:
            spec = SUBSTRATE_LIBRARY["ro4350b"]
        else:
            spec = SUBSTRATE_LIBRARY["rogers_5880"]

    er = spec.er
    tan_d = spec.tan_d
    h_mm = spec.default_h_mm
    if freq_ghz >= 20.0 and h_mm > 0.6:
        h_mm = 0.508 if spec.er < 3.0 else 0.254

    # Parse explicit er from prompt
    m_er = re.search(r"(?:er|eps_r|εr|epsilon_r)\s*[=:]?\s*(\d+(?:\.\d+)?)", query, flags=re.IGNORECASE)
    if m_er:
        er = float(m_er.group(1))

    # Parse explicit height in mm or mil from prompt
    m_h_mm = re.search(r"(?:h|height|thickness|sub_h)\s*[=:]?\s*(\d+(?:\.\d+)?)\s*mm\b", query, flags=re.IGNORECASE)
    m_h_mil = re.search(r"(?:h|height|thickness|sub_h)\s*[=:]?\s*(\d+(?:\.\d+)?)\s*mil\b", query, flags=re.IGNORECASE)
    if m_h_mm:
        h_mm = float(m_h_mm.group(1))
    elif m_h_mil:
        h_mm = round(float(m_h_mil.group(1)) * 0.0254, 4)

    # Explicit params overrides
    if params:
        if params.get("er") is not None:
            er = float(params["er"])
        elif params.get("eps_r") is not None:
            er = float(params["eps_r"])
        if params.get("tan_d") is not None:
            tan_d = float(params["tan_d"])
        for hkey in ("sub_h_mm", "height_mm", "h_mm"):
            if params.get(hkey) is not None:
                h_mm = float(params[hkey])
                break

    er = max(1.05, er)
    h_mm = max(0.05, h_mm)
    resolved = SubstrateSpec(
        name=spec.name,
        aedt_material=spec.aedt_material,
        er=round(er, 4),
        tan_d=round(tan_d, 5),
        default_h_mm=round(h_mm, 4),
        copper_t_mm=spec.copper_t_mm,
    )
    return resolved, round(h_mm, 4)


def _synthesize_microstrip_50ohm_width_mm(er: float, h_mm: float, z0: float = 50.0) -> float:
    """Hammerstad-Jensen closed-form synthesis for 50-ohm microstrip line width."""
    a_val = (z0 / 60.0) * math.sqrt((er + 1.0) / 2.0) + ((er - 1.0) / (er + 1.0)) * (0.23 + 0.11 / er)
    w_over_h = (8.0 * math.exp(a_val)) / (math.exp(2.0 * a_val) - 2.0)
    if w_over_h > 2.0:
        b_val = (377.0 * math.pi) / (2.0 * z0 * math.sqrt(er))
        w_over_h = (2.0 / math.pi) * (
            b_val
            - 1.0
            - math.log(2.0 * b_val - 1.0)
            + ((er - 1.0) / (2.0 * er)) * (math.log(b_val - 1.0) + 0.39 - 0.61 / er)
        )
    return max(0.15, w_over_h * h_mm)


def _synthesize_patch_dimensions(freq_ghz: float, er: float, h_mm: float, z0: float = 50.0) -> Dict[str, Any]:
    """Compute Hammerstad/Balanis microstrip patch antenna dimensions in mm."""
    f0_hz = freq_ghz * 1e9
    lambda0_mm = (C0_M_S / f0_hz) * 1000.0

    # Patch width W
    w_mm = (C0_M_S / (2.0 * f0_hz)) * math.sqrt(2.0 / (er + 1.0)) * 1000.0

    # Effective dielectric constant
    eps_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) * ((1.0 + 12.0 * (h_mm / w_mm)) ** -0.5)

    # Fringing length extension Delta L
    w_over_h = w_mm / h_mm
    delta_l_mm = (
        0.412
        * h_mm
        * ((eps_eff + 0.3) * (w_over_h + 0.264))
        / ((eps_eff - 0.258) * (w_over_h + 0.8))
    )

    # Effective and physical resonant length L
    l_eff_mm = (C0_M_S / (2.0 * f0_hz * math.sqrt(eps_eff))) * 1000.0
    l_mm = max(1.0, l_eff_mm - 2.0 * delta_l_mm)

    # Edge input resistance R_in(0) and inset feed depth y0 for 50-ohm match
    # Using Balanis single-slot conductance G1 approximation:
    # G1 = (W / (120 * lambda0)) * [1 - (1/24)*(k0*h)^2] for small h/lambda0
    k0_h = (2.0 * math.pi * h_mm) / lambda0_mm
    g1 = (w_mm / (120.0 * lambda0_mm)) * max(0.25, 1.0 - (k0_h ** 2) / 24.0)
    r_in_edge = max(z0 * 1.35, min(420.0, 1.0 / (2.0 * g1)))
    cos_arg = max(0.0, min(1.0, math.sqrt(z0 / r_in_edge)))
    inset_y_mm = (l_mm / math.pi) * math.acos(cos_arg)
    inset_y_mm = max(0.12 * l_mm, min(0.42 * l_mm, inset_y_mm))

    feed_w_mm = _synthesize_microstrip_50ohm_width_mm(er, h_mm, z0=z0)
    inset_gap_mm = max(0.25, round(0.45 * feed_w_mm, 3))
    feed_l_mm = max(2.0, round(0.22 * (lambda0_mm / math.sqrt(eps_eff)), 3))

    # Ground plane / substrate size (at least 6h margin around patch)
    sub_w_mm = max(w_mm + 12.0 * h_mm, 1.65 * w_mm)
    sub_l_mm = max(l_mm + feed_l_mm + 8.0 * h_mm, 1.75 * l_mm)

    # Airbox padding >= lambda_max / 4 at the lowest sweep frequency (0.8 * f0)
    sweep_start_ghz = round(max(0.1, freq_ghz * 0.8), 3)
    sweep_stop_ghz = round(freq_ghz * 1.2, 3)
    lambda_max_mm = (C0_M_S / (sweep_start_ghz * 1e9)) * 1000.0
    air_pad_mm = max(10.0, (lambda_max_mm / 4.0) * 1.05)

    return {
        "f0_ghz": round(freq_ghz, 4),
        "lambda0_mm": round(lambda0_mm, 3),
        "eps_eff": round(eps_eff, 4),
        "patch_w_mm": round(w_mm, 3),
        "patch_l_mm": round(l_mm, 3),
        "delta_l_mm": round(delta_l_mm, 3),
        "r_in_edge_ohm": round(r_in_edge, 1),
        "inset_y_mm": round(inset_y_mm, 3),
        "inset_gap_mm": round(inset_gap_mm, 3),
        "feed_w_mm": round(feed_w_mm, 3),
        "feed_l_mm": round(feed_l_mm, 3),
        "sub_w_mm": round(sub_w_mm, 3),
        "sub_l_mm": round(sub_l_mm, 3),
        "sub_h_mm": round(h_mm, 4),
        "air_pad_mm": round(air_pad_mm, 3),
        "sweep_start_ghz": sweep_start_ghz,
        "sweep_stop_ghz": sweep_stop_ghz,
    }


def _synthesize_mimo_dimensions(freq_ghz: float, er: float, h_mm: float, z0: float = 50.0) -> Dict[str, Any]:
    """Compute 2-element MIMO patch array + DGS dumbbell slot dimensions in mm."""
    base = _synthesize_patch_dimensions(freq_ghz, er, h_mm, z0=z0)
    lambda0_mm = base["lambda0_mm"]
    lambda_g_mm = lambda0_mm / math.sqrt(base["eps_eff"])

    # Element center-to-center spacing ~ 0.5 * lambda0 (ensure clear edge-to-edge gap for DGS)
    min_spacing = base["patch_w_mm"] + max(0.8, 0.18 * lambda0_mm)
    elem_spacing_mm = max(0.5 * lambda0_mm, min_spacing)
    edge_gap_mm = elem_spacing_mm - base["patch_w_mm"]

    # Defected Ground Structure (DGS) dumbbell slot centered between elements
    dgs_head_mm = max(0.6, min(edge_gap_mm * 0.55, 0.14 * lambda_g_mm))
    dgs_neck_w_mm = max(0.2, round(0.18 * dgs_head_mm, 3))
    dgs_neck_l_mm = max(0.8, min(base["patch_l_mm"] * 0.65, 0.35 * lambda_g_mm))

    sub_w_mm = elem_spacing_mm + base["patch_w_mm"] + 12.0 * h_mm
    sub_l_mm = base["sub_l_mm"]

    base.update(
        {
            "elem_spacing_mm": round(elem_spacing_mm, 3),
            "edge_gap_mm": round(edge_gap_mm, 3),
            "dgs_head_mm": round(dgs_head_mm, 3),
            "dgs_neck_w_mm": round(dgs_neck_w_mm, 3),
            "dgs_neck_l_mm": round(dgs_neck_l_mm, 3),
            "sub_w_mm": round(sub_w_mm, 3),
            "sub_l_mm": round(sub_l_mm, 3),
        }
    )
    return base


def _synthesize_waveguide_dimensions(freq_ghz: float, query: str) -> Dict[str, Any]:
    """Compute WR-90 / standard WR band or scaled TE10 rectangular waveguide dimensions."""
    wr_band = _detect_standard_wr(query)
    if wr_band is None:
        # Match WR-90 if frequency falls inside X-band (8.2 - 12.4 GHz)
        for name, (a_m, b_m, f_lo, f_hi, _fc) in STANDARD_WAVEGUIDES.items():
            if f_lo <= freq_ghz <= f_hi:
                wr_band = name
                break

    if wr_band is not None:
        a_mm, b_mm, f_lo, f_hi, _ = STANDARD_WAVEGUIDES[wr_band]
    else:
        wr_band = f"Scaled-TE10 ({freq_ghz:.2f} GHz)"
        fc10_target_hz = 0.67 * freq_ghz * 1e9
        a_mm = (C0_M_S / (2.0 * fc10_target_hz)) * 1000.0
        b_mm = a_mm / 2.0
        f_lo = round(0.80 * freq_ghz, 3)
        f_hi = round(1.25 * freq_ghz, 3)

    fc10_ghz = (C0_M_S / (2.0 * (a_mm / 1000.0))) / 1e9
    fc20_ghz = 2.0 * fc10_ghz
    fc01_ghz = (C0_M_S / (2.0 * (b_mm / 1000.0))) / 1e9

    # Ensure operating frequency is strictly above TE10 cutoff
    f_op_ghz = max(freq_ghz, round(fc10_ghz * 1.15, 3))
    lambda0_mm = (C0_M_S / (f_op_ghz * 1e9)) * 1000.0
    ratio = fc10_ghz / f_op_ghz
    lambda_g_mm = lambda0_mm / math.sqrt(max(0.05, 1.0 - ratio * ratio))
    wg_len_mm = max(20.0, 2.0 * lambda_g_mm)
    wall_t_mm = 1.27

    return {
        "wr_band": wr_band,
        "f0_ghz": round(f_op_ghz, 4),
        "wg_a_mm": round(a_mm, 3),
        "wg_b_mm": round(b_mm, 3),
        "wg_len_mm": round(wg_len_mm, 3),
        "wall_t_mm": wall_t_mm,
        "fc10_ghz": round(fc10_ghz, 4),
        "fc20_ghz": round(fc20_ghz, 4),
        "fc01_ghz": round(fc01_ghz, 4),
        "lambda0_mm": round(lambda0_mm, 3),
        "lambda_g_mm": round(lambda_g_mm, 3),
        "sweep_start_ghz": round(max(fc10_ghz * 1.05, f_lo), 3),
        "sweep_stop_ghz": round(min(fc20_ghz * 0.98, f_hi), 3),
    }


def _render_patch_script(dims: Dict[str, Any], sub: SubstrateSpec, project_name: str) -> str:
    return f'''"""Auto-generated Ansys HFSS PyAEDT Script: Microstrip Patch Antenna ({dims["f0_ghz"]} GHz).

Synthesized by RF Studio Pro (`hfss_pyaedt` skill):
- Substrate: {sub.name} (er={sub.er}, tan_d={sub.tan_d}, h={dims["sub_h_mm"]} mm)
- Hammerstad Patch: W={dims["patch_w_mm"]} mm, L={dims["patch_l_mm"]} mm, Inset={dims["inset_y_mm"]} mm
- Radiation Airbox Padding: {dims["air_pad_mm"]} mm (>= lambda0/4)
- Solver: DrivenModal, MaxDeltaS=0.01, Broadband Adaptive Mesh + Optimetrics + PSO hook
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Tuple

try:
    from ansys.aedt.core import Hfss
except ImportError:  # Fallback for legacy PyAEDT (<0.10) installations
    from pyaedt import Hfss  # type: ignore[no-redef]


def build_patch_hfss(
    project_name: str = "{project_name}",
    design_name: str = "InsetPatch_{str(dims["f0_ghz"]).replace(".", "p")}GHz",
    aedt_version: str = "2024.2",
    non_graphical: bool = False,
) -> Hfss:
    """Create parameterized microstrip patch antenna in Ansys HFSS via PyAEDT."""
    hfss = Hfss(
        project=project_name,
        design=design_name,
        solution_type="Modal",
        version=aedt_version,
        non_graphical=non_graphical,
        new_desktop=True,
    )
    hfss.modeler.model_units = "mm"

    # ------------------------------------------------------------------
    # 1. Project & Design Variables (fully parametric for Optimetrics/PSO)
    # ------------------------------------------------------------------
    hfss["f0"] = "{dims["f0_ghz"]}GHz"
    hfss["sub_h"] = "{dims["sub_h_mm"]}mm"
    hfss["sub_w"] = "{dims["sub_w_mm"]}mm"
    hfss["sub_l"] = "{dims["sub_l_mm"]}mm"
    hfss["patch_w"] = "{dims["patch_w_mm"]}mm"
    hfss["patch_l"] = "{dims["patch_l_mm"]}mm"
    hfss["inset_y"] = "{dims["inset_y_mm"]}mm"
    hfss["inset_gap"] = "{dims["inset_gap_mm"]}mm"
    hfss["feed_w"] = "{dims["feed_w_mm"]}mm"
    hfss["feed_l"] = "{dims["feed_l_mm"]}mm"
    hfss["air_pad"] = "{dims["air_pad_mm"]}mm"

    # Ensure custom substrate material exists with exact er & tan_d
    mat_name = "RFStudio_Substrate"
    if mat_name not in hfss.materials.material_keys:
        mat = hfss.materials.add_material(mat_name)
        mat.permittivity = {sub.er}
        mat.dielectric_loss_tangent = {sub.tan_d}

    # ------------------------------------------------------------------
    # 2. 3D Geometry: Ground Plane, Substrate, Inset-Fed Patch Radiator
    # ------------------------------------------------------------------
    ground = hfss.modeler.create_rectangle(
        orientation="XY",
        origin=["-sub_w/2", "-sub_l/2", "0mm"],
        sizes=["sub_w", "sub_l"],
        name="GroundPlane",
    )
    hfss.assign_perfecte_to_sheets(assignment=ground.name, name="PerfE_Ground")

    substrate = hfss.modeler.create_box(
        origin=["-sub_w/2", "-sub_l/2", "0mm"],
        sizes=["sub_w", "sub_l", "sub_h"],
        name="Substrate",
        material=mat_name,
    )

    patch = hfss.modeler.create_rectangle(
        orientation="XY",
        origin=["-patch_w/2", "-patch_l/2", "sub_h"],
        sizes=["patch_w", "patch_l"],
        name="PatchRadiator",
    )
    inset_cut = hfss.modeler.create_rectangle(
        orientation="XY",
        origin=["-(feed_w/2 + inset_gap)", "-patch_l/2", "sub_h"],
        sizes=["feed_w + 2*inset_gap", "inset_y"],
        name="InsetNotch",
    )
    hfss.modeler.subtract(blank_list=[patch.name], tool_list=[inset_cut.name], keep_originals=False)

    feed_line = hfss.modeler.create_rectangle(
        orientation="XY",
        origin=["-feed_w/2", "-sub_l/2", "sub_h"],
        sizes=["feed_w", "(sub_l/2 - patch_l/2) + inset_y"],
        name="FeedLine50Ohm",
    )
    hfss.modeler.unite([patch.name, feed_line.name])
    hfss.assign_perfecte_to_sheets(assignment=patch.name, name="PerfE_Patch")

    # ------------------------------------------------------------------
    # 3. Lumped Port with Explicit Integration Line & De-embedding
    # ------------------------------------------------------------------
    port_sheet = hfss.modeler.create_rectangle(
        orientation="XZ",
        origin=["-feed_w/2", "-sub_l/2", "0mm"],
        sizes=["feed_w", "sub_h"],
        name="Port1_Sheet",
    )
    hfss.lumped_port(
        assignment=port_sheet.name,
        impedance=50.0,
        name="Port1",
        renormalize=True,
        deembed=True,
        integration_line=hfss.AxisDir.ZPos,
    )

    # ------------------------------------------------------------------
    # 4. Radiation Boundary Airbox (>= lambda0 / 4 on all faces)
    # ------------------------------------------------------------------
    airbox = hfss.modeler.create_box(
        origin=["-(sub_w/2 + air_pad)", "-(sub_l/2 + air_pad)", "-air_pad"],
        sizes=["sub_w + 2*air_pad", "sub_l + 2*air_pad", "sub_h + 2*air_pad"],
        name="RadiationAirbox",
        material="vacuum",
    )
    hfss.assign_radiation_boundary_to_objects(assignment=airbox.name, name="RadBoundary")

    # ------------------------------------------------------------------
    # 5. DrivenModal Setup (MaxDeltaS=0.01) & Broadband Interpolating Sweep
    # ------------------------------------------------------------------
    setup = hfss.create_setup(name="Setup_DrivenModal")
    setup.props["Frequency"] = "{dims["f0_ghz"]}GHz"
    setup.props["MaximumPasses"] = 16
    setup.props["MinimumPasses"] = 3
    setup.props["MinimumConvergedPasses"] = 2
    setup.props["MaxDeltaS"] = 0.01
    setup.props["BasisOrder"] = 1
    setup.update()

    setup.create_frequency_sweep(
        unit="GHz",
        name="BroadbandSweep",
        start_frequency={dims["sweep_start_ghz"]},
        stop_frequency={dims["sweep_stop_ghz"]},
        num_of_freq_points=201,
        sweep_type="Interpolating",
    )

    # ------------------------------------------------------------------
    # 6. Optimetrics Parametric Sweep (Patch Length & Inset Depth)
    # ------------------------------------------------------------------
    param_setup = hfss.parametrics.add(
        variable="patch_l",
        start_point=round({dims["patch_l_mm"]} * 0.94, 3),
        end_point=round({dims["patch_l_mm"]} * 1.06, 3),
        step=round({dims["patch_l_mm"]} * 0.03, 3),
        variation_type="LinearStep",
        name="Opti_PatchLengthSweep",
    )
    param_setup.add_variation(
        sweep_variable="inset_y",
        start_point=round({dims["inset_y_mm"]} * 0.85, 3),
        end_point=round({dims["inset_y_mm"]} * 1.15, 3),
        step=round({dims["inset_y_mm"]} * 0.15, 3),
        variation_type="LinearStep",
    )

    hfss.save_project()
    return hfss


def evaluate_s11_cost(hfss: Hfss, target_ghz: float = {dims["f0_ghz"]}) -> float:
    """Evaluate scalar cost = |S11(f0)| in dB (more negative is better)."""
    hfss.analyze_setup("Setup_DrivenModal")
    sol = hfss.post.get_solution_data(
        expressions=["dB(S(Port1,Port1))"],
        setup_sweep_name="Setup_DrivenModal : BroadbandSweep",
    )
    if not sol:
        return 0.0
    freqs = list(sol.primary_sweep_values)
    s11_vals = list(sol.data_real())
    if not freqs or not s11_vals:
        return 0.0
    idx = min(range(len(freqs)), key=lambda i: abs(freqs[i] - target_ghz))
    return float(s11_vals[idx])


def run_pso_optimization(
    hfss: Hfss,
    bounds: Dict[str, Tuple[float, float]] | None = None,
    n_particles: int = 6,
    n_iters: int = 8,
    w_inertia: float = 0.6,
    c1: float = 1.4,
    c2: float = 1.4,
    seed: int = 42,
) -> Dict[str, float]:
    """Particle Swarm Optimization (PSO) hook driving PyAEDT variables to minimize |S11(f0)|."""
    rng = random.Random(seed)
    if bounds is None:
        bounds = {{
            "patch_l": ({round(dims["patch_l_mm"] * 0.92, 3)}, {round(dims["patch_l_mm"] * 1.08, 3)}),
            "inset_y": ({round(dims["inset_y_mm"] * 0.75, 3)}, {round(dims["inset_y_mm"] * 1.25, 3)}),
        }}

    var_names = list(bounds.keys())
    positions: List[Dict[str, float]] = [
        {{k: rng.uniform(lo, hi) for k, (lo, hi) in bounds.items()}}
        for _ in range(n_particles)
    ]
    velocities: List[Dict[str, float]] = [{{k: 0.0 for k in var_names}} for _ in range(n_particles)]
    pbest_pos = [dict(p) for p in positions]
    pbest_cost = [math.inf] * n_particles
    gbest_pos: Dict[str, float] = dict(positions[0])
    gbest_cost = math.inf

    for _it in range(n_iters):
        for i, pos in enumerate(positions):
            for var, val in pos.items():
                hfss[var] = f"{{val:.4f}}mm"
            cost = evaluate_s11_cost(hfss, target_ghz={dims["f0_ghz"]})
            if cost < pbest_cost[i]:
                pbest_cost[i] = cost
                pbest_pos[i] = dict(pos)
            if cost < gbest_cost:
                gbest_cost = cost
                gbest_pos = dict(pos)

        for i in range(n_particles):
            for var, (lo, hi) in bounds.items():
                r1, r2 = rng.random(), rng.random()
                v_new = (
                    w_inertia * velocities[i][var]
                    + c1 * r1 * (pbest_pos[i][var] - positions[i][var])
                    + c2 * r2 * (gbest_pos[var] - positions[i][var])
                )
                velocities[i][var] = v_new
                positions[i][var] = max(lo, min(hi, positions[i][var] + v_new))

    for var, val in gbest_pos.items():
        hfss[var] = f"{{val:.4f}}mm"
    gbest_pos["best_s11_db"] = gbest_cost
    return gbest_pos


if __name__ == "__main__":
    app = None
    try:
        app = build_patch_hfss(non_graphical=False)
        print("HFSS patch project created. Run `app.analyze_setup('Setup_DrivenModal')` or `run_pso_optimization(app)`.")
    finally:
        if app is not None:
            app.release_desktop(close_projects=True, close_desktop=True)
'''


def _render_mimo_script(dims: Dict[str, Any], sub: SubstrateSpec, project_name: str) -> str:
    return f'''"""Auto-generated Ansys HFSS PyAEDT Script: 2-Element MIMO Patch with DGS Dumbbell Slot ({dims["f0_ghz"]} GHz).

Synthesized by RF Studio Pro (`hfss_pyaedt` skill):
- Substrate: {sub.name} (er={sub.er}, tan_d={sub.tan_d}, h={dims["sub_h_mm"]} mm)
- Element Dimensions: W={dims["patch_w_mm"]} mm, L={dims["patch_l_mm"]} mm, Spacing={dims["elem_spacing_mm"]} mm
- Defected Ground Structure (DGS): Dumbbell slot ({dims["dgs_head_mm"]} mm heads, {dims["dgs_neck_w_mm"]}x{dims["dgs_neck_l_mm"]} mm neck)
- Solver: DrivenModal, MaxDeltaS=0.01, Optimetrics DGS sweep + PSO multi-objective (|S11| + |S21|) hook
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Tuple

try:
    from ansys.aedt.core import Hfss
except ImportError:  # Fallback for legacy PyAEDT (<0.10) installations
    from pyaedt import Hfss  # type: ignore[no-redef]


def build_mimo_dgs_hfss(
    project_name: str = "{project_name}",
    design_name: str = "MIMO_DGS_{str(dims["f0_ghz"]).replace(".", "p")}GHz",
    aedt_version: str = "2024.2",
    non_graphical: bool = False,
) -> Hfss:
    """Create 2-element MIMO patch array with Defected Ground Structure (DGS) dumbbell slot."""
    hfss = Hfss(
        project=project_name,
        design=design_name,
        solution_type="Modal",
        version=aedt_version,
        non_graphical=non_graphical,
        new_desktop=True,
    )
    hfss.modeler.model_units = "mm"

    # ------------------------------------------------------------------
    # 1. Parameterized Design Variables
    # ------------------------------------------------------------------
    hfss["f0"] = "{dims["f0_ghz"]}GHz"
    hfss["sub_h"] = "{dims["sub_h_mm"]}mm"
    hfss["sub_w"] = "{dims["sub_w_mm"]}mm"
    hfss["sub_l"] = "{dims["sub_l_mm"]}mm"
    hfss["patch_w"] = "{dims["patch_w_mm"]}mm"
    hfss["patch_l"] = "{dims["patch_l_mm"]}mm"
    hfss["inset_y"] = "{dims["inset_y_mm"]}mm"
    hfss["inset_gap"] = "{dims["inset_gap_mm"]}mm"
    hfss["feed_w"] = "{dims["feed_w_mm"]}mm"
    hfss["elem_spacing"] = "{dims["elem_spacing_mm"]}mm"
    hfss["dgs_head"] = "{dims["dgs_head_mm"]}mm"
    hfss["dgs_neck_w"] = "{dims["dgs_neck_w_mm"]}mm"
    hfss["dgs_neck_l"] = "{dims["dgs_neck_l_mm"]}mm"
    hfss["air_pad"] = "{dims["air_pad_mm"]}mm"

    mat_name = "RFStudio_MIMO_Substrate"
    if mat_name not in hfss.materials.material_keys:
        mat = hfss.materials.add_material(mat_name)
        mat.permittivity = {sub.er}
        mat.dielectric_loss_tangent = {sub.tan_d}

    # ------------------------------------------------------------------
    # 2. Ground Plane with Defected Ground Structure (DGS) Dumbbell Slot
    # ------------------------------------------------------------------
    ground = hfss.modeler.create_rectangle(
        orientation="XY",
        origin=["-sub_w/2", "-sub_l/2", "0mm"],
        sizes=["sub_w", "sub_l"],
        name="GroundPlane",
    )
    dgs_neck = hfss.modeler.create_rectangle(
        orientation="XY",
        origin=["-dgs_neck_w/2", "-dgs_neck_l/2", "0mm"],
        sizes=["dgs_neck_w", "dgs_neck_l"],
        name="DGS_Neck",
    )
    dgs_top = hfss.modeler.create_rectangle(
        orientation="XY",
        origin=["-dgs_head/2", "dgs_neck_l/2", "0mm"],
        sizes=["dgs_head", "dgs_head"],
        name="DGS_Head_Top",
    )
    dgs_bot = hfss.modeler.create_rectangle(
        orientation="XY",
        origin=["-dgs_head/2", "-(dgs_neck_l/2 + dgs_head)", "0mm"],
        sizes=["dgs_head", "dgs_head"],
        name="DGS_Head_Bot",
    )
    hfss.modeler.subtract(
        blank_list=[ground.name],
        tool_list=[dgs_neck.name, dgs_top.name, dgs_bot.name],
        keep_originals=False,
    )
    hfss.assign_perfecte_to_sheets(assignment=ground.name, name="PerfE_DGS_Ground")

    # ------------------------------------------------------------------
    # 3. Dielectric Substrate & Two Inset-Fed Patch Elements
    # ------------------------------------------------------------------
    hfss.modeler.create_box(
        origin=["-sub_w/2", "-sub_l/2", "0mm"],
        sizes=["sub_w", "sub_l", "sub_h"],
        name="Substrate",
        material=mat_name,
    )

    for idx, x_center in enumerate(["-elem_spacing/2", "elem_spacing/2"], start=1):
        p_name = f"PatchElem{{idx}}"
        patch = hfss.modeler.create_rectangle(
            orientation="XY",
            origin=[f"({{x_center}}) - patch_w/2", "-patch_l/2", "sub_h"],
            sizes=["patch_w", "patch_l"],
            name=p_name,
        )
        notch = hfss.modeler.create_rectangle(
            orientation="XY",
            origin=[f"({{x_center}}) - (feed_w/2 + inset_gap)", "-patch_l/2", "sub_h"],
            sizes=["feed_w + 2*inset_gap", "inset_y"],
            name=f"InsetNotch{{idx}}",
        )
        hfss.modeler.subtract(blank_list=[patch.name], tool_list=[notch.name], keep_originals=False)

        feed = hfss.modeler.create_rectangle(
            orientation="XY",
            origin=[f"({{x_center}}) - feed_w/2", "-sub_l/2", "sub_h"],
            sizes=["feed_w", "(sub_l/2 - patch_l/2) + inset_y"],
            name=f"FeedLine{{idx}}",
        )
        hfss.modeler.unite([patch.name, feed.name])
        hfss.assign_perfecte_to_sheets(assignment=patch.name, name=f"PerfE_Patch{{idx}}")

        port_sheet = hfss.modeler.create_rectangle(
            orientation="XZ",
            origin=[f"({{x_center}}) - feed_w/2", "-sub_l/2", "0mm"],
            sizes=["feed_w", "sub_h"],
            name=f"Port{{idx}}_Sheet",
        )
        hfss.lumped_port(
            assignment=port_sheet.name,
            impedance=50.0,
            name=f"Port{{idx}}",
            renormalize=True,
            deembed=True,
            integration_line=hfss.AxisDir.ZPos,
        )

    # ------------------------------------------------------------------
    # 4. Radiation Boundary Airbox (>= lambda0 / 4 on all 6 faces)
    # ------------------------------------------------------------------
    airbox = hfss.modeler.create_box(
        origin=["-(sub_w/2 + air_pad)", "-(sub_l/2 + air_pad)", "-air_pad"],
        sizes=["sub_w + 2*air_pad", "sub_l + 2*air_pad", "sub_h + 2*air_pad"],
        name="RadiationAirbox",
        material="vacuum",
    )
    hfss.assign_radiation_boundary_to_objects(assignment=airbox.name, name="RadBoundary")

    # ------------------------------------------------------------------
    # 5. DrivenModal Setup (MaxDeltaS=0.01) & Broadband Sweep
    # ------------------------------------------------------------------
    setup = hfss.create_setup(name="Setup_DrivenModal")
    setup.props["Frequency"] = "{dims["f0_ghz"]}GHz"
    setup.props["MaximumPasses"] = 18
    setup.props["MinimumPasses"] = 3
    setup.props["MinimumConvergedPasses"] = 2
    setup.props["MaxDeltaS"] = 0.01
    setup.update()

    setup.create_frequency_sweep(
        unit="GHz",
        name="BroadbandSweep",
        start_frequency={dims["sweep_start_ghz"]},
        stop_frequency={dims["sweep_stop_ghz"]},
        num_of_freq_points=201,
        sweep_type="Interpolating",
    )

    # ------------------------------------------------------------------
    # 6. Optimetrics Sweep on DGS Dumbbell Head & Neck Length
    # ------------------------------------------------------------------
    param_setup = hfss.parametrics.add(
        variable="dgs_head",
        start_point=round({dims["dgs_head_mm"]} * 0.80, 3),
        end_point=round({dims["dgs_head_mm"]} * 1.20, 3),
        step=round({dims["dgs_head_mm"]} * 0.10, 3),
        variation_type="LinearStep",
        name="Opti_DGS_IsolationSweep",
    )
    param_setup.add_variation(
        sweep_variable="dgs_neck_l",
        start_point=round({dims["dgs_neck_l_mm"]} * 0.85, 3),
        end_point=round({dims["dgs_neck_l_mm"]} * 1.15, 3),
        step=round({dims["dgs_neck_l_mm"]} * 0.15, 3),
        variation_type="LinearStep",
    )

    hfss.save_project()
    return hfss


def evaluate_mimo_cost(
    hfss: Hfss,
    target_ghz: float = {dims["f0_ghz"]},
    s11_weight: float = 0.55,
    s21_weight: float = 0.45,
) -> Tuple[float, float, float]:
    """Composite MIMO cost = w1 * max(S11_dB + 15, 0) + w2 * max(S21_dB + 22, 0) + 0.1*(S11 + S21)."""
    hfss.analyze_setup("Setup_DrivenModal")
    s11_sol = hfss.post.get_solution_data(
        expressions=["dB(S(Port1,Port1))"],
        setup_sweep_name="Setup_DrivenModal : BroadbandSweep",
    )
    s21_sol = hfss.post.get_solution_data(
        expressions=["dB(S(Port2,Port1))"],
        setup_sweep_name="Setup_DrivenModal : BroadbandSweep",
    )
    if not s11_sol or not s21_sol:
        return 999.0, 0.0, 0.0
    freqs = list(s11_sol.primary_sweep_values)
    idx = min(range(len(freqs)), key=lambda i: abs(freqs[i] - target_ghz))
    s11_db = float(list(s11_sol.data_real())[idx])
    s21_db = float(list(s21_sol.data_real())[idx])
    cost = s11_weight * max(s11_db + 15.0, 0.0) + s21_weight * max(s21_db + 22.0, 0.0) + 0.1 * (s11_db + s21_db)
    return cost, s11_db, s21_db


def run_pso_optimization(
    hfss: Hfss,
    bounds: Dict[str, Tuple[float, float]] | None = None,
    n_particles: int = 6,
    n_iters: int = 8,
    seed: int = 42,
) -> Dict[str, float]:
    """PSO hook jointly optimizing patch resonance (|S11|) and DGS isolation (|S21|)."""
    rng = random.Random(seed)
    if bounds is None:
        bounds = {{
            "patch_l": ({round(dims["patch_l_mm"] * 0.94, 3)}, {round(dims["patch_l_mm"] * 1.06, 3)}),
            "dgs_head": ({round(dims["dgs_head_mm"] * 0.75, 3)}, {round(dims["dgs_head_mm"] * 1.25, 3)}),
            "dgs_neck_l": ({round(dims["dgs_neck_l_mm"] * 0.80, 3)}, {round(dims["dgs_neck_l_mm"] * 1.20, 3)}),
        }}

    var_names = list(bounds.keys())
    positions: List[Dict[str, float]] = [
        {{k: rng.uniform(lo, hi) for k, (lo, hi) in bounds.items()}}
        for _ in range(n_particles)
    ]
    velocities: List[Dict[str, float]] = [{{k: 0.0 for k in var_names}} for _ in range(n_particles)]
    pbest_pos = [dict(p) for p in positions]
    pbest_cost = [math.inf] * n_particles
    gbest_pos: Dict[str, float] = dict(positions[0])
    gbest_cost = math.inf
    gbest_metrics = (0.0, 0.0)

    for _it in range(n_iters):
        for i, pos in enumerate(positions):
            for var, val in pos.items():
                hfss[var] = f"{{val:.4f}}mm"
            cost, s11_db, s21_db = evaluate_mimo_cost(hfss, target_ghz={dims["f0_ghz"]})
            if cost < pbest_cost[i]:
                pbest_cost[i] = cost
                pbest_pos[i] = dict(pos)
            if cost < gbest_cost:
                gbest_cost = cost
                gbest_pos = dict(pos)
                gbest_metrics = (s11_db, s21_db)

        for i in range(n_particles):
            for var, (lo, hi) in bounds.items():
                r1, r2 = rng.random(), rng.random()
                v_new = (
                    0.6 * velocities[i][var]
                    + 1.4 * r1 * (pbest_pos[i][var] - positions[i][var])
                    + 1.4 * r2 * (gbest_pos[var] - positions[i][var])
                )
                velocities[i][var] = v_new
                positions[i][var] = max(lo, min(hi, positions[i][var] + v_new))

    for var, val in gbest_pos.items():
        hfss[var] = f"{{val:.4f}}mm"
    gbest_pos["best_cost"] = gbest_cost
    gbest_pos["best_s11_db"] = gbest_metrics[0]
    gbest_pos["best_s21_db"] = gbest_metrics[1]
    return gbest_pos


if __name__ == "__main__":
    app = None
    try:
        app = build_mimo_dgs_hfss(non_graphical=False)
        print("HFSS 2-element MIMO + DGS project created. Ready for solve or PSO optimization.")
    finally:
        if app is not None:
            app.release_desktop(close_projects=True, close_desktop=True)
'''


def _render_waveguide_script(dims: Dict[str, Any], project_name: str) -> str:
    return f'''"""Auto-generated Ansys HFSS PyAEDT Script: Rectangular Waveguide ({dims["wr_band"]}, {dims["f0_ghz"]} GHz).

Synthesized by RF Studio Pro (`hfss_pyaedt` skill):
- Broad wall a = {dims["wg_a_mm"]} mm, Narrow wall b = {dims["wg_b_mm"]} mm, Length = {dims["wg_len_mm"]} mm
- Dominant TE10 cutoff fc10 = {dims["fc10_ghz"]} GHz, Next mode TE20 fc20 = {dims["fc20_ghz"]} GHz
- Wave Ports on both end faces with explicit integration lines & de-embedding
- Solver: DrivenModal, MaxDeltaS=0.01, Broadband Sweep + Optimetrics + PSO hook
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Tuple

try:
    from ansys.aedt.core import Hfss
except ImportError:  # Fallback for legacy PyAEDT (<0.10) installations
    from pyaedt import Hfss  # type: ignore[no-redef]


def build_waveguide_hfss(
    project_name: str = "{project_name}",
    design_name: str = "RectWG_{str(dims["f0_ghz"]).replace(".", "p")}GHz",
    aedt_version: str = "2024.2",
    non_graphical: bool = False,
) -> Hfss:
    """Create a TE10 rectangular waveguide with Wave Ports and PEC side walls in HFSS."""
    hfss = Hfss(
        project=project_name,
        design=design_name,
        solution_type="Modal",
        version=aedt_version,
        non_graphical=non_graphical,
        new_desktop=True,
    )
    hfss.modeler.model_units = "mm"

    # ------------------------------------------------------------------
    # 1. Parameterized Waveguide Dimensions
    # ------------------------------------------------------------------
    hfss["f0"] = "{dims["f0_ghz"]}GHz"
    hfss["wg_a"] = "{dims["wg_a_mm"]}mm"
    hfss["wg_b"] = "{dims["wg_b_mm"]}mm"
    hfss["wg_len"] = "{dims["wg_len_mm"]}mm"
    hfss["deembed_dist"] = "5mm"

    # ------------------------------------------------------------------
    # 2. Air-Filled Waveguide Cavity & PEC Wall Boundary Conditions
    # ------------------------------------------------------------------
    wg_air = hfss.modeler.create_box(
        origin=["-wg_a/2", "0mm", "-wg_b/2"],
        sizes=["wg_a", "wg_len", "wg_b"],
        name="WaveguideAirCavity",
        material="vacuum",
    )

    # Identify end faces (Y=0 and Y=wg_len) for Wave Ports; assign PEC to the 4 side walls
    port1_face = wg_air.bottom_face_y
    port2_face = wg_air.top_face_y
    side_wall_faces = [
        f for f in wg_air.faces if f.id not in (port1_face.id, port2_face.id)
    ]
    hfss.assign_perfecte_to_sheets(assignment=side_wall_faces, name="PEC_WaveguideWalls")

    # ------------------------------------------------------------------
    # 3. Wave Ports with TE10 Integration Lines & De-embedding
    # ------------------------------------------------------------------
    hfss.wave_port(
        assignment=port1_face,
        name="WavePort1",
        modes=1,
        integration_line=hfss.AxisDir.ZPos,
        deembed="deembed_dist",
        renormalize=False,
    )
    hfss.wave_port(
        assignment=port2_face,
        name="WavePort2",
        modes=1,
        integration_line=hfss.AxisDir.ZPos,
        deembed="deembed_dist",
        renormalize=False,
    )

    # ------------------------------------------------------------------
    # 4. DrivenModal Setup (MaxDeltaS=0.01) & Broadband Interpolating Sweep
    # ------------------------------------------------------------------
    setup = hfss.create_setup(name="Setup_DrivenModal")
    setup.props["Frequency"] = "{dims["f0_ghz"]}GHz"
    setup.props["MaximumPasses"] = 14
    setup.props["MinimumPasses"] = 3
    setup.props["MinimumConvergedPasses"] = 2
    setup.props["MaxDeltaS"] = 0.01
    setup.update()

    setup.create_frequency_sweep(
        unit="GHz",
        name="TE10_BandSweep",
        start_frequency={dims["sweep_start_ghz"]},
        stop_frequency={dims["sweep_stop_ghz"]},
        num_of_freq_points=201,
        sweep_type="Interpolating",
    )

    # ------------------------------------------------------------------
    # 5. Optimetrics Parametric Sweep on Broad Wall `wg_a`
    # ------------------------------------------------------------------
    hfss.parametrics.add(
        variable="wg_a",
        start_point=round({dims["wg_a_mm"]} * 0.95, 3),
        end_point=round({dims["wg_a_mm"]} * 1.05, 3),
        step=round({dims["wg_a_mm"]} * 0.025, 3),
        variation_type="LinearStep",
        name="Opti_BroadWallTolerance",
    )

    hfss.save_project()
    return hfss


def evaluate_waveguide_cost(hfss: Hfss, target_ghz: float = {dims["f0_ghz"]}) -> Tuple[float, float, float]:
    """Evaluate waveguide transmission cost: penalize |S11| > -25 dB and insertion loss |S21|."""
    hfss.analyze_setup("Setup_DrivenModal")
    s11_sol = hfss.post.get_solution_data(
        expressions=["dB(S(WavePort1:1,WavePort1:1))"],
        setup_sweep_name="Setup_DrivenModal : TE10_BandSweep",
    )
    s21_sol = hfss.post.get_solution_data(
        expressions=["dB(S(WavePort2:1,WavePort1:1))"],
        setup_sweep_name="Setup_DrivenModal : TE10_BandSweep",
    )
    if not s11_sol or not s21_sol:
        return 999.0, 0.0, -99.0
    freqs = list(s11_sol.primary_sweep_values)
    idx = min(range(len(freqs)), key=lambda i: abs(freqs[i] - target_ghz))
    s11_db = float(list(s11_sol.data_real())[idx])
    s21_db = float(list(s21_sol.data_real())[idx])
    cost = max(s11_db + 25.0, 0.0) + 10.0 * abs(s21_db)
    return cost, s11_db, s21_db


def run_pso_optimization(
    hfss: Hfss,
    bounds: Dict[str, Tuple[float, float]] | None = None,
    n_particles: int = 5,
    n_iters: int = 6,
    seed: int = 42,
) -> Dict[str, float]:
    """PSO hook for waveguide cavity / iris dimension tuning via PyAEDT."""
    rng = random.Random(seed)
    if bounds is None:
        bounds = {{
            "wg_a": ({round(dims["wg_a_mm"] * 0.96, 3)}, {round(dims["wg_a_mm"] * 1.04, 3)}),
            "wg_b": ({round(dims["wg_b_mm"] * 0.95, 3)}, {round(dims["wg_b_mm"] * 1.05, 3)}),
        }}

    var_names = list(bounds.keys())
    positions: List[Dict[str, float]] = [
        {{k: rng.uniform(lo, hi) for k, (lo, hi) in bounds.items()}}
        for _ in range(n_particles)
    ]
    velocities: List[Dict[str, float]] = [{{k: 0.0 for k in var_names}} for _ in range(n_particles)]
    pbest_pos = [dict(p) for p in positions]
    pbest_cost = [math.inf] * n_particles
    gbest_pos: Dict[str, float] = dict(positions[0])
    gbest_cost = math.inf
    gbest_metrics = (0.0, 0.0)

    for _it in range(n_iters):
        for i, pos in enumerate(positions):
            for var, val in pos.items():
                hfss[var] = f"{{val:.4f}}mm"
            cost, s11_db, s21_db = evaluate_waveguide_cost(hfss, target_ghz={dims["f0_ghz"]})
            if cost < pbest_cost[i]:
                pbest_cost[i] = cost
                pbest_pos[i] = dict(pos)
            if cost < gbest_cost:
                gbest_cost = cost
                gbest_pos = dict(pos)
                gbest_metrics = (s11_db, s21_db)

        for i in range(n_particles):
            for var, (lo, hi) in bounds.items():
                r1, r2 = rng.random(), rng.random()
                v_new = (
                    0.6 * velocities[i][var]
                    + 1.4 * r1 * (pbest_pos[i][var] - positions[i][var])
                    + 1.4 * r2 * (gbest_pos[var] - positions[i][var])
                )
                velocities[i][var] = v_new
                positions[i][var] = max(lo, min(hi, positions[i][var] + v_new))

    for var, val in gbest_pos.items():
        hfss[var] = f"{{val:.4f}}mm"
    gbest_pos["best_cost"] = gbest_cost
    gbest_pos["best_s11_db"] = gbest_metrics[0]
    gbest_pos["best_s21_db"] = gbest_metrics[1]
    return gbest_pos


if __name__ == "__main__":
    app = None
    try:
        app = build_waveguide_hfss(non_graphical=False)
        print("HFSS rectangular waveguide project created. Ready for TE10 analysis.")
    finally:
        if app is not None:
            app.release_desktop(close_projects=True, close_desktop=True)
'''


class HFSSPyAEDTSkill(BaseRFSkill):
    """Pro skill generating AST-validated Ansys HFSS PyAEDT automation scripts."""

    metadata = SkillMetadata(
        id="hfss_pyaedt",
        name="HFSS Optimetrics & PSO Optimizer",
        category="EM Simulation & Automation",
        tier_required="rf_pro",
        description=(
            "Synthesizes physically accurate microstrip patch, 2-element DGS MIMO, or "
            "TE10 rectangular waveguide geometries and generates AST-validated PyAEDT "
            "(ansys.aedt.core.Hfss) scripts with Optimetrics sweeps and PSO hooks."
        ),
        downloadable_ext=".py",
    )

    _KEYWORDS: Tuple[Tuple[str, float], ...] = (
        ("pyaedt", 6.0),
        ("hfss", 5.5),
        ("aedt", 5.0),
        ("ansys", 4.0),
        ("script", 3.0),
        ("optimetrics", 3.5),
        ("pso", 3.0),
        ("particle swarm", 3.0),
        ("wave port", 2.5),
        ("lumped port", 2.5),
        ("airbox", 2.5),
        ("dgs", 2.5),
        ("dumbbell", 2.5),
        ("wr-90", 2.5),
        ("wr90", 2.5),
        ("waveguide", 2.0),
        ("inset feed", 2.0),
        ("mmwave", 2.5),
        ("array", 2.0),
        ("3d em", 2.0),
        ("python", 1.5),
        ("simulate", 1.5),
        ("generate", 1.0),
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
        geometry = _detect_geometry(query, params=params)
        freq_ghz = _detect_frequency_ghz(query, geometry, params=params)
        sub, h_mm = _detect_substrate(query, freq_ghz, params=params)
        z0 = max(1.0, float((params or {}).get("z0_ohm", 50.0)))

        freq_tag = f"{freq_ghz:.2f}".rstrip("0").rstrip(".").replace(".", "p")

        if geometry == "waveguide":
            dims = _synthesize_waveguide_dimensions(freq_ghz, query)
            project_name = f"HFSS_Waveguide_{freq_tag}GHz"
            artifact_filename = f"hfss_pyaedt_waveguide_{freq_tag}ghz.py"
            script_code = _render_waveguide_script(dims, project_name)
            title = f"Ansys HFSS PyAEDT Script — {dims['wr_band']} Rectangular Waveguide ({dims['f0_ghz']} GHz)"
            thinking_summary = (
                f"Detected rectangular waveguide geometry ({dims['wr_band']}) targeting {dims['f0_ghz']} GHz. "
                f"Computed TE10 cutoff fc10={dims['fc10_ghz']} GHz, TE20 fc20={dims['fc20_ghz']} GHz, "
                f"broad/narrow walls {dims['wg_a_mm']}x{dims['wg_b_mm']} mm, guided wavelength {dims['lambda_g_mm']} mm, "
                f"and validated the generated PyAEDT script via ast.parse()."
            )
            markdown = (
                f"## {title}\n\n"
                f"### Synthesized Waveguide Parameters\n"
                f"| Parameter | Value | Notes |\n"
                f"|---|---|---|\n"
                f"| Waveguide Band | `{dims['wr_band']}` | Dominant $TE_{{10}}$ single-mode operation |\n"
                f"| Operating Frequency $f_0$ | `{dims['f0_ghz']} GHz` | Sweep `{dims['sweep_start_ghz']}–{dims['sweep_stop_ghz']} GHz` |\n"
                f"| Broad Wall $a$ × Narrow Wall $b$ | `{dims['wg_a_mm']} mm × {dims['wg_b_mm']} mm` | Aspect ratio $a/b = {dims['wg_a_mm']/dims['wg_b_mm']:.2f}$ |\n"
                f"| Cutoff Frequencies | $f_{{c,10}} = {dims['fc10_ghz']}\\text{{ GHz}}$, $f_{{c,20}} = {dims['fc20_ghz']}\\text{{ GHz}}$ | Unimodal window |\n"
                f"| Guided Wavelength $\\lambda_g$ | `{dims['lambda_g_mm']} mm` | Cavity length $L = 2\\lambda_g = {dims['wg_len_mm']}\\text{{ mm}}$ |\n\n"
                f"### Included PyAEDT Automation Features\n"
                f"- **3D Cavity & Boundaries**: Air-filled cavity with PEC walls on all 4 longitudinal faces.\n"
                f"- **Wave Ports**: `WavePort1` and `WavePort2` with $+Z$ TE10 integration lines and `deembed_dist` de-embedding.\n"
                f"- **Solver & Optimetrics**: DrivenModal (`MaxDeltaS=0.01`), 201-point Interpolating sweep, and `Opti_BroadWallTolerance` parametric sweep.\n"
                f"- **PSO Hook**: `run_pso_optimization(hfss)` minimizes $|S_{{11}}|$ and insertion loss $|S_{{21}}|$ across `wg_a`/`wg_b`.\n\n"
                f"```python\n{script_code}\n```\n"
            )
            parameters: Dict[str, Any] = {"geometry": geometry, **dims}
            checklist = [
                f"Step 1 — AEDT License & Version Check: Confirm `ansys-aedt-core` (or `pyaedt` fallback) connects cleanly to AEDT (`ANSYSLMD_LICENSE_FILE`) and that `{dims['f0_ghz']} GHz` sits strictly inside the unimodal TE10 window (`fc10={dims['fc10_ghz']} GHz < f0 < fc20={dims['fc20_ghz']} GHz`).",
                "Step 2 — Wave Port & De-Embedding: Inspect `WavePort1` and `WavePort2` 2D port field displays to confirm +Z TE10 polarization and verify `deembed_dist` removes phase offset.",
                "Step 3 — Adaptive Mesh Delta-S Convergence: Run `Setup_DrivenModal` and verify `MaxDeltaS <= 0.01` across at least 2 consecutive converged passes before trusting `TE10_BandSweep`.",
                "Step 4 — Passivity & Causality Audit: Confirm `|S11| <= 0 dB` and `|S11|^2 + |S21|^2 <= 1.0` across the entire interpolating sweep.",
                "Step 5 — Error Recovery (if `|S11| > 0 dB` or non-convergence): Tighten `MaxDeltaS` to `0.005`, increase `MaximumPasses` to `20`, switch sweep to Discrete around sharp resonances, and ensure `release_desktop()` runs in `finally`.",
            ]
        elif geometry == "mimo":
            dims = _synthesize_mimo_dimensions(freq_ghz, sub.er, h_mm, z0=z0)
            project_name = f"HFSS_MIMO_DGS_{freq_tag}GHz"
            artifact_filename = f"hfss_pyaedt_mimo_dgs_{freq_tag}ghz.py"
            script_code = _render_mimo_script(dims, sub, project_name)
            title = f"Ansys HFSS PyAEDT Script — 2-Element MIMO Patch with DGS ({dims['f0_ghz']} GHz)"
            thinking_summary = (
                f"Detected 2-element MIMO patch array with Defected Ground Structure (DGS) targeting {dims['f0_ghz']} GHz "
                f"on {sub.name} (er={sub.er}, h={h_mm} mm). Synthesized Hammerstad patch ({dims['patch_w_mm']}x{dims['patch_l_mm']} mm), "
                f"element spacing {dims['elem_spacing_mm']} mm, dumbbell DGS slot ({dims['dgs_head_mm']} mm heads), "
                f"and validated the PyAEDT script via ast.parse()."
            )
            markdown = (
                f"## {title}\n\n"
                f"### Synthesized 2-Element MIMO + DGS Parameters\n"
                f"| Parameter | Value | Engineering Basis |\n"
                f"|---|---|---|\n"
                f"| Target Frequency $f_0$ | `{dims['f0_ghz']} GHz` | Sweep `{dims['sweep_start_ghz']}–{dims['sweep_stop_ghz']} GHz` |\n"
                f"| Substrate | `{sub.name}` | $\\varepsilon_r = {sub.er}$, $\\tan\\delta = {sub.tan_d}$, $h = {dims['sub_h_mm']}\\text{{ mm}}$ |\n"
                f"| Patch $W \\times L$ | `{dims['patch_w_mm']} mm × {dims['patch_l_mm']} mm` | Hammerstad $\\varepsilon_{{\\text{{eff}}}} = {dims['eps_eff']}$ |\n"
                f"| Inset Feed $y_0$ / $W_{{50\\Omega}}$ | `{dims['inset_y_mm']} mm` / `{dims['feed_w_mm']} mm` | Edge $R_{{\\text{{in}}}} \\approx {dims['r_in_edge_ohm']}\\ \\Omega$ matched to $50\\ \\Omega$ |\n"
                f"| Element Spacing / Edge Gap | `{dims['elem_spacing_mm']} mm` / `{dims['edge_gap_mm']} mm` | $\\ge 0.5\\lambda_0$ low-ECC spacing |\n"
                f"| DGS Dumbbell Slot | Head `{dims['dgs_head_mm']} mm`, Neck `{dims['dgs_neck_w_mm']} × {dims['dgs_neck_l_mm']} mm` | Bandstop surface-wave suppression for $|S_{{21}}| < -20\\text{{ dB}}$ |\n"
                f"| Radiation Airbox Padding | `{dims['air_pad_mm']} mm` | Strictly $\\ge \\lambda_0 / 4$ on all 6 faces |\n\n"
                f"### Included PyAEDT Automation Features\n"
                f"- **3D Geometry**: Parameterized 2-element inset-fed patches + boolean-subtracted DGS dumbbell slot in the ground plane.\n"
                f"- **Ports & Boundaries**: Dual 50-ohm lumped ports (`Port1`, `Port2`) with $+Z$ integration lines, de-embedding, and $\\ge \\lambda_0/4$ radiation airbox.\n"
                f"- **Optimetrics & PSO**: `Opti_DGS_IsolationSweep` plus `run_pso_optimization(hfss)` jointly optimizing $|S_{{11}}|$ and mutual coupling $|S_{{21}}|$.\n\n"
                f"```python\n{script_code}\n```\n"
            )
            parameters = {"geometry": geometry, "substrate": sub.name, "er": sub.er, "tan_d": sub.tan_d, **dims}
            checklist = [
                "Step 1 — AEDT License & Substrate Check: Verify `ansys-aedt-core` license connectivity and confirm `RFStudio_MIMO_Substrate` (`er`, `tan_d`) and DGS boolean ground cut execute without coplanar overlap.",
                "Step 2 — Lumped Port & De-Embedding: Confirm `Port1` and `Port2` sheets bridge `GroundPlane` (`z=0`) to each 50-ohm feedline (`z=sub_h`) with +Z integration lines and `deembed=True`.",
                f"Step 3 — Open-Region Radiation Airbox: Verify `air_pad = {dims['air_pad_mm']} mm` maintains >= lambda_max/4 clearance at `{dims['sweep_start_ghz']} GHz` on all 6 faces.",
                "Step 4 — Adaptive Mesh & Passivity/Causality Check: Verify DrivenModal reaches `MaxDeltaS <= 0.01` with >= 2 consecutive converged passes and check `|S11|^2 + |S21|^2 <= 1.0` + far-field `ECC < 0.05`.",
                "Step 5 — Error Recovery (if `|S11| > 0 dB` or non-convergence): Inspect port sheets for air gaps or trace overlap, tighten `MaxDeltaS` to `0.005`, refine mesh on the DGS dumbbell neck, and ensure `release_desktop()` executes cleanly in `finally`.",
            ]
        else:
            dims = _synthesize_patch_dimensions(freq_ghz, sub.er, h_mm, z0=z0)
            project_name = f"HFSS_Patch_{freq_tag}GHz"
            artifact_filename = f"hfss_pyaedt_patch_{freq_tag}ghz.py"
            script_code = _render_patch_script(dims, sub, project_name)
            title = f"Ansys HFSS PyAEDT Script — Inset-Fed Microstrip Patch ({dims['f0_ghz']} GHz)"
            thinking_summary = (
                f"Detected inset-fed microstrip patch antenna targeting {dims['f0_ghz']} GHz on {sub.name} "
                f"(er={sub.er}, h={h_mm} mm). Synthesized Hammerstad dimensions W={dims['patch_w_mm']} mm, "
                f"L={dims['patch_l_mm']} mm, inset y0={dims['inset_y_mm']} mm, 50-ohm feed Wf={dims['feed_w_mm']} mm, "
                f"airbox padding {dims['air_pad_mm']} mm (>= lambda0/4), and validated the PyAEDT script with ast.parse()."
            )
            markdown = (
                f"## {title}\n\n"
                f"### Synthesized Hammerstad Patch Parameters\n"
                f"| Parameter | Value | Formula / Basis |\n"
                f"|---|---|---|\n"
                f"| Resonant Frequency $f_0$ | `{dims['f0_ghz']} GHz` | Sweep `{dims['sweep_start_ghz']}–{dims['sweep_stop_ghz']} GHz` |\n"
                f"| Substrate | `{sub.name}` | $\\varepsilon_r = {sub.er}$, $\\tan\\delta = {sub.tan_d}$, $h = {dims['sub_h_mm']}\\text{{ mm}}$ |\n"
                f"| Patch Width $W$ | `{dims['patch_w_mm']} mm` | $\\frac{{c_0}}{{2f_0}}\\sqrt{{\\frac{{2}}{{\\varepsilon_r + 1}}}}$ |\n"
                f"| Patch Length $L$ | `{dims['patch_l_mm']} mm` | $L_{{\\text{{eff}}}} - 2\\Delta L$ ($\\varepsilon_{{\\text{{eff}}}} = {dims['eps_eff']}$, $\\Delta L = {dims['delta_l_mm']}\\text{{ mm}}$) |\n"
                f"| Inset Depth $y_0$ | `{dims['inset_y_mm']} mm` | Matched from edge $R_{{\\text{{in}}}} \\approx {dims['r_in_edge_ohm']}\\ \\Omega$ to $50\\ \\Omega$ |\n"
                f"| 50-Ohm Feed Width $W_f$ | `{dims['feed_w_mm']} mm` | Hammerstad-Jensen microstrip synthesis |\n"
                f"| Radiation Airbox Padding | `{dims['air_pad_mm']} mm` | Strictly $\\ge \\lambda_0 / 4$ on all 6 faces |\n\n"
                f"### Included PyAEDT Automation Features\n"
                f"- **Fully Parametric CAD**: Ground plane, substrate, inset-notched patch, and 50-ohm microstrip feedline.\n"
                f"- **Excitation & Boundary**: De-embedded 50-ohm lumped port (`Port1`) with $+Z$ integration line + radiation airbox.\n"
                f"- **Solver & Optimization**: DrivenModal (`MaxDeltaS=0.01`), Interpolating sweep, `Opti_PatchLengthSweep`, and `run_pso_optimization(hfss)`.\n\n"
                f"```python\n{script_code}\n```\n"
            )
            parameters = {"geometry": geometry, "substrate": sub.name, "er": sub.er, "tan_d": sub.tan_d, **dims}
            checklist = [
                f"Step 1 — AEDT License & Material Check: Confirm `ansys-aedt-core` license checkout and verify `RFStudio_Substrate` (`er={sub.er}`, `tan_d={sub.tan_d}`, `h={dims['sub_h_mm']} mm`) is assigned to `Substrate`.",
                "Step 2 — Lumped Port & De-Embedding: Confirm `Port1_Sheet` strictly bridges `GroundPlane` (`z=0`) to `FeedLine50Ohm` (`z=sub_h`) with +Z integration line, 50-ohm renormalization, and `deembed=True`.",
                f"Step 3 — Radiation Airbox Margin: Verify `air_pad = {dims['air_pad_mm']} mm` is >= lambda_max/4 at `{dims['sweep_start_ghz']} GHz` on all 6 faces.",
                f"Step 4 — Adaptive Mesh & Passivity/Causality Check: Confirm DrivenModal `MaxDeltaS <= 0.01` (>= 2 converged passes), `|S11| <= 0 dB` across `BroadbandSweep`, and resonance near `{dims['f0_ghz']} GHz`.",
                "Step 5 — Error Recovery (if `|S11| > 0 dB` or non-convergence): Check `Port1_Sheet` for coplanar shorting or missing ground contact, lower `MaxDeltaS` to `0.005`, run `run_pso_optimization(app)` to tune `patch_l`/`inset_y`, and release desktop in `finally`.",
            ]

        # Mandatory AST validation before returning generated script
        ast.parse(script_code, filename=artifact_filename)

        return {
            "skill_id": self.metadata.id,
            "skill_name": self.metadata.name,
            "title": title,
            "thinking_summary": thinking_summary,
            "markdown": markdown,
            "artifact_filename": artifact_filename,
            "artifact_content": script_code,
            "artifact_media_type": "text/x-python",
            "parameters": parameters,
            "checklist": checklist,
        }
