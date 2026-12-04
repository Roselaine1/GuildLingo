"""Message payloads carried over the pixel bridge: UTF-8 fields joined by \\x1f."""
from __future__ import annotations

from dataclasses import dataclass

from .protocol import PAYLOAD_MAX, Chunk

SEP = "\x1f"
CALIBRATION_TEXT = "GuildLingo calibración ñ 한국어 € 0123456789"


@dataclass(frozen=True)
class ChatMessage:
    channel: str
    sender: str
    text: str


@dataclass(frozen=True)
class Calibration:
    version: str
    text: str


@dataclass(frozen=True)
class ChatFrame:
    """WoW chat frame position in physical pixels from the client area's top-left."""
    left: int
    top: int
    width: int
    height: int
    shown: bool


@dataclass(frozen=True)
class ReplyRequest:
    """/tr from the player: English text to translate for a target (GUILD, PARTY, ..., WHISPER:<name>)."""
    target: str
    english: str


@dataclass(frozen=True)
class Identity:
    name: str


def _clean(s: str) -> str:
    return s.replace(SEP, " ")


def encode_message(m: ChatMessage | Calibration | Identity) -> bytes:
    if isinstance(m, ChatMessage):
        fields = ["C", m.channel, m.sender, m.text]
    elif isinstance(m, Calibration):
        fields = ["K", m.version, m.text]
    elif isinstance(m, Identity):
        fields = ["I", m.name]
    elif isinstance(m, ReplyRequest):
        fields = ["T", m.target, m.english]
    elif isinstance(m, ChatFrame):
        fields = ["F", str(m.left), str(m.top), str(m.width), str(m.height), "1" if m.shown else "0"]
    else:
        raise TypeError(type(m))
    return SEP.join(_clean(f) for f in fields).encode("utf-8")


def decode_message(payload: bytes) -> ChatMessage | Calibration | Identity | None:
    try:
        parts = payload.decode("utf-8").split(SEP)
    except UnicodeDecodeError:
        return None
    if parts[0] == "C" and len(parts) == 4:
        return ChatMessage(parts[1], parts[2], parts[3])
    if parts[0] == "K" and len(parts) == 3:
        return Calibration(parts[1], parts[2])
    if parts[0] == "I" and len(parts) == 2:
        return Identity(parts[1])
    if parts[0] == "T" and len(parts) == 3:
        return ReplyRequest(parts[1], parts[2])
    if parts[0] == "F" and len(parts) == 6:
        try:
            l, t, w, h = (int(x) for x in parts[1:5])
        except ValueError:
            return None
        return ChatFrame(l, t, w, h, parts[5] == "1")
    return None


def split_into_chunks(payload: bytes, msg_id: int, first_seq: int) -> list[Chunk]:
    pieces = [payload[i:i + PAYLOAD_MAX] for i in range(0, len(payload), PAYLOAD_MAX)] or [b""]
    if len(pieces) > 255:
        raise ValueError("message too long")
    return [
        Chunk(seq=(first_seq + i) % 256, msg_id=msg_id % 65536, part=i, count=len(pieces), payload=p)
        for i, p in enumerate(pieces)
    ]
