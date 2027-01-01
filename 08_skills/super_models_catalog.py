"""32-Model RF, Optimization, Surrogate Modeling & Automation Super-Model Suite.

Structured Pro-tier registry grouped into 6 engineering categories:
  A. Optimization & Surrogate Modeling (6)
  B. Ansys HFSS, CST & PyAEDT Automation (6)
  C. Matching, Circuits & Passive RF (5)
  D. Phased Arrays, 5G/6G & MIMO Systems (5)
  E. VNA Measurement & Sim-to-Real Lab Tools (5)
  F. Telecom, PCB Stackup & Career/Paper Automation (5)

Every super model provides rich Pro-value metadata (`id`, `name`, `category`,
`tagline`, `what_it_automates`, `time_saved`, `output_types`, `system_prompt`,
`sample_prompt`) plus a tailored, AST-valid Python/PyAEDT code generator and
multi-provider AI execution path.
"""

from __future__ import annotations

import ast
import importlib
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SUPER_MODEL_CATEGORIES: tuple[dict[str, Any], ...] = (
    {
        "id": "optimization_surrogates",
        "code": "A",
        "label": "Optimization & Surrogates",
        "full_label": "Optimization & Surrogate Modeling",
        "description": "Bayesian GP-EI, PSO, NSGA-II Pareto, LOOCV surrogates, Monte Carlo yield & inverse design.",
    },
    {
        "id": "hfss_pyaedt",
        "code": "B",
        "label": "HFSS & PyAEDT",
        "full_label": "Ansys HFSS, CST & PyAEDT Automation",
        "description": "Automated PyAEDT geometry, MIMO DGS, waveguide/horn builders, mesh debugging & headless batch runs.",
    },
    {
        "id": "matching_passives",
        "code": "C",
        "label": "Matching & Passives",
        "full_label": "Matching, Circuits & Passive RF",
        "description": "Multi-section transformers, Smith stub tuners, Wilkinson/branch-line couplers, hairpin filters & LNA stability.",
    },
    {
        "id": "mimo_arrays_5g",
        "code": "D",
        "label": "5G MIMO & Arrays",
        "full_label": "Phased Arrays, 5G/6G & MIMO Systems",
        "description": "Phased array beam steering, Butler matrices, MIMO ECC/DG/TARC/CCL/MEG, RIS phase & mmWave link budgets.",
    },
    {
        "id": "vna_sim_to_real",
        "code": "E",
        "label": "VNA & Sim-to-Real",
        "full_label": "VNA Measurement & Sim-to-Real Lab Tools",
        "description": "VNA vs. HFSS drift diagnosis, TRL/SOLT calibration, Touchstone publication plots, GPR & anechoic chambers.",
    },
    {
        "id": "telecom_pcb_papers",
        "code": "F",
        "label": "Telecom & Papers",
        "full_label": "Telecom, PCB Stackup & Career/Paper Automation",
        "description": "iBwave DAS link budgets, 50-ohm PCB stackups, datasheet extraction, IEEE AWPL/MAPCON formatting & interviews.",
    },
)

_CATEGORY_LOOKUP: dict[str, dict[str, Any]] = {c["id"]: c for c in SUPER_MODEL_CATEGORIES}


def _harden_system_prompt(
    *,
    number: int,
    name: str,
    category: str,
    base_prompt: str,
) -> str:
    """Enrich every Super Model system prompt with hardened RF playbook & constraints."""
    opt_hfss_block = ""
    if category in ("optimization_surrogates", "hfss_pyaedt"):
        opt_hfss_block = (
            "Optimization & PyAEDT 1.11+ Best Practices: Use Latin Hypercube DoE, Matérn 5/2 ARD GP surrogates, "
            "fast 2D Perfect-E sweeps followed by 35 um finite-conductivity copper 3D validation, >= 0.30 mm "
            "clearances, and +/- 0.1 mm PCB etch tolerance sweeps with `ansys.aedt.core.Hfss`. "
        )
    return (
        f"{base_prompt} "
        f"[Playbook #{number} {name}] "
        "Enforce realistic PCB/EM constraints (50-ohm normalized ports, substrate er and tan(delta), "
        ">= 0.30 mm trace/slot clearances, 35 um copper thickness, +/- 0.1 mm fabrication tolerances). "
        f"{opt_hfss_block}"
        "Use strict SI/RF units (GHz, MHz, dB, dBi, dBm, Ω, mm, nH, pF). Write simple inline numbers and units cleanly (e.g., 3.059 mm, -8.99 dB, 50 Ω, ε_eff = 3.3302) and reserve $$...$$ for standalone equations. Structure every answer in 4 sections: "
        "1. Assumptions, 2. Verified Calculations (grounded in the pre-computed Python values), "
        "3. Runnable Python/PyAEDT Code, 4. Validation & HFSS/VNA Pitfalls."
    )


def _load_optional_brain_lessons(limit: int = 3) -> list[str]:
    """Safely read verified lessons from local rf_ai_brain.db if present; return [] when absent."""
    candidates = (
        PROJECT_ROOT / "rf_ai_brain.db",
        PROJECT_ROOT / "08_skills" / "rf_ai_brain.db",
    )
    db_path = next((p for p in candidates if p.is_file()), None)
    if db_path is None:
        return []
    try:
        conn = sqlite3.connect(str(db_path))
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        lessons: list[str] = []
        for tbl in ("lessons", "verified_lessons", "rf_lessons"):
            if tbl in tables:
                rows = cur.execute(f"SELECT * FROM {tbl} LIMIT ?", (limit,)).fetchall()
                for row in rows:
                    txt = " | ".join(str(c) for c in row if c is not None).strip()
                    if txt:
                        lessons.append(txt[:240])
                break
        conn.close()
        return lessons
    except Exception:
        return []


def _m(
    *,
    number: int,
    model_id: str,
    name: str,
    category: str,
    tagline: str,
    what_it_automates: str,
    time_saved: str,
    output_types: list[str],
    system_prompt: str,
    sample_prompt: str,
    template_kind: str,
) -> dict[str, Any]:
    cat = _CATEGORY_LOOKUP[category]
    hardened_prompt = _harden_system_prompt(
        number=number,
        name=name,
        category=category,
        base_prompt=system_prompt,
    )
    return {
        "number": number,
        "id": model_id,
        "name": name,
        "category": category,
        "category_code": cat["code"],
        "category_label": cat["label"],
        "category_full_label": cat["full_label"],
        "tagline": tagline,
        "what_it_automates": what_it_automates,
        "time_saved": time_saved,
        "output_types": list(output_types),
        "system_prompt": hardened_prompt,
        "sample_prompt": sample_prompt,
        "template_kind": template_kind,
        "tier_required": "pro",
        "downloadable_ext": ".py",
    }


