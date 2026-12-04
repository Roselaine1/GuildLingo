"""Turns a stream of decoded chunks back into whole message payloads."""
from __future__ import annotations

from .protocol import Chunk


class Reassembler:
    def __init__(self) -> None:
        self.last_seq: int | None = None
        self.dropped_chunks = 0
        self.duplicate_chunks = 0
        self._msg_id: int | None = None
        self._parts: list[bytes] = []

    def _reset_partial(self) -> None:
        self._msg_id = None
        self._parts = []

    def feed(self, c: Chunk) -> bytes | None:
        if c.msg_id == 0 and c.part == 0 and c.seq == 0 and self.last_seq not in (None, 0):
            # the addon restarted (/reload or relog): a fresh stream, not lost chunks
            self.last_seq = None
            self._reset_partial()
        if self.last_seq is not None:
            if c.seq == self.last_seq:
                self.duplicate_chunks += 1
                return None
            gap = (c.seq - self.last_seq) % 256 - 1
            if gap > 0:
                self.dropped_chunks += gap
                self._reset_partial()
        self.last_seq = c.seq

        if c.part == 0:
            self._msg_id = c.msg_id
            self._parts = [c.payload]
        elif self._msg_id == c.msg_id and len(self._parts) == c.part:
            self._parts.append(c.payload)
        else:
            # continuation with no matching start (e.g. app started mid-message)
            self._reset_partial()
            return None

        if len(self._parts) == c.count:
            payload = b"".join(self._parts)
            self._reset_partial()
            return payload
        return None
