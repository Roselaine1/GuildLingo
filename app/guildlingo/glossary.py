"""Slang glossary: default terms plus the player's own additions (names, guild terms)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PATH = Path(__file__).parent / "data" / "default_glossary.json"


@dataclass
class Glossary:
    terms: dict[str, dict[str, str]] = field(default_factory=dict)
    keep_names: set[str] = field(default_factory=set)
    inline: dict[str, dict[str, str]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None) -> "Glossary":
        data = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))
        g = cls({k: dict(v) for k, v in data.items() if k not in ("keep_names", "inline")},
                set(data.get("keep_names", [])), {k: dict(v) for k, v in data.get("inline", {}).items()})
        if path is not None and Path(path).exists():
            user = json.loads(Path(path).read_text(encoding="utf-8"))
            g.keep_names |= set(user.get("keep_names", []))
            for lang, terms in user.get("inline", {}).items():
                g.inline.setdefault(lang, {}).update(terms)
            for lang, terms in user.items():
                if lang not in ("keep_names", "inline"):
                    g.terms.setdefault(lang, {}).update(terms)
        return g

    def hints(self, text: str, lang: str) -> list[str]:
        words = set(re.findall(r"[^\W\d_]+", text.lower(), re.UNICODE))
        return [f"{term} = {meaning}" for term, meaning in self.terms.get(lang, {}).items() if term.lower() in words]

    _WORD = re.compile(r"[^\W\d_]+", re.UNICODE)

    def substitute(self, text: str, lang: str) -> str:
        """Replace each slang word with its plain English meaning before the model sees the line, so a
        small model has nothing to copy back: 'nmms wey ya llegue alv' -> 'no way! dude ya llegue lol'."""
        inline = {k.lower(): v for k, v in self.inline.get(lang, {}).items()}
        return self._WORD.sub(lambda m: inline.get(m.group(0).lower(), m.group(0)), text)

    def strip_glosses(self, text: str, lang: str) -> str:
        """Remove any '(meaning)' notes the model copied into its answer."""
        for meaning in self.inline.get(lang, {}).values():
            text = text.replace(f" ({meaning})", "")
        return text

    def leftover(self, output: str, original: str, lang: str) -> set[str]:
        """Slang words from the original that the model left untranslated in its English."""
        slang = {k.lower() for k in self.inline.get(lang, {})}
        words_in = {w.lower() for w in self._WORD.findall(original)}
        words_out = {w.lower() for w in self._WORD.findall(output)}
        return slang & words_in & words_out