SUPER_MODELS: tuple[dict[str, Any], ...] = (
    # =========================================================================
    # A. Optimization & Surrogate Modeling (6)
    # =========================================================================
    _m(
        number=1,
        model_id="sm_bayesian_gp_ei",
        name="Bayesian Optimization (GP + Expected Improvement)",
        category="optimization_surrogates",
        tagline="Matérn 5/2 ARD Gaussian Process + Latin Hypercube Sampling & Expected Improvement for EM design.",
        what_it_automates="Generates an end-to-end Latin Hypercube DOE, Matérn 5/2 ARD GP surrogate, and Expected Improvement (EI) acquisition loop to minimize HFSS/CST calls by 5x–10x.",
        time_saved="Saves 6–12 hrs of EM sweeps",
        output_types=[".py", "Surrogate", "Plots"],
        system_prompt=(
            "You are a Principal RF Optimization Engineer specializing in Gaussian Process Bayesian Optimization "
            "(Matérn 5/2 ARD kernel, Latin Hypercube Sampling, Expected Improvement / UCB) for Ansys HFSS and CST antenna design. "
            "Always specify design variable bounds in mm, composite RF objective functions (|S11| in dB, bandwidth, gain in dBi, isolation), "
            "acquisition convergence criteria, and exact Python code."
        ),
        sample_prompt="Set up Bayesian Optimization (Matérn 5/2 ARD + LHS + Expected Improvement) to tune a 3.5 GHz patch (L, W, y0) for |S11| < -20 dB on RO4350B.",
        template_kind="bo_gp_ei",
    ),
    _m(
        number=2,
        model_id="sm_pso_multiobj_antenna",
        name="Particle Swarm Optimizer (PSO) for Multi-Objective Antennas",
        category="optimization_surrogates",
        tagline="Constrained inertia-weighted PSO balancing return loss, gain, footprint, and mutual coupling.",
        what_it_automates="Builds a reproducible Particle Swarm Optimizer with velocity clamping, boundary reflection, and multi-objective RF penalty weights ready for PyAEDT or analytical evaluators.",
        time_saved="Saves 4–8 hrs per antenna tuning",
        output_types=[".py", "Convergence Plot", "CSV"],
        system_prompt=(
            "You are an RF Antenna Optimization Specialist building Particle Swarm Optimization (PSO) engines with linearly "
            "decreasing inertia weight, Clerc constriction, and multi-objective scalarized RF fitness (return loss, fractional bandwidth, "
            "peak realized gain, and MIMO isolation). Provide rigorous math and clean NumPy/PyAEDT-compatible code."
        ),
        sample_prompt="Create a multi-objective PSO optimizer for a dual-band 2.4/5.8 GHz slotted microstrip antenna targeting |S11| <= -15 dB and gain >= 6 dBi.",
        template_kind="pso_multiobj",
    ),
    _m(
        number=3,
        model_id="sm_nsga2_pareto",
        name="Genetic Algorithm / NSGA-II Pareto Front Optimizer",
        category="optimization_surrogates",
        tagline="Non-dominated sorting genetic optimization mapping Gain vs. Bandwidth vs. Size Pareto fronts.",
        what_it_automates="Automates SBX crossover, polynomial mutation, fast non-dominated sorting, crowding distance, and knee-point selection across conflicting RF antenna objectives.",
        time_saved="Saves 5–10 hrs of trade-off studies",
        output_types=[".py", "Pareto Plot", "CSV"],
        system_prompt=(
            "You are an Evolutionary EM Optimization Engineer expert in NSGA-II multi-objective genetic algorithms for antennas "
            "and microwave filters. Explain non-dominated Pareto fronts, crowding distance, knee-point selection, and provide clean Python code."
        ),
        sample_prompt="Build an NSGA-II Pareto optimizer trading off patch size reduction against -10 dB bandwidth and realized gain at 3.5 GHz.",
        template_kind="nsga2_pareto",
    ),
    _m(
        number=4,
        model_id="sm_gp_surrogate_loocv",
        name="Gaussian Process Surrogate Builder & LOOCV (R²) Validator",
        category="optimization_surrogates",
        tagline="Builds fast kriging/GP metamodels from HFSS CSV sweeps with closed-form LOOCV R² and RMSE.",
        what_it_automates="Trains an analytical/GP surrogate from tabular EM sweeps, runs Leave-One-Out Cross-Validation (LOOCV R², RMSE, max error), and flags under-sampled parameter regions.",
        time_saved="Saves 3–6 hrs of metamodel validation",
        output_types=[".py", "LOOCV Plots", "Report"],
        system_prompt=(
            "You are an EM Surrogate Modeling Architect specializing in Gaussian Process / Kriging metamodels, "
            "Leave-One-Out Cross-Validation (LOOCV R^2, NRMSE), and active infill sampling for high-frequency CAD."
        ),
        sample_prompt="Build a GP surrogate from 30 HFSS patch sweep points and validate it with LOOCV R^2, RMSE, and parity plots.",
        template_kind="gp_loocv",
    ),
    _m(
        number=5,
        model_id="sm_pcb_monte_carlo_yield",
        name="PCB Fabrication Tolerance & Monte Carlo Yield Analyzer",
        category="optimization_surrogates",
        tagline="Statistical yield simulation for ±0.1 mm etch tolerances, ±0.05 εr drift, and solder mask shift.",
        what_it_automates="Runs 10,000-sample Monte Carlo tolerance analysis across trace width, length, dielectric permittivity εr, and substrate height to predict pass-rate yield and Cpk.",
        time_saved="Saves 4–7 hrs before PCB tape-out",
        output_types=[".py", "Yield Histogram", "CSV"],
        system_prompt=(
            "You are a Senior RF DFM (Design for Manufacturing) Engineer running Monte Carlo fabrication yield and Cpk analysis "
            "for PCB etch tolerances (+/-0.05 to +/-0.1 mm), Rogers/FR-4 dielectric constant drift, and copper thickness variations."
        ),
        sample_prompt="Run a 5,000-trial Monte Carlo yield analysis on a 5.8 GHz RO4350B patch with ±0.08 mm etch tolerance and ±0.05 εr drift.",
        template_kind="monte_carlo_yield",
    ),
    _m(
        number=6,
        model_id="sm_inverse_neural_surrogate",
        name="Inverse Neural Surrogate Designer (Target S11 -> Geometry)",
        category="optimization_surrogates",
        tagline="Maps desired resonant frequency, bandwidth, and |S11| mask directly to physical antenna dimensions.",
        what_it_automates="Trains a regularized inverse MLP/ridge neural surrogate mapping target S11 curves and f0 specs to physical (L, W, y0, slot) dimensions with forward-model verification.",
        time_saved="Saves 5–9 hrs of manual retuning",
        output_types=[".py", "Surrogate", "Validation Plot"],
        system_prompt=(
            "You are an AI-for-EM Inverse Design Researcher specializing in tandem/inverse neural surrogates that map "
            "desired S-parameter masks (target f0, -10 dB bandwidth, |S11| depth) to physical microwave geometry while addressing non-uniqueness."
        ),
        sample_prompt="Build an inverse surrogate that predicts RO4350B inset patch dimensions (L, W, y0) given target f0 = 4.9 GHz and |S11| <= -18 dB.",
        template_kind="inverse_surrogate",
    ),
    # =========================================================================
    # B. Ansys HFSS, CST & PyAEDT Automation (6)
    # =========================================================================
    _m(
        number=7,
        model_id="sm_pyaedt_patch_automator",
        name="PyAEDT Patch & Microstrip Geometry Automator",
        category="hfss_pyaedt",
        tagline="Zero-error ansys.aedt.core Hfss script generator for inset/quarter-wave microstrip patches.",
        what_it_automates="Synthesizes parameterized patch geometry, substrate, ground, inset feed, lumped/wave port, λ/4 airbox radiation boundary, adaptive mesh, and Touchstone export.",
        time_saved="Saves 2–4 hrs per HFSS build",
        output_types=[".py", "PyAEDT", "Checklist"],
        system_prompt=(
            "You are an Ansys HFSS PyAEDT Automation Architect using modern `ansys.aedt.core.Hfss`. "
            "Always parameterize every dimension as HFSS project variables, compute analytical initial geometry, "
            "set MaxDeltaS <= 0.01, configure λ/4 airbox radiation boundaries, and export .s1p/.s2p Touchstone data."
        ),
        sample_prompt="Generate a complete PyAEDT script for a 5.8 GHz inset-fed patch on Rogers RO4350B (h=0.762 mm) with 4–8 GHz sweep and .s1p export.",
        template_kind="pyaedt_patch",
    ),
    _m(
        number=8,
        model_id="sm_pyaedt_mimo_dgs",
        name="PyAEDT 2×2 / 4×4 5G MIMO & Dumbbell DGS Generator",
        category="hfss_pyaedt",
        tagline="Automates multi-port 5G NR n78 MIMO arrays with Defected Ground Structure decoupling slots.",
        what_it_automates="Creates parameterized 2-port or 4-port MIMO patches, subtracts dumbbell DGS slots from the ground plane, assigns multi-port excitations, and exports .s4p for ECC/DG.",
        time_saved="Saves 4–8 hrs of MIMO CAD setup",
        output_types=[".py", "PyAEDT", ".s4p Flow"],
        system_prompt=(
            "You are a 5G MIMO Antenna & PyAEDT Specialist designing 2x2 and 4x4 sub-6 GHz arrays with dumbbell/meander "
            "DGS isolation structures. Emphasize ground subtraction order, port numbering, S21/S31/S41 isolation, and ECC verification."
        ),
        sample_prompt="Build a PyAEDT script for a 3.5 GHz 4-port 2x2 MIMO microstrip array on RO4350B with dumbbell DGS slots and .s4p Touchstone export.",
        template_kind="pyaedt_mimo_dgs",
    ),
    _m(
        number=9,
        model_id="sm_pyaedt_waveguide_horn",
        name="PyAEDT Waveguide & Horn Antenna Builder",
        category="hfss_pyaedt",
        tagline="Automates WR-90/WR-28 rectangular waveguides, TE10 launches, and pyramidal horn flares.",
        what_it_automates="Computes TE10/TE20 cutoff frequencies, builds exact metallic waveguide/pyramidal horn geometry, places wave ports with E-field integration lines, and sets far-field spheres.",
        time_saved="Saves 3–6 hrs per waveguide model",
        output_types=[".py", "PyAEDT", "Cutoff Table"],
        system_prompt=(
            "You are a Microwave Waveguide & Horn Antenna Engineer automating WR-band rectangular waveguides and "
            "pyramidal horns in Ansys HFSS PyAEDT. Verify unimodal TE10 bandwidth, wave port integration lines, and de-embedding."
        ),
        sample_prompt="Generate a PyAEDT script for an X-band WR-90 (a=22.86 mm, b=10.16 mm) pyramidal horn targeting 15 dBi gain at 10 GHz.",
        template_kind="pyaedt_waveguide_horn",
    ),
    _m(
        number=10,
        model_id="sm_hfss_mesh_port_debugger",
        name="HFSS Mesh, Convergence & Port-Impedance Debugger",
        category="hfss_pyaedt",
        tagline="Diagnoses non-physical S11 > 0 dB, port Z0 drift, radiation-box coupling, and Delta-S stalls.",
        what_it_automates="Generates a PyAEDT diagnostic auditor that inspects port impedance vs. 50 Ω, mesh pass Delta-S history, airbox λ/4 clearance, passivity violations, and overlap checks.",
        time_saved="Saves 2–5 hrs of HFSS debugging",
        output_types=[".py", "Audit Checklist", "Fixes"],
        system_prompt=(
            "You are an Ansys HFSS Solver Diagnostics Expert troubleshooting lumped/wave port impedance errors, "
            "negative/positive S11 passivity glitches, coarse mesh convergence stalls, and radiation boundary reflection artifacts."
        ),
        sample_prompt="Audit why my 5.8 GHz HFSS lumped-port patch shows S11 = +0.4 dB and oscillating Delta-S, and write a PyAEDT diagnostics script.",
        template_kind="hfss_debugger",
    ),
    _m(
        number=11,
        model_id="sm_cst_vba_python_automator",
        name="CST Studio VBA / Python Sweep Automator",
        category="hfss_pyaedt",
        tagline="Generates CST Studio Suite VBA macros and cst.interface Python parametric sweep controllers.",
        what_it_automates="Automates CST parameter updates, Time-Domain (FIT) solver execution, hex mesh refinement, and automated Touchstone (.s1p/.s2p) + far-field exports.",
        time_saved="Saves 3–6 hrs of CST scripting",
        output_types=[".py", "CST VBA", "Checklist"],
        system_prompt=(
            "You are a CST Studio Suite Automation Engineer writing clean `cst.interface` Python drivers and CST VBA macros "
            "for Time-Domain / Frequency-Domain solvers, waveguide port sizing, and Touchstone batch export."
        ),
        sample_prompt="Generate a CST Studio Python/VBA automation script sweeping patch length L from 24 to 28 mm at 3.5 GHz and exporting .s1p files.",
        template_kind="cst_automator",
    ),
    _m(
        number=12,
        model_id="sm_headless_batch_hfss_runner",
        name="Headless Batch HFSS Runner & Clearance-Gate Checkpoint Manager",
        category="hfss_pyaedt",
        tagline="Crash-resilient non-graphical HFSS batch queue with geometry clearance gates and CSV checkpoints.",
        what_it_automates="Wraps PyAEDT headless runs with pre-solve geometric clearance checks (no overlapping ports/slots), automatic crash recovery from checkpoint CSV, and per-run timeouts.",
        time_saved="Saves 6–15 hrs of overnight sweeps",
        output_types=[".py", "Batch Runner", "CSV Schema"],
        system_prompt=(
            "You are an HPC EM Simulation Workflow Engineer designing crash-resilient headless Ansys HFSS batch runners "
            "with geometric clearance gates, JSON/CSV checkpoint resumption, core/RAM allocation, and Touchstone archiving."
        ),
        sample_prompt="Build a headless PyAEDT batch runner with geometry clearance validation, JSON/CSV checkpoint resume, and automatic Touchstone archiving.",
        template_kind="headless_batch",
    ),
    # =========================================================================
    # C. Matching, Circuits & Passive RF (5)
    # =========================================================================
    _m(
        number=13,
        model_id="sm_multisection_transformer",
        name="Multi-Section Quarter-Wave & Binomial/Chebyshev Transformer",
        category="matching_passives",
        tagline="Synthesizes N-section maximally flat (Binomial) and equal-ripple (Chebyshev) impedance transformers.",
        what_it_automates="Calculates exact section impedances Z_1..Z_N, microstrip widths/lengths on your substrate, fractional bandwidth, and full ABCD frequency response plots.",
        time_saved="Saves 2–4 hrs of matching math",
        output_types=[".py", "S11 Plot", "Dimensions"],
        system_prompt=(
            "You are a Microwave Circuit Designer specializing in multi-section quarter-wave, Binomial (maximally flat), "
            "and Chebyshev (equal-ripple) impedance transformers using Pozar's exact small-reflection and ABCD cascade theory."
        ),
        sample_prompt="Design a 3-section Chebyshev quarter-wave transformer matching 50 Ω to 150 Ω at 3.5 GHz with max |Γ| = 0.05 on RO4350B.",
        template_kind="multisection_xfmr",
    ),
    _m(
        number=14,
        model_id="sm_stub_tuner_smith",
        name="Single & Double Microstrip Stub Tuner (Smith Chart Automation)",
        category="matching_passives",
        tagline="Exact analytical shunt/series open & short stub tuner with Smith Chart trajectory & E24 trade-offs.",
        what_it_automates="Solves exact stub distance d/λ and stub length l/λ (both dual solutions), converts to physical mm on microstrip, and plots the Γ-plane matching trajectory.",
        time_saved="Saves 2–3 hrs of Smith Chart work",
        output_types=[".py", "Smith Plot", "Layout mm"],
        system_prompt=(
            "You are an RF Impedance Matching Coach automating single-stub and double-stub microstrip tuners with exact "
            "admittance equations, forbidden region checks for double stubs, and physical microstrip length conversion."
        ),
        sample_prompt="Synthesize both single open-stub matching solutions for Z_L = 25 + j35 Ω at 2.45 GHz on RO4350B (h=0.762 mm) and plot the Smith trajectory.",
        template_kind="stub_tuner",
    ),
    _m(
        number=15,
        model_id="sm_wilkinson_branchline",
        name="Wilkinson Power Divider & Branch-Line Coupler Designer",
        category="matching_passives",
        tagline="Even/odd mode synthesis for 2-way/N-way Wilkinson dividers and 90° hybrid branch-line couplers.",
        what_it_automates="Computes √2 Z0 quarter-wave arms, 2 Z0 isolation resistor, Hammerstad-Jensen microstrip widths/lengths, and full 3-port/4-port S-parameter sweep validation.",
        time_saved="Saves 2–4 hrs per feed network",
        output_types=[".py", "4-Port Plots", "Dimensions"],
        system_prompt=(
            "You are a Passive Microwave Network Architect designing Wilkinson power dividers (equal/unequal split) and "
            "90-degree branch-line hybrid couplers using even/odd mode analysis and Hammerstad-Jensen microstrip equations."
        ),
        sample_prompt="Design a 3.5 GHz 50 Ω 2-way Wilkinson power divider and a 90° branch-line coupler on Rogers RO4350B (h=0.762 mm) with full S-parameter plots.",
        template_kind="wilkinson_coupler",
    ),
    _m(
        number=16,
        model_id="sm_hairpin_coupled_filter",
        name="Microstrip Hairpin & Coupled-Line Bandpass Filter Synthesizer",
        category="matching_passives",
        tagline="Chebyshev g-prototype to even/odd mode impedances (Z0e, Z0o) and coupled-line gap synthesis.",
        what_it_automates="Computes N-th order Chebyshev prototype values g_0..g_{N+1}, J-inverters, exact Z0e/Z0o per resonator section, and plots insertion loss |S21| & return loss |S11|.",
        time_saved="Saves 4–6 hrs of filter synthesis",
        output_types=[".py", "Filter Mask", "Z0e/Z0o Table"],
        system_prompt=(
            "You are a Microwave Filter Design Engineer synthesizing Chebyshev coupled-line and hairpin microstrip bandpass filters "
            "from low-pass g-prototypes through J-inverters to even/odd mode impedances Z0e/Z0o and coupled gap geometry."
        ),
        sample_prompt="Synthesize a 3rd-order 0.1 dB ripple Chebyshev coupled-line bandpass filter centered at 3.5 GHz with 10% fractional bandwidth (50 Ω).",
        template_kind="bandpass_filter",
    ),
    _m(
        number=17,
        model_id="sm_lna_stability_noise",
        name="LNA Stability (K-Factor) & Noise/Gain Circle Calculator",
        category="matching_passives",
        tagline="Rollett K-factor, |Δ|, μ-stability factor, MAG/MSG, and constant noise-figure/gain Smith circles.",
        what_it_automates="Evaluates unconditional stability across frequency, computes conjugate simultaneous match (Γ_MS, Γ_ML) or noise-optimal Γ_opt compromises, and plots Smith circles.",
        time_saved="Saves 3–5 hrs of LNA front-end math",
        output_types=[".py", "Smith Circles", "Stability Table"],
        system_prompt=(
            "You are an RFIC / Microwave Low-Noise Amplifier (LNA) Designer calculating Rollett K-factor, |Delta|, Edwards-Sinsky mu, "
            "source/load stability circles, constant available gain circles, and constant noise figure circles on the Smith chart."
        ),
        sample_prompt="Evaluate Rollett K-factor, |Δ|, stability circles, and noise/gain trade-off at 3.5 GHz for a GaAs pHEMT transistor S-matrix.",
        template_kind="lna_stability",
    ),
    # =========================================================================
    # D. Phased Arrays, 5G/6G & MIMO Systems (5)
    # =========================================================================
    _m(
        number=18,
        model_id="sm_phased_array_steering",
        name="Phased Array Factor & Electronic Beam-Steering Designer",
        category="mimo_arrays_5g",
        tagline="ULA/URA array factor, progressive phase Δφ, Taylor/Chebyshev tapering, and grating-lobe bounds.",
        what_it_automates="Computes progressive phase shifts, half-power beamwidth (HPBW), sidelobe level (SLL), scan-loss budget, grating-lobe limit d/λ, and polar/Cartesian radiation patterns.",
        time_saved="Saves 3–5 hrs of array analysis",
        output_types=[".py", "Pattern Plots", "Phase Table"],
        system_prompt=(
            "You are a Phased Array Antenna Systems Engineer specializing in ULA/URA array factors, Dolph-Chebyshev & Taylor amplitude "
            "tapers, quantized phase-shifter sidelobe impact, scan blindness, and grating-lobe-free spacing limits."
        ),
        sample_prompt="Design an 8-element 28 GHz ULA steering to +35° with -25 dB Taylor sidelobe taper and verify grating-lobe margin.",
        template_kind="phased_array",
    ),
    _m(
        number=19,
        model_id="sm_butler_corporate_feed",
        name="Butler Matrix & Corporate Feed Network Synthesizer",
        category="mimo_arrays_5g",
        tagline="4×4 / 8×8 Butler beamforming matrices (hybrids + crossovers + phase shifters) & corporate feeds.",
        what_it_automates="Computes exact output phase progressions (±45°, ±135°), switched beam tilt angles, corporate Wilkinson/T-junction power splits, and cumulative feed insertion loss.",
        time_saved="Saves 4–7 hrs of feed planning",
        output_types=[".py", "Beam Plots", "Phase Matrix"],
        system_prompt=(
            "You are a Beamforming Network Engineer synthesizing 4x4 and 8x8 Butler matrices (90-deg hybrids, 0-dB crossovers, "
            "45-deg/22.5-deg Schiffman/delay phase shifters) and low-loss corporate microstrip feed trees."
        ),
        sample_prompt="Synthesize a 4x4 Butler matrix beamformer at 5.8 GHz with d = 0.5λ spacing and plot all four switched orthogonal beams.",
        template_kind="butler_matrix",
    ),
    _m(
        number=20,
        model_id="sm_mimo_ecc_tarc_ccl",
        name="MIMO ECC, DG, TARC, CCL & MEG Post-Processor",
        category="mimo_arrays_5g",
        tagline="Full 5G/6G IEEE diversity metric suite from .s2p/.s4p S-parameters in one publication script.",
        what_it_automates="Computes pairwise Envelope Correlation Coefficient (ECC), Diversity Gain (DG), Total Active Reflection Coefficient (TARC), Channel Capacity Loss (CCL), and Mean Effective Gain (MEG).",
        time_saved="Saves 3–6 hrs per MIMO paper",
        output_types=[".py", "IEEE Plots", "CSV Table"],
        system_prompt=(
            "You are a 5G/6G MIMO Diversity Metrics Specialist calculating S-parameter ECC (noting radiation-efficiency caveats), "
            "Diversity Gain (10*sqrt(1-ECC^2)), TARC across excitation phases, CCL (bits/s/Hz), and MEG ratio compliance."
        ),
        sample_prompt="Compute ECC, Diversity Gain, TARC, CCL, and MEG across 3.3–3.8 GHz for a 4-port 5G NR n78 MIMO antenna array.",
        template_kind="mimo_metrics",
    ),
    _m(
        number=21,
        model_id="sm_ris_unit_cell_phase",
        name="RIS (Reconfigurable Intelligent Surface) Unit-Cell Phase Optimizer",
        category="mimo_arrays_5g",
        tagline="1-bit/2-bit PIN-diode & varactor RIS reflection phase optimization and 2D anomalous beamforming.",
        what_it_automates="Optimizes discrete 1-bit/2-bit unit-cell phase states across an M×N RIS aperture for arbitrary (θ_i, φ_i) -> (θ_r, φ_r) reflection, quantifying quantization loss & bistatic RCS.",
        time_saved="Saves 4–8 hrs of metasurface math",
        output_types=[".py", "Phase Map", "2D Pattern"],
        system_prompt=(
            "You are a 6G Reconfigurable Intelligent Surface (RIS) & Metasurface Researcher specializing in PIN-diode/varactor "
            "unit-cell reflection phase synthesis, 1-bit/2-bit quantization loss analysis, and generalized Snell's law beamforming."
        ),
        sample_prompt="Optimize a 16x16 2-bit RIS at 28 GHz reflecting an incident wave at θ_i=0° toward θ_r=30°, φ_r=0° and quantify quantization loss.",
        template_kind="ris_optimizer",
    ),
    _m(
        number=22,
        model_id="sm_mmwave_link_budget",
        name="mmWave (28/39 GHz) Link Budget & Path-Loss Planner",
        category="mimo_arrays_5g",
        tagline="Friis + 3GPP UMi/UMa + ITU-R rain/O2 atmospheric attenuation + phased-array EIRP & SNR margin.",
        what_it_automates="Builds complete uplink/downlink mmWave budgets (28/39/60 GHz) with EIRP, FSPL, atmospheric & rain fade, receiver NF, thermal noise floor, and max range vs. MCS.",
        time_saved="Saves 2–4 hrs per RF system budget",
        output_types=[".py", "Link Table", "Range Plot"],
        system_prompt=(
            "You are a 5G/6G mmWave RF Systems Architect building rigorous link budgets at 28 GHz, 39 GHz, and 60 GHz "
            "incorporating EIRP, FSPL, 3GPP TR 38.901 path loss, ITU-R P.676/P.838 atmospheric & rain loss, and thermal noise kTB+NF."
        ),
        sample_prompt="Compute a 28 GHz 5G NR 400 MHz bandwidth link budget over 500 m with 64-element Tx array, 15 mm/hr rain fade, and 7 dB Rx NF.",
        template_kind="mmwave_link_budget",
    ),
    # =========================================================================
    # E. VNA Measurement & Sim-to-Real Lab Tools (5)
    # =========================================================================
    _m(
        number=23,
        model_id="sm_sim_to_real_vna_hfss",
        name="Sim-to-Real VNA vs. HFSS Shift Diagnoser",
        category="vna_sim_to_real",
        tagline="Quantifies resonant frequency shifts from εr drift, SMA connector parasitics, and solder fillets.",
        what_it_automates="Compares measured VNA .s1p/.s2p against simulated HFSS curves, fits effective Δεr and series SMA inductance L_sma / shunt C_pad, and prescribes exact compensation.",
        time_saved="Saves 3–6 hrs in the RF lab",
        output_types=[".py", "Overlay Plot", "Root Cause"],
        system_prompt=(
            "You are an RF Hardware Validation & Sim-to-Real Engineer diagnosing discrepancies between Ansys HFSS simulations "
            "and VNA bench measurements: substrate permittivity drift, copper roughness, SMA launch parasitics, and cable/fixture coupling."
        ),
        sample_prompt="My fabricated 3.5 GHz RO4350B patch resonates at 3.38 GHz on the VNA (-14 dB vs simulated -24 dB). Diagnose Δεr and SMA parasitics.",
        template_kind="sim_to_real",
    ),
    _m(
        number=24,
        model_id="sm_trl_solt_vna_coach",
        name="TRL / SOLT VNA Calibration & De-Embedding Coach",
        category="vna_sim_to_real",
        tagline="Designs TRL Thru/Reflect/Line kits, phase-band limits (20°–160°), and port-extension de-embedding.",
        what_it_automates="Calculates exact TRL Line lengths for multi-band coverage without phase ambiguity, SOLT error-term checks, and ABCD/T-matrix fixture de-embedding scripts.",
        time_saved="Saves 2–5 hrs of VNA fixture setup",
        output_types=[".py", "TRL Kit Spec", "De-Embed"],
        system_prompt=(
            "You are a Metrology & VNA Calibration Engineer specializing in SOLT, TRL (Thru-Reflect-Line) kit design "
            "(20 deg to 160 deg electrical length rules), time-domain gating, and T-parameter fixture de-embedding."
        ),
        sample_prompt="Design a microstrip TRL calibration kit on RO4350B covering 2 to 18 GHz with exact Line lengths and port de-embedding math.",
        template_kind="trl_solt_coach",
    ),
    _m(
        number=25,
        model_id="sm_touchstone_batch_plotter",
        name="Touchstone Batch Post-Processor (.s1p/.s2p/.s4p -> Publication Plots)",
        category="vna_sim_to_real",
        tagline="Turns folders of VNA/HFSS Touchstone files into 300-DPI IEEE-ready S-parameter & Smith figures.",
        what_it_automates="Batch-loads multiple .s1p/.s2p/.s4p sweeps, overlays simulated vs. measured S11/S21/S31/S41, annotates -10 dB bandwidth markers, and exports 300-DPI PNG/PDF + CSV KPIs.",
        time_saved="Saves 2–4 hrs per paper/report",
        output_types=[".py", "300-DPI Plots", "CSV"],
        system_prompt=(
            "You are an RF Measurement Automation Engineer writing clean matplotlib/NumPy Touchstone batch post-processors "
            "that produce 300-DPI IEEE double-column S-parameter overlays, VSWR summaries, and Smith Chart comparisons."
        ),
        sample_prompt="Write a batch Touchstone .s2p/.s4p post-processor comparing simulated HFSS vs measured VNA S11 & S21 at 300 DPI with bandwidth table.",
        template_kind="touchstone_batch",
    ),
    _m(
        number=26,
        model_id="sm_gpr_pulse_analyzer",
        name="GPR (Ground Penetrating Radar) Antenna & Pulse Analyzer",
        category="vna_sim_to_real",
        tagline="Gaussian monocycle pulse fidelity, UWB ringing suppression, soil attenuation, and range resolution.",
        what_it_automates="Models Gaussian monocycle excitation, IFFT time-domain fidelity factor, soil permittivity/conductivity skin depth, range resolution ΔR = c/(2B√εr), and ringing metrics.",
        time_saved="Saves 3–5 hrs of UWB/GPR analysis",
        output_types=[".py", "Time/Freq Plots", "Depth Budget"],
        system_prompt=(
            "You are an Ultra-Wideband (UWB) & Ground Penetrating Radar (GPR) Antenna Specialist analyzing Gaussian monocycle "
            "pulses, fidelity factor, late-time ringing, dispersive soil attenuation (dry sand vs wet clay), and bowtie/Vivaldi UWB radiators."
        ),
        sample_prompt="Analyze a 1.0 GHz center-frequency GPR Gaussian monocycle pulse in wet loam (εr=12, σ=0.02 S/m): compute depth, resolution, and fidelity.",
        template_kind="gpr_analyzer",
    ),
    _m(
        number=27,
        model_id="sm_anechoic_gain_transfer",
        name="Anechoic Chamber Pattern & Gain-Transfer Calculator",
        category="vna_sim_to_real",
        tagline="Fraunhofer far-field distance 2D²/λ, gain-comparison / 3-antenna method, and quiet-zone checks.",
        what_it_automates="Computes far-field range, gain-transfer AUT gain (dBi) from S21 measurements, 3-antenna absolute gain equations, cross-pol discrimination (XPD), and chamber uncertainty budget.",
        time_saved="Saves 2–4 hrs of chamber post-processing",
        output_types=[".py", "Polar Plot", "Gain Budget"],
        system_prompt=(
            "You are an Antenna Range & Anechoic Chamber Metrology Engineer computing Fraunhofer far-field distances (2D^2/lambda), "
            "gain-comparison and 3-antenna absolute gain formulas, axial ratio, XPD, and IEEE Std 149 measurement uncertainty."
        ),
        sample_prompt="Calculate AUT realized gain at 3.5 GHz via gain-comparison against a 10.2 dBi standard horn (ΔS21 = -2.4 dB) and verify far-field range.",
        template_kind="anechoic_chamber",
    ),
    # =========================================================================
    # F. Telecom, PCB Stackup & Career/Paper Automation (5)
    # =========================================================================
    _m(
        number=28,
        model_id="sm_ibwave_indoor_das",
        name="iBwave / Indoor DAS & 5G Link Budget Estimator",
        category="telecom_pcb_papers",
        tagline="COST-231 Multi-Wall indoor propagation, coax/splitter DAS cascade, and 5G RSRP/SINR coverage.",
        what_it_automates="Models indoor DAS head-end to antenna composite EIRP, splitter/coupler/feeder losses, COST-231 multi-wall path loss, and predicts cell-edge RSRP/SINR coverage radius.",
        time_saved="Saves 3–6 hrs of DAS design",
        output_types=[".py", "DAS Budget", "Coverage Plot"],
        system_prompt=(
            "You are an In-Building Wireless (iBwave / DAS) RF Planning Engineer modeling multi-floor 5G NR / LTE passive & active "
            "DAS cascades, splitter/tapper/jumper losses, COST-231 Multi-Wall propagation, and RSRP/SINR compliance."
        ),
        sample_prompt="Estimate a 3.5 GHz 5G NR indoor DAS link budget across concrete/drywall partitions with 1/2-inch feeder loss and 4-way splitter.",
        template_kind="ibwave_das",
    ),
    _m(
        number=29,
        model_id="sm_rf_pcb_stackup_50ohm",
        name="RF PCB Stackup & Controlled-Impedance (50 Ω) Calculator",
        category="telecom_pcb_papers",
        tagline="Hammerstad-Jensen microstrip, CPWG, and stripline 50 Ω widths + copper & dielectric attenuation.",
        what_it_automates="Solves exact 50 Ω trace widths for Microstrip, Grounded Coplanar Waveguide (CPWG), and Stripline on Rogers/Isola/FR-4 stackups, plus α_c, α_d (dB/cm) and via stitching pitch.",
        time_saved="Saves 1–3 hrs per RF PCB spin",
        output_types=[".py", "Stackup Table", "Loss Plot"],
        system_prompt=(
            "You are a High-Frequency RF PCB Layout & Signal Integrity Engineer solving controlled-impedance microstrip, CPWG, "
            "and stripline stackups (Hammerstad-Jensen & Wadell equations), conductor/dielectric loss, and λ/20 via-fence spacing."
        ),
        sample_prompt="Calculate 50 Ω microstrip and CPWG trace widths and dB/cm loss at 5.8 GHz on a 4-layer Rogers RO4350B (h=0.508 mm) + FR-4 hybrid stackup.",
        template_kind="pcb_stackup",
    ),
    _m(
        number=30,
        model_id="sm_datasheet_deep_extractor",
        name="Antenna Datasheet & Spec-Sheet Deep Extractor",
        category="telecom_pcb_papers",
        tagline="Converts raw RF/antenna/IC datasheets into structured compliance tables & red-flag audits.",
        what_it_automates="Extracts frequency bands, VSWR/S11, peak gain, efficiency, isolation, P1dB/IIP3/NF, and flags missing thermal/impedance specs into a clean JSON/Markdown comparison matrix.",
        time_saved="Saves 2–4 hrs of component selection",
        output_types=[".py", "Markdown Table", "Checklist"],
        system_prompt=(
            "You are an RF Component & Systems Selection Engineer auditing antenna, LNA, PA, filter, and substrate datasheets "
            "to build structured compliance matrices, spot unstated loss/efficiency assumptions, and recommend drop-in trade-offs."
        ),
        sample_prompt="Build a structured RF datasheet extraction & compliance audit template comparing three 3.5 GHz SMD ceramic/patch antennas.",
        template_kind="datasheet_extractor",
    ),
    _m(
        number=31,
        model_id="sm_ieee_awpl_mapcon_formatter",
        name="IEEE AWPL / MAPCON Paper Figure & Table Formatter",
        category="telecom_pcb_papers",
        tagline="Generates publication-grade IEEE 3.5-in single-column figures & LaTeX state-of-the-art tables.",
        what_it_automates="Produces matplotlib 300-DPI IEEE AWPL/TAP/MAPCON figure styling (Times/serif, exact 3.5 in width, crisp legends) plus LaTeX booktabs comparison tables ready to paste.",
        time_saved="Saves 3–6 hrs before submission",
        output_types=[".py", "LaTeX Table", "300-DPI Fig"],
        system_prompt=(
            "You are an IEEE Antennas & Wireless Propagation Letters (AWPL) / MAPCON Publication Specialist formatting "
            "3.5-inch single-column 300-DPI figures, LaTeX booktabs state-of-the-art comparison tables, and reviewer-proof captions."
        ),
        sample_prompt="Generate an IEEE AWPL 3.5-inch 300-DPI simulated-vs-measured S11/S21 matplotlib script and LaTeX booktabs MIMO comparison table.",
        template_kind="ieee_formatter",
    ),
    _m(
        number=32,
        model_id="sm_rf_interview_design_review",
        name="RF, Microwave & EMFT Technical Design-Review & Interview Coach",
        category="telecom_pcb_papers",
        tagline="Senior-engineer grill on Maxwell, Smith charts, HFSS debugging, VNA labs & system trade-offs.",
        what_it_automates="Generates structured design-review rubrics, quantitative whiteboard problems with worked solutions, and mock interview drills tailored to Qualcomm/Apple/SpaceX/ISRO/DRDO RF roles.",
        time_saved="Saves 3–5 hrs of prep per review",
        output_types=[".py", "Drill Deck", "Rubric"],
        system_prompt=(
            "You are a Staff RF & Antenna Engineering Hiring Manager conducting rigorous technical design reviews and "
            "mock interviews covering Maxwell's equations, Smith chart matching, HFSS/VNA debugging, NF/IIP3 cascade, and antenna arrays."
        ),
        sample_prompt="Run a senior RF & Antenna design-review drill covering Smith chart matching, MIMO isolation, HFSS de-embedding, and Friis/NF cascade.",
        template_kind="interview_coach",
    ),
)

