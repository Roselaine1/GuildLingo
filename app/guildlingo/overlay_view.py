"""The overlay window (Windows, tkinter). Draws OverlayModel; all decisions live in overlay_model.py.

- Borderless, always on top, see-through: empty areas use a transparent color key, so clicks there
  go straight to WoW. Each translated line sits on a small dark box you can click to show the original.
- Never takes focus from WoW (WS_EX_NOACTIVATE) and has no taskbar button (WS_EX_TOOLWINDOW).
- Hidden whenever WoW isn't the window in front.
"""
from __future__ import annotations

import math

KEY = "#010203"          # transparent color key: pixels of exactly this color are see-through and click-through
BOX = "#101418"          # dark box behind each line
TEXT = "#F2F2F2"
ORIGINAL = "#AEB6C2"
NOTES = "#8FE0D3"
REPLY_BOX = "#17302D"
REPLY_TEXT = "#FFFFFF"
REPLY_SUB = "#B9D9D3"
FALLBACK_WIDTH = 480
FALLBACK_ABOVE_BOTTOM = 300


def place_window(geo, client_origin, content_height: int, client_height: int) -> tuple[int, int, int, int]:
    """Screen rectangle (x, y, w, h) for the overlay. geo is OverlayModel.geometry() or None."""
    ox, oy = client_origin
    if geo is None:
        x, bottom, w = 20, client_height - FALLBACK_ABOVE_BOTTOM, FALLBACK_WIDTH
    else:
        x, bottom, w = geo
    y = max(oy, oy + bottom - content_height)
    return ox + x, y, w, content_height


def strip_cover_rect(client_origin, pitch: float) -> tuple[int, int, int, int]:
    """Screen rectangle covering the addon's pixel strip (top-left of the WoW client area)."""
    return client_origin[0], client_origin[1], math.ceil(256 * pitch), math.ceil(pitch)


def _no_activate(tk_window) -> None:
    """Make a Tk toplevel never steal focus and stay out of the taskbar (Windows only)."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(tk_window.winfo_id()) or tk_window.winfo_id()
        GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST = -20, 0x08000000, 0x00000080, 0x00000008
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
    except Exception:
        pass


class OverlayView:
    def __init__(self, model, wow_window, cover_strip: bool = False):
        import tkinter as tk

        self.tk = tk
        self.model = model
        self.wow = wow_window            # needs .client_rect() -> (x, y, w, h) | None and .is_foreground() -> bool
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.configure(bg=KEY)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        self.body = tk.Frame(self.root, bg=KEY)
        self.body.pack(fill="both", expand=True)
        self._signature = None
        self._shown = False
        self.root.update_idletasks()
        _no_activate(self.root)

        self.cover = None
        self.pitch = None
        if cover_strip:
            self.cover = tk.Toplevel(self.root, bg="#000000")
            self.cover.withdraw()
            self.cover.overrideredirect(True)
            self.cover.attributes("-topmost", True)
            self.cover.update_idletasks()
            _no_activate(self.cover)

    # -- drawing
    def _rebuild(self, lines, width: int, panel=None) -> None:
        tk = self.tk
        for child in self.body.winfo_children():
            child.destroy()
        if panel:
            box = tk.Frame(self.body, bg=REPLY_BOX, padx=6, pady=3)
            for i, text in enumerate(panel):
                tk.Label(box, text=text, fg=REPLY_TEXT if i == 0 else REPLY_SUB, bg=REPLY_BOX,
                         font=("Segoe UI", 10, "bold" if i == 0 else "normal"), anchor="w", justify="left",
                         wraplength=max(100, width - 16)).pack(side="top", anchor="w", fill="x")
            self._panel_box = box
        else:
            self._panel_box = None
        for line in lines:
            row = tk.Frame(self.body, bg=BOX, padx=6, pady=2)
            row.pack(fill="x", pady=1)
            head = tk.Label(row, text=f"[{line.letter}] {line.sender}:", fg=line.color, bg=BOX,
                            font=("Segoe UI", 10, "bold"), anchor="w")
            head.pack(side="top", anchor="w")
            text = tk.Label(row, text=line.english, fg=TEXT, bg=BOX, font=("Segoe UI", 10), anchor="w",
                            justify="left", wraplength=max(100, width - 16))
            text.pack(side="top", anchor="w", fill="x")
            widgets = [row, head, text]
            if line.expanded:
                orig = tk.Label(row, text=line.original, fg=ORIGINAL, bg=BOX, font=("Segoe UI", 9, "italic"),
                                anchor="w", justify="left", wraplength=max(100, width - 16))
                orig.pack(side="top", anchor="w", fill="x")
                widgets.append(orig)
                if line.notes:
                    notes = tk.Label(row, text=" · ".join(line.notes), fg=NOTES, bg=BOX, font=("Segoe UI", 9),
                                     anchor="w", justify="left", wraplength=max(100, width - 16))
                    notes.pack(side="top", anchor="w", fill="x")
                    widgets.append(notes)
            for w in widgets:
                w.bind("<Button-1>", lambda _e, i=line.id: self._click(i))
        if self._panel_box is not None:
            self._panel_box.pack(fill="x", pady=(3, 1))  # reply box sits under the translations

    def _click(self, line_id: int) -> None:
        self.model.toggle(line_id)
        self._signature = None
        self.render()

    def _hide(self) -> None:
        if self._shown:
            self.root.withdraw()
            self._shown = False

    def render(self) -> None:
        rect = self.wow.client_rect()
        if rect is None or not self.wow.is_foreground():
            self._hide()
            if self.cover is not None:
                self.cover.withdraw()
            return
        cx, cy, _cw, ch = rect
        if self.cover is not None and self.pitch:
            x, y, w, h = strip_cover_rect((cx, cy), self.pitch)
            self.cover.geometry(f"{w}x{h}+{x}+{y}")
            self.cover.deiconify()

        lines = self.model.visible_lines()
        panel = self.model.reply_panel()
        if not lines and not panel:
            self._hide()
            return
        geo = self.model.geometry()
        width = geo[2] if geo else 480
        signature = (tuple((l.id, l.expanded) for l in lines), width, tuple(panel or ()))
        if signature != self._signature:
            self._rebuild(lines, width, panel)
            self._signature = signature
        self.root.update_idletasks()
        height = self.body.winfo_reqheight()
        x, y, w, h = place_window(geo, (cx, cy), height, ch)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        if not self._shown:
            self.root.deiconify()
            self._shown = True

    def run(self, tick, every_ms: int = 33) -> None:
        def loop():
            try:
                tick()
                self.render()
            finally:
                self.root.after(every_ms, loop)

        self.root.after(every_ms, loop)
        self.root.mainloop()
