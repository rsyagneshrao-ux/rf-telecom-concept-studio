"""Public motion asset builder API and CLI self-test for 02_motion."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image

try:
    from .html_generator import generate_interactive_html
    from .plot_renderer import render_animation_and_keyframes, render_keyframes_only
except ImportError:
    _mod_dir = str(Path(__file__).resolve().parent)
    if _mod_dir not in sys.path:
        sys.path.insert(0, _mod_dir)
    from html_generator import generate_interactive_html
    from plot_renderer import render_animation_and_keyframes, render_keyframes_only

NODE_EXE_DEFAULT = r"C:\Program Files\nodejs\node.exe"


def build_motion_assets(
    concept: dict[str, Any],
    output_dir: Path,
    generate_mp4: bool = True,
) -> dict[str, Any]:
    """Generate interactive HTML, animated GIF, optional MP4, and 3 PNG keyframes.

    Parameters
    ----------
    concept:
        Validated concept dict conforming to ``00_spec/concept_schema.json``.
    output_dir:
        Destination directory for the motion assets.
    generate_mp4:
        Whether to encode ``motion_clip.mp4`` via ``ffmpeg`` when available.

    Returns
    -------
    dict
        Paths and animation metadata: ``html_path``, ``gif_path``, ``mp4_path``,
        ``keyframes``, ``frame_count``, and ``fps``.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    html_content = generate_interactive_html(concept)
    html_path = out / "motion_interactive.html"
    html_path.write_text(html_content, encoding="utf-8")

    render_res = render_animation_and_keyframes(
        concept=concept,
        output_dir=out,
        generate_mp4=generate_mp4,
    )

    return {
        "html_path": html_path,
        "gif_path": render_res["gif_path"],
        "mp4_path": render_res["mp4_path"],
        "keyframes": render_res["keyframes"],
        "frame_count": render_res["frame_count"],
        "fps": render_res["fps"],
    }


