"""
Real-time FFT spectrum visualiser built on PyQtGraph.

Two overlapping curves:
  - Grey  → raw audio (pre-DSP)
  - Cyan  → filtered audio (post-DSP)

The widget is updated by MainWindow via a QTimer that drains the audio queues.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtGui import QColor

FFT_SIZE = 2048
SMOOTHING = 0.7  # exponential smoothing factor (0 = no smoothing)


class SpectrumGraph(pg.PlotWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent=parent)

        pg.setConfigOptions(antialias=True)
        self.setBackground(QColor("#16181c"))

        # Axes
        self.setLabel("left", "Magnitude", units="dB")
        self.setLabel("bottom", "Frequency", units="Hz")
        self.setLogMode(x=True, y=False)
        self.setXRange(np.log10(20), np.log10(20000), padding=0)
        self.setYRange(-80, 0, padding=0)
        self.showGrid(x=True, y=True, alpha=0.15)

        # Style the axes
        for ax in ("left", "bottom"):
            self.getAxis(ax).setTextPen(pg.mkPen(color="#6b7280"))
            self.getAxis(ax).setPen(pg.mkPen(color="#2a2d35"))

        # Curves
        self._raw_curve = self.plot(
            pen=pg.mkPen(color="#4b5563", width=1),
            name="Raw",
        )
        self._filtered_curve = self.plot(
            pen=pg.mkPen(color="#00c9ff", width=2),
            name="Filtered",
        )

        # Add legend
        legend = self.addLegend(offset=(10, 10))
        legend.setLabelTextColor("#6b7280")

        self._raw_smooth: np.ndarray | None = None
        self._filtered_smooth: np.ndarray | None = None
        self._freqs: np.ndarray | None = None

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def update_curves(
        self,
        raw_chunk: np.ndarray,
        filtered_chunk: np.ndarray | None,
        sample_rate: int,
    ) -> None:
        """Compute FFT and update both curves. Call from the GUI thread."""
        if self._freqs is None or len(self._freqs) != FFT_SIZE // 2 + 1:
            self._freqs = np.fft.rfftfreq(FFT_SIZE, d=1.0 / sample_rate)
            self._freqs[0] = 1e-3  # avoid log(0)

        raw_db = self._to_db(raw_chunk)
        self._raw_smooth = self._smooth(self._raw_smooth, raw_db)
        self._raw_curve.setData(x=self._freqs, y=self._raw_smooth)

        if filtered_chunk is not None:
            filt_db = self._to_db(filtered_chunk)
            self._filtered_smooth = self._smooth(self._filtered_smooth, filt_db)
            self._filtered_curve.setData(x=self._freqs, y=self._filtered_smooth)

    def clear_curves(self) -> None:
        self._raw_curve.setData([], [])
        self._filtered_curve.setData([], [])
        self._raw_smooth = None
        self._filtered_smooth = None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _to_db(self, chunk: np.ndarray) -> np.ndarray:
        n = len(chunk)
        padded = np.zeros(FFT_SIZE, dtype=np.float32)
        padded[: min(n, FFT_SIZE)] = chunk[: FFT_SIZE]

        window = np.hanning(FFT_SIZE).astype(np.float32)
        spectrum = np.abs(np.fft.rfft(padded * window))
        with np.errstate(divide="ignore"):
            db = 20 * np.log10(np.maximum(spectrum / FFT_SIZE, 1e-10))
        return np.clip(db, -80, 0)

    def _smooth(self, prev: np.ndarray | None, current: np.ndarray) -> np.ndarray:
        if prev is None or prev.shape != current.shape:
            return current
        return SMOOTHING * prev + (1 - SMOOTHING) * current
