"""Talks to the local Ollama server. Standard library only.

Prompt style chosen with Prompt Lab on the test PC (2026-12-01): plain-text answers (forcing JSON made
qwen3 much worse at slang and 4-20x slower), with the original line plus a copy where slang is
already replaced by its meaning ("style D"). No tone tags: the model tagged them almost at random.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from dataclasses import dataclass

SYSTEM = ("You translate casual World of Warcraft chat into natural, casual English, the way a gamer would say it. "
          "Keep placeholders like ⟦1⟧ exactly as written. Never translate player names.{names} "
          "Keep gamer shorthand (lf, wts, inv, dps, tank, heals). Reply with only the English translation.")


@dataclass
class Translation:
    lang: str
    english: str
    tone: str | None = None


LANGUAGES = {
    "es": "casual Mexican Spanish", "pt": "casual Brazilian Portuguese", "de": "casual German",
    "fr": "casual French", "it": "casual Italian", "pl": "casual Polish", "tr": "casual Turkish",
    "ru": "casual Russian", "ko": "casual Korean", "zh": "casual Chinese",
}

OUT_SYSTEM = ("You translate a World of Warcraft player's English chat message into {language}, the way young "
              "gamers really type in chat: short, relaxed, everyday words, gamer terms where natural (tank, healer, "
              "dps, pull, dungeon/raid words people use). Not formal, not textbook.{gender} Keep placeholders like "
              "⟦1⟧ exactly. Keep player names as they are. Reply with only the translated message.")

_TAG = re.compile(r"\s*\[(?:joking|teasing|sarcastic|angry|affectionate)[^\]]*\]\s*$", re.IGNORECASE)
_PREFIX = re.compile(r"^\s*(?:english|spanish|portuguese|german|french)?\s*(?:translation)?\s*:\s*", re.IGNORECASE)


def clean_reply(text: str) -> str:
    """Strip what small models sometimes add around the answer."""
    text = text.replace("/no_think", "").replace("/think", "").strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    if len(lines) > 1 and re.fullmatch(r"(?:english|spanish)?\s*(?:translation)?\s*:?", lines[0], re.IGNORECASE):
        lines = lines[1:]
    text = _PREFIX.sub("", lines[0] if len(lines) == 1 else " ".join(lines))
    text = _TAG.sub("", text).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"“'":
        text = text[1:-1].strip()
    text = text.rstrip("”").lstrip("“").strip()
    return text


def _urllib_post(url: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class OllamaClient:
    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str = "qwen3:8b",
                 timeout: float = 20.0, post=None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._post = post or _urllib_post
        self.down_since: float | None = None

    def _call(self, path: str, payload: dict) -> dict | None:
        try:
            out = self._post(self.base_url + path, payload, self.timeout)
        except Exception:
            if self.down_since is None:
                self.down_since = time.monotonic()
            return None
        self.down_since = None
        return out

    def translate_incoming(self, text: str, lang_hint: str, hints: list[str], context: list[str],
                           keep_names: set[str], strict: bool = False, explained: str | None = None) -> Translation | None:
        names = f" Names in this chat: {', '.join(sorted(keep_names))}." if keep_names else ""
        user = ""
        if context:
            user += "Earlier lines in this channel (context only, do not translate):\n" + "\n".join(context) + "\n\n"
        if hints:
            user += "Slang: " + "; ".join(hints) + "\n"
        if strict:
            user += ("Your previous answer repeated the original. The answer must be in English: write the meaning "
                     "in plain casual English.\n")
        if explained and explained != text:
            user += f"Original: {text}\nSame line with slang explained: {explained}\nTranslate the original."
        else:
            user += f"Translate: {text}"
        payload = {
            "model": self.model,
            "think": False,
            "stream": False,
            "keep_alive": "30m",
            "options": {"num_ctx": 4096, "temperature": 0.2},
            "messages": [
                {"role": "system", "content": SYSTEM.format(names=names)},
                {"role": "user", "content": user},
            ],
        }
        out = self._call("/api/chat", payload)
        try:
            english = clean_reply(out["message"]["content"]) if out else ""
        except (KeyError, TypeError):
            return None
        return Translation(lang_hint, english) if english else None

    def translate_outgoing(self, english: str, lang: str, context: list[str], reply_as: str | None = "woman",
                           strict: bool = False) -> str | None:
        language = LANGUAGES.get(lang, f"casual {lang}")
        gender = (" The player is a woman: use feminine forms when talking about herself "
                  "(lista, cansada, contenta).") if reply_as == "woman" else ""
        user = ""
        if context:
            user += "Recent lines in this channel (for tone, do not translate):\n" + "\n".join(context) + "\n\n"
        if strict:
            user += f"Your previous answer was still in English. Write it in {language}.\n"
        user += f"Translate: {english}"
        payload = {
            "model": self.model, "think": False, "stream": False, "keep_alive": "30m",
            "options": {"num_ctx": 4096, "temperature": 0.3},
            "messages": [{"role": "system", "content": OUT_SYSTEM.format(language=language, gender=gender)},
                         {"role": "user", "content": user}],
        }
        out = self._call("/api/chat", payload)
        try:
            text = clean_reply(out["message"]["content"]) if out else ""
        except (KeyError, TypeError):
            return None
        return text or None

    def warm(self) -> None:
        self._call("/api/generate", {"model": self.model, "prompt": "", "keep_alive": "30m"})

    def unload(self) -> None:
        self._call("/api/generate", {"model": self.model, "prompt": "", "keep_alive": 0})
