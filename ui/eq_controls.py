"""
Right-panel EQ controls: a scrollable list of parametric EQ nodes.

Each node row has:
  - Filter type combo (Peak / Hi-pass / Lo-pass)
  - Frequency spinbox (20–20000 Hz)
  - Gain slider + label  (-24 to +24 dB, only active for Peak)
  - Q slider + label (0.1–10.0)
  - Remove button
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core.dsp_engine import DSPEngine, EQNode
from core.filter_presets import FILTER_PRESETS, FilterPreset

class _WheelGuard(QObject):
    """Ignore wheel events on a widget unless it already has keyboard focus."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Wheel and not obj.hasFocus():
            event.ignore()
            return True
        return super().eventFilter(obj, event)


class _HoverDesc(QObject):
    """Update a QLabel with rich preset info when the watched widget is hovered."""

    def __init__(self, label: QLabel, presets: dict[QObject, "FilterPreset"]) -> None:
        super().__init__()
        self._label = label
        self._presets = presets

    @staticmethod
    def _render(p: "FilterPreset") -> str:
        k = "color:#64b5c9;font-weight:600;"
        v = "color:#d1d5db;"
        desc = f'<span style="color:#9ca3af;font-style:italic;">{p.description}</span>'
        row1 = (
            f'<span style="{k}">Character:</span> <span style="{v}">{p.character}</span>'
            f'&nbsp;&nbsp;·&nbsp;&nbsp;'
            f'<span style="{k}">Best for:</span> <span style="{v}">{p.best_for}</span>'
        )
        row2 = (
            f'<span style="{k}">Bass:</span> <span style="{v}">{p.bass_treatment}</span>'
            f'&nbsp;&nbsp;·&nbsp;&nbsp;'
            f'<span style="{k}">Upper boost:</span> <span style="{v}">{p.upper_boost}</span>'
        )
        return f"{desc}<br>{row1}<br>{row2}"

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Enter:
            preset = self._presets.get(obj)
            self._label.setText(self._render(preset) if preset else "")
        elif event.type() == QEvent.Type.Leave:
            self._label.clear()
        return False


_wheel_guard = _WheelGuard()


def _guard(widget):
    """Apply wheel guard and require a click to focus the widget."""
    widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    widget.installEventFilter(_wheel_guard)
    return widget


def _filter_btn_style(active: bool) -> str:
    if active:
        return (
            "QPushButton { background: #0d2b30; border: 1px solid #00c9ff; "
            "border-radius: 6px; color: #00e5ff; padding: 6px 8px; font-size: 11px; "
            "text-align: left; }"
            "QPushButton:hover { background: #0f3540; }"
        )
    return (
        "QPushButton { background: #1e2128; border: 1px solid #2a2d35; "
        "border-radius: 6px; color: #9ca3af; padding: 6px 8px; font-size: 11px; "
        "text-align: left; }"
        "QPushButton:hover { border-color: #00c9ff; color: #00c9ff; }"
    )


_FILTER_TYPES = ["Peak", "Hi-pass", "Lo-pass"]
_TYPE_MAP = {"Peak": "peak", "Hi-pass": "hp", "Lo-pass": "lp"}
_TYPE_MAP_INV = {v: k for k, v in _TYPE_MAP.items()}


