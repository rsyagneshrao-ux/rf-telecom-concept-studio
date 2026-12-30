"""Pure-Python Touchstone v1.0 (.s1p / .s2p / .s4p) parser and sample loader."""

from __future__ import annotations

import math
import re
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

_TOKENS_PER_RECORD: dict[int, int] = {
    1: 3,   # freq + 1 complex pair (S11)
    2: 9,   # freq + 4 complex pairs (S11 S21 S12 S22)
    4: 33,  # freq + 16 complex pairs (row-major 4x4 S-matrix)
}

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
    {
        "id": "mimo4",
        "filename": "mimo_4port_3p5ghz.s4p",
        "label": "3.50 GHz 5G n78 4-Port MIMO Antenna Array (.s4p)",
        "description": (
            "4-port 5G NR n78 MIMO antenna array (3.00-4.00 GHz, 81 pts) with "
            "moderate mismatch (~ -11.6 dB), multi-port isolations (S21 ~ -20 dB, "
            "S31 ~ -23 dB, S41 ~ -26 dB), low ECC (< 0.05), and Diversity Gain (> 9.95 dB)."
        ),
        "n_ports": 4,
    },
]

_SAMPLE_ALIASES: dict[str, str] = {
    "patch": "patch_2p4ghz_mismatched.s1p",
    "patch_2p4ghz_mismatched": "patch_2p4ghz_mismatched.s1p",
    "patch_2p4ghz_mismatched.s1p": "patch_2p4ghz_mismatched.s1p",
    "mimo": "mimo_3p5ghz_2port.s2p",
    "mimo_3p5ghz_2port": "mimo_3p5ghz_2port.s2p",
    "mimo_3p5ghz_2port.s2p": "mimo_3p5ghz_2port.s2p",
    "mimo4": "mimo_4port_3p5ghz.s4p",
    "mimo_4port": "mimo_4port_3p5ghz.s4p",
    "mimo_4port_3p5ghz": "mimo_4port_3p5ghz.s4p",
    "mimo_4port_3p5ghz.s4p": "mimo_4port_3p5ghz.s4p",
    "4port": "mimo_4port_3p5ghz.s4p",
}


def _pair_to_complex(v1: float, v2: float, fmt: str) -> complex:
    if not (math.isfinite(v1) and math.isfinite(v2)):
        raise ValueError(f"Non-finite S-parameter values ({v1}, {v2}).")
    if fmt == "RI":
        res = complex(v1, v2)
    elif fmt == "MA":
        rad = math.radians(v2)
        res = complex(v1 * math.cos(rad), v1 * math.sin(rad))
    elif fmt == "DB":
        try:
            mag = 10.0 ** (v1 / 20.0)
        except OverflowError as exc:
            raise ValueError(f"dB value {v1} overflows floating-point range.") from exc
        if not math.isfinite(mag):
            raise ValueError(f"dB value {v1} produces non-finite magnitude.")
        rad = math.radians(v2)
        res = complex(mag * math.cos(rad), mag * math.sin(rad))
    else:
        raise ValueError(f"Unsupported Touchstone data format: {fmt}")
    if not (math.isfinite(res.real) and math.isfinite(res.imag)):
        raise ValueError(f"S-parameter conversion produced non-finite complex value: {res}")
    return res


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
        elif tok_up == "R":
            if i + 1 >= len(tokens):
                raise ValueError("Missing reference impedance value after 'R' in Touchstone option line.")
            try:
                z0_ohm = float(tokens[i + 1])
            except ValueError as exc:
                raise ValueError(f"Invalid reference impedance in option line: {tokens[i + 1]}") from exc
            i += 1
        elif tok_up in {"S", "Y", "Z", "H", "G"}:
            if tok_up != "S":
                raise ValueError(f"Only S-parameter Touchstone files are supported (got '{tok_up}').")
        i += 1

    if not math.isfinite(z0_ohm) or z0_ohm <= 0.0:
        raise ValueError(f"Reference impedance Z0 must be finite and positive (got {z0_ohm}).")
    return freq_unit, freq_scale, fmt, z0_ohm


def _infer_ports_from_filename(filename: str) -> int | None:
    lower = filename.strip().lower()
    if lower.endswith(".s1p"):
        return 1
    if lower.endswith(".s2p"):
        return 2
    if lower.endswith(".s4p"):
        return 4
    return None


def _infer_ports_from_layout(data_lines: list[list[float]], v2_ports: int | None) -> int | None:
    if v2_ports in _TOKENS_PER_RECORD:
        return v2_ports

    all_count = sum(len(r) for r in data_lines)
    first_len = len(data_lines[0])

    # Standard 4-port wrapped layout: 9 tokens (freq + row 1) followed by 8 tokens (row 2..4)
    if (
        len(data_lines) >= 4
        and first_len == 9
        and len(data_lines[1]) == 8
        and len(data_lines[2]) == 8
        and len(data_lines[3]) == 8
        and all_count % 33 == 0
    ):
        return 4
    if first_len == 33 and all_count % 33 == 0:
        return 4
    if first_len == 3 and all_count % 3 == 0:
        return 1
    if first_len == 9 and all_count % 9 == 0:
        return 2

    if all_count % 33 == 0 and all_count % 9 != 0:
        return 4
    if all_count % 9 == 0 and all_count % 3 != 0:
        return 2
    if all_count % 3 == 0:
        return 1
    return None


