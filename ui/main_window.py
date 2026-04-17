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
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSlider,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.analyzer import analyze_fft_peaks, get_fft_peak_summary, load_presets, preset_to_nodes
from core.audio_extractor import AudioPlayer, extract_audio
from core.dsp_engine import DSPEngine
from core.exporter import export_apo, export_easyeffects
from .eq_controls import EQControls, QuickFiltersPanel
from .manual_viewer import ManualViewer
from .spectrum_graph import SpectrumGraph
from .waveform_timeline import WaveformTimeline

ASSETS_DIR = Path(__file__).parent.parent / "assets"


class _ImportWorker(QThread):
    """Background thread that loads audio so the UI stays responsive."""

    finished = Signal(object, int)  # np.ndarray, sample_rate
    error = Signal(str)

    def __init__(self, path: str) -> None:
        super().__init__()
        self._path = path

    def run(self) -> None:
        try:
            audio, sr = extract_audio(self._path)
            self.finished.emit(audio, sr)
        except Exception as exc:
            self.error.emit(str(exc))


class _AIWorker(QThread):
    """Background thread that calls the LLM and emits the resulting EQ nodes."""

    finished = Signal(list, object)  # list[EQNode], AIEngine (for debug info)
    error = Signal(str, object)      # message, AIEngine (for debug info)

    def __init__(self, engine, game_name: str, peak_summary: str) -> None:
        super().__init__()
        self._engine = engine
        self._game_name = game_name
        self._peak_summary = peak_summary

    def run(self) -> None:
        try:
            nodes = self._engine.get_eq_nodes(self._game_name, self._peak_summary)
            self.finished.emit(nodes, self._engine)
        except Exception as exc:
            self.error.emit(str(exc), self._engine)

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
        self._dsp.bypass = True  # EQ starts inactive; user enables via Bypass button
        self._is_playing = False
        self._bypass = False
        self._loop_start = 0.0
        self._loop_end = 5.0

        self._eq_panel: QWidget | None = None
        self._ai_worker: _AIWorker | None = None

        self._raw_q: queue.Queue[np.ndarray] = queue.Queue(maxsize=8)
        self._filtered_q: queue.Queue[np.ndarray] = queue.Queue(maxsize=8)

        self._active_preset_name: str = ""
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
        self._stack = QStackedWidget()
        self.setCentralWidget(self._stack)

        self._stack.addWidget(self._build_welcome_page())   # index 0
        self._stack.addWidget(self._build_main_page())      # index 1
        self._stack.setCurrentIndex(0)

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready — import a media file to begin.")

    def _build_welcome_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(24)

        # Logo
        logo_path = ASSETS_DIR / "icons" / "logo.svg"
        if logo_path.exists():
            logo_label = QLabel()
            renderer = QSvgRenderer(str(logo_path))
            pixmap = QPixmap(72, 72)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            logo_label.setPixmap(pixmap)
            logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(logo_label)

        # App name
        name_label = QLabel("BYPASS")
        name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name_label.setStyleSheet(
            "color: #e8eaed; font-size: 36px; font-weight: 700; letter-spacing: 6px;"
        )
        layout.addWidget(name_label)

        # Tagline
        tag_label = QLabel("Tactical FPS Audio Analyzer")
        tag_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tag_label.setStyleSheet("color: #4b5563; font-size: 13px; letter-spacing: 2px;")
        layout.addWidget(tag_label)

        layout.addSpacing(16)

        # Import button
        import_btn = QPushButton("  Import Media…")
        import_btn.setObjectName("accentBtn")
        import_btn.setFixedSize(200, 44)
        import_btn.setToolTip("Open a video or audio file for analysis")
        import_btn.clicked.connect(self._import_media)
        import_btn.setStyleSheet(
            "QPushButton#accentBtn {"
            "  background: rgba(0,201,255,0.10);"
            "  border: 1px solid #00c9ff;"
            "  border-radius: 8px;"
            "  color: #00c9ff;"
            "  font-size: 14px;"
            "  font-weight: 600;"
            "}"
            "QPushButton#accentBtn:hover { background: rgba(0,201,255,0.20); }"
            "QPushButton#accentBtn:pressed { background: rgba(0,201,255,0.05); }"
        )
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(import_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Hint
        hint = QLabel("Supports MP4, MKV, AVI, MOV, MP3, WAV, FLAC and more")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet("color: #374151; font-size: 11px;")
        layout.addWidget(hint)

        return page

    def _build_main_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        root.addLayout(self._build_file_bar())
        root.addWidget(self._hline())
        root.addLayout(self._build_tools_bar())

        # Main content: spectrum + controls splitter
        tabs = QTabWidget()
        tabs.tabBar().hide()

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

        # Sync toggle button states to initial panel visibility
        self._eq_toggle_btn.setChecked(True)  # EQ panel starts visible

        return page

    def _build_file_bar(self) -> QHBoxLayout:
        """Top bar: identity + import on the left; EQ toggle + export + help on the right."""
        bar = QHBoxLayout()
        bar.setSpacing(8)

        logo_path = ASSETS_DIR / "icons" / "logo.svg"
        if logo_path.exists():
            logo_label = QLabel()
            renderer = QSvgRenderer(str(logo_path))
            pixmap = QPixmap(28, 28)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            logo_label.setPixmap(pixmap)
            logo_label.setToolTip("BYPASS")
            bar.addWidget(logo_label)
            bar.addSpacing(4)

        import_btn = QPushButton("  Import Media…")
        import_btn.setObjectName("accentBtn")
        import_btn.setToolTip("Open a video or audio file for analysis")
        import_btn.clicked.connect(self._import_media)
        bar.addWidget(import_btn)

        bar.addStretch()

        # EQ toggle lives here, grouped with export (all "output" actions)
        self._bypass_btn = QPushButton("EQ: OFF")
        self._bypass_btn.setCheckable(True)
        self._bypass_btn.setToolTip("Toggle EQ processing on/off")
        self._bypass_btn.setStyleSheet(
            "QPushButton { color: #ff4444; border: 1px solid #ff4444; border-radius: 5px; padding: 5px 12px; }"
            "QPushButton:hover { background: rgba(255,68,68,0.1); }"
            "QPushButton:checked { background-color: #1a4a1a; border-color: #22c55e; color: #22c55e; }"
        )
        self._bypass_btn.toggled.connect(self._toggle_bypass)
        bar.addWidget(self._bypass_btn)

        bar.addWidget(self._sep())

        apo_btn = QPushButton("Export APO…")
        apo_btn.setToolTip("Export EQ curve to Equalizer APO (.txt)")
        apo_btn.clicked.connect(self._export_apo)
        bar.addWidget(apo_btn)

        ee_btn = QPushButton("Export EasyEffects…")
        ee_btn.setToolTip("Export EQ curve to EasyEffects (.json)")
        ee_btn.clicked.connect(self._export_easyeffects)
        bar.addWidget(ee_btn)

        bar.addWidget(self._sep())

        help_btn = QPushButton("?")
        help_btn.setFixedWidth(32)
        help_btn.setToolTip("Open Help / Manual")
        help_btn.clicked.connect(self._open_help)
        bar.addWidget(help_btn)

        return bar

    def _build_tools_bar(self) -> QHBoxLayout:
        """Second bar: analysis + filters on the left; AI tools on the right."""
        bar = QHBoxLayout()
        bar.setSpacing(6)

        # --- Analysis group ---
        preloaded_btn = QPushButton("Preloaded Profile")
        preloaded_btn.setToolTip("Load a game preset (CS2, Valorant, Warzone…)")
        preloaded_btn.clicked.connect(self._show_preset_picker)
        bar.addWidget(preloaded_btn)

        self._filters_toggle_btn = QPushButton("Filters")
        self._filters_toggle_btn.setCheckable(True)
        self._filters_toggle_btn.setToolTip("Show/hide Quick Filters panel")
        self._filters_toggle_btn.toggled.connect(self._toggle_filters_panel)
        bar.addWidget(self._filters_toggle_btn)

        clean_btn = QPushButton("Clean Sample FFT")
        clean_btn.setToolTip("Analyze the loaded audio to find dominant footstep frequencies")
        clean_btn.clicked.connect(self._analyze_clean)
        bar.addWidget(clean_btn)

        bar.addWidget(self._sep())

        # --- AI tools ---
        chat_btn = QPushButton("✦ AI Chat…")
        chat_btn.setObjectName("aiBtn")
        chat_btn.setToolTip("Chat with an AI sound engineer to remove specific sounds")
        chat_btn.clicked.connect(self._open_ai_chat)
        bar.addWidget(chat_btn)

        ai_btn = QPushButton("✦ AI Tune…")
        ai_btn.setObjectName("aiBtn")
        ai_btn.setToolTip(
            "Hybrid AI Auto-Tune: Python does the FFT math, an LLM reasons over the results.\n"
            "Choose Ollama (offline), Claude, or Gemini."
        )
        ai_btn.clicked.connect(self._analyze_ai)
        bar.addWidget(ai_btn)

        bar.addStretch()

        self._eq_toggle_btn = QPushButton("EQ Panel")
        self._eq_toggle_btn.setCheckable(True)
        self._eq_toggle_btn.setToolTip("Show/hide Parametric EQ panel")
        self._eq_toggle_btn.toggled.connect(self._toggle_eq_panel)
        bar.addWidget(self._eq_toggle_btn)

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

    @staticmethod
    def _hline() -> QWidget:
        line = QWidget()
        line.setFixedHeight(1)
        line.setStyleSheet("background: #1e2128;")
        return line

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

        filename = Path(path).name
        self.statusBar().showMessage(f"Loading {filename}…")

        # Progress dialog — indeterminate (min=max=0) because we have no per-step progress
        progress = QProgressDialog(f"Importing  {filename}…", None, 0, 0, self)
        progress.setWindowTitle("Importing")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumWidth(360)
        progress.setCancelButton(None)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        progress.show()

        self._import_path = path
        self._import_progress = progress

        worker = _ImportWorker(path)
        worker.finished.connect(self._on_import_done)
        worker.error.connect(self._on_import_error)
        # Keep a reference so it isn't GC'd before it finishes
        self._import_worker = worker
        worker.start()

    def _on_import_done(self, audio, sr: int) -> None:
        self._import_progress.close()

        path = self._import_path
        self._file_path = path
        self._audio = audio
        self._sample_rate = sr
        self._play_btn.setEnabled(True)
        self._stack.setCurrentIndex(1)  # Switch to main UI

        dur = len(audio) / sr
        self._loop_end = dur
        self._loop_start = 0.0

        self._waveform_timeline.set_audio(audio, sr)
        self._waveform_timeline.set_loop(0.0, dur)
        self._spectrum.clear_curves()

        self.statusBar().showMessage(
            f"Loaded: {Path(path).name}  —  {dur:.1f}s  |  {sr} Hz  |  {len(audio):,} samples"
        )

    def _on_import_error(self, message: str) -> None:
        self._import_progress.close()
        QMessageBox.critical(self, "Import Error", message)
        self.statusBar().showMessage("Import failed.")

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

    def _toggle_eq_panel(self, checked: bool) -> None:
        if self._eq_panel:
            self._eq_panel.setVisible(checked)

    def _toggle_bypass(self, checked: bool) -> None:
        self._bypass = checked
        self._dsp.bypass = not checked  # checked = EQ active
        self._bypass_btn.setText("EQ: ON" if checked else "EQ: OFF")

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

        self._active_preset_name = preset.get("name", key)
        self._dsp.nodes = preset_to_nodes(preset)
        self._dsp.reset_state()
        self._eq_controls.refresh()
        self.statusBar().showMessage(f"Preset loaded: {self._active_preset_name}")

    def _selected_audio(self) -> np.ndarray:
        """Return the loop-region slice of the audio (or the full array if no selection)."""
        if self._audio is None:
            return np.array([], dtype=np.float32)
        start = int(self._loop_start * self._sample_rate)
        end = int(self._loop_end * self._sample_rate)
        sliced = self._audio[start:end]
        return sliced if len(sliced) > 0 else self._audio

    def _analyze_clean(self) -> None:
        if self._audio is None:
            QMessageBox.information(self, "No Media", "Import a media file first.")
            return
        audio = self._selected_audio()
        nodes = analyze_fft_peaks(audio, self._sample_rate)
        self._dsp.nodes = nodes
        self._dsp.reset_state()
        self._eq_controls.refresh()
        freqs = ", ".join(f"{n.freq:.0f} Hz" for n in nodes)
        self.statusBar().showMessage(f"FFT analysis found peaks at: {freqs}")

    def _analyze_ai(self) -> None:
        if self._audio is None:
            QMessageBox.information(self, "No Media", "Import a media file first.")
            return

        if self._ai_worker and self._ai_worker.isRunning():
            QMessageBox.information(self, "AI Tune", "An AI request is already in progress.")
            return

        from .ai_tune_dialog import AITuneDialog
        from core.ai_engine import AIEngine

        dlg = AITuneDialog(self)
        if dlg.exec() != AITuneDialog.DialogCode.Accepted:
            return

        if dlg.is_algorithmic():
            self._analyze_clean()
            return

        # Derive game name: active preset > filename keyword > generic fallback
        game_name = self._active_preset_name or "FPS Game"
        if game_name == "FPS Game" and self._file_path:
            stem = Path(self._file_path).stem.lower()
            for known in ("cs2", "valorant", "warzone", "apex", "battlefield"):
                if known in stem:
                    game_name = known.upper()
                    break

        peak_summary = get_fft_peak_summary(self._selected_audio(), self._sample_rate)

        engine = AIEngine(
            provider=dlg.get_provider(),
            model=dlg.get_model(),
            api_key=dlg.get_api_key(),
            ollama_base_url=dlg.get_ollama_url(),
        )

        duration = self._loop_end - self._loop_start
        provider_label = dlg.get_provider().capitalize()
        self.statusBar().showMessage(
            f"AI Tune: analysing {duration:.1f}s selection → {provider_label} ({dlg.get_model()})…"
        )

        self._ai_worker = _AIWorker(engine, game_name, peak_summary)
        self._ai_worker.finished.connect(self._apply_ai_nodes)
        self._ai_worker.error.connect(self._on_ai_error)
        self._ai_worker._peak_summary_for_debug = peak_summary
        self._ai_worker.start()

    def _apply_ai_nodes(self, nodes: list, engine) -> None:
        from .ai_debug_dialog import AIDebugDialog
        from core.ai_engine import get_system_prompt

        peak_summary = getattr(self._ai_worker, "_peak_summary_for_debug", "")
        parsed_text = "\n".join(
            f"  {n.filter_type.upper():8s}  {n.freq:.0f} Hz  gain={n.gain_db:+.1f} dB  Q={n.q:.2f}"
            for n in nodes
        ) or "  (none)"

        AIDebugDialog(
            peak_summary=peak_summary,
            system_prompt=get_system_prompt(),
            user_prompt=engine.last_user_prompt,
            raw_response=engine.last_raw_response,
            parsed_nodes=parsed_text,
            parent=self,
        ).show()

        if not nodes:
            self.statusBar().showMessage("AI Tune: model returned no nodes.")
            return
        self._dsp.nodes = nodes
        self._dsp.reset_state()
        self._eq_controls.refresh()
        # Leave button at OFF (EQ inactive) — user presses Bypass: ON to hear it
        self._bypass = False
        self._dsp.bypass = True
        self._bypass_btn.setChecked(False)
        freqs = ", ".join(f"{n.freq:.0f} Hz" for n in nodes)
        self.statusBar().showMessage(f"AI Tune ready — press Bypass to enable. Nodes: {freqs}")

    def _on_ai_error(self, msg: str, engine) -> None:
        from .ai_debug_dialog import AIDebugDialog
        from core.ai_engine import get_system_prompt

        peak_summary = getattr(self._ai_worker, "_peak_summary_for_debug", "")
        AIDebugDialog(
            peak_summary=peak_summary,
            system_prompt=get_system_prompt(),
            user_prompt=engine.last_user_prompt,
            raw_response=engine.last_raw_response or "(no response — error before LLM call)",
            parsed_nodes="(parse failed)",
            parent=self,
        ).show()

        self.statusBar().showMessage(f"AI Tune error: {msg}")
        QMessageBox.critical(self, "AI Tune Error", msg)

    def _open_ai_chat(self) -> None:
        if self._audio is None:
            QMessageBox.information(self, "No Media", "Import a media file first.")
            return

        from .ai_tune_dialog import AITuneDialog
        from .ai_chat_dialog import AIChatDialog
        from core.ai_engine import AIEngine

        dlg = AITuneDialog(self)
        if dlg.exec() != AITuneDialog.DialogCode.Accepted:
            return
        if dlg.is_algorithmic():
            QMessageBox.information(self, "AI Chat", "Select an AI provider to use the chat.")
            return

        engine = AIEngine(
            provider=dlg.get_provider(),
            model=dlg.get_model(),
            api_key=dlg.get_api_key(),
            ollama_base_url=dlg.get_ollama_url(),
        )

        game_name = self._active_preset_name or "FPS Game"
        peak_summary = get_fft_peak_summary(self._selected_audio(), self._sample_rate)

        chat = AIChatDialog(engine, peak_summary, game_name, parent=self)
        chat.apply_nodes.connect(self._apply_chat_nodes)
        chat.show()

    def _apply_chat_nodes(self, nodes: list) -> None:
        self._dsp.nodes = nodes
        self._dsp.reset_state()
        self._eq_controls.refresh()
        self._bypass = False
        self._dsp.bypass = True
        self._bypass_btn.setChecked(False)
        freqs = ", ".join(f"{n.freq:.0f} Hz" for n in nodes)
        self.statusBar().showMessage(f"Chat EQ applied — press Bypass to enable. Nodes: {freqs}")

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
            QPushButton#aiBtn {
                background: rgba(168, 85, 247, 0.12);
                border-color: #a855f7;
                color: #a855f7;
                font-weight: 600;
            }
            QPushButton#aiBtn:hover { background: rgba(168, 85, 247, 0.22); }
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
