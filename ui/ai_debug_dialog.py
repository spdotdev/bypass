"""
AI Tune debug dialog — shows exactly what the app detected, sent, and received.
Opens automatically after every AI Tune call.
"""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
)


class AIDebugDialog(QDialog):
    def __init__(
        self,
        peak_summary: str,
        system_prompt: str,
        user_prompt: str,
        raw_response: str,
        parsed_nodes: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("AI Tune — Debug Info")
        self.setMinimumSize(640, 480)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Inspect what was detected, sent to the LLM, and returned:"))

        tabs = QTabWidget()

        tabs.addTab(self._text_tab(peak_summary),  "① Peaks detected")
        tabs.addTab(self._text_tab(f"[SYSTEM]\n{system_prompt}\n\n[USER]\n{user_prompt}"), "② Prompt sent")
        tabs.addTab(self._text_tab(raw_response),  "③ Raw LLM response")
        tabs.addTab(self._text_tab(parsed_nodes),  "④ Parsed EQ nodes")

        layout.addWidget(tabs)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    @staticmethod
    def _text_tab(content: str) -> QTextEdit:
        w = QTextEdit()
        w.setReadOnly(True)
        w.setFont(QFont("Courier New", 9))
        w.setPlainText(content)
        return w
