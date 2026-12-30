"""Built-in RF Studio Pro Skills Pack (`08_skills.rf_pro_skills`).

Adds 3 AST-validated Python-generating `BaseRFSkill` implementations:
1. `PyAEDTSetupWizardSkill` (`pyaedt_wizard`):
   PyAEDT environment, AEDT version/license check, wave-port & radiation boundary validator.
2. `TouchstonePostProcessorSkill` (`touchstone_postproc`):
   Multi-port `.s1p`/`.s2p`/`.s4p` S-parameter, VSWR, ECC & Diversity Gain batch post-processor.
3. `SmithLMatchStubSkill` (`smith_lmatch_stub`):
   Analytical Smith Chart L-section + single open/short microstrip stub matching synthesizer.
"""

from __future__ import annotations

import ast
import math
import re
from typing import Any, Dict, List, Optional, Tuple

if __package__:
    from .skill_registry import BaseRFSkill, SkillMetadata
else:
    from skill_registry import BaseRFSkill, SkillMetadata  # type: ignore

C0_M_S = 299_792_458.0


def _extract_freq_ghz(query: str, params: Optional[Dict[str, Any]] = None, default: float = 3.5) -> float:
    if params:
        for key in ("freq_ghz", "frequency_ghz", "f0_ghz", "f0"):
            if params.get(key) is not None:
                val = float(params[key])
                if val > 0.0:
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
    if "n78" in q:
        return 3.5
    if "n79" in q:
        return 4.9
    if "mmwave" in q or "28" in q or "n257" in q:
        return 28.0
    if "x-band" in q or "wr-90" in q or "10 ghz" in q:
        return 10.0
    if "5.8" in q:
        return 5.8
    if "2.45" in q or "2.4" in q or "ism" in q or "wi-fi" in q or "wifi" in q:
        return 2.45
    return default


def _extract_aedt_version(query: str, params: Optional[Dict[str, Any]] = None) -> str:
    if params and params.get("aedt_version"):
        return str(params["aedt_version"]).strip()
    m = re.search(r"\b(202[1-9]\.[12])\b", query)
    if m:
        return m.group(1)
    return "2024.2"


def _extract_load_impedance(
    query: str,
    params: Optional[Dict[str, Any]] = None,
    default_r: float = 28.0,
    default_x: float = 18.0,
) -> Tuple[float, float]:
    """Extract complex load impedance R_L + jX_L (in Ohms) from params or natural language."""
    r_val: Optional[float] = None
    x_val: Optional[float] = None

    if params:
        for rk in ("r_load", "r_l", "z_load_real", "r_ohm"):
            if params.get(rk) is not None:
                r_val = float(params[rk])
                break
        for xk in ("x_load", "x_l", "z_load_imag", "x_ohm"):
            if params.get(xk) is not None:
                x_val = float(params[xk])
                break
        if r_val is not None and x_val is not None:
            return max(1.0, r_val), x_val

    # Match "25 + j15", "75 - j30", "25+15j", "75 - 30j"
    m_cplx_j_pre = re.search(
        r"(?<!\d)(\d+(?:\.\d+)?)\s*([+-])\s*j\s*(\d+(?:\.\d+)?)",
        query,
        flags=re.IGNORECASE,
    )
    if m_cplx_j_pre:
        r_parsed = float(m_cplx_j_pre.group(1))
        sign = 1.0 if m_cplx_j_pre.group(2) == "+" else -1.0
        x_parsed = sign * float(m_cplx_j_pre.group(3))
        return max(1.0, r_parsed), x_parsed

    m_cplx_j_post = re.search(
        r"(?<!\d)(\d+(?:\.\d+)?)\s*([+-])\s*(\d+(?:\.\d+)?)\s*j\b",
        query,
        flags=re.IGNORECASE,
    )
    if m_cplx_j_post:
        r_parsed = float(m_cplx_j_post.group(1))
        sign = 1.0 if m_cplx_j_post.group(2) == "+" else -1.0
        x_parsed = sign * float(m_cplx_j_post.group(3))
        return max(1.0, r_parsed), x_parsed

    # Match explicit R_L=..., X_L=...
    m_r = re.search(r"\br[_\s]?l\s*[=:]\s*(\d+(?:\.\d+)?)", query, flags=re.IGNORECASE)
    m_x = re.search(r"\bx[_\s]?l\s*[=:]\s*([+-]?\d+(?:\.\d+)?)", query, flags=re.IGNORECASE)
    if m_r:
        r_val = float(m_r.group(1))
    if m_x:
        x_val = float(m_x.group(1))

    if r_val is not None or x_val is not None:
        return max(1.0, r_val if r_val is not None else default_r), (x_val if x_val is not None else 0.0)

    # Explicit 50-ohm load phrases (e.g. "50 ohm load", "load = 50 ohm")
    if re.search(r"(?:load\s*(?:is|=|:)?\s*50(?:\.0+)?\s*(?:ohm|ohms|Ω)|50(?:\.0+)?\s*(?:ohm|ohms|Ω)\s*load)", query, flags=re.IGNORECASE):
        return 50.0, 0.0

    # Match single resistive load like "100 ohm" or "25 ohms" (excluding "to 50 ohm" Z0 reference)
    for m_ohm in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:ohm|ohms|Ω)\b", query, flags=re.IGNORECASE):
        cand = float(m_ohm.group(1))
        if abs(cand - 50.0) > 1e-3 and cand > 1.0:
            return cand, 0.0

    return default_r, default_x


def _extract_er_and_h(query: str, params: Optional[Dict[str, Any]] = None) -> Tuple[str, float, float]:
    """Extract substrate name, permittivity er, and thickness h_mm."""
    q = query.lower()
    sub_name = "Rogers RO4350B"
    er = 3.66
    h_mm = 0.762

    if "5880" in q or "duroid" in q:
        sub_name, er, h_mm = "Rogers RT/duroid 5880", 2.20, 0.787
    elif "4003" in q:
        sub_name, er, h_mm = "Rogers RO4003C", 3.55, 0.813
    elif "fr-4" in q or "fr4" in q:
        sub_name, er, h_mm = "FR-4 Epoxy", 4.40, 1.600

    m_er = re.search(r"(?:er|eps_r|epsilon_r)\s*[=:]?\s*(\d+(?:\.\d+)?)", query, flags=re.IGNORECASE)
    if m_er:
        er = float(m_er.group(1))
    m_h = re.search(r"(?:h|thickness|sub_h)\s*[=:]?\s*(\d+(?:\.\d+)?)\s*mm\b", query, flags=re.IGNORECASE)
    if m_h:
        h_mm = float(m_h.group(1))

    if params:
        if params.get("er") is not None:
            er = float(params["er"])
        if params.get("h_mm") is not None:
            h_mm = float(params["h_mm"])
        if params.get("substrate"):
            sub_name = str(params["substrate"])

    return sub_name, round(max(1.05, er), 4), round(max(0.05, h_mm), 4)


def _microstrip_50ohm_eps_eff(er: float, h_mm: float, z0: float = 50.0) -> Tuple[float, float]:
    """Hammerstad-Jensen 50-ohm microstrip line width (mm) and effective permittivity eps_eff."""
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
    w_mm = max(0.15, w_over_h * h_mm)
    eps_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) * ((1.0 + 12.0 * (h_mm / w_mm)) ** -0.5)
    return round(w_mm, 3), round(eps_eff, 4)


def _synthesize_lmatch_candidates(r_l: float, x_l: float, f0_ghz: float, z0: float) -> List[Dict[str, Any]]:
    """Synthesize all valid LC L-section matching candidates for Z_L = R_L + jX_L -> Z0."""
    omega0 = 2.0 * math.pi * f0_ghz * 1e9
    z_load = complex(r_l, x_l)
    y_load = 1.0 / z_load
    g_l = y_load.real
    b_l = y_load.imag
    solutions: List[Dict[str, Any]] = []

    def _to_series(x_val: float) -> Tuple[str, float, str]:
        if x_val >= 0.0:
            return "L", round((x_val / omega0) * 1e9, 3), "nH"
        return "C", round((-1.0 / (omega0 * x_val)) * 1e12, 3), "pF"

    def _to_shunt(b_val: float) -> Tuple[str, float, str]:
        if b_val >= 0.0:
            return "C", round((b_val / omega0) * 1e12, 3), "pF"
        return "L", round((-1.0 / (omega0 * b_val)) * 1e9, 3), "nH"

    if g_l < (1.0 / z0) - 1e-9:
        b_mag = math.sqrt(max(0.0, g_l * ((1.0 / z0) - g_l)))
        q_val = math.sqrt(max(0.0, (1.0 / (g_l * z0)) - 1.0))
        for sign in (+1.0, -1.0):
            b_tot = sign * b_mag
            b_shunt = b_tot - b_l
            x_series = z0 * (b_tot / g_l)
            if abs(b_shunt) < 1e-12 or abs(x_series) < 1e-12:
                continue
            st, sv, su = _to_series(x_series)
            pt, pv, pu = _to_shunt(b_shunt)
            kind = "Low-Pass" if (st == "L" and pt == "C") else ("High-Pass" if (st == "C" and pt == "L") else "Same-Type")
            solutions.append(
                {
                    "topology": f"Shunt {pt} (Load) -> Series {st} (Source) [{kind}]",
                    "placement": "shunt_load",
                    "series": f"{st} = {sv:.3f} {su}",
                    "shunt": f"{pt} = {pv:.3f} {pu}",
                    "series_type": st,
                    "series_val": sv,
                    "series_unit": su,
                    "shunt_type": pt,
                    "shunt_val": pv,
                    "shunt_unit": pu,
                    "q_factor": round(q_val, 3),
                    "is_lc": st != pt,
                    "is_lp": st == "L" and pt == "C",
                }
            )

    if r_l < z0 - 1e-9:
        x_mag = math.sqrt(max(0.0, r_l * (z0 - r_l)))
        q_val = math.sqrt(max(0.0, (z0 / r_l) - 1.0))
        for sign in (+1.0, -1.0):
            x_tot = sign * x_mag
            x_series = x_tot - x_l
            b_shunt = x_tot / (r_l * z0)
            if abs(b_shunt) < 1e-12 or abs(x_series) < 1e-12:
                continue
            st, sv, su = _to_series(x_series)
            pt, pv, pu = _to_shunt(b_shunt)
            kind = "Low-Pass" if (st == "L" and pt == "C") else ("High-Pass" if (st == "C" and pt == "L") else "Same-Type")
            solutions.append(
                {
                    "topology": f"Series {st} (Load) -> Shunt {pt} (Source) [{kind}]",
                    "placement": "series_load",
                    "series": f"{st} = {sv:.3f} {su}",
                    "shunt": f"{pt} = {pv:.3f} {pu}",
                    "series_type": st,
                    "series_val": sv,
                    "series_unit": su,
                    "shunt_type": pt,
                    "shunt_val": pv,
                    "shunt_unit": pu,
                    "q_factor": round(q_val, 3),
                    "is_lc": st != pt,
                    "is_lp": st == "L" and pt == "C",
                }
            )

    solutions.sort(key=lambda c: (0 if c["is_lc"] else 1, 0 if c["is_lp"] else 1, c["q_factor"]))
    return solutions


