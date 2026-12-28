"""Pure-Python Touchstone v1.0 (.s1p / .s2p) parser and sample loader."""

from __future__ import annotations

import cmath
import math
from pathlib import Path
from typing import Any

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"

_FREQ_SCALE_TO_GHZ: dict[str, tuple[str, float]] = {
    "HZ": ("Hz", 1e-9),
    "KHZ": ("kHz", 1e-6),
    "MHZ": ("MHz", 1e-3),
    "GHZ": ("GHz", 1.0),
}

_VALID_FORMATS = {"RI", "MA", "DB"}

_SAMPLE_CATALOG: list[dict[str, Any]] = [
    {
        "id": "patch",
        "filename": "patch_2p4ghz_mismatched.s1p",
        "label": "2.45 GHz Mismatched Patch Antenna (.s1p)",
        "description": (
            "1-port microstrip patch resonator (2.00-2.80 GHz) with intentional "
            "feed-offset mismatch (min S11 ~ -7.8 dB, VSWR ~ 2.4) ideal for "
            "demonstrating L-section impedance matching."
        ),
        "n_ports": 1,
    },
    {
        "id": "mimo",
        "filename": "mimo_3p5ghz_2port.s2p",
        "label": "3.50 GHz 5G n78 2-Port MIMO Antenna (.s2p)",
        "description": (
            "2-port coupled 5G NR n78 MIMO antenna array (3.00-4.00 GHz) with "
            "moderate mismatch (~ -10.8 dB), ~19.5 dB port-to-port isolation, "
            "and S-parameter ECC analysis."
        ),
        "n_ports": 2,
    },
]

_SAMPLE_ALIASES: dict[str, str] = {
    "patch": "patch_2p4ghz_mismatched.s1p",
    "patch_2p4ghz_mismatched": "patch_2p4ghz_mismatched.s1p",
    "patch_2p4ghz_mismatched.s1p": "patch_2p4ghz_mismatched.s1p",
    "mimo": "mimo_3p5ghz_2port.s2p",
    "mimo_3p5ghz_2port": "mimo_3p5ghz_2port.s2p",
    "mimo_3p5ghz_2port.s2p": "mimo_3p5ghz_2port.s2p",
}


def _pair_to_complex(v1: float, v2: float, fmt: str) -> complex:
    if fmt == "RI":
        return complex(v1, v2)
    if fmt == "MA":
        rad = math.radians(v2)
        return complex(v1 * math.cos(rad), v1 * math.sin(rad))
    if fmt == "DB":
        mag = 10.0 ** (v1 / 20.0)
        rad = math.radians(v2)
        return complex(mag * math.cos(rad), mag * math.sin(rad))
    raise ValueError(f"Unsupported Touchstone data format: {fmt}")


def _parse_option_line(line: str) -> tuple[str, float, str, float]:
    """Parse Touchstone v1.0 option line '# [freq] [param] [fmt] [R z0]'."""
    freq_unit = "GHz"
    freq_scale = 1.0
    fmt = "MA"
    z0_ohm = 50.0

    tokens = line[1:].strip().split()
    i = 0
    while i < len(tokens):
        tok_up = tokens[i].upper()
        if tok_up in _FREQ_SCALE_TO_GHZ:
            freq_unit, freq_scale = _FREQ_SCALE_TO_GHZ[tok_up]
        elif tok_up in _VALID_FORMATS:
            fmt = tok_up
        elif tok_up == "R" and i + 1 < len(tokens):
            try:
                z0_ohm = float(tokens[i + 1])
            except ValueError as exc:
                raise ValueError(f"Invalid reference impedance in option line: {tokens[i + 1]}") from exc
            i += 1
        elif tok_up in {"S", "Y", "Z", "H", "G"}:
            if tok_up != "S":
                raise ValueError(f"Only S-parameter Touchstone files are supported (got '{tok_up}').")
        i += 1

    if z0_ohm <= 0.0:
        raise ValueError(f"Reference impedance Z0 must be positive (got {z0_ohm}).")
    return freq_unit, freq_scale, fmt, z0_ohm


def _infer_ports_from_filename(filename: str) -> int | None:
    lower = filename.strip().lower()
    if lower.endswith(".s1p"):
        return 1
    if lower.endswith(".s2p"):
        return 2
    return None