def parse_touchstone(text: str, filename: str = "upload.s1p") -> dict[str, Any]:
    """Parse a Touchstone v1.0 (.s1p, .s2p, or .s4p) string into S-parameter lists and matrices.

    Preserves all legacy keys (``filename, n_ports, z0_ohm, freq_unit, fmt, freqs_ghz,
    s11, s21, s12, s22``) and adds 4-port keys (``s31, s41, s13, s14, s33, s44``) plus
    ``s_matrix`` of shape ``[N_freq][n_ports][n_ports]`` for 1-, 2-, and 4-port files.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Touchstone input text is empty.")

    freq_unit = "GHz"
    freq_scale = 1.0
    fmt = "MA"
    z0_ohm = 50.0
    option_seen = False
    v2_ports: int | None = None

    data_lines: list[list[float]] = []
    for raw_line in text.splitlines():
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
        if clean.startswith("["):
            m_ports = re.match(r"^\[\s*Number\s+of\s+Ports\s*\]\s*(\d+)", clean, flags=re.IGNORECASE)
            if m_ports:
                v2_ports = int(m_ports.group(1))
            continue

        row_vals: list[float] = []
        for tok in clean.split():
            try:
                val = float(tok)
            except ValueError as exc:
                raise ValueError(f"Non-numeric token '{tok}' in Touchstone data.") from exc
            if not math.isfinite(val):
                raise ValueError(f"Non-finite numeric token '{tok}' in Touchstone data.")
            row_vals.append(val)
        if row_vals:
            data_lines.append(row_vals)

    if not data_lines:
        raise ValueError("No numeric S-parameter data found in Touchstone file.")

    n_ports = _infer_ports_from_filename(filename)
    if n_ports is None:
        n_ports = _infer_ports_from_layout(data_lines, v2_ports)

    if n_ports not in _TOKENS_PER_RECORD:
        raise ValueError(
            f"Cannot determine supported port count (1, 2, or 4) from filename '{filename}' or token layout."
        )

    tokens_per_record = _TOKENS_PER_RECORD[n_ports]
    flat_tokens: list[float] = [val for row in data_lines for val in row]

    if len(flat_tokens) % tokens_per_record != 0:
        raise ValueError(
            f"Expected a multiple of {tokens_per_record} numeric values for a {n_ports}-port "
            f"Touchstone file, got {len(flat_tokens)} values."
        )

    records: list[tuple[float, list[list[complex]]]] = []
    for idx in range(0, len(flat_tokens), tokens_per_record):
        chunk = flat_tokens[idx : idx + tokens_per_record]
        f_ghz = chunk[0] * freq_scale
        if not math.isfinite(f_ghz) or f_ghz <= 0.0:
            raise ValueError(
                f"Touchstone frequency must be finite and strictly positive (> 0), got {chunk[0]} {freq_unit}."
            )
        if n_ports == 1:
            s11_val = _pair_to_complex(chunk[1], chunk[2], fmt)
            mat = [[s11_val]]
        elif n_ports == 2:
            # Touchstone v1.0 2-port order: freq S11 S21 S12 S22
            s11_val = _pair_to_complex(chunk[1], chunk[2], fmt)
            s21_val = _pair_to_complex(chunk[3], chunk[4], fmt)
            s12_val = _pair_to_complex(chunk[5], chunk[6], fmt)
            s22_val = _pair_to_complex(chunk[7], chunk[8], fmt)
            mat = [
                [s11_val, s12_val],
                [s21_val, s22_val],
            ]
        else:
            # Touchstone v1.0 4-port row-major order:
            # S11 S12 S13 S14 / S21 S22 S23 S24 / S31 S32 S33 S34 / S41 S42 S43 S44
            mat = []
            offset = 1
            for _row in range(4):
                row_c: list[complex] = []
                for _col in range(4):
                    row_c.append(_pair_to_complex(chunk[offset], chunk[offset + 1], fmt))
                    offset += 2
                mat.append(row_c)
        records.append((f_ghz, mat))

    # Ensure strictly ascending frequency order
    records.sort(key=lambda item: item[0])

    freqs_ghz = [round(r[0], 12) if r[0] >= 1e-9 else float(r[0]) for r in records]
    s_matrix: list[list[list[complex]]] = [r[1] for r in records]
    s11 = [m[0][0] for m in s_matrix]

    if n_ports >= 2:
        s21: list[complex] | None = [m[1][0] for m in s_matrix]
        s12: list[complex] | None = [m[0][1] for m in s_matrix]
        s22: list[complex] | None = [m[1][1] for m in s_matrix]
    else:
        s21 = None
        s12 = None
        s22 = None

    if n_ports == 4:
        s31: list[complex] | None = [m[2][0] for m in s_matrix]
        s41: list[complex] | None = [m[3][0] for m in s_matrix]
        s13: list[complex] | None = [m[0][2] for m in s_matrix]
        s14: list[complex] | None = [m[0][3] for m in s_matrix]
        s33: list[complex] | None = [m[2][2] for m in s_matrix]
        s44: list[complex] | None = [m[3][3] for m in s_matrix]
    else:
        s31 = None
        s41 = None
        s13 = None
        s14 = None
        s33 = None
        s44 = None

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
        "s31": s31,
        "s41": s41,
        "s13": s13,
        "s14": s14,
        "s33": s33,
        "s44": s44,
        "s_matrix": s_matrix,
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
        valid = ", ".join(
            sorted({item["id"] for item in _SAMPLE_CATALOG} | {item["filename"] for item in _SAMPLE_CATALOG})
        )
        raise FileNotFoundError(f"Unknown Touchstone sample '{sample_name}'. Valid options: {valid}")

    sample_path = SAMPLES_DIR / resolved
    if not sample_path.exists():
        raise FileNotFoundError(f"Touchstone sample file not found at {sample_path}")
    return resolved, sample_path.read_text(encoding="utf-8")
