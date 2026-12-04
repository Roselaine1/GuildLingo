"""Diagnostics for the bridge: which window was found, and what the corner looks like.

Run via "Diagnose.bat". Prints a report and saves capture_window.png / capture_screen.png.
"""
from __future__ import annotations

import ctypes
from pathlib import Path


def main() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    import mss
    import mss.tools
    import numpy as np
    import win32gui

    from .capture import WowWindowCapture
    from .decoder import decode_strip, detect_geometry

    out = Path(__file__).resolve().parent.parent
    print("== Windows that look like WoW ==")
    found = []

    def visit(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title, cls = win32gui.GetWindowText(hwnd), win32gui.GetClassName(hwnd)
        if "warcraft" in title.lower() or cls in ("GxWindowClass", "GxWindowClassD3d", "waApplication Window"):
            found.append((hwnd, cls, title))

    win32gui.EnumWindows(visit, None)
    for hwnd, cls, title in found:
        l, t, r, b = win32gui.GetClientRect(hwnd)
        print(f"  hwnd={hwnd} class={cls!r} title={title!r} client={r - l}x{b - t} "
              f"origin={win32gui.ClientToScreen(hwnd, (0, 0))} minimized={bool(win32gui.IsIconic(hwnd))}")
    if not found:
        print("  NONE FOUND")

    cap = WowWindowCapture()
    hwnd = cap._find_window()
    print(f"\n== App's own lookup: hwnd={hwnd or 'not found'} ==")

    def report(name, img):
        img = np.asarray(img)
        print(f"\n== {name}: {img.shape[1]}x{img.shape[0]} ==")
        print("  row 0, first 8 px:", [tuple(int(v) for v in img[0, x]) for x in range(8)])
        print("  row 2, first 12 px:", [tuple(int(v) for v in img[2, x]) for x in range(12)])
        geo = detect_geometry(img)
        print("  detected (cell px, gamma):", geo, "| decodes:", bool(geo and decode_strip(img, *geo)))

    if hwnd:
        img = cap.grab()
        if img is not None:
            report("Window corner capture", img)
            mss.tools.to_png(img.tobytes(), (img.shape[1], img.shape[0]), output=str(out / "capture_window.png"))
    with mss.mss() as sct:
        shot = sct.grab({"left": 0, "top": 0, "width": 2400, "height": 16})
        img = np.asarray(shot)[:, :, [2, 1, 0]].copy()
        report("Screen corner capture (0,0)", img)
        mss.tools.to_png(img.tobytes(), (img.shape[1], img.shape[0]), output=str(out / "capture_screen.png"))
    # -- can the strip be read through a cover? (needed to hide it completely)
    print("\n== Window capture test (for hiding the strip completely) ==")
    try:
        import time as _t
        from .capture import WowPrintWindowCapture, looks_black
        wc = WowPrintWindowCapture()
        t0 = _t.monotonic()
        img = wc.grab()
        ms = (_t.monotonic() - t0) * 1000
        if img is None:
            print("  window capture: no image (WoW not found or minimized)")
        elif looks_black(img):
            print(f"  window capture: BLACK image ({ms:.0f} ms) -> not supported here; the strip can't be hidden")
        else:
            mss.tools.to_png(img.tobytes(), (img.shape[1], img.shape[0]), output=str(out / "capture_printwindow.png"))
            geo = detect_geometry(img)
            ok = bool(geo and decode_strip(img, *geo))
            print(f"  window capture: works ({ms:.0f} ms per grab); strip readable: {ok}")
            if ok and ms < 25:
                print('  -> You can hide the strip: in settings.json set "capture": "window" and "hide_strip": true')
            elif ok:
                print("  -> Works but is slow; hiding the strip may cost some FPS. Try it and see.")
            else:
                print("  -> The strip wasn't on screen at that moment; type in chat and run this again")
    except Exception as e:
        print(f"  window capture failed: {e}")
    print(f"\nSaved PNGs in {out}")


if __name__ == "__main__":
    main()
