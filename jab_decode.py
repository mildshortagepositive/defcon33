"""Decode JAB payload from orientation matrix via jabcode.org scan."""

from __future__ import annotations

import itertools
import re
from pathlib import Path

import numpy as np

from jab_coin_decode import matrix_to_color_image, rotate_matrix_90
from jab_png import save_rgb

PAGE_URLS = {
    "https://github.com/jabcode/jabcode",
    "https://jabcode.org/",
    "https://jabcode.org/scan",
    "https://jabcode.org/create",
    "https://jabcode.org/contact",
}


def _extract_urls(text: str) -> list[str]:
    """Return HTTP(S) URLs found in arbitrary page or log text."""
    if not text:
        return []
    return [m.group(0).rstrip(")],") for m in re.finditer(r"https?://[^\s\"\'<>\)\]]+", text, re.I)]


def _filter_decoded(urls: list[str]) -> list[str]:
    """Drop scanner boilerplate URLs and deduplicate decoded links."""
    out, seen = [], set()
    for u in urls:
        norm = u.strip()
        if norm and norm not in PAGE_URLS and "jabcode.org" not in norm and "github.com/jabcode" not in norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def decode_payload_playwright(mat: np.ndarray, out_dir: Path, stop_prefix: str = "http") -> str | None:
    """
    Brute-force rotations and permutations; scan at jabcode.org until a URL matches ``stop_prefix``.

    Returns the first decoded URL string, or ``None`` if no candidate decodes.
    """
    from playwright.sync_api import sync_playwright

    base_map_4 = [0, 3, 5, 6]
    out_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True, channel="chrome")
        except Exception:
            browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("https://jabcode.org/scan/", wait_until="networkidle")
        file_input = page.locator("input[type=\"file\"]").first
        file_input.wait_for(state="attached")
        for rot in range(4):
            m_rot = rotate_matrix_90(mat, rot)
            for perm_idx, perm in enumerate(itertools.permutations(range(4))):
                direction_to_color = [base_map_4[perm[i]] for i in range(4)]
                rgb = matrix_to_color_image(m_rot, direction_to_color, module_pixels=12)
                png_path = out_dir / f"_scan_rot{rot}_perm{perm_idx}.png"
                save_rgb(png_path, rgb)
                file_input.set_input_files(str(png_path))
                page.wait_for_timeout(1500)
                body = page.locator("body").text_content() or ""
                hrefs = []
                for link in page.locator("a[href^=\"http\"]").all():
                    href = link.get_attribute("href")
                    if href and link.is_visible():
                        hrefs.append(href)
                for u in _filter_decoded(_extract_urls(body) + hrefs):
                    if u.lower().startswith(stop_prefix):
                        browser.close()
                        return u
        browser.close()
    return None


def load_matrix_csv(path: Path) -> np.ndarray:
    """Load a comma-separated integer matrix from disk (expected 21x21 for JAB v1)."""
    return np.loadtxt(path, delimiter=",", dtype=np.int32)
