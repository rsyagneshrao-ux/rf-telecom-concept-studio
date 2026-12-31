"""Self-contained, offline-safe HTML5 Canvas interactive motion generator."""

from __future__ import annotations

import html
import json
from typing import Any


def _safe_json_for_html(data: Any) -> str:
    """Serialize JSON safely for embedding inside an inline <script> tag."""
    raw = json.dumps(data, ensure_ascii=False)
    return raw.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def generate_interactive_html(concept: dict[str, Any]) -> str:
    """Generate a 100% self-contained, zero-CDN interactive HTML5 Canvas visualizer."""
    storyboard = concept["motion_storyboard"]
    title_esc = html.escape(concept["topic_title"])
    subtitle_esc = html.escape(storyboard["subtitle"])
    engine_esc = html.escape(storyboard["engine_type"])
    domain_esc = html.escape(concept["domain_category"].replace("_", " ").title())
    diff_esc = html.escape(concept["difficulty_level"].title())

    payload = {
        "topic_title": concept["topic_title"],
        "engine_type": storyboard["engine_type"],
        "duration_sec": float(storyboard.get("duration_sec", 2.0)),
        "physical_parameters": concept["physical_parameters"],
        "visual_elements": storyboard["visual_elements"],
        "readout_metrics": storyboard["readout_metrics"],
        "beats": storyboard["beats"],
    }
    payload_json = _safe_json_for_html(payload)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title_esc} — Interactive RF Motion Lab</title>
<style>
  :root {{
    --bg: #f4f7fb;
    --surface: #ffffff;
    --surface-alt: #f8fafc;
    --border: #dbe3ee;
    --text: #0f172a;
    --text-muted: #475569;
    --navy: #0f2942;
    --accent: #0284c7;
    --accent-soft: rgba(2, 132, 199, 0.12);
    --amber: #d97706;
    --crimson: #dc2626;
    --teal: #0d9488;
    --shadow: 0 8px 24px rgba(15, 41, 66, 0.08);
    --canvas-bg: #ffffff;
    --canvas-grid: #e2e8f0;
    --canvas-axis: #64748b;
    --canvas-text: #0f2942;
  }}

  @media (prefers-color-scheme: dark) {{
    :root:not([data-theme="light"]) {{
      --bg: #09111e;
      --surface: #111c2e;
      --surface-alt: #162338;
      --border: #243652;
      --text: #f1f5f9;
      --text-muted: #94a3b8;
      --navy: #e2e8f0;
      --accent: #38bdf8;
      --accent-soft: rgba(56, 189, 248, 0.16);
      --amber: #fbbf24;
      --crimson: #f87171;
      --teal: #2dd4bf;
      --shadow: 0 10px 28px rgba(0, 0, 0, 0.45);
      --canvas-bg: #0c1626;
      --canvas-grid: #1e2f4a;
      --canvas-axis: #64748b;
      --canvas-text: #e2e8f0;
    }}
  }}

  :root[data-theme="dark"] {{
    --bg: #09111e;
    --surface: #111c2e;
    --surface-alt: #162338;
    --border: #243652;
    --text: #f1f5f9;
    --text-muted: #94a3b8;
    --navy: #e2e8f0;
    --accent: #38bdf8;
    --accent-soft: rgba(56, 189, 248, 0.16);
    --amber: #fbbf24;
    --crimson: #f87171;
    --teal: #2dd4bf;
    --shadow: 0 10px 28px rgba(0, 0, 0, 0.45);
    --canvas-bg: #0c1626;
    --canvas-grid: #1e2f4a;
    --canvas-axis: #64748b;
    --canvas-text: #e2e8f0;
  }}

  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Oxygen, Ubuntu, sans-serif;
    line-height: 1.45;
  }}

  .shell {{
    max-width: 1260px;
    margin: 0 auto;
    padding: 18px 20px 28px;
  }}

  .topbar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 14px 18px;
    box-shadow: var(--shadow);
    margin-bottom: 14px;
  }}

  .title-block h1 {{
    margin: 0 0 4px;
    font-size: 1.25rem;
    font-weight: 700;
    color: var(--navy);
  }}
  .title-block p {{
    margin: 0;
    font-size: 0.88rem;
    color: var(--text-muted);
  }}
  .badge-row {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}
  .badge {{
    font-size: 0.74rem;
    font-weight: 600;
    letter-spacing: 0.03em;
    padding: 4px 10px;
    border-radius: 999px;
    background: var(--accent-soft);
    color: var(--accent);
    border: 1px solid var(--border);
  }}
  .theme-btn {{
    cursor: pointer;
    border: 1px solid var(--border);
    background: var(--surface-alt);
    color: var(--text);
    padding: 7px 12px;
    border-radius: 9px;
    font-size: 0.82rem;
    font-weight: 600;
  }}
  .theme-btn:hover {{ border-color: var(--accent); }}

  .workspace {{
    display: grid;
    grid-template-columns: minmax(0, 2.2fr) minmax(290px, 1fr);
    gap: 14px;
    align-items: start;
  }}
  @media (max-width: 960px) {{
    .workspace {{ grid-template-columns: 1fr; }}
  }}

  .card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 14px;
    box-shadow: var(--shadow);
  }}

  .canvas-wrap {{
    position: relative;
    width: 100%;
    height: 430px;
    border-radius: 10px;
    overflow: hidden;
    border: 1px solid var(--border);
    background: var(--canvas-bg);
  }}
  @media (max-width: 640px) {{
    .canvas-wrap {{ height: 320px; }}
  }}
  canvas {{
    display: block;
    width: 100%;
    height: 100%;
  }}

  .transport {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
  }}
  .btn {{
    cursor: pointer;
    border: 1px solid var(--border);
    background: var(--surface-alt);
    color: var(--text);
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 0.85rem;
    font-weight: 600;
  }}
  .btn-primary {{
    background: var(--accent);
    color: #ffffff;
    border-color: var(--accent);
  }}
  .btn:hover {{ filter: brightness(1.06); }}
  .btn-guided.active {{
    background: var(--accent-soft);
    border-color: var(--accent);
    color: var(--accent);
  }}

  .speed-box {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    font-size: 0.82rem;
    color: var(--text-muted);
    margin-left: auto;
  }}
  .speed-presets {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
  }}
  .speed-preset {{
    cursor: pointer;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text-muted);
    border-radius: 999px;
    padding: 3px 8px;
    font-size: 0.74rem;
    font-weight: 600;
  }}
  .speed-preset.active {{
    background: var(--accent);
    color: #ffffff;
    border-color: var(--accent);
  }}
  .speed-box input {{ width: 96px; }}
  .mono-val {{
    font-variant-numeric: tabular-nums;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-weight: 700;
    color: var(--text);
  }}

  .scrubber-row {{
    display: flex;
    align-items: center;
    gap: 10px;
    margin-top: 10px;
    font-size: 0.8rem;
    color: var(--text-muted);
  }}
  .scrubber-row input[type="range"] {{
    flex: 1;
    accent-color: var(--accent);
  }}

  .beat-bar {{
    margin-top: 12px;
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-left: 4px solid var(--accent);
    border-radius: 9px;
    padding: 10px 12px;
    transition: box-shadow 0.2s ease, border-color 0.2s ease;
  }}
  .beat-bar.guided-active {{
    border-color: var(--accent);
    box-shadow: 0 0 0 2px var(--accent-soft);
  }}
  .beat-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 4px;
  }}
  .beat-tag {{
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--accent);
  }}
  .beat-pills {{
    display: flex;
    gap: 5px;
    flex-wrap: wrap;
  }}
  .beat-pill {{
    cursor: pointer;
    font-size: 0.72rem;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text-muted);
  }}
  .beat-pill.active {{
    background: var(--accent);
    color: #ffffff;
    border-color: var(--accent);
  }}
  .beat-text {{
    margin: 0;
    font-size: 0.86rem;
    color: var(--text);
  }}

  .legend-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 12px;
  }}
  .legend-chip {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: 0.78rem;
    padding: 5px 10px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--surface-alt);
  }}
  .swatch {{
    width: 11px;
    height: 11px;
    border-radius: 3px;
    flex-shrink: 0;
  }}

  .section-title {{
    margin: 0 0 10px;
    font-size: 0.92rem;
    font-weight: 700;
    color: var(--navy);
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }}

  .slider-group {{
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-bottom: 16px;
  }}
  .slider-item {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 12px;
  }}
  .slider-top {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
    margin-bottom: 4px;
  }}
  .slider-label {{
    font-size: 0.85rem;
    font-weight: 600;
  }}
  .slider-val {{
    font-size: 0.85rem;
    color: var(--accent);
  }}
  .slider-item input[type="range"] {{
    width: 100%;
    accent-color: var(--accent);
  }}
  .slider-bounds {{
    display: flex;
    justify-content: space-between;
    font-size: 0.72rem;
    color: var(--text-muted);
    margin-top: 2px;
  }}
  .slider-desc {{
    margin: 4px 0 0;
    font-size: 0.75rem;
    color: var(--text-muted);
  }}

  .telemetry-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }}
  .tel-card {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 9px 10px;
  }}
  .tel-label {{
    font-size: 0.73rem;
    color: var(--text-muted);
    margin-bottom: 2px;
  }}
  .tel-val {{
    font-size: 1.02rem;
    font-weight: 700;
    color: var(--navy);
  }}
  .tel-sub {{
    font-size: 0.7rem;
    color: var(--text-muted);
    margin-top: 2px;
  }}
  .kbd-hint {{
    margin-top: 12px;
    font-size: 0.74rem;
    color: var(--text-muted);
    text-align: center;
  }}
</style>
</head>
<body>
<div class="shell">
  <header class="topbar">
    <div class="title-block">
      <h1>{title_esc}</h1>
      <p>{subtitle_esc}</p>
    </div>
    <div class="badge-row">
      <span class="badge">{domain_esc}</span>
      <span class="badge">{diff_esc}</span>
      <span class="badge">{engine_esc}</span>
      <button id="themeToggle" class="theme-btn" type="button">Theme: Auto</button>
    </div>
  </header>

  <main class="workspace">
    <section class="card">
      <div class="canvas-wrap" id="canvasWrap">
        <canvas id="simCanvas"></canvas>
      </div>

      <div class="transport">
        <button id="playPauseBtn" class="btn btn-primary" type="button">Pause</button>
        <button id="resetBtn" class="btn" type="button">Reset</button>
        <button id="guidedStepsBtn" class="btn btn-guided" type="button" aria-pressed="false">Play Guided Steps</button>
        <div class="speed-box">
          <label for="speedSlider">Speed</label>
          <div class="speed-presets" role="group" aria-label="Speed presets">
            <button type="button" class="speed-preset" data-speed="0.5">0.5x</button>
            <button type="button" class="speed-preset active" data-speed="1">1x</button>
            <button type="button" class="speed-preset" data-speed="2">2x</button>
          </div>
          <input id="speedSlider" type="range" min="0.25" max="2.0" step="0.05" value="1.0">
          <span id="speedReadout" class="mono-val">1.00x</span>
        </div>
      </div>

      <div class="scrubber-row">
        <span>Cycle Phase</span>
        <input id="timeScrubber" type="range" min="0" max="1" step="0.002" value="0">
        <span id="timeReadout" class="mono-val">t = 0.00 s</span>
      </div>

      <div class="beat-bar">
        <div class="beat-header">
          <span class="beat-tag" id="beatHighlight">Storyboard Beat</span>
          <div class="beat-pills" id="beatPills"></div>
        </div>
        <p class="beat-text" id="beatText"></p>
      </div>

      <div class="legend-row" id="legendRow"></div>
    </section>

    <aside class="card">
      <h2 class="section-title">Physical Parameters</h2>
      <div class="slider-group" id="sliderGroup"></div>

      <h2 class="section-title">Live RF Telemetry</h2>
      <div class="telemetry-grid" id="telemetryGrid"></div>

      <p class="kbd-hint">Shortcuts: <strong>Space</strong> Play/Pause &middot; <strong>R</strong> Reset</p>
    </aside>
  </main>
</div>

