"""Local files: settings, phrase memory and the translation log. Nothing leaves the PC."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path


def data_dir() -> Path:
    base = Path(os.environ["APPDATA"]) / "GuildLingo" if os.environ.get("APPDATA") else Path.home() / ".guildlingo"
    base.mkdir(parents=True, exist_ok=True)
    return base


def load_settings() -> dict:
    p = data_dir() / "settings.json"
    defaults = {"model": "qwen3:8b", "ollama_url": "http://127.0.0.1:11434", "translate_my_own_lines": False,
                "overlay": True, "overlay_seconds": 30, "popup_seconds": 8, "overlay_lines": 6,
                "capture": "screen", "hide_strip": False, "reply_as": "woman"}
    if p.exists():
        try:
            defaults.update(json.loads(p.read_text(encoding="utf-8")))
        except ValueError:
            pass
    else:
        p.write_text(json.dumps(defaults, indent=2), encoding="utf-8")
    return defaults


_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(text: str) -> str:
    return " ".join(_PUNCT.sub(" ", text.lower()).split())


def _key(lang: str, text: str) -> str:
    return lang + "|" + normalize(text)


class PhraseMemory:
    """Remembers translations of short, context-free lines ("buenas noches a todos")."""

    MAX_WORDS = 6
    SAVE_EVERY = 30.0

    def __init__(self, path: Path):
        self.path = Path(path)
        self._data: dict[str, str] = {}
        self._dirty = False
        self._last_save = time.monotonic()
        if self.path.exists():
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except ValueError:
                self._data = {}
        # drop "translations" that just repeat the original (bad model answers saved by 0.2.0/0.2.1)
        self._data = {k: v for k, v in self._data.items() if normalize(v) != k.split("|", 1)[-1]}

    def _eligible(self, text: str) -> bool:
        return "⟦" not in text and len(text.split()) <= self.MAX_WORDS

    def get(self, lang: str, text: str) -> str | None:
        return self._data.get(_key(lang, text)) if self._eligible(text) else None

    def put(self, lang: str, text: str, english: str) -> None:
        if not self._eligible(text):
            return
        self._data[_key(lang, text)] = english
        self._dirty = True
        if time.monotonic() - self._last_save >= self.SAVE_EVERY:
            self.save()

    def save(self) -> None:
        if not self._dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)
        self._dirty = False
        self._last_save = time.monotonic()


class ChatLog:
    """Daily JSON-lines log of translations (for checking quality and training later). Local only."""

    def __init__(self, directory: Path):
        self.dir = Path(directory)

    def write(self, record: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / f"{datetime.now():%Y-%m-%d}.jsonl"
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
