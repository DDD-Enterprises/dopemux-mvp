"""Sample code, files and throwaway git repositories for the breaker tests."""

from __future__ import annotations

import subprocess
import textwrap
from pathlib import Path

CALC = """
    def add(a, b):
        return a + b
"""
ADD_TEST = """
    from calc import add

    def test_add():
        assert add(2, 3) == 5
"""


def write(root: Path, files: dict[str, str]) -> Path:
    for name, body in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(body))
    return root


def snapshot(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


def git(repo: Path, *args: str) -> str:
    cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c"]
    cmd += ["commit.gpgsign=false", "-C", str(repo), *args]
    return subprocess.run(
        cmd, check=True, capture_output=True, text=True
    ).stdout.strip()


def commit(repo: Path, files: dict[str, str], message: str = "c") -> str:
    write(repo, files)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD")
