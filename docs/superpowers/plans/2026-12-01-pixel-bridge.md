# GuildLingo Pixel Bridge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Get every WoW chat line out of the game and into a Python app on the same PC, live, by drawing it as colored pixels that the app reads off the screen. Proven by a console tool that prints each chat line as it arrives, along with how late it was.

**Architecture:** A Lua addon encodes chat messages into fixed-size "chunks". Each chunk is drawn as a 1-row strip of colored square cells in the top-left corner of the WoW window, held for 100 ms each. A Python app captures that strip about 30 times a second, decodes the cells back into chunks (checking a CRC), and reassembles the chunks into messages. Both sides share one byte-exact protocol, pinned by shared test vectors.

**Tech Stack:** Lua 5.1-based WoW: Forever client (modern Mainline engine, interface 16001; tested with LuaJIT locally), Python 3.11+, numpy, mss (screen capture), pywin32 (finding the WoW window), pytest.

**Spec:** `docs/superpowers/specs/2026-12-01-guildlingo-design.md` (section "How it works → 1. In-game addon → Pixel bridge" and "3. Low-impact and seamless behavior → Self-calibration"). This plan is build step 1 of that spec. The other steps get their own plans.

## Global Constraints

- No memory reading or writing of the game, and no simulated input. The app only captures the screen.
- WoW must run windowed or borderless fullscreen.
- WoW: Forever runs on the **modern Mainline (Midnight-era) client**, not the Classic client: retail API, Midnight addon restrictions. Use retail API references, never Classic-only APIs. Bit operations use WoW's global `bit` library (`bit.band`, `bit.bor`, `bit.bxor`, `bit.lshift`, `bit.rshift`).
- TOC: ship `GuildLingo_Forever.toc` plus a plain `GuildLingo.toc` fallback, both with `## Interface: 16001, 16002`. Install folder is `World of Warcraft\_forever_\Interface\AddOns\GuildLingo\`. the player verifies the number with `/dump select(4, GetBuildInfo())`.
- **Secret chat in instances:** inside dungeons and raids, chat text in `CHAT_MSG_*` events is a secret value and can't be read by addon code. Any attempt to read it errors. The addon must test `issecretvalue(text)` (and the sender) and skip secret messages. In instances, incoming chat for the app comes from the client's chat log (`LoggingChat(true)`), which is a later plan. This plan only has to skip secret messages safely.
- **Names:** Forever has no realms. Characters are "First Surname" (e.g. "Ana Torres"). Send the sender name as given, and never strip anything after a hyphen or space.
- Protocol constants (both sides, byte-exact):
  - `CELLS = 256` cells per strip, in one row; cell size `CELL_PX = 2` physical pixels square; the strip's top-left is the WoW client area's (0,0).
  - Colors: each channel carries one 4-bit level `L` (0–15), drawn as 8-bit value `L*17`. Decode by `round(v/17)`, clamped to 0–15.
  - Cells 0 and 1 are sync cells: levels `(15,0,15)` and `(0,15,0)`.
  - Cells 2–255 (254 cells) carry 381 data bytes: bytes become nibbles, high nibble first; each cell takes 3 nibbles in R, G, B order.
  - Data bytes layout: `seq u8 | msg_id u16 big-endian | part u8 | count u8 | length u16 BE | payload[length] | zero padding | crc16 u16 BE in the last 2 of the 381 bytes`. `PAYLOAD_MAX = 372`. The CRC is CRC-16/CCITT-FALSE (poly `0x1021`, init `0xFFFF`, no reflection, no final XOR), computed over bytes 0..378 (everything except the CRC itself).
  - `seq` increments by 1 (mod 256) for every chunk drawn. `msg_id` increments by 1 (mod 65536) per message. `part` is 0-based, and `count` is the number of chunks in the message (1–255).
  - Message payload: UTF-8 fields joined by `\x1f`, with the first field being the kind. Kinds in this plan:
    - `C` chat: `C \x1f <channel> \x1f <sender> \x1f <text>`. `<channel>` is one of `GUILD OFFICER PARTY RAID RAID_WARNING INSTANCE WHISPER WHISPER_INFORM SAY YELL EMOTE` or `CHANNEL:<channel name>`.
    - `K` calibration: `K \x1f 1 \x1f <CALIBRATION_TEXT>`, with `CALIBRATION_TEXT = "GuildLingo calibración ñ 한국어 € 0123456789"`.
  - Any `\x1f` inside chat text is replaced with a space before encoding.
  - Each chunk is held on screen for at least `HOLD_MS = 100`. The app captures at 30 Hz.

## Review Focus

1. **A message longer than one chunk, with a multi-byte character (ñ, 한) split across the chunk boundary.** It should reassemble into the exact original text. (Task 2 test `test_utf8_split_across_chunks`.)
2. **A secret (instance) chat message.** It's skipped without an error, and the next normal message still goes through. (Task 5 test `secret messages skipped`.)
3. **A burst of chat lines faster than 10 chunks per second**, e.g. a raid all talking at once. Nothing is dropped, and lines arrive in order, just later. (Task 5 test `queue keeps order under burst`.)
4. **The app starting mid-stream, or `seq` wrapping 255 → 0.** This must not raise a false "dropped chunk" warning, and a partial message seen at startup is discarded quietly. (Task 2 tests `test_seq_wrap_no_drop`, `test_start_midstream`.)
5. **The strip is covered, WoW is minimized, or there's no WoW window.** The app keeps running, prints a single "waiting for WoW" status, and never crashes. (Task 4 test `test_garbage_image_returns_none`, Task 6 test `test_no_window_waits`.)
6. **the player changes resolution or UI scale mid-session.** The strip stays at exactly `CELL_PX` physical pixels, and the addon resends calibration. (Task 5 test `scale for physical height`, and the event registration in Step 2.)

---

### Task 1: Python protocol core

**Files:**
- Create: `app/pyproject.toml`, `app/guildlingo/__init__.py`, `app/guildlingo/protocol.py`
- Test: `app/tests/test_protocol.py`

**Interfaces:**
- Produces (in `guildlingo.protocol`): constants `CELLS, CELL_PX, DATA_BYTES=381, PAYLOAD_MAX=372, SYNC=((15,0,15),(0,15,0)), HOLD_MS=100`; `crc16(data: bytes) -> int`; `@dataclass(frozen=True) Chunk(seq:int, msg_id:int, part:int, count:int, payload:bytes)`; `pack_chunk(c: Chunk) -> bytes` (381 bytes); `unpack_chunk(data: bytes) -> Chunk | None` (None on bad CRC or bad length); `bytes_to_levels(data: bytes) -> list[tuple[int,int,int]]` (254 cells, sync excluded); `levels_to_bytes(cells: list[tuple[int,int,int]]) -> bytes`.

- [ ] **Step 1: Set up the package and write the failing tests**

`pyproject.toml` declares package `guildlingo`, `requires-python = ">=3.11"`, deps `numpy`, `mss`, `pywin32; sys_platform == 'win32'`, and dev dep `pytest`.

```python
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
    unpack_chunk(pack_chunk(Chunk(0, 0, 0, 1, b"a" * PAYLOAD_MAX)))
    import pytest
    with pytest.raises(ValueError):
        pack_chunk(Chunk(0, 0, 0, 1, b"a" * (PAYLOAD_MAX + 1)))