<script>
(() => {{
  "use strict";
  const CONCEPT = {payload_json};
  const C0 = 2.99792458e8;

  const canvas = document.getElementById("simCanvas");
  const canvasWrap = document.getElementById("canvasWrap");
  const ctx = canvas.getContext("2d");

  const playPauseBtn = document.getElementById("playPauseBtn");
  const resetBtn = document.getElementById("resetBtn");
  const guidedStepsBtn = document.getElementById("guidedStepsBtn");
  const speedSlider = document.getElementById("speedSlider");
  const speedReadout = document.getElementById("speedReadout");
  const speedPresetBtns = Array.from(document.querySelectorAll(".speed-preset"));
  const timeScrubber = document.getElementById("timeScrubber");
  const timeReadout = document.getElementById("timeReadout");
  const beatBar = document.querySelector(".beat-bar");
  const beatHighlight = document.getElementById("beatHighlight");
  const beatText = document.getElementById("beatText");
  const beatPills = document.getElementById("beatPills");
  const legendRow = document.getElementById("legendRow");
  const sliderGroup = document.getElementById("sliderGroup");
  const telemetryGrid = document.getElementById("telemetryGrid");
  const themeToggle = document.getElementById("themeToggle");

  // Theme management (auto -> dark -> light -> auto)
  const themeModes = ["auto", "dark", "light"];
  let themeIdx = 0;
  function applyTheme() {{
    const mode = themeModes[themeIdx];
    if (mode === "auto") {{
      document.documentElement.removeAttribute("data-theme");
      themeToggle.textContent = "Theme: Auto";
    }} else {{
      document.documentElement.setAttribute("data-theme", mode);
      themeToggle.textContent = mode === "dark" ? "Theme: Dark" : "Theme: Light";
    }}
  }}
  themeToggle.addEventListener("click", () => {{
    themeIdx = (themeIdx + 1) % themeModes.length;
    applyTheme();
  }});

  function themePalette() {{
    const s = getComputedStyle(document.documentElement);
    const dark = document.documentElement.getAttribute("data-theme") === "dark" ||
      (!document.documentElement.hasAttribute("data-theme") &&
       window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
    return {{
      dark,
      bg: s.getPropertyValue("--canvas-bg").trim() || (dark ? "#0c1626" : "#ffffff"),
      grid: s.getPropertyValue("--canvas-grid").trim() || (dark ? "#1e2f4a" : "#e2e8f0"),
      axis: s.getPropertyValue("--canvas-axis").trim() || "#64748b",
      text: s.getPropertyValue("--canvas-text").trim() || (dark ? "#e2e8f0" : "#0f2942"),
      blue: dark ? "#38bdf8" : "#0284c7",
      amber: dark ? "#fbbf24" : "#d97706",
      crimson: dark ? "#f87171" : "#dc2626",
      teal: dark ? "#2dd4bf" : "#0d9488",
      violet: dark ? "#a78bfa" : "#7c3aed"
    }};
  }}

  // Build Parameter State + Sliders
  const paramMap = {{}};
  const interactiveSliders = [];
  const defaultValues = {{}};
  CONCEPT.physical_parameters.forEach((p) => {{
    paramMap[p.name] = Number(p.default);
    defaultValues[p.name] = Number(p.default);
    if (p.interactive_slider) {{
      interactiveSliders.push(p);
    }}
  }});

  function formatParamValue(val, step) {{
    if (step >= 1) return Math.round(val).toString();
    if (step >= 0.1) return val.toFixed(1);
    if (step >= 0.01) return val.toFixed(2);
    return val.toFixed(3);
  }}

  const sliderInputs = [];
  interactiveSliders.forEach((p) => {{
    const box = document.createElement("div");
    box.className = "slider-item";

    const top = document.createElement("div");
    top.className = "slider-top";
    const lbl = document.createElement("span");
    lbl.className = "slider-label";
    lbl.textContent = `${{p.label}} (${{p.symbol}})`;
    const valSpan = document.createElement("span");
    valSpan.className = "slider-val mono-val";
    valSpan.textContent = `${{formatParamValue(Number(p.default), Number(p.step))}} ${{p.unit}}`;
    top.appendChild(lbl);
    top.appendChild(valSpan);

    const inp = document.createElement("input");
    inp.type = "range";
    inp.min = p.min;
    inp.max = p.max;
    inp.step = p.step;
    inp.value = p.default;
    inp.addEventListener("input", () => {{
      const v = Number(inp.value);
      paramMap[p.name] = v;
      valSpan.textContent = `${{formatParamValue(v, Number(p.step))}} ${{p.unit}}`;
    }});
    sliderInputs.push({{ inp, param: p, valSpan }});

    const bounds = document.createElement("div");
    bounds.className = "slider-bounds";
    bounds.innerHTML = `<span>${{p.min}} ${{p.unit}}</span><span>${{p.max}} ${{p.unit}}</span>`;

    const desc = document.createElement("p");
    desc.className = "slider-desc";
    desc.textContent = p.description;

    box.appendChild(top);
    box.appendChild(inp);
    box.appendChild(bounds);
    box.appendChild(desc);
    sliderGroup.appendChild(box);
  }});

  function resolveParam(candidates, fallbackIdx, fallbackVal) {{
    for (let i = 0; i < candidates.length; i += 1) {{
      if (Object.prototype.hasOwnProperty.call(paramMap, candidates[i])) {{
        return paramMap[candidates[i]];
      }}
    }}
    if (fallbackIdx >= 0 && fallbackIdx < interactiveSliders.length) {{
      return paramMap[interactiveSliders[fallbackIdx].name];
    }}
    return fallbackVal;
  }}

  // Build Legend
  CONCEPT.visual_elements.forEach((el) => {{
    const chip = document.createElement("div");
    chip.className = "legend-chip";
    chip.title = el.description;
    const sw = document.createElement("span");
    sw.className = "swatch";
    sw.style.background = el.color_hex;
    const txt = document.createElement("span");
    txt.textContent = el.label;
    chip.appendChild(sw);
    chip.appendChild(txt);
    legendRow.appendChild(chip);
  }});

  // Animation State
  let playing = true;
  let speed = 1.0;
  let tNorm = 0.0;
  let lastTimestamp = null;
  let guidedMode = false;

  // Storyboard Beats
  const pillButtons = [];
  CONCEPT.beats.forEach((beat, idx) => {{
    const b = document.createElement("button");
    b.type = "button";
    b.className = "beat-pill";
    b.textContent = `Beat ${{idx + 1}}`;
    b.addEventListener("click", () => {{
      tNorm = Number(beat.t_start);
      timeScrubber.value = tNorm.toFixed(3);
    }});
    beatPills.appendChild(b);
    pillButtons.push(b);
  }});

  function updateBeatDisplay() {{
    const beats = CONCEPT.beats;
    let activeIdx = 0;
    for (let i = 0; i < beats.length; i += 1) {{
      if (tNorm >= beats[i].t_start && tNorm <= beats[i].t_end) {{
        activeIdx = i;
        break;
      }}
    }}
    const active = beats[activeIdx] || {{ highlight: "Motion", narration: CONCEPT.topic_title }};
    if (guidedMode && beats.length > 0) {{
      beatHighlight.textContent = `Guided Step ${{activeIdx + 1}}/${{beats.length}} · ${{active.highlight}}`;
    }} else {{
      beatHighlight.textContent = active.highlight;
    }}
    beatText.textContent = active.narration;
    pillButtons.forEach((btn, i) => {{
      btn.classList.toggle("active", i === activeIdx);
    }});
  }}

  function setSpeed(val) {{
    const clamped = Math.max(0.25, Math.min(2.0, Number(val) || 1.0));
    speed = clamped;
    speedSlider.value = clamped.toFixed(2);
    speedReadout.textContent = `${{clamped.toFixed(2)}}x`;
    speedPresetBtns.forEach((btn) => {{
      const target = Number(btn.getAttribute("data-speed"));
      btn.classList.toggle("active", Math.abs(target - clamped) < 0.03);
    }});
  }}

  function setGuidedMode(enabled) {{
    guidedMode = Boolean(enabled);
    guidedStepsBtn.classList.toggle("active", guidedMode);
    guidedStepsBtn.setAttribute("aria-pressed", guidedMode ? "true" : "false");
    guidedStepsBtn.textContent = guidedMode ? "Stop Guided Steps" : "Play Guided Steps";
    if (beatBar) beatBar.classList.toggle("guided-active", guidedMode);
    if (guidedMode) {{
      const firstBeat = CONCEPT.beats && CONCEPT.beats[0];
      tNorm = firstBeat ? Number(firstBeat.t_start || 0) : 0.0;
      timeScrubber.value = tNorm.toFixed(3);
      playing = true;
      playPauseBtn.textContent = "Pause";
    }}
    updateBeatDisplay();
  }}

  // Transport Controls
  function togglePlay() {{
    playing = !playing;
    playPauseBtn.textContent = playing ? "Pause" : "Play";
  }}
  function resetAll() {{
    setGuidedMode(false);
    tNorm = 0.0;
    setSpeed(1.0);
    sliderInputs.forEach(({{ inp, param, valSpan }}) => {{
      const d = defaultValues[param.name];
      paramMap[param.name] = d;
      inp.value = d;
      valSpan.textContent = `${{formatParamValue(d, Number(param.step))}} ${{param.unit}}`;
    }});
  }}

  playPauseBtn.addEventListener("click", togglePlay);
  resetBtn.addEventListener("click", resetAll);
  guidedStepsBtn.addEventListener("click", () => setGuidedMode(!guidedMode));
  speedPresetBtns.forEach((btn) => {{
    btn.addEventListener("click", () => {{
      setSpeed(Number(btn.getAttribute("data-speed")));
    }});
  }});
  speedSlider.addEventListener("input", () => {{
    setSpeed(Number(speedSlider.value));
  }});
  timeScrubber.addEventListener("input", () => {{
    tNorm = Number(timeScrubber.value);
  }});
  window.addEventListener("keydown", (ev) => {{
    if (ev.target && (ev.target.tagName === "INPUT" || ev.target.tagName === "TEXTAREA")) {{
      return;
    }}
    if (ev.code === "Space") {{
      ev.preventDefault();
      togglePlay();
    }} else if (ev.key === "r" || ev.key === "R") {{
      resetAll();
    }}
  }});

  // HiDPI Canvas Sizing
  let cssWidth = 760;
  let cssHeight = 430;
  function resizeCanvas() {{
    const rect = canvasWrap.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
    cssWidth = Math.max(300, Math.floor(rect.width));
    cssHeight = Math.max(240, Math.floor(rect.height));
    canvas.width = Math.floor(cssWidth * dpr);
    canvas.height = Math.floor(cssHeight * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }}
  window.addEventListener("resize", resizeCanvas);
  if (typeof ResizeObserver !== "undefined") {{
    new ResizeObserver(resizeCanvas).observe(canvasWrap);
  }}
  resizeCanvas();

  // Telemetry helper
  function renderTelemetry(cards) {{
    let htmlStr = "";
    for (let i = 0; i < cards.length; i += 1) {{
      const c = cards[i];
      htmlStr += `<div class="tel-card"><div class="tel-label">${{c.label}}</div><div class="tel-val mono-val">${{c.value}}</div><div class="tel-sub">${{c.sub || ""}}</div></div>`;
    }}
    telemetryGrid.innerHTML = htmlStr;
  }}

  // Drawing Helpers
  function drawGrid(x0, y0, w, h, nx, ny, pal) {{
    ctx.save();
    ctx.strokeStyle = pal.grid;
    ctx.lineWidth = 1;
    for (let i = 0; i <= nx; i += 1) {{
      const x = x0 + (w * i) / nx;
      ctx.beginPath();
      ctx.moveTo(x, y0);
      ctx.lineTo(x, y0 + h);
      ctx.stroke();
    }}
    for (let j = 0; j <= ny; j += 1) {{
      const y = y0 + (h * j) / ny;
      ctx.beginPath();
      ctx.moveTo(x0, y);
      ctx.lineTo(x0 + w, y);
      ctx.stroke();
    }}
    ctx.restore();
  }}

  // Engine 1: Standing Wave on a Transmission Line (Flagship)
  function drawStandingWave(pal) {{
    const gammaMag = Math.max(0, Math.min(0.98, resolveParam(["gamma_mag", "reflection_mag", "rho"], 0, 0.55)));
    const freqGhz = Math.max(0.1, resolveParam(["frequency_ghz", "freq_ghz", "f_ghz"], 1, 2.4));
    const phaseDeg = resolveParam(["gamma_phase_deg", "phase_deg", "theta_gamma"], 2, 0.0);
    const z0 = Math.max(1, paramMap.z0_ohm || 50);
    const epsR = Math.max(1, paramMap.eps_r || 2.2);

    const thetaG = (phaseDeg * Math.PI) / 180;
    const omegaT = 2 * Math.PI * tNorm;

    const splitX = Math.floor(cssWidth * 0.65);
    const padL = 48;
    const padR = 16;
    const padT = 34;
    const padB = 40;
    const wWave = Math.max(160, splitX - padL - padR);
    const hWave = Math.max(120, cssHeight - padT - padB);
    const yMid = padT + hWave * 0.5;
    const yScale = hWave * 0.22; // maps +/-2.15 to panel

    drawGrid(padL, padT, wWave, hWave, 6, 4, pal);

    // Zero line & load plane
    ctx.strokeStyle = pal.axis;
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(padL, yMid);
    ctx.lineTo(padL + wWave, yMid);
    ctx.stroke();

    const nPts = 280;
    const zToX = (zLam) => padL + ((zLam + 1.5) / 1.5) * wWave;
    const vToY = (v) => yMid - v * yScale;

    // Envelope shaded fill
    ctx.save();
    ctx.beginPath();
    for (let i = 0; i <= nPts; i += 1) {{
      const zLam = -1.5 + (1.5 * i) / nPts;
      const bz = 2 * Math.PI * zLam;
      const env = Math.sqrt(1 + gammaMag * gammaMag + 2 * gammaMag * Math.cos(2 * bz + thetaG));
      const x = zToX(zLam);
      const y = vToY(env);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }}
    for (let i = nPts; i >= 0; i -= 1) {{
      const zLam = -1.5 + (1.5 * i) / nPts;
      const bz = 2 * Math.PI * zLam;
      const env = Math.sqrt(1 + gammaMag * gammaMag + 2 * gammaMag * Math.cos(2 * bz + thetaG));
      ctx.lineTo(zToX(zLam), vToY(-env));
    }}
    ctx.closePath();
    ctx.fillStyle = pal.dark ? "rgba(248,113,113,0.12)" : "rgba(220,38,38,0.09)";
    ctx.fill();
    ctx.restore();

    // Envelope dotted curves
    ctx.save();
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 1.2;
    ctx.setLineDash([3, 4]);
    [1, -1].forEach((sgn) => {{
      ctx.beginPath();
      for (let i = 0; i <= nPts; i += 1) {{
        const zLam = -1.5 + (1.5 * i) / nPts;
        const bz = 2 * Math.PI * zLam;
        const env = sgn * Math.sqrt(1 + gammaMag * gammaMag + 2 * gammaMag * Math.cos(2 * bz + thetaG));
        const x = zToX(zLam);
        const y = vToY(env);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }});
    ctx.restore();

    // Vmax & Vmin horizontal guides
    const vMax = 1 + gammaMag;
    const vMin = 1 - gammaMag;
    ctx.save();
    ctx.setLineDash([5, 5]);
    ctx.lineWidth = 1;
    ctx.strokeStyle = pal.teal;
    ctx.beginPath();
    ctx.moveTo(padL, vToY(vMax));
    ctx.lineTo(padL + wWave, vToY(vMax));
    ctx.stroke();
    ctx.strokeStyle = pal.violet;
    ctx.beginPath();
    ctx.moveTo(padL, vToY(vMin));
    ctx.lineTo(padL + wWave, vToY(vMin));
    ctx.stroke();
    ctx.restore();

    // Incident V+(z,t)
    ctx.save();
    ctx.strokeStyle = pal.blue;
    ctx.lineWidth = 1.7;
    ctx.setLineDash([6, 4]);
    ctx.beginPath();
    for (let i = 0; i <= nPts; i += 1) {{
      const zLam = -1.5 + (1.5 * i) / nPts;
      const v = Math.cos(omegaT - 2 * Math.PI * zLam);
      const x = zToX(zLam);
      const y = vToY(v);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }}
    ctx.stroke();
    ctx.restore();

    // Reflected V-(z,t)
    ctx.save();
    ctx.strokeStyle = pal.amber;
    ctx.lineWidth = 1.7;
    ctx.setLineDash([8, 3, 2, 3]);
    ctx.beginPath();
    for (let i = 0; i <= nPts; i += 1) {{
      const zLam = -1.5 + (1.5 * i) / nPts;
      const v = gammaMag * Math.cos(omegaT + 2 * Math.PI * zLam + thetaG);
      const x = zToX(zLam);
      const y = vToY(v);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }}
    ctx.stroke();
    ctx.restore();

    // Total V(z,t)
    ctx.save();
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 2.8;
    ctx.beginPath();
    for (let i = 0; i <= nPts; i += 1) {{
      const zLam = -1.5 + (1.5 * i) / nPts;
      const bz = 2 * Math.PI * zLam;
      const v = Math.cos(omegaT - bz) + gammaMag * Math.cos(omegaT + bz + thetaG);
      const x = zToX(zLam);
      const y = vToY(v);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }}
    ctx.stroke();
    ctx.restore();

    // Load boundary z=0
    const xLoad = zToX(0);
    ctx.strokeStyle = pal.text;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(xLoad, padT);
    ctx.lineTo(xLoad, padT + hWave);
    ctx.stroke();

    // Labels: Vmax, Vmin, lambda/4 bracket, Load & Source
    ctx.fillStyle = pal.teal;
    ctx.font = "600 11px sans-serif";
    ctx.fillText(`Vmax=${{vMax.toFixed(2)}}`, padL + 6, vToY(vMax) - 5);
    ctx.fillStyle = pal.violet;
    ctx.fillText(`Vmin=${{vMin.toFixed(2)}}`, padL + 6, vToY(vMin) - 5);

    // Nearest Vmax and Vmin positions
    let zMaxPos = -thetaG / (4 * Math.PI);
    while (zMaxPos > -0.15) zMaxPos -= 0.5;
    while (zMaxPos < -1.35) zMaxPos += 0.5;
    const zMinPos = zMaxPos - 0.25 >= -1.45 ? zMaxPos - 0.25 : zMaxPos + 0.25;
    const xB1 = zToX(Math.min(zMaxPos, zMinPos));
    const xB2 = zToX(Math.max(zMaxPos, zMinPos));
    const yBr = Math.min(padT + hWave - 14, vToY(-vMax) + 16);
    ctx.strokeStyle = pal.text;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(xB1, yBr);
    ctx.lineTo(xB2, yBr);
    ctx.moveTo(xB1, yBr - 5);
    ctx.lineTo(xB1, yBr + 5);
    ctx.moveTo(xB2, yBr - 5);
    ctx.lineTo(xB2, yBr + 5);
    ctx.stroke();
    ctx.fillStyle = pal.text;
    ctx.textAlign = "center";
    ctx.fillText("\u03bb/4", 0.5 * (xB1 + xB2), yBr + 14);

    ctx.textAlign = "left";
    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.fillText("Standing Wave V(z,t) = V+(z,t) + V-(z,t)", padL, 20);
    ctx.font = "600 11px sans-serif";
    ctx.fillText("Source \u2192", padL + 6, padT + 16);
    ctx.textAlign = "right";
    ctx.fillText("Load z=0 (ZL)", xLoad - 6, padT + 16);
    ctx.textAlign = "center";
    ctx.fillStyle = pal.axis;
    ctx.fillText("Normalized Distance z / \u03bb", padL + wWave * 0.5, cssHeight - 10);

    // Right panel: Complex Gamma / Mini Smith Chart
    const rW = cssWidth - splitX;
    const cx = splitX + rW * 0.5;
    const cy = padT + hWave * 0.48;
    const rad = Math.max(48, Math.min(rW * 0.36, hWave * 0.42));

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.fillText("Complex \u0393-Plane", cx, 20);

    ctx.strokeStyle = pal.grid;
    ctx.lineWidth = 1;
    [0.33, 0.66].forEach((rr) => {{
      ctx.beginPath();
      ctx.arc(cx, cy, rad * rr, 0, 2 * Math.PI);
      ctx.stroke();
    }});
    // r=1 Smith circle inside unit circle
    ctx.beginPath();
    ctx.arc(cx + rad * 0.5, cy, rad * 0.5, 0, 2 * Math.PI);
    ctx.stroke();

    ctx.strokeStyle = pal.text;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, 2 * Math.PI);
    ctx.stroke();

    // Axes
    ctx.strokeStyle = pal.axis;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(cx - rad - 8, cy);
    ctx.lineTo(cx + rad + 8, cy);
    ctx.moveTo(cx, cy - rad - 8);
    ctx.lineTo(cx, cy + rad + 8);
    ctx.stroke();

    // Constant VSWR circle
    ctx.save();
    ctx.strokeStyle = pal.amber;
    ctx.lineWidth = 1.8;
    ctx.setLineDash([5, 4]);
    ctx.beginPath();
    ctx.arc(cx, cy, rad * Math.max(0.02, gammaMag), 0, 2 * Math.PI);
    ctx.stroke();
    ctx.restore();

    // Static Load Gamma_L marker
    const lx = cx + rad * gammaMag * Math.cos(thetaG);
    const ly = cy - rad * gammaMag * Math.sin(thetaG);
    ctx.fillStyle = pal.blue;
    ctx.beginPath();
    ctx.arc(lx, ly, 5, 0, 2 * Math.PI);
    ctx.fill();

    // Rotating phasor Gamma(z,t)
    const rotAng = thetaG - omegaT;
    const px = cx + rad * gammaMag * Math.cos(rotAng);
    const py = cy - rad * gammaMag * Math.sin(rotAng);
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(px, py);
    ctx.stroke();
    ctx.fillStyle = pal.crimson;
    ctx.beginPath();
    ctx.arc(px, py, 5.5, 0, 2 * Math.PI);
    ctx.fill();

    ctx.fillStyle = pal.axis;
    ctx.font = "600 10.5px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(`|\u0393|=${{gammaMag.toFixed(2)}}  \u2220${{phaseDeg.toFixed(0)}}\u00b0`, cx, cy + rad + 22);

    // Telemetry
    const vswr = (1 + gammaMag) / Math.max(1e-6, 1 - gammaMag);
    const rlDb = gammaMag > 1e-6 ? -20 * Math.log10(gammaMag) : 99.9;
    const mlDb = -10 * Math.log10(Math.max(1e-6, 1 - gammaMag * gammaMag));
    const lamMm = (C0 / (freqGhz * 1e9 * Math.sqrt(epsR))) * 1e3;
    const pRefl = gammaMag * gammaMag * 100;
    const pDeliv = 100 - pRefl;

    // Z_L calculation
    const gr = gammaMag * Math.cos(thetaG);
    const gi = gammaMag * Math.sin(thetaG);
    const den = Math.max(1e-6, (1 - gr) * (1 - gr) + gi * gi);
    const zr = z0 * ((1 - gr * gr - gi * gi) / den);
    const zi = z0 * ((2 * gi) / den);

    renderTelemetry([
      {{ label: "Reflection |\u0393|", value: gammaMag.toFixed(3), sub: `\u2220 ${{phaseDeg.toFixed(0)}}\u00b0` }},
      {{ label: "VSWR", value: `${{vswr.toFixed(2)}}:1`, sub: `Vmax/Vmin` }},
      {{ label: "Return Loss", value: `${{rlDb.toFixed(1)}} dB`, sub: "10%->10 dB" }},
      {{ label: "Mismatch Loss", value: `${{mlDb.toFixed(2)}} dB`, sub: `${{pDeliv.toFixed(1)}}% delivered` }},
      {{ label: "Wavelength \u03bb", value: `${{lamMm.toFixed(1)}} mm`, sub: `f=${{freqGhz.toFixed(2)}} GHz` }},
      {{ label: "Load Impedance ZL", value: `${{zr.toFixed(1)}}${{zi >= 0 ? "+" : ""}}${{zi.toFixed(1)}}j \u03a9`, sub: `Z0=${{z0.toFixed(0)}} \u03a9 (${{pRefl.toFixed(1)}}% refl)` }}
    ]);
  }}

  // Engine 2: TE10 Rectangular Waveguide
  function drawWaveguide(pal) {{
    const freqGhz = Math.max(0.5, resolveParam(["frequency_ghz", "freq_ghz"], 0, 10.0));
    const widthMm = Math.max(5.0, resolveParam(["width_a_mm", "a_mm", "width_mm"], 1, 22.86));
    const epsR = Math.max(1.0, resolveParam(["eps_r", "dielectric_eps_r"], 2, 1.0));

    const aM = widthMm * 1e-3;
    const fHz = freqGhz * 1e9;
    const fcHz = C0 / (2 * aM * Math.sqrt(epsR));
    const fcGhz = fcHz / 1e9;
    const propagating = freqGhz > fcGhz;
    const omegaT = 2 * Math.PI * tNorm;

    const padL = 44;
    const padT = 36;
    const padB = 34;
    const splitX = Math.floor(cssWidth * 0.67);
    const wBox = Math.max(160, splitX - padL - 16);
    const hBox = Math.max(130, cssHeight - padT - padB);

    let beta = 0;
    let alpha = 0;
    let lambdaG = Infinity;
    let vpC = Infinity;
    let vgC = 0;
    let zTe = 0;
    if (propagating) {{
      const root = Math.sqrt(Math.max(1e-9, 1 - Math.pow(fcHz / fHz, 2)));
      const k0 = (2 * Math.PI * fHz * Math.sqrt(epsR)) / C0;
      beta = k0 * root;
      lambdaG = ((2 * Math.PI) / beta) * 1e3;
      vpC = 1 / (Math.sqrt(epsR) * root);
      vgC = root / Math.sqrt(epsR);
      zTe = (376.73 / Math.sqrt(epsR)) / root;
    }} else {{
      alpha = (Math.PI / aM) * Math.sqrt(Math.max(1e-9, 1 - Math.pow(fHz / fcHz, 2)));
    }}

    // Draw 2D color-mapped waveguide grid
    const nx = 44;
    const nz = 72;
    const zMaxM = 0.12;
    const cw = wBox / nz;
    const ch = hBox / nx;
    for (let ix = 0; ix < nx; ix += 1) {{
      const trans = Math.sin(Math.PI * ((ix + 0.5) / nx));
      for (let iz = 0; iz < nz; iz += 1) {{
        const zM = ((iz + 0.5) / nz) * zMaxM;
        const val = propagating
          ? trans * Math.cos(omegaT - beta * zM)
          : trans * Math.exp(-alpha * zM) * Math.cos(omegaT);
        const r = val > 0 ? Math.floor(220 * val) : 20;
        const b = val < 0 ? Math.floor(235 * -val) : 35;
        const g = Math.floor(45 + 75 * (1 - Math.abs(val)));
        ctx.fillStyle = `rgb(${{r}},${{g}},${{b}})`;
        ctx.fillRect(padL + iz * cw, padT + hBox - (ix + 1) * ch, cw + 0.7, ch + 0.7);
      }}
    }}

    ctx.strokeStyle = pal.text;
    ctx.lineWidth = 2.5;
    ctx.strokeRect(padL, padT, wBox, hBox);

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(`TE10 Field Ey(x,z,t) — ${{propagating ? "PROPAGATING" : "CUTOFF EVANESCENT"}}`, padL, 20);
    ctx.fillStyle = propagating ? pal.teal : pal.crimson;
    ctx.font = "700 11px sans-serif";
    ctx.fillText(propagating ? "f > fc (Wave propagates)" : "f < fc (Exponential decay!)", padL, cssHeight - 10);

    // Transverse sin(pi*x/a) panel
    const pX = splitX + 26;
    const pW = Math.max(80, cssWidth - pX - 24);
    drawGrid(pX, padT, pW, hBox, 4, 4, pal);
    ctx.strokeStyle = pal.blue;
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    for (let i = 0; i <= 60; i += 1) {{
      const u = i / 60;
      const amp = Math.sin(Math.PI * u);
      const x = pX + amp * pW * 0.9;
      const y = padT + hBox - u * hBox;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }}
    ctx.stroke();
    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Profile sin(\u03c0x/a)", pX + pW * 0.5, 20);

    renderTelemetry([
      {{ label: "Cutoff fc", value: `${{fcGhz.toFixed(2)}} GHz`, sub: `a=${{widthMm.toFixed(2)}} mm` }},
      {{ label: "Operating Mode", value: propagating ? "Propagating" : "EVANESCENT", sub: `f=${{freqGhz.toFixed(2)}} GHz` }},
      {{ label: "Guide Wavelength \u03bbg", value: propagating ? `${{lambdaG.toFixed(1)}} mm` : "\u221e (Cutoff)", sub: `\u03b5r=${{epsR.toFixed(2)}}` }},
      {{ label: "Phase Velocity vp/c", value: propagating ? `${{vpC.toFixed(2)}}c` : "\u221e", sub: "vp > c" }},
      {{ label: "Group Velocity vg/c", value: `${{vgC.toFixed(2)}}c`, sub: "Energy velocity" }},
      {{ label: "Wave Impedance ZTE", value: propagating ? `${{zTe.toFixed(0)}} \u03a9` : "Reactive", sub: "TE10 mode" }}
    ]);
  }}

  // Engine 3: Smith Chart Stub Matching
  function drawSmithStub(pal) {{
    const rNorm = Math.max(0.05, resolveParam(["r_norm", "r_l"], 0, 1.6));
    const xNorm = resolveParam(["x_norm", "x_l"], 1, 1.2);
    const freqGhz = Math.max(0.1, resolveParam(["frequency_ghz", "freq_ghz"], 2, 2.4));

    // Gamma_L = (z - 1)/(z + 1)
    const dRe = rNorm + 1;
    const dIm = xNorm;
    const d2 = dRe * dRe + dIm * dIm;
    const gRe = ((rNorm - 1) * dRe + xNorm * dIm) / d2;
    const gIm = (xNorm * dRe - (rNorm - 1) * dIm) / d2;
    const gMag = Math.hypot(gRe, gIm);
    const vswr = (1 + gMag) / Math.max(1e-6, 1 - gMag);

    // y_L opposite on Smith chart
    const yRe = -gRe;
    const yIm = -gIm;
    const bMag = (2 * gMag) / Math.sqrt(Math.max(1e-6, 1 - gMag * gMag));
    // Gamma for y = 1 + j*bMag -> (1 - y)/(1 + y) = -j*b / (2 + j*b)
    const yDen = 4 + bMag * bMag;
    const g1Re = -(bMag * bMag) / yDen;
    const g1Im = -(2 * bMag) / yDen;

    const angY = Math.atan2(yIm, yRe);
    const angG1 = Math.atan2(g1Im, g1Re);
    let cwDelta = (angY - angG1) % (2 * Math.PI);
    if (cwDelta < 0) cwDelta += 2 * Math.PI;
    const dLam = cwDelta / (4 * Math.PI);
    let betaL = Math.atan(-bMag) % Math.PI;
    if (betaL < 0) betaL += Math.PI;
    const lStubLam = betaL / (2 * Math.PI);

    const cx = cssWidth * 0.42;
    const cy = cssHeight * 0.52;
    const rad = Math.min(cssWidth * 0.32, cssHeight * 0.40);

    // Constant-r circles
    [0, 0.5, 1.0, 2.0].forEach((r) => {{
      ctx.strokeStyle = r === 1.0 ? pal.teal : (r === 0 ? pal.text : pal.grid);
      ctx.lineWidth = r === 0 ? 1.8 : 1.1;
      ctx.beginPath();
      ctx.arc(cx + rad * (r / (1 + r)), cy, rad * (1 / (1 + r)), 0, 2 * Math.PI);
      ctx.stroke();
    }});
    // g=1 circle
    ctx.save();
    ctx.strokeStyle = pal.teal;
    ctx.lineWidth = 1.8;
    ctx.setLineDash([5, 4]);
    ctx.beginPath();
    ctx.arc(cx - rad * 0.5, cy, rad * 0.5, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.restore();

    // Real axis
    ctx.strokeStyle = pal.axis;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(cx - rad, cy);
    ctx.lineTo(cx + rad, cy);
    ctx.stroke();

    // Constant VSWR circle
    ctx.save();
    ctx.strokeStyle = pal.amber;
    ctx.lineWidth = 1.8;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.arc(cx, cy, rad * gMag, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.restore();

    // Rotation arc from y_L to g=1
    ctx.strokeStyle = pal.amber;
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    for (let i = 0; i <= 48; i += 1) {{
      const a = angY - (cwDelta * i) / 48;
      const px = cx + rad * gMag * Math.cos(a);
      const py = cy - rad * gMag * Math.sin(a);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }}
    ctx.stroke();

    // Susceptance cancellation line to (1+j0)
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    ctx.moveTo(cx + rad * g1Re, cy - rad * g1Im);
    ctx.lineTo(cx, cy);
    ctx.stroke();

    // Points z_L, y_L, g=1, origin
    const pts = [
      {{ x: gRe, y: gIm, c: pal.blue, lbl: "zL" }},
      {{ x: yRe, y: yIm, c: pal.amber, lbl: "yL" }},
      {{ x: g1Re, y: g1Im, c: pal.teal, lbl: "g=1" }},
      {{ x: 0, y: 0, c: pal.crimson, lbl: "1+j0" }}
    ];
    pts.forEach((p) => {{
      const px = cx + rad * p.x;
      const py = cy - rad * p.y;
      ctx.fillStyle = p.c;
      ctx.beginPath();
      ctx.arc(px, py, 5.5, 0, 2 * Math.PI);
      ctx.fill();
      ctx.fillStyle = pal.text;
      ctx.font = "700 11px sans-serif";
      ctx.fillText(p.lbl, px + 8, py - 6);
    }});

    // Animated cursor along matching path
    let curX = 0;
    let curY = 0;
    if (tNorm < 0.55) {{
      const f = tNorm / 0.55;
      const a = angY - f * cwDelta;
      curX = gMag * Math.cos(a);
      curY = gMag * Math.sin(a);
    }} else {{
      const f = (tNorm - 0.55) / 0.45;
      curX = g1Re * (1 - f);
      curY = g1Im * (1 - f);
    }}
    ctx.fillStyle = pal.crimson;
    ctx.beginPath();
    ctx.arc(cx + rad * curX, cy - rad * curY, 7.5, 0, 2 * Math.PI);
    ctx.fill();

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("Smith Chart Single-Stub Matching Trajectory", 20, 22);

    const yReal = rNorm / (rNorm * rNorm + xNorm * xNorm);
    const yImag = -xNorm / (rNorm * rNorm + xNorm * xNorm);
    renderTelemetry([
      {{ label: "Normalized Load zL", value: `${{rNorm.toFixed(2)}}${{xNorm >= 0 ? "+" : ""}}${{xNorm.toFixed(2)}}j`, sub: `f=${{freqGhz.toFixed(2)}} GHz` }},
      {{ label: "Admittance yL", value: `${{yReal.toFixed(2)}}${{yImag >= 0 ? "+" : ""}}${{yImag.toFixed(2)}}j`, sub: "1 / zL" }},
      {{ label: "Reflection |\u0393|", value: gMag.toFixed(3), sub: `VSWR ${{vswr.toFixed(2)}}:1` }},
      {{ label: "Stub Distance d", value: `${{dLam.toFixed(3)}} \u03bb`, sub: "Toward generator" }},
      {{ label: "Open Stub Length l", value: `${{lStubLam.toFixed(3)}} \u03bb`, sub: `bs=${{(-bMag).toFixed(2)}}` }},
      {{ label: "Final Match", value: "1.00 + j0.00", sub: "VSWR = 1.00:1" }}
    ]);
  }}

  // Engine 4: Phased Array Beam Steering
  function drawPhasedArray(pal) {{
    const steerDeg = Math.max(-60, Math.min(60, resolveParam(["steer_angle_deg", "theta0_deg"], 0, 25)));
    const dLam = Math.max(0.2, Math.min(1.2, resolveParam(["element_spacing_lambda", "d_lambda"], 1, 0.5)));
    const nElem = Math.max(2, Math.min(16, Math.round(resolveParam(["num_elements", "n_elements"], 2, 8))));

    const theta0 = (steerDeg * Math.PI) / 180;
    const dPhi = -2 * Math.PI * dLam * Math.sin(theta0);
    const omegaT = 2 * Math.PI * tNorm;
    const dMax = 1 / (1 + Math.abs(Math.sin(theta0)));
    const grating = dLam >= dMax;
    const dirLin = Math.max(1, 2 * nElem * Math.min(dLam, 0.95) * Math.cos(theta0));
    const dirDbi = 10 * Math.log10(dirLin);

    const splitX = Math.floor(cssWidth * 0.58);
    const padL = 24;
    const padT = 36;
    const padB = 30;
    const wF = Math.max(140, splitX - padL - 14);
    const hF = Math.max(140, cssHeight - padT - padB);

    // 2D interference field
    const nx = 54;
    const ny = 42;
    const cw = wF / nx;
    const ch = hF / ny;
    for (let iy = 0; iy < ny; iy += 1) {{
      const yf = 0.2 + (iy / ny) * 5.6;
      for (let ix = 0; ix < nx; ix += 1) {{
        const xf = -4.2 + (ix / nx) * 8.4;
        let sum = 0;
        for (let k = 0; k < nElem; k += 1) {{
          const xe = (k - 0.5 * (nElem - 1)) * dLam;
          const r = Math.hypot(xf - xe, yf);
          sum += Math.cos(omegaT - 2 * Math.PI * r + k * dPhi) / Math.sqrt(r + 0.35);
        }}
        const val = Math.max(-1, Math.min(1, sum / Math.sqrt(nElem)));
        const rC = val > 0 ? Math.floor(225 * val) : 18;
        const bC = val < 0 ? Math.floor(235 * -val) : 35;
        const gC = Math.floor(45 + 75 * (1 - Math.abs(val)));
        ctx.fillStyle = `rgb(${{rC}},${{gC}},${{bC}})`;
        ctx.fillRect(padL + ix * cw, padT + hF - (iy + 1) * ch, cw + 0.8, ch + 0.8);
      }}
    }}

    // Elements & beam direction ray
    const ox = padL + wF * 0.5;
    const oy = padT + hF - 8;
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.setLineDash([6, 4]);
    ctx.beginPath();
    ctx.moveTo(ox, oy);
    ctx.lineTo(ox + hF * 0.85 * Math.sin(theta0), oy - hF * 0.85 * Math.cos(theta0));
    ctx.stroke();
    ctx.setLineDash([]);

    for (let k = 0; k < nElem; k += 1) {{
      const xe = (k - 0.5 * (nElem - 1)) * dLam;
      const px = padL + ((xe + 4.2) / 8.4) * wF;
      ctx.fillStyle = "#fbbf24";
      ctx.beginPath();
      ctx.arc(px, oy, 4, 0, 2 * Math.PI);
      ctx.fill();
    }}

    // Right: Polar Array Factor
    const pcx = splitX + (cssWidth - splitX) * 0.5;
    const pcy = padT + hF * 0.72;
    const prad = Math.min((cssWidth - splitX) * 0.4, hF * 0.62);

    ctx.strokeStyle = pal.grid;
    ctx.lineWidth = 1;
    [0.33, 0.66, 1.0].forEach((rr) => {{
      ctx.beginPath();
      ctx.arc(pcx, pcy, prad * rr, Math.PI, 2 * Math.PI);
      ctx.stroke();
    }});
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    for (let i = 0; i <= 180; i += 1) {{
      const th = -Math.PI * 0.5 + (Math.PI * i) / 180;
      const psi = 2 * Math.PI * dLam * Math.sin(th) + dPhi;
      const den = Math.sin(psi * 0.5);
      const af = Math.abs(den) < 1e-6 ? 1 : Math.abs(Math.sin(nElem * psi * 0.5) / (nElem * den));
      const r = prad * af;
      const px = pcx + r * Math.sin(th);
      const py = pcy - r * Math.cos(th);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }}
    ctx.stroke();

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("2D Radiating Wavefronts", padL, 22);
    ctx.textAlign = "center";
    ctx.fillText("Polar Array Factor |AF(\u03b8)|", pcx, 22);
    if (grating) {{
      ctx.fillStyle = pal.crimson;
      ctx.fillText("WARNING: Grating Lobe Active!", pcx, pcy + 24);
    }}

    renderTelemetry([
      {{ label: "Steer Angle \u03b80", value: `${{steerDeg.toFixed(1)}}\u00b0`, sub: `N=${{nElem}} elements` }},
      {{ label: "Phase Shift \u0394\u03c6", value: `${{((dPhi * 180) / Math.PI).toFixed(1)}}\u00b0`, sub: "Per element" }},
      {{ label: "Spacing d/\u03bb", value: `${{dLam.toFixed(2)}} \u03bb`, sub: `Max=${{dMax.toFixed(2)}} \u03bb` }},
      {{ label: "Grating Lobe", value: grating ? "ACTIVE" : "None", sub: grating ? "Reduce d/\u03bb!" : "Clean beam" }},
      {{ label: "Est. Directivity", value: `${{dirDbi.toFixed(1)}} dBi`, sub: "ULA aperture" }},
      {{ label: "Beamwidth", value: `${{(50.8 / (nElem * dLam * Math.max(0.3, Math.cos(theta0)))).toFixed(1)}}\u00b0`, sub: "Approx HPBW" }}
    ]);
  }}

  // Engine 5: 5G MIMO DGS Isolation
  function drawMimoDgs(pal) {{
    const dgsDb = Math.max(0, Math.min(35, resolveParam(["dgs_depth_db", "isolation_boost_db"], 0, 18)));
    const spacingLam = Math.max(0.15, Math.min(1.0, resolveParam(["spacing_lambda", "d_lambda"], 1, 0.35)));
    const freqGhz = Math.max(0.5, resolveParam(["frequency_ghz", "freq_ghz"], 2, 3.5));

    const baseS21 = -10.5 - 16 * (spacingLam - 0.15);
    const s21Db = baseS21 - dgsDb;
    const s11Db = -16.5 - 0.1 * dgsDb;
    const s21Lin = Math.pow(10, s21Db / 20);
    const s11Lin = Math.pow(10, s11Db / 20);
    const ecc = Math.min(0.5, Math.pow(2 * s11Lin * s21Lin, 2) / Math.max(1e-6, Math.pow(1 - s11Lin * s11Lin - s21Lin * s21Lin, 2)));

    const padL = 24;
    const padT = 36;
    const padB = 30;
    const wF = cssWidth - padL - 24;
    const hF = cssHeight - padT - padB;
    const omegaT = 2 * Math.PI * tNorm;

    const nx = 68;
    const ny = 34;
    const cw = wF / nx;
    const ch = hF / ny;
    const k = 2 * Math.PI * 2.2 * (freqGhz / 3.5);
    for (let iy = 0; iy < ny; iy += 1) {{
      const y = -0.55 + (iy / ny) * 1.1;
      for (let ix = 0; ix < nx; ix += 1) {{
        const x = -1.0 + (ix / nx) * 2.0;
        const r1 = Math.hypot(x + 0.52, y);
        const sig = 1 / (1 + Math.exp(-28 * x));
        const dgsFac = (1 - sig) + sig * Math.pow(10, -dgsDb / 28);
        const val = Math.cos(omegaT - k * r1) * Math.exp(-1.1 * r1) * dgsFac;
        const rC = val > 0 ? Math.floor(220 * val) : 20;
        const bC = val < 0 ? Math.floor(230 * -val) : 35;
        const gC = Math.floor(45 + 75 * (1 - Math.abs(val)));
        ctx.fillStyle = `rgb(${{rC}},${{gC}},${{bC}})`;
        ctx.fillRect(padL + ix * cw, padT + hF - (iy + 1) * ch, cw + 0.8, ch + 0.8);
      }}
    }}

    // Draw Port 1, Port 2, DGS slot
    const xToP = (x) => padL + ((x + 1) / 2) * wF;
    const yToP = (y) => padT + ((0.55 - y) / 1.1) * hF;
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2.4;
    ctx.strokeRect(xToP(-0.72), yToP(0.24), xToP(-0.32) - xToP(-0.72), yToP(-0.24) - yToP(0.24));
    ctx.strokeRect(xToP(0.32), yToP(0.24), xToP(0.72) - xToP(0.32), yToP(-0.24) - yToP(0.24));

    ctx.fillStyle = "#0f172a";
    ctx.fillRect(xToP(-0.05), yToP(0.35), xToP(0.05) - xToP(-0.05), yToP(-0.35) - yToP(0.35));
    ctx.strokeStyle = "#fbbf24";
    ctx.strokeRect(xToP(-0.05), yToP(0.35), xToP(0.05) - xToP(-0.05), yToP(-0.35) - yToP(0.35));

    ctx.fillStyle = "#ffffff";
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Port 1 (Tx)", xToP(-0.52), yToP(0.28));
    ctx.fillText("Port 2 (Rx)", xToP(0.52), yToP(0.28));
    ctx.fillStyle = "#fbbf24";
    ctx.fillText("DGS Slot", xToP(0), yToP(0.41));

    ctx.fillStyle = pal.text;
    ctx.textAlign = "left";
    ctx.fillText("5G MIMO Surface-Wave Coupling & DGS Attenuation", padL, 22);

    renderTelemetry([
      {{ label: "Isolated |S21|", value: `${{s21Db.toFixed(1)}} dB`, sub: `No DGS: ${{baseS21.toFixed(1)}} dB` }},
      {{ label: "DGS Depth", value: `${{dgsDb.toFixed(1)}} dB`, sub: "Stopband rejection" }},
      {{ label: "Return Loss |S11|", value: `${{s11Db.toFixed(1)}} dB`, sub: "Port match" }},
      {{ label: "ECC", value: ecc.toFixed(4), sub: "Target < 0.05" }},
      {{ label: "Edge Spacing", value: `${{spacingLam.toFixed(2)}} \u03bb`, sub: `f=${{freqGhz.toFixed(2)}} GHz` }},
      {{ label: "Isolation Gain", value: `+${{dgsDb.toFixed(1)}} dB`, sub: "Coupling suppressed" }}
    ]);
  }}

  // Engine 6: GPR Gaussian Monocycle Pulse
  function drawGprPulse(pal) {{
    const epsR = Math.max(1, Math.min(30, resolveParam(["soil_eps_r", "eps_r"], 0, 9.0)));
    const depthM = Math.max(0.2, Math.min(4.0, resolveParam(["target_depth_m", "depth_m"], 1, 1.2)));
    const fcGhz = Math.max(0.1, Math.min(3.0, resolveParam(["center_freq_ghz", "frequency_ghz"], 2, 0.8)));

    const vSoil = C0 / Math.sqrt(epsR);
    const t2WayNs = ((2 * depthM) / vSoil) * 1e9;
    const sigmaZ = Math.max(0.06, (0.18 * (0.8 / fcGhz)) / Math.sqrt(epsR / 4));
    const maxDepth = Math.max(2.2, depthM * 1.45);

    const s = tNorm * 2 * depthM;
    const zPulse = s <= depthM ? s : 2 * depthM - s;
    const dir = s <= depthM ? 1 : -1;
    const amp = s <= depthM ? 1.0 : -0.72;

    const splitX = Math.floor(cssWidth * 0.48);
    const padL = 48;
    const padT = 36;
    const padB = 34;
    const w1 = Math.max(120, splitX - padL - 16);
    const h1 = Math.max(130, cssHeight - padT - padB);

    drawGrid(padL, padT, w1, h1, 4, 5, pal);
    const dToY = (z) => padT + (z / maxDepth) * h1;
    const aToX = (a) => padL + w1 * 0.5 + a * w1 * 0.38;

    // Target line
    const yTgt = dToY(depthM);
    ctx.save();
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 2.2;
    ctx.setLineDash([6, 4]);
    ctx.beginPath();
    ctx.moveTo(padL, yTgt);
    ctx.lineTo(padL + w1, yTgt);
    ctx.stroke();
    ctx.restore();
    ctx.fillStyle = pal.crimson;
    ctx.font = "700 11px sans-serif";
    ctx.fillText(`Target d=${{depthM.toFixed(2)}} m`, padL + 6, yTgt - 6);

    // Monocycle depth pulse
    ctx.strokeStyle = pal.blue;
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    for (let i = 0; i <= 180; i += 1) {{
      const z = (i / 180) * maxDepth;
      const u = (z - zPulse) / sigmaZ;
      const wv = amp * dir * (-2 * u) * Math.exp(-u * u) * 1.16;
      const px = aToX(wv);
      const py = dToY(z);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }}
    ctx.stroke();

    // Right: A-Scan time trace
    const ax0 = splitX + 36;
    const aw = Math.max(120, cssWidth - ax0 - 20);
    const tMaxNs = Math.max(30, t2WayNs * 1.5);
    const sigmaT = Math.max(0.3, 0.45 / fcGhz);
    drawGrid(ax0, padT, aw, h1, 5, 4, pal);

    ctx.strokeStyle = pal.text;
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    for (let i = 0; i <= 200; i += 1) {{
      const t = (i / 200) * tMaxNs;
      const tx = (t - 2.0) / sigmaT;
      const rx = (t - (2.0 + t2WayNs)) / sigmaT;
      const val = -2 * tx * Math.exp(-tx * tx) * 1.16 - 0.68 * (-2 * rx * Math.exp(-rx * rx) * 1.16);
      const px = ax0 + (t / tMaxNs) * aw;
      const py = padT + h1 * 0.5 - val * h1 * 0.36;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }}
    ctx.stroke();

    const tCur = Math.min(tMaxNs, tNorm * (t2WayNs + 4.0));
    const curPx = ax0 + (tCur / tMaxNs) * aw;
    ctx.strokeStyle = pal.amber;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(curPx, padT);
    ctx.lineTo(curPx, padT + h1);
    ctx.stroke();

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("Soil Monocycle Pulse", padL, 22);
    ctx.fillText("Rx A-Scan Echo Trace", ax0, 22);

    renderTelemetry([
      {{ label: "Soil Permittivity \u03b5r", value: epsR.toFixed(1), sub: "Relative dielectric" }},
      {{ label: "Velocity v_soil", value: `${{(vSoil / 1e9).toFixed(3)}} m/ns`, sub: "c / sqrt(\u03b5r)" }},
      {{ label: "Target Depth d", value: `${{depthM.toFixed(2)}} m`, sub: "Buried reflector" }},
      {{ label: "Two-Way Time", value: `${{t2WayNs.toFixed(2)}} ns`, sub: "Tx to Rx echo" }},
      {{ label: "Center Freq fc", value: `${{fcGhz.toFixed(2)}} GHz`, sub: "Monocycle peak" }},
      {{ label: "Wave Direction", value: dir > 0 ? "Downward" : "Reflected Up", sub: `z=${{zPulse.toFixed(2)}} m` }}
    ]);
  }}

  // Engine 7: Generic RF Wave
  function drawGenericWave(pal) {{
    const p1 = interactiveSliders[0] ? paramMap[interactiveSliders[0].name] : 2.4;
    const p2 = interactiveSliders[1] ? paramMap[interactiveSliders[1].name] : 2.2;
    const p3 = interactiveSliders[2] ? paramMap[interactiveSliders[2].name] : 0.0;

    const freqGhz = Math.max(0.2, p1 > 0 ? p1 : 2.4);
    const epsR = Math.max(1.0, Math.min(16.0, p2 >= 1.0 ? p2 : 2.2));
    const att = Math.max(0.0, Math.min(6.0, Math.abs(p3) * 0.05));
    const eta = 376.73 / Math.sqrt(epsR);
    const lamMm = (C0 / (freqGhz * 1e9 * Math.sqrt(epsR))) * 1e3;
    const vpC = 1 / Math.sqrt(epsR);
    const omegaT = 2 * Math.PI * tNorm;

    const splitX = Math.floor(cssWidth * 0.66);
    const padL = 44;
    const padT = 36;
    const padB = 34;
    const wW = Math.max(160, splitX - padL - 16);
    const hW = Math.max(130, cssHeight - padT - padB);
    const yMid = padT + hW * 0.5;
    const ySc = hW * 0.36;

    drawGrid(padL, padT, wW, hW, 6, 4, pal);
    ctx.strokeStyle = pal.axis;
    ctx.beginPath();
    ctx.moveTo(padL, yMid);
    ctx.lineTo(padL + wW, yMid);
    ctx.stroke();

    const nPts = 220;
    // E-field
    ctx.strokeStyle = pal.blue;
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    for (let i = 0; i <= nPts; i += 1) {{
      const z = (i / nPts) * 2.5;
      const env = Math.exp(-att * 0.15 * z);
      const val = env * Math.cos(omegaT - 2 * Math.PI * z);
      const x = padL + (z / 2.5) * wW;
      const y = yMid - val * ySc;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }}
    ctx.stroke();

    // H-field
    ctx.save();
    ctx.strokeStyle = pal.teal;
    ctx.lineWidth = 2.0;
    ctx.setLineDash([6, 4]);
    ctx.beginPath();
    for (let i = 0; i <= nPts; i += 1) {{
      const z = (i / nPts) * 2.5;
      const env = Math.exp(-att * 0.15 * z);
      const val = 0.72 * env * Math.cos(omegaT - 2 * Math.PI * z - 0.12);
      const x = padL + (z / 2.5) * wW;
      const y = yMid - val * ySc;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }}
    ctx.stroke();
    ctx.restore();

    // Phasor circle
    const cx = splitX + (cssWidth - splitX) * 0.5;
    const cy = padT + hW * 0.5;
    const rad = Math.min((cssWidth - splitX) * 0.36, hW * 0.38);
    ctx.strokeStyle = pal.text;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + rad * Math.cos(omegaT), cy - rad * Math.sin(omegaT));
    ctx.stroke();

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("Coupled E(z,t) & H(z,t) RF Wave", padL, 22);
    ctx.textAlign = "center";
    ctx.fillText("Time-Harmonic Phasor", cx, 22);

    renderTelemetry([
      {{ label: "Frequency", value: `${{freqGhz.toFixed(2)}} GHz`, sub: "Carrier" }},
      {{ label: "Wavelength \u03bb", value: `${{lamMm.toFixed(1)}} mm`, sub: `\u03b5r=${{epsR.toFixed(2)}}` }},
      {{ label: "Intrinsic Impedance \u03b7", value: `${{eta.toFixed(1)}} \u03a9`, sub: "E / H ratio" }},
      {{ label: "Phase Velocity", value: `${{vpC.toFixed(2)}}c`, sub: "c / sqrt(\u03b5r)" }}
    ]);
  }}

  // Engine 8: Dipole & Microstrip Patch Antenna Radiation
  function drawDipolePatchRadiation(pal) {{
    const lenLam = Math.max(0.1, Math.min(1.5, resolveParam(["electrical_length_lambda", "dipole_length_lambda"], 0, 0.5)));
    const freqGhz = Math.max(0.2, Math.min(20.0, resolveParam(["frequency_ghz", "freq_ghz"], 1, 2.45)));
    const isPatch = resolveParam(["antenna_mode", "patch_mode"], 2, 0) >= 0.5;

    const omegaT = 2 * Math.PI * tNorm;
    const lamMm = (C0 / (freqGhz * 1e9)) * 1e3;
    const physLenMm = lenLam * lamMm;
    const kL2 = Math.PI * lenLam;

    function ePlanePattern(theta) {{
      // theta measured from broadside (0 = broadside/zenith, +/-pi/2 = endfire)
      if (isPatch) {{
        // Broadside TM100 patch over ground plane: upper hemisphere radiates strongly
        const cosT = Math.cos(theta);
        if (cosT < 0) {{
          return 0.08 * Math.abs(cosT);
        }}
        const sinT = Math.sin(theta);
        const slotFactor = Math.abs(Math.cos(0.5 * Math.PI * Math.min(1.2, lenLam * 2.0) * sinT));
        return Math.max(0, Math.min(1, slotFactor * Math.pow(cosT, 0.65)));
      }}
      // Thin-wire center-fed dipole: theta_axis = pi/2 - theta
      const sinAxis = Math.cos(theta);
      const cosAxis = Math.sin(theta);
      if (Math.abs(sinAxis) < 1e-4) return 0;
      const num = Math.cos(kL2 * cosAxis) - Math.cos(kL2);
      return Math.abs(num / sinAxis);
    }}

    // Normalize dipole E-plane peak
    let ePeak = 1e-6;
    for (let i = 0; i <= 180; i += 1) {{
      const th = -Math.PI + (2 * Math.PI * i) / 180;
      const v = ePlanePattern(th);
      if (v > ePeak) ePeak = v;
    }}

    const splitX = Math.floor(cssWidth * 0.52);
    const padL = 20;
    const padT = 34;
    const padB = 28;
    const wL = Math.max(150, splitX - padL - 12);
    const hL = Math.max(140, cssHeight - padT - padB);
    const cxL = padL + wL * 0.5;
    const cyL = isPatch ? padT + hL * 0.72 : padT + hL * 0.5;
    const maxR = Math.min(wL * 0.45, isPatch ? hL * 0.62 : hL * 0.44);

    // Expanding electromagnetic wavefront rings weighted by pattern
    const nRings = 5;
    for (let rIdx = 0; rIdx < nRings; rIdx += 1) {{
      const frac = ((rIdx / nRings) + tNorm) % 1.0;
      const rr = 14 + frac * maxR;
      const fade = Math.max(0.08, 1 - frac * 0.85);
      const pol = Math.cos(2 * Math.PI * (frac * 2.0 - tNorm));
      ctx.save();
      ctx.strokeStyle = pol >= 0 ? pal.blue : pal.crimson;
      ctx.globalAlpha = fade * 0.75;
      ctx.lineWidth = 2.1;
      ctx.beginPath();
      const angStart = isPatch ? -Math.PI * 0.5 : -Math.PI;
      const angEnd = isPatch ? Math.PI * 0.5 : Math.PI;
      const steps = 96;
      for (let i = 0; i <= steps; i += 1) {{
        const th = angStart + ((angEnd - angStart) * i) / steps;
        const gain = ePlanePattern(th) / ePeak;
        const rMod = rr * (0.35 + 0.65 * gain);
        const px = isPatch ? cxL + rMod * Math.sin(th) : cxL + rMod * Math.cos(th);
        const py = isPatch ? cyL - rMod * Math.cos(th) : cyL - rMod * Math.sin(th);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }}
      ctx.stroke();
      ctx.restore();
    }}

    // Draw antenna geometry + oscillating current
    const iPulse = Math.cos(omegaT);
    if (isPatch) {{
      const gndW = wL * 0.72;
      const patW = wL * 0.42;
      const subH = 18;
      // Ground plane
      ctx.fillStyle = pal.axis;
      ctx.fillRect(cxL - gndW * 0.5, cyL + subH, gndW, 5);
      // Dielectric substrate
      ctx.fillStyle = pal.dark ? "rgba(56,189,248,0.18)" : "rgba(2,132,199,0.14)";
      ctx.fillRect(cxL - gndW * 0.46, cyL, gndW * 0.92, subH);
      // Copper patch
      ctx.fillStyle = pal.amber;
      ctx.fillRect(cxL - patW * 0.5, cyL - 4, patW, 5);
      // Fringing E-field arcs at radiating edges
      ctx.strokeStyle = iPulse >= 0 ? pal.crimson : pal.blue;
      ctx.lineWidth = 2.2;
      [-1, 1].forEach((side) => {{
        const ex = cxL + side * patW * 0.5;
        ctx.beginPath();
        ctx.arc(ex, cyL + subH * 0.4, 12 + Math.abs(iPulse) * 6, -Math.PI * 0.85, Math.PI * 0.35);
        ctx.stroke();
      }});
      // Oscillating surface current profile above patch
      ctx.strokeStyle = pal.teal;
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      for (let i = 0; i <= 40; i += 1) {{
        const u = i / 40;
        const x = cxL - patW * 0.5 + u * patW;
        const y = cyL - 10 - Math.sin(Math.PI * u) * iPulse * 24;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }}
      ctx.stroke();
      ctx.fillStyle = pal.text;
      ctx.font = "600 11px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("Patch TM100 Fringing Slots & GND", cxL, cyL + subH + 20);
    }} else {{
      const rodHalf = Math.min(hL * 0.36, 48 + lenLam * 52);
      // Dipole metallic arms
      ctx.strokeStyle = pal.amber;
      ctx.lineWidth = 5;
      ctx.beginPath();
      ctx.moveTo(cxL, cyL - rodHalf);
      ctx.lineTo(cxL, cyL - 5);
      ctx.moveTo(cxL, cyL + 5);
      ctx.lineTo(cxL, cyL + rodHalf);
      ctx.stroke();
      // Feed point
      ctx.fillStyle = pal.crimson;
      ctx.beginPath();
      ctx.arc(cxL, cyL, 4.5, 0, 2 * Math.PI);
      ctx.fill();
      // Standing-wave current distribution I(z,t) overlaid along dipole
      ctx.strokeStyle = pal.teal;
      ctx.lineWidth = 2.6;
      ctx.beginPath();
      for (let i = 0; i <= 60; i += 1) {{
        const u = -1 + (2 * i) / 60; // -1..+1
        const z = u * (lenLam * 0.5);
        const curr = Math.sin(Math.PI * (lenLam - 2 * Math.abs(z))) * iPulse;
        const x = cxL + curr * 32;
        const y = cyL - u * rodHalf;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }}
      ctx.stroke();
      // Tip charge signs
      ctx.fillStyle = iPulse >= 0 ? pal.crimson : pal.blue;
      ctx.font = "700 13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(iPulse >= 0 ? "+" : "\u2212", cxL, cyL - rodHalf - 8);
      ctx.fillStyle = iPulse >= 0 ? pal.blue : pal.crimson;
      ctx.fillText(iPulse >= 0 ? "\u2212" : "+", cxL, cyL + rodHalf + 16);
    }}

    // Right panel: Polar E-Plane & H-Plane Radiation Pattern
    const pcx = splitX + (cssWidth - splitX) * 0.5;
    const pcy = padT + hL * 0.52;
    const prad = Math.min((cssWidth - splitX) * 0.40, hL * 0.44);

    ctx.strokeStyle = pal.grid;
    ctx.lineWidth = 1;
    [0.33, 0.66, 1.0].forEach((rr) => {{
      ctx.beginPath();
      ctx.arc(pcx, pcy, prad * rr, 0, 2 * Math.PI);
      ctx.stroke();
    }});
    ctx.beginPath();
    ctx.moveTo(pcx - prad - 6, pcy);
    ctx.lineTo(pcx + prad + 6, pcy);
    ctx.moveTo(pcx, pcy - prad - 6);
    ctx.lineTo(pcx, pcy + prad + 6);
    ctx.stroke();

    // H-plane pattern (dashed teal)
    ctx.save();
    ctx.strokeStyle = pal.teal;
    ctx.lineWidth = 1.9;
    ctx.setLineDash([5, 4]);
    ctx.beginPath();
    for (let i = 0; i <= 180; i += 1) {{
      const th = -Math.PI + (2 * Math.PI * i) / 180;
      const hGain = isPatch ? (Math.cos(th) > 0 ? Math.cos(th) : 0.08 * Math.abs(Math.cos(th))) : 0.88;
      const r = prad * hGain;
      const px = isPatch ? pcx + r * Math.sin(th) : pcx + r * Math.cos(th);
      const py = isPatch ? pcy - r * Math.cos(th) : pcy - r * Math.sin(th);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }}
    ctx.closePath();
    ctx.stroke();
    ctx.restore();

    // E-plane pattern (solid crimson + soft fill)
    ctx.save();
    ctx.beginPath();
    for (let i = 0; i <= 240; i += 1) {{
      const th = -Math.PI + (2 * Math.PI * i) / 240;
      const gain = ePlanePattern(th) / ePeak;
      const r = prad * gain;
      const px = isPatch ? pcx + r * Math.sin(th) : pcx + r * Math.cos(th);
      const py = isPatch ? pcy - r * Math.cos(th) : pcy - r * Math.sin(th);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }}
    ctx.closePath();
    ctx.fillStyle = pal.dark ? "rgba(248,113,113,0.18)" : "rgba(220,38,38,0.12)";
    ctx.fill();
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 2.4;
    ctx.stroke();
    ctx.restore();

    // Rotating far-field probe ray
    const probeTh = -Math.PI + 2 * Math.PI * tNorm;
    const probeGain = ePlanePattern(probeTh) / ePeak;
    const pr = prad * probeGain;
    const ppx = isPatch ? pcx + pr * Math.sin(probeTh) : pcx + pr * Math.cos(probeTh);
    const ppy = isPatch ? pcy - pr * Math.cos(probeTh) : pcy - pr * Math.sin(probeTh);
    ctx.strokeStyle = pal.blue;
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    ctx.moveTo(pcx, pcy);
    ctx.lineTo(ppx, ppy);
    ctx.stroke();
    ctx.fillStyle = pal.blue;
    ctx.beginPath();
    ctx.arc(ppx, ppy, 4.5, 0, 2 * Math.PI);
    ctx.fill();

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(isPatch ? "Microstrip Patch Current & Wavefronts" : "Oscillating Dipole I(z,t) & Wavefronts", padL, 20);
    ctx.textAlign = "center";
    ctx.fillText("E-Plane (solid) & H-Plane (dashed)", pcx, 20);

    // Directivity & radiation resistance estimates
    const dirDbi = isPatch
      ? 6.6 + 0.8 * Math.min(1.0, lenLam)
      : (lenLam <= 0.25 ? 1.76 : lenLam <= 0.65 ? 2.15 + (lenLam - 0.5) * 1.4 : lenLam <= 1.25 ? 2.36 + (lenLam - 0.65) * 4.5 : 3.2);
    const rRad = isPatch
      ? 50.0
      : (lenLam < 0.25 ? 20 * Math.pow(Math.PI * lenLam, 2) : Math.abs(lenLam - 0.5) < 0.08 ? 73.1 : 73.1 * Math.pow(lenLam / 0.5, 1.45));
    const hpbw = isPatch ? 68.0 : Math.max(32, 78.0 * (0.5 / Math.max(0.25, lenLam)));

    renderTelemetry([
      {{ label: "Radiator Mode", value: isPatch ? "Patch (TM100)" : "Dipole", sub: `L = ${{lenLam.toFixed(2)}} \u03bb` }},
      {{ label: "Directivity D", value: `${{dirDbi.toFixed(2)}} dBi`, sub: isPatch ? "Broadside lobe" : "Omnidirectional H" }},
      {{ label: "Rad. Resistance", value: `${{rRad.toFixed(1)}} \u03a9`, sub: isPatch ? "Inset-matched" : "Feedpoint R_rad" }},
      {{ label: "E-Plane HPBW", value: `${{hpbw.toFixed(0)}}\u00b0`, sub: "-3 dB beamwidth" }},
      {{ label: "Wavelength \u03bb0", value: `${{lamMm.toFixed(1)}} mm`, sub: `f=${{freqGhz.toFixed(2)}} GHz` }},
      {{ label: "Physical Length", value: `${{physLenMm.toFixed(1)}} mm`, sub: `${{lenLam.toFixed(2)}} \u03bb0` }}
    ]);
  }}

  // Engine 9: Circular Polarization (RHCP / LHCP) Helix & Lissajous Tip
  function drawCircularPolarization(pal) {{
    const phaseLagDeg = resolveParam(["phase_lag_deg", "delta_phi_deg"], 0, -90);
    const ampRatio = Math.max(0.1, Math.min(2.0, resolveParam(["amp_ratio", "ey_over_ex"], 1, 1.0)));
    const freqGhz = Math.max(0.2, Math.min(30.0, resolveParam(["frequency_ghz", "freq_ghz"], 2, 1.575)));

    const dPhi = (phaseLagDeg * Math.PI) / 180;
    const omegaT = 2 * Math.PI * tNorm;
    const lamMm = (C0 / (freqGhz * 1e9)) * 1e3;

    // Exact Axial Ratio from orthogonal amplitudes Ex=1, Ey=ampRatio, phase lag dPhi
    const ex = 1.0;
    const ey = ampRatio;
    const s0 = ex * ex + ey * ey;
    const disc = Math.sqrt(Math.pow(ex * ex - ey * ey, 2) + Math.pow(2 * ex * ey * Math.cos(dPhi), 2));
    const majorSq = 0.5 * (s0 + disc);
    const minorSq = Math.max(1e-8, 0.5 * (s0 - disc));
    const arLin = Math.sqrt(majorSq / minorSq);
    const arDb = Math.min(40, 20 * Math.log10(arLin));
    const xpdDb = arLin > 1.005 ? Math.min(45, 20 * Math.log10((arLin + 1) / (arLin - 1))) : 45.0;

    const sinPhi = Math.sin(dPhi);
    let sense = "Linear";
    if (Math.abs(sinPhi) >= 0.12 && arDb < 18) {{
      if (arDb <= 1.5) {{
        sense = sinPhi < 0 ? "RHCP (Pure)" : "LHCP (Pure)";
      }} else {{
        sense = sinPhi < 0 ? "RH Elliptical" : "LH Elliptical";
      }}
    }}

    const splitX = Math.floor(cssWidth * 0.58);
    const padL = 24;
    const padT = 36;
    const padB = 30;
    const wH = Math.max(160, splitX - padL - 12);
    const hH = Math.max(140, cssHeight - padT - padB);

    // 3D Isometric projection along +z
    const zStartX = padL + 22;
    const zEndX = padL + wH - 18;
    const zStartY = padT + hH * 0.58;
    const zEndY = padT + hH * 0.44;
    const scaleE = Math.min(wH * 0.16, hH * 0.28) / Math.max(1.0, ampRatio * 0.85);

    function isoPt(zNorm, vx, vy) {{
      const bx = zStartX + zNorm * (zEndX - zStartX);
      const by = zStartY + zNorm * (zEndY - zStartY);
      // vx -> vertical up, vy -> isometric oblique depth
      return {{
        x: bx + vy * scaleE * 0.55,
        y: by - vx * scaleE + vy * scaleE * 0.32
      }};
    }}

    // Propagation axis +z
    ctx.strokeStyle = pal.axis;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(zStartX, zStartY);
    ctx.lineTo(zEndX, zEndY);
    ctx.stroke();

    const nPts = 180;
    const nWaves = 2.0;

    // Ex(z,t) component (dashed blue)
    ctx.save();
    ctx.strokeStyle = pal.blue;
    ctx.lineWidth = 1.5;
    ctx.setLineDash([5, 4]);
    ctx.beginPath();
    for (let i = 0; i <= nPts; i += 1) {{
      const zn = i / nPts;
      const vx = ex * Math.cos(omegaT - 2 * Math.PI * nWaves * zn);
      const pt = isoPt(zn, vx, 0);
      if (i === 0) ctx.moveTo(pt.x, pt.y);
      else ctx.lineTo(pt.x, pt.y);
    }}
    ctx.stroke();
    ctx.restore();

    // Ey(z,t) component (dashed teal)
    ctx.save();
    ctx.strokeStyle = pal.teal;
    ctx.lineWidth = 1.5;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    for (let i = 0; i <= nPts; i += 1) {{
      const zn = i / nPts;
      const vy = ey * Math.cos(omegaT - 2 * Math.PI * nWaves * zn + dPhi);
      const pt = isoPt(zn, 0, vy);
      if (i === 0) ctx.moveTo(pt.x, pt.y);
      else ctx.lineTo(pt.x, pt.y);
    }}
    ctx.stroke();
    ctx.restore();

    // Vector spokes from z-axis to rotating helix tip
    ctx.strokeStyle = pal.amber;
    ctx.lineWidth = 1.3;
    const nSpokes = 24;
    for (let i = 0; i <= nSpokes; i += 1) {{
      const zn = i / nSpokes;
      const ang = omegaT - 2 * Math.PI * nWaves * zn;
      const vx = ex * Math.cos(ang);
      const vy = ey * Math.cos(ang + dPhi);
      const p0 = isoPt(zn, 0, 0);
      const p1 = isoPt(zn, vx, vy);
      ctx.beginPath();
      ctx.moveTo(p0.x, p0.y);
      ctx.lineTo(p1.x, p1.y);
      ctx.stroke();
    }}

    // Total E-field helix curve (bold crimson)
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 2.8;
    ctx.beginPath();
    for (let i = 0; i <= nPts; i += 1) {{
      const zn = i / nPts;
      const ang = omegaT - 2 * Math.PI * nWaves * zn;
      const vx = ex * Math.cos(ang);
      const vy = ey * Math.cos(ang + dPhi);
      const pt = isoPt(zn, vx, vy);
      if (i === 0) ctx.moveTo(pt.x, pt.y);
      else ctx.lineTo(pt.x, pt.y);
    }}
    ctx.stroke();

    // Right panel: End-on Lissajous Polarization Ellipse at z=0
    const lcx = splitX + (cssWidth - splitX) * 0.5;
    const lcy = padT + hH * 0.52;
    const lrad = Math.min((cssWidth - splitX) * 0.36, hH * 0.38) / Math.max(1.0, ampRatio);

    ctx.strokeStyle = pal.grid;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(lcx, lcy, lrad, 0, 2 * Math.PI);
    ctx.stroke();

    ctx.strokeStyle = pal.axis;
    ctx.beginPath();
    ctx.moveTo(lcx - lrad * Math.max(1, ampRatio) - 10, lcy);
    ctx.lineTo(lcx + lrad * Math.max(1, ampRatio) + 10, lcy);
    ctx.moveTo(lcx, lcy - lrad - 10);
    ctx.lineTo(lcx, lcy + lrad + 10);
    ctx.stroke();

    // Traced ellipse
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    for (let i = 0; i <= 120; i += 1) {{
      const a = (2 * Math.PI * i) / 120;
      const px = lcx + ey * Math.cos(a + dPhi) * lrad;
      const py = lcy - ex * Math.cos(a) * lrad;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }}
    ctx.closePath();
    ctx.stroke();

    // Instantaneous rotating vector tip at z=0
    const curEx = ex * Math.cos(omegaT);
    const curEy = ey * Math.cos(omegaT + dPhi);
    const tipX = lcx + curEy * lrad;
    const tipY = lcy - curEx * lrad;

    // Projection dashed lines
    ctx.save();
    ctx.setLineDash([3, 3]);
    ctx.strokeStyle = pal.blue;
    ctx.beginPath();
    ctx.moveTo(lcx, tipY);
    ctx.lineTo(tipX, tipY);
    ctx.stroke();
    ctx.strokeStyle = pal.teal;
    ctx.beginPath();
    ctx.moveTo(tipX, lcy);
    ctx.lineTo(tipX, tipY);
    ctx.stroke();
    ctx.restore();

    ctx.strokeStyle = pal.amber;
    ctx.lineWidth = 2.8;
    ctx.beginPath();
    ctx.moveTo(lcx, lcy);
    ctx.lineTo(tipX, tipY);
    ctx.stroke();
    ctx.fillStyle = pal.amber;
    ctx.beginPath();
    ctx.arc(tipX, tipY, 5.5, 0, 2 * Math.PI);
    ctx.fill();

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("3D Rotating E-Field Helix along +z", padL, 20);
    ctx.textAlign = "center";
    ctx.fillText(`Lissajous Tip (${{sense}})`, lcx, 20);
    ctx.fillStyle = pal.axis;
    ctx.font = "600 10.5px sans-serif";
    ctx.fillText("Ey (horizontal) vs Ex (vertical)", lcx, cssHeight - 10);

    renderTelemetry([
      {{ label: "Polarization Sense", value: sense, sub: `\u0394\u03c6 = ${{phaseLagDeg.toFixed(0)}}\u00b0` }},
      {{ label: "Axial Ratio (AR)", value: `${{arDb.toFixed(2)}} dB`, sub: "0 dB = pure CP" }},
      {{ label: "Amplitude Ratio", value: `${{ampRatio.toFixed(2)}}`, sub: "Ey / Ex" }},
      {{ label: "Cross-Pol XPD", value: `${{xpdDb.toFixed(1)}} dB`, sub: "Pol isolation" }},
      {{ label: "Carrier Freq", value: `${{freqGhz.toFixed(3)}} GHz`, sub: "RF carrier" }},
      {{ label: "Wavelength \u03bb0", value: `${{lamMm.toFixed(1)}} mm`, sub: "Helix pitch" }}
    ]);
  }}

  // Engine 10: OFDM Orthogonal Sinc Subcarriers + Time-Domain IFFT & Cyclic Prefix
  function drawOfdmSubcarriers(pal) {{
    const nSc = Math.max(4, Math.min(16, Math.round(resolveParam(["num_subcarriers", "n_sc"], 0, 8))));
    const dfKhz = Math.max(15, Math.min(120, resolveParam(["subcarrier_spacing_khz", "df_khz"], 1, 30)));
    const cpPct = Math.max(0, Math.min(25, resolveParam(["cp_ratio_pct", "cp_pct"], 2, 7)));

    const tuUs = 1000.0 / dfKhz;
    const tcpUs = tuUs * (cpPct / 100.0);
    const tsymUs = tuUs + tcpUs;
    const bwKhz = nSc * dfKhz;

    const padL = 46;
    const padR = 20;
    const padT = 30;
    const gapY = 34;
    const padB = 26;
    const panelW = Math.max(180, cssWidth - padL - padR);
    const panelH = Math.max(95, (cssHeight - padT - gapY - padB) * 0.5);

    const topY = padT;
    const botY = padT + panelH + gapY;

    // Top Panel: Frequency-Domain Orthogonal Sinc Subcarriers
    drawGrid(padL, topY, panelW, panelH, Math.min(12, nSc + 2), 3, pal);
    const fMin = -1.5;
    const fMax = nSc + 0.5;
    const fToX = (f) => padL + ((f - fMin) / (fMax - fMin)) * panelW;
    const sToY = (s) => topY + panelH - 8 - s * (panelH - 18);

    const scColors = [pal.blue, pal.crimson, pal.teal, pal.amber, pal.violet];
    const activeSc = Math.floor(tNorm * nSc) % nSc;

    for (let k = 0; k < nSc; k += 1) {{
      const isAct = k === activeSc;
      ctx.save();
      ctx.strokeStyle = scColors[k % scColors.length];
      ctx.lineWidth = isAct ? 2.8 : 1.35;
      ctx.globalAlpha = isAct ? 1.0 : 0.62;
      ctx.beginPath();
      const steps = 160;
      for (let i = 0; i <= steps; i += 1) {{
        const f = fMin + ((fMax - fMin) * i) / steps;
        const xArg = Math.PI * (f - k);
        const sincVal = Math.abs(xArg) < 1e-5 ? 1.0 : Math.abs(Math.sin(xArg) / xArg);
        const px = fToX(f);
        const py = sToY(sincVal);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }}
      ctx.stroke();
      ctx.restore();

      // Orthogonality peak dot at f = k
      const pkX = fToX(k);
      ctx.fillStyle = isAct ? pal.crimson : pal.text;
      ctx.beginPath();
      ctx.arc(pkX, sToY(1.0), isAct ? 4.5 : 2.5, 0, 2 * Math.PI);
      ctx.fill();
    }}

    // Zero-crossing highlight vertical line at active subcarrier
    const actX = fToX(activeSc);
    ctx.save();
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 1.4;
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    ctx.moveTo(actX, topY);
    ctx.lineTo(actX, topY + panelH);
    ctx.stroke();
    ctx.restore();

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(`Frequency Domain: ${{nSc}} Orthogonal Sinc Subcarriers (\u0394f = ${{dfKhz.toFixed(0)}} kHz, Zero ICI at Peaks)`, padL, topY - 10);

    // Bottom Panel: Time-Domain IFFT Composite Symbol + Cyclic Prefix
    drawGrid(padL, botY, panelW, panelH, 8, 4, pal);
    const cpFrac = cpPct / (100.0 + cpPct);
    const cpW = panelW * cpFrac;
    const tailX = padL + panelW - cpW;

    // Shaded Cyclic Prefix (start) and Copied Tail (end)
    if (cpW > 2) {{
      ctx.fillStyle = pal.dark ? "rgba(251,191,36,0.18)" : "rgba(217,119,6,0.14)";
      ctx.fillRect(padL, botY, cpW, panelH);
      ctx.fillStyle = pal.dark ? "rgba(45,212,191,0.18)" : "rgba(13,148,136,0.14)";
      ctx.fillRect(tailX, botY, cpW, panelH);

      ctx.strokeStyle = pal.amber;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(padL + cpW, botY);
      ctx.lineTo(padL + cpW, botY + panelH);
      ctx.stroke();
    }}

    // Zero baseline
    const yMidB = botY + panelH * 0.5;
    ctx.strokeStyle = pal.axis;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padL, yMidB);
    ctx.lineTo(padL + panelW, yMidB);
    ctx.stroke();

    // Synthesize deterministic QPSK-modulated IFFT composite waveform with CP
    const phaseShift = 2 * Math.PI * tNorm;
    let peakSq = 0;
    let sumSq = 0;
    const nTime = 220;
    const samples = [];
    for (let i = 0; i <= nTime; i += 1) {{
      const u = i / nTime; // 0..1 over Tsym = Tcp + Tu
      // Map u in [0, cpFrac) to tail of useful symbol [1 - cpFrac/(1-cpFrac), 1)
      const uUseful = u < cpFrac
        ? 1.0 - (cpFrac - u) / Math.max(1e-6, 1.0 - cpFrac)
        : (u - cpFrac) / Math.max(1e-6, 1.0 - cpFrac);
      let sVal = 0;
      for (let k = 0; k < nSc; k += 1) {{
        const symPhi = ((k * 3 + 1) % 4) * (Math.PI * 0.5) + phaseShift;
        sVal += Math.cos(2 * Math.PI * (k + 1) * uUseful + symPhi);
      }}
      sVal /= Math.sqrt(nSc);
      samples.push(sVal);
      const sq = sVal * sVal;
      if (sq > peakSq) peakSq = sq;
      sumSq += sq;
    }}
    const avgSq = Math.max(1e-6, sumSq / samples.length);
    const paprDb = 10 * Math.log10(peakSq / avgSq);
    const maxAbs = Math.max(1.5, Math.sqrt(peakSq));

    ctx.strokeStyle = pal.blue;
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    for (let i = 0; i <= nTime; i += 1) {{
      const px = padL + (i / nTime) * panelW;
      const py = yMidB - (samples[i] / (maxAbs * 1.15)) * (panelH * 0.45);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }}
    ctx.stroke();

    // Animated time cursor
    const tCurX = padL + tNorm * panelW;
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.moveTo(tCurX, botY);
    ctx.lineTo(tCurX, botY + panelH);
    ctx.stroke();

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("Time Domain: IFFT Composite Symbol s(t) + Cyclic Prefix Guard Interval", padL, botY - 10);
    if (cpW > 24) {{
      ctx.fillStyle = pal.amber;
      ctx.font = "700 10.5px sans-serif";
      ctx.fillText("CP", padL + 4, botY + 14);
      ctx.fillStyle = pal.teal;
      ctx.fillText("Tail", tailX + 4, botY + 14);
    }}

    renderTelemetry([
      {{ label: "Subcarriers N_sc", value: `${{nSc}}`, sub: `BW = ${{bwKhz.toFixed(0)}} kHz` }},
      {{ label: "Spacing \u0394f", value: `${{dfKhz.toFixed(0)}} kHz`, sub: "Orthogonal 1/Tu" }},
      {{ label: "Useful Symbol Tu", value: `${{tuUs.toFixed(1)}} \u03bcs`, sub: "IFFT duration" }},
      {{ label: "Cyclic Prefix Tcp", value: `${{tcpUs.toFixed(2)}} \u03bcs`, sub: `${{cpPct.toFixed(0)}}% guard` }},
      {{ label: "Total Symbol Tsym", value: `${{tsymUs.toFixed(1)}} \u03bcs`, sub: "Tu + Tcp" }},
      {{ label: "Instantaneous PAPR", value: `${{paprDb.toFixed(1)}} dB`, sub: "Peak / Avg power" }}
    ]);
  }}

  // Engine 11: Radar, Doppler Shift & 1st Fresnel Zone Propagation
  function drawRadarDopplerFresnel(pal) {{
    const freqGhz = Math.max(0.3, Math.min(30.0, resolveParam(["frequency_ghz", "freq_ghz"], 0, 5.8)));
    const velMps = Math.max(-200, Math.min(200, resolveParam(["target_velocity_mps", "velocity_mps"], 1, 45)));
    const distKm = Math.max(0.1, Math.min(50.0, resolveParam(["link_distance_km", "distance_km"], 2, 4.0)));

    const fHz = freqGhz * 1e9;
    const lamM = C0 / fHz;
    const lamMm = lamM * 1e3;
    const distM = distKm * 1e3;
    const fdHz = (2.0 * velMps * fHz) / C0;
    const r1MaxM = 0.5 * Math.sqrt(lamM * distM);
    const r60M = 0.6 * r1MaxM;
    const fsplDb = 32.45 + 20 * Math.log10(freqGhz * 1000) + 20 * Math.log10(distKm);
    const tauUs = ((2 * distM) / C0) * 1e6;

    const splitX = Math.floor(cssWidth * 0.64);
    const padL = 26;
    const padT = 36;
    const padB = 34;
    const wM = Math.max(170, splitX - padL - 12);
    const hM = Math.max(140, cssHeight - padT - padB);

    const txX = padL + 24;
    const rxX = padL + wM - 24;
    const pathLenPx = rxX - txX;
    const midY = padT + hM * 0.52;
    const maxEllipseH = hM * 0.36;

    drawGrid(padL, padT, wM, hM, 6, 4, pal);

    // 1st Fresnel Zone ellipsoid (outer) and 60% clearance zone (inner dashed)
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(txX + pathLenPx * 0.5, midY, pathLenPx * 0.5, maxEllipseH, 0, 0, 2 * Math.PI);
    ctx.fillStyle = pal.dark ? "rgba(45,212,191,0.12)" : "rgba(13,148,136,0.10)";
    ctx.fill();
    ctx.strokeStyle = pal.teal;
    ctx.lineWidth = 2.0;
    ctx.stroke();

    ctx.setLineDash([5, 4]);
    ctx.strokeStyle = pal.amber;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.ellipse(txX + pathLenPx * 0.5, midY, pathLenPx * 0.5, maxEllipseH * 0.6, 0, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.restore();

    // Line-of-Sight ray
    ctx.strokeStyle = pal.axis;
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(txX, midY);
    ctx.lineTo(rxX, midY);
    ctx.stroke();

    // Outbound Tx wavefront arcs (blue, constant spacing)
    const nArcs = 6;
    ctx.strokeStyle = pal.blue;
    ctx.lineWidth = 2.0;
    for (let i = 0; i < nArcs; i += 1) {{
      const frac = ((i / nArcs) + tNorm) % 1.0;
      const r = 10 + frac * pathLenPx * 0.92;
      ctx.beginPath();
      ctx.arc(txX, midY, r, -0.34, 0.34);
      ctx.stroke();
    }}

    // Reflected Doppler-shifted wavefront arcs (crimson, compressed if vr > 0, stretched if vr < 0)
    const dopplerScale = Math.max(0.55, Math.min(1.65, 1.0 - (velMps / 240.0)));
    const nEcho = Math.round(6 / dopplerScale);
    ctx.save();
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 1.9;
    ctx.setLineDash([5, 3]);
    for (let i = 0; i < nEcho; i += 1) {{
      const frac = ((i / nEcho) + tNorm) % 1.0;
      const r = 10 + frac * pathLenPx * 0.92;
      ctx.beginPath();
      ctx.arc(rxX, midY, r, Math.PI - 0.32, Math.PI + 0.32);
      ctx.stroke();
    }}
    ctx.restore();

    // Tx radar dish & Moving Target / Rx marker
    ctx.fillStyle = pal.blue;
    ctx.beginPath();
    ctx.arc(txX, midY, 6, 0, 2 * Math.PI);
    ctx.fill();
    ctx.fillStyle = pal.crimson;
    ctx.beginPath();
    ctx.arc(rxX, midY, 6.5, 0, 2 * Math.PI);
    ctx.fill();

    // Velocity arrow on target
    if (Math.abs(velMps) > 1) {{
      const dir = velMps > 0 ? -1 : 1; // +vr approaches Tx (left)
      const arrowLen = Math.min(34, 12 + Math.abs(velMps) * 0.18);
      ctx.strokeStyle = pal.amber;
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.moveTo(rxX, midY - 16);
      ctx.lineTo(rxX + dir * arrowLen, midY - 16);
      ctx.stroke();
      ctx.fillStyle = pal.amber;
      ctx.font = "700 10.5px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(`${{velMps > 0 ? "+" : ""}}${{velMps.toFixed(0)}} m/s`, rxX - 8, midY - 24);
    }}

    // Midpoint Fresnel r1 bracket
    const midX = txX + pathLenPx * 0.5;
    ctx.strokeStyle = pal.teal;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(midX, midY);
    ctx.lineTo(midX, midY - maxEllipseH);
    ctx.stroke();
    ctx.fillStyle = pal.teal;
    ctx.font = "700 11px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(`r1=${{r1MaxM.toFixed(1)}} m`, midX + 5, midY - maxEllipseH * 0.55);

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("1st Fresnel Zone & Doppler Wavefront Propagation", padL, 20);
    ctx.font = "600 10.5px sans-serif";
    ctx.fillText("Tx Radar", txX - 16, midY + 22);
    ctx.textAlign = "right";
    ctx.fillText("Target / Rx", rxX + 18, midY + 22);

    // Right panel: Doppler Spectrum (f0 vs f0 + fd)
    const sx0 = splitX + 18;
    const sw = Math.max(110, cssWidth - sx0 - 18);
    const sh = hM;
    drawGrid(sx0, padT, sw, sh, 4, 4, pal);
    const baseSpecY = padT + sh - 18;
    const centerSpecX = sx0 + sw * 0.5;

    // Carrier f0 reference spike
    ctx.strokeStyle = pal.blue;
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    ctx.moveTo(centerSpecX, baseSpecY);
    ctx.lineTo(centerSpecX, padT + sh * 0.25);
    ctx.stroke();

    // Doppler-shifted return spike
    const maxFdDisp = Math.max(500, (2 * 160 * fHz) / C0);
    const shiftFrac = Math.max(-0.44, Math.min(0.44, fdHz / maxFdDisp));
    const dopX = centerSpecX + shiftFrac * sw;
    const pulseH = sh * (0.58 + 0.08 * Math.sin(2 * Math.PI * tNorm));
    ctx.strokeStyle = pal.crimson;
    ctx.lineWidth = 3.0;
    ctx.beginPath();
    ctx.moveTo(dopX, baseSpecY);
    ctx.lineTo(dopX, baseSpecY - pulseH);
    ctx.stroke();
    ctx.fillStyle = pal.crimson;
    ctx.beginPath();
    ctx.arc(dopX, baseSpecY - pulseH, 4.5, 0, 2 * Math.PI);
    ctx.fill();

    ctx.fillStyle = pal.text;
    ctx.font = "700 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Doppler Spectrum", centerSpecX, 20);
    ctx.fillStyle = pal.axis;
    ctx.font = "600 10.5px sans-serif";
    ctx.fillText("f0", centerSpecX, baseSpecY + 13);
    ctx.fillStyle = pal.crimson;
    const fdKhz = fdHz / 1000.0;
    ctx.fillText(`${{fdHz >= 0 ? "+" : ""}}${{Math.abs(fdHz) >= 1000 ? fdKhz.toFixed(2) + " kHz" : fdHz.toFixed(0) + " Hz"}}`, dopX, baseSpecY - pulseH - 8);

    renderTelemetry([
      {{ label: "Doppler Shift fd", value: Math.abs(fdHz) >= 1000 ? `${{fdKhz >= 0 ? "+" : ""}}${{fdKhz.toFixed(2)}} kHz` : `${{fdHz >= 0 ? "+" : ""}}${{fdHz.toFixed(0)}} Hz`, sub: "2 vr f0 / c" }},
      {{ label: "1st Fresnel r1", value: `${{r1MaxM.toFixed(1)}} m`, sub: `Midpoint (${{(distKm * 0.5).toFixed(1)}} km)` }},
      {{ label: "60% Clearance", value: `${{r60M.toFixed(1)}} m`, sub: "LOS obstacle rule" }},
      {{ label: "Free-Space Loss", value: `${{fsplDb.toFixed(1)}} dB`, sub: `D=${{distKm.toFixed(1)}} km` }},
      {{ label: "Round-Trip \u03c4", value: `${{tauUs.toFixed(1)}} \u03bcs`, sub: "2D / c radar delay" }},
      {{ label: "Wavelength \u03bb0", value: `${{lamMm.toFixed(1)}} mm`, sub: `f=${{freqGhz.toFixed(2)}} GHz` }}
    ]);
  }}

  const ENGINE_HANDLERS = {{
    standing_wave_tline: drawStandingWave,
    standing_wave_vswr: drawStandingWave,
    waveguide_te10: drawWaveguide,
    smith_stub_matching: drawSmithStub,
    phased_array_steering: drawPhasedArray,
    mimo_dgs_isolation: drawMimoDgs,
    gpr_monocycle_pulse: drawGprPulse,
    dipole_patch_radiation: drawDipolePatchRadiation,
    circular_polarization: drawCircularPolarization,
    ofdm_subcarriers: drawOfdmSubcarriers,
    radar_doppler_fresnel: drawRadarDopplerFresnel,
    generic_rf_wave: drawGenericWave
  }};

  function frameLoop(ts) {{
    if (lastTimestamp === null) lastTimestamp = ts;
    const dt = Math.min(0.05, (ts - lastTimestamp) / 1000);
    lastTimestamp = ts;

    if (playing) {{
      const dur = Math.max(0.5, CONCEPT.duration_sec || 2.0);
      const pace = guidedMode ? Math.min(speed, 0.75) * 0.65 : speed;
      tNorm = (tNorm + (dt * pace) / dur) % 1.0;
      timeScrubber.value = tNorm.toFixed(3);
    }}
    timeReadout.textContent = `t = ${{(tNorm * (CONCEPT.duration_sec || 2.0)).toFixed(2)}} s`;
    updateBeatDisplay();

    const pal = themePalette();
    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, cssWidth, cssHeight);

    const drawFn = ENGINE_HANDLERS[CONCEPT.engine_type] || drawGenericWave;
    drawFn(pal);

    window.requestAnimationFrame(frameLoop);
  }}

  window.requestAnimationFrame(frameLoop);
}})();
</script>
</body>
</html>
"""
