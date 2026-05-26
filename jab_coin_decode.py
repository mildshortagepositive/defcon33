"""
Build a 21x21 JAB-style matrix from the Intigriti bug bounty coin image.

Uses Ollama llama3.2-vision (see jab_vision.py, vendor/extract_screenshots.py)
instead of PIL/OpenCV for orientation extraction.

Usage:
  pip install -r requirements-jab.txt
  ollama pull llama3.2-vision
  python jab_coin_decode.py coin.png
"""

from __future__ import annotations

import itertools
import os
import sys
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
COIN_IMAGE_PATH = SCRIPT_DIR / "coin.png"
GRID_SIZE = 21

JAB_PALETTE_RGB = [
    (0, 0, 0),
    (0, 0, 255),
    (0, 255, 0),
    (0, 255, 255),
    (255, 0, 0),
    (255, 0, 255),
    (255, 255, 0),
    (255, 255, 255),
]


def rotate_matrix_90(mat: np.ndarray, k: int) -> np.ndarray:
    """Return orientation variant ``k`` in {0,1,2,3} for brute-force JAB decode."""
    return np.rot90(mat, k=-k % 4)


def matrix_to_color_image(
    mat: np.ndarray, direction_to_color: list[int], module_pixels: int = 12
) -> np.ndarray:
    """Map direction indices to JAB palette colors and rasterize to an RGB image."""
    h, w = mat.shape
    out = np.zeros((h * module_pixels, w * module_pixels, 3), dtype=np.uint8)
    for r in range(h):
        for c in range(w):
            idx = int(mat[r, c]) % len(direction_to_color)
            pal_idx = direction_to_color[idx]
            color = JAB_PALETTE_RGB[pal_idx % 8]
            out[
                r * module_pixels : (r + 1) * module_pixels,
                c * module_pixels : (c + 1) * module_pixels,
            ] = color
    return out


def build_demo_matrix() -> np.ndarray:
    """Return a reproducible random 21x21 matrix of direction values in {0,1,2,3}."""
    rng = np.random.default_rng(42)
    return rng.integers(0, 4, size=(GRID_SIZE, GRID_SIZE), dtype=np.int32)


def generate_candidate_pngs(mat4: np.ndarray, out_dir: Path) -> None:
    """Write 4-dir JAB candidate PNGs for all rotations and color permutations."""
    from jab_png import save_rgb

    out_dir.mkdir(exist_ok=True)
    base_map_4 = [0, 3, 5, 6]
    for rot in range(4):
        m = rotate_matrix_90(mat4, rot)
        for perm_idx, perm in enumerate(itertools.permutations(range(4))):
            direction_to_color = [base_map_4[perm[i]] for i in range(4)]
            rgb = matrix_to_color_image(m, direction_to_color, module_pixels=12)
            save_rgb(out_dir / f"jab_4dir_rot{rot}_perm{perm_idx}.png", rgb)


def main() -> None:
    """CLI entry: extract matrix from coin image and emit CSV plus candidate PNGs."""
    argv = [a for a in sys.argv[1:] if not a.startswith("-")]
    flags = set(sys.argv[1:])
    img_path = Path(os.environ.get("JAB_COIN_IMAGE", str(COIN_IMAGE_PATH)))
    if argv:
        img_path = Path(argv[0])

    out_dir = SCRIPT_DIR / "jab_output"
    out_dir.mkdir(exist_ok=True)

    if "--demo" in flags:
        print("Demo mode: synthetic 21x21 matrix", file=sys.stderr)
        mat4 = build_demo_matrix()
    elif img_path.exists():
        print("Loading image:", img_path)
        from jab_vision import extract_matrix_vision

        mat4 = extract_matrix_vision(img_path)
    else:
        print("Image not found:", img_path, file=sys.stderr)
        print("Usage: python jab_coin_decode.py [coin.png]", file=sys.stderr)
        sys.exit(1)

    assert mat4.shape == (GRID_SIZE, GRID_SIZE)
    np.savetxt(out_dir / "matrix_4dir.csv", mat4, fmt="%d", delimiter=",")
    print("Saved matrix_4dir.csv to", out_dir)

    if "--matrix-only" in flags:
        return

    generate_candidate_pngs(mat4, out_dir)
    print("Generated candidate PNGs in", out_dir)
    print("Decode at https://jabcode.org/scan or: python -m pytest tests/test_jab_acceptance.py")


if __name__ == "__main__":
    main()
