"""Generate byte-exact test vectors for the Lua encoder from the Python reference.

Usage: python app/tools/make_vectors.py tests/vectors/bridge_vectors.json
Writes the JSON file and a sibling .lua file (same data) for the Lua tests.
"""
import json
import sys
from pathlib import Path

from guildlingo.messages import CALIBRATION_TEXT, Calibration, ChatMessage, encode_message, split_into_chunks
from guildlingo.protocol import bytes_to_levels, pack_chunk

CASES = [
    ("guild_short", ChatMessage("GUILD", "Chuyito", "nmms wey ya llegue alv"), ["C", "GUILD", "Chuyito", "nmms wey ya llegue alv"], 1, 0),
    ("utf8_long", None, None, 65535, 255),
    ("calibration", Calibration("1", CALIBRATION_TEXT), ["K", "1", CALIBRATION_TEXT], 2, 9),
]
LONG_TEXT = ("¿vienes a MC hoy? ñ한€ " * 20)[:400]


def lua_str(s: str) -> str:
    return '"' + "".join(f"\\{b}" for b in s.encode("utf-8")) + '"'


def main(out: str) -> None:
    vectors = []
    for name, msg, fields, msg_id, seq in CASES:
        if name == "utf8_long":
            msg = ChatMessage("WHISPER", "Neto Rivera", LONG_TEXT)
            fields = ["C", "WHISPER", "Neto Rivera", LONG_TEXT]
        chunks = [pack_chunk(c) for c in split_into_chunks(encode_message(msg), msg_id, seq)]
        vectors.append({
            "name": name, "kind": fields[0], "fields": fields[1:], "msg_id": msg_id, "first_seq": seq,
            "chunks": [list(c) for c in chunks],
            "levels_first_chunk": [list(l) for l in bytes_to_levels(chunks[0])],
        })
    p = Path(out)
    p.write_text(json.dumps(vectors, ensure_ascii=False))
    lines = ["return {"]
    for v in vectors:
        lines.append("{")
        lines.append(f"name={lua_str(v['name'])}, kind={lua_str(v['kind'])}, msg_id={v['msg_id']}, first_seq={v['first_seq']},")
        lines.append("fields={" + ",".join(lua_str(f) for f in v["fields"]) + "},")
        lines.append("chunks={" + ",".join("{" + ",".join(map(str, c)) + "}" for c in v["chunks"]) + "},")
        lines.append("levels_first_chunk={" + ",".join("{%d,%d,%d}" % tuple(l) for l in v["levels_first_chunk"]) + "},")
        lines.append("},")
    lines.append("}")
    p.with_suffix(".lua").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
