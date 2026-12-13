"""Benchmark the real pipeline (with incremental OCR) on a live window.

Shows the first frame (full OCR) vs subsequent steady frames (reuse / partial OCR),
so the incremental speed-up can be measured.

Usage (from project root):
    python scripts/bench_pipeline.py --window "Visual Studio Code" --frames 8 --translator echo
    python scripts/bench_pipeline.py --window "Visual Studio Code" --no-incremental
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from glossdesk.capture import find_window  # noqa: E402
from glossdesk.config import Config  # noqa: E402
from glossdesk.pipeline import Pipeline  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", required=True)
    ap.add_argument("--frames", type=int, default=8)
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--translator", default="echo")
    ap.add_argument("--no-incremental", action="store_true")
    args = ap.parse_args()

    win = find_window(args.window)
    if win is None:
        print("window not found:", args.window)
        return 2
    cfg = Config(
        interval_ms=int(args.interval * 1000),
        translator_backend=args.translator,
        enable_incremental=not args.no_incremental,
    )
    pipe = Pipeline(win.hwnd, cfg)
    print("target:", win.title, "| incremental:", cfg.enable_incremental)

    for i in range(args.frames):
        result = pipe.run_once()
        if not result.ok:
            print(f"frame#{i + 1:02d} skip: {result.message}")
            time.sleep(args.interval)
            continue
        t = result.timings
        print(
            f"frame#{i + 1:02d} changed={result.changed!s:5s} blocks={len(result.blocks):02d} "
            f"capture={t['capture'] * 1000:5.0f} ocr={t['ocr'] * 1000:6.0f} "
            f"translate={t['translate'] * 1000:5.0f} total={t['total'] * 1000:6.0f} ms"
        )
        time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
