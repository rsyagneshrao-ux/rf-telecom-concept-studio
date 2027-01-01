"""Automated test for the zero-CDN frontend LaTeX-to-HTML math renderer in app.js."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_JS = PROJECT_ROOT / "05_web_app" / "static" / "app.js"
STYLES_CSS = PROJECT_ROOT / "05_web_app" / "static" / "styles.css"


def _extract_js_block(src: str, start_marker: str, end_marker: str) -> str:
    s_idx = src.index(start_marker)
    e_idx = src.index(end_marker, s_idx)
    return src[s_idx:e_idx]


def test_latex_renderer_via_node() -> None:
    app_src = APP_JS.read_text(encoding="utf-8")
    escape_block = _extract_js_block(app_src, "  function escapeHtml(val) {", "  function isSafeWebUrl(rawUrl) {")
    md_block = _extract_js_block(
        app_src,
        "  // Safe Offline Markdown & Zero-CDN LaTeX Math Renderer",
        "  function renderCitationsHtml(citations)",
    )

    test_cases = {
        "zl": r"$Z_L = 28.00 + j18.00\ \Omega$",
        "s11": r"$|S_{11}| = -8.99\text{ dB}$",
        "eps": r"$\varepsilon_{\text{eff}} = 3.3302$",
        "lam": r"$\lambda_g = 46.937\text{ mm}$",
        "display": r"$$f_{c10} = \frac{c_0}{2 a \sqrt{\varepsilon_r}}$$",
        "mixed_code": (
            "Inline $\\lambda_g = 46.937\\text{ mm}$ and inline code `$\\Omega$`.\n\n"
            "```python\n"
            "# Must stay untouched\n"
            "expr = '$Z_L = 28.00 + j18.00\\ \\Omega$'\n"
            "unit = '\\text{ mm}'\n"
            "```\n"
        ),
    }

    js_harness = (
        escape_block
        + "\n"
        + md_block
        + "\n"
        + f"const cases = {json.dumps(test_cases)};\n"
        + "const out = {};\n"
        + "for (const [k, v] of Object.entries(cases)) { out[k] = renderMarkdownToHtml(v); }\n"
        + "console.log(JSON.stringify(out));\n"
    )

    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
        tf.write(js_harness)
        tf_path = Path(tf.name)

    try:
        proc = subprocess.run(
            ["node", str(tf_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        results = json.loads(proc.stdout)
    finally:
        tf_path.unlink(missing_ok=True)

    # 1. $Z_L = 28.00 + j18.00\ \Omega$
    zl_html = results["zl"]
    assert "rf-math-inline" in zl_html, zl_html
    assert "Z<sub>L</sub>" in zl_html and "Ω" in zl_html, zl_html
    assert "\\" not in zl_html, f"Leftover backslash in {zl_html}"

    # 2. $|S_{11}| = -8.99\text{ dB}$
    s11_html = results["s11"]
    assert "S<sub>11</sub>" in s11_html and "-8.99 dB" in s11_html, s11_html
    assert "\\" not in s11_html and "text" not in s11_html, f"Leftover TeX in {s11_html}"

    # 3. $\varepsilon_{\text{eff}} = 3.3302$
    eps_html = results["eps"]
    assert "ε<sub>eff</sub> = 3.3302" in eps_html, eps_html
    assert "\\" not in eps_html and "varepsilon" not in eps_html, f"Leftover TeX in {eps_html}"

    # 4. $\lambda_g = 46.937\text{ mm}$
    lam_html = results["lam"]
    assert "λ<sub>g</sub> = 46.937 mm" in lam_html, lam_html
    assert "\\" not in lam_html and "lambda" not in lam_html, f"Leftover TeX in {lam_html}"

    # 5. Display $$f_{c10} = \frac{c_0}{2 a \sqrt{\varepsilon_r}}$$
    disp_html = results["display"]
    assert "rf-math-block" in disp_html and "rf-frac" in disp_html, disp_html
    assert "f<sub>c10</sub>" in disp_html and "√(ε<sub>r</sub>)" in disp_html, disp_html
    assert "\\" not in disp_html, f"Leftover backslash in {disp_html}"

    # 6. Fenced Python code block & inline `$\Omega$` remain completely untouched
    mixed_html = results["mixed_code"]
    assert "λ<sub>g</sub> = 46.937 mm" in mixed_html, mixed_html
    assert "<code>$\\Omega$</code>" in mixed_html, mixed_html
    assert r"expr = &#39;$Z_L = 28.00 + j18.00\ \Omega$&#39;" in mixed_html, mixed_html
    assert r"unit = &#39;\text{ mm}&#39;" in mixed_html, mixed_html

    print("  [PASS] All LaTeX-to-HTML inline, display & code-block preservation assertions passed.")


def test_zero_cdn() -> None:
    for fp in (APP_JS, STYLES_CSS):
        txt = fp.read_text(encoding="utf-8")
        matches = re.findall(r"https?://[^\s'\"<>]+", txt)
        assert not matches, f"External URL found in {fp}: {matches}"
    css_txt = STYLES_CSS.read_text(encoding="utf-8")
    for cls in (".rf-math-inline", ".rf-math-block", ".rf-frac"):
        assert cls in css_txt, f"Missing {cls} in styles.css"
    print("  [PASS] Zero-CDN & CSS classes verified.")


def main() -> None:
    test_latex_renderer_via_node()
    test_zero_cdn()
    print("ALL LATEX RENDERER TESTS PASSED (100%).")


if __name__ == "__main__":
    main()
