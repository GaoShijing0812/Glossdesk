"""Frame pipeline with stable-commit strategy + reusable capturer.

- Reuses a single mss ScreenCapturer (created in the worker thread) for stability.
- Stable-commit: keep last overlay while content changes (never blank), re-commit after the
  screen settles; font buckets; long-paragraph blocks skipped in-place; capped blocks.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from .capture import ScreenCapturer, get_window_rect
from .config import Config
from .maas import MaasConfig
from .ocr import OcrEngine
from .textfilter import load_blocklist, should_translate
from .translate import Translator

Rect = Tuple[int, int, int, int]


@dataclass
class OverlayBlock:
    x: int
    y: int
    w: int
    h: int
    src: str
    dst: str
    conf: float
    bg: Tuple[int, int, int] = (30, 34, 40)
    long: bool = False


@dataclass
class _RelBlock:
    x: int
    y: int
    w: int
    h: int
    src: str
    dst: str
    conf: float
    bg: Tuple[int, int, int]
    long: bool


@dataclass
class FrameResult:
    ok: bool
    blocks: List[OverlayBlock]
    rect: Optional[Rect]
    timings: Dict[str, float]
    message: str = ""
    changed: bool = True


def _sample_bg(image_bgr: np.ndarray, x: int, y: int, w: int, h: int) -> Tuple[int, int, int]:
    height, width = image_bgr.shape[:2]
    pad = 6
    top = image_bgr[max(0, y - pad):y, max(0, x):min(width, x + w)]
    bottom = image_bgr[min(height, y + h):min(height, y + h + pad), max(0, x):min(width, x + w)]
    parts = [p.reshape(-1, 3) for p in (top, bottom) if p.size]
    if not parts:
        return (30, 34, 40)
    med = np.median(np.vstack(parts), axis=0).astype(int)
    return int(med[2]), int(med[1]), int(med[0])


def _any_change(prev_gray: np.ndarray, cur_gray: np.ndarray, threshold: int, min_area: int) -> bool:
    diff = cv2.absdiff(prev_gray, cur_gray)
    _, mask = cv2.threshold(diff, threshold, 255, cv2.THRESH_BINARY)
    return int(cv2.countNonZero(mask)) > max(20, min_area)


class Pipeline:
    def __init__(self, hwnd: int, config: Config):
        self.hwnd = hwnd
        self.config = config
        self.ocr = OcrEngine(config.ocr_backend, config.min_conf, config.ocr_max_side)
        maas_config = None
        if config.translator_backend == "maas" and config.maas_endpoint:
            maas_config = MaasConfig(
                endpoint=config.maas_endpoint,
                api_key=config.maas_token or "",
                model=config.maas_model or "pangu",
            )
        self.translator = Translator(
            config.translator_backend, config.src_lang, config.tgt_lang, timeout=5.0, maas_config=maas_config
        )
        self._capturer = ScreenCapturer()
        self._blocklist = load_blocklist()
        self._prev_gray: Optional[np.ndarray] = None
        self._prev_size: Optional[Tuple[int, int]] = None
        self._rel: List[_RelBlock] = []
        self._stable_count = 0
        self._committed = False
        self._last_recompute = 0.0
        self._force_refresh = False

    def close(self) -> None:
        self._capturer.close()

    def refresh(self) -> None:
        self._force_refresh = True

    def _recompute(self, image: np.ndarray) -> Tuple[List[_RelBlock], float]:
        t = time.perf_counter()
        height, width = image.shape[:2]
        candidates = []
        for b in self.ocr.recognize(image):
            text = b.text.strip()
            if b.h < 6 or not should_translate(text, self._blocklist):
                continue
            is_long = (b.h > 44) or (b.w > 0.75 * width) or (len(text) > 80)
            candidates.append((b, text, is_long))
        if len(candidates) > self.config.max_blocks:
            candidates.sort(key=lambda item: item[0].conf, reverse=True)
            candidates = candidates[: self.config.max_blocks]

        texts = [c[1] for c in candidates]
        limit = self.config.max_translate_blocks
        if len(texts) > limit:
            head = texts[:limit]
            head_dst = self.translator.translate_batch(head)
            mapping = {t: d for t, d in zip(head, head_dst)}
            dsts = [mapping.get(t, t) for t in texts]
        else:
            dsts = self.translator.translate_batch(texts) if texts else []

        rel: List[_RelBlock] = []
        for (block, text, is_long), dst in zip(candidates, dsts):
            bg = _sample_bg(image, block.x, block.y, block.w, block.h)
            rel.append(_RelBlock(block.x, block.y, block.w, block.h, text, dst, block.conf, bg, is_long))
        rel = self._merge_keep_positions(rel)
        self._rel = rel
        return rel, (time.perf_counter() - t)

    def _merge_keep_positions(self, new_rel: List[_RelBlock]) -> List[_RelBlock]:
        """Reuse previous coordinates for the same text to suppress OCR bbox jitter."""
        if not self._rel:
            return new_rel
        lock = self.config.lock_px
        by_text: Dict[str, List[_RelBlock]] = {}
        for old in self._rel:
            by_text.setdefault(old.src, []).append(old)
        merged: List[_RelBlock] = []
        for nb in new_rel:
            locked = False
            for ob in by_text.get(nb.src, []):
                if (abs(ob.x - nb.x) <= lock and abs(ob.y - nb.y) <= lock
                        and abs(ob.w - nb.w) <= lock and abs(ob.h - nb.h) <= lock):
                    merged.append(_RelBlock(ob.x, ob.y, ob.w, ob.h, nb.src, nb.dst, nb.conf, ob.bg, nb.long))
                    locked = True
                    break
            if not locked:
                merged.append(nb)
        return merged

    @staticmethod
    def _build(rel: List[_RelBlock], rect: Rect) -> List[OverlayBlock]:
        left, top = rect[0], rect[1]
        return [OverlayBlock(left + b.x, top + b.y, b.w, b.h, b.src, b.dst, b.conf, b.bg, b.long)
                for b in rel]

    def run_once(self) -> FrameResult:
        t0 = time.perf_counter()
        rect = get_window_rect(self.hwnd)
        if rect is None:
            return FrameResult(False, [], None, {}, "window not available")
        image = self._capturer.grab(rect)
        t1 = time.perf_counter()
        if image is None:
            return FrameResult(False, [], rect, {"capture": t1 - t0}, "grab failed")

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        size = (gray.shape[1], gray.shape[0])
        first = self._prev_gray is None or self._prev_size != size
        count = 0
        if not first:
            diff = cv2.absdiff(self._prev_gray, gray)
            _, mask = cv2.threshold(diff, self.config.diff_threshold, 255, cv2.THRESH_BINARY)
            count = int(cv2.countNonZero(mask))
        area = gray.shape[0] * gray.shape[1]

        ocr_time = 0.0
        did_recompute = False
        changed_pixels = False
        now = time.time()
        force = self._force_refresh
        self._force_refresh = False
        auto = self.config.auto_recompute
        if first or force:
            display_rel, ocr_time = self._recompute(image)
            self._stable_count = 0
            self._committed = True
            self._last_recompute = now
            did_recompute = True
        elif not auto:
            # frozen overlay: never auto re-render (no jitter). User clicks 刷新覆盖 to update.
            display_rel = self._rel
        elif count <= self.config.min_roi_area:
            # stable / minor noise -> keep current overlay, (re)commit once if needed
            self._stable_count += 1
            if not self._committed and self._stable_count >= self.config.stable_frames:
                display_rel, ocr_time = self._recompute(image)
                self._committed = True
                self._last_recompute = now
                did_recompute = True
            else:
                display_rel = self._rel
        else:
            # real change: recompute only on a BIG change and past cooldown, else freeze (no jitter)
            changed_pixels = True
            self._stable_count = 0
            big = count > self.config.big_change_ratio * area
            ready = (now - self._last_recompute) * 1000 >= self.config.cooldown_ms
            if big and ready:
                display_rel, ocr_time = self._recompute(image)
                self._committed = True
                self._last_recompute = now
                did_recompute = True
            else:
                display_rel = self._rel

        self._prev_gray = gray
        self._prev_size = size
        blocks = self._build(display_rel, rect)
        t2 = time.perf_counter()
        timings = {"capture": t1 - t0, "ocr": ocr_time, "translate": 0.0, "total": t2 - t0}
        return FrameResult(True, blocks, rect, timings, changed=did_recompute or changed_pixels)
