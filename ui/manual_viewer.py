"""
Documentation viewer: renders the Markdown manual files in a read-only text browser.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTabWidget, QTextBrowser, QVBoxLayout, QWidget


class ManualViewer(QWidget):
    def __init__(self, assets_dir: str | Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._assets = Path(assets_dir)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        tabs = QTabWidget()
        tabs.addTab(self._make_tab("manuals/win_apo.md"), "Windows — Equalizer APO")
        tabs.addTab(self._make_tab("manuals/lin_easyeffects.md"), "Linux — EasyEffects")
        layout.addWidget(tabs)

    def _make_tab(self, rel_path: str) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setStyleSheet(
            "QTextBrowser { background: #16181c; color: #e8eaed; "
            "border: none; font-family: 'Inter', sans-serif; font-size: 13px; }"
        )

        path = self._assets / rel_path
        if path.exists():
            text = path.read_text(encoding="utf-8")
            # Basic Markdown → HTML for headings, bold, code, lists
            browser.setMarkdown(text)
        else:
            browser.setPlainText(f"Manual not found: {path}")

        layout.addWidget(browser)
        return widget