class EQNodeRow(QFrame):
    """A single EQ node row widget."""

    def __init__(
        self,
        node: EQNode,
        on_change: Callable[[], None],
        on_remove: Callable[[str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._node = node
        self._on_change = on_change
        self._on_remove = on_remove
        self._building = True
        self._build_ui()
        self._building = False

    def _build_ui(self) -> None:
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "QFrame { background: #1e2128; border: 1px solid #2a2d35; border-radius: 6px; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        # Row 1: type + freq + remove
        row1 = QHBoxLayout()
        row1.setSpacing(6)

        self._type_combo = _guard(QComboBox())
        self._type_combo.addItems(_FILTER_TYPES)
        self._type_combo.setCurrentText(_TYPE_MAP_INV.get(self._node.filter_type, "Peak"))
        self._type_combo.currentTextChanged.connect(self._on_type_change)
        self._type_combo.setFixedWidth(80)
        row1.addWidget(self._type_combo)

        row1.addWidget(QLabel("Freq:"))
        self._freq_spin = _guard(QDoubleSpinBox())
        self._freq_spin.setRange(20, 20000)
        self._freq_spin.setValue(self._node.freq)
        self._freq_spin.setSuffix(" Hz")
        self._freq_spin.setDecimals(0)
        self._freq_spin.setFixedWidth(100)
        self._freq_spin.valueChanged.connect(self._on_freq_change)
        row1.addWidget(self._freq_spin)

        row1.addStretch()
        remove_btn = QPushButton()
        remove_btn.setIcon(QApplication.style().standardIcon(QApplication.style().StandardPixmap.SP_TitleBarCloseButton))
        remove_btn.setFixedSize(24, 24)
        remove_btn.setStyleSheet(
            "QPushButton { border: none; }"
            "QPushButton:hover { background: #3b1f1f; border-radius: 4px; }"
        )
        remove_btn.clicked.connect(lambda: self._on_remove(self._node.id))
        row1.addWidget(remove_btn)
        root.addLayout(row1)

        # Row 2: Gain slider (hidden for HP/LP)
        self._gain_row = QWidget()
        gain_layout = QHBoxLayout(self._gain_row)
        gain_layout.setContentsMargins(0, 0, 0, 0)
        gain_layout.setSpacing(6)

        gain_layout.addWidget(QLabel("Gain:"))
        self._gain_slider = _guard(QSlider(Qt.Orientation.Horizontal))
        self._gain_slider.setRange(-240, 240)  # ×10 for one decimal precision
        self._gain_slider.setValue(int(self._node.gain_db * 10))
        self._gain_slider.valueChanged.connect(self._on_gain_change)
        gain_layout.addWidget(self._gain_slider, stretch=1)
        self._gain_label = QLabel(f"{self._node.gain_db:+.1f} dB")
        self._gain_label.setFixedWidth(58)
        self._gain_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        gain_layout.addWidget(self._gain_label)
        root.addWidget(self._gain_row)

        # Row 3: Q slider
        q_row = QWidget()
        q_layout = QHBoxLayout(q_row)
        q_layout.setContentsMargins(0, 0, 0, 0)
        q_layout.setSpacing(6)

        q_layout.addWidget(QLabel("Q:    "))
        self._q_slider = _guard(QSlider(Qt.Orientation.Horizontal))
        self._q_slider.setRange(1, 100)  # ×10
        self._q_slider.setValue(int(self._node.q * 10))
        self._q_slider.valueChanged.connect(self._on_q_change)
        q_layout.addWidget(self._q_slider, stretch=1)
        self._q_label = QLabel(f"{self._node.q:.2f}")
        self._q_label.setFixedWidth(40)
        self._q_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        q_layout.addWidget(self._q_label)
        root.addWidget(q_row)

        self._update_gain_visibility()

    def _update_gain_visibility(self) -> None:
        self._gain_row.setVisible(self._node.filter_type == "peak")

    def _on_type_change(self, text: str) -> None:
        if self._building:
            return
        self._node.filter_type = _TYPE_MAP[text]
        self._update_gain_visibility()
        self._on_change()

    def _on_freq_change(self, value: float) -> None:
        if self._building:
            return
        self._node.freq = value
        self._on_change()

    def _on_gain_change(self, value: int) -> None:
        db = value / 10.0
        self._node.gain_db = db
        self._gain_label.setText(f"{db:+.1f} dB")
        if not self._building:
            self._on_change()

    def _on_q_change(self, value: int) -> None:
        q = value / 10.0
        self._node.q = q
        self._q_label.setText(f"{q:.2f}")
        if not self._building:
            self._on_change()


class EQControls(QWidget):
    """
    Scrollable panel containing all EQ node rows and an Add Node button.
    """

    def __init__(
        self,
        dsp_engine: DSPEngine,
        on_change: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._dsp = dsp_engine
        self._on_change = on_change
        self._rows: list[EQNodeRow] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        header = QLabel("Parametric EQ")
        header.setStyleSheet("font-weight: 600; font-size: 13px; color: #e8eaed;")
        root.addWidget(header)

        # Preamp row
        preamp_row = QHBoxLayout()
        preamp_row.setSpacing(6)
        preamp_row.addWidget(QLabel("Preamp:"))
        self._preamp_slider = _guard(QSlider(Qt.Orientation.Horizontal))
        self._preamp_slider.setRange(-240, 120)  # ×10, -24 to +12 dB
        self._preamp_slider.setValue(0)
        self._preamp_slider.valueChanged.connect(self._on_preamp_change)
        preamp_row.addWidget(self._preamp_slider, stretch=1)
        self._preamp_label = QLabel("0.0 dB")
        self._preamp_label.setFixedWidth(58)
        self._preamp_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        preamp_row.addWidget(self._preamp_label)
        root.addLayout(preamp_row)

        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._nodes_container = QWidget()
        self._nodes_layout = QVBoxLayout(self._nodes_container)
        self._nodes_layout.setContentsMargins(0, 0, 0, 0)
        self._nodes_layout.setSpacing(6)
        self._nodes_layout.addStretch()

        self._scroll_area.setWidget(self._nodes_container)
        root.addWidget(self._scroll_area, stretch=1)

        add_btn = QPushButton("+ Add EQ Node")
        add_btn.setStyleSheet(
            "QPushButton { background: #1e2128; border: 1px dashed #2a2d35; "
            "border-radius: 6px; color: #6b7280; padding: 6px; }"
            "QPushButton:hover { border-color: #00c9ff; color: #00c9ff; }"
        )
        add_btn.clicked.connect(self._add_node)
        root.addWidget(add_btn)

    def refresh(self) -> None:
        """Rebuild rows from the current DSP engine node list."""
        # Clear existing
        for row in self._rows:
            self._nodes_layout.removeWidget(row)
            row.deleteLater()
        self._rows.clear()

        for node in self._dsp.nodes:
            self._append_row(node)

        # Sync preamp slider to engine state
        self._preamp_slider.setValue(int(self._dsp.preamp_db * 10))
        self._preamp_label.setText(f"{self._dsp.preamp_db:+.1f} dB")

    def _add_node(self) -> None:
        node = EQNode(freq=1000.0, gain_db=6.0, q=1.4)
        self._dsp.add_node(node)
        self._append_row(node)
        self._on_change()

    def _append_row(self, node: EQNode) -> None:
        row = EQNodeRow(
            node=node,
            on_change=self._notify,
            on_remove=self._remove_node,
        )
        # Insert before the stretch item
        count = self._nodes_layout.count()
        self._nodes_layout.insertWidget(count - 1, row)
        self._rows.append(row)

    def _remove_node(self, node_id: str) -> None:
        self._dsp.remove_node(node_id)
        self.refresh()
        self._on_change()

    def _on_preamp_change(self, value: int) -> None:
        db = value / 10.0
        self._dsp.preamp_db = db
        self._preamp_label.setText(f"{db:+.1f} dB")
        self._dsp.reset_state()
        self._on_change()

    def _notify(self) -> None:
        self._dsp.reset_state()
        self._on_change()


class QuickFiltersPanel(QWidget):
    """
    Standalone column of toggle buttons for applying quick filter presets.
    Lives in its own splitter pane so it doesn't crowd the EQ controls.
    """

    def __init__(
        self,
        dsp_engine: DSPEngine,
        on_change: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._dsp = dsp_engine
        self._on_change = on_change
        self._active_preset_nodes: dict[str, list[str]] = {}
        self._active_preset_specs: dict[str, FilterPreset] = {}
        self._filter_btns: dict[str, QPushButton] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 0, 4, 4)
        root.setSpacing(6)

        header = QLabel("Quick Filters")
        header.setStyleSheet("font-weight: 600; font-size: 13px; color: #e8eaed;")
        root.addWidget(header)

        hover_map: dict[QObject, FilterPreset] = {}
        for preset in FILTER_PRESETS:
            btn = QPushButton(preset.name)
            btn.setCheckable(True)
            btn.setStyleSheet(_filter_btn_style(False))
            btn.toggled.connect(
                lambda checked, p=preset, b=btn: self._on_filter_toggle(p, b, checked)
            )
            root.addWidget(btn)
            self._filter_btns[preset.name] = btn
            hover_map[btn] = preset

        self._desc_label = QLabel()
        self._desc_label.setWordWrap(True)
        self._desc_label.setTextFormat(Qt.TextFormat.RichText)
        self._desc_label.setStyleSheet("font-size: 11px; padding: 4px 0;")
        self._desc_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._desc_label.setMinimumHeight(80)

        self._hover_desc = _HoverDesc(self._desc_label, hover_map)
        for btn in self._filter_btns.values():
            btn.installEventFilter(self._hover_desc)

        root.addWidget(self._desc_label)
        root.addStretch()

    # ------------------------------------------------------------------
    # Filter toggle logic
    # ------------------------------------------------------------------

    def _on_filter_toggle(self, preset: FilterPreset, btn: QPushButton, checked: bool) -> None:
        btn.setStyleSheet(_filter_btn_style(checked))
        if checked:
            node_ids: list[str] = []
            for spec in preset.nodes:
                node = EQNode(
                    freq=spec.freq,
                    gain_db=spec.gain_db,
                    q=spec.q,
                    filter_type=spec.filter_type,  # type: ignore[arg-type]
                )
                self._dsp.add_node(node)
                node_ids.append(node.id)
            self._active_preset_nodes[preset.name] = node_ids
            self._active_preset_specs[preset.name] = preset
        else:
            for node_id in self._active_preset_nodes.pop(preset.name, []):
                self._dsp.remove_node(node_id)
            self._active_preset_specs.pop(preset.name, None)

        self._recompute_dynamics()
        self._dsp.reset_state()
        self._on_change()

    def _recompute_dynamics(self) -> None:
        limiter_preset: FilterPreset | None = None
        compressor_preset: FilterPreset | None = None
        for p in self._active_preset_specs.values():
            if p.limiter_enabled:
                limiter_preset = p
            if p.compressor_enabled:
                compressor_preset = p

        self._dsp.limiter_enabled = limiter_preset is not None
        if limiter_preset is not None:
            self._dsp.limiter_db = limiter_preset.limiter_db

        self._dsp.compressor_enabled = compressor_preset is not None
        if compressor_preset is not None:
            self._dsp.compressor_threshold_db = compressor_preset.compressor_threshold_db
            self._dsp.compressor_ratio = compressor_preset.compressor_ratio
            self._dsp.compressor_makeup_db = compressor_preset.compressor_makeup_db
