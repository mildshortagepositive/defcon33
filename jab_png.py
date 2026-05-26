"""Save RGB numpy arrays as PNG without Pillow."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    """Build one PNG chunk (length, tag, data, CRC)."""
    chunk = tag + data
    return (
        struct.pack(">I", len(data))
        + chunk
        + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)
    )


def save_rgb(path: str | Path, arr: np.ndarray) -> None:
    """Write an ``HxWx3`` uint8 RGB array to ``path`` as a PNG (filter type 0, zlib IDAT)."""
    if arr.dtype != np.uint8 or arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError("expected uint8 array with shape (H, W, 3)")
    h, w = arr.shape[:2]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    raw = b"".join(b"\x00" + arr[y, :, :].tobytes() for y in range(h))
    compressed = zlib.compress(raw, 9)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += _png_chunk(b"IHDR", ihdr)
    png += _png_chunk(b"IDAT", compressed)
    png += _png_chunk(b"IEND", b"")
    path.write_bytes(png)
