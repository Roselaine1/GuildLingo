import numpy as np

from guildlingo.capture import looks_black


def test_black_window_capture_detected():
    assert looks_black(np.zeros((16, 2400, 3), np.uint8))
    assert looks_black(np.full((16, 2400, 3), 3, np.uint8))


def test_real_image_not_black():
    from pathlib import Path
    from PIL import Image
    img = np.asarray(Image.open(Path(__file__).parent / "fixtures" / "real_capture_4px.png").convert("RGB"))
    assert not looks_black(img)
