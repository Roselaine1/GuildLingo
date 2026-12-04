"""Keep WoW links, textures and raid icons intact around translation."""
from __future__ import annotations

import re

_TOKEN = re.compile(
    r"\|c(?:[0-9a-fA-F]{8}|nIQ\d+:)\|H.*?\|h\[.*?\]\|h\|r"   # item/spell/profession links
    r"|\|T.*?\|t"                                             # textures
    r"|\{(?:rt[1-8]|star|circle|diamond|triangle|moon|square|cross|x|skull)\}",  # raid icons
    re.IGNORECASE,
)
_LINK_NAME = re.compile(r"\|c(?:[0-9a-fA-F]{8}|nIQ\d+:)\|H.*?\|h(\[.*?\])\|h\|r")
_PLACEHOLDER = re.compile(r"⟦(\d+)⟧")


def protect(text: str) -> tuple[str, list[str]]:
    pieces: list[str] = []

    def repl(m: re.Match) -> str:
        pieces.append(m.group(0))
        return f"⟦{len(pieces)}⟧"

    return _TOKEN.sub(repl, text), pieces


def restore(text: str, pieces: list[str]) -> str:
    used: set[int] = set()

    def repl(m: re.Match) -> str:
        i = int(m.group(1))
        if 1 <= i <= len(pieces):
            used.add(i)
            return pieces[i - 1]
        return ""

    out = _PLACEHOLDER.sub(repl, text)
    missing = [p for i, p in enumerate(pieces, 1) if i not in used]
    return " ".join([out] + missing) if missing else out


def visible_text(text: str) -> str:
    """Roughly what WoW shows: links become [Name]; textures and icons vanish."""
    text = _LINK_NAME.sub(r"\1", text)
    return re.sub(r"\s{2,}", " ", _TOKEN.sub("", text)).strip()
