"""Probe OCR block stability across frames for a real window.

Prints per-frame block count + a few sample (text,x,y,w,h) so we can see whether OCR
boxes jitter frame-to-frame (the cause of overlay "jumping").

Usage (from project root):
    python scripts/frame_probe.py --window "Docker" --frames 6
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from glossdesk.capture import ScreenCapturer, find_window, get_window_rect, list_windows  # noqa: E402
from glossdesk.ocr import OcrEngine  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", required=True)
    ap.add_argument("--frames", type=int, default=6)
    ap.add_argument("--sleep", type=float, default=0.6)
    args = ap.parse_args()

    win = find_window(args.window)
    if win is None:
        print("not found:", args.window)
        for w in list_windows():
            print("  ", w.title)
        return 2
    print("target:", win.title)
    cap = ScreenCapturer()
    ocr = OcrEngine("rapidocr", 0.5, 1024)
    try:
        for i in range(args.frames):
            rect = get_window_rect(win.hwnd)
            img = cap.grab(rect) if rect else None
            if img is None:
                print(f"frame#{i + 1} grab failed")
                continue
            t = time.perf_counter()
            blocks = ocr.recognize(img)
            dt = (time.perf_counter() - t) * 1000
            sample = [(b.text[:16], b.x, b.y, b.w, b.h) for b in blocks[:5]]
            print(f"frame#{i + 1} blocks={len(blocks)} ocr={dt:.0f}ms sample={sample}")
            time.sleep(args.sleep)
    finally:
        cap.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
