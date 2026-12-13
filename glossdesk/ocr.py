"""OCR engine with a pluggable backend (default: RapidOCR / onnxruntime)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

import cv2
import numpy as np


@dataclass
class OcrBlock:
    text: str
    x: int
    y: int
    w: int
    h: int
    conf: float


def _has_ascii_alpha(text: str) -> bool:
    return any(("a" <= c <= "z") or ("A" <= c <= "Z") for c in text)


class OcrEngine:
    """Wrapper so the OCR backend can be swapped without touching the pipeline.

    ``max_side`` downscales the long side of large screenshots before OCR
    (then maps boxes back), which is the main lever for real-time latency.
    """

    def __init__(self, backend: str = "rapidocr", min_conf: float = 0.6, max_side: int = 1280):
        self.backend = backend
        self.min_conf = min_conf
        self.max_side = max_side
        self._engine = None
        self._load()

    def _load(self) -> None:
        if self.backend == "rapidocr":
            from rapidocr_onnxruntime import RapidOCR

            self._engine = RapidOCR()
        else:
            raise ValueError(f"unsupported ocr backend: {self.backend}")

    def recognize(self, image_bgr: np.ndarray) -> List[OcrBlock]:
        scale = 1.0
        height, width = image_bgr.shape[:2]
        long_side = max(height, width)
        if self.max_side and long_side > self.max_side:
            scale = self.max_side / float(long_side)
            image_in = cv2.resize(image_bgr, (int(width * scale), int(height * scale)))
        else:
            image_in = image_bgr

        result, _ = self._engine(image_in)
        blocks: List[OcrBlock] = []
        if not result:
            return blocks

        inv = 1.0 / scale
        for item in result:
            box = item[0]
            text = str(item[1]).strip()
            try:
                score = float(item[2])
            except Exception:
                score = 0.0
            if not text or score < self.min_conf:
                continue
            if not _has_ascii_alpha(text):
                continue
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
            x0 = max(0, int(min(xs) * inv))
            y0 = max(0, int(min(ys) * inv))
            x1 = int(max(xs) * inv)
            y1 = int(max(ys) * inv)
            bw = max(1, x1 - x0)
            bh = max(1, y1 - y0)
            blocks.append(OcrBlock(text, x0, y0, bw, bh, score))
        return blocks