def _synthesize_single_shunt_stubs(
    r_l: float,
    x_l: float,
    z0: float,
    lambda_g_mm: float,
) -> List[Dict[str, Any]]:
    """Analytical single-stub shunt microstrip matching (Pozar Ch. 5) for open & short stubs."""
    y0 = 1.0 / z0
    z_load = complex(r_l, x_l)

    if abs(r_l - z0) < 1e-9:
        t_roots = [-x_l / (2.0 * z0)]
    else:
        rad = r_l * (((z0 - r_l) ** 2) + (x_l ** 2)) / z0
        sq = math.sqrt(max(0.0, rad))
        t_roots = [
            (x_l + sq) / (r_l - z0),
            (x_l - sq) / (r_l - z0),
        ]

    stub_solutions: List[Dict[str, Any]] = []
    for t_val in t_roots:
        ang = math.atan(t_val)
        d_lam = (ang / (2.0 * math.pi)) if t_val >= 0.0 else ((math.pi + ang) / (2.0 * math.pi))
        d_lam = d_lam % 0.5

        # Input admittance at distance d from load
        z_d = z0 * (z_load + complex(0.0, z0 * t_val)) / (z0 + complex(0.0, t_val) * z_load)
        y_d = 1.0 / z_d
        b_stub = -y_d.imag

        # Open-circuit shunt stub: j * Y0 * tan(beta * l_oc) = j * b_stub
        l_oc_lam = math.atan(b_stub / y0) / (2.0 * math.pi)
        if l_oc_lam < 0.0:
            l_oc_lam += 0.5

        # Short-circuit shunt stub: -j * Y0 * cot(beta * l_sc) = j * b_stub
        if abs(b_stub) < 1e-12:
            l_sc_lam = 0.25
        else:
            l_sc_lam = math.atan(-y0 / b_stub) / (2.0 * math.pi)
            if l_sc_lam < 0.0:
                l_sc_lam += 0.5

        stub_solutions.append(
            {
                "d_lambda": round(d_lam, 4),
                "d_deg": round(d_lam * 360.0, 2),
                "d_mm": round(d_lam * lambda_g_mm, 3),
                "b_stub_ms": round(b_stub * 1000.0, 3),
                "open_stub_lambda": round(l_oc_lam, 4),
                "open_stub_deg": round(l_oc_lam * 360.0, 2),
                "open_stub_mm": round(l_oc_lam * lambda_g_mm, 3),
                "short_stub_lambda": round(l_sc_lam, 4),
                "short_stub_deg": round(l_sc_lam * 360.0, 2),
                "short_stub_mm": round(l_sc_lam * lambda_g_mm, 3),
            }
        )

    stub_solutions.sort(key=lambda s: s["d_lambda"])
    return stub_solutions


# ==============================================================================
# Skill 3: PyAEDT Setup & Troubleshooting Wizard
# ==============================================================================

