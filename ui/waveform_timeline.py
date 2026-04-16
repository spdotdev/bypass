"""
WaveformTimeline — an interactive waveform widget with a draggable loop region.

Displays a downsampled waveform, a shaded loop selection, draggable handles
for the loop start/end, and a moving playhead.

Signals
-------
loop_changed(float, float)   – loop_start_s, loop_end_s
seek_requested(float)        – target_s
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, Signal, QRect, QPoint
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPen,
    QBrush,
    QCursor,
)
from PySide6.QtWidgets import QWidget, QSizePolicy

_MAX_WAVEFORM_POINTS = 2000
_HANDLE_HIT_PX = 10   # px tolerance for grabbing a handle
_MIN_LOOP_S = 0.05    # minimum loop width in seconds

_COL_BG = QColor("#0d0d0f")
_COL_WAVEFORM = QColor("#3a4050")
_COL_WAVEFORM_LOOP = QColor("#6b7280")
_COL_LOOP_FILL = QColor(0, 201, 255, 28)
_COL_LOOP_BORDER = QColor("#00c9ff")
_COL_HANDLE_LINE = QColor("#00c9ff")
_COL_HANDLE_CAP = QColor("#00c9ff")
_COL_PLAYHEAD = QColor("#f59e0b")
_COL_LABEL = QColor("#6b7280")


class WaveformTimeline(QWidget):
    loop_changed = Signal(float, float)
    seek_requested = Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(72)
        self.setMaximumHeight(96)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

        self._duration: float = 0.0
        self._position: float = 0.0
        self._loop_start: float = 0.0
        self._loop_end: float = 0.0
        self._waveform: np.ndarray | None = None  # shape (N, 2) — min/max

        # Drag state: None | 'left' | 'right' | 'seek'
        self._drag: str | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_audio(self, audio: np.ndarray, sample_rate: int) -> None:
        """Load audio; downsamples to _MAX_WAVEFORM_POINTS blocks."""
        n = len(audio)
        self._duration = n / sample_rate

        block = max(1, n // _MAX_WAVEFORM_POINTS)
        remainder = n - (n % block or block)
        trimmed = audio[:remainder].reshape(-1, block)
        mins = trimmed.min(axis=1)
        maxs = trimmed.max(axis=1)
        self._waveform = np.stack([mins, maxs], axis=1).astype(np.float32)

        self._loop_start = 0.0
        self._loop_end = self._duration
        self.update()

    def set_loop(self, start_s: float, end_s: float) -> None:
        self._loop_start = float(np.clip(start_s, 0.0, self._duration))
        self._loop_end = float(np.clip(end_s, 0.0, self._duration))
        self.update()

    def set_position(self, pos_s: float) -> None:
        self._position = float(np.clip(pos_s, 0.0, self._duration))
        self.update()

    @property
    def loop_start(self) -> float:
        return self._loop_start

    @property
    def loop_end(self) -> float:
        return self._loop_end

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        w, h = self.width(), self.height()
        mid = h // 2
        amp = (h - 16) // 2  # leave 8 px top/bottom for labels

        p.fillRect(0, 0, w, h, _COL_BG)

        if self._duration <= 0 or self._waveform is None:
            p.setPen(_COL_LABEL)
            p.drawText(QRect(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "No audio loaded")
            p.end()
            return

        ls_x = self._time_to_x(self._loop_start)
        le_x = self._time_to_x(self._loop_end)

        # -- loop region fill -------------------------------------------------
        p.fillRect(int(ls_x), 0, int(le_x - ls_x), h, _COL_LOOP_FILL)

        # -- waveform ---------------------------------------------------------
        npts = len(self._waveform)
        x_scale = w / npts
        for i, (mn, mx) in enumerate(self._waveform):
            x = int(i * x_scale)
            y0 = mid - int(mx * amp)
            y1 = mid - int(mn * amp)
            if y0 == y1:
                y1 += 1
            # Use brighter colour inside the loop region
            in_loop = ls_x <= x <= le_x
            p.setPen(_COL_WAVEFORM_LOOP if in_loop else _COL_WAVEFORM)
            p.drawLine(x, y0, x, y1)

        # -- loop handles -----------------------------------------------------
        self._draw_handle(p, ls_x, h, left=True)
        self._draw_handle(p, le_x, h, left=False)

        # -- playhead ---------------------------------------------------------
        px = self._time_to_x(self._position)
        pen = QPen(_COL_PLAYHEAD, 2)
        p.setPen(pen)
        p.drawLine(int(px), 0, int(px), h)

        # -- time labels ------------------------------------------------------
        p.setPen(_COL_LABEL)
        small = p.font()
        small.setPointSize(9)
        p.setFont(small)
        p.drawText(4, h - 4, "0:00")
        dur_label = self._fmt(self._duration)
        fm = p.fontMetrics()
        p.drawText(w - fm.horizontalAdvance(dur_label) - 4, h - 4, dur_label)
        # loop range label centred in selection
        loop_label = f"{self._fmt(self._loop_start)} – {self._fmt(self._loop_end)}"
        lw = fm.horizontalAdvance(loop_label)
        cx = int((ls_x + le_x) / 2 - lw / 2)
        cx = max(4, min(cx, w - lw - 4))
        p.drawText(cx, 12, loop_label)

        p.end()

    def _draw_handle(self, p: QPainter, x: float, h: int, left: bool) -> None:
        xi = int(x)
        pen = QPen(_COL_HANDLE_LINE, 1, Qt.PenStyle.SolidLine)
        p.setPen(pen)
        p.drawLine(xi, 0, xi, h)

        # Triangle cap on top pointing inward
        cap_w = 7
        if left:
            pts = [QPoint(xi, 0), QPoint(xi + cap_w, 0), QPoint(xi, cap_w)]
        else:
            pts = [QPoint(xi, 0), QPoint(xi - cap_w, 0), QPoint(xi, cap_w)]
        p.setBrush(QBrush(_COL_HANDLE_CAP))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(pts)

    # ------------------------------------------------------------------
    # Mouse interaction
    # ------------------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._duration <= 0:
            return
        x = event.position().x()
        ls_x = self._time_to_x(self._loop_start)
        le_x = self._time_to_x(self._loop_end)

        if abs(x - ls_x) <= _HANDLE_HIT_PX:
            self._drag = "left"
        elif abs(x - le_x) <= _HANDLE_HIT_PX:
            self._drag = "right"
        else:
            self._drag = "seek"
            t = self._x_to_time(x)
            self._position = t
            self.seek_requested.emit(t)
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._duration <= 0:
            return
        x = event.position().x()

        # Update cursor hint even when not dragging
        if self._drag is None:
            ls_x = self._time_to_x(self._loop_start)
            le_x = self._time_to_x(self._loop_end)
            if abs(x - ls_x) <= _HANDLE_HIT_PX or abs(x - le_x) <= _HANDLE_HIT_PX:
                self.setCursor(QCursor(Qt.CursorShape.SizeHorCursor))
            else:
                self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
            return

        t = self._x_to_time(x)

        if self._drag == "left":
            self._loop_start = float(np.clip(t, 0.0, self._loop_end - _MIN_LOOP_S))
            self.loop_changed.emit(self._loop_start, self._loop_end)
        elif self._drag == "right":
            self._loop_end = float(np.clip(t, self._loop_start + _MIN_LOOP_S, self._duration))
            self.loop_changed.emit(self._loop_start, self._loop_end)
        elif self._drag == "seek":
            t_clamped = float(np.clip(t, 0.0, self._duration))
            self._position = t_clamped
            self.seek_requested.emit(t_clamped)

        self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _time_to_x(self, t: float) -> float:
        if self._duration <= 0:
            return 0.0
        return (t / self._duration) * self.width()

    def _x_to_time(self, x: float) -> float:
        if self._duration <= 0:
            return 0.0
        return float(np.clip((x / self.width()) * self._duration, 0.0, self._duration))

    @staticmethod
    def _fmt(seconds: float) -> str:
        m = int(seconds) // 60
        s = int(seconds) % 60
        return f"{m}:{s:02d}"
