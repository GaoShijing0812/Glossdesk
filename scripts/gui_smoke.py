"""Real-GUI smoke test with crash logging (faulthandler).

Builds the actual MainWindow on the real platform, selects a target window, starts
translation for a few seconds, then stops. Writes crash log so native crashes during
OCR / overlay / threading can be captured.

Run from project root:
    python scripts/gui_smoke.py
"""
from __future__ import annotations

import faulthandler
import os
import sys
import traceback

os.environ.setdefault("QT_SCALE_FACTOR", "1")
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_CRASH = open("crash_smoke.log", "w", encoding="utf-8")
faulthandler.enable(file=_CRASH)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from glossdesk.capture import enable_dpi_awareness  # noqa: E402
from glossdesk.ui import MainWindow  # noqa: E402


def main() -> int:
    enable_dpi_awareness()
    app = QApplication(sys.argv)
    win = MainWindow()
    win.trans_combo.setCurrentIndex(1)  # echo (offline, still exercises OCR + overlay)

    target_row = 0
    for i in range(win.win_list.count()):
        text = win.win_list.item(i).text()
        if "Visual Studio Code" in text or "Program Manager" in text:
            target_row = i
            break
    if win.win_list.count():
        win.win_list.setCurrentRow(target_row)
        print("selected:", win.win_list.currentItem().text(), flush=True)
    win.show()

    QTimer.singleShot(600, win.start)

    def stop():
        try:
            win.stop()
        except Exception:
            traceback.print_exc()
        app.quit()

    QTimer.singleShot(8000, stop)
    code = app.exec()
    print("gui_smoke exit code:", code, flush=True)
    _CRASH.close()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
