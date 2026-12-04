import pytest
from guildlingo.protocol import *


def test_crc16_known_vector():
    assert crc16(b"123456789") == 0x29B1


def test_pack_roundtrip():
    c = Chunk(seq=7, msg_id=0x1234, part=0, count=1, payload="hola wey".encode())
    raw = pack_chunk(c)
    assert len(raw) == DATA_BYTES
    assert raw[:7] == bytes([7, 0x12, 0x34, 0, 1, 0, 8])
    assert unpack_chunk(raw) == c


def test_bad_crc_rejected():
    raw = bytearray(pack_chunk(Chunk(1, 1, 0, 1, b"x")))
    raw[10] ^= 0xFF
    assert unpack_chunk(bytes(raw)) is None


def test_payload_max():
    assert unpack_chunk(pack_chunk(Chunk(0, 0, 0, 1, b"a" * PAYLOAD_MAX))).payload == b"a" * PAYLOAD_MAX
    with pytest.raises(ValueError):
        pack_chunk(Chunk(0, 0, 0, 1, b"a" * (PAYLOAD_MAX + 1)))


def test_levels_roundtrip():
    raw = pack_chunk(Chunk(200, 65535, 3, 4, bytes(range(256)) + "ñ".encode()))
    cells = bytes_to_levels(raw)
    assert len(cells) == 254
    assert cells[0] == (raw[0] >> 4, raw[0] & 15, raw[1] >> 4)
    assert levels_to_bytes(cells) == raw
