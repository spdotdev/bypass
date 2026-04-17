"""
AI Auto-Tune dialog.

Lets the user choose between:
  0 – Algorithmic (pure FFT, no AI)
  1 – Ollama      (local, offline)
  2 – Claude      (Anthropic API)
  3 – Gemini      (Google API)

Settings (model names, API keys, Ollama URL) are persisted in QSettings.
"""

from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.ai_engine import AIEngine, AIProvider

_OLLAMA_DEFAULTS = ["llama3", "llama3.2", "qwen2.5:7b", "mistral"]
_CLAUDE_DEFAULTS = [
    "claude-sonnet-4-6",
    "claude-opus-4-6",
    "claude-haiku-4-5-20251001",
    "claude-3-5-sonnet-latest",
]
_GEMINI_DEFAULTS = ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"]


class AITuneDialog(QDialog):
    """Provider selection + credentials dialog for AI Auto-Tune."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("AI Auto-Tune")
        self.setMinimumWidth(400)
        self._settings = QSettings("BYPASS", "AITune")
        self._build_ui()
        self._load_settings()
        # Sync stack to saved provider index
        self._stack.setCurrentIndex(self._provider_combo.currentIndex())

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(8)
        self._provider_combo = QComboBox()
        self._provider_combo.addItems(
            [
                "Algorithmic  (no AI, pure FFT)",
                "Ollama  (local / offline)",
                "Claude  (Anthropic API)",
                "Gemini  (Google API)",
            ]
        )
        self._provider_combo.currentIndexChanged.connect(self._stack.setCurrentIndex
                                                         if hasattr(self, "_stack") else lambda i: None)
        form.addRow("Mode:", self._provider_combo)
        layout.addLayout(form)

        # ----- stacked config pages -----
        self._stack = QStackedWidget()
        self._provider_combo.currentIndexChanged.connect(self._stack.setCurrentIndex)

        # Page 0 – algorithmic
        algo_lbl = QLabel(
            "Uses the existing FFT peak-detection algorithm.\n"
            "No internet connection or API key required."
        )
        algo_lbl.setWordWrap(True)
        self._stack.addWidget(algo_lbl)

        # Page 1 – Ollama
        ollama_w = QWidget()
        ollama_f = QFormLayout(ollama_w)
        ollama_f.setSpacing(8)
        self._ollama_url = QLineEdit()
        ollama_f.addRow("Ollama URL:", self._ollama_url)
        self._ollama_model = QComboBox()
        self._ollama_model.setEditable(True)
        self._ollama_model.addItems(_OLLAMA_DEFAULTS)
        ollama_f.addRow("Model:", self._ollama_model)
        refresh_btn = QPushButton("Refresh model list")
        refresh_btn.clicked.connect(self._refresh_ollama)
        ollama_f.addRow("", refresh_btn)
        self._stack.addWidget(ollama_w)

        # Page 2 – Claude
        claude_w = QWidget()
        claude_f = QFormLayout(claude_w)
        claude_f.setSpacing(8)
        self._claude_key = QLineEdit()
        self._claude_key.setPlaceholderText("sk-ant-…  (or set ANTHROPIC_API_KEY env var)")
        self._claude_key.setEchoMode(QLineEdit.EchoMode.Password)
        claude_f.addRow("API Key:", self._claude_key)
        self._claude_model = QComboBox()
        self._claude_model.setEditable(True)
        self._claude_model.addItems(_CLAUDE_DEFAULTS)
        claude_f.addRow("Model:", self._claude_model)
        self._stack.addWidget(claude_w)

        # Page 3 – Gemini
        gemini_w = QWidget()
        gemini_f = QFormLayout(gemini_w)
        gemini_f.setSpacing(8)
        self._gemini_key = QLineEdit()
        self._gemini_key.setPlaceholderText("AIza…  (or set GEMINI_API_KEY env var)")
        self._gemini_key.setEchoMode(QLineEdit.EchoMode.Password)
        gemini_f.addRow("API Key:", self._gemini_key)
        self._gemini_model = QComboBox()
        self._gemini_model.setEditable(True)
        self._gemini_model.addItems(_GEMINI_DEFAULTS)
        gemini_f.addRow("Model:", self._gemini_model)
        self._stack.addWidget(gemini_w)

        layout.addWidget(self._stack)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # ------------------------------------------------------------------
    # Settings persistence
    # ------------------------------------------------------------------

    def _load_settings(self) -> None:
        s = self._settings
        self._provider_combo.setCurrentIndex(int(s.value("provider_index", 0)))
        self._ollama_url.setText(s.value("ollama_url", "http://localhost:11434"))
        self._ollama_model.setCurrentText(s.value("ollama_model", "llama3"))
        self._claude_key.setText(s.value("claude_key", ""))
        self._claude_model.setCurrentText(s.value("claude_model", "claude-sonnet-4-6"))
        self._gemini_key.setText(s.value("gemini_key", ""))
        self._gemini_model.setCurrentText(s.value("gemini_model", "gemini-2.5-flash"))

    def _save_settings(self) -> None:
        s = self._settings
        s.setValue("provider_index", self._provider_combo.currentIndex())
        s.setValue("ollama_url", self._ollama_url.text())
        s.setValue("ollama_model", self._ollama_model.currentText())
        s.setValue("claude_key", self._claude_key.text())
        s.setValue("claude_model", self._claude_model.currentText())
        s.setValue("gemini_key", self._gemini_key.text())
        s.setValue("gemini_model", self._gemini_model.currentText())

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _refresh_ollama(self) -> None:
        url = self._ollama_url.text().strip()
        try:
            models = AIEngine.list_ollama_models(url)
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Ollama — Connection Failed",
                f"URL tried: {url}/api/tags\n\n"
                f"Error: {exc}\n\n"
                "Tips:\n"
                "• Try http://127.0.0.1:11434 instead of localhost\n"
                "• Make sure Ollama is running (check system tray)\n"
                "• Run 'ollama list' in a terminal to verify",
            )
            return

        if models:
            current = self._ollama_model.currentText()
            self._ollama_model.clear()
            self._ollama_model.addItems(models)
            idx = self._ollama_model.findText(current)
            if idx >= 0:
                self._ollama_model.setCurrentIndex(idx)
        else:
            QMessageBox.warning(
                self, "Ollama", "Connected, but no models found.\nRun: ollama pull llama3"
            )

    def _accept(self) -> None:
        self._save_settings()
        self.accept()

    # ------------------------------------------------------------------
    # Result accessors (read after exec() == Accepted)
    # ------------------------------------------------------------------

    def is_algorithmic(self) -> bool:
        return self._provider_combo.currentIndex() == 0

    def get_provider(self) -> str:
        # Index 0 is algorithmic (call is_algorithmic() first); 1=Ollama, 2=Claude, 3=Gemini
        return {1: AIProvider.OLLAMA, 2: AIProvider.CLAUDE, 3: AIProvider.GEMINI}.get(
            self._provider_combo.currentIndex(), AIProvider.OLLAMA
        )

    def get_model(self) -> str:
        idx = self._provider_combo.currentIndex()
        if idx == 1:
            return self._ollama_model.currentText()
        if idx == 2:
            return self._claude_model.currentText()
        if idx == 3:
            return self._gemini_model.currentText()
        return ""

    def get_api_key(self) -> str:
        idx = self._provider_combo.currentIndex()
        if idx == 2:
            return self._claude_key.text()
        if idx == 3:
            return self._gemini_key.text()
        return ""

    def get_ollama_url(self) -> str:
        return self._ollama_url.text().strip()
