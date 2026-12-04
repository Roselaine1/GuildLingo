from guildlingo.messages import *
from guildlingo.protocol import PAYLOAD_MAX


def test_chat_roundtrip():
    m = ChatMessage("GUILD", "Chuyito", "nmms wey ya llegue alv")
    assert encode_message(m) == "C\x1fGUILD\x1fChuyito\x1fnmms wey ya llegue alv".encode()
    assert decode_message(encode_message(m)) == m


def test_calibration_roundtrip():
    c = Calibration("1", CALIBRATION_TEXT)
    assert decode_message(encode_message(c)) == c


def test_separator_in_text_replaced():
    m = ChatMessage("SAY", "Ana Torres", "a\x1fb")
    assert decode_message(encode_message(m)).text == "a b"


def test_unknown_kind():
    assert decode_message(b"Z\x1fx") is None
    assert decode_message(b"\xff\xfe") is None


def test_split_sizes_and_seq():
    chunks = split_into_chunks(b"a" * (PAYLOAD_MAX * 2 + 5), msg_id=9, first_seq=254)
    assert [c.part for c in chunks] == [0, 1, 2]
    assert all(c.count == 3 for c in chunks)
    assert [c.seq for c in chunks] == [254, 255, 0]
    assert len(chunks[2].payload) == 5


def test_identity_roundtrip():
    assert encode_message(Identity("Ana Torres")) == "I\x1fAna Torres".encode()
    assert decode_message(encode_message(Identity("Ana Torres"))) == Identity("Ana Torres")


def test_chat_frame_roundtrip():
    f = ChatFrame(38, 878, 806, 225, True)
    assert encode_message(f) == "F\x1f38\x1f878\x1f806\x1f225\x1f1".encode()
    assert decode_message(encode_message(f)) == f
    assert decode_message(b"F\x1f1\x1f2\x1fx\x1f4\x1f1") is None


def test_reply_request_roundtrip():
    r = ReplyRequest("WHISPER:Luis Vega", "want to run a dungeon?")
    assert encode_message(r) == "T\x1fWHISPER:Luis Vega\x1fwant to run a dungeon?".encode()
    assert decode_message(encode_message(r)) == r