def test_levels_roundtrip():
    raw = pack_chunk(Chunk(200, 65535, 3, 4, bytes(range(256)) + b"ñ".ljust(2)))
    cells = bytes_to_levels(raw)
    assert len(cells) == 254
    assert cells[0] == (raw[0] >> 4, raw[0] & 15, raw[1] >> 4)
    assert levels_to_bytes(cells) == raw
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `cd app && pip install -e .[dev] && pytest tests/test_protocol.py -v`
Expected: FAIL (ImportError).

- [ ] **Step 3: Implement `protocol.py`**

Write the functions with the signatures above, using the constants from Global Constraints.

- [ ] **Step 4: Run the tests and confirm they pass**

Run: `pytest tests/test_protocol.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

`git add app && git commit -m "feat(app): pixel-bridge protocol core"`

---

### Task 2: Messages, chunking and reassembly (Python)

**Files:**
- Create: `app/guildlingo/messages.py`, `app/guildlingo/reassembler.py`
- Test: `app/tests/test_messages.py`, `app/tests/test_reassembler.py`

**Interfaces:**
- Consumes: `Chunk`, `PAYLOAD_MAX` from Task 1.
- Produces:
  - `messages.py`: `@dataclass(frozen=True) ChatMessage(channel:str, sender:str, text:str)`; `@dataclass(frozen=True) Calibration(version:str, text:str)`; `CALIBRATION_TEXT: str`; `encode_message(m: ChatMessage | Calibration) -> bytes`; `decode_message(payload: bytes) -> ChatMessage | Calibration | None` (None for an unknown kind or bad UTF-8); `split_into_chunks(payload: bytes, msg_id: int, first_seq: int) -> list[Chunk]`.
  - `reassembler.py`: `class Reassembler` with `feed(c: Chunk) -> bytes | None` (returns the complete payload once the last part arrives) and the counters `dropped_chunks: int`, `duplicate_chunks: int`.

- [ ] **Step 1: Write the failing tests**

```python
# test_messages.py
from guildlingo.messages import *
from guildlingo.protocol import PAYLOAD_MAX

