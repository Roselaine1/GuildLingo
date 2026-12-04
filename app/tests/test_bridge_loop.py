from guildlingo.bridge_test import BridgeLoop
from guildlingo.messages import CALIBRATION_TEXT, Calibration, ChatMessage, encode_message, split_into_chunks
from guildlingo.protocol import pack_chunk, unpack_chunk
from guildlingo.render import render_strip


class FakeSource:
    def __init__(self, frames):
        self.frames = list(frames)

    def grab(self):
        return self.frames.pop(0) if self.frames else None


def frames_for(messages, cell_px=2, seq=0):
    frames, msg_id = [], 0
    for m in messages:
        for c in split_into_chunks(encode_message(m), msg_id, seq):
            frames.append(render_strip(c, cell_px=cell_px))
            seq = (seq + 1) % 256
        msg_id += 1
    return frames


def test_no_window_waits():
    loop = BridgeLoop(FakeSource([None, None]))
    assert loop.step() == [] and loop.status == "waiting for WoW"
    assert loop.step() == [] and loop.status == "waiting for WoW"


def test_calibrates_then_reads_chat():
    frames = frames_for([Calibration("1", CALIBRATION_TEXT),
                         ChatMessage("GUILD", "Chuyito Ramos", "nmms wey ya llegue alv")], cell_px=2)
    loop = BridgeLoop(FakeSource(frames))
    out = [m for _ in frames for m in loop.step()]
    assert loop.calibrated and loop.cell_px == 2 and loop.status == "live"
    assert out[-1] == ChatMessage("GUILD", "Chuyito Ramos", "nmms wey ya llegue alv")


def test_same_frame_three_times_is_one_message():
    f = frames_for([ChatMessage("SAY", "a", "hola")])
    loop = BridgeLoop(FakeSource([f[0]] * 4))
    assert sum(len(loop.step()) for _ in range(4)) == 1


def test_long_message_across_frames():
    text = "¿vienes a MC hoy en la noche? arrancamos a las 9 " * 12
    frames = frames_for([ChatMessage("WHISPER", "Neto Rivera", text)], cell_px=2)
    assert len(frames) > 1
    loop = BridgeLoop(FakeSource(frames))
    out = [m for _ in frames for m in loop.step()]
    assert out == [ChatMessage("WHISPER", "Neto Rivera", text)]


def test_redetects_after_resolution_change():
    a = frames_for([ChatMessage("SAY", "a", "uno")], cell_px=2, seq=0)
    b = frames_for([ChatMessage("SAY", "a", "dos")], cell_px=3, seq=1)
    loop = BridgeLoop(FakeSource(a + b * 31))
    out = [m for _ in range(32) for m in loop.step()]
    assert ChatMessage("SAY", "a", "dos") in out and loop.cell_px == 3


def test_dropped_counter_exposed():
    frames = frames_for([ChatMessage("SAY", "a", str(i)) for i in range(3)])
    loop = BridgeLoop(FakeSource([frames[0], frames[2]]))
    loop.step(); loop.step()
    assert loop.dropped == 1


def test_live_on_real_capture():
    from pathlib import Path
    import numpy as np
    from PIL import Image
    img = np.asarray(Image.open(Path(__file__).parent / "fixtures" / "real_capture_4px.png").convert("RGB"))
    loop = BridgeLoop(FakeSource([img]))
    out = loop.step()
    assert loop.status == "live" and abs(loop.gamma - 1.1) < 0.05
    assert out == [Calibration("1", CALIBRATION_TEXT)]


def test_reconnects_instantly_after_loading_screen(monkeypatch):
    import numpy as np
    import guildlingo.bridge_test as bt
    a = frames_for([ChatMessage("SAY", "a", "uno")], seq=0)
    b = frames_for([ChatMessage("SAY", "a", "dos")], seq=1)
    loading = [np.zeros_like(a[0])] * 31          # strip gone during the loading screen
    loop = BridgeLoop(FakeSource(a + loading + b))
    for _ in range(1 + 31):
        loop.step()
    assert loop.cell_px is not None                # blank frames are idle: geometry kept
    calls = []
    real = bt.detect_geometry
    monkeypatch.setattr(bt, "detect_geometry", lambda img: calls.append(1) or real(img))
    assert loop.step() == [ChatMessage("SAY", "a", "dos")]
    assert calls == []                             # reused the last size and gamma, no slow search


def test_hidden_strip_is_idle_not_lost():
    import numpy as np
    a = frames_for([ChatMessage("SAY", "a", "uno")], seq=0)
    idle = [np.zeros_like(a[0])] * 100              # addon hides the strip when nothing to send
    b = frames_for([ChatMessage("SAY", "a", "dos")], seq=1)
    loop = BridgeLoop(FakeSource(a + idle + b))
    statuses = set()
    out = []
    for _ in range(102):
        out += loop.step()
        statuses.add(loop.status)
    assert ChatMessage("SAY", "a", "dos") in out
    assert "WoW found, looking for the strip" not in statuses and loop.cell_px is not None


def test_resolution_change_after_idle_redetects():
    import numpy as np
    a = frames_for([ChatMessage("SAY", "a", "uno")], cell_px=2, seq=0)
    idle = [np.zeros_like(a[0])] * 10
    b = frames_for([ChatMessage("SAY", "a", "dos")], cell_px=3, seq=1)
    loop = BridgeLoop(FakeSource(a + idle + b * 31))
    out = [m for _ in range(1 + 10 + 31) for m in loop.step()]
    assert ChatMessage("SAY", "a", "dos") in out


def test_saved_geometry_used_at_start(monkeypatch):
    import guildlingo.bridge_test as bt
    frames = frames_for([ChatMessage("SAY", "a", "hola")], cell_px=2)
    saved = []
    loop = BridgeLoop(FakeSource(frames), initial_geometry=(2.0, 1.0), on_geometry=saved.append)
    monkeypatch.setattr(bt, "detect_geometry", lambda img: (_ for _ in ()).throw(AssertionError("slow search")))
    assert loop.step() == [ChatMessage("SAY", "a", "hola")]


def test_new_geometry_reported_for_saving():
    frames = frames_for([ChatMessage("SAY", "a", "hola")], cell_px=3)
    saved = []
    loop = BridgeLoop(FakeSource(frames), initial_geometry=(2.0, 1.0), on_geometry=saved.append)
    loop.step()
    assert saved and abs(saved[-1][0] - 3.0) < 0.05


def test_no_search_while_strip_hidden(monkeypatch):
    import numpy as np
    import guildlingo.bridge_test as bt
    blank = np.zeros((20, 1200, 3), np.uint8)
    loop = BridgeLoop(FakeSource([blank] * 5))
    monkeypatch.setattr(bt, "detect_geometry", lambda img: (_ for _ in ()).throw(AssertionError("searched a blank frame")))
    for _ in range(5):
        assert loop.step() == []
    assert loop.status == "WoW found, looking for the strip"
