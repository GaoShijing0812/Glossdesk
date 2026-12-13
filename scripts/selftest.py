"""Offline self-test for the OCR + translation pipeline (no GUI / no target window).

Generates a synthetic English UI image, runs OCR then translation and prints
blocks plus timing. Useful to verify the core pipeline without a live app.

Usage (from project root, the folder containing the glossdesk package)::

    python scripts/selftest.py echo
    python scripts/selftest.py mymemory
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from glossdesk.ocr import OcrEngine  # noqa: E402
from glossdesk.translate import Translator  # noqa: E402


def make_image() -> np.ndarray:
    img = Image.new("RGB", (680, 220), (30, 34, 40))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 28)
    except Exception:
        font = ImageFont.load_default()
    draw.text((20, 24), "Settings   Network   Privacy", fill=(235, 235, 235), font=font)
    draw.text((20, 84), "Download updates automatically", fill=(235, 235, 235), font=font)
    draw.text((20, 144), "Advanced configuration options", fill=(235, 235, 235), font=font)
    draw.text((20, 190), "Connection timed out. Retry?", fill=(235, 235, 235), font=font)
    rgb = np.array(img)
    return np.ascontiguousarray(rgb[:, :, ::-1])  # RGB -> BGR


def main() -> int:
    backend = sys.argv[1] if len(sys.argv) > 1 else "echo"
    image = make_image()

    t = time.perf_counter()
    ocr = OcrEngine("rapidocr", 0.5)
    print(f"ocr init      : {(time.perf_counter() - t) * 1000:.0f} ms")

    t = time.perf_counter()
    blocks = ocr.recognize(image)
    print(f"ocr recognize : {(time.perf_counter() - t) * 1000:.0f} ms, {len(blocks)} blocks")
    for b in blocks:
        print(f"   ({b.x:3d},{b.y:3d},{b.w:3d},{b.h:3d}) conf={b.conf:.2f}  {b.text!r}")

    translator = Translator(backend, "en", "zh-CN")
    texts = [b.text for b in blocks]
    t = time.perf_counter()
    dst = translator.translate_batch(texts)
    print(f"translate[{backend}] : {(time.perf_counter() - t) * 1000:.0f} ms")
    for s, d in zip(texts, dst):
        print(f"   {s!r} -> {d!r}")

    # second pass should hit cache
    t = time.perf_counter()
    translator.translate_batch(texts)
    print(f"translate(2nd/cache) : {(time.perf_counter() - t) * 1000:.0f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
