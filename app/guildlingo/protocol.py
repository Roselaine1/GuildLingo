"""Pixel-bridge wire protocol shared with the GuildLingo WoW addon.

A chunk is 381 data bytes drawn as 254 colored cells (after 2 sync cells).
Each cell carries 3 nibbles (R, G, B); a nibble level L is drawn as L*17.
"""
from __future__ import annotations

from dataclasses import dataclass

CELLS = 256
CELL_PX = 4  # big enough that the center survives WoW being stretched to the screen
SYNC = ((15, 0, 15), (0, 15, 0))
DATA_CELLS = CELLS - len(SYNC)          # 254
DATA_BYTES = DATA_CELLS * 3 // 2        # 381
HEADER_BYTES = 7
CRC_BYTES = 2
PAYLOAD_MAX = DATA_BYTES - HEADER_BYTES - CRC_BYTES  # 372
HOLD_MS = 100


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no xorout."""
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


@dataclass(frozen=True)
class Chunk:
    seq: int
    msg_id: int
    part: int
    count: int
    payload: bytes


def pack_chunk(c: Chunk) -> bytes:
    if len(c.payload) > PAYLOAD_MAX:
        raise ValueError(f"payload {len(c.payload)} > {PAYLOAD_MAX}")
    body = bytearray(DATA_BYTES)
    n = len(c.payload)
    body[0:HEADER_BYTES] = bytes([
        c.seq & 0xFF, (c.msg_id >> 8) & 0xFF, c.msg_id & 0xFF,
        c.part & 0xFF, c.count & 0xFF, (n >> 8) & 0xFF, n & 0xFF,
    ])
    body[HEADER_BYTES:HEADER_BYTES + n] = c.payload
    crc = crc16(bytes(body[:DATA_BYTES - CRC_BYTES]))
    body[-2] = crc >> 8
    body[-1] = crc & 0xFF
    return bytes(body)


def unpack_chunk(data: bytes) -> Chunk | None:
    if len(data) != DATA_BYTES:
        return None
    if crc16(data[:-CRC_BYTES]) != (data[-2] << 8 | data[-1]):
        return None
    n = data[5] << 8 | data[6]
    if n > PAYLOAD_MAX:
        return None
    count = data[4]
    if count == 0 or data[3] >= count:
        return None
    return Chunk(
        seq=data[0], msg_id=data[1] << 8 | data[2], part=data[3], count=count,
        payload=bytes(data[HEADER_BYTES:HEADER_BYTES + n]),
    )


def bytes_to_levels(data: bytes) -> list[tuple[int, int, int]]:
    if len(data) != DATA_BYTES:
        raise ValueError("expected a packed chunk")
    nibbles = []
    for b in data:
        nibbles.append(b >> 4)
        nibbles.append(b & 15)
    return [tuple(nibbles[i:i + 3]) for i in range(0, len(nibbles), 3)]


def levels_to_bytes(cells: list[tuple[int, int, int]]) -> bytes:
    nibbles = [n for cell in cells for n in cell]
    if len(nibbles) % 2:
        raise ValueError("odd nibble count")
    return bytes((nibbles[i] << 4) | nibbles[i + 1] for i in range(0, len(nibbles), 2))