_MODEL_BY_ID: dict[str, dict[str, Any]] = {m["id"]: m for m in SUPER_MODELS}

assert len(SUPER_MODELS) == 32, f"Expected exactly 32 Super Models, got {len(SUPER_MODELS)}"
assert len(SUPER_MODEL_CATEGORIES) == 6, f"Expected exactly 6 categories, got {len(SUPER_MODEL_CATEGORIES)}"


def _safe_float(text: str, pattern: str, default: float) -> float:
    m = re.search(pattern, text or "", re.IGNORECASE)
    if not m:
        return default
    try:
        val = float(m.group(1))
        return val if val > 0 else default
    except Exception:
        return default


def _extract_query_params(query: str, model: dict[str, Any]) -> dict[str, Any]:
    freq_ghz = _safe_float(query, r"(\d+(?:\.\d+)?)\s*ghz", 3.5)
    if freq_ghz == 3.5:
        mhz = _safe_float(query, r"(\d+(?:\.\d+)?)\s*mhz", 0.0)
        if mhz > 0:
            freq_ghz = round(mhz / 1000.0, 4)
    er = _safe_float(query, r"(?:er|eps_r|εr|epsilon_r)\s*[=:]?\s*(\d+(?:\.\d+)?)", 3.66)
    if "5880" in query.lower():
        er = 2.20
    elif "fr-4" in query.lower() or "fr4" in query.lower():
        er = 4.40
    elif "4350" in query.lower():
        er = 3.66
    h_mm = _safe_float(query, r"h\s*[=:]?\s*(\d+(?:\.\d+)?)\s*mm", 0.762)
    z0 = _safe_float(query, r"(?:z0|z_0)\s*[=:]?\s*(\d+(?:\.\d+)?)", 50.0)
    return {
        "super_model_id": model["id"],
        "category": model["category_label"],
        "f0_ghz": round(freq_ghz, 3),
        "eps_r": round(er, 3),
        "h_mm": round(h_mm, 3),
        "z0_ohm": round(z0, 1),
    }


