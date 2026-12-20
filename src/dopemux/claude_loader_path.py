"""Resolve a project loader by its actual directory entry."""

import stat
from pathlib import Path

CLAUDE_LOADER_NAME = "CLAUDE.md"
CLAUDE_LOADER_NAMES = {CLAUDE_LOADER_NAME, "claude.md"}


def find_claude_loader(directory: Path) -> Path | None:
    """Return the sole supported spelling or fail closed on unsafe entries."""
    try:
        directory_mode = directory.lstat().st_mode
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(directory_mode):
        raise ValueError(f"Claude configuration path is not a real directory: {directory}")

    loaders = [entry for entry in directory.iterdir() if entry.name in CLAUDE_LOADER_NAMES]
    if len(loaders) > 1:
        raise ValueError(f"Competing Claude loaders in {directory}: CLAUDE.md and claude.md")
    if not loaders:
        return None
    loader = loaders[0]
    if not stat.S_ISREG(loader.lstat().st_mode):
        raise ValueError(f"Claude loader is not a regular file: {loader}")
    return loader
