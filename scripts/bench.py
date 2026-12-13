"""Benchmark real per-frame latency on a live window and save an overlay preview image.

Measures capture / OCR / translate / total timings over several frames and renders a
preview PNG (translated text drawn on top of the captured region) so alignment can be
inspected by eye. No Qt / no GUI required.

Usage (from project root):
    python scripts/bench.py --window "Visual Studio Code" --frames 5 --translator echo
    python scripts/bench.py --window "Visual Studio Code" --crop 0,0,900,600
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from glossdesk.capture import find_window, get_window_rect, grab_region  # noqa: E402
from glossdesk.ocr import OcrEngine  # noqa: E402
from glossdesk.translate import Translator  # noqa: E402


def load_font(size: int):
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf", "arial.ttf"):
        path = os.path.join(fonts_dir, name)
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def save_preview(image_bgr: np.ndarray, blocks, dst_texts, path: str) -> None:
    rgb = np.ascontiguousarray(image_bgr[:, :, ::-1])
    base = Image.fromarray(rgb).convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for b in blocks:
        draw.rectangle([b.x - 2, b.y - 2, b.x + b.w + 4, b.y + b.h + 3], fill=(30, 34, 40, 255))
    base = Image.alpha_composite(base, layer)
    draw2 = ImageDraw.Draw(base)
    for b, dst in zip(blocks, dst_texts):
        font = load_font(max(10, min(b.h - 2, 28)))
        draw2.text((b.x + 1, b.y), dst, fill=(255, 255, 255, 255), font=font)
    base.convert("RGB").save(path)
    print(f"preview saved: {os.path.abspath(path)}")


def parse_crop(text: str):
    if not text:
        return None
    parts = [int(v) for v in text.split(",")]
    if len(parts) != 4:
        raise ValueError("crop must be x,y,w,h")
    return parts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", required=True)
    ap.add_argument("--frames", type=int, default=5)
    ap.add_argument("--translator", default="echo")
    ap.add_argument("--min-conf", type=float, default=0.6)
    ap.add_argument("--max-side", type=int, default=1280, help="downscale long side before OCR")
    ap.add_argument("--crop", default="", help="relative crop inside window: x,y,w,h")
    ap.add_argument("--preview", default="overlay_preview.png")
    args = ap.parse_args()

    crop = parse_crop(args.crop)

    win = find_window(args.window)
    if win is None:
        print("window not found:", args.window)
        return 2
    print("target:", win.title)

    ocr = OcrEngine("rapidocr", args.min_conf, args.max_side)
    translator = Translator(args.translator, "en", "zh-CN")

    capture_ms, ocr_ms, translate_ms, total_ms = [], [], [], []
    last = None
    for i in range(args.frames):
        t0 = time.perf_counter()
        rect = get_window_rect(win.hwnd)
        image = grab_region(rect) if rect else None
        t1 = time.perf_counter()
        if image is None:
            print("grab failed")
            continue
        img_for_ocr = image
        if crop:
            cx, cy, cw, ch = crop
            img_for_ocr = image[cy:cy + ch, cx:cx + cw]
        blocks = ocr.recognize(img_for_ocr)
        t2 = time.perf_counter()
        dst = translator.translate_batch([b.text for b in blocks])
        t3 = time.perf_counter()
        capture_ms.append((t1 - t0) * 1000)
        ocr_ms.append((t2 - t1) * 1000)
        translate_ms.append((t3 - t2) * 1000)
        total_ms.append((t3 - t0) * 1000)
        print(
            f"frame#{i + 1:02d} blocks={len(blocks):02d} "
            f"capture={(t1 - t0) * 1000:.0f} ocr={(t2 - t1) * 1000:.0f} "
            f"translate={(t3 - t2) * 1000:.0f} total={(t3 - t0) * 1000:.0f} ms"
        )
        last = (img_for_ocr, blocks, dst)

    def stat(name: str, arr):
        if arr:
            print(f"  {name:10s} avg={statistics.mean(arr):6.0f}ms "
                  f"min={min(arr):6.0f} max={max(arr):6.0f}")

    print("summary:")
    stat("capture", capture_ms)
    stat("ocr", ocr_ms)
    stat("translate", translate_ms)
    stat("total", total_ms)

    if last is not None:
        save_preview(last[0], last[1], last[2], args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
