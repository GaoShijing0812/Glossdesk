"""Application assembly for the CLI one-shot mode: overlay + worker + Qt loop."""
from __future__ import annotations

import sys
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from .capture import find_window, list_windows
from .config import Config
from .overlay import Overlay
from .pipeline import FrameResult
from .worker import PipelineWorker


def _log(msg: str) -> None:
    print(msg, flush=True)


def run_app(config: Config) -> int:
    win = find_window(config.window_title)
    if win is None:
        _log(f"[GlossDesk] target window not found: '{config.window_title}'")
        for w in list_windows():
            _log(f"  0x{w.hwnd:X}  {w.title}")
        return 2
    _log(f"[GlossDesk] target: 0x{win.hwnd:X}  {win.title}")

    app = QApplication(sys.argv)
    overlay = Overlay(config)
    overlay.show()
    worker = PipelineWorker(win.hwnd, config)

    stats = {"frames": 0, "total": 0.0, "ocr": 0.0, "translate": 0.0, "blocks": 0}
    started = time.perf_counter()

    def on_frame(result: FrameResult) -> None:
        if not result.ok:
            return
        if result.rect:
            overlay.update_region(result.rect)
            if not overlay.isVisible():
                overlay.show()
        else:
            overlay.hide()
        overlay.set_blocks(result.blocks)
        stats["frames"] += 1
        stats["total"] += result.timings.get("total", 0.0)
        stats["ocr"] += result.timings.get("ocr", 0.0)
        stats["translate"] += result.timings.get("translate", 0.0)
        stats["blocks"] += len(result.blocks)
        if config.verbose:
            t = result.timings
            _log(f"frame#{stats['frames']:03d} blocks={len(result.blocks):02d} "
                 f"ocr={t.get('ocr', 0) * 1000:.0f}ms translate={t.get('translate', 0) * 1000:.0f}ms "
                 f"total={t.get('total', 0) * 1000:.0f}ms")

    def on_error(msg: str) -> None:
        _log(f"[GlossDesk] error: {msg}")

    worker.frame_ready.connect(on_frame)
    worker.error.connect(on_error)
    worker.start()

    if config.duration > 0:
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(app.quit)
        timer.start(int(config.duration * 1000))

    code = app.exec()
    worker.stop()
    worker.wait(20000)
    _print_summary(stats, started)
    return code


def _print_summary(stats, started) -> None:
    dur = time.perf_counter() - started
    frames = max(1, stats["frames"])
    _log("")
    _log("[GlossDesk] summary")
    _log(f"  run time      : {dur:.1f}s")
    _log(f"  frames        : {stats['frames']}")
    _log(f"  avg total     : {stats['total'] / frames * 1000:.0f} ms")
    _log(f"  avg ocr       : {stats['ocr'] / frames * 1000:.0f} ms")
    _log(f"  avg translate : {stats['translate'] / frames * 1000:.0f} ms")
    _log(f"  avg blocks    : {stats['blocks'] / frames:.1f}")
