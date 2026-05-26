"""Acceptance: (a) 21x21 matrix, (b) payload starts with http."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "jab_output" / "matrix_4dir.csv"
COIN = Path(os.environ.get("JAB_COIN_IMAGE", str(ROOT / "coin.png")))
_TRUTHY = frozenset({"1", "true", "yes"})


def _env_truthy(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in _TRUTHY


def _use_golden_matrix() -> bool:
    """Default 1: CI decode uses jab_output/matrix_4dir.csv without Ollama."""
    return _env_truthy("JAB_USE_GOLDEN_MATRIX", "1")


def _assert_matrix_contract(mat: np.ndarray) -> None:
    assert mat.shape == (21, 21)
    assert set(np.unique(mat)).issubset({0, 1, 2, 3})


def _load_golden() -> np.ndarray:
    if not GOLDEN.exists():
        pytest.skip("golden matrix_4dir.csv missing")
    return np.loadtxt(GOLDEN, delimiter=",", dtype=np.int32)


def _load_vision_matrix() -> np.ndarray:
    if not COIN.exists():
        pytest.skip("coin.png missing")
    try:
        from jab_vision import extract_matrix_vision
        return extract_matrix_vision(COIN)
    except Exception as e:
        pytest.skip(f"ollama/vision unavailable: {e}")


@pytest.mark.vision
def test_matrix_shape_vision():
    _assert_matrix_contract(_load_vision_matrix())


def test_matrix_shape_golden():
    _assert_matrix_contract(_load_golden())


@pytest.mark.decode
def test_payload_starts_with_http():
    from jab_decode import decode_payload_playwright

    if not _use_golden_matrix():
        pytest.skip("JAB_USE_GOLDEN_MATRIX=0; golden decode disabled (use vision E2E test)")
    mat = _load_golden()
    _assert_matrix_contract(mat)
    payload = decode_payload_playwright(mat, ROOT / "jab_output" / "_acceptance_scan")
    assert payload is not None
    assert payload[:4].lower() == "http"


@pytest.mark.vision
@pytest.mark.decode
def test_payload_starts_with_http_vision():
    from jab_decode import decode_payload_playwright

    mat = _load_vision_matrix()
    _assert_matrix_contract(mat)
    payload = decode_payload_playwright(mat, ROOT / "jab_output" / "_acceptance_scan_vision")
    assert payload is not None
    assert payload[:4].lower() == "http"
