"""
Analysis engine: preset loading and FFT peak detection.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from core.dsp_engine import EQNode


def load_presets(assets_dir: str | Path) -> dict[str, dict]:
    """Load EQ presets from assets/presets.json."""
    path = Path(assets_dir) / "presets.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def preset_to_nodes(preset: dict) -> list[EQNode]:
    """Convert a preset dict entry to a list of EQNode objects."""
    return [
        EQNode(
            freq=float(n["freq"]),
            gain_db=float(n["gain"]),
            q=float(n["q"]),
            filter_type=n.get("type", "peak"),
        )
        for n in preset["nodes"]
    ]


def analyze_fft_peaks(
    audio: np.ndarray,
    sample_rate: int,
    n_peaks: int = 3,
    default_gain_db: float = 6.0,
    default_q: float = 1.4,
) -> list[EQNode]:
    """
    Run rfft on the audio, find the N highest amplitude peaks in the
    frequency domain, and return corresponding Peak EQNode objects.

    The analysis ignores DC (0 Hz) and clips the search range to 80–16000 Hz
    so it does not produce nodes at inaudible or rumble frequencies.
    """
    spectrum = np.abs(np.fft.rfft(audio, n=len(audio)))
    freqs = np.fft.rfftfreq(len(audio), d=1.0 / sample_rate)

    # Restrict to audible band relevant for footstep analysis
    mask = (freqs >= 80) & (freqs <= 16000)
    masked_spectrum = spectrum.copy()
    masked_spectrum[~mask] = 0.0

    # Convert to dB
    with np.errstate(divide="ignore"):
        db = 20 * np.log10(np.maximum(masked_spectrum, 1e-10))

    nodes: list[EQNode] = []
    used = np.zeros(len(db), dtype=bool)

    for _ in range(n_peaks):
        idx = int(np.argmax(db * ~used))
        if db[idx] < -60:
            break
        peak_freq = float(freqs[idx])

        # Suppress a neighbourhood of ±100 bins around the found peak
        lo = max(0, idx - 100)
        hi = min(len(db), idx + 100)
        used[lo:hi] = True

        nodes.append(EQNode(freq=peak_freq, gain_db=default_gain_db, q=default_q))

    nodes.sort(key=lambda n: n.freq)
    return nodes