def test_chat_roundtrip():
    m = ChatMessage("GUILD", "Chuyito", "nmms wey ya llegue alv")
    assert encode_message(m) == "C\x1fGUILD\x1fChuyito\x1fnmms wey ya llegue alv".encode()
    assert decode_message(encode_message(m)) == m

def test_unknown_kind():
    assert decode_message(b"Z\x1fx") is None

def test_split_sizes_and_seq():
    chunks = split_into_chunks(b"a" * (PAYLOAD_MAX * 2 + 5), msg_id=9, first_seq=254)
    assert [c.part for c in chunks] == [0, 1, 2]
    assert all(c.count == 3 for c in chunks)
    assert [c.seq for c in chunks] == [254, 255, 0]
    assert len(chunks[2].payload) == 5
```

```python
# test_reassembler.py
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
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `pytest tests/test_messages.py tests/test_reassembler.py -v`
Expected: FAIL (ImportError).

- [ ] **Step 3: Implement `messages.py` and `reassembler.py`**

`Reassembler` rules:
- The first chunk ever seen sets the expected seq. It's never a drop.
- The same seq as the last chunk counts as a duplicate and is ignored.
- A forward gap of `(seq - last) mod 256 - 1` counts as that many drops and discards any partial message.
- A chunk with `part > 0` and no matching partial message (e.g. at startup) is discarded silently.

- [ ] **Step 4: Run the tests and confirm they pass**

Run: `pytest -v`
Expected: all pass.

- [ ] **Step 5: Commit**

`git commit -am "feat(app): message encoding, chunking, reassembly"` (add the new files first).

---

### Task 3: Shared test vectors and the Lua encoder

**Files:**
- Create: `app/tools/make_vectors.py`, `tests/vectors/bridge_vectors.json`, `addon/GuildLingo/Bridge.lua`, `addon/tests/bit_shim.lua`, `addon/tests/test_bridge.lua`

**Interfaces:**
- Consumes: Tasks 1–2 (Python is the reference implementation).
- Produces: in Lua, `GuildLingo.Bridge` (a table on the addon namespace) with `Bridge.crc16(bytesTable) -> number`, `Bridge.EncodeMessage(kind, fields) -> string` (fields is an array of strings; replaces `\x1f` in fields with a space), `Bridge.SplitIntoChunks(payloadString, msgId, firstSeq) -> {chunkBytesTable...}` (each entry is the 381-byte array), and `Bridge.BytesToLevels(bytesTable) -> {{r,g,b}...}` (254 cells).

- [ ] **Step 1: Generate vectors from Python**

`make_vectors.py` writes JSON entries `{name, kind, fields, msg_id, first_seq, chunks: [[381 ints]...], levels_first_chunk: [[r,g,b]...]}` for these cases:
- `"guild_short"`: `C GUILD Chuyito "nmms wey ya llegue alv"`, msg_id 1, seq 0
- `"utf8_long"`: `C WHISPER Neto` + 400 chars mixing "ñ한€", msg_id 65535, seq 255
- `"calibration"`: `K 1 CALIBRATION_TEXT`, msg_id 2, seq 9

Run: `python app/tools/make_vectors.py tests/vectors/bridge_vectors.json`, then commit the JSON.

- [ ] **Step 2: Write the failing Lua test**

`bit_shim.lua` defines a global `bit = require("bit")` (LuaJIT's library has the same API as WoW's). `test_bridge.lua` loads a small JSON decoder (vendor `rxi/json.lua` into `addon/tests/`) and `Bridge.lua` with `local ns = {}` passed the same way WoW passes `...`. For each vector it asserts:
- the chunk bytes from `SplitIntoChunks(EncodeMessage(...))` equal the vector's chunks, byte for byte
- `BytesToLevels(chunks[1])` equals `levels_first_chunk`
- `Bridge.crc16({string.byte("123456789", 1, -1)}) == 0x29B1`

