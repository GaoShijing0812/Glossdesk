"""GlossDesk entry point.

Run from the project root (the folder containing the ``glossdesk`` package)::

    python main.py                         # 启动图形界面（推荐）
    python main.py --list-windows          # 命令行：列出可见窗口
    python main.py --window "Docker"       # 命令行：直接对某窗口实时翻译
    python main.py --window "Docker" --duration 30 --translator echo
"""
from __future__ import annotations

import argparse
import faulthandler
import os
import sys

_CRASH_LOG = None


def _configure_qt_env() -> None:
    # Keep Qt coordinates in physical pixels so they line up with mss / GetWindowRect.
    os.environ.setdefault("QT_SCALE_FACTOR", "1")
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
    os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false")


def _install_crash_logging() -> None:
    global _CRASH_LOG
    try:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "glossdesk_crash.log")
        _CRASH_LOG = open(path, "a", encoding="utf-8")
        faulthandler.enable(file=_CRASH_LOG)
    except Exception:
        pass

    def _hook(exc_type, exc, tb):
        import traceback

        text = "".join(traceback.format_exception(exc_type, exc, tb))
        sys.stderr.write(text)
        if _CRASH_LOG is not None:
            try:
                _CRASH_LOG.write(text)
                _CRASH_LOG.flush()
            except Exception:
                pass

    sys.excepthook = _hook


_configure_qt_env()
_install_crash_logging()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="GlossDesk - window auto-overlay translator"
    )
    p.add_argument("--window", default="", help="target window title keyword (substring); omit to launch GUI")
    p.add_argument("--list-windows", action="store_true", help="list visible windows and exit")
    p.add_argument("--interval", type=int, default=1500, help="refresh interval in ms (default 1500)")
    p.add_argument("--ocr-backend", default="rapidocr", choices=["rapidocr"])
    p.add_argument("--translator", default="mymemory", choices=["mymemory", "echo", "maas"])
    p.add_argument("--min-conf", type=float, default=0.6, help="min OCR confidence")
    p.add_argument("--font-size", type=int, default=16, help="overlay base font size")
    p.add_argument("--duration", type=float, default=0.0, help="auto exit after N seconds (0 = infinity)")
    p.add_argument("--quiet", action="store_true", help="suppress per-frame logs")
    return p


def run_gui() -> int:
    from PySide6.QtWidgets import QApplication

    from glossdesk.ui import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


def main(argv=None) -> int:
    # Imported here so QT_* env vars are set before PySide6 is imported.
    from glossdesk.app import run_app
    from glossdesk.capture import enable_dpi_awareness, list_windows
    from glossdesk.config import Config

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    enable_dpi_awareness()
    args = build_parser().parse_args(argv)

    if args.list_windows:
        for w in list_windows():
            print(f"0x{w.hwnd:X}\t{w.title}")
        return 0
    if not args.window:
        return run_gui()

    config = Config(
        window_title=args.window,
        interval_ms=args.interval,
        ocr_backend=args.ocr_backend,
        translator_backend=args.translator,
        min_conf=args.min_conf,
        font_size=args.font_size,
        duration=args.duration,
        verbose=not args.quiet,
    )
    return run_app(config)


if __name__ == "__main__":
    raise SystemExit(main())
