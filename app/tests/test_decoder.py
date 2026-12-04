import numpy as np
from guildlingo.decoder import decode_strip, detect_cell_px, detect_geometry
from guildlingo.render import render_strip
from guildlingo.protocol import CELL_PX, Chunk

C = Chunk(42, 300, 0, 1, "¿vienes a MC?".encode())


def test_clean_decode():
    assert decode_strip(render_strip(C), CELL_PX) == C


def test_noise_tolerated():
    assert decode_strip(render_strip(C, noise=6, seed=1), CELL_PX) == C


def test_detect_cell_px():
    assert detect_cell_px(render_strip(C, cell_px=3)) == 3
    assert detect_cell_px(render_strip(C, cell_px=1)) == 1
    assert decode_strip(render_strip(C, cell_px=3), 3) == C


def test_garbage_image_returns_none():
    rng = np.random.default_rng(0)
    assert decode_strip(rng.integers(0, 256, (8, 600, 3), dtype=np.uint8), 2) is None
    assert detect_cell_px(np.zeros((8, 600, 3), np.uint8)) is None


def test_too_small_image_returns_none():
    assert decode_strip(np.zeros((1, 10, 3), np.uint8), 2) is None


def test_stretched_strip_decodes():
    # WoW drawing at a lower resolution than the screen stretches the strip (here 4/3)
    img = render_strip(C, cell_px=2, scale=4 / 3)
    pitch = detect_cell_px(img)
    assert pitch is not None and abs(pitch - 8 / 3) < 0.02
    assert decode_strip(img, pitch) == C


def test_stretched_4px_cells_with_noise_decode():
    # the test PC: WoW drawn 4/3 smaller than the screen; 4px cells keep a clean center
    img = render_strip(C, cell_px=4, scale=4 / 3, noise=8, seed=3)
    pitch = detect_cell_px(img)
    assert pitch is not None and abs(pitch - 16 / 3) < 0.05
    assert decode_strip(img, pitch) == C




def test_gamma_curve_decodes():
    # WoW gamma ~1.1 with black lifted to 1, as measured on the test PC
    img = render_strip(C, cell_px=4, scale=4 / 3, gamma=1.1, black=1)
    geo = detect_geometry(img)
    assert geo is not None
    pitch, gamma = geo
    assert abs(gamma - 1.1) < 0.05
    assert decode_strip(img, pitch, gamma) == C


def test_real_4px_capture():
    from pathlib import Path
    from PIL import Image
    img = np.asarray(Image.open(Path(__file__).parent / "fixtures" / "real_capture_4px.png").convert("RGB"))
    geo = detect_geometry(img)
    assert geo is not None
    chunk = decode_strip(img, *geo)
    assert chunk is not None and chunk.payload.startswith(b"K\x1f1\x1fGuildLingo calibraci")
