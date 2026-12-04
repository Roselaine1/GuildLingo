"""GuildLingo live: chat from WoW, translated by the local model, printed in this window.

Run on the gaming PC via "Start GuildLingo.bat" (python -m guildlingo.live).
"""
from __future__ import annotations

import json
import queue
import threading
import time

from .messages import CALIBRATION_TEXT, Calibration, ChatFrame, ChatMessage, Identity, ReplyRequest

UNLOAD_AFTER = 60.0
INDENT = " " * 13  # width of "HH:MM:SS.mmm "


def _stamp() -> str:
    return time.strftime("%H:%M:%S") + f".{int(time.time() * 1000) % 1000:03d}"


def format_result(r) -> str:
    extra = f"{r.lang}, {r.tone}" if r.tone else r.lang  # tone stays None since 0.2.5 (tags were unreliable)
    return f"{INDENT}→ {r.english}" + (f" ({extra})" if extra else "")


class LiveApp:
    def __init__(self, loop, translator, client, out=print, clock=time.monotonic, threaded: bool = True,
                 on_result=None, on_frame=None, replier=None, on_reply=None):
        self.loop, self.translator, self.client = loop, translator, client
        self.on_result, self.on_frame = on_result, on_frame
        self.replier, self.on_reply = replier, on_reply
        self.out, self.clock = out, clock
        self.threaded = threaded
        self._last_status = None
        self._last_dropped = 0
        self._wow_seen = False
        self._waiting_since: float | None = None
        self._unloaded = True
        self._warned_offline = False
        self._jobs: queue.Queue = queue.Queue()
        self._results: queue.Queue = queue.Queue()
        if threaded:
            threading.Thread(target=self._worker, daemon=True).start()

    # -- translation work (a slow model never stalls the 30 Hz bridge loop)
    def _work(self, kind: str, item):
        if kind == "chat":
            return self.translator.handle(item)
        if kind == "reply":
            return self.replier.handle_request(item)
        if kind == "own":
            return self.replier.on_own_line(item)
        return None

    def _worker(self) -> None:
        while True:
            kind, item = self._jobs.get()
            self._results.put((kind, self._work(kind, item)))

    def _submit(self, msg, kind: str = "chat") -> None:
        if self.threaded:
            self._jobs.put((kind, msg))
        else:
            self._deliver(kind, self._work(kind, msg))

    def _deliver(self, kind: str, r) -> None:
        if r is None:
            return
        if kind == "chat":
            self._show(r)
        else:
            self._show_reply(r)

    def _show_reply(self, r) -> None:
        from .replies import target_label
        if r.error:
            self.out(f"-- reply to {target_label(r.target)}: {r.error}")
        else:
            part = f", part {r.part_index + 1}/{len(r.parts)}" if len(r.parts) > 1 else ""
            self.out(f"{INDENT}⇢ {target_label(r.target)} ({r.lang}): {r.parts[r.part_index]}   [Ctrl+V ready{part}]")
            if r.back and r.part_index == 0:
                self.out(f"{INDENT}  says back: {r.back}")
        if self.on_reply:
            self.on_reply(r)

    def _drain_results(self) -> None:
        while True:
            try:
                item = self._results.get_nowait()
            except queue.Empty:
                return
            kind, r = item
            self._deliver(kind, r)

    def _show(self, r) -> None:
        self.out(format_result(r))
        if self.on_result:
            self.on_result(r)

    def _background(self, fn) -> None:
        """Loading a model takes seconds; never make the bridge loop wait for it."""
        if self.threaded:
            threading.Thread(target=fn, daemon=True).start()
        else:
            fn()

    # -- model lifetime follows WoW
    def _manage_model(self) -> None:
        now = self.clock()
        if self.loop.status != "waiting for WoW":
            self._waiting_since = None
            if self._unloaded:
                self._background(self.client.warm)
                self._unloaded = False
        else:
            if self._waiting_since is None:
                self._waiting_since = now
            elif not self._unloaded and now - self._waiting_since >= UNLOAD_AFTER:
                self._background(self.client.unload)
                self._unloaded = True

    def _report_offline(self) -> None:
        down = getattr(self.client, "down_since", None) is not None
        if down and not self._warned_offline:
            self.out("-- translator offline (is Ollama running?)")
            self._warned_offline = True
        elif not down:
            self._warned_offline = False

    def step(self) -> None:
        for msg in self.loop.step():
            if isinstance(msg, Identity):
                self.translator.set_own_name(msg.name)
            elif isinstance(msg, ChatFrame):
                if self.on_frame:
                    self.on_frame(msg)
            elif isinstance(msg, Calibration):
                self.out(f"{_stamp()} calibration received ({'ok' if msg.text == CALIBRATION_TEXT else 'MISMATCH'})")
            elif isinstance(msg, ReplyRequest):
                if self.replier is not None:
                    self.out(f"{_stamp()} /tr → {msg.target}: {msg.english}")
                    self._submit(msg, "reply")
            elif isinstance(msg, ChatMessage):
                self.out(f"{_stamp()} [{msg.channel}] {msg.sender}: {msg.text}")
                if self.replier is not None and hasattr(self.translator, "is_own") and self.translator.is_own(msg):
                    self._submit(msg, "own")
                self._submit(msg)
        self._drain_results()
        if self.loop.status != self._last_status:
            geo = f" (cell {self.loop.cell_px:.2f}px, gamma {self.loop.gamma:.2f})" if self.loop.cell_px else ""
            self.out(f"-- {self.loop.status}{geo}")
            self._last_status = self.loop.status
        if self.loop.dropped != self._last_dropped:
            self.out(f"-- dropped={self.loop.dropped}")
            self._last_dropped = self.loop.dropped
        self._manage_model()
        self._report_offline()


