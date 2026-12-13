"""Companion panel that lists source -> translation pairs.

Best for long-text / chat apps (e.g. Claude) where in-place overlay is unstable:
it never covers the original window, never jitters, and needs no pixel alignment.
"""
from __future__ import annotations

from typing import List

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from .pipeline import OverlayBlock


class TranslationPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GlossDesk · 译文对照")
        self.resize(460, 720)
        layout = QVBoxLayout(self)
        tip = QLabel("原文 → 译文（实时对照，不覆盖原窗口）")
        layout.addWidget(tip)
        self.edit = QPlainTextEdit()
        self.edit.setReadOnly(True)
        self.edit.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        font = QFont("Microsoft YaHei")
        font.setPixelSize(15)
        self.edit.setFont(font)
        layout.addWidget(self.edit)

    def set_blocks(self, blocks: List[OverlayBlock]) -> None:
        lines = []
        for b in blocks:
            if b.dst and b.dst != b.src:
                lines.append(f"• {b.src}\n   → {b.dst}")
            else:
                lines.append(f"• {b.src}")
        text = "\n\n".join(lines)
        if text != self.edit.toPlainText():
            self.edit.setPlainText(text)

    def clear(self) -> None:
        self.edit.clear()