class PyAEDTSetupWizardSkill(BaseRFSkill):
    """Generates an AST-validated PyAEDT environment, license, and HFSS port/boundary diagnostic script."""

    metadata = SkillMetadata(
        id="pyaedt_wizard",
        name="PyAEDT Setup & Troubleshooting Wizard",
        category="AEDT Diagnostics & Setup",
        tier_required="rf_pro",
        description=(
            "Audits PyAEDT / Ansys Electronics Desktop installation, license variables, "
            "gRPC connectivity, wave-port sizing, and lambda/4 radiation boundary margins "
            "via an AST-validated Python diagnostic script and troubleshooting checklist."
        ),
        downloadable_ext=".py",
    )

    _KEYWORDS: Tuple[Tuple[str, float], ...] = (
        ("pyaedt wizard", 8.0),
        ("setup wizard", 7.0),
        ("pyaedt setup", 6.5),
        ("troubleshoot", 6.5),
        ("troubleshooting", 6.5),
        ("wizard", 5.5),
        ("diagnos", 5.5),
        ("license", 5.0),
        ("ansyslmd", 5.5),
        ("grpc", 5.0),
        ("aedt version", 5.0),
        ("install pyaedt", 5.5),
        ("port error", 5.0),
        ("boundary error", 5.0),
        ("radiation boundary", 4.5),
        ("airbox check", 4.5),
        ("non-manifold", 4.5),
        ("validate hfss", 5.0),
        ("not converging", 4.5),
        ("convergence issue", 4.5),
        ("debug hfss", 4.5),
        ("pyaedt", 1.5),
        ("lumped port", 4.5),
        ("positive s11", 5.0),
        ("negative s11", 4.0),
        ("s11 > 0", 5.0),
        ("passivity", 4.5),
        ("error", 2.0),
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
        freq_ghz = _extract_freq_ghz(query, params=params, default=3.5)
        f_min_ghz = round(max(0.1, freq_ghz * 0.8), 3)
        aedt_version = _extract_aedt_version(query, params=params)
        sub_name, er, h_mm = _extract_er_and_h(query, params=params)
        w50_mm, _eps_eff = _microstrip_50ohm_eps_eff(er, h_mm, z0=50.0)

        lambda_min_mm = (C0_M_S / (f_min_ghz * 1e9)) * 1000.0
        min_airbox_pad_mm = round(lambda_min_mm / 4.0, 2)
        waveport_w_min = round(6.0 * w50_mm, 2)
        waveport_w_max = round(10.0 * w50_mm, 2)
        waveport_h_min = round(5.0 * h_mm, 2)
        waveport_h_max = round(8.0 * h_mm, 2)

        ver_tag = aedt_version.replace(".", "_")
        artifact_filename = f"pyaedt_setup_wizard_{ver_tag}.py"
        title = f"PyAEDT Setup & Troubleshooting Wizard (AEDT {aedt_version}, {freq_ghz} GHz)"

        script_code = f'''#!/usr/bin/env python3
"""PyAEDT Setup, License & HFSS Pre-Solve Diagnostic Wizard (AEDT {aedt_version}).

Generated by RF Studio Pro (`pyaedt_wizard` skill).
Performs:
1. Python runtime, `ansys.aedt.core` / `pyaedt`, and AEDT installation audit.
2. License environment (`ANSYSLMD_LICENSE_FILE`, `ANSOFTD_LICENSE_FILE`, `ANSYSEM_ROOT*`) check.
3. Analytical wave-port sizing & radiation airbox (>= lambda_max / 4) validation.
4. Optional live HFSS project inspection (boundaries, excitations, DrivenModal MaxDeltaS).
"""

from __future__ import annotations

import argparse
import importlib.metadata
import math
import os
import platform
import socket
import sys
from pathlib import Path
from typing import Any

C0_M_S = 299_792_458.0
TARGET_AEDT_VERSION = "{aedt_version}"
TARGET_F0_GHZ = {freq_ghz}
SWEEP_FMIN_GHZ = {f_min_ghz}
SUBSTRATE_H_MM = {h_mm}
LINE_50OHM_W_MM = {w50_mm}


def check_environment() -> list[tuple[str, str, str]]:
    """Audit Python, PyAEDT package, AEDT installation roots, and license env vars."""
    findings: list[tuple[str, str, str]] = []

    py_ver = platform.python_version()
    py_ok = sys.version_info >= (3, 10)
    findings.append(("Python Runtime", "PASS" if py_ok else "WARN", f"Python {{py_ver}} ({{sys.executable}})"))

    pkg_found = None
    for pkg_name in ("ansys-aedt-core", "pyaedt"):
        try:
            ver = importlib.metadata.version(pkg_name)
            pkg_found = f"{{pkg_name}}=={{ver}}"
            break
        except importlib.metadata.PackageNotFoundError:
            continue
    if pkg_found:
        findings.append(("PyAEDT Package", "PASS", pkg_found))
    else:
        findings.append(("PyAEDT Package", "FAIL", "Not installed — run `pip install ansys-aedt-core`"))

    root_vars = sorted(k for k in os.environ if k.upper().startswith("ANSYSEM_ROOT"))
    if root_vars:
        summary = ", ".join(f"{{k}}={{os.environ[k]}}" for k in root_vars[:3])
        findings.append(("AEDT Install Root", "PASS", summary))
    else:
        findings.append(("AEDT Install Root", "WARN", "No ANSYSEM_ROOT* env var detected; specify AEDT version/path"))

    lic_val = os.environ.get("ANSYSLMD_LICENSE_FILE") or os.environ.get("ANSOFTD_LICENSE_FILE") or ""
    if lic_val:
        findings.append(("License Env Var", "PASS", lic_val))
        first_entry = lic_val.split(os.pathsep)[0].strip()
        if "@" in first_entry:
            port_str, host = first_entry.split("@", 1)
            try:
                port_num = int(port_str)
                with socket.create_connection((host, port_num), timeout=1.5):
                    findings.append(("License TCP Probe", "PASS", f"Reachable at {{host}}:{{port_num}}"))
            except Exception as exc:
                findings.append(("License TCP Probe", "WARN", f"Could not reach {{first_entry}} ({{exc}})"))
    else:
        findings.append(("License Env Var", "WARN", "ANSYSLMD_LICENSE_FILE not set (OK if using local license file)"))

    return findings


def validate_geometry_rules(
    f_min_ghz: float = SWEEP_FMIN_GHZ,
    w_line_mm: float = LINE_50OHM_W_MM,
    h_sub_mm: float = SUBSTRATE_H_MM,
    airbox_pad_mm: float | None = None,
) -> list[tuple[str, str, str]]:
    """Verify lambda/4 radiation airbox margin and microstrip wave-port aperture rules."""
    lambda_max_mm = (C0_M_S / (max(f_min_ghz, 0.05) * 1e9)) * 1000.0
    req_pad_mm = lambda_max_mm / 4.0
    rec_wp_w = (6.0 * w_line_mm, 10.0 * w_line_mm)
    rec_wp_h = (5.0 * h_sub_mm, 8.0 * h_sub_mm)
    lambda_half_mm = lambda_max_mm / 2.0

    checks: list[tuple[str, str, str]] = []
    if airbox_pad_mm is None:
        checks.append((
            "Radiation Airbox Rule",
            "INFO",
            f"Minimum padding >= lambda_max/4 = {{req_pad_mm:.2f}} mm at f_min={{f_min_ghz:.3f}} GHz",
        ))
    else:
        ok = airbox_pad_mm >= req_pad_mm
        checks.append((
            "Radiation Airbox Margin",
            "PASS" if ok else "FAIL",
            f"Provided {{airbox_pad_mm:.2f}} mm vs required >= {{req_pad_mm:.2f}} mm",
        ))

    moding_safe = rec_wp_w[1] < lambda_half_mm
    checks.append((
        "Wave-Port Width Rule",
        "PASS" if moding_safe else "WARN",
        f"Target W_port = {{rec_wp_w[0]:.2f}}..{{rec_wp_w[1]:.2f}} mm (6..10 x W_line={{w_line_mm:.2f}} mm; < lambda/2={{lambda_half_mm:.1f}} mm)",
    ))
    checks.append((
        "Wave-Port Height Rule",
        "INFO",
        f"Target H_port = {{rec_wp_h[0]:.2f}}..{{rec_wp_h[1]:.2f}} mm (5..8 x h={{h_sub_mm:.3f}} mm) with +Z integration line",
    ))
    return checks


def inspect_live_hfss_project(project_path: Path, aedt_version: str = TARGET_AEDT_VERSION) -> list[tuple[str, str, str]]:
    """Optionally open an existing .aedt project in non-graphical mode and audit boundaries/ports/setups."""
    results: list[tuple[str, str, str]] = []
    if not project_path.is_file():
        return [("Live HFSS Project", "FAIL", f"Project file not found: {{project_path}}")]

    try:
        from ansys.aedt.core import Hfss  # type: ignore
    except ImportError:
        try:
            from pyaedt import Hfss  # type: ignore
        except ImportError:
            return [("Live HFSS Project", "FAIL", "ansys.aedt.core (or pyaedt) not installed; cannot open .aedt project")]

    hfss = Hfss(
        project=str(project_path),
        version=aedt_version,
        non_graphical=True,
        new_desktop=True,
    )
    try:
        excitations = list(hfss.excitation_names)
        boundaries = [b.name for b in hfss.boundaries]
        setups = list(hfss.setup_names)
        results.append(("HFSS Excitations", "PASS" if excitations else "FAIL", f"{{len(excitations)}} found: {{excitations}}"))
        results.append(("HFSS Boundaries", "PASS" if boundaries else "WARN", f"{{len(boundaries)}} found: {{boundaries[:6]}}"))
        results.append(("HFSS Setups", "PASS" if setups else "FAIL", f"{{len(setups)}} found: {{setups}}"))

        for setup in hfss.setups:
            delta_s = float(setup.props.get("MaxDeltaS", 0.02))
            status = "PASS" if delta_s <= 0.01 else "WARN"
            results.append((f"Setup {{setup.name}} MaxDeltaS", status, f"MaxDeltaS={{delta_s}} (recommended <= 0.01)"))
    finally:
        hfss.release_desktop(close_projects=True, close_desktop=True)
    return results


def print_report(rows: list[tuple[str, str, str]]) -> None:
    print("=" * 84)
    print(f"PYAEDT SETUP & TROUBLESHOOTING DIAGNOSTIC REPORT (Target AEDT {{TARGET_AEDT_VERSION}})")
    print("=" * 84)
    for check, status, detail in rows:
        print(f"[{{status:4s}}] {{check:26s}} | {{detail}}")
    print("=" * 84)


def main() -> None:
    parser = argparse.ArgumentParser(description="PyAEDT Setup & HFSS Pre-Solve Diagnostic Wizard")
    parser.add_argument("--project", type=Path, default=None, help="Optional .aedt project to inspect live")
    parser.add_argument("--airbox-pad-mm", type=float, default=None, help="Actual airbox padding in mm to validate")
    parser.add_argument("--aedt-version", type=str, default=TARGET_AEDT_VERSION, help="AEDT version (e.g. 2024.2)")
    args = parser.parse_args()

    rows = check_environment()
    rows.extend(validate_geometry_rules(airbox_pad_mm=args.airbox_pad_mm))
    if args.project is not None:
        rows.extend(inspect_live_hfss_project(args.project, aedt_version=args.aedt_version))
    print_report(rows)


if __name__ == "__main__":
    main()
'''

        ast.parse(script_code, filename=artifact_filename)

        checklist = [
            f"Step 1 — AEDT License & Version Check: Verify Python >= 3.10, `ansys-aedt-core` (or `pyaedt` fallback), `ANSYSEM_ROOT*`, and `ANSYSLMD_LICENSE_FILE` reachability for AEDT {aedt_version}.",
            f"Step 2 — Port Aperture & De-Embedding: Size microstrip Wave Ports to {waveport_w_min:.2f}–{waveport_w_max:.2f} mm x {waveport_h_min:.2f}–{waveport_h_max:.2f} mm (or ensure Lumped Port sheets bridge ground z=0 to trace z=h with +Z integration line) and enable de-embedding.",
            f"Step 3 — Radiation Airbox Margin: Enforce Radiation/FE-BI padding >= lambda_max/4 = {min_airbox_pad_mm:.2f} mm at f_min = {f_min_ghz:.3f} GHz on all 6 faces.",
            "Step 4 — Adaptive Mesh Delta-S Convergence: Set DrivenModal `MaxDeltaS <= 0.01` with `MinimumConvergedPasses >= 2` and inspect Port Field Display before sweeping.",
            "Step 5 — Passivity & Causality Check: Confirm `|S11| <= 0 dB` and singular values `<= 1.0` across the entire Interpolating sweep.",
            f"Step 6 — Error Recovery (if `|S11| > 0 dB` or non-convergence): Lower `MaxDeltaS` to `0.005`, narrow wave port width below lambda_g/2, cap internal wave ports with PEC, kill stale `ansysedt.exe` on `GrpcError`, and verify `release_desktop()` runs in `finally`.",
        ]

        thinking_summary = (
            f"Prepared PyAEDT setup, license, and HFSS pre-solve validator targeting AEDT {aedt_version} at "
            f"f0={freq_ghz} GHz (f_min={f_min_ghz} GHz -> min airbox pad {min_airbox_pad_mm} mm, "
            f"{sub_name} h={h_mm} mm -> W_50={w50_mm} mm, WavePort {waveport_w_min}-{waveport_w_max} mm). "
            f"Validated generated diagnostic script with ast.parse()."
        )

        markdown = (
            f"## {title}\n\n"
            f"### Pre-Solve Geometry & Environment Targets\n"
            f"| Check Category | Target Specification | Computed Rule ({freq_ghz} GHz, {sub_name}) |\n"
            f"|---|---|---|\n"
            f"| AEDT / PyAEDT Target | `ansys-aedt-core` + AEDT `{aedt_version}` | Non-graphical gRPC/COM session audit |\n"
            f"| Radiation Airbox Margin | $\\ge \\lambda_{{\\max}} / 4$ at $f_{{\\min}} = {f_min_ghz}\\text{{ GHz}}$ | `>= {min_airbox_pad_mm} mm` on all 6 faces |\n"
            f"| Microstrip 50-Ohm Width | Hammerstad-Jensen ($\\varepsilon_r={er}, h={h_mm}\\text{{ mm}}$) | `W_50 = {w50_mm} mm` |\n"
            f"| Wave-Port Aperture | $6\\text{{--}}10 W_{{50}} \\times 5\\text{{--}}8 h$ | `{waveport_w_min}–{waveport_w_max} mm × {waveport_h_min}–{waveport_h_max} mm` |\n"
            f"| Adaptive Mesh Target | DrivenModal `MaxDeltaS <= 0.01` | Min 3 passes, $\\ge 2$ consecutive converged |\n\n"
            f"### Common PyAEDT / HFSS Failure Triage\n"
            f"| Symptom | Root Cause | Fix |\n"
            f"|---|---|---|\n"
            f"| `GrpcError` / Desktop hang | Stale `ansysedt.exe` process or mismatched AEDT version | Terminate orphaned `ansysedt.exe`, pass explicit `version=\"{aedt_version}\"` and `new_desktop=True` |\n"
            f"| Wave port touches Radiation box | Open exterior face with no PEC backing | Place wave port flush on the outer airbox wall OR add a PEC cap behind an internal wave port |\n"
            f"| Non-physical $|S_{{11}}| > 0\\text{{ dB}}$ | Interpolating sweep under-converged or port moding | Reduce `MaxDeltaS` to `0.005`, narrow wave port below $\\lambda_g/2$, verify integration line |\n"
            f"| Boolean subtract failure | Coplanar overlapping sheet tolerance | Slightly overshoot tool solid in Z or use 2D sheet subtract on identical Z plane |\n\n"
            f"```python\n{script_code}\n```\n"
        )

        parameters: Dict[str, Any] = {
            "aedt_version": aedt_version,
            "f0_ghz": freq_ghz,
            "f_min_ghz": f_min_ghz,
            "substrate": sub_name,
            "er": er,
            "h_mm": h_mm,
            "w50_mm": w50_mm,
            "min_airbox_pad_mm": min_airbox_pad_mm,
            "waveport_w_range_mm": [waveport_w_min, waveport_w_max],
            "waveport_h_range_mm": [waveport_h_min, waveport_h_max],
        }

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


# ==============================================================================
# Skill 4: Touchstone .s2p/.s4p Post-Processor
# ==============================================================================

class TouchstonePostProcessorSkill(BaseRFSkill):
    """Generates an AST-validated batch .s1p/.s2p/.s4p S-parameter, VSWR, ECC & DG post-processing script."""

    metadata = SkillMetadata(
        id="touchstone_postproc",
        name="Touchstone .s2p/.s4p Post-Processor",
        category="VNA & S-Parameter Analysis",
        tier_required="rf_pro",
        description=(
            "Generates a standalone Python batch post-processor for .s1p/.s2p/.s4p Touchstone "
            "files computing |S11|, VSWR, -10 dB BW, multi-port isolations (S21/S31/S41), "
            "N-port S-parameter ECC, Diversity Gain, and Obsidian-Gold Matplotlib plots."
        ),
        downloadable_ext=".py",
    )

    _KEYWORDS: Tuple[Tuple[str, float], ...] = (
        ("touchstone", 6.5),
        (".s4p", 6.5),
        (".s2p", 6.0),
        (".s1p", 5.5),
        ("s4p", 5.5),
        ("s2p", 5.0),
        ("post-process", 5.5),
        ("postprocess", 5.5),
        ("post-processor", 6.0),
        ("diversity gain", 5.5),
        ("ecc", 4.5),
        ("scikit-rf", 5.5),
        ("skrf", 5.5),
        ("s-parameter", 3.5),
        ("vna export", 4.5),
        ("4-port", 4.0),
        ("4 port", 4.0),
        ("batch", 2.5),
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
        freq_ghz = _extract_freq_ghz(query, params=params, default=3.5)
        q = query.lower()
        n_ports = int((params or {}).get("n_ports", 0))
        if n_ports not in (1, 2, 4):
            if ".s4p" in q or "s4p" in q or "4-port" in q or "4 port" in q:
                n_ports = 4
            elif ".s1p" in q or "s1p" in q or "1-port" in q:
                n_ports = 1
            else:
                n_ports = 2 if (".s2p" in q or "s2p" in q or "2-port" in q) else 4

        z0_ohm = max(1.0, float((params or {}).get("z0_ohm", 50.0)))
        freq_tag = f"{freq_ghz:.2f}".rstrip("0").rstrip(".").replace(".", "p")
        artifact_filename = f"touchstone_s{n_ports}p_postproc_{freq_tag}ghz.py"
        title = f"Touchstone .s{n_ports}p Multi-Port Post-Processor ({freq_ghz} GHz, ECC & DG)"

        script_code = f'''#!/usr/bin/env python3
"""Multi-Port Touchstone (.s1p/.s2p/.s4p) Batch Post-Processor (Obsidian & Gold).

Generated by RF Studio Pro (`touchstone_postproc` skill).
- Uses `scikit-rf` (`skrf.Network`) when installed, with a built-in pure-Python
  Touchstone v1.0 parser fallback (supports RI/MA/DB and arbitrary line wrapping).
- Computes f0, min |S11|, VSWR, -10 dB BW, |S21|/|S31|/|S41| isolations, N-port ECC,
  Diversity Gain (DG = 10*sqrt(1 - ECC^2) dB), and singular-value passivity check.
- Exports Obsidian & Gold PNG plots and a batch CSV summary (`touchstone_kpi_summary.csv`).
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np

DEFAULT_Z0_OHM = {z0_ohm}
TARGET_F0_GHZ = {freq_ghz}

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
    "spec": "#F87171",
}}

_FREQ_SCALE = {{"HZ": 1e-9, "KHZ": 1e-6, "MHZ": 1e-3, "GHZ": 1.0}}


def _pair_to_complex(v1: float, v2: float, fmt: str) -> complex:
    if fmt == "RI":
        return complex(v1, v2)
    if fmt == "MA":
        rad = math.radians(v2)
        return complex(v1 * math.cos(rad), v1 * math.sin(rad))
    mag = 10.0 ** (v1 / 20.0)
    rad = math.radians(v2)
    return complex(mag * math.cos(rad), mag * math.sin(rad))


def load_touchstone_arrays(path: Path) -> tuple[np.ndarray, np.ndarray, float]:
    """Load (freqs_ghz, s_matrix[N_freq, N, N], z0_ohm) via scikit-rf or pure-Python fallback."""
    try:
        import skrf as rf  # type: ignore

        ntw = rf.Network(str(path))
        z0 = float(np.real(ntw.z0[0, 0])) if ntw.z0.ndim == 2 else DEFAULT_Z0_OHM
        return np.asarray(ntw.f / 1e9, dtype=float), np.asarray(ntw.s, dtype=complex), z0
    except Exception:
        pass

    ext = path.suffix.lower()
    n_ports = 4 if ext == ".s4p" else (2 if ext == ".s2p" else 1)
    tokens_per_rec = 1 + 2 * n_ports * n_ports
    freq_scale, fmt, z0 = 1.0, "MA", DEFAULT_Z0_OHM
    tokens: list[float] = []

    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        clean = raw.split("!", 1)[0].strip()
        if not clean or clean.startswith("["):
            continue
        if clean.startswith("#"):
            parts = clean[1:].upper().split()
            for idx, tok in enumerate(parts):
                if tok in _FREQ_SCALE:
                    freq_scale = _FREQ_SCALE[tok]
                elif tok in ("RI", "MA", "DB"):
                    fmt = tok
                elif tok == "R" and idx + 1 < len(parts):
                    z0 = float(parts[idx + 1])
            continue
        tokens.extend(float(t) for t in clean.split())

    if any(not math.isfinite(t) for t in tokens):
        raise ValueError(f"Non-finite numeric token found in {{path}}")

    n_freq = len(tokens) // tokens_per_rec
    freqs = np.zeros(n_freq, dtype=float)
    s_mat = np.zeros((n_freq, n_ports, n_ports), dtype=complex)

    for k in range(n_freq):
        chunk = tokens[k * tokens_per_rec : (k + 1) * tokens_per_rec]
        freqs[k] = chunk[0] * freq_scale
        if freqs[k] <= 0.0:
            raise ValueError(f"Touchstone frequency must be > 0, got {{freqs[k]}} GHz")
        if n_ports == 1:
            s_mat[k, 0, 0] = _pair_to_complex(chunk[1], chunk[2], fmt)
        elif n_ports == 2:
            s_mat[k, 0, 0] = _pair_to_complex(chunk[1], chunk[2], fmt)
            s_mat[k, 1, 0] = _pair_to_complex(chunk[3], chunk[4], fmt)
            s_mat[k, 0, 1] = _pair_to_complex(chunk[5], chunk[6], fmt)
            s_mat[k, 1, 1] = _pair_to_complex(chunk[7], chunk[8], fmt)
        else:
            off = 1
            for r in range(4):
                for c in range(4):
                    s_mat[k, r, c] = _pair_to_complex(chunk[off], chunk[off + 1], fmt)
                    off += 2

    order = np.argsort(freqs)
    return freqs[order], s_mat[order], z0


def compute_ecc_dg(s_mat: np.ndarray, i: int, j: int) -> tuple[np.ndarray, np.ndarray]:
    """General N-port S-parameter ECC and Diversity Gain (dB) between ports i and j."""
    num = np.abs(np.sum(np.conj(s_mat[:, :, i]) * s_mat[:, :, j], axis=1)) ** 2
    d_i = 1.0 - np.sum(np.abs(s_mat[:, :, i]) ** 2, axis=1)
    d_j = 1.0 - np.sum(np.abs(s_mat[:, :, j]) ** 2, axis=1)
    denom = d_i * d_j
    valid = (d_i > 1e-12) & (d_j > 1e-12) & (denom > 1e-12)
    ecc = np.where(valid, num / np.where(valid, denom, 1.0), 1.0)
    ecc = np.clip(ecc, 0.0, 1.0)
    dg_db = 10.0 * np.sqrt(np.maximum(0.0, 1.0 - ecc ** 2))
    return ecc, dg_db


def compute_bw_10db_mhz(freqs_ghz: np.ndarray, s11_db: np.ndarray, idx0: int) -> float:
    if s11_db[idx0] > -10.0 or len(freqs_ghz) < 2:
        return 0.0
    f_lo, f_hi = float(freqs_ghz[0]), float(freqs_ghz[-1])
    for i in range(idx0, 0, -1):
        if s11_db[i - 1] > -10.0:
            frac = (-10.0 - s11_db[i - 1]) / max(abs(s11_db[i] - s11_db[i - 1]), 1e-12)
            f_lo = float(freqs_ghz[i - 1] + abs(frac) * (freqs_ghz[i] - freqs_ghz[i - 1]))
            break
    for i in range(idx0, len(freqs_ghz) - 1):
        if s11_db[i + 1] > -10.0:
            frac = (-10.0 - s11_db[i]) / max(abs(s11_db[i + 1] - s11_db[i]), 1e-12)
            f_hi = float(freqs_ghz[i] + abs(frac) * (freqs_ghz[i + 1] - freqs_ghz[i]))
            break
    return max(0.0, (f_hi - f_lo) * 1000.0)


def analyze_file(path: Path, out_dir: Path | None = None, show: bool = False) -> dict[str, Any]:
    freqs, s_mat, z0 = load_touchstone_arrays(path)
    n_ports = int(s_mat.shape[1])
    s11_mag = np.abs(s_mat[:, 0, 0])
    s11_db = 20.0 * np.log10(np.maximum(s11_mag, 1e-9))
    vswr = np.where(s11_mag < 1.0 - 1e-6, (1.0 + s11_mag) / (1.0 - s11_mag), 99.99)
    idx0 = int(np.argmin(s11_db))

    # Passivity check via maximum singular value across frequency
    max_sv = max(float(np.linalg.svd(s_mat[k], compute_uv=False)[0]) for k in range(len(freqs)))

    row: dict[str, Any] = {{
        "filename": path.name,
        "n_ports": n_ports,
        "z0_ohm": round(z0, 2),
        "f0_ghz": round(float(freqs[idx0]), 4),
        "min_s11_db": round(float(s11_db[idx0]), 3),
        "vswr_f0": round(float(vswr[idx0]), 3),
        "bw_10db_mhz": round(compute_bw_10db_mhz(freqs, s11_db, idx0), 2),
        "iso_21_db": None,
        "iso_31_db": None,
        "iso_41_db": None,
        "max_ecc_f0": None,
        "min_dg_db_f0": None,
        "passive": bool(max_sv <= 1.001),
    }}

    ecc_curves: dict[str, np.ndarray] = {{}}
    dg_curves: dict[str, np.ndarray] = {{}}
    if n_ports >= 2:
        s21_db = 20.0 * np.log10(np.maximum(np.abs(s_mat[:, 1, 0]), 1e-9))
        row["iso_21_db"] = round(float(-s21_db[idx0]), 2)
        ecc12, dg12 = compute_ecc_dg(s_mat, 0, 1)
        ecc_curves["1-2"] = ecc12
        dg_curves["1-2"] = dg12
    if n_ports >= 4:
        s31_db = 20.0 * np.log10(np.maximum(np.abs(s_mat[:, 2, 0]), 1e-9))
        s41_db = 20.0 * np.log10(np.maximum(np.abs(s_mat[:, 3, 0]), 1e-9))
        row["iso_31_db"] = round(float(-s31_db[idx0]), 2)
        row["iso_41_db"] = round(float(-s41_db[idx0]), 2)
        ecc13, dg13 = compute_ecc_dg(s_mat, 0, 2)
        ecc14, dg14 = compute_ecc_dg(s_mat, 0, 3)
        ecc_curves["1-3"] = ecc13
        dg_curves["1-3"] = dg13
        ecc_curves["1-4"] = ecc14
        dg_curves["1-4"] = dg14

    if ecc_curves:
        row["max_ecc_f0"] = round(max(float(arr[idx0]) for arr in ecc_curves.values()), 5)
        row["min_dg_db_f0"] = round(min(float(arr[idx0]) for arr in dg_curves.values()), 4)

    # Plot Obsidian & Gold dashboard
    fig, axes = plt.subplots(2 if n_ports >= 2 else 1, 2, figsize=(12.5, 7.6 if n_ports >= 2 else 4.2), dpi=150)
    axes_flat = np.atleast_1d(axes).ravel()
    fig.patch.set_facecolor(PALETTE["canvas"])
    for ax in axes_flat:
        ax.set_facecolor(PALETTE["panel"])
        ax.tick_params(colors=PALETTE["muted"], labelsize=9)
        ax.xaxis.label.set_color(PALETTE["text"])
        ax.yaxis.label.set_color(PALETTE["text"])
        ax.title.set_color(PALETTE["text"])
        for sp in ax.spines.values():
            sp.set_color(PALETTE["border"])
        ax.grid(True, color=PALETTE["border"], linestyle=":", alpha=0.8)

    pt_marker = "o" if len(freqs) == 1 else None
    axes_flat[0].plot(freqs, s11_db, color=PALETTE["s11"], lw=2.0, marker=pt_marker, markersize=5, label="|S11| (dB)")
    axes_flat[0].axhline(-10.0, color=PALETTE["spec"], ls=":", lw=1.0)
    axes_flat[0].set_title(f"{{path.name}} — Return Loss |S11|")
    axes_flat[0].set_xlabel("Frequency (GHz)")
    axes_flat[0].set_ylabel("|S11| (dB)")

    axes_flat[1].plot(freqs, np.clip(vswr, 1.0, 10.0), color=PALETTE["s11"], lw=2.0, marker=pt_marker, markersize=5, label="VSWR")
    axes_flat[1].axhline(2.0, color=PALETTE["spec"], ls=":", lw=1.0)
    axes_flat[1].set_title("VSWR (:1)")
    axes_flat[1].set_xlabel("Frequency (GHz)")
    axes_flat[1].set_ylabel("VSWR")

    if n_ports >= 2 and len(axes_flat) >= 4:
        axes_flat[2].plot(freqs, 20.0 * np.log10(np.maximum(np.abs(s_mat[:, 1, 0]), 1e-9)), color=PALETTE["s21"], lw=2.0, marker=pt_marker, markersize=5, label="|S21|")
        if n_ports >= 4:
            axes_flat[2].plot(freqs, 20.0 * np.log10(np.maximum(np.abs(s_mat[:, 2, 0]), 1e-9)), color=PALETTE["s31"], lw=1.8, marker=pt_marker, markersize=4, label="|S31|")
            axes_flat[2].plot(freqs, 20.0 * np.log10(np.maximum(np.abs(s_mat[:, 3, 0]), 1e-9)), color=PALETTE["s41"], lw=1.8, marker=pt_marker, markersize=4, label="|S41|")
        axes_flat[2].axhline(-15.0, color=PALETTE["spec"], ls=":", lw=1.0)
        axes_flat[2].set_title("Port-to-Port Coupling |Sij| (dB)")
        axes_flat[2].set_xlabel("Frequency (GHz)")
        axes_flat[2].set_ylabel("Coupling (dB)")
        leg_iso = axes_flat[2].legend(facecolor=PALETTE["canvas"], edgecolor=PALETTE["border"], fontsize=8.5)
        for t in leg_iso.get_texts():
            t.set_color(PALETTE["text"])

        pair_colors = {{"1-2": PALETTE["s21"], "1-3": PALETTE["s31"], "1-4": PALETTE["s41"]}}
        for pair_label, arr in ecc_curves.items():
            axes_flat[3].plot(freqs, arr, color=pair_colors.get(pair_label, PALETTE["s21"]), lw=1.9, marker=pt_marker, markersize=4, label=f"ECC ({{pair_label}})")
        axes_flat[3].set_title("MIMO ECC & Diversity Gain")
        axes_flat[3].set_xlabel("Frequency (GHz)")
        axes_flat[3].set_ylabel("ECC")
        leg_ecc = axes_flat[3].legend(facecolor=PALETTE["canvas"], edgecolor=PALETTE["border"], fontsize=8.5)
        for t in leg_ecc.get_texts():
            t.set_color(PALETTE["text"])

    fig.tight_layout()
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(out_dir / f"{{path.stem}}_rf_plot.png"), dpi=180, facecolor=PALETTE["canvas"])
    if show:
        plt.show()
    else:
        plt.close(fig)
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch Touchstone .s1p/.s2p/.s4p Post-Processor")
    parser.add_argument("--input", type=Path, required=True, help="Touchstone file or directory of .s1p/.s2p/.s4p files")
    parser.add_argument("--out-dir", type=Path, default=Path("rf_postproc_out"), help="Output directory for PNGs & CSV")
    parser.add_argument("--show", action="store_true", help="Display interactive Matplotlib windows")
    args = parser.parse_args()

    if args.input.is_dir():
        files = sorted(
            p for p in args.input.iterdir() if p.suffix.lower() in (".s1p", ".s2p", ".s4p")
        )
    else:
        files = [args.input]

    if not files:
        raise SystemExit(f"No .s1p/.s2p/.s4p files found under {{args.input}}")

    summary_rows = [analyze_file(f, out_dir=args.out_dir, show=args.show) for f in files]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.out_dir / "touchstone_kpi_summary.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    for r in summary_rows:
        print(
            f"{{r['filename']}} ({{r['n_ports']}}P): f0={{r['f0_ghz']}} GHz, S11={{r['min_s11_db']}} dB, "
            f"BW={{r['bw_10db_mhz']}} MHz, Iso21={{r['iso_21_db']}} dB, maxECC={{r['max_ecc_f0']}}, "
            f"minDG={{r['min_dg_db_f0']}} dB, passive={{r['passive']}}"
        )
    print(f"Exported CSV KPI table -> {{csv_path}}")


if __name__ == "__main__":
    main()
'''

        ast.parse(script_code, filename=artifact_filename)

        checklist = [
            "Step 1 — VNA Calibration & Reference Plane: Confirm full N-port SOLT/ECal across the exact sweep range (terminate unused ports with precision 50-ohm loads for 4-port arrays on 2-port VNAs).",
            "Step 2 — Touchstone Format & Ordering Audit: Verify the `#` option line (`Hz/kHz/MHz/GHz`, `RI/MA/DB`, `R Z0`) and row-major S-matrix ordering for `.s4p` exports.",
            "Step 3 — Passivity & Reciprocity Check: Verify `max singular value <= 1.0` (`passive=True`) and `|Sij - Sji| < -40 dB` before interpreting S-parameter ECC.",
            "Step 4 — MIMO KPI Verification: Confirm worst port isolation >= 15–20 dB, S-parameter ECC < 0.05 (5G n78 target), and Diversity Gain > 9.95 dB across the -10 dB operating band.",
            "Step 5 — Error Recovery (if `passive=False`, `|S11| > 0 dB`, or `ECC > 0.5`): Re-run VNA calibration / tighten HFSS `MaxDeltaS` to `0.005`, cross-check against 3D far-field ECC if radiation efficiency < 75%, and apply DGS/neutralization decoupling.",
        ]

        thinking_summary = (
            f"Generated AST-validated {n_ports}-port Touchstone batch post-processing script targeting {freq_ghz} GHz "
            f"(Z0={z0_ohm} Ohm) with scikit-rf + pure-Python fallback, vectorized N-port ECC & Diversity Gain, "
            f"Obsidian & Gold plotting, and CSV KPI summary export."
        )

        markdown = (
            f"## {title}\n\n"
            f"### Multi-Port MIMO Formulations Implemented\n"
            f"- **General $N$-Port S-Parameter ECC** (ports $i, j$):\n"
            f"  $$\\rho_{{e,ij}} = \\frac{{\\left|\\sum_{{k=1}}^{{N}} S_{{ki}}^* S_{{kj}}\\right|^2}}"
            f"{{\\left(1 - \\sum_{{k=1}}^{{N}} |S_{{ki}}|^2\\right)\\left(1 - \\sum_{{k=1}}^{{N}} |S_{{kj}}|^2\\right)}}$$\n"
            f"- **Diversity Gain (DG)**:\n"
            f"  $$\\text{{DG}}_{{ij}} = 10\\sqrt{{1 - \\rho_{{e,ij}}^2}}\\ \\text{{(dB)}}$$\n"
            f"- **Obsidian & Gold Palette**: `#09090B` canvas, `#F5C518` ($S_{{11}}$), `#22D3EE` ($S_{{21}}$), "
            f"`#34D399` ($S_{{31}}$), `#A78BFA` ($S_{{41}}$).\n\n"
            f"### CLI Usage\n"
            f"```bash\n"
            f"python {artifact_filename} --input 07_rf_analyzer/samples/mimo_4port_3p5ghz.s4p --out-dir rf_postproc_out\n"
            f"```\n\n"
            f"```python\n{script_code}\n```\n"
        )

        parameters: Dict[str, Any] = {
            "n_ports": n_ports,
            "f0_ghz": freq_ghz,
            "z0_ohm": z0_ohm,
            "palette": {"s11": "#F5C518", "s21": "#22D3EE", "s31": "#34D399", "s41": "#A78BFA"},
        }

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


# ==============================================================================
# Skill 5: Smith Chart L-Match & Stub Automator
# ==============================================================================

class SmithLMatchStubSkill(BaseRFSkill):
    """Synthesizes analytical L-section + single open/short microstrip stub matchers with AST-validated Python."""

    metadata = SkillMetadata(
        id="smith_lmatch_stub",
        name="Smith Chart L-Match & Stub Automator",
        category="Impedance Matching & Tuning",
        tier_required="rf_pro",
        description=(
            "Extracts target frequency and complex load impedance R_L + jX_L, analytically "
            "synthesizes lumped L-section networks and single open/short-circuit microstrip "
            "stubs in wavelengths and mm, and emits an AST-validated Python Smith Chart script."
        ),
        downloadable_ext=".py",
    )

    _KEYWORDS: Tuple[Tuple[str, float], ...] = (
        ("smith chart", 6.5),
        ("l-match", 6.5),
        ("l match", 6.0),
        ("l-section", 6.0),
        ("single stub", 6.5),
        ("open stub", 6.0),
        ("short stub", 6.0),
        ("microstrip stub", 6.0),
        ("stub match", 6.0),
        ("stub", 5.0),
        ("impedance matching", 5.5),
        ("matching network", 5.5),
        ("smith", 4.5),
        ("quarter-wave", 3.5),
        ("conjugate match", 4.0),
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
        freq_ghz = _extract_freq_ghz(query, params=params, default=2.45)
        z0_ohm = max(1.0, float((params or {}).get("z0_ohm", 50.0)))
        r_load, x_load = _extract_load_impedance(query, params=params, default_r=28.0, default_x=18.0)
        sub_name, er, h_mm = _extract_er_and_h(query, params=params)
        w50_mm, eps_eff = _microstrip_50ohm_eps_eff(er, h_mm, z0=z0_ohm)

        lambda0_mm = (C0_M_S / (freq_ghz * 1e9)) * 1000.0
        lambda_g_mm = round(lambda0_mm / math.sqrt(eps_eff), 3)

        z_load = complex(r_load, x_load)
        gamma_raw = (z_load - z0_ohm) / (z_load + z0_ohm)
        raw_s11_db = round(20.0 * math.log10(max(abs(gamma_raw), 1e-9)), 2)
        raw_vswr = round((1.0 + abs(gamma_raw)) / max(1.0 - abs(gamma_raw), 1e-6), 2)

        lmatch_sols = _synthesize_lmatch_candidates(r_load, x_load, freq_ghz, z0_ohm)
        stub_sols = _synthesize_single_shunt_stubs(r_load, x_load, z0_ohm, lambda_g_mm)

        best_lm = lmatch_sols[0] if lmatch_sols else None
        primary_stub = stub_sols[0]

        freq_tag = f"{freq_ghz:.2f}".rstrip("0").rstrip(".").replace(".", "p")
        artifact_filename = f"smith_lmatch_stub_{freq_tag}ghz.py"
        sign_x = "+" if x_load >= 0.0 else "-"
        title = f"Smith Chart L-Match & Microstrip Stub Automator ({r_load:.1f} {sign_x} j{abs(x_load):.1f} Ω @ {freq_ghz} GHz)"

        script_code = f'''#!/usr/bin/env python3
"""Smith Chart L-Section & Single Microstrip Stub Matching Automator.

Generated by RF Studio Pro (`smith_lmatch_stub` skill).
- Target Load : Z_L = {r_load:.3f} {sign_x} j{abs(x_load):.3f} Ohm -> Z0 = {z0_ohm:.1f} Ohm at f0 = {freq_ghz} GHz
- Substrate   : {sub_name} (er = {er}, h = {h_mm} mm, W_50 = {w50_mm} mm, eps_eff = {eps_eff}, lambda_g = {lambda_g_mm} mm)
- Synthesizes : Lumped L-section (LP/HP) + Open-Circuit & Short-Circuit Shunt Microstrip Stubs
- Plots       : Obsidian & Gold Smith Chart + Broadband |S11| comparison across 0.75*f0 .. 1.25*f0
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np

C0_M_S = 299_792_458.0
F0_GHZ = {freq_ghz}
Z0_OHM = {z0_ohm}
Z_LOAD = complex({r_load}, {x_load})
EPS_EFF = {eps_eff}
LAMBDA_G_MM = {lambda_g_mm}

PALETTE = {{
    "canvas": "#09090B",
    "panel": "#111216",
    "border": "#262830",
    "text": "#F4F4F6",
    "muted": "#9CA3AF",
    "raw": "#F5C518",
    "lmatch": "#34D399",
    "open_stub": "#22D3EE",
    "short_stub": "#A78BFA",
    "spec": "#F87171",
}}


def z_to_gamma(z: complex, z0: float = Z0_OHM) -> complex:
    return (z - z0) / (z + z0)


def gamma_to_db(g: complex) -> float:
    return 20.0 * math.log10(max(abs(g), 1e-12))


def solve_l_match(z_load: complex, f0_ghz: float = F0_GHZ, z0: float = Z0_OHM) -> dict[str, Any]:
    """Synthesize primary LC L-section matching network at f0 (returns direct if already matched)."""
    r_l, x_l = max(1e-3, z_load.real), z_load.imag
    omega0 = 2.0 * math.pi * f0_ghz * 1e9
    y_l = 1.0 / complex(r_l, x_l)
    g_l, b_l = y_l.real, y_l.imag
    cands: list[dict[str, Any]] = []

    if g_l < (1.0 / z0) - 1e-9:
        b_mag = math.sqrt(max(0.0, g_l * ((1.0 / z0) - g_l)))
        for sgn in (+1.0, -1.0):
            b_tot = sgn * b_mag
            b_shunt = b_tot - b_l
            x_series = z0 * (b_tot / g_l)
            if abs(b_shunt) < 1e-12 or abs(x_series) < 1e-12:
                continue
            cands.append({{"placement": "shunt_load", "b_shunt": b_shunt, "x_series": x_series}})
    if r_l < z0 - 1e-9:
        x_mag = math.sqrt(max(0.0, r_l * (z0 - r_l)))
        for sgn in (+1.0, -1.0):
            x_tot = sgn * x_mag
            x_series = x_tot - x_l
            b_shunt = x_tot / (r_l * z0)
            if abs(b_shunt) < 1e-12 or abs(x_series) < 1e-12:
                continue
            cands.append({{"placement": "series_load", "x_series": x_series, "b_shunt": b_shunt}})

    if not cands:
        return {{
            "placement": "direct",
            "series_type": "NONE",
            "series_si": 0.0,
            "shunt_type": "NONE",
            "shunt_si": 0.0,
            "is_lp": True,
        }}

    for c in cands:
        xs, bs = c["x_series"], c["b_shunt"]
        c["series_type"] = "L" if xs >= 0.0 else "C"
        c["series_si"] = (xs / omega0) if xs >= 0.0 else (-1.0 / (omega0 * xs))
        c["shunt_type"] = "C" if bs >= 0.0 else "L"
        c["shunt_si"] = (bs / omega0) if bs >= 0.0 else (-1.0 / (omega0 * bs))
        c["is_lp"] = c["series_type"] == "L" and c["shunt_type"] == "C"

    cands.sort(key=lambda d: (0 if d["series_type"] != d["shunt_type"] else 1, 0 if d["is_lp"] else 1))
    return cands[0]


def cascade_l_match(z_load: complex, freq_ghz: float, net: dict[str, Any]) -> complex:
    if net.get("placement") == "direct":
        return z_load
    omega = 2.0 * math.pi * max(freq_ghz, 1e-9) * 1e9
    zs = complex(0.0, omega * net["series_si"]) if net["series_type"] == "L" else complex(0.0, -1.0 / max(omega * net["series_si"], 1e-18))
    yp = complex(0.0, omega * net["shunt_si"]) if net["shunt_type"] == "C" else complex(0.0, -1.0 / max(omega * net["shunt_si"], 1e-18))
    if net["placement"] == "shunt_load":
        y_mid = (1.0 / z_load) + yp
        return (1.0 / y_mid if abs(y_mid) > 1e-12 else complex(1e6, 0.0)) + zs
    z_mid = z_load + zs
    y_in = (1.0 / z_mid if abs(z_mid) > 1e-12 else complex(1e6, 0.0)) + yp
    return (1.0 / y_in) if abs(y_in) > 1e-12 else complex(1e6, 0.0)


def solve_single_shunt_stub(z_load: complex, z0: float = Z0_OHM) -> dict[str, float]:
    """Synthesize shortest-distance single shunt stub (open & short) in wavelengths at f0."""
    r_l, x_l = z_load.real, z_load.imag
    y0 = 1.0 / z0
    if abs(r_l - z0) < 1e-9:
        roots = [-x_l / (2.0 * z0)]
    else:
        sq = math.sqrt(max(0.0, r_l * (((z0 - r_l) ** 2) + x_l ** 2) / z0))
        roots = [(x_l + sq) / (r_l - z0), (x_l - sq) / (r_l - z0)]

    sols = []
    for t_val in roots:
        d_lam = (math.atan(t_val) / (2.0 * math.pi)) % 0.5
        z_d = z0 * (z_load + complex(0.0, z0 * t_val)) / (z0 + complex(0.0, t_val) * z_load)
        b_stub = -(1.0 / z_d).imag
        l_oc = (math.atan(b_stub / y0) / (2.0 * math.pi)) % 0.5
        l_sc = 0.25 if abs(b_stub) < 1e-12 else ((math.atan(-y0 / b_stub) / (2.0 * math.pi)) % 0.5)
        sols.append({{"d_lambda": d_lam, "l_oc_lambda": l_oc, "l_sc_lambda": l_sc}})
    sols.sort(key=lambda item: item["d_lambda"])
    return sols[0]


def cascade_shunt_stub(z_load: complex, freq_ghz: float, d_lam0: float, l_lam0: float, stub_kind: str, z0: float = Z0_OHM) -> complex:
    ratio = freq_ghz / F0_GHZ
    bd = 2.0 * math.pi * d_lam0 * ratio
    bl = 2.0 * math.pi * l_lam0 * ratio
    td = math.tan(bd)
    z_d = z0 * (z_load + complex(0.0, z0 * td)) / (z0 + complex(0.0, td) * z_load)
    y0 = 1.0 / z0
    if stub_kind == "open":
        y_stub = complex(0.0, y0 * math.tan(bl))
    else:
        t_l = math.tan(bl)
        y_stub = complex(0.0, -y0 / t_l) if abs(t_l) > 1e-9 else complex(0.0, -1e9)
    return 1.0 / ((1.0 / z_d) + y_stub)


def main() -> None:
    parser = argparse.ArgumentParser(description="Smith Chart L-Match & Stub Synthesis Script")
    parser.add_argument("--save", type=Path, default=None, help="Optional PNG output path")
    parser.add_argument("--no-show", action="store_true", help="Skip plt.show()")
    args = parser.parse_args()

    lnet = solve_l_match(Z_LOAD)
    stub = solve_single_shunt_stub(Z_LOAD)
    s_unit = "nH" if lnet["series_type"] == "L" else "pF"
    s_scale = 1e9 if lnet["series_type"] == "L" else 1e12
    p_unit = "pF" if lnet["shunt_type"] == "C" else "nH"
    p_scale = 1e12 if lnet["shunt_type"] == "C" else 1e9

    print("=" * 76)
    print(f"SMITH CHART L-MATCH & STUB SYNTHESIS @ {{F0_GHZ}} GHz (Z_L = {{Z_LOAD.real:.2f}} {{'+' if Z_LOAD.imag >= 0 else '-'}} j{{abs(Z_LOAD.imag):.2f}} Ohm)")
    print("-" * 76)
    if lnet.get("placement") == "direct":
        print("L-Match (direct): Load already matches Z0 (no L/C network required)")
    else:
        print(f"L-Match ({{lnet['placement']}}): Series {{lnet['series_type']}} = {{lnet['series_si']*s_scale:.3f}} {{s_unit}}, Shunt {{lnet['shunt_type']}} = {{lnet['shunt_si']*p_scale:.3f}} {{p_unit}}")
    print(f"Single Shunt Stub (lambda_g = {{LAMBDA_G_MM:.3f}} mm):")
    print(f"  Distance from load d = {{stub['d_lambda']:.4f}} lam_g ({{stub['d_lambda']*LAMBDA_G_MM:.3f}} mm)")
    print(f"  Open-Circuit Stub l  = {{stub['l_oc_lambda']:.4f}} lam_g ({{stub['l_oc_lambda']*LAMBDA_G_MM:.3f}} mm)")
    print(f"  Short-Circuit Stub l = {{stub['l_sc_lambda']:.4f}} lam_g ({{stub['l_sc_lambda']*LAMBDA_G_MM:.3f}} mm)")
    print(f"Verified |S11(f0)| -> L-Match: {{gamma_to_db(z_to_gamma(cascade_l_match(Z_LOAD, F0_GHZ, lnet))):.1f}} dB, "
          f"Open Stub: {{gamma_to_db(z_to_gamma(cascade_shunt_stub(Z_LOAD, F0_GHZ, stub['d_lambda'], stub['l_oc_lambda'], 'open'))):.1f}} dB, "
          f"Short Stub: {{gamma_to_db(z_to_gamma(cascade_shunt_stub(Z_LOAD, F0_GHZ, stub['d_lambda'], stub['l_sc_lambda'], 'short'))):.1f}} dB")
    print("=" * 76)

    freqs = np.linspace(0.75 * F0_GHZ, 1.25 * F0_GHZ, 201)
    s11_raw = [gamma_to_db(z_to_gamma(Z_LOAD)) for _ in freqs]
    s11_lm = [gamma_to_db(z_to_gamma(cascade_l_match(Z_LOAD, float(f), lnet))) for f in freqs]
    s11_oc = [gamma_to_db(z_to_gamma(cascade_shunt_stub(Z_LOAD, float(f), stub["d_lambda"], stub["l_oc_lambda"], "open"))) for f in freqs]
    s11_sc = [gamma_to_db(z_to_gamma(cascade_shunt_stub(Z_LOAD, float(f), stub["d_lambda"], stub["l_sc_lambda"], "short"))) for f in freqs]

    fig, (ax_s, ax_f) = plt.subplots(1, 2, figsize=(12.2, 5.4), dpi=150)
    fig.patch.set_facecolor(PALETTE["canvas"])

    # Left: Smith Chart unit circle + load & matched points
    ax_s.set_facecolor(PALETTE["panel"])
    theta = np.linspace(0.0, 2.0 * np.pi, 360)
    ax_s.plot(np.cos(theta), np.sin(theta), color=PALETTE["muted"], lw=1.3)
    ax_s.axhline(0.0, color=PALETTE["border"], lw=0.8)
    for r in (0.5, 1.0, 2.0):
        cx, rad = r / (1.0 + r), 1.0 / (1.0 + r)
        ax_s.plot(cx + rad * np.cos(theta), rad * np.sin(theta), color=PALETTE["border"], lw=0.7)
    g0 = z_to_gamma(Z_LOAD)
    ax_s.scatter([g0.real], [g0.imag], color=PALETTE["raw"], s=70, zorder=5, label="Load Z_L")
    ax_s.scatter([0.0], [0.0], color=PALETTE["lmatch"], marker="*", s=130, zorder=6, label="Matched 50 Ohm")
    ax_s.set_aspect("equal", "box")
    ax_s.set_xlim(-1.08, 1.08)
    ax_s.set_ylim(-1.08, 1.08)
    ax_s.axis("off")
    ax_s.set_title("Normalized Smith Chart", color=PALETTE["text"], fontweight="bold")
    leg_s = ax_s.legend(facecolor=PALETTE["canvas"], edgecolor=PALETTE["border"], loc="lower center")
    for t in leg_s.get_texts():
        t.set_color(PALETTE["text"])

    # Right: Broadband Return Loss Comparison
    ax_f.set_facecolor(PALETTE["panel"])
    ax_f.plot(freqs, s11_raw, color=PALETTE["raw"], lw=1.8, linestyle=":", label="Unmatched Load")
    ax_f.plot(freqs, s11_lm, color=PALETTE["lmatch"], lw=2.2, label="L-Section Match")
    ax_f.plot(freqs, s11_oc, color=PALETTE["open_stub"], lw=1.9, linestyle="--", label="Open Shunt Stub")
    ax_f.plot(freqs, s11_sc, color=PALETTE["short_stub"], lw=1.9, linestyle="-.", label="Short Shunt Stub")
    ax_f.axhline(-10.0, color=PALETTE["spec"], lw=1.0, linestyle=":", label="-10 dB Spec")
    ax_f.set_ylim(-45.0, 2.0)
    ax_f.set_title(f"Matching Bandwidth Comparison @ {{F0_GHZ}} GHz", color=PALETTE["text"], fontweight="bold")
    ax_f.set_xlabel("Frequency (GHz)", color=PALETTE["text"])
    ax_f.set_ylabel("|S11| (dB)", color=PALETTE["text"])
    ax_f.tick_params(colors=PALETTE["muted"])
    for sp in ax_f.spines.values():
        sp.set_color(PALETTE["border"])
    ax_f.grid(True, color=PALETTE["border"], linestyle=":", alpha=0.8)
    leg_f = ax_f.legend(facecolor=PALETTE["canvas"], edgecolor=PALETTE["border"], fontsize=8.5)
    for t in leg_f.get_texts():
        t.set_color(PALETTE["text"])

    fig.tight_layout()
    if args.save is not None:
        fig.savefig(str(args.save), dpi=180, facecolor=PALETTE["canvas"])
        print(f"Saved Smith & Matching plot -> {{args.save}}")
    if not args.no_show:
        plt.show()
    else:
        plt.close(fig)


if __name__ == "__main__":
    main()
'''

        ast.parse(script_code, filename=artifact_filename)

        # Build Markdown tables
        lm_rows = [
            "| Candidate Topology | Series Element | Shunt Element | Loaded $Q$ |",
            "|---|---|---|---|",
        ]
        if lmatch_sols:
            for cand in lmatch_sols[:4]:
                lm_rows.append(
                    f"| {cand['topology']} | `{cand['series']}` | `{cand['shunt']}` | `{cand['q_factor']:.2f}` |"
                )
        else:
            lm_rows.append(
                f"| Direct {z0_ohm:.0f} Ω Feed (Already Matched) | `None (0 nH)` | `None (0 pF)` | `0.00` |"
            )

        stub_rows = [
            "| Solution | Tap Distance $d$ ($\\lambda_g$ / mm) | Open Stub $l_{{\\text{{oc}}}}$ ($\\lambda_g$ / mm) | Short Stub $l_{{\\text{{sc}}}}$ ($\\lambda_g$ / mm) |",
            "|---|---|---|---|",
        ]
        for idx_s, s_item in enumerate(stub_sols, start=1):
            stub_rows.append(
                f"| Solution {idx_s} | `{s_item['d_lambda']:.4f} λg` (`{s_item['d_mm']:.2f} mm`, `{s_item['d_deg']:.1f}°`) | "
                f"`{s_item['open_stub_lambda']:.4f} λg` (`{s_item['open_stub_mm']:.2f} mm`) | "
                f"`{s_item['short_stub_lambda']:.4f} λg` (`{s_item['short_stub_mm']:.2f} mm`) |"
            )

        checklist = [
            f"Step 1 — VNA Port De-Embedding: Apply VNA Port Extension to the exact feed reference plane to confirm Z_L = {r_load:.1f} {sign_x} j{abs(x_load):.1f} Ω before placing matching parts.",
            f"Step 2 — Topology & SRF Selection: Pick high-Q 0402/0603 RF SMD parts with Self-Resonant Frequency (SRF) > {max(2.5 * freq_ghz, 6.0):.1f} GHz (or direct 50-ohm trace if already matched).",
            "Step 3 — Parasitic & End-Effect Compensation: Model pad shunt capacitance (~0.08–0.15 pF) and via inductance (~0.3–0.5 nH); shorten the open stub "
            f"({primary_stub['open_stub_mm']:.2f} mm on {sub_name}) by ~{0.4 * h_mm:.2f} mm for fringing capacitance and use dual ground vias on the short stub ({primary_stub['short_stub_mm']:.2f} mm).",
            "Step 4 — EM Passivity & Bandwidth Check: Verify `|S11| <= 0 dB` across 0.75*f0..1.25*f0 and confirm -10 dB fractional bandwidth meets target.",
            "Step 5 — Error Recovery (if `|S11| > 0 dB`, detuned f0, or narrow BW): Re-check VNA SOLT cal if `|S11| > 0 dB`, swap LP/HP L-match branch if component values are impractical, or step up to a 2-section / quarter-wave transformer for lower loaded Q.",
        ]

        thinking_summary = (
            f"Extracted load Z_L = {r_load:.2f} {sign_x} j{abs(x_load):.2f} Ohm (raw |S11|={raw_s11_db} dB, "
            f"VSWR={raw_vswr}:1) at f0={freq_ghz} GHz on {sub_name} (eps_eff={eps_eff}, lambda_g={lambda_g_mm} mm). "
            f"Synthesized {len(lmatch_sols)} L-section candidates and {len(stub_sols)} open/short microstrip stub "
            f"solutions (shortest d={primary_stub['d_mm']} mm, l_oc={primary_stub['open_stub_mm']} mm, "
            f"l_sc={primary_stub['short_stub_mm']} mm) and verified generated Python script via ast.parse()."
        )

        lm_table_md = "\n".join(lm_rows)
        stub_table_md = "\n".join(stub_rows)
        markdown = (
            f"## {title}\n\n"
            f"- **Unmatched Load:** $Z_L = {r_load:.2f} {sign_x} j{abs(x_load):.2f}\\ \\Omega$ "
            f"($|S_{{11}}| = {raw_s11_db}\\text{{ dB}}$, VSWR `{raw_vswr}:1` against $Z_0 = {z0_ohm:.0f}\\ \\Omega$)\n"
            f"- **Microstrip Reference ({sub_name}):** $\\varepsilon_r = {er}$, $h = {h_mm}\\text{{ mm}}$, "
            f"$W_{{50}} = {w50_mm}\\text{{ mm}}$, $\\varepsilon_{{\\text{{eff}}}} = {eps_eff}$, $\\lambda_g = {lambda_g_mm}\\text{{ mm}}$\n\n"
            f"### 1. Analytical L-Section Lumped Matching Networks\n"
            f"{lm_table_md}\n\n"
            f"### 2. Single-Stub Shunt Microstrip Solutions\n"
            f"{stub_table_md}\n\n"
            f"```python\n{script_code}\n```\n"
        )

        parameters: Dict[str, Any] = {
            "f0_ghz": freq_ghz,
            "z0_ohm": z0_ohm,
            "r_load_ohm": r_load,
            "x_load_ohm": x_load,
            "raw_s11_db": raw_s11_db,
            "raw_vswr": raw_vswr,
            "substrate": sub_name,
            "er": er,
            "h_mm": h_mm,
            "w50_mm": w50_mm,
            "eps_eff": eps_eff,
            "lambda_g_mm": lambda_g_mm,
            "primary_l_match": best_lm,
            "l_match_candidates": lmatch_sols,
            "stub_solutions": stub_sols,
        }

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
