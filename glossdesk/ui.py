"""GlossDesk main GUI window.

Display modes:
  - 原位覆盖 (overlay): draw Chinese over original text — short UI (menus/buttons).
  - 译文对照面板 (panel): list 原文→译文 in a side panel — chat/long text (e.g. Claude).

Translation engines: mymemory / echo / maas (Huawei Cloud). For maas, fill endpoint/key/model
(saved locally to maas_config.json, git-ignored) or set GLOSSDESK_MAAS_* env vars.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Dict, Optional

from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .capture import get_window_rect, list_windows
from .config import Config
from .overlay import Overlay
from .panel import TranslationPanel
from .pipeline import FrameResult
from .worker import PipelineWorker

if getattr(sys, "frozen", False):
    _MAAS_FILE = os.path.join(os.path.dirname(sys.executable), "maas_config.json")
else:
    _MAAS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "maas_config.json")


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GlossDesk - 桌面软件实时翻译")
        self.resize(580, 760)
        self.overlay: Optional[Overlay] = None
        self.panel: Optional[TranslationPanel] = None
        self.worker: Optional[PipelineWorker] = None
        self._hwnd_by_row: Dict[int, int] = {}
        self._build_ui()
        self._load_maas()
        self.refresh_windows()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        box1 = QGroupBox("1. 选择目标窗口（选一个含英文界面的软件窗口）")
        v1 = QVBoxLayout(box1)
        self.win_list = QListWidget()
        v1.addWidget(self.win_list)
        row = QHBoxLayout()
        self.refresh_btn = QPushButton("刷新窗口列表")
        self.refresh_btn.clicked.connect(self.refresh_windows)
        row.addWidget(self.refresh_btn)
        v1.addLayout(row)
        layout.addWidget(box1)

        box2 = QGroupBox("2. 参数")
        form = QFormLayout(box2)
        self.mode_combo = QComboBox()
        self.mode_combo.addItems([
            "原位覆盖（适合菜单/按钮/设置等短文本）",
            "译文对照面板（适合 Claude 等聊天/长文本，推荐）",
        ])
        self.mode_combo.setCurrentIndex(1)
        form.addRow("显示模式:", self.mode_combo)
        self.trans_combo = QComboBox()
        self.trans_combo.addItems([
            "mymemory（免费在线，真翻译，慢/一般）",
            "echo（离线占位，只加[译]）",
            "maas/大模型API（华为云·DeepSeek·智谱，OpenAI兼容）",
        ])
        self.trans_combo.setCurrentIndex(0)
        form.addRow("翻译引擎:", self.trans_combo)
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(300, 10000)
        self.interval_spin.setSingleStep(100)
        self.interval_spin.setValue(1500)
        self.interval_spin.setSuffix(" ms")
        form.addRow("刷新间隔:", self.interval_spin)
        self.conf_spin = QDoubleSpinBox()
        self.conf_spin.setRange(0.10, 0.99)
        self.conf_spin.setSingleStep(0.05)
        self.conf_spin.setValue(0.60)
        form.addRow("OCR 置信度:", self.conf_spin)
        layout.addWidget(box2)

        box_maas = QGroupBox("3. 大模型 API 配置（OpenAI 兼容：华为云 MaaS / DeepSeek / 智谱GLM 等；选 maas 引擎时使用）")
        mform = QFormLayout(box_maas)
        self.maas_endpoint_edit = QLineEdit()
        self.maas_endpoint_edit.setPlaceholderText("https://api.deepseek.com/v1 或 华为云/智谱 的 /v1")
        mform.addRow("Endpoint:", self.maas_endpoint_edit)
        self.maas_key_edit = QLineEdit()
        self.maas_key_edit.setEchoMode(QLineEdit.Password)
        self.maas_key_edit.setPlaceholderText("API Key")
        mform.addRow("API Key:", self.maas_key_edit)
        self.maas_model_edit = QLineEdit()
        self.maas_model_edit.setPlaceholderText("模型名，如 deepseek-chat / glm-4-flash / pangu")
        mform.addRow("模型名:", self.maas_model_edit)
        save_row = QHBoxLayout()
        self.maas_save_btn = QPushButton("保存配置到本地")
        self.maas_save_btn.clicked.connect(self._save_maas)
        save_row.addWidget(self.maas_save_btn)
        mform.addRow("", self._wrap_row(save_row))
        layout.addWidget(box_maas)

        box3 = QGroupBox("4. 运行")
        v3 = QVBoxLayout(box3)
        btn_row = QHBoxLayout()
        self.start_btn = QPushButton("开始实时翻译")
        self.start_btn.clicked.connect(self.start)
        self.stop_btn = QPushButton("停止")
        self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.setEnabled(False)
        btn_row.addWidget(self.start_btn)
        btn_row.addWidget(self.stop_btn)
        v3.addLayout(btn_row)
        self.refresh_overlay_btn = QPushButton("刷新覆盖（滚动/换内容后点它更新）")
        self.refresh_overlay_btn.setEnabled(False)
        self.refresh_overlay_btn.clicked.connect(self._request_refresh)
        v3.addWidget(self.refresh_overlay_btn)
        self.status = QLabel("状态：未运行")
        self.status.setWordWrap(True)
        v3.addWidget(self.status)
        layout.addWidget(box3)

        tip = QLabel(
            "提示：长文本/聊天用「译文对照面板」（不覆盖、不跳动）；短文本界面用「原位覆盖」。"
            "MaaS 配置仅保存在本机 maas_config.json（已加入 .gitignore）。"
        )
        tip.setWordWrap(True)
        layout.addWidget(tip)

    @staticmethod
    def _wrap_row(inner: QHBoxLayout) -> QWidget:
        holder = QWidget()
        holder.setLayout(inner)
        return holder

    def _load_maas(self) -> None:
        try:
            with open(_MAAS_FILE, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            self.maas_endpoint_edit.setText(data.get("endpoint", ""))
            self.maas_key_edit.setText(data.get("api_key", ""))
            self.maas_model_edit.setText(data.get("model", ""))
            if self.maas_endpoint_edit.text().strip() and self.maas_key_edit.text().strip():
                self.trans_combo.setCurrentIndex(2)  # auto-select maas engine
        except Exception:
            pass

    def _save_maas(self) -> None:
        try:
            data = {
                "endpoint": self.maas_endpoint_edit.text().strip(),
                "api_key": self.maas_key_edit.text().strip(),
                "model": self.maas_model_edit.text().strip(),
            }
            with open(_MAAS_FILE, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            self.status.setText("状态：MaaS 配置已保存到 maas_config.json")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "提示", f"保存失败：{exc}")

    def refresh_windows(self) -> None:
        self.win_list.clear()
        self._hwnd_by_row.clear()
        for w in list_windows():
            item = QListWidgetItem(f"0x{w.hwnd:X}    {w.title}")
            self.win_list.addItem(item)
            self._hwnd_by_row[id(item)] = w.hwnd

    def _selected_hwnd(self) -> Optional[int]:
        item = self.win_list.currentItem()
        if item is None:
            return None
        return self._hwnd_by_row.get(id(item))

    def _mode(self) -> str:
        return "overlay" if self.mode_combo.currentIndex() == 0 else "panel"

    def _current_config(self) -> Config:
        backends = ["mymemory", "echo", "maas"]
        backend = backends[self.trans_combo.currentIndex()]
        return Config(
            interval_ms=self.interval_spin.value(),
            translator_backend=backend,
            min_conf=self.conf_spin.value(),
            verbose=True,
            maas_endpoint=self.maas_endpoint_edit.text().strip() or None,
            maas_token=self.maas_key_edit.text().strip() or None,
            maas_model=self.maas_model_edit.text().strip() or None,
            auto_recompute=(self.mode_combo.currentIndex() == 1),
        )

    def start(self) -> None:
        hwnd = self._selected_hwnd()
        if hwnd is None:
            QMessageBox.warning(self, "提示", "请先在列表里选择一个目标窗口。")
            return
        if get_window_rect(hwnd) is None:
            QMessageBox.warning(self, "提示", "该窗口当前不可用（可能已最小化），请刷新后重选。")
            return

        config = self._current_config()
        if config.translator_backend == "maas":
            if not config.maas_endpoint or not config.maas_token:
                QMessageBox.warning(self, "提示", "已选择 MaaS 引擎，请填写 Endpoint 与 API Key。")
                return
            self._save_maas()

        if self.overlay is not None:
            self.overlay.close()
            self.overlay = None
        if self.panel is not None:
            self.panel.close()
            self.panel = None
        if self._mode() == "overlay":
            self.overlay = Overlay(config)
            self.overlay.show()
        else:
            self.panel = TranslationPanel()
            self.panel.show()

        self.worker = PipelineWorker(hwnd, config)
        self.worker.frame_ready.connect(self.on_frame)
        self.worker.error.connect(self.on_error)
        self.worker.start()

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.refresh_overlay_btn.setEnabled(self._mode() == "overlay")
        self.status.setText("状态：运行中（首帧需加载 OCR 模型，稍等几秒）…")

    def on_frame(self, result: FrameResult) -> None:
        if not result.ok:
            self.status.setText(f"状态：{result.message}")
            return
        if self._mode() == "overlay" and self.overlay is not None:
            if result.rect:
                self.overlay.update_region(result.rect)
                if not self.overlay.isVisible():
                    self.overlay.show()
            else:
                self.overlay.hide()
            self.overlay.set_blocks(result.blocks)
        elif self.panel is not None:
            self.panel.set_blocks(result.blocks)

        t = result.timings
        short = sum(1 for b in result.blocks if not b.long)
        if not result.changed:
            self.status.setText(f"状态：运行中（画面无变化，保持上一版）| 块数={len(result.blocks)}")
            return
        self.status.setText(
            f"状态：运行中 | 块数={len(result.blocks)}(短{short}) | 耗时={t.get('total', 0) * 1000:.0f}ms"
        )

    def on_error(self, msg: str) -> None:
        self.status.setText(f"错误：{msg}")

    def _request_refresh(self) -> None:
        if self.worker is not None:
            self.worker.request_refresh()
            self.status.setText("状态：已请求刷新覆盖")

    def stop(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(20000)
            self.worker = None
        if self.overlay is not None:
            self.overlay.clear()
            self.overlay.hide()
        if self.panel is not None:
            self.panel.clear()
            self.panel.hide()
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.refresh_overlay_btn.setEnabled(False)
        self.status.setText("状态：已停止")

    def closeEvent(self, event) -> None:
        self.stop()
        super().closeEvent(event)
