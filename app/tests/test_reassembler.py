from guildlingo.messages import *
from guildlingo.reassembler import Reassembler
from guildlingo.protocol import PAYLOAD_MAX


def feed_all(r, chunks):
    return [p for p in (r.feed(c) for c in chunks) if p is not None]


def test_utf8_split_across_chunks():
    text = "x" * (PAYLOAD_MAX - 20) + "ñ한" * 30
    payload = encode_message(ChatMessage("GUILD", "Lupita", text))
    out = feed_all(Reassembler(), split_into_chunks(payload, 1, 0))
    assert decode_message(out[0]).text == text


def test_duplicates_ignored():
    chunks = split_into_chunks(b"C\x1fSAY\x1fa\x1fhi", 1, 10)
    r = Reassembler()
    assert feed_all(r, chunks + chunks) == [b"C\x1fSAY\x1fa\x1fhi"]
    assert r.duplicate_chunks == 1


def test_seq_wrap_no_drop():
    r = Reassembler()
    feed_all(r, split_into_chunks(b"a" * (PAYLOAD_MAX * 3), 1, 254))
    assert r.dropped_chunks == 0


def test_gap_counts_drop_and_discards_partial():
    chunks = split_into_chunks(b"a" * (PAYLOAD_MAX * 3), 1, 0)
    r = Reassembler()
    assert feed_all(r, [chunks[0], chunks[2]]) == []
    assert r.dropped_chunks == 1


def test_start_midstream():
    chunks = split_into_chunks(b"a" * (PAYLOAD_MAX * 2), 5, 100)
    nxt = split_into_chunks(b"C\x1fSAY\x1fa\x1fok", 6, 102)
    r = Reassembler()
    assert feed_all(r, [chunks[1]] + nxt) == [b"C\x1fSAY\x1fa\x1fok"]
    assert r.dropped_chunks == 0


def test_reload_restart_not_counted_as_drop():
    # /reload restarts the addon: seq and msg_id go back to 0
    r = Reassembler()
    feed_all(r, split_into_chunks(b"C\x1fSAY\x1fa\x1fold", 41, 100))
    out = feed_all(r, split_into_chunks(b"K\x1f1\x1fcal", 0, 0))
    assert out == [b"K\x1f1\x1fcal"] and r.dropped_chunks == 0
