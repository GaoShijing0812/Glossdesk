"""Background pipeline thread. Builds the pipeline inside the thread; supports manual refresh."""
from __future__ import annotations

import time

from PySide6.QtCore import QThread, Signal

from .config import Config
from .pipeline import Pipeline


class PipelineWorker(QThread):
    frame_ready = Signal(object)
    error = Signal(str)

    def __init__(self, hwnd: int, config: Config):
        super().__init__()
        self.hwnd = hwnd
        self.config = config
        self.interval = max(200, int(config.interval_ms)) / 1000.0
        self._running = True
        self._pipeline = None

    def stop(self) -> None:
        self._running = False

    def request_refresh(self) -> None:
        if self._pipeline is not None:
            self._pipeline.refresh()

    def run(self) -> None:
        try:
            self._pipeline = Pipeline(self.hwnd, self.config)
        except Exception as exc:  # noqa: BLE001
            self.error.emit(f"初始化失败: {exc}")
            return
        pipeline = self._pipeline
        while self._running:
            start = time.perf_counter()
            try:
                result = pipeline.run_once()
                self.frame_ready.emit(result)
            except Exception as exc:  # noqa: BLE001
                self.error.emit(str(exc))
            sleep = self.interval - (time.perf_counter() - start)
            if sleep > 0:
                time.sleep(sleep)
        try:
            pipeline.close()
        except Exception:
            pass
