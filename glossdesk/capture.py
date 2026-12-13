"""Window discovery and screen capture (Windows, via ctypes + mss).

``ScreenCapturer`` reuses a single mss instance (created once per capturing thread) to
avoid the crash-prone pattern of creating/destroying mss every frame.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np
import mss

user32 = ctypes.windll.user32

EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]


@dataclass
class WindowInfo:
    hwnd: int
    title: str


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def list_windows() -> List[WindowInfo]:
    result: List[WindowInfo] = []

    def _cb(hwnd, lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length == 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            if title:
                result.append(WindowInfo(int(hwnd), title))
        except Exception:
            pass
        return True

    user32.EnumWindows(EnumWindowsProc(_cb), 0)
    return result


def find_window(keyword: str) -> Optional[WindowInfo]:
    kw = keyword.lower()
    for w in list_windows():
        if kw in w.title.lower():
            return w
    return None


def get_window_rect(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    width = rect.right - rect.left
    height = rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return None
    return rect.left, rect.top, width, height


def is_window_valid(hwnd: int) -> bool:
    return (
        bool(user32.IsWindow(hwnd))
        and bool(user32.IsWindowVisible(hwnd))
        and not bool(user32.IsIconic(hwnd))
    )


class ScreenCapturer:
    """Reusable screen capturer bound to the thread that creates it."""

    def __init__(self):
        self._sct = mss.mss()

    def grab(self, rect: Tuple[int, int, int, int]) -> Optional[np.ndarray]:
        left, top, width, height = rect
        if width <= 0 or height <= 0:
            return None
        region = {"left": left, "top": top, "width": width, "height": height}
        try:
            shot = self._sct.grab(region)
            arr = np.asarray(shot)
        except Exception:
            return None
        if arr.size == 0 or arr.ndim < 3:
            return None
        return np.ascontiguousarray(arr[:, :, :3])  # BGRA -> BGR

    def close(self) -> None:
        try:
            self._sct.close()
        except Exception:
            pass


def grab_region(rect: Tuple[int, int, int, int]) -> Optional[np.ndarray]:
    """One-shot capture (used by benchmark/demo scripts)."""
    left, top, width, height = rect
    region = {"left": left, "top": top, "width": width, "height": height}
    try:
        with mss.mss() as sct:
            shot = sct.grab(region)
            arr = np.asarray(shot)
    except Exception:
        return None
    if arr.size == 0 or arr.ndim < 3:
        return None
    return np.ascontiguousarray(arr[:, :, :3])  # BGRA -> BGR
