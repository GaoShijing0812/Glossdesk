"""Runtime configuration for the GlossDesk prototype."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Config:
    # Target window (title substring)
    window_title: str = ""

    # Refresh loop
    interval_ms: int = 1500

    # Engine selection
    ocr_backend: str = "rapidocr"          # rapidocr (default) / (future: paddle, windows)
    translator_backend: str = "mymemory"   # mymemory / echo / (future: maas)
    src_lang: str = "en"
    tgt_lang: str = "zh-CN"

    # OCR filter
    min_conf: float = 0.6
    ocr_max_side: int = 1024  # downscale long side to speed up OCR on big windows

    # Change detection / stability
    diff_threshold: int = 30     # per-pixel gray diff that counts as "changed" (0-255)
    min_roi_area: int = 1500     # below this many changed px => treat as stable (ignore jitter)
    stable_frames: int = 2       # consecutive unchanged frames before re-committing the overlay
    lock_px: int = 24            # reuse previous box coords if a block only jitters within this many px
    big_change_ratio: float = 0.06   # only recompute on "big" change (>6% of pixels)
    cooldown_ms: int = 1500          # minimum ms between recomputes (anti-jitter)
    auto_recompute: bool = True      # overlay mode sets False => frozen (no auto rerender, no jitter)

    # Stability / performance caps
    max_blocks: int = 120        # cap blocks per frame (prevents crashes / huge latency)
    max_translate_blocks: int = 60  # only translate top-N blocks per recompute
    min_recompute_ms: int = 800  # throttle: don't recompute more often than this (anti-jitter)

    # Overlay appearance
    font_size: int = 16
    bg_color: str = "#1E2228"              # opaque backdrop that hides source text
    bg_alpha: int = 255                    # 0-255 (255 = fully opaque, no ghosting)
    fg_color: str = "#FFFFFF"

    # Runtime
    duration: float = 0.0                  # auto-exit after N seconds (0 = run until closed)
    verbose: bool = True

    # Huawei Cloud MaaS translation backend
    maas_endpoint: Optional[str] = None
    maas_token: Optional[str] = None
    maas_model: Optional[str] = None
