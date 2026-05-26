"""Node hook tests for session-start stdin and mode resolution."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_session_start_mode_matrix() -> None:
    """Run node --test coverage for TTY/_cursor/mode matrix and readHookStdin."""
    subprocess.run(
        ["node", "--test", "tests/test_session_start_mode.js"],
        cwd=ROOT,
        check=True,
        timeout=30,
    )


def test_hook_stdin_consistency() -> None:
    """All scripts/hooks must use shared readHookStdin, not ad-hoc listeners."""
    subprocess.run(
        ["node", "--test", "tests/test_hook_stdin_consistency.js"],
        cwd=ROOT,
        check=True,
        timeout=30,
    )


def test_evaluate_session_run_main() -> None:
    """runMain must catch async main rejections without unhandled rejections."""
    subprocess.run(
        ["node", "--test", "tests/test_evaluate_session_run_main.js"],
        cwd=ROOT,
        check=True,
        timeout=30,
    )
