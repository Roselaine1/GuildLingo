"""Grabs the top-left corner of the WoW window, where the addon draws the strip."""
from __future__ import annotations

from typing import Protocol

import numpy as np


def looks_black(img: np.ndarray) -> bool:
    """True if a capture is (nearly) all black, which is what window capture returns for many DirectX games."""
    return img is None or img.size == 0 or int(img.max()) <= 8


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


class WowPrintWindowCapture(WowWindowCapture):
    """Reads WoW's own picture with PrintWindow(PW_RENDERFULLCONTENT) instead of the screen, so a window
    covering the strip doesn't block it. Not every DirectX game supports this: check with Diagnose.bat
    (a black image means it doesn't work here)."""

    PW_RENDERFULLCONTENT = 2

    def grab(self) -> np.ndarray | None:
        import ctypes

        import win32gui
        import win32ui

        hwnd = self._find_window()
        if not hwnd or win32gui.IsIconic(hwnd):
            return None
        _l, _t, cw, ch = win32gui.GetClientRect(hwnd)
        if cw <= 0 or ch <= 0:
            return None
        hwnd_dc = win32gui.GetWindowDC(hwnd)
        src = win32ui.CreateDCFromHandle(hwnd_dc)
        mem = src.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        try:
            bmp.CreateCompatibleBitmap(src, cw, ch)
            mem.SelectObject(bmp)
            # flag 1 (client area only) | 2 (render full content, needed for DirectX windows)
            ok = ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 1 | self.PW_RENDERFULLCONTENT)
            if not ok:
                return None
            raw = bmp.GetBitmapBits(True)
            img = np.frombuffer(raw, dtype=np.uint8).reshape(ch, cw, 4)
            return img[: self.height, : self.width, [2, 1, 0]].copy()
        finally:
            win32gui.DeleteObject(bmp.GetHandle())
            mem.DeleteDC()
            src.DeleteDC()
            win32gui.ReleaseDC(hwnd, hwnd_dc)