def _sample_concept(engine_type: str = "standing_wave_tline") -> dict[str, Any]:
    """Build a minimal schema-compliant concept payload for self-testing."""
    sliders_by_engine: dict[str, list[dict[str, Any]]] = {
        "standing_wave_tline": [
            {
                "name": "gamma_mag",
                "label": "Reflection Magnitude",
                "symbol": "|Γ|",
                "unit": "unitless",
                "min": 0.0,
                "max": 0.98,
                "default": 0.55,
                "step": 0.01,
                "description": "Magnitude of complex voltage reflection coefficient at load.",
                "interactive_slider": True,
            },
            {
                "name": "frequency_ghz",
                "label": "Carrier Frequency",
                "symbol": "f",
                "unit": "GHz",
                "min": 0.5,
                "max": 10.0,
                "default": 2.4,
                "step": 0.1,
                "description": "Operating sinusoidal frequency along transmission line.",
                "interactive_slider": True,
            },
            {
                "name": "gamma_phase_deg",
                "label": "Reflection Phase",
                "symbol": "θ_Γ",
                "unit": "deg",
                "min": -180.0,
                "max": 180.0,
                "default": 0.0,
                "step": 5.0,
                "description": "Phase angle of load reflection coefficient.",
                "interactive_slider": True,
            },
            {
                "name": "z0_ohm",
                "label": "Characteristic Impedance",
                "symbol": "Z_0",
                "unit": "Ω",
                "min": 10.0,
                "max": 150.0,
                "default": 50.0,
                "step": 1.0,
                "description": "Reference characteristic impedance of lossless line.",
                "interactive_slider": False,
            },
        ],
        "waveguide_te10": [
            {"name": "frequency_ghz", "label": "Frequency", "symbol": "f", "unit": "GHz", "min": 5.0, "max": 15.0, "default": 10.0, "step": 0.1, "description": "Operating waveguide frequency.", "interactive_slider": True},
            {"name": "width_a_mm", "label": "Broad Wall Width", "symbol": "a", "unit": "mm", "min": 10.0, "max": 35.0, "default": 22.86, "step": 0.1, "description": "WR-90 broad wall dimension.", "interactive_slider": True},
            {"name": "eps_r", "label": "Fill Permittivity", "symbol": "ε_r", "unit": "unitless", "min": 1.0, "max": 4.0, "default": 1.0, "step": 0.1, "description": "Dielectric constant inside guide.", "interactive_slider": True},
        ],
        "smith_stub_matching": [
            {"name": "r_norm", "label": "Normalized Resistance", "symbol": "r_L", "unit": "unitless", "min": 0.1, "max": 4.0, "default": 1.6, "step": 0.05, "description": "Normalized load real part.", "interactive_slider": True},
            {"name": "x_norm", "label": "Normalized Reactance", "symbol": "x_L", "unit": "unitless", "min": -3.0, "max": 3.0, "default": 1.2, "step": 0.05, "description": "Normalized load imaginary part.", "interactive_slider": True},
            {"name": "frequency_ghz", "label": "Frequency", "symbol": "f", "unit": "GHz", "min": 0.5, "max": 6.0, "default": 2.4, "step": 0.1, "description": "Matching frequency.", "interactive_slider": True},
        ],
        "phased_array_steering": [
            {"name": "steer_angle_deg", "label": "Steering Angle", "symbol": "θ_0", "unit": "deg", "min": -60.0, "max": 60.0, "default": 25.0, "step": 1.0, "description": "Main beam scan angle.", "interactive_slider": True},
            {"name": "element_spacing_lambda", "label": "Element Spacing", "symbol": "d/λ", "unit": "λ", "min": 0.25, "max": 1.1, "default": 0.5, "step": 0.05, "description": "Inter-element spacing in wavelengths.", "interactive_slider": True},
            {"name": "num_elements", "label": "Array Elements", "symbol": "N", "unit": "elements", "min": 2.0, "max": 16.0, "default": 8.0, "step": 1.0, "description": "Uniform linear array element count.", "interactive_slider": True},
        ],
        "mimo_dgs_isolation": [
            {"name": "dgs_depth_db", "label": "DGS Stopband Depth", "symbol": "ΔS21", "unit": "dB", "min": 0.0, "max": 30.0, "default": 18.0, "step": 0.5, "description": "Surface-wave suppression from DGS slot.", "interactive_slider": True},
            {"name": "spacing_lambda", "label": "Element Spacing", "symbol": "d/λ", "unit": "λ", "min": 0.15, "max": 0.8, "default": 0.35, "step": 0.05, "description": "Edge-to-edge MIMO patch separation.", "interactive_slider": True},
            {"name": "frequency_ghz", "label": "Center Frequency", "symbol": "f", "unit": "GHz", "min": 2.4, "max": 5.0, "default": 3.5, "step": 0.1, "description": "5G n78 operating frequency.", "interactive_slider": True},
        ],
        "gpr_monocycle_pulse": [
            {"name": "soil_eps_r", "label": "Soil Permittivity", "symbol": "ε_r", "unit": "unitless", "min": 2.0, "max": 25.0, "default": 9.0, "step": 0.5, "description": "Subsurface relative permittivity.", "interactive_slider": True},
            {"name": "target_depth_m", "label": "Target Depth", "symbol": "d", "unit": "m", "min": 0.3, "max": 3.5, "default": 1.2, "step": 0.1, "description": "Depth of buried dielectric/metal object.", "interactive_slider": True},
            {"name": "center_freq_ghz", "label": "Center Frequency", "symbol": "f_c", "unit": "GHz", "min": 0.2, "max": 2.0, "default": 0.8, "step": 0.05, "description": "GPR monocycle spectral peak.", "interactive_slider": True},
        ],
        "generic_rf_wave": [
            {"name": "frequency_ghz", "label": "Frequency", "symbol": "f", "unit": "GHz", "min": 0.5, "max": 10.0, "default": 2.4, "step": 0.1, "description": "Carrier wave frequency.", "interactive_slider": True},
            {"name": "eps_r", "label": "Relative Permittivity", "symbol": "ε_r", "unit": "unitless", "min": 1.0, "max": 12.0, "default": 2.2, "step": 0.1, "description": "Medium dielectric constant.", "interactive_slider": True},
            {"name": "loss_db", "label": "Attenuation Factor", "symbol": "α", "unit": "dB/λ", "min": 0.0, "max": 10.0, "default": 1.0, "step": 0.2, "description": "Spatial attenuation rate.", "interactive_slider": True},
        ],
    }

    return {
        "schema_version": "1.0.0",
        "topic_title": f"RF Motion Self-Test ({engine_type})",
        "topic_slug": f"self_test_{engine_type}",
        "domain_category": "transmission_lines",
        "difficulty_level": "graduate",
        "keywords": ["RF", "Standing Wave", "VSWR"],
        "physical_parameters": sliders_by_engine[engine_type],
        "motion_storyboard": {
            "engine_type": engine_type,
            "render_mode": "canvas_2d",
            "title": f"{engine_type} Motion Study",
            "subtitle": "Real-time RF propagation and boundary interference visualization.",
            "duration_sec": 2.0,
            "fps": 50,
            "total_frames": 80,
            "visual_elements": [
                {"id": "inc", "label": "Incident Wave V+", "color_hex": "#0284C7", "description": "Forward-traveling wave toward load."},
                {"id": "refl", "label": "Reflected Wave V-", "color_hex": "#D97706", "description": "Backward-traveling reflected wave."},
                {"id": "tot", "label": "Total Standing Wave V(z,t)", "color_hex": "#DC2626", "description": "Superposition showing spatial maxima and minima."},
            ],
            "readout_metrics": [
                {"key": "gamma_mag", "label": "|Γ|", "unit": "unitless", "formula_note": "|(ZL-Z0)/(ZL+Z0)|"},
                {"key": "vswr", "label": "VSWR", "unit": "ratio", "formula_note": "(1+|Γ|)/(1-|Γ|)"},
                {"key": "rl_db", "label": "Return Loss", "unit": "dB", "formula_note": "-20 log10(|Γ|)"},
            ],
            "keyframe_timestamps": {
                "frame_start": {"filename": "frame_start.png", "t_norm": 0.0, "caption": "Initial phase t=0", "annotation": "Incident and reflected waves superpose at t=0"},
                "frame_mid": {"filename": "frame_mid.png", "t_norm": 0.25, "caption": "Quarter-period quadrature", "annotation": "Quarter-period shift shows stationary envelope nodes"},
                "frame_peak": {"filename": "frame_peak.png", "t_norm": 0.5, "caption": "Half-period peak inversion", "annotation": "Half-period reaches opposite extremum inside ±|V(z)|"},
            },
            "beats": [
                {"t_start": 0.0, "t_end": 0.34, "narration": "Forward wave travels toward load and excites reflection.", "highlight": "Wave Launch"},
                {"t_start": 0.34, "t_end": 0.67, "narration": "Constructive and destructive interference form stationary envelope.", "highlight": "Standing Envelope"},
                {"t_start": 0.67, "t_end": 1.0, "narration": "Adjacent Vmax and Vmin stay separated by exactly λ/4.", "highlight": "Quarter-Wave Spacing"},
            ],
        },
    }