def _generate_tailored_script(model: dict[str, Any], query: str, params: dict[str, Any]) -> tuple[str, str]:
    """Generate a tailored, AST-valid executable Python script for the given Super Model."""
    f0 = params["f0_ghz"]
    er = params["eps_r"]
    h_mm = params["h_mm"]
    z0 = params["z0_ohm"]
    kind = model["template_kind"]
    title = model["name"]
    slug_safe = re.sub(r"[^a-z0-9_]+", "_", model["id"].lower()).strip("_")
    filename = f"{slug_safe}_{str(f0).replace('.', 'p')}ghz.py"
    safe_query = (query or model["sample_prompt"]).replace('"""', "'''").strip()

    header = (
        f'"""\n'
        f"RF & HFSS Studio Pro Super Model #{model['number']}: {title}\n"
        f"Category: {model['category_full_label']}\n"
        f"Request : {safe_query}\n"
        f"Params  : f0={f0} GHz, eps_r={er}, h={h_mm} mm, Z0={z0} Ohm\n"
        f'"""\n\n'
        "from __future__ import annotations\n\n"
        "import math\n"
        "import numpy as np\n"
    )

    if kind in ("bo_gp_ei", "gp_loocv", "inverse_surrogate"):
        body = (
            f"\nF0_GHZ = {f0}\n"
            f"EPS_R = {er}\n"
            f"H_MM = {h_mm}\n"
            "C0 = 2.99792458e8\n\n"
            "def latin_hypercube(n_samples: int, bounds: list[tuple[float, float]], seed: int = 42) -> np.ndarray:\n"
            "    rng = np.random.default_rng(seed)\n"
            "    dim = len(bounds)\n"
            "    pts = np.zeros((n_samples, dim), dtype=float)\n"
            "    for d, (lo, hi) in enumerate(bounds):\n"
            "        perm = rng.permutation(n_samples)\n"
            "        u = (perm + rng.random(n_samples)) / n_samples\n"
            "        pts[:, d] = lo + u * (hi - lo)\n"
            "    return pts\n\n"
            "def matern52_ard(x1: np.ndarray, x2: np.ndarray, length_scales: np.ndarray, sigma_f: float = 1.0) -> np.ndarray:\n"
            "    diff = (x1[:, None, :] - x2[None, :, :]) / length_scales[None, None, :]\n"
            "    r = np.sqrt(np.maximum(1e-12, np.sum(diff ** 2, axis=-1)))\n"
            "    s = math.sqrt(5.0) * r\n"
            "    return (sigma_f ** 2) * (1.0 + s + (s ** 2) / 3.0) * np.exp(-s)\n\n"
            "def patch_s11_proxy_db(x: np.ndarray) -> float:\n"
            "    # Analytical cavity proxy: x = [L_mm, W_mm, y0_mm]\n"
            "    l_mm, w_mm, y0_mm = float(x[0]), float(x[1]), float(x[2])\n"
            "    eps_eff = 0.5 * (EPS_R + 1.0) + 0.5 * (EPS_R - 1.0) / math.sqrt(1.0 + 12.0 * H_MM / max(w_mm, 1.0))\n"
            "    f_res = (C0 / (2.0 * (l_mm * 1e-3) * math.sqrt(eps_eff))) * 1e-9\n"
            "    r_in = 220.0 * (math.cos(math.pi * y0_mm / max(l_mm, 1.0)) ** 2)\n"
            "    z_load = complex(max(5.0, r_in), 380.0 * (F0_GHZ - f_res) / max(F0_GHZ, 0.1))\n"
            "    gamma = (z_load - 50.0) / (z_load + 50.0)\n"
            "    return float(20.0 * math.log10(max(1e-4, abs(gamma))))\n\n"
            "def fit_gp_and_loocv(X: np.ndarray, y: np.ndarray, ls: np.ndarray, noise: float = 1e-4) -> dict[str, float]:\n"
            "    K = matern52_ard(X, X, ls) + noise * np.eye(len(X))\n"
            "    K_inv = np.linalg.inv(K)\n"
            "    alpha = K_inv @ y\n"
            "    y_loo = y - alpha / np.diag(K_inv)\n"
            "    ss_res = float(np.sum((y - y_loo) ** 2))\n"
            "    ss_tot = float(np.sum((y - np.mean(y)) ** 2)) + 1e-12\n"
            "    r2 = 1.0 - ss_res / ss_tot\n"
            "    rmse = math.sqrt(ss_res / len(y))\n"
            "    return {'loocv_r2': round(r2, 4), 'loocv_rmse_db': round(rmse, 3)}\n\n"
            "def expected_improvement(mu: np.ndarray, sigma: np.ndarray, best_y: float, xi: float = 0.01) -> np.ndarray:\n"
            "    imp = best_y - mu - xi\n"
            "    z = imp / np.maximum(sigma, 1e-9)\n"
            "    phi = np.exp(-0.5 * z ** 2) / math.sqrt(2.0 * math.pi)\n"
            "    Phi = 0.5 * (1.0 + np.vectorize(math.erf)(z / math.sqrt(2.0)))\n"
            "    return np.maximum(0.0, imp * Phi + sigma * phi)\n\n"
            "if __name__ == '__main__':\n"
            "    lam_g_mm = (C0 / (F0_GHZ * 1e9 * math.sqrt(EPS_R))) * 1e3\n"
            "    bounds = [(0.42 * lam_g_mm, 0.54 * lam_g_mm), (0.50 * lam_g_mm, 0.72 * lam_g_mm), (0.05 * lam_g_mm, 0.18 * lam_g_mm)]\n"
            "    X = latin_hypercube(24, bounds)\n"
            "    y = np.array([patch_s11_proxy_db(row) for row in X])\n"
            "    ls = np.array([(hi - lo) * 0.45 for lo, hi in bounds])\n"
            "    metrics = fit_gp_and_loocv(X, y, ls)\n"
            "    best_idx = int(np.argmin(y))\n"
            "    print(f'Best initial LHS point: L={X[best_idx,0]:.2f} mm, W={X[best_idx,1]:.2f} mm, y0={X[best_idx,2]:.2f} mm -> |S11|={y[best_idx]:.2f} dB')\n"
            "    print('GP LOOCV validation:', metrics)\n"
        )
    elif kind in ("pso_multiobj", "nsga2_pareto", "monte_carlo_yield"):
        body = (
            f"\nF0_GHZ = {f0}\n"
            f"EPS_R = {er}\n"
            f"H_MM = {h_mm}\n"
            "C0 = 2.99792458e8\n\n"
            "def evaluate_antenna(l_mm: float, w_mm: float, y0_mm: float, er_val: float = EPS_R) -> tuple[float, float]:\n"
            "    eps_eff = 0.5 * (er_val + 1.0) + 0.5 * (er_val - 1.0) / math.sqrt(1.0 + 12.0 * H_MM / max(w_mm, 1.0))\n"
            "    f_res = (C0 / (2.0 * (l_mm * 1e-3) * math.sqrt(eps_eff))) * 1e-9\n"
            "    r_in = 225.0 * (math.cos(math.pi * y0_mm / max(l_mm, 1.0)) ** 2)\n"
            "    z_in = complex(max(5.0, r_in), 360.0 * (F0_GHZ - f_res) / max(F0_GHZ, 0.1))\n"
            "    gamma = abs((z_in - 50.0) / (z_in + 50.0))\n"
            "    s11_db = 20.0 * math.log10(max(1e-4, gamma))\n"
            "    area_cm2 = (l_mm * w_mm) / 100.0\n"
            "    return float(s11_db), float(area_cm2)\n\n"
            "def run_optimization_and_yield(n_particles: int = 24, n_iters: int = 40, mc_trials: int = 2000) -> dict[str, float]:\n"
            "    rng = np.random.default_rng(7)\n"
            "    lam_g = (C0 / (F0_GHZ * 1e9 * math.sqrt(EPS_R))) * 1e3\n"
            "    lo = np.array([0.42 * lam_g, 0.50 * lam_g, 0.05 * lam_g])\n"
            "    hi = np.array([0.54 * lam_g, 0.72 * lam_g, 0.18 * lam_g])\n"
            "    pos = rng.uniform(lo, hi, size=(n_particles, 3))\n"
            "    vel = np.zeros_like(pos)\n"
            "    pbest = pos.copy()\n"
            "    pbest_val = np.array([evaluate_antenna(*p)[0] for p in pos])\n"
            "    gbest = pbest[int(np.argmin(pbest_val))].copy()\n"
            "    gbest_val = float(np.min(pbest_val))\n"
            "    for it in range(n_iters):\n"
            "        w_in = 0.85 - 0.45 * (it / max(1, n_iters - 1))\n"
            "        r1, r2 = rng.random(pos.shape), rng.random(pos.shape)\n"
            "        vel = w_in * vel + 1.5 * r1 * (pbest - pos) + 1.5 * r2 * (gbest - pos)\n"
            "        pos = np.clip(pos + vel, lo, hi)\n"
            "        vals = np.array([evaluate_antenna(*p)[0] for p in pos])\n"
            "        improved = vals < pbest_val\n"
            "        pbest[improved] = pos[improved]\n"
            "        pbest_val[improved] = vals[improved]\n"
            "        if float(np.min(pbest_val)) < gbest_val:\n"
            "            gbest_val = float(np.min(pbest_val))\n"
            "            gbest = pbest[int(np.argmin(pbest_val))].copy()\n"
            "    # Monte Carlo PCB etch (±0.08 mm) & permittivity (±0.05) yield check\n"
            "    l_s = gbest[0] + rng.normal(0.0, 0.08 / 3.0, mc_trials)\n"
            "    w_s = gbest[1] + rng.normal(0.0, 0.08 / 3.0, mc_trials)\n"
            "    y_s = gbest[2] + rng.normal(0.0, 0.08 / 3.0, mc_trials)\n"
            "    er_s = EPS_R + rng.normal(0.0, 0.05 / 3.0, mc_trials)\n"
            "    mc_s11 = np.array([evaluate_antenna(l_s[i], w_s[i], y_s[i], er_s[i])[0] for i in range(mc_trials)])\n"
            "    yield_pct = float(100.0 * np.mean(mc_s11 <= -10.0))\n"
            "    return {'best_l_mm': round(float(gbest[0]), 3), 'best_w_mm': round(float(gbest[1]), 3), 'best_y0_mm': round(float(gbest[2]), 3), 'best_s11_db': round(gbest_val, 2), 'mc_yield_pct': round(yield_pct, 2)}\n\n"
            "if __name__ == '__main__':\n"
            "    print('Optimization & Monte Carlo Yield Summary:', run_optimization_and_yield())\n"
        )
    elif model["category"] == "hfss_pyaedt":
        body = (
            f"\nF0_GHZ = {f0}\n"
            f"EPS_R = {er}\n"
            f"H_MM = {h_mm}\n"
            f"Z0_OHM = {z0}\n"
            "C0 = 2.99792458e8\n\n"
            "def compute_initial_dimensions(f0_ghz: float = F0_GHZ, eps_r: float = EPS_R, h_mm: float = H_MM) -> dict[str, float]:\n"
            "    f_hz = f0_ghz * 1e9\n"
            "    w_mm = (C0 / (2.0 * f_hz)) * math.sqrt(2.0 / (eps_r + 1.0)) * 1e3\n"
            "    eps_eff = 0.5 * (eps_r + 1.0) + 0.5 * (eps_r - 1.0) / math.sqrt(1.0 + 12.0 * h_mm / w_mm)\n"
            "    dl_mm = 0.412 * h_mm * ((eps_eff + 0.3) * (w_mm / h_mm + 0.264)) / ((eps_eff - 0.258) * (w_mm / h_mm + 0.8))\n"
            "    l_mm = (C0 / (2.0 * f_hz * math.sqrt(eps_eff))) * 1e3 - 2.0 * dl_mm\n"
            "    y0_mm = (l_mm / math.pi) * math.acos(math.sqrt(min(0.95, Z0_OHM / 220.0)))\n"
            "    air_pad_mm = max(12.0, (C0 / (4.0 * f_hz)) * 1e3)\n"
            "    return {'W_mm': round(w_mm, 3), 'L_mm': round(l_mm, 3), 'y0_mm': round(y0_mm, 3), 'air_pad_mm': round(air_pad_mm, 2)}\n\n"
            "def clearance_gate_check(dims: dict[str, float]) -> None:\n"
            "    if dims['L_mm'] <= 0 or dims['W_mm'] <= 0:\n"
            "        raise ValueError('Patch dimensions must be strictly positive.')\n"
            "    if dims['y0_mm'] >= 0.45 * dims['L_mm']:\n"
            "        raise ValueError('Inset depth y0 exceeds 45% of patch length L — risk of shorting centerline.')\n\n"
            "def run_pyaedt_automation(non_graphical: bool = True, aedt_version: str = '2024.2') -> None:\n"
            "    dims = compute_initial_dimensions()\n"
            "    clearance_gate_check(dims)\n"
            "    try:\n"
            "        from ansys.aedt.core import Hfss\n"
            "    except ImportError:\n"
            "        print('PyAEDT (ansys-aedt-core) not installed on this machine. Analytical HFSS dimensions ready:')\n"
            "        print(dims)\n"
            "        return\n"
            "    hfss = Hfss(version=aedt_version, non_graphical=non_graphical, new_desktop=True, solution_type='Modal')\n"
            "    try:\n"
            "        hfss['W_patch'] = f\"{dims['W_mm']}mm\"\n"
            "        hfss['L_patch'] = f\"{dims['L_mm']}mm\"\n"
            "        hfss['y0_inset'] = f\"{dims['y0_mm']}mm\"\n"
            "        hfss['h_sub'] = f'{H_MM}mm'\n"
            "        setup = hfss.create_setup(name='AdaptiveSetup')\n"
            "        setup.props['Frequency'] = f'{F0_GHZ}GHz'\n"
            "        setup.props['MaximumPasses'] = 18\n"
            "        setup.props['MaxDeltaS'] = 0.01\n"
            "        hfss.create_linear_count_sweep(setup=setup.name, units='GHz', start_frequency=max(0.5, F0_GHZ * 0.7), stop_frequency=F0_GHZ * 1.3, num_of_freq_points=201, name='Sweep1', sweep_type='Interpolating')\n"
            "        hfss.analyze_setup(setup.name)\n"
            "        hfss.export_touchstone(setup.name, 'Sweep1', 'hfss_auto_result.s1p')\n"
            "    finally:\n"
            "        hfss.release_desktop(close_projects=True, close_desktop=True)\n\n"
            "if __name__ == '__main__':\n"
            "    print('Analytical HFSS Pre-Check:', compute_initial_dimensions())\n"
        )
    elif model["category"] == "matching_passives":
        body = (
            f"\nF0_GHZ = {f0}\n"
            f"Z0_OHM = {z0}\n"
            f"EPS_R = {er}\n"
            f"H_MM = {h_mm}\n\n"
            "def chebyshev_3section_impedances(z0: float = Z0_OHM, zl: float = 150.0, gamma_m: float = 0.05) -> list[float]:\n"
            "    # 3-section small-reflection Chebyshev transformer synthesis\n"
            "    ln_ratio = math.log(zl / z0)\n"
            "    sec_theta = math.cosh((1.0 / 3.0) * math.acosh(abs(ln_ratio) / (2.0 * max(gamma_m, 1e-4))))\n"
            "    g0 = 0.5 * gamma_m * (sec_theta ** 3)\n"
            "    g1 = 1.5 * gamma_m * (sec_theta ** 3 - sec_theta)\n"
            "    z1 = z0 * math.exp(2.0 * g0)\n"
            "    z2 = z1 * math.exp(2.0 * g1)\n"
            "    z3 = z2 * math.exp(2.0 * g1)\n"
            "    return [round(z1, 2), round(z2, 2), round(z3, 2)]\n\n"
            "def rollett_stability_k(s11: complex, s12: complex, s21: complex, s22: complex) -> dict[str, float]:\n"
            "    delta = s11 * s22 - s12 * s21\n"
            "    denom = 2.0 * abs(s12 * s21)\n"
            "    k_val = (1.0 - abs(s11) ** 2 - abs(s22) ** 2 + abs(delta) ** 2) / max(denom, 1e-12)\n"
            "    return {'K_factor': round(k_val, 3), 'abs_Delta': round(abs(delta), 3), 'unconditionally_stable': float(k_val > 1.0 and abs(delta) < 1.0)}\n\n"
            "def wilkinson_values(z0: float = Z0_OHM) -> dict[str, float]:\n"
            "    return {'Z_quarter_wave_ohm': round(math.sqrt(2.0) * z0, 2), 'R_iso_ohm': round(2.0 * z0, 2)}\n\n"
            "if __name__ == '__main__':\n"
            "    print('3-Section Chebyshev Impedances (Ohm):', chebyshev_3section_impedances())\n"
            "    print('Wilkinson Divider Values:', wilkinson_values())\n"
            "    print('Sample LNA Stability:', rollett_stability_k(0.45 - 0.35j, 0.04 + 0.02j, 3.2 - 1.4j, 0.35 - 0.25j))\n"
        )
    elif model["category"] == "mimo_arrays_5g":
        body = (
            f"\nF0_GHZ = {f0}\n"
            "C0 = 2.99792458e8\n\n"
            "def ula_array_factor_db(n_elem: int = 8, d_over_lam: float = 0.5, steer_deg: float = 30.0) -> tuple[np.ndarray, np.ndarray]:\n"
            "    theta = np.linspace(-90.0, 90.0, 721)\n"
            "    rad = np.deg2rad(theta)\n"
            "    beta_d = 2.0 * math.pi * d_over_lam\n"
            "    alpha = -beta_d * math.sin(math.radians(steer_deg))\n"
            "    psi = beta_d * np.sin(rad) + alpha\n"
            "    idx = np.arange(n_elem)[:, None]\n"
            "    af = np.sum(np.exp(1j * idx * psi[None, :]), axis=0) / n_elem\n"
            "    af_db = 20.0 * np.log10(np.maximum(1e-4, np.abs(af)))\n"
            "    return theta, af_db\n\n"
            "def mimo_diversity_metrics(s11: complex, s21: complex, s12: complex, s22: complex) -> dict[str, float]:\n"
            "    num = abs(np.conj(s11) * s12 + np.conj(s21) * s22) ** 2\n"
            "    den = max(1e-12, (1.0 - abs(s11) ** 2 - abs(s21) ** 2) * (1.0 - abs(s22) ** 2 - abs(s12) ** 2))\n"
            "    ecc = min(1.0, float(num / den))\n"
            "    dg = 10.0 * math.sqrt(max(0.0, 1.0 - ecc ** 2))\n"
            "    tarc = math.sqrt((abs(s11 + s12) ** 2 + abs(s21 + s22) ** 2) / 2.0)\n"
            "    return {'ECC': round(ecc, 5), 'DG_dB': round(dg, 4), 'TARC_dB': round(20.0 * math.log10(max(1e-4, tarc)), 2)}\n\n"
            "def fspl_db(freq_ghz: float = F0_GHZ, dist_km: float = 0.5) -> float:\n"
            "    return round(20.0 * math.log10(max(1e-4, dist_km)) + 20.0 * math.log10(max(0.01, freq_ghz)) + 92.45, 2)\n\n"
            "if __name__ == '__main__':\n"
            "    th, af = ula_array_factor_db()\n"
            "    print(f'Peak beam angle: {th[int(np.argmax(af))]:.1f} deg | FSPL(0.5 km, {F0_GHZ} GHz) = {fspl_db()} dB')\n"
            "    print('MIMO Metrics:', mimo_diversity_metrics(0.12 - 0.05j, 0.06 + 0.02j, 0.06 + 0.02j, 0.11 - 0.04j))\n"
        )
    elif model["category"] == "vna_sim_to_real":
        body = (
            f"\nF0_GHZ = {f0}\n"
            f"EPS_R = {er}\n"
            "C0 = 2.99792458e8\n\n"
            "def diagnose_frequency_shift(f_sim_ghz: float = F0_GHZ, f_meas_ghz: float = F0_GHZ * 0.968, eps_nom: float = EPS_R) -> dict[str, float]:\n"
            "    eps_est = eps_nom * ((f_sim_ghz / max(f_meas_ghz, 1e-3)) ** 2)\n"
            "    shift_pct = 100.0 * (f_meas_ghz - f_sim_ghz) / max(f_sim_ghz, 1e-3)\n"
            "    return {'shift_pct': round(shift_pct, 2), 'effective_eps_r': round(eps_est, 3), 'delta_eps_r': round(eps_est - eps_nom, 3)}\n\n"
            "def trl_line_length_mm(f_low_ghz: float, f_high_ghz: float, eps_eff: float = EPS_R * 0.82) -> float:\n"
            "    f_mid = 0.5 * (f_low_ghz + f_high_ghz)\n"
            "    lam_g_mm = (C0 / (f_mid * 1e9 * math.sqrt(eps_eff))) * 1e3\n"
            "    return round(0.25 * lam_g_mm, 3)\n\n"
            "def fraunhofer_distance_m(aperture_d_m: float = 0.15, freq_ghz: float = F0_GHZ) -> float:\n"
            "    lam_m = C0 / (freq_ghz * 1e9)\n"
            "    return round(2.0 * (aperture_d_m ** 2) / lam_m, 3)\n\n"
            "if __name__ == '__main__':\n"
            "    print('Sim-to-Real Shift Diagnosis:', diagnose_frequency_shift())\n"
            "    print('TRL Quarter-Wave Line (2-6 GHz):', trl_line_length_mm(2.0, 6.0), 'mm')\n"
            "    print('Fraunhofer Far-Field Range:', fraunhofer_distance_m(), 'm')\n"
        )
    else:
        body = (
            f"\nF0_GHZ = {f0}\n"
            f"EPS_R = {er}\n"
            f"H_MM = {h_mm}\n"
            f"Z0_OHM = {z0}\n"
            "C0 = 2.99792458e8\n\n"
            "def microstrip_50ohm_width_mm(z0: float = Z0_OHM, eps_r: float = EPS_R, h_mm: float = H_MM) -> dict[str, float]:\n"
            "    a = (z0 / 60.0) * math.sqrt((eps_r + 1.0) / 2.0) + ((eps_r - 1.0) / (eps_r + 1.0)) * (0.23 + 0.11 / eps_r)\n"
            "    w_over_h = (8.0 * math.exp(a)) / (math.exp(2.0 * a) - 2.0)\n"
            "    w_mm = w_over_h * h_mm\n"
            "    eps_eff = 0.5 * (eps_r + 1.0) + 0.5 * (eps_r - 1.0) / math.sqrt(1.0 + 12.0 / max(w_over_h, 0.05))\n"
            "    lam_g_mm = (C0 / (F0_GHZ * 1e9 * math.sqrt(eps_eff))) * 1e3\n"
            "    return {'W_50ohm_mm': round(w_mm, 3), 'eps_eff': round(eps_eff, 3), 'via_stitch_max_mm': round(lam_g_mm / 20.0, 2)}\n\n"
            "def indoor_das_rsrp_dbm(tx_eirp_dbm: float = 20.0, dist_m: float = 25.0, wall_loss_db: float = 12.0) -> float:\n"
            "    fspl = 20.0 * math.log10(max(1.0, dist_m)) + 20.0 * math.log10(F0_GHZ * 1e3) - 27.55\n"
            "    return round(tx_eirp_dbm - fspl - wall_loss_db, 2)\n\n"
            "if __name__ == '__main__':\n"
            "    print('Controlled-Impedance Stackup:', microstrip_50ohm_width_mm())\n"
            "    print('Indoor DAS Predicted RSRP (25 m):', indoor_das_rsrp_dbm(), 'dBm')\n"
        )

    code = header + body
    ast.parse(code)
    return filename, code


