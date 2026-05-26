"""Extract 21x21 bee-orientation matrix via Ollama llama3.2-vision (secdata-ai pattern)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import numpy as np

try:
    import ollama
except ImportError:
    ollama = None

OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2-vision")
GRID_SIZE = 21

MATRIX_PROMPT = """You are reading a circular coin image with a 21x21 grid of logo symbols (bees).
Each cell has the logo pointing in one of four directions.
Task: output a 21x21 matrix of integers.
Encoding: 0=up, 1=right, 2=down, 3=left (bee head / pointy end direction).
Rules:
- Row 0 is the top row of the circular grid; column 0 is the left column.
- Include all 21 rows and 21 columns of data modules only (center pattern).
- Each value must be 0, 1, 2, or 3.
Return ONLY valid JSON, no extra text:
{"matrix": [[row0col0, ...21 values...], ...21 rows...]}"""


def _extract_json_from_content(content: str) -> dict[str, Any] | None:
    """Parse a JSON object (optionally embedded in model prose) containing a ``matrix`` key."""
    if not content or not content.strip():
        return None
    try:
        obj = json.loads(content.strip())
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    candidates = re.findall(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", content, re.DOTALL)
    for raw in reversed(candidates):
        try:
            obj = json.loads(raw.strip())
            if isinstance(obj, dict) and "matrix" in obj:
                return obj
        except json.JSONDecodeError:
            continue
    return None


def _parse_matrix(obj: dict[str, Any]) -> np.ndarray:
    """Validate and convert parsed JSON to a ``GRID_SIZE`` square ``int32`` matrix."""
    raw = obj.get("matrix")
    if not isinstance(raw, list) or len(raw) != GRID_SIZE:
        raise ValueError(f"matrix must have {GRID_SIZE} rows")
    mat = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.int32)
    for r, row in enumerate(raw):
        if not isinstance(row, list) or len(row) != GRID_SIZE:
            raise ValueError(f"row {r} must have {GRID_SIZE} columns")
        for c, v in enumerate(row):
            iv = int(v)
            if iv not in (0, 1, 2, 3):
                raise ValueError(f"cell ({r},{c}) invalid value {iv}")
            mat[r, c] = iv
    return mat


def call_ollama_for_matrix(img_path: str | Path, prompt: str = MATRIX_PROMPT) -> dict[str, Any] | None:
    """Send the coin image to Ollama vision and return the parsed JSON object, if any."""
    if ollama is None:
        raise RuntimeError("ollama Python module not installed. pip install ollama")
    path = str(Path(img_path).resolve())
    response = ollama.chat(
        model=OLLAMA_MODEL,
        messages=[{"role": "user", "content": prompt, "images": [path]}],
    )
    content = (response.get("message") or {}).get("content") or ""
    return _extract_json_from_content(content)


def extract_matrix_vision(img_path: str | Path, max_retries: int = 3) -> np.ndarray:
    """
    Extract a validated 21x21 direction matrix from ``img_path`` using llama3.2-vision.

    Retries with stricter prompts when JSON parsing or cell validation fails.
    """
    last_err: Exception | None = None
    prompt = MATRIX_PROMPT
    for _ in range(max_retries):
        parsed = call_ollama_for_matrix(img_path, prompt=prompt)
        if parsed is None:
            last_err = ValueError("no JSON matrix in model response")
            prompt = MATRIX_PROMPT + "\nIMPORTANT: JSON only, key matrix, exactly 21x21."
            continue
        try:
            return _parse_matrix(parsed)
        except ValueError as e:
            last_err = e
            prompt = MATRIX_PROMPT + f"\nFix: {e}. JSON only."
    raise RuntimeError(f"vision extraction failed: {last_err}")
