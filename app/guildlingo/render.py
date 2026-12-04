"""Draws a chunk the way the addon does. Used by tests and the fake capture source."""
from __future__ import annotations

import numpy as np

from .protocol import CELL_PX, CELLS, SYNC, Chunk, bytes_to_levels, pack_chunk


def _resize_bilinear(img: np.ndarray, scale: float) -> np.ndarray:
    h, w = img.shape[:2]
    nh, nw = int(round(h * scale)), int(round(w * scale))
    ys = (np.arange(nh) + 0.5) / scale - 0.5
    xs = (np.arange(nw) + 0.5) / scale - 0.5
    y0 = np.clip(np.floor(ys).astype(int), 0, h - 1); y1 = np.clip(y0 + 1, 0, h - 1)
    x0 = np.clip(np.floor(xs).astype(int), 0, w - 1); x1 = np.clip(x0 + 1, 0, w - 1)
    wy = np.clip(ys - np.floor(ys), 0, 1)[:, None, None]
    wx = np.clip(xs - np.floor(xs), 0, 1)[None, :, None]
    f = img.astype(float)
    top = f[y0][:, x0] * (1 - wx) + f[y0][:, x1] * wx
    bot = f[y1][:, x0] * (1 - wx) + f[y1][:, x1] * wx
    return top * (1 - wy) + bot * wy


def render_strip(c: Chunk, cell_px: int = CELL_PX, noise: int = 0, seed: int = 0, scale: float = 1.0,
                 gamma: float = 1.0, black: int = 0) -> np.ndarray:
    """scale != 1 simulates WoW drawing at a lower resolution than the screen (stretched, blurred edges);
    gamma/black simulate WoW's gamma setting bending colors (level L -> black + (255-black)*(L/15)**gamma)."""
    margin = 4
    img = np.full((cell_px + margin, CELLS * cell_px + margin, 3), 20, dtype=np.int16)
    cells = list(SYNC) + bytes_to_levels(pack_chunk(c))
    for i, (r, g, b) in enumerate(cells):
        img[0:cell_px, i * cell_px:(i + 1) * cell_px] = [round(black + (255 - black) * (v / 15) ** gamma) for v in (r, g, b)]
    out = img.astype(float) if scale == 1.0 else _resize_bilinear(img, scale)
    if noise:
        rng = np.random.default_rng(seed)
        out = out + rng.integers(-noise, noise + 1, out.shape)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)