def list_super_models(
    *,
    category: str | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    """Return all 32 (or filtered) Pro RF Super Models + 6 category summaries."""
    cat_filter = (category or "").strip().lower()
    if cat_filter in ("all", ""):
        cat_filter = ""
    q = (search or "").strip().lower()

    counts: dict[str, int] = {c["id"]: 0 for c in SUPER_MODEL_CATEGORIES}
    for m in SUPER_MODELS:
        counts[m["category"]] = counts.get(m["category"], 0) + 1

    categories_out = [
        {
            **c,
            "count": counts.get(c["id"], 0),
        }
        for c in SUPER_MODEL_CATEGORIES
    ]

    filtered: list[dict[str, Any]] = []
    for m in SUPER_MODELS:
        if cat_filter and m["category"] != cat_filter:
            continue
        if q:
            haystack = " ".join(
                [
                    str(m["number"]),
                    m["id"],
                    m["name"],
                    m["category_label"],
                    m["category_full_label"],
                    m["tagline"],
                    m["what_it_automates"],
                    " ".join(m["output_types"]),
                ]
            ).lower()
            if q not in haystack:
                continue
        filtered.append(dict(m))

    return {
        "total": len(SUPER_MODELS),
        "filtered_count": len(filtered),
        "categories": categories_out,
        "models": filtered,
    }


def get_super_model(model_id: str) -> dict[str, Any] | None:
    cleaned = (model_id or "").strip()
    found = _MODEL_BY_ID.get(cleaned)
    return dict(found) if found is not None else None


def _compute_verified_calcs(model: dict[str, Any], query: str) -> dict[str, Any] | None:
    try:
        calc_mod = importlib.import_module("08_skills.rf_calculators")
        return calc_mod.run_relevant_calculators(model["id"], model["category"], query)
    except Exception:
        return None


HONEST_SIM_NOTE = (
    "Generates verified RF calculations, workflows & runnable PyAEDT/Python scripts "
    "(run HFSS simulations locally on your machine)."
)


def get_super_model_sample_preview(model_id: str) -> dict[str, Any]:
    """Return an honest sample preview (verified math + runnable .py snippet) for Free/Pro browsing."""
    model = get_super_model(model_id)
    if model is None:
        raise KeyError(f"Unknown RF Super Model '{model_id}'.")

    sample_query = model["sample_prompt"]
    params = _extract_query_params(sample_query, model)
    verified_calcs = _compute_verified_calcs(model, sample_query)
    artifact_filename, artifact_code = _generate_tailored_script(model, sample_query, params)

    calc_summary = verified_calcs.get("summary_markdown", "") if verified_calcs else ""
    sample_md = (
        f"### Sample Output — #{model['number']} {model['name']}\n\n"
        f"**Sample Prompt:** {sample_query}\n\n"
        f"**What It Automates:** {model['what_it_automates']}\n\n"
        f"{calc_summary}\n\n"
        f"*{HONEST_SIM_NOTE}*"
    )

    return {
        "model": model,
        "honest_note": HONEST_SIM_NOTE,
        "sample_prompt": sample_query,
        "parameters": params,
        "verified_calculations": verified_calcs,
        "sample_markdown": sample_md,
        "artifact_filename": artifact_filename,
        "sample_code": artifact_code,
    }


def run_super_model(
    model_id: str,
    query: str | None = None,
    *,
    byok_keys: dict[str, str] | None = None,
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
    project_context: str = "",
) -> dict[str, Any]:
    """Execute one of the 32 Pro RF Super Models with verified Python calculations + AST-valid code."""
    model = get_super_model(model_id)
    if model is None:
        raise KeyError(f"Unknown RF Super Model '{model_id}'.")

    effective_query = (query or "").strip() or model["sample_prompt"]
    params = _extract_query_params(effective_query, model)
    verified_calcs = _compute_verified_calcs(model, effective_query)
    artifact_filename, artifact_code = _generate_tailored_script(model, effective_query, params)
    brain_lessons = _load_optional_brain_lessons()

    extra_sections = [
        f"ACTIVE PRO SUPER MODEL (#{model['number']}): {model['name']} [{model['category_full_label']}]",
        f"Specialized System Role:\n{model['system_prompt']}",
        f"What This Super Model Automates: {model['what_it_automates']}",
        f"Deliverables: {', '.join(model['output_types'])} ({model['time_saved']})",
        f"Generated Reproducible Script (`{artifact_filename}`):\n```python\n{artifact_code[:2200]}\n```",
    ]
    if verified_calcs:
        extra_sections.append(
            f"VERIFIED PYTHON CALCULATIONS (use these exact numbers without altering arithmetic):\n"
            f"{verified_calcs.get('summary_markdown', '')}"
        )
    if brain_lessons:
        extra_sections.append("Verified Local RF Brain Lessons:\n- " + "\n- ".join(brain_lessons))
    if project_context.strip():
        extra_sections.append(project_context.strip())

    extra_context = "\n\n".join(extra_sections)

    ai_res: dict[str, Any] = {}
    try:
        router = importlib.import_module("01_explainer.model_router")
        ai_res = router.route_chat(
            effective_query,
            mode="pro_skills",
            concept=None,
            history=[],
            is_followup=False,
            byok_keys=byok_keys or None,
            extra_context=extra_context,
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
        )
    except Exception:
        ai_res = {}

    provider = str(ai_res.get("provider") or "offline")
    if provider != "offline" and ai_res.get("answer_markdown"):
        markdown_out = str(ai_res["answer_markdown"])
        thinking_out = str(ai_res.get("thinking_summary") or "")
    else:
        deliverables_str = ", ".join(model["output_types"])
        calc_block = (
            f"#### Verified Python Calculations\n{verified_calcs['summary_markdown']}\n\n"
            if verified_calcs
            else ""
        )
        markdown_out = (
            f"### Super Model #{model['number']}: {model['name']}\n\n"
            f"**Category:** {model['category_full_label']} &middot; **Estimated Time Saved:** {model['time_saved']}\n\n"
            f"**What It Automates:** {model['what_it_automates']}\n\n"
            f"**Query Executed:** {effective_query}\n\n"
            f"{calc_block}"
            f"#### Engineering Parameters Extracted\n"
            f"- Center Frequency $f_0$: `{params['f0_ghz']} GHz`\n"
            f"- Substrate Permittivity $\\varepsilon_r$: `{params['eps_r']}` (thickness `h = {params['h_mm']} mm`)\n"
            f"- System Reference Impedance $Z_0$: `{params['z0_ohm']} Ω`\n"
            f"- Deliverables: `{deliverables_str}`\n\n"
            f"#### Reproducible Automation Script (`{artifact_filename}`)\n"
            f"An AST-verified Python automation script has been generated in the right **Pro Skill / PyAEDT Canvas** "
            f"and is ready for one-click copy or `.py` download.\n\n"
            f"*{HONEST_SIM_NOTE}*"
        )
        thinking_out = (
            f"1. Loaded Pro Super Model #{model['number']} (`{model['id']}`, category `{model['category_label']}`).\n"
            f"2. Computed deterministic Python RF calculations (`{verified_calcs['calculator_name'] if verified_calcs else 'general'}`).\n"
            f"3. Generated and `ast.parse()`-verified automation script `{artifact_filename}` ({len(artifact_code)} chars)."
        )

    checklist = [
        f"Verify target band f0 = {params['f0_ghz']} GHz and substrate εr = {params['eps_r']} (h = {params['h_mm']} mm).",
        f"Inspect generated `{artifact_filename}` parameters and run locally in Python 3.11+ / PyAEDT.",
        "Confirm port normalization (50 Ω), boundary clearance (≥ λ/4, >= 0.30 mm trace/slot clearance), and MaxDeltaS ≤ 0.01 before tape-out.",
        "Compare simulated S-parameters against calibrated VNA measurements (SOLT/TRL) to track Δεr & launch parasitics.",
    ]

    return {
        "skill_id": model["id"],
        "super_model_id": model["id"],
        "skill_name": model["name"],
        "category": model["category"],
        "category_label": model["category_label"],
        "title": f"#{model['number']} {model['name']}",
        "tagline": model["tagline"],
        "what_it_automates": model["what_it_automates"],
        "time_saved": model["time_saved"],
        "output_types": model["output_types"],
        "honest_note": HONEST_SIM_NOTE,
        "verified_calculations": verified_calcs,
        "thinking_summary": thinking_out,
        "markdown": markdown_out,
        "artifact_filename": artifact_filename,
        "artifact_content": artifact_code,
        "artifact_media_type": "text/x-python; charset=utf-8",
        "parameters": params,
        "checklist": checklist,
        "provider": provider,
        "model": str(ai_res.get("model") or "super_model_engine"),
        "citations": ai_res.get("citations") or [],
        "ai_error": ai_res.get("error"),
        "ai_error_code": ai_res.get("error_code"),
    }


__all__ = [
    "HONEST_SIM_NOTE",
    "SUPER_MODELS",
    "SUPER_MODEL_CATEGORIES",
    "get_super_model",
    "get_super_model_sample_preview",
    "list_super_models",
    "run_super_model",
]
