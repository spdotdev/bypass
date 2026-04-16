"""
Real-time DSP engine: biquad parametric EQ applied chunk-by-chunk.

Filter coefficient formulas from the Audio EQ Cookbook (Robert Bristow-Johnson).
scipy.signal.lfilter applies the IIR filter with zi (initial conditions) carried
forward between chunks so there are no discontinuity clicks at block boundaries.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from scipy.signal import lfilter, lfilter_zi

FilterType = Literal["peak", "hp", "lp"]


@dataclass
class EQNode:
    freq: float        # Hz, 20–20000
    gain_db: float     # dB, -24 to +24 (only used for "peak")
    q: float           # 0.1–10.0
    filter_type: FilterType = "peak"
    id: str = field(default_factory=lambda: str(uuid.uuid4()))


class DSPEngine:
    """
    Maintains a list of EQNode objects and applies them sequentially to
    audio chunks. Thread-safe for reads; call reset_state() after mutating nodes.
    """

    def __init__(self) -> None:
        self.nodes: list[EQNode] = []
        self.bypass: bool = False
        self.preamp_db: float = 0.0
        self._states: dict[str, np.ndarray] = {}
        self._cached_sr: int = 0
        # Dynamics
        self.limiter_enabled: bool = False
        self.limiter_db: float = -6.0
        self.compressor_enabled: bool = False
        self.compressor_threshold_db: float = -20.0
        self.compressor_ratio: float = 4.0
        self.compressor_makeup_db: float = 8.0

    # ------------------------------------------------------------------
    # Node management
    # ------------------------------------------------------------------

    def add_node(self, node: EQNode) -> None:
        self.nodes.append(node)
        self._states = {}  # invalidate state cache

    def remove_node(self, node_id: str) -> None:
        self.nodes = [n for n in self.nodes if n.id != node_id]
        self._states.pop(node_id, None)

    def update_node(self, node_id: str, **kwargs: object) -> None:
        for n in self.nodes:
            if n.id == node_id:
                for k, v in kwargs.items():
                    setattr(n, k, v)
        self._states = {}  # filter coefficients changed

    def reset_state(self) -> None:
        """Call after bulk preset load to flush filter memory."""
        self._states = {}

    # ------------------------------------------------------------------
    # Processing
    # ------------------------------------------------------------------

    def process(self, chunk: np.ndarray, sr: int) -> np.ndarray:
        _has_dynamics = self.compressor_enabled or self.limiter_enabled
        if self.bypass or (not self.nodes and not _has_dynamics):
            return chunk

        if sr != self._cached_sr:
            self._states = {}
            self._cached_sr = sr

        result = chunk.astype(np.float64)
        if self.preamp_db != 0.0:
            result = result * (10 ** (self.preamp_db / 20.0))

        for node in self.nodes:
            b, a = self._coeffs(node, sr)
            zi_key = node.id
            if zi_key not in self._states:
                self._states[zi_key] = lfilter_zi(b, a) * result[0]
            result, zi = lfilter(b, a, result, zi=self._states[zi_key])
            self._states[zi_key] = zi

        if self.compressor_enabled:
            result = self._compress(result)
        if self.limiter_enabled:
            result = self._limit(result)

        return np.clip(result, -1.0, 1.0).astype(np.float32)

    # ------------------------------------------------------------------
    # Dynamics processing
    # ------------------------------------------------------------------

    def _compress(self, chunk: np.ndarray) -> np.ndarray:
        """Downward compressor with makeup gain (4:1 at -20 dB threshold by default)."""
        threshold = 10.0 ** (self.compressor_threshold_db / 20.0)
        ratio = self.compressor_ratio
        makeup = 10.0 ** (self.compressor_makeup_db / 20.0)
        abs_chunk = np.abs(chunk)
        # Gain reduction above threshold; unity below
        gain = np.where(
            abs_chunk > threshold,
            (threshold * (abs_chunk / threshold) ** (1.0 / ratio))
            / np.maximum(abs_chunk, 1e-10),
            1.0,
        )
        return (chunk * gain * makeup).astype(np.float64)

    def _limit(self, chunk: np.ndarray) -> np.ndarray:
        """Hard clip at limiter_db ceiling."""
        ceiling = 10.0 ** (self.limiter_db / 20.0)
        return np.clip(chunk, -ceiling, ceiling)

    # ------------------------------------------------------------------
    # Coefficient calculation
    # ------------------------------------------------------------------

    @staticmethod
    def _coeffs(node: EQNode, sr: int) -> tuple[np.ndarray, np.ndarray]:
        if node.filter_type == "peak":
            return DSPEngine._peak(node.freq, node.gain_db, node.q, sr)
        elif node.filter_type == "hp":
            return DSPEngine._highpass(node.freq, node.q, sr)
        else:
            return DSPEngine._lowpass(node.freq, node.q, sr)

    @staticmethod
    def _peak(freq: float, gain_db: float, q: float, sr: int):
        A = 10 ** (gain_db / 40.0)
        w0 = 2 * np.pi * freq / sr
        alpha = np.sin(w0) / (2 * q)
        cos_w0 = np.cos(w0)

        b = np.array([1 + alpha * A, -2 * cos_w0, 1 - alpha * A])
        a = np.array([1 + alpha / A, -2 * cos_w0, 1 - alpha / A])
        return b / a[0], a / a[0]

    @staticmethod
    def _highpass(freq: float, q: float, sr: int):
        w0 = 2 * np.pi * freq / sr
        sin_w0 = np.sin(w0)
        cos_w0 = np.cos(w0)
        alpha = sin_w0 / (2 * q)

        b = np.array([(1 + cos_w0) / 2, -(1 + cos_w0), (1 + cos_w0) / 2])
        a = np.array([1 + alpha, -2 * cos_w0, 1 - alpha])
        return b / a[0], a / a[0]

    @staticmethod
    def _lowpass(freq: float, q: float, sr: int):
        w0 = 2 * np.pi * freq / sr
        sin_w0 = np.sin(w0)
        cos_w0 = np.cos(w0)
        alpha = sin_w0 / (2 * q)

        b = np.array([(1 - cos_w0) / 2, 1 - cos_w0, (1 - cos_w0) / 2])
        a = np.array([1 + alpha, -2 * cos_w0, 1 - alpha])
        return b / a[0], a / a[0]
