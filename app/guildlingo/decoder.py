"""Reads a captured screen region back into a chunk.

Two things are measured from the strip itself rather than assumed:
- the cell pitch (screen pixels per cell): WoW may render below screen resolution,
  so a 4px cell can become e.g. 5.33 screen pixels;
- the color curve: WoW's gamma setting bends colors. Each channel's black and full
  values come from the sync cells, and the gamma is fitted so the 16 levels line up.
"""
from __future__ import annotations

import numpy as np

from .protocol import CELLS, SYNC, Chunk, levels_to_bytes, unpack_chunk

MIN_PITCH, MAX_PITCH, PITCH_STEP = 1.0, 9.0, 0.002
SYNC_CONTRAST = 100
GAMMAS = np.round(np.arange(0.5, 2.51, 0.01), 2)
_CELL_CENTERS = np.arange(CELLS) + 0.5


def _sample(img: np.ndarray, pitch: float) -> np.ndarray | None:
    """Pixel at the center of each cell, shape (CELLS, 3), or None if the image is too small."""
    if img.ndim != 3 or pitch <= 0:
        return None
    xs = np.floor(_CELL_CENTERS * pitch).astype(int)
    y = int(pitch / 2)
    half = max(0, int(pitch * 0.25))  # average a few rows through the middle of each cell
    if y + half >= img.shape[0] or xs[-1] >= img.shape[1] or y - half < 0:
        return None
    f = img[:, :, :3].astype(float)
    acc = np.zeros((CELLS, 3))
    for dy in range(-half, half + 1):  # vertical only: cell edges blur sideways
        acc += f[y + dy, xs]
    return acc / (2 * half + 1)


def _sync_ok(px: np.ndarray) -> bool:
    (r0, g0, b0), (r1, g1, b1) = px[0], px[1]  # magenta (15,0,15), green (0,15,0)
    return (min(r0, b0) - g0 >= SYNC_CONTRAST and g1 - max(r1, b1) >= SYNC_CONTRAST
            and abs(r0 - b0) < 40 and abs(r1 - b1) < 40)


def _normalized(px: np.ndarray) -> np.ndarray:
    """Data cells scaled to 0..1 per channel, using the sync cells as black/full references."""
    (r0, g0, b0), (r1, g1, b1) = px[0], px[1]
    lo = np.array([r1, g0, b1])
    hi = np.array([r0, g1, b0])
    return np.clip((px[len(SYNC):] - lo) / np.maximum(hi - lo, 1), 0, 1)


def _fit_gamma(norm: np.ndarray) -> float:
    """Gamma whose inverse puts the data values closest to whole levels."""
    x = norm.reshape(-1)
    lv = 15 * x[None, :] ** (1 / GAMMAS[:, None])
    err = np.abs(lv - np.rint(lv)).mean(axis=1)
    return float(GAMMAS[int(np.argmin(err))])


def decode_strip(img: np.ndarray, cell_px: float, gamma: float = 1.0) -> Chunk | None:
    px = _sample(img, cell_px)
    if px is None or not _sync_ok(px):
        return None
    levels = np.clip(np.rint(15 * _normalized(px) ** (1 / gamma)), 0, 15).astype(int)
    return unpack_chunk(levels_to_bytes([tuple(c) for c in levels.tolist()]))


def _pitch_candidates(img: np.ndarray):
    """Start near the width of the first (magenta) sync cell to keep the search short."""
    row = img[0, :, :3].astype(int) if img.ndim == 3 and img.shape[0] else None
    if row is not None:
        n = 0
        while n < row.shape[0] and min(row[n, 0], row[n, 2]) - row[n, 1] >= SYNC_CONTRAST:
            n += 1
        if n:
            lo, hi = max(MIN_PITCH, n - 0.6), min(MAX_PITCH, n + 1.6)
            return np.arange(int(lo / PITCH_STEP), int(hi / PITCH_STEP) + 1) * PITCH_STEP
    return np.arange(int(MIN_PITCH / PITCH_STEP), int(MAX_PITCH / PITCH_STEP) + 1) * PITCH_STEP


def detect_geometry(img: np.ndarray) -> tuple[float, float] | None:
    """(pitch, gamma) of a visible strip, or None. Pitch is the middle of the working range."""
    good = []
    for pitch in _pitch_candidates(img):
        px = _sample(img, pitch)
        if px is None:
            break
        if not _sync_ok(px):
            continue
        gamma = 1.0 if decode_strip(img, pitch, 1.0) else _fit_gamma(_normalized(px))
        if decode_strip(img, pitch, gamma) is not None:
            good.append((round(float(pitch), 3), gamma))
        elif good:
            break
    if not good:
        return None
    return good[len(good) // 2]


def detect_cell_px(img: np.ndarray) -> float | None:
    geo = detect_geometry(img)
    return geo[0] if geo else None
