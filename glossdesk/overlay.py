"""Transparent, click-through overlay that draws translated text over the target window.

Only short blocks are drawn in-place (long paragraphs don't fit and would look broken);
those are shown in the companion TranslationPanel instead. Font size uses coarse buckets
so neighboring labels keep a consistent, tidy size.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .config import Config
from .pipeline import OverlayBlock


def _font_bucket(pixel: float) -> int:
    px = int(pixel)
    if px <= 16:
        return 14
    if px <= 24:
        return 20
    if px <= 34:
        return 28
    return 36


class Overlay(QWidget):
    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self._blocks: List[OverlayBlock] = []
        self._origin = (0, 0)
        self._font_cache: Dict[int, QFont] = {}
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.resize(10, 10)
        self.hide()

    def _font(self, pixel_size: float) -> QFont:
        px = _font_bucket(pixel_size)
        font = self._font_cache.get(px)
        if font is None:
            font = QFont("Microsoft YaHei")
            font.setPixelSize(px)
            self._font_cache[px] = font
        return font

    def update_region(self, rect: Tuple[int, int, int, int]) -> None:
        left, top, width, height = rect
        if width <= 0 or height <= 0:
            return
        target = QRect(int(left), int(top), int(width), int(height))
        if self.geometry() != target:
            self.setGeometry(target)
        self._origin = (int(left), int(top))

    def set_blocks(self, blocks: List[OverlayBlock]) -> None:
        self._blocks = blocks or []
        self.update()

    def clear(self) -> None:
        self._blocks = []
        self.update()

    def paintEvent(self, event) -> None:
        if not self._blocks:
            return
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setRenderHint(QPainter.TextAntialiasing, True)
            ox, oy = self._origin
            for b in self._blocks:
                if b.long or not b.dst or b.dst == b.src:
                    continue  # long/empty blocks are handled by the panel, not overlay
                try:
                    r, g, bl = b.bg
                    lum = 0.299 * r + 0.587 * g + 0.114 * bl
                    bg = QColor(r, g, bl)
                    fg = QColor(20, 20, 20) if lum > 140 else QColor(255, 255, 255)
                    font = self._font(b.h * 0.92)
                    metrics = QFontMetrics(font)
                    text_w = metrics.horizontalAdvance(b.dst)
                    rect_w = max(b.w, text_w) + 6
                    rect_h = b.h + 4
                    rect = QRect(int(b.x) - ox - 2, int(b.y) - oy - 2, rect_w, rect_h)
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(bg)
                    painter.drawRoundedRect(rect, 3, 3)
                    painter.setFont(font)
                    painter.setPen(QPen(fg))
                    painter.drawText(rect.adjusted(2, 0, -2, 0), Qt.AlignVCenter | Qt.AlignLeft, b.dst)
                except Exception:
                    continue
        finally:
            painter.end()
