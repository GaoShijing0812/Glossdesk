"""Generate a demo: synthetic English UI -> OCR -> selective translation -> overlay preview.

Demonstrates: (1) selective translation (Chinese / paths / brand terms are NOT translated),
(2) translated text uses each block's own source font height (consistent sizes).

Usage (from project root):
    python scripts/demo_image.py
"""
from __future__ import annotations

import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from glossdesk.ocr import OcrEngine  # noqa: E402
from glossdesk.textfilter import load_blocklist, should_translate  # noqa: E402
from glossdesk.translate import Translator  # noqa: E402

_MEASURE = ImageDraw.Draw(Image.new("RGB", (4, 4)))


def font(size: int):
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in ("msyh.ttc", "simhei.ttf", "arial.ttf"):
        path = os.path.join(fonts_dir, name)
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def measure(text: str, size: int):
    f = font(size)
    box = _MEASURE.textbbox((0, 0), text, font=f)
    return f, box[2] - box[0], box[3] - box[1]


def despace_camel(text: str) -> str:
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)


def make_ui():
    width, height = 820, 430
    img = Image.new("RGB", (width, height), (28, 30, 34))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, width, 36], fill=(45, 48, 54))
    draw.text((14, 9), "Application Settings", fill=(185, 185, 185), font=font(16))
    items = ["General", "Network Settings", "Privacy and Security", "Appearance"]
    y = 58
    for item in items:
        draw.text((30, y), item, fill=(232, 232, 232), font=font(22))
        y += 44
    # path -> should NOT be translated
    draw.text((30, 240), r"C:\Program Files\GlossDesk\config.json", fill=(150, 200, 150), font=font(18))
    # brand/tech terms -> should NOT be translated
    draw.text((30, 276), "OpenMV   Node.js   Rpi   PaddleOCR", fill=(150, 170, 220), font=font(18))
    # already Chinese -> should NOT be translated
    draw.text((30, 312), "无人机系统设计 与 配置分析", fill=(220, 220, 220), font=font(20))
    # normal sentences -> should be translated
    draw.text((30, 350), "Automatically download and install updates", fill=(205, 205, 205), font=font(20))
    draw.text((30, 386), "Connection timed out. Retry?", fill=(210, 120, 120), font=font(20))
    rgb = np.array(img)
    return img, np.ascontiguousarray(rgb[:, :, ::-1])


def _bg_color(arr, x, y, w, h, fallback=(30, 34, 40)):
    height, width = arr.shape[:2]
    pad = 6
    top = arr[max(0, y - pad):y, max(0, x):min(width, x + w)]
    bottom = arr[min(height, y + h):min(height, y + h + pad), max(0, x):min(width, x + w)]
    parts = [p.reshape(-1, 3) for p in (top, bottom) if p.size]
    if not parts:
        return fallback
    med = np.median(np.vstack(parts), axis=0).astype(int)
    return int(med[0]), int(med[1]), int(med[2])


def _text_color(bg):
    lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    return (20, 20, 20) if lum > 140 else (255, 255, 255)


def draw_overlay(base_img, blocks, dst_texts, path: str) -> None:
    arr = np.array(base_img)
    base = base_img.convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    rects = []
    for b, text in zip(blocks, dst_texts):
        size = max(8, int(b.h * 0.95))          # match source text height
        _, tw, _ = measure(text, size)
        rect_w = max(b.w, tw) + 6
        rect_h = b.h + 4
        x0, y0 = b.x - 2, b.y - 2
        bg = _bg_color(arr, x0, y0, rect_w, rect_h)
        draw.rectangle([x0, y0, x0 + rect_w, y0 + rect_h], fill=bg + (255,))
        rects.append((x0, y0, rect_w, rect_h, bg, text))
    base = Image.alpha_composite(base, layer)
    draw2 = ImageDraw.Draw(base)
    for (x0, y0, rect_w, rect_h, bg, text) in rects:
        size = max(8, int((rect_h - 4) * 0.95))
        f, tw, th = measure(text, size)
        tx = x0 + 2
        ty = y0 + max(0, (rect_h - th) // 2) - 1
        draw2.text((tx, ty), text, fill=_text_color(bg) + (255,), font=f)
    base.convert("RGB").save(path)
    print("saved:", os.path.abspath(path))


def main() -> int:
    base_img, bgr = make_ui()
    ocr = OcrEngine("rapidocr", 0.5, max_side=1600)
    raw_blocks = ocr.recognize(bgr)
    print("ocr blocks:", len(raw_blocks))

    kept = []
    src_for_translate = []
    blocklist = load_blocklist()
    for b in raw_blocks:
        if should_translate(b.text, blocklist):
            kept.append(b)
            src_for_translate.append(despace_camel(b.text))
            print(f"  TRANSLATE  {b.text!r}")
        else:
            print(f"  skip       {b.text!r}")

    translator = Translator("mymemory", "en", "zh-CN")
    dst = translator.translate_batch(src_for_translate)
    for b, s, t in zip(kept, src_for_translate, dst):
        print(f"    {s!r} -> {t!r}")
    draw_overlay(base_img, kept, dst, "demo_zh.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