def parse_touchstone(text: str, filename: str = "upload.s1p") -> dict[str, Any]:
    """Parse a Touchstone v1.0 (.s1p or .s2p) string into S-parameter lists.

    Returns a dictionary conforming to ``studio_contract.json``:
    ``filename, n_ports, z0_ohm, freq_unit, fmt, freqs_ghz, s11, s21, s12, s22``.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Touchstone input text is empty.")

    freq_unit = "GHz"
    freq_scale = 1.0
    fmt = "MA"
    z0_ohm = 50.0
    option_seen = False

    data_lines: list[list[float]] = []
    for raw_line in text.splitlines():
        # Strip '!' comments
        comment_idx = raw_line.find("!")
        clean = raw_line[:comment_idx] if comment_idx != -1 else raw_line
        clean = clean.strip()
        if not clean:
            continue
        if clean.startswith("#"):
            if not option_seen:
                freq_unit, freq_scale, fmt, z0_ohm = _parse_option_line(clean)
                option_seen = True
            continue
        # Skip Touchstone v2.0 bracketed metadata keywords if ever encountered
        if clean.startswith("["):
            continue
        row_vals: list[float] = []
        for tok in clean.split():
            try:
                row_vals.append(float(tok))
            except ValueError as exc:
                raise ValueError(f"Non-numeric token '{tok}' in Touchstone data.") from exc
        if row_vals:
            data_lines.append(row_vals)

    if not data_lines:
        raise ValueError("No numeric S-parameter data found in Touchstone file.")

    n_ports = _infer_ports_from_filename(filename)
    if n_ports is None:
        first_len = len(data_lines[0])
        if first_len == 3:
            n_ports = 1
        elif first_len == 9:
            n_ports = 2
        else:
            all_count = sum(len(r) for r in data_lines)
            if all_count % 9 == 0 and all_count % 3 != 0:
                n_ports = 2
            elif all_count % 3 == 0:
                n_ports = 1
            else:
                raise ValueError(
                    f"Cannot determine port count from filename '{filename}' or token layout."
                )

    tokens_per_record = 3 if n_ports == 1 else 9
    flat_tokens: list[float] = [val for row in data_lines for val in row]

    if len(flat_tokens) % tokens_per_record != 0:
        raise ValueError(
            f"Expected a multiple of {tokens_per_record} numeric values for a {n_ports}-port "
            f"Touchstone file, got {len(flat_tokens)} values."
        )

    records: list[tuple[float, complex, complex | None, complex | None, complex | None]] = []
    for idx in range(0, len(flat_tokens), tokens_per_record):
        chunk = flat_tokens[idx : idx + tokens_per_record]
        f_ghz = chunk[0] * freq_scale
        if n_ports == 1:
            s11_val = _pair_to_complex(chunk[1], chunk[2], fmt)
            records.append((f_ghz, s11_val, None, None, None))
        else:
            # Touchstone 2-port order: freq S11 S21 S12 S22
            s11_val = _pair_to_complex(chunk[1], chunk[2], fmt)
            s21_val = _pair_to_complex(chunk[3], chunk[4], fmt)
            s12_val = _pair_to_complex(chunk[5], chunk[6], fmt)
            s22_val = _pair_to_complex(chunk[7], chunk[8], fmt)
            records.append((f_ghz, s11_val, s21_val, s12_val, s22_val))

    # Ensure strictly ascending frequency order
    records.sort(key=lambda item: item[0])

    freqs_ghz = [round(r[0], 9) for r in records]
    s11 = [r[1] for r in records]
    if n_ports == 2:
        s21: list[complex] | None = [r[2] for r in records if r[2] is not None]
        s12: list[complex] | None = [r[3] for r in records if r[3] is not None]
        s22: list[complex] | None = [r[4] for r in records if r[4] is not None]
    else:
        s21 = None
        s12 = None
        s22 = None

    return {
        "filename": Path(filename).name,
        "n_ports": n_ports,
        "z0_ohm": float(z0_ohm),
        "freq_unit": freq_unit,
        "fmt": fmt,
        "freqs_ghz": freqs_ghz,
        "s11": s11,
        "s21": s21,
        "s12": s12,
        "s22": s22,
    }


def list_samples() -> list[dict[str, Any]]:
    """Return metadata for built-in Touchstone sample files."""
    return [dict(item) for item in _SAMPLE_CATALOG]


def load_sample_touchstone(sample_name: str) -> tuple[str, str]:
    """Load a built-in Touchstone sample by short alias or filename.

    Returns ``(filename, raw_text)``.
    """
    key = sample_name.strip().lower()
    resolved = _SAMPLE_ALIASES.get(key)
    if resolved is None:
        valid = ", ".join(sorted({item["id"] for item in _SAMPLE_CATALOG} | {item["filename"] for item in _SAMPLE_CATALOG}))
        raise FileNotFoundError(f"Unknown Touchstone sample '{sample_name}'. Valid options: {valid}")

    sample_path = SAMPLES_DIR / resolved
    if not sample_path.exists():
        raise FileNotFoundError(f"Touchstone sample file not found at {sample_path}")
    return resolved, sample_path.read_text(encoding="utf-8")
