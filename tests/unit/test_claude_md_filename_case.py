"""No tracked file may be named exactly ``claude.md``.

Claude Code loads ``CLAUDE.md``. On a case-sensitive filesystem (Linux, CI) a
file named ``claude.md`` is a different file and is never loaded, so the
doctrine in it is silently ignored. macOS is case-insensitive and hides the
mistake, so this check reads the git index (``git ls-files``) and fails on any
tracked path whose final component is exactly ``claude.md``. Run it on Linux CI.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [path for path in out.split("\0") if path]


def test_no_tracked_file_named_lowercase_claude_md() -> None:
    offenders = sorted(
        path for path in _tracked_files() if Path(path).name == "claude.md"
    )
    assert not offenders, (
        "Claude Code loads CLAUDE.md; a tracked 'claude.md' is not loaded on "
        f"case-sensitive filesystems. Rename with git mv: {offenders}"
    )
