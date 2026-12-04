"""Grabs the top-left corner of the WoW window, where the addon draws the strip."""
from __future__ import annotations

from typing import Protocol

import numpy as np


class CaptureSource(Protocol):
    def client_rect(self) -> tuple[int, int, int, int] | None:
        """WoW's client area on screen (x, y, width, height), or None when WoW isn't running or is minimized."""
        w = self._win32gui
        hwnd = self._find_window()
        if not hwnd or w.IsIconic(hwnd):
            return None
        left, top = w.ClientToScreen(hwnd, (0, 0))
        _l, _t, r, b = w.GetClientRect(hwnd)
        return left, top, r, b

    def is_foreground(self) -> bool:
        hwnd = self._find_window()
        return bool(hwnd) and self._win32gui.GetForegroundWindow() == hwnd

    def grab(self) -> np.ndarray | None: ...


class WowWindowCapture:
    """Windows only. Returns an RGB image of the client area's top-left corner,
    or None when WoW isn't running or is minimized."""

    WINDOW_CLASS = "GxWindowClass"
    WINDOW_TITLE = "World of Warcraft"

    def __init__(self, width: int = 2400, height: int = 16):
        import ctypes

        import mss
        import win32gui

        try:  # real pixel coordinates on high-DPI displays
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
        self._win32gui = win32gui
        self._sct = mss.mss()
        self.width, self.height = width, height

    def _find_window(self) -> int:
        w = self._win32gui
        hwnd = w.FindWindow(self.WINDOW_CLASS, None)
        if hwnd:
            return hwnd
        return w.FindWindow(None, self.WINDOW_TITLE) or 0

    def grab(self) -> np.ndarray | None:
        w = self._win32gui
        hwnd = self._find_window()
        if not hwnd or w.IsIconic(hwnd):
            return None
        left, top = w.ClientToScreen(hwnd, (0, 0))
        shot = self._sct.grab({"left": left, "top": top, "width": self.width, "height": self.height})
        bgra = np.asarray(shot)
        return bgra[:, :, [2, 1, 0]].copy()
