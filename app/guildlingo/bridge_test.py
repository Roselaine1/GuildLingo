"""Live test of the pixel bridge: prints every chat line the addon sends.

Run on the gaming PC:  python -m guildlingo.bridge_test
"""
from __future__ import annotations

import time

from .capture import CaptureSource
from .decoder import decode_strip, detect_geometry
from .messages import CALIBRATION_TEXT, Calibration, ChatMessage, decode_message
from .reassembler import Reassembler

REDETECT_AFTER_FAILS = 30


def _strip_present(img) -> bool:
    """The first sync cell (magenta) sits at the very top-left whenever the strip is shown."""
    if img.ndim != 3 or img.shape[0] < 2 or img.shape[1] < 1:
        return False
    r, g, b = (int(v) for v in img[1, 0, :3])
    return min(r, b) - g >= 100


class BridgeLoop:
    def __init__(self, source: CaptureSource, clock=time.monotonic,
                 initial_geometry: tuple[float, float] | None = None, on_geometry=None):
        self.source = source
        self.clock = clock
        self.cell_px: float | None = None
        self.gamma = 1.0
        self._last_geo: tuple[float, float] | None = initial_geometry  # saved from last run: instant start
        self._on_geometry = on_geometry
        self.calibrated = False
        self.status = "waiting for WoW"
        self._fails = 0
        self._reasm = Reassembler()

    @property
    def dropped(self) -> int:
        return self._reasm.dropped_chunks

    def step(self) -> list[ChatMessage | Calibration]:
        img = self.source.grab()
        if img is None:
            self.status = "waiting for WoW"
            return []
        if self.cell_px is None:
            if not _strip_present(img):
                self.status = "WoW found, looking for the strip"
                return []  # strip hidden (nothing being sent): don't run the slow search on an empty corner
            geo = None
            if self._last_geo and decode_strip(img, *self._last_geo) is not None:
                geo = self._last_geo  # same screen as before (e.g. after a loading screen): no slow search
            else:
                geo = detect_geometry(img)
            if geo is None:
                self.status = "WoW found, looking for the strip"
                return []
            self.cell_px, self.gamma = geo
            if geo != self._last_geo and self._on_geometry:
                self._on_geometry(geo)
            self._last_geo = geo
            self.status = "live" if self.calibrated else "calibrating"
            self._fails = 0

        chunk = decode_strip(img, self.cell_px, self.gamma)
        if chunk is None:
            if not _strip_present(img):
                return []  # the addon hides the strip when it has nothing to send: idle, not lost
            self._fails += 1
            if self._fails >= REDETECT_AFTER_FAILS:
                self.cell_px = None
                self.status = "calibrating"
            return []
        self._fails = 0

        payload = self._reasm.feed(chunk)
        if payload is None:
            return []
        msg = decode_message(payload)
        if msg is None:
            return []
        if isinstance(msg, Calibration) and msg.text == CALIBRATION_TEXT:
            self.calibrated = True
            self.status = "live"
        return [msg]


def main() -> None:
    from .capture import WowWindowCapture

    loop = BridgeLoop(WowWindowCapture())
    last_status, last_dropped = None, 0
    print("GuildLingo bridge test. Log in to WoW; Ctrl+C to stop.")
    while True:
        started = time.monotonic()
        for msg in loop.step():
            stamp = time.strftime("%H:%M:%S") + f".{int(time.time() * 1000) % 1000:03d}"
            if isinstance(msg, ChatMessage):
                print(f"{stamp} [{msg.channel}] {msg.sender}: {msg.text}", flush=True)
            else:
                print(f"{stamp} calibration received ({'ok' if msg.text == CALIBRATION_TEXT else 'MISMATCH'})", flush=True)
        if loop.status != last_status:
            print(f"-- {loop.status}" + (f" (cell {loop.cell_px:.2f}px, gamma {loop.gamma:.2f})" if loop.cell_px else ""), flush=True)
            last_status = loop.status
        if loop.dropped != last_dropped:
            print(f"-- dropped={loop.dropped}", flush=True)
            last_dropped = loop.dropped
        time.sleep(max(0.0, 1 / 30 - (time.monotonic() - started)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
