"""
Central hub: MainWindow owns all application state and wires together
the audio pipeline, visualiser, and EQ controls.

State variables:
  _file_path      – currently loaded media file (or None)
  _audio          – float32 mono numpy array
  _sample_rate    – int
  _player         – AudioPlayer instance (or None)
  _dsp            – DSPEngine instance
  _is_playing     – bool
  _bypass         – bool
  _loop_start     – float (seconds)
  _loop_end       – float (seconds)
"""

from __future__ import annotations

import queue
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.analyzer import analyze_fft_peaks, load_presets, preset_to_nodes
from core.audio_extractor import AudioPlayer, extract_audio
from core.dsp_engine import DSPEngine
from core.exporter import export_apo, export_easyeffects
from .eq_controls import EQControls, QuickFiltersPanel
from .manual_viewer import ManualViewer
from .spectrum_graph import SpectrumGraph
from .waveform_timeline import WaveformTimeline

ASSETS_DIR = Path(__file__).parent.parent / "assets"

SUPPORTED_MEDIA = (
    "Media files (*.mp4 *.mkv *.avi *.mov *.webm *.mp3 *.wav *.flac *.ogg *.aac);;"
    "All files (*)"
)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BYPASS — Tactical FPS Audio Analyzer")
        self.setMinimumSize(1100, 680)

        logo_path = ASSETS_DIR / "icons" / "logo.svg"
        if logo_path.exists():
            self.setWindowIcon(QIcon(str(logo_path)))

        self._file_path: str | None = None
        self._audio: np.ndarray | None = None
        self._sample_rate: int = 44100
        self._player: AudioPlayer | None = None
        self._dsp = DSPEngine()
        self._is_playing = False
        self._bypass = False
        self._loop_start = 0.0
        self._loop_end = 5.0

        self._raw_q: queue.Queue[np.ndarray] = queue.Queue(maxsize=8)
        self._filtered_q: queue.Queue[np.ndarray] = queue.Queue(maxsize=8)

        self._presets: dict = {}
        try:
            self._presets = load_presets(ASSETS_DIR)
        except FileNotFoundError:
            pass

        self._build_ui()
        self._apply_stylesheet()

        # Timer to drain audio queues and update the visualiser (~60 fps)
        self._viz_timer = QTimer(self)
        self._viz_timer.setInterval(16)
        self._viz_timer.timeout.connect(self._update_visualiser)
        self._viz_timer.start()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        root.addLayout(self._build_toolbar())

        # Main content: spectrum + controls splitter
        tabs = QTabWidget()

        analyzer_tab = QWidget()
        analyzer_layout = QHBoxLayout(analyzer_tab)
        analyzer_layout.setContentsMargins(0, 8, 0, 0)
        analyzer_layout.setSpacing(8)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: spectrum + playback
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        self._spectrum = SpectrumGraph()
        self._spectrum.setMinimumHeight(280)
        left_layout.addWidget(self._spectrum, stretch=1)
        left_layout.addLayout(self._build_playback_controls())

        splitter.addWidget(left)

        # Middle: Quick filters panel
        self._filters_panel = QuickFiltersPanel(
            dsp_engine=self._dsp,
            on_change=self._on_filter_change,
        )
        self._filters_panel.setMinimumWidth(180)
        self._filters_panel.setMaximumWidth(260)
        self._filters_panel.setVisible(False)
        splitter.addWidget(self._filters_panel)

        # Right: EQ controls
        right = QWidget()
        right.setMinimumWidth(320)
        right.setMaximumWidth(460)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 0, 0, 0)
        right_layout.setSpacing(8)

        self._eq_controls = EQControls(
            dsp_engine=self._dsp,
            on_change=self._on_eq_change,
        )
        right_layout.addWidget(self._eq_controls, stretch=1)

        self._eq_panel = right
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 1)

        analyzer_layout.addWidget(splitter)
        tabs.addTab(analyzer_tab, "Analyzer")
        root.addWidget(tabs, stretch=1)

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready — import a media file to begin.")

    def _build_toolbar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(8)

        logo_path = ASSETS_DIR / "icons" / "logo.svg"
        if logo_path.exists():
            logo_label = QLabel()
            renderer = QSvgRenderer(str(logo_path))
            pixmap = QPixmap(32, 32)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            logo_label.setPixmap(pixmap)
            logo_label.setToolTip("BYPASS")
            bar.addWidget(logo_label)
            bar.addSpacing(4)

        import_btn = QPushButton("Import Media…")
        import_btn.setObjectName("accentBtn")
        import_btn.clicked.connect(self._import_media)
        bar.addWidget(import_btn)

        bar.addWidget(self._sep())

        bar.addWidget(QLabel("Auto-analyze:"))

        preloaded_btn = QPushButton("Preloaded Profile")
        preloaded_btn.clicked.connect(self._show_preset_picker)
        bar.addWidget(preloaded_btn)

        clean_btn = QPushButton("Clean Sample FFT")
        clean_btn.setToolTip("Analyze the loaded audio to find dominant footstep frequencies")
        clean_btn.clicked.connect(self._analyze_clean)
        bar.addWidget(clean_btn)

        bar.addStretch()

        apo_btn = QPushButton("Export APO…")
        apo_btn.setToolTip("Export EQ curve to Equalizer APO (.txt)")
        apo_btn.clicked.connect(self._export_apo)
        bar.addWidget(apo_btn)

        ee_btn = QPushButton("Export EasyEffects…")
        ee_btn.setToolTip("Export EQ curve to EasyEffects (.json)")
        ee_btn.clicked.connect(self._export_easyeffects)
        bar.addWidget(ee_btn)

        bar.addWidget(self._sep())

        self._filters_toggle_btn = QPushButton("Filters: OFF")
        self._filters_toggle_btn.setCheckable(True)
        self._filters_toggle_btn.toggled.connect(self._toggle_filters_panel)
        bar.addWidget(self._filters_toggle_btn)

        self._eq_toggle_btn = QPushButton("EQ Panel: ON")
        self._eq_toggle_btn.setCheckable(True)
        self._eq_toggle_btn.toggled.connect(self._toggle_eq_panel)
        bar.addWidget(self._eq_toggle_btn)

        self._bypass_btn = QPushButton("Bypass: OFF")
        self._bypass_btn.setCheckable(True)
        self._bypass_btn.setStyleSheet(
            "QPushButton { color: #ff4444; border: 1px solid #ff4444; }"
            "QPushButton:checked { background-color: #ff4444; color: #ffffff; }"
        )
        self._bypass_btn.toggled.connect(self._toggle_bypass)
        bar.addWidget(self._bypass_btn)

        help_btn = QPushButton("?")
        help_btn.setFixedWidth(36)
        help_btn.setToolTip("Open Help / Manual")
        help_btn.clicked.connect(self._open_help)
        bar.addWidget(help_btn)

        return bar

    def _build_playback_controls(self) -> QVBoxLayout:
        layout = QVBoxLayout()
        layout.setSpacing(6)

        # Waveform timeline with draggable loop region
        self._waveform_timeline = WaveformTimeline()
        self._waveform_timeline.loop_changed.connect(self._on_loop_changed)
        self._waveform_timeline.seek_requested.connect(self._scrub_to)
        layout.addWidget(self._waveform_timeline)

        # Buttons row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        self._play_btn = QPushButton("▶  Play")
        self._play_btn.clicked.connect(self._toggle_play)
        self._play_btn.setEnabled(False)
        btn_row.addWidget(self._play_btn)

        stop_btn = QPushButton("■  Stop")
        stop_btn.clicked.connect(self._stop)
        btn_row.addWidget(stop_btn)

        self._pos_label = QLabel("0:00")
        self._pos_label.setFixedWidth(36)
        btn_row.addWidget(self._sep())
        btn_row.addWidget(self._pos_label)

        btn_row.addStretch()
        btn_row.addWidget(self._sep())

        btn_row.addWidget(QLabel("🔊"))
        self._volume_slider = QSlider(Qt.Orientation.Horizontal)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setValue(100)
        self._volume_slider.setFixedWidth(90)
        self._volume_slider.setToolTip("Playback volume")
        self._volume_slider.valueChanged.connect(self._on_volume_change)
        btn_row.addWidget(self._volume_slider)

        self._volume_label = QLabel("100%")
        self._volume_label.setFixedWidth(36)
        btn_row.addWidget(self._volume_label)

        layout.addLayout(btn_row)
        return layout

    @staticmethod
    def _sep() -> QWidget:
        sep = QWidget()
        sep.setFixedSize(1, 20)
        sep.setStyleSheet("background: #2a2d35;")
        return sep

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _open_help(self) -> None:
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle("Help / Manual")
        dlg.resize(760, 560)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(0, 0, 0, 8)
        layout.addWidget(ManualViewer(ASSETS_DIR), stretch=1)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(dlg.reject)
        layout.addWidget(btns)
        dlg.exec()

    def _import_media(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Media File", "", SUPPORTED_MEDIA)
        if not path:
            return
        self._stop()
        self.statusBar().showMessage(f"Loading {Path(path).name}…")
        try:
            audio, sr = extract_audio(path)
        except Exception as e:
            QMessageBox.critical(self, "Import Error", str(e))
            self.statusBar().showMessage("Import failed.")
            return

        self._file_path = path
        self._audio = audio
        self._sample_rate = sr
        self._play_btn.setEnabled(True)

        dur = len(audio) / sr
        self._loop_end = dur
        self._loop_start = 0.0

        self._waveform_timeline.set_audio(audio, sr)
        self._waveform_timeline.set_loop(0.0, dur)
        self._spectrum.clear_curves()

        self.statusBar().showMessage(
            f"Loaded: {Path(path).name}  —  {dur:.1f}s  |  {sr} Hz  |  {len(audio):,} samples"
        )

    def _toggle_play(self) -> None:
        if self._is_playing:
            self._pause()
        else:
            self._play()

    def _play(self) -> None:
        if self._audio is None:
            return

        if self._player is None:
            self._player = AudioPlayer(
                audio=self._audio,
                sample_rate=self._sample_rate,
                dsp_fn=lambda chunk: self._dsp.process(chunk, self._sample_rate),
                raw_queue=self._raw_q,
                filtered_queue=self._filtered_q,
            )
            self._player.set_volume(self._volume_slider.value() / 100.0)
            self._player.set_loop(self._loop_start, self._loop_end)
            self._player.set_position(self._loop_start)

        self._player.play()
        self._is_playing = True
        self._play_btn.setText("⏸  Pause")

    def _pause(self) -> None:
        if self._player:
            self._player.pause()
        self._is_playing = False
        self._play_btn.setText("▶  Play")

    def _stop(self) -> None:
        if self._player:
            self._player.stop()
            self._player = None
        self._is_playing = False
        self._play_btn.setText("▶  Play")

    def _scrub_to(self, target: float) -> None:
        if self._player:
            self._player.set_position(target)
        self._pos_label.setText(self._fmt_time(target))

    def _on_loop_changed(self, start: float, end: float) -> None:
        self._loop_start = start
        self._loop_end = end
        if self._player:
            self._player.set_loop(start, end)
            if not self._is_playing:
                self._player.set_position(start)

    def _on_volume_change(self, value: int) -> None:
        self._volume_label.setText(f"{value}%")
        if self._player:
            self._player.set_volume(value / 100.0)

    def _toggle_filters_panel(self, checked: bool) -> None:
        self._filters_panel.setVisible(checked)
        self._filters_toggle_btn.setText("Filters: ON" if checked else "Filters: OFF")

    def _toggle_eq_panel(self, checked: bool) -> None:
        self._eq_panel.setVisible(not checked)
        self._eq_toggle_btn.setText("EQ Panel: OFF" if checked else "EQ Panel: ON")

    def _toggle_bypass(self, checked: bool) -> None:
        self._bypass = checked
        self._dsp.bypass = checked
        self._bypass_btn.setText("Bypass: ON" if checked else "Bypass: OFF")

    def _on_filter_change(self) -> None:
        """Called by QuickFiltersPanel after toggling a preset (nodes already added/removed)."""
        self._eq_controls.refresh()

    def _on_eq_change(self) -> None:
        # DSP engine state already updated by EQControls; nothing extra needed.
        pass

    def _show_preset_picker(self) -> None:
        if not self._presets:
            QMessageBox.information(self, "No Presets", "No presets found in assets/presets.json.")
            return

        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QListWidget

        dlg = QDialog(self)
        dlg.setWindowTitle("Select Preset")
        dlg.setMinimumWidth(300)
        layout = QVBoxLayout(dlg)

        lst = QListWidget()
        for key, val in self._presets.items():
            lst.addItem(val.get("name", key))
        lst.setCurrentRow(0)
        layout.addWidget(lst)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        idx = lst.currentRow()
        key = list(self._presets.keys())[idx]
        preset = self._presets[key]

        self._dsp.nodes = preset_to_nodes(preset)
        self._dsp.reset_state()
        self._eq_controls.refresh()
        self.statusBar().showMessage(f"Preset loaded: {preset.get('name', key)}")

    def _analyze_clean(self) -> None:
        if self._audio is None:
            QMessageBox.information(self, "No Media", "Import a media file first.")
            return
        nodes = analyze_fft_peaks(self._audio, self._sample_rate)
        self._dsp.nodes = nodes
        self._dsp.reset_state()
        self._eq_controls.refresh()
        freqs = ", ".join(f"{n.freq:.0f} Hz" for n in nodes)
        self.statusBar().showMessage(f"FFT analysis found peaks at: {freqs}")

    def _export_apo(self) -> None:
        if not self._dsp.nodes:
            QMessageBox.information(self, "No Nodes", "Add at least one EQ node before exporting.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export APO Config", "eq_config.txt", "Text files (*.txt)")
        if path:
            export_apo(self._dsp.nodes, path, preamp_db=self._dsp.preamp_db)
            self.statusBar().showMessage(f"Exported APO config → {path}")

    def _export_easyeffects(self) -> None:
        if not self._dsp.nodes:
            QMessageBox.information(self, "No Nodes", "Add at least one EQ node before exporting.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export EasyEffects Preset", "eq_preset.json", "JSON files (*.json)")
        if path:
            export_easyeffects(self._dsp.nodes, path, preamp_db=self._dsp.preamp_db)
            self.statusBar().showMessage(f"Exported EasyEffects preset → {path}")

    # ------------------------------------------------------------------
    # Visualiser timer callback
    # ------------------------------------------------------------------

    def _update_visualiser(self) -> None:
        raw = filtered = None
        while not self._raw_q.empty():
            try:
                raw = self._raw_q.get_nowait()
            except Exception:
                break
        while not self._filtered_q.empty():
            try:
                filtered = self._filtered_q.get_nowait()
            except Exception:
                break

        if raw is not None:
            self._spectrum.update_curves(raw, filtered, self._sample_rate)

        # Update timeline playhead and position label
        if self._player and self._audio is not None:
            pos = self._player.position
            self._waveform_timeline.set_position(pos)
            self._pos_label.setText(self._fmt_time(pos))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        m = int(seconds) // 60
        s = int(seconds) % 60
        return f"{m}:{s:02d}"

    def _apply_stylesheet(self) -> None:
        icons = str(ASSETS_DIR / "icons").replace("\\", "/")
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background: #0d0d0f;
                color: #e8eaed;
                font-family: 'Inter', 'Segoe UI', sans-serif;
                font-size: 13px;
            }
            QPushButton {
                background: #1e2128;
                border: 1px solid #2a2d35;
                border-radius: 5px;
                padding: 5px 12px;
                color: #9ca3af;
            }
            QPushButton:hover { border-color: #00c9ff; color: #e8eaed; }
            QPushButton:pressed { background: #16181c; }
            QPushButton#accentBtn {
                background: rgba(0, 201, 255, 0.12);
                border-color: #00c9ff;
                color: #00c9ff;
                font-weight: 600;
            }
            QPushButton#accentBtn:hover { background: rgba(0, 201, 255, 0.22); }
            QPushButton:checked { border-color: #f59e0b; color: #f59e0b; }
            QSlider::groove:horizontal {
                height: 4px; background: #2a2d35; border-radius: 2px;
            }
            QSlider::handle:horizontal {
                width: 12px; height: 12px; margin: -4px 0;
                background: #00c9ff; border-radius: 6px;
            }
            QTabWidget::pane { border: 1px solid #2a2d35; background: #16181c; }
            QTabBar::tab {
                background: #1e2128; border: 1px solid #2a2d35;
                padding: 6px 16px; margin-right: 2px;
                border-top-left-radius: 4px; border-top-right-radius: 4px;
            }
            QTabBar::tab:selected { background: #16181c; border-bottom-color: #16181c; color: #00c9ff; }
            QScrollArea { border: none; }
            QScrollBar:vertical { background: #16181c; width: 8px; }
            QScrollBar::handle:vertical { background: #2a2d35; border-radius: 4px; }
            QStatusBar { color: #6b7280; border-top: 1px solid #1e2128; }
            QComboBox {
                background: #16181c; border: 1px solid #2a2d35; border-radius: 4px;
                padding: 3px 6px; color: #e8eaed;
            }
            QDoubleSpinBox {
                background: #16181c; border: 1px solid #2a2d35; border-radius: 4px;
                padding: 3px 6px; color: #e8eaed;
            }
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
                width: 18px;
                background: #2a2d35;
                border-left: 1px solid #3a3d45;
                subcontrol-origin: border;
            }
            QDoubleSpinBox::up-button {
                subcontrol-position: top right;
                border-bottom: 1px solid #3a3d45;
                border-top-right-radius: 3px;
            }
            QDoubleSpinBox::down-button {
                subcontrol-position: bottom right;
                border-bottom-right-radius: 3px;
            }
            QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
                background: #3a3d45;
            }
            QLabel { color: #9ca3af; }
        """ + f"""
            QDoubleSpinBox::up-arrow {{
                image: url({icons}/arrow-up.svg);
                width: 8px; height: 5px;
            }}
            QDoubleSpinBox::down-arrow {{
                image: url({icons}/arrow-down.svg);
                width: 8px; height: 5px;
            }}
        """)

    def closeEvent(self, event) -> None:
        self._stop()
        self._viz_timer.stop()
        event.accept()