It prints `OK n vectors` and exits nonzero on any mismatch.

Run: `luajit addon/tests/test_bridge.lua`
Expected: FAIL (Bridge.lua is missing).

- [ ] **Step 3: Implement `Bridge.lua`**

The file starts with `local _, ns = ...; ns.Bridge = ns.Bridge or {}`. It uses only the `bit.*` functions and `string.byte`/`string.char`.

- [ ] **Step 4: Run it and confirm it passes**

Run: `luajit addon/tests/test_bridge.lua`
Expected: `OK 3 vectors`.

- [ ] **Step 5: Commit**

`git add addon app/tools tests && git commit -m "feat(addon): Lua chunk encoder matching Python vectors"`

---

### Task 4: Image → chunk decoder (Python)

**Files:**
- Create: `app/guildlingo/decoder.py`, `app/guildlingo/render.py` (test helper, also used by Task 6's fake capture)
- Test: `app/tests/test_decoder.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `render.render_strip(c: Chunk, cell_px: int = CELL_PX, noise: int = 0, seed: int = 0) -> np.ndarray` (an H×W×3 uint8 image with the strip at (0,0) on a dark background, plus a small margin; `noise` adds uniform ±noise to each pixel).
  - `decoder.decode_strip(img: np.ndarray, cell_px: int) -> Chunk | None`: samples the center pixel of each cell, checks the sync cells within ±8 per channel, and returns None on sync failure or CRC failure.
  - `decoder.detect_cell_px(img: np.ndarray) -> int | None`: tries 1–4 and returns the first size whose sync cells match.

- [ ] **Step 1: Write the failing tests**

```python
import numpy as np
from guildlingo.decoder import decode_strip, detect_cell_px
from guildlingo.render import render_strip
from guildlingo.protocol import Chunk

C = Chunk(42, 300, 0, 1, "¿vienes a MC?".encode())

def test_clean_decode():
    assert decode_strip(render_strip(C), 2) == C

def test_noise_tolerated():
    assert decode_strip(render_strip(C, noise=6, seed=1), 2) == C

def test_detect_cell_px():
    assert detect_cell_px(render_strip(C, cell_px=3)) == 3

def test_garbage_image_returns_none():
    rng = np.random.default_rng(0)
    assert decode_strip(rng.integers(0, 256, (8, 600, 3), dtype=np.uint8), 2) is None
    assert detect_cell_px(np.zeros((8, 600, 3), np.uint8)) is None
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `pytest tests/test_decoder.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `render.py` and `decoder.py`**

Both use numpy only. Decoding is `levels_to_bytes` followed by `unpack_chunk`.

- [ ] **Step 4: Run the tests and confirm they pass**

Run: `pytest -v`
Expected: all pass.

- [ ] **Step 5: Commit**

`git commit -m "feat(app): strip image decoder"` (add the new files first).

---

### Task 5: The addon — strip frame, send queue, chat capture, calibration

**Files:**
- Create: `addon/GuildLingo/GuildLingo_Forever.toc`, `addon/GuildLingo/GuildLingo.toc`, `addon/GuildLingo/Core.lua`, `addon/tests/wow_stubs.lua`, `addon/tests/test_core.lua`

**Interfaces:**
- Consumes: `ns.Bridge` from Task 3.
- Produces (on `ns.Core`):
  - `Core.ScaleForPhysicalHeight(h) -> number`, returning `768 / h`.
  - `Core.Enqueue(kind, fields)`
  - `Core.Tick(nowSeconds)`: draws the next chunk if at least `HOLD_MS` has passed since the last draw; does nothing if the queue is empty.
  - `Core.QueueLength() -> number`
  - `Core.ChannelKey(event, channelName) -> string`

  These are what the plans after this one will use for `/tr` and chat frame geometry.

- [ ] **Step 1: Write the failing Lua tests**

`wow_stubs.lua` provides minimal fakes:
- `CreateFrame` returning tables whose `CreateTexture` records `SetColorTexture(r,g,b)` calls
- `UIParent`, `GetPhysicalScreenSize() -> 2560, 1440`
- `GetTime`
- `SlashCmdList`
- `DEFAULT_CHAT_FRAME:AddMessage` recording output
- `issecretvalue(v)` returning true only for the string `"SECRET"`

`test_core.lua` asserts:
- **scale for physical height:** `Core.ScaleForPhysicalHeight(1440) == 768/1440` and `(1080) == 768/1080`.
- **channel keys:** `ChannelKey("CHAT_MSG_GUILD") == "GUILD"`, `ChannelKey("CHAT_MSG_PARTY_LEADER") == "PARTY"`, `ChannelKey("CHAT_MSG_RAID_LEADER") == "RAID"`, `ChannelKey("CHAT_MSG_CHANNEL", "Trade - City") == "CHANNEL:Trade - City"`.
- **queue keeps order under burst:** enqueue 30 chat messages, call `Tick` at 0.00, 0.05, 0.10, … 3.5. Then (a) no two draws are less than 0.1 s apart, (b) the drawn chunks decoded in Lua via `Bridge` fields come out as messages 1..30 in order, and (c) `QueueLength() == 0` at the end.
- **secret messages skipped:** with the stub `issecretvalue` returning true for the text `"SECRET"`, firing `CHAT_MSG_PARTY` with that text enqueues nothing and raises no error. The next normal message is enqueued.
- **Forever names kept whole:** a `CHAT_MSG_GUILD` from `"Ana Torres"` is encoded with the sender `"Ana Torres"`.
- **colors drawn are level/15:** the first data cell's recorded `SetColorTexture` equals `{L/15, ...}` for the expected levels. (WoW's 0–1 float `L/15` gives the 8-bit value `L*17`.)

Run: `luajit addon/tests/test_core.lua`
Expected: FAIL.

- [ ] **Step 2: Implement `Core.lua`**

- **The strip:** a frame anchored `TOPLEFT` of `UIParent` with `SetIgnoreParentScale(true)` and `SetScale(Core.ScaleForPhysicalHeight(physH))`, so 1 unit is 1 physical pixel. It holds 256 textures, each `CELL_PX`×`CELL_PX`, side by side. Its frame strata is `TOOLTIP` and it's always shown.
- **On draw:** set the sync cells, then the 254 data cells from `Bridge.BytesToLevels`.
- **Chat capture:** register `CHAT_MSG_GUILD, CHAT_MSG_OFFICER, CHAT_MSG_PARTY, CHAT_MSG_PARTY_LEADER, CHAT_MSG_RAID, CHAT_MSG_RAID_LEADER, CHAT_MSG_RAID_WARNING, CHAT_MSG_WHISPER, CHAT_MSG_WHISPER_INFORM, CHAT_MSG_SAY, CHAT_MSG_YELL, CHAT_MSG_EMOTE, CHAT_MSG_CHANNEL, CHAT_MSG_INSTANCE_CHAT, CHAT_MSG_INSTANCE_CHAT_LEADER` (the instance ones map to `INSTANCE`). Use the handler's args `(text, sender, …, channelBaseName at arg 9)`. If `issecretvalue(text)` or `issecretvalue(sender)` is true, return immediately without touching either value. Keep the sender name whole (see Global Constraints).
- **Driving the queue:** `Tick` is driven from the strip frame's `OnUpdate` using `GetTime()`.
- **Calibration:** enqueue a calibration message on `PLAYER_LOGIN`, `DISPLAY_SIZE_CHANGED` and `UI_SCALE_CHANGED`. The last two also rescale the strip.
- **`/gl`** prints `GuildLingo: queue=<n> sent=<chunks> scale ok` to the default chat frame.

- [ ] **Step 3: Write both TOC files**

The two files are identical: `## Interface: 16001, 16002`, `## Title: GuildLingo`, `## Notes: Chat bridge for the GuildLingo translator`, `## Version: 0.1.0`. Files, in order: `Bridge.lua`, `Core.lua`.

- [ ] **Step 4: Run all addon tests and confirm they pass**

Run: `luajit addon/tests/test_bridge.lua && luajit addon/tests/test_core.lua`
Expected: both print OK.

- [ ] **Step 5: Commit**

`git add addon && git commit -m "feat(addon): strip frame, send queue, chat capture, calibration"`

---

### Task 6: Capture loop and console test tool (Windows)

**Files:**
- Create: `app/guildlingo/capture.py`, `app/guildlingo/bridge_test.py`
- Test: `app/tests/test_bridge_loop.py`

**Interfaces:**
- Consumes: Tasks 1, 2, 4.
- Produces:
  - `capture.CaptureSource` protocol with `grab() -> np.ndarray | None`, returning None when there's no WoW window or it's minimized.
  - `capture.WowWindowCapture(width=600, height=12)`: finds the window by class `GxWindowClass` via `win32gui.FindWindow`, converts the client (0,0) to screen coordinates via `ClientToScreen`, and grabs that region with `mss`.
  - `bridge_test.BridgeLoop(source: CaptureSource, clock=time.monotonic)` with `step() -> list[ChatMessage | Calibration]`, plus the attributes `calibrated: bool`, `cell_px: int | None` and `status: str`, where status is one of `"waiting for WoW"`, `"calibrating"` or `"live"`.
  - `python -m guildlingo.bridge_test`: runs `step()` at 30 Hz and prints `HH:MM:SS.mmm [CHANNEL] Sender: text`. It prints status changes once, and prints `dropped=<n>` whenever the drop count grows.

- [ ] **Step 1: Write the failing tests**

They use a `FakeSource` that returns images from `render_strip` (Task 4) in sequence, and `None` to simulate no window.

```python
def test_no_window_waits():
    loop = BridgeLoop(FakeSource([None, None]))
    assert loop.step() == [] and loop.status == "waiting for WoW"

def test_calibrates_then_reads_chat():
    frames = frames_for([Calibration("1", CALIBRATION_TEXT),
                         ChatMessage("GUILD", "Chuyito", "nmms wey ya llegue alv")], cell_px=2)
    loop = BridgeLoop(FakeSource(frames))
    out = [m for _ in frames for m in loop.step()]
    assert loop.calibrated and loop.cell_px == 2 and loop.status == "live"
    assert out[-1] == ChatMessage("GUILD", "Chuyito", "nmms wey ya llegue alv")

def test_same_frame_three_times_is_one_message():
    f = frames_for([ChatMessage("SAY", "a", "hola")])
    loop = BridgeLoop(FakeSource([f[0]] * 4))   # first step detects cell size
    assert sum(len(loop.step()) for _ in range(4)) == 1
```

`frames_for` is a test helper built from `encode_message` → `split_into_chunks` → `render_strip`.

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `pytest tests/test_bridge_loop.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `capture.py` and `bridge_test.py`**

`BridgeLoop.step` works like this:
- `grab()` returns None → set the status to waiting and return `[]`.
- No `cell_px` yet → `detect_cell_px`. If found, the status becomes calibrating.
- Otherwise → `decode_strip`, then `Reassembler.feed`, then `decode_message`. A `Calibration` whose text equals `CALIBRATION_TEXT` sets `calibrated = True` and the status to live.
- If decoding fails 30 times in a row, reset `cell_px` to None so it re-detects after a resolution change.

`win32gui` and `mss` are only imported inside `WowWindowCapture`, so the tests run on Linux.

- [ ] **Step 4: Run all Python tests and confirm they pass**

Run: `pytest -v`
Expected: all pass.

- [ ] **Step 5: Manual in-game check on the test PC**

1. Copy `addon/GuildLingo` into `World of Warcraft\_forever_\Interface\AddOns\` so the path ends in `AddOns\GuildLingo\GuildLingo_Forever.toc`. Set WoW to borderless windowed, and check `/dump select(4, GetBuildInfo())` matches the TOC. BugSack/BugGrabber should be on to catch errors.
2. Run `python -m guildlingo.bridge_test` and log in.

Expected:
- The status goes `waiting for WoW` → `calibrating` → `live` within about 2 seconds of the character loading in.
- A test line typed in `/g`, `/p` and `/w` (to yourself or a friend) prints within about 0.3 s, with the right channel and exact text, including ñ and ¿.
- Pasting a 250-character Spanish paragraph into `/s` prints whole.
- Changing UI scale in the options leads to a brief `calibrating`, then `live` again.
- `dropped=` never appears during a 10-minute guild session.
- Entering a dungeon shows no Lua errors, and party chat there simply doesn't print. That's expected, since it's secret; the chat-log path in a later plan covers instances.

- [ ] **Step 6: Commit**

`git add app && git commit -m "feat(app): capture loop and live bridge test tool"`
