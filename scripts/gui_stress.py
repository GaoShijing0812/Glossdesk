"""Real-platform GUI stress test to reproduce crashes (with faulthandler stack dump).

Runs the actual overlay + worker against a real window using the configured DeepSeek
engine for ~25s, so native crashes during OCR / overlay / threading are captured.

Run from project root:
    set DUR=25000 && python scripts/gui_stress.py
"""
from __future__ import annotations

import faulthandler
import json
import os
import sys
import traceback

os.environ.setdefault("QT_SCALE_FACTOR", "1")
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_CRASH = open("crash_stress.log", "w", encoding="utf-8")
faulthandler.enable(file=_CRASH)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from glossdesk.capture import enable_dpi_awareness, list_windows  # noqa: E402
from glossdesk.config import Config  # noqa: E402
from glossdesk.overlay import Overlay  # noqa: E402
from glossdesk.worker import PipelineWorker  # noqa: E402


def load_maas() -> dict:
    try:
        with open("maas_config.json", "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return {}


def main() -> int:
    enable_dpi_awareness()
    maas = load_maas()
    app = QApplication(sys.argv)

    wins = list_windows()
    key = os.environ.get("WIN", "").strip()
    if key:
        pick = [w for w in wins if key.lower() in w.title.lower()]
    else:
        pick = ([w for w in wins if "Claude" in w.title]
                or [w for w in wins if "Visual Studio Code" in w.title]
                or wins)
    if not pick:
        print("no windows") ; return 2
    win = pick[0]
    print("target:", win.title, flush=True)

    config = Config(
        translator_backend="maas",
        maas_endpoint=maas.get("endpoint"),
        maas_token=maas.get("api_key"),
        maas_model=maas.get("model"),
        interval_ms=1200,
    )
    overlay = Overlay(config)
    overlay.show()
    worker = PipelineWorker(win.hwnd, config)
    stats = {"n": 0, "max_blocks": 0}

    def on_frame(result):
        try:
            stats["n"] += 1
            stats["max_blocks"] = max(stats["max_blocks"], len(result.blocks))
            if result.ok:
                if result.rect:
                    overlay.update_region(result.rect)
                    if not overlay.isVisible():
                        overlay.show()
                overlay.set_blocks(result.blocks)
            if stats["n"] % 3 == 0:
                print(f"frame#{stats['n']} ok={result.ok} blocks={len(result.blocks)} "
                      f"changed={result.changed} total_ms={round(result.timings.get('total', 0) * 1000)}",
                      flush=True)
        except Exception:
            traceback.print_exc()

    def on_error(msg):
        print("WORKER ERROR:", msg, flush=True)

    worker.frame_ready.connect(on_frame)
    worker.error.connect(on_error)
    worker.start()

    def done():
        try:
            worker.stop()
            worker.wait(20000)
            overlay.hide()
        except Exception:
            traceback.print_exc()
        app.quit()

    dur = int(os.environ.get("DUR", "25000"))
    QTimer.singleShot(dur, done)
    code = app.exec()
    print(f"STRESS exit_code={code} frames={stats['n']} max_blocks={stats['max_blocks']}", flush=True)
    _CRASH.close()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
