"""
Export EQ nodes to Equalizer APO (Windows) and EasyEffects (Linux) formats.
"""

from __future__ import annotations

import json
from pathlib import Path

from core.dsp_engine import EQNode

# EasyEffects preset schema version targeted
_EE_VERSION = "1.0"


def export_apo(nodes: list[EQNode], output_path: str | Path, preamp_db: float = 0.0) -> None:
    """
    Write an Equalizer APO parametric EQ filter list.

    Format example::

        Preamp: -6.0 dB
        Filter 1: ON PK Fc 2000 Hz Gain 6.0 dB Q 1.40
        Filter 2: ON HP Fc 80 Hz Gain 0.0 dB Q 0.71
    """
    _TYPE_MAP = {"peak": "PK", "hp": "HP", "lp": "LP"}
    lines: list[str] = [f"Preamp: {preamp_db:.1f} dB"]
    for i, node in enumerate(nodes, start=1):
        t = _TYPE_MAP.get(node.filter_type, "PK")
        gain = node.gain_db if node.filter_type == "peak" else 0.0
        lines.append(
            f"Filter {i}: ON {t} Fc {node.freq:.0f} Hz Gain {gain:.1f} dB Q {node.q:.2f}"
        )
    Path(output_path).write_text("\n".join(lines), encoding="utf-8")


def export_easyeffects(nodes: list[EQNode], output_path: str | Path, preamp_db: float = 0.0) -> None:
    """
    Write an EasyEffects parametric equalizer preset JSON file.
    """
    _TYPE_MAP = {"peak": "Bell", "hp": "Hi-pass", "lp": "Lo-pass"}

    bands: list[dict] = []
    for i, node in enumerate(nodes):
        bands.append({
            "frequency": node.freq,
            "gain": node.gain_db if node.filter_type == "peak" else 0.0,
            "mode": _TYPE_MAP.get(node.filter_type, "Bell"),
            "mute": False,
            "q": node.q,
            "slope": "x1",
            "solo": False,
            "type": "Bell" if node.filter_type == "peak" else _TYPE_MAP[node.filter_type],
        })

    preset = {
        "input": {
            "blocklist": [],
            "plugins_order": ["equalizer"],
        },
        "equalizer": {
            "bypass": False,
            "num-bands": len(bands),
            "input-gain": preamp_db,
            "output-gain": 0.0,
            "mode": "IIR",
            "split-channels": False,
            "left": {f"band{i}": b for i, b in enumerate(bands)},
            "right": {f"band{i}": b for i, b in enumerate(bands)},
        },
    }

    Path(output_path).write_text(json.dumps(preset, indent=2), encoding="utf-8")
