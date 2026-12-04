"""Decides what to translate and how: filtering, phrase memory, context, logging."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime

from .glossary import Glossary
from .langguess import LAUGH_ONLY, guess
from .messages import ChatMessage
from .storage import ChatLog, PhraseMemory, normalize
from .textclean import protect, restore, visible_text

CONTEXT_LINES = 8


@dataclass
class Result:
    msg: ChatMessage
    lang: str
    english: str
    tone: str | None
    source: str  # "model", "memory" or "laugh"


class Translator:
    def __init__(self, client, glossary: Glossary, memory: PhraseMemory, log: ChatLog, own_name: str | None = None,
                 translate_own: bool = False):
        self.client = client
        self.glossary = glossary
        self.memory = memory
        self.log = log
        self.own_name = own_name.lower() if own_name else None
        self.translate_own = translate_own  # test mode: translate the player's own lines (not the WHISPER_INFORM echo)
        self._context: dict[str, deque] = defaultdict(lambda: deque(maxlen=CONTEXT_LINES))
        self._last_lang: dict[str, str] = {}

    def set_own_name(self, name: str) -> None:
        self.own_name = name.strip().lower() or None

    def is_own(self, msg: ChatMessage) -> bool:
        """The player's own line (whatever the test-mode setting says)."""
        return msg.channel == "WHISPER_INFORM" or (self.own_name is not None
                                                   and msg.sender.strip().lower() == self.own_name)

    def _is_own(self, msg: ChatMessage) -> bool:
        if msg.channel == "WHISPER_INFORM":
            return True
        if self.translate_own:
            return False
        return self.own_name is not None and msg.sender.strip().lower() == self.own_name

    def handle(self, msg: ChatMessage) -> Result | None:
        context = self._context[msg.channel]
        try:
            if self._is_own(msg):
                return None
            if "|Hcensoredmessage:" in msg.text:
                return None  # WoW's Mature Language Filter hid the real text; addons only get this placeholder
            clean, pieces = protect(msg.text)
            visible = visible_text(msg.text)
            if visible and LAUGH_ONLY.fullmatch(visible):
                return Result(msg, "", "(laughing)", None, "laugh")
            lang = guess(msg.text)
            if lang is None or lang == "en":
                return None
            self._last_lang[msg.channel] = lang  # replies on this channel go out in this language
            if msg.channel == "WHISPER":
                self._last_lang["WHISPER:" + msg.sender.strip().lower()] = lang
            remembered = self.memory.get(lang, clean)
            if remembered is not None:
                return Result(msg, lang, restore(remembered, pieces), None, "memory")
            hints = self.glossary.hints(visible, lang)
            annotated = self.glossary.substitute(clean, lang)
            echoes = {normalize(clean), normalize(annotated)}
            t = self.client.translate_incoming(clean, lang, hints, list(context), self.glossary.keep_names,
                                               explained=annotated)
            if t is not None and (normalize(t.english) in echoes or self.glossary.leftover(t.english, clean, lang)):
                # small models sometimes repeat the line or leave slang as is; ask once more, explicitly
                t = self.client.translate_incoming(clean, lang, hints, list(context), self.glossary.keep_names,
                                                   strict=True, explained=annotated)
                if t is not None and normalize(t.english) in echoes:
                    return None
            if t is None or t.lang == "en":
                return None
            plain = self.glossary.strip_glosses(t.english, lang)
            english = restore(plain, pieces)
            self.memory.put(lang, clean, plain)  # keyed by the guess, the same key get() uses
            self.log.write({"time": datetime.now().isoformat(timespec="seconds"), "channel": msg.channel,
                            "sender": msg.sender, "lang": t.lang, "original": msg.text, "english": english,
                            "tone": t.tone})
            return Result(msg, t.lang, english, t.tone, "model")
        finally:
            context.append(f"{msg.sender}: {visible_text(msg.text)}")

    def last_lang(self, target: str) -> str | None:
        """Language last seen from the other side of a reply target (GUILD, PARTY, WHISPER:<name>...)."""
        if target.startswith("WHISPER:"):
            return self._last_lang.get("WHISPER:" + target[8:].strip().lower()) or self._last_lang.get("WHISPER")
        return self._last_lang.get(target)

    def context_for(self, target: str) -> list[str]:
        return list(self._context["WHISPER" if target.startswith("WHISPER:") else target])

    def close(self) -> None:
        self.memory.save()
