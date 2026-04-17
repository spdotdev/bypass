"""
AI Sound Engineer Chat dialog.

The user describes sounds to remove or enhance (wind, rain, gunfire, etc.)
and the LLM responds with advice and optional EQ suggestions.

When the LLM includes an EQ_SUGGESTION block, an "Apply EQ" button appears.
"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.ai_engine import AIEngine

_PROMPTS_FILE = Path(__file__).parent.parent / "prompts.json"


def _load_chat_system() -> str:
    with open(_PROMPTS_FILE, encoding="utf-8") as f:
        return json.load(f)["chat_system"]


# ---------------------------------------------------------------------------
# Background worker
# ---------------------------------------------------------------------------

class _ChatWorker(QThread):
    replied = Signal(str, object)  # reply text, list[EQNode] | None
    error = Signal(str)

    def __init__(self, engine: AIEngine, messages: list[dict], system_prompt: str) -> None:
        super().__init__()
        self._engine = engine
        self._messages = messages
        self._system_prompt = system_prompt

    def run(self) -> None:
        try:
            reply, nodes = self._engine.send_chat_message(self._messages, self._system_prompt)
            self.replied.emit(reply, nodes)
        except Exception as exc:
            self.error.emit(str(exc))


# ---------------------------------------------------------------------------
# Chat dialog
# ---------------------------------------------------------------------------

class AIChatDialog(QDialog):
    # Emitted when the user wants to apply a suggested EQ
    apply_nodes = Signal(list)

    def __init__(self, engine: AIEngine, peak_summary: str, game_name: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("AI Sound Engineer")
        self.setMinimumSize(540, 580)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)

        self._engine = engine
        self._peak_summary = peak_summary
        self._game_name = game_name
        self._messages: list[dict] = []
        self._worker: _ChatWorker | None = None
        self._pending_nodes = None

        self._build_ui()
        self._apply_stylesheet()
        self._send_context_opening()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)
        root.setContentsMargins(10, 10, 10, 10)

        # Context banner
        banner = QLabel(
            f"Game: <b>{self._game_name}</b> &nbsp;|&nbsp; "
            f"Peaks loaded: {self._peak_summary.count('Hz')} detected"
        )
        banner.setObjectName("banner")
        root.addWidget(banner)

        # Chat history
        self._history = QTextEdit()
        self._history.setReadOnly(True)
        self._history.setFont(QFont("Segoe UI", 9))
        self._history.setObjectName("history")
        root.addWidget(self._history, stretch=1)

        # Apply EQ bar (hidden until LLM suggests one)
        self._apply_bar = QWidget()
        apply_row = QHBoxLayout(self._apply_bar)
        apply_row.setContentsMargins(0, 0, 0, 0)
        self._apply_label = QLabel("EQ suggestion ready")
        self._apply_label.setObjectName("applyLabel")
        apply_row.addWidget(self._apply_label, stretch=1)
        self._apply_btn = QPushButton("Apply EQ →")
        self._apply_btn.setObjectName("applyBtn")
        self._apply_btn.clicked.connect(self._apply_suggestion)
        apply_row.addWidget(self._apply_btn)
        self._apply_bar.setVisible(False)
        root.addWidget(self._apply_bar)

        # Input row
        input_row = QHBoxLayout()
        input_row.setSpacing(6)

        self._input = _ChatInput()
        self._input.submitted.connect(self._send)
        self._input.setPlaceholderText(
            'Describe what to remove or change — e.g. "remove the wind noise" or "the rain is too loud"'
        )
        input_row.addWidget(self._input, stretch=1)

        self._send_btn = QPushButton("Send")
        self._send_btn.setObjectName("sendBtn")
        self._send_btn.setFixedWidth(64)
        self._send_btn.clicked.connect(self._send)
        input_row.addWidget(self._send_btn)

        root.addLayout(input_row)

        self._status = QLabel("")
        self._status.setObjectName("status")
        root.addWidget(self._status)

    def _apply_stylesheet(self) -> None:
        self.setStyleSheet("""
            QDialog { background: #0d0d0f; color: #e8eaed; }
            QLabel#banner {
                background: #1a1d24; border: 1px solid #2a2d35;
                border-radius: 6px; padding: 6px 10px;
                color: #9aa0ad; font-size: 11px;
            }
            QTextEdit#history {
                background: #12141a; border: 1px solid #2a2d35;
                border-radius: 6px; padding: 8px; color: #e8eaed;
            }
            QTextEdit {
                background: #1e2128; border: 1px solid #2a2d35;
                border-radius: 6px; padding: 6px; color: #e8eaed;
            }
            QPushButton#sendBtn {
                background: rgba(0,201,255,0.12); border: 1px solid #00c9ff;
                color: #00c9ff; border-radius: 6px; font-weight: 600; padding: 6px;
            }
            QPushButton#sendBtn:hover { background: rgba(0,201,255,0.22); }
            QPushButton#sendBtn:disabled { border-color: #2a2d35; color: #555; }
            QPushButton#applyBtn {
                background: rgba(168,85,247,0.15); border: 1px solid #a855f7;
                color: #a855f7; border-radius: 6px; font-weight: 600;
                padding: 6px 12px;
            }
            QPushButton#applyBtn:hover { background: rgba(168,85,247,0.28); }
            QLabel#applyLabel { color: #a855f7; font-weight: 600; }
            QLabel#status { color: #555; font-size: 11px; }
        """)

    # ------------------------------------------------------------------
    # Opening context message (not shown to user, primes the LLM)
    # ------------------------------------------------------------------

    def _send_context_opening(self) -> None:
        context = (
            f"I am working on audio from: {self._game_name}\n\n"
            f"Detected frequency peaks in the loaded clip:\n{self._peak_summary}\n\n"
            "I will describe sounds I want to remove or change. Please help me build the right EQ."
        )
        self._messages.append({"role": "user", "content": context})
        # Show a friendly greeting in the UI without waiting for the LLM
        self._append_message(
            "assistant",
            f"Hello! I can see the frequency peaks from your <b>{self._game_name}</b> clip. "
            "Tell me what sounds you want to remove or change — for example: "
            "<i>\"remove the wind\"</i>, <i>\"the rain is too loud\"</i>, "
            "or <i>\"there's a constant hum around 300 Hz\"</i>.",
        )

    # ------------------------------------------------------------------
    # Send / receive
    # ------------------------------------------------------------------

    def _send(self) -> None:
        text = self._input.toPlainText().strip()
        if not text or (self._worker and self._worker.isRunning()):
            return

        self._input.clear()
        self._apply_bar.setVisible(False)
        self._pending_nodes = None

        self._messages.append({"role": "user", "content": text})
        self._append_message("user", text)

        self._set_busy(True)

        try:
            system_prompt = _load_chat_system()
        except Exception as exc:
            self._append_message("assistant", f"⚠ Could not load prompts.json: {exc}")
            self._set_busy(False)
            return

        self._worker = _ChatWorker(self._engine, list(self._messages), system_prompt)
        self._worker.replied.connect(self._on_reply)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    def _on_reply(self, reply: str, nodes) -> None:
        self._messages.append({"role": "assistant", "content": reply})

        # Strip EQ_SUGGESTION block from displayed text
        display = reply
        if "EQ_SUGGESTION:" in reply:
            display = reply[:reply.index("EQ_SUGGESTION:")].strip()

        self._append_message("assistant", display)

        if nodes:
            self._pending_nodes = nodes
            freqs = ", ".join(f"{n.freq:.0f} Hz" for n in nodes)
            self._apply_label.setText(f"EQ suggestion: {freqs}")
            self._apply_bar.setVisible(True)

        self._set_busy(False)

    def _on_error(self, msg: str) -> None:
        self._append_message("assistant", f"⚠ Error: {msg}")
        self._set_busy(False)

    def _apply_suggestion(self) -> None:
        if self._pending_nodes:
            self.apply_nodes.emit(self._pending_nodes)
            self._apply_bar.setVisible(False)
            self._append_message(
                "assistant",
                "EQ applied. You can keep refining — tell me what still sounds off."
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _append_message(self, role: str, text: str) -> None:
        if role == "user":
            color = "#00c9ff"
            label = "You"
        else:
            color = "#a855f7"
            label = "AI Engineer"

        # Convert newlines to <br> for HTML display
        html_text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        # Restore intentional <b> and <i> tags from our own strings
        for tag in ("b", "i"):
            html_text = (
                html_text
                .replace(f"&lt;{tag}&gt;", f"<{tag}>")
                .replace(f"&lt;/{tag}&gt;", f"</{tag}>")
            )
        html_text = html_text.replace("\n", "<br>")

        self._history.append(
            f'<p><span style="color:{color};font-weight:600">{label}</span><br>'
            f'<span style="color:#e8eaed">{html_text}</span></p>'
        )
        # Scroll to bottom
        sb = self._history.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _set_busy(self, busy: bool) -> None:
        self._send_btn.setEnabled(not busy)
        self._input.setEnabled(not busy)
        self._status.setText("Thinking…" if busy else "")


# ---------------------------------------------------------------------------
# Input widget — submits on Enter, newline on Shift+Enter
# ---------------------------------------------------------------------------

class _ChatInput(QTextEdit):
    submitted = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(56)
        self.setFont(QFont("Segoe UI", 9))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.submitted.emit()
                return
        else:
            super().keyPressEvent(event)
