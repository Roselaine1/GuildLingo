"""What the overlay shows, when and where. Pure logic; overlay_view.py draws it."""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field

from .messages import ChatFrame
from .textclean import visible_text

# WoW's default chat colors and a one-letter tag per channel
CHANNELS = {
    "GUILD": ("G", "#40FF40"),
    "OFFICER": ("O", "#40C040"),
    "PARTY": ("P", "#AAAAFF"),
    "RAID": ("R", "#FF7F00"),
    "RAID_WARNING": ("R", "#FF4800"),
    "INSTANCE": ("I", "#FF7F00"),
    "WHISPER": ("W", "#FF80FF"),
    "WHISPER_INFORM": ("W", "#FF80FF"),
    "SAY": ("S", "#FFFFFF"),
    "YELL": ("Y", "#FF4040"),
    "EMOTE": ("E", "#FF8040"),
}
CHANNEL_DEFAULT = ("C", "#FFC0C0")

GAP_ABOVE_CHAT = 4  # pixels between the overlay's bottom edge and the chat frame's top edge


def channel_style(channel: str) -> tuple[str, str]:
    return CHANNELS.get(channel, CHANNEL_DEFAULT)


@dataclass
class Line:
    id: int
    born: float
    letter: str
    color: str
    sender: str
    english: str
    original: str
    notes: list[str] = field(default_factory=list)
    expanded: bool = False


class OverlayModel:
    def __init__(self, seconds: float = 30, popup_seconds: float = 8, max_lines: int = 6, clock=time.monotonic):
        self.seconds, self.popup_seconds, self.max_lines, self.clock = seconds, popup_seconds, max_lines, clock
        self.frame: ChatFrame | None = None
        self._lines: list[Line] = []
        self._ids = itertools.count(1)
        self._reply = None
        self._reply_at = 0.0
        self.reply_seconds = 30

    def add(self, result, notes: list[str] | None = None) -> None:
        letter, color = channel_style(result.msg.channel)
        self._lines.append(Line(next(self._ids), self.clock(), letter, color, result.msg.sender,
                                visible_text(result.english), visible_text(result.msg.text), list(notes or [])))
        self._lines = self._lines[-50:]

    def set_frame(self, frame: ChatFrame) -> None:
        self.frame = frame

    def toggle(self, line_id: int) -> None:
        for line in self._lines:
            if line.id == line_id:
                line.expanded = not line.expanded

    def set_reply(self, result) -> None:
        self._reply, self._reply_at = result, self.clock()

    def reply_panel(self) -> list[str] | None:
        """Lines for the reply box under the translations, or None."""
        r = self._reply
        if r is None or self.clock() - self._reply_at >= self.reply_seconds:
            return None
        from .replies import target_label
        if r.error:
            return [f"→ {target_label(r.target)}: {r.error}"]
        out = [f"→ {target_label(r.target)}: {visible_text(r.parts[r.part_index])}"]
        if r.back:
            out.append(f"Says back: {visible_text(r.back)}")
        part = f" (part {r.part_index + 1}/{len(r.parts)})" if len(r.parts) > 1 else ""
        out.append(f"Ctrl+V ready{part}")
        return out

    def visible_lines(self) -> list[Line]:
        now = self.clock()
        chat_hidden = self.frame is not None and not self.frame.shown
        limit = self.popup_seconds if chat_hidden else self.seconds
        alive = [l for l in self._lines if now - l.born < limit]
        return alive[-self.max_lines:]

    def geometry(self) -> tuple[int, int, int] | None:
        """(x, y of the overlay's bottom edge, width) relative to the WoW client area, or None if unknown."""
        if self.frame is None:
            return None
        return self.frame.left, self.frame.top - GAP_ABOVE_CHAT, self.frame.width