def _check_html_js_with_node(html_path: Path, node_bin: str) -> None:
    """Verify HTML has zero CDN URLs and passes `node --check`."""
    content = html_path.read_text(encoding="utf-8")
    if re.search(r"https?://", content, flags=re.IGNORECASE):
        raise AssertionError(f"External http(s) URL found in {html_path}")

    match = re.search(r"<script>([\s\S]*?)</script>", content)
    if not match:
        raise AssertionError(f"No inline <script> block found in {html_path}")

    js_tmp = html_path.with_suffix(".check.js")
    js_tmp.write_text(match.group(1), encoding="utf-8")
    try:
        proc = subprocess.run(
            [node_bin, "--check", str(js_tmp)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise AssertionError(f"node --check failed for {html_path}: {proc.stderr}")
    finally:
        if js_tmp.exists():
            js_tmp.unlink()


def run_self_test() -> None:
    """Run comprehensive self-test of 02_motion assets inside _selftest_tmp."""
    module_dir = Path(__file__).resolve().parent
    tmp_root = module_dir / "_selftest_tmp"
    node_bin = shutil.which("node") or NODE_EXE_DEFAULT
    if not Path(node_bin).exists():
        raise FileNotFoundError(f"Node.js executable not found at {node_bin}")

    try:
        if tmp_root.exists():
            shutil.rmtree(tmp_root)
        tmp_root.mkdir(parents=True, exist_ok=True)

        # 1. Full build on flagship standing_wave_tline
        flagship_dir = tmp_root / "standing_wave_tline"
        res = build_motion_assets(_sample_concept("standing_wave_tline"), flagship_dir, generate_mp4=True)

        _check_html_js_with_node(res["html_path"], node_bin)

        with Image.open(res["gif_path"]) as gif_img:
            n_frames = getattr(gif_img, "n_frames", 1)
            duration_ms = gif_img.info.get("duration", 0)
            gif_fps = 1000.0 / duration_ms if duration_ms else 0.0
            assert n_frames >= 48, f"Expected >= 48 GIF frames, got {n_frames}"
            assert 40.0 <= gif_fps <= 60.0, f"Expected 40-60 fps GIF, got {gif_fps}"

        if shutil.which("ffmpeg"):
            assert res["mp4_path"] is not None and res["mp4_path"].exists(), "MP4 missing"
            assert res["mp4_path"].stat().st_size > 1024, "MP4 is unexpectedly small"

        for k_name, k_path in res["keyframes"].items():
            assert k_path.exists(), f"Missing keyframe {k_name}"
            with Image.open(k_path) as kf_img:
                assert kf_img.format == "PNG", f"Keyframe {k_name} not PNG"
                assert kf_img.width >= 1200, f"Keyframe {k_name} width {kf_img.width} < 1200"

        # 2. Verify all remaining 6 engine modes compile cleanly in JS and render keyframes
        other_engines = (
            "waveguide_te10",
            "smith_stub_matching",
            "phased_array_steering",
            "mimo_dgs_isolation",
            "gpr_monocycle_pulse",
            "generic_rf_wave",
        )
        for eng in other_engines:
            c = _sample_concept(eng)
            eng_dir = tmp_root / eng
            eng_dir.mkdir(parents=True, exist_ok=True)
            html_p = eng_dir / "motion_interactive.html"
            html_p.write_text(generate_interactive_html(c), encoding="utf-8")
            _check_html_js_with_node(html_p, node_bin)
            kfs = render_keyframes_only(c, eng_dir)
            for k_name, k_path in kfs.items():
                assert k_path.exists(), f"Missing {eng}/{k_name}"

        mp4_size = res["mp4_path"].stat().st_size if res["mp4_path"] else 0
        print(
            "SELF-TEST PASS: "
            f"standing_wave_tline(frames={res['frame_count']}, fps={res['fps']}, "
            f"gif_kb={res['gif_path'].stat().st_size // 1024}, mp4_kb={mp4_size // 1024}, "
            f"html_kb={res['html_path'].stat().st_size // 1024}) + all 6 secondary engines verified."
        )
    finally:
        if tmp_root.exists():
            shutil.rmtree(tmp_root, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="02_motion RF animation & HTML engine")
    parser.add_argument("--self-test", action="store_true", help="Run self-test suite")
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