def main() -> None:
    from .bridge_test import BridgeLoop
    from .capture import WowWindowCapture
    from .glossary import Glossary
    from .ollama import OllamaClient
    from .storage import ChatLog, PhraseMemory, data_dir, load_settings
    from .translator import Translator

    import os

    settings = load_settings()
    if os.environ.get("GUILDLINGO_TRANSLATE_OWN") == "1":
        settings["translate_my_own_lines"] = True
    d = data_dir()
    user_glossary = d / "glossary.json"
    if not user_glossary.exists():
        user_glossary.write_text('{\n  "keep_names": [],\n  "es": {}\n}\n', encoding="utf-8")
    client = OllamaClient(settings["ollama_url"], settings["model"])
    translator = Translator(client, Glossary.load(user_glossary), PhraseMemory(d / "phrases.json"), ChatLog(d / "log"),
                            translate_own=bool(settings.get("translate_my_own_lines", False)))
    geo_file = d / "geometry.json"
    try:
        saved = tuple(json.loads(geo_file.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        saved = None
    if settings.get("capture") == "window":
        from .capture import WowPrintWindowCapture
        source = WowPrintWindowCapture()
    else:
        source = WowWindowCapture()
    loop = BridgeLoop(source, initial_geometry=saved,
                      on_geometry=lambda g: geo_file.write_text(json.dumps(list(g)), encoding="utf-8"))
    capture = loop.source
    view = None
    if settings.get("overlay", True):
        try:
            from .overlay_model import OverlayModel
            from .overlay_view import OverlayView
            from .textclean import visible_text
            model = OverlayModel(settings.get("overlay_seconds", 30), settings.get("popup_seconds", 8),
                                 settings.get("overlay_lines", 6))
            # the cover only works with window capture: screen capture would just read the black cover
            cover = bool(settings.get("hide_strip")) and settings.get("capture") == "window"
            view = OverlayView(model, capture, cover_strip=cover)
        except Exception as e:  # no tkinter, or not on Windows: keep the console
            print(f"-- overlay unavailable ({e}); translations stay in this window", flush=True)
            view = None
    on_result = on_frame = None
    if view is not None:
        on_result = lambda r: model.add(r, notes=translator.glossary.hints(visible_text(r.msg.text), r.lang))
        on_frame = model.set_frame
    from .replies import Replier, WinClipboard
    replier = Replier(client, translator, WinClipboard(), reply_as=settings.get("reply_as", "woman"))

    def on_reply(r):
        if view is not None:
            model.set_reply(r)
        if not r.error:
            try:
                import winsound
                winsound.MessageBeep(0x40)  # soft "asterisk" sound: reply is on the clipboard
            except Exception:
                pass

    app = LiveApp(loop, translator, client, out=lambda s: print(s, flush=True), on_result=on_result,
                  on_frame=on_frame, replier=replier, on_reply=on_reply)
    print(f"GuildLingo live ({settings['model']}). Your glossary and log: {d}", flush=True)
    if settings.get("translate_my_own_lines"):
        print("TEST MODE: your own lines are translated too (settings.json: translate_my_own_lines)", flush=True)
    print("Log in to WoW; Ctrl+C to stop.", flush=True)
    try:
        if view is not None:
            def tick():
                app.step()
                view.pitch = loop.cell_px or (loop._last_geo[0] if loop._last_geo else None)
            view.run(tick)
        else:
            while True:
                started = time.monotonic()
                app.step()
                time.sleep(max(0.0, 1 / 30 - (time.monotonic() - started)))
    except KeyboardInterrupt:
        pass
    finally:
        translator.close()


if __name__ == "__main__":
    main()
