"""/tr replies: English in, translation on the clipboard (never typed into WoW for the player)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .messages import ChatMessage, ReplyRequest
from .storage import normalize
from .textclean import protect, restore

WOW_LIMIT = 255  # bytes per chat message


def split_for_wow(text: str, limit: int = WOW_LIMIT) -> list[str]:
    """Split at spaces into parts of at most `limit` UTF-8 bytes. Item links count as one unbreakable word."""
    clean, pieces = protect(text)
    parts, current = [], []

    def size(words):
        return len(restore(" ".join(words), pieces).encode("utf-8"))

    for word in clean.split(" "):
        if current and size(current + [word]) > limit:
            parts.append(current)
            current = [word]
        else:
            current.append(word)
    if current:
        parts.append(current)
    out = []
    for words in parts:
        chunk = restore(" ".join(words), pieces)
        while len(chunk.encode("utf-8")) > limit:  # a single giant word: cut by characters
            cut = chunk.encode("utf-8")[:limit].decode("utf-8", "ignore")
            out.append(cut)
            chunk = chunk[len(cut):]
        if chunk:
            out.append(chunk)
    return out


@dataclass
class ReplyResult:
    target: str
    lang: str
    parts: list[str] = field(default_factory=list)
    back: str | None = None
    part_index: int = 0
    error: str | None = None


def target_label(target: str) -> str:
    if target.startswith("WHISPER:"):
        return "Whisper " + target[8:]
    return target.title()


class WinClipboard:
    """Windows clipboard through pywin32 (already required by GuildLingo)."""

    def _write(self, text: str | None) -> None:
        import time

        import win32clipboard
        import win32con

        for _ in range(5):  # another program may hold the clipboard for a moment
            try:
                win32clipboard.OpenClipboard()
            except Exception:
                time.sleep(0.05)
                continue
            try:
                win32clipboard.EmptyClipboard()
                if text:
                    win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
                return
            except Exception:
                return
            finally:
                win32clipboard.CloseClipboard()

    def clear(self) -> None:
        self._write(None)

    def set(self, text: str) -> None:
        self._write(text)


class Replier:
    def __init__(self, client, translator, clipboard, reply_as: str | None = "woman", default_lang: str = "es"):
        self.client, self.translator, self.clipboard = client, translator, clipboard
        self.reply_as, self.default_lang = reply_as, default_lang
        self.active: ReplyResult | None = None

    def handle_request(self, req: ReplyRequest) -> ReplyResult:
        self.clipboard.clear()  # so pasting too early pastes nothing old
        self.active = None
        lang = self.translator.last_lang(req.target) or self.default_lang
        context = self.translator.context_for(req.target)
        clean, pieces = protect(req.english)
        out = self.client.translate_outgoing(clean, lang, context, reply_as=self.reply_as)
        if out is not None and normalize(out) == normalize(clean):
            out = self.client.translate_outgoing(clean, lang, context, reply_as=self.reply_as, strict=True)
            if out is not None and normalize(out) == normalize(clean):
                return ReplyResult(req.target, lang, error="the model didn't translate it; try /tr again or reword it")
        if out is None:
            return ReplyResult(req.target, lang, error="no translation: is Ollama running?")
        translated = restore(out, pieces)
        back = self.client.translate_incoming(out, lang, [], [], set())
        result = ReplyResult(req.target, lang, split_for_wow(translated), back.english if back else None)
        self.clipboard.set(result.parts[0])
        self.active = result
        return result

    def on_own_line(self, msg: ChatMessage) -> ReplyResult | None:
        """The player sent a line; if it was the current part, put the next part on the clipboard."""
        r = self.active
        if r is None or r.part_index + 1 >= len(r.parts):
            return None
        channel = "WHISPER_INFORM" if r.target.startswith("WHISPER:") else r.target
        if msg.channel != channel or normalize(msg.text) != normalize(r.parts[r.part_index]):
            return None
        r.part_index += 1
        self.clipboard.set(r.parts[r.part_index])
        return r
