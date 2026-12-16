"""Replace a file atomically without loosening its permissions.

A runner's own settings or home config may hold credentials and be mode
``0600``. The writers here create the temporary file private (``0600``), then
give it the destination's existing permission bits (or ``0600`` for a new
file) before renaming it over the destination, so the file is never readable
by more users than before, not even for an instant.
"""

from __future__ import annotations

import contextlib
import os
import secrets
import stat
from pathlib import Path
from typing import Optional

NEW_FILE_MODE = 0o600


def existing_mode(path: Path) -> Optional[int]:
    """The permission bits of ``path``, or ``None`` when it does not exist."""
    try:
        return stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        return None


def replace_atomically(path: Path, data: bytes, *, mode: Optional[int] = None) -> None:
    """Write ``data`` to ``path`` atomically with ``mode``.

    ``mode`` defaults to the destination's current permission bits, or ``0600``
    when the destination is new. The temporary file sits next to the target,
    is fsynced before the rename, and is removed when anything fails.
    """
    path = Path(path)
    if mode is None:
        mode = existing_mode(path)
    if mode is None:
        mode = NEW_FILE_MODE
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            os.fchmod(handle.fileno(), mode)
        tmp.replace(path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        raise


def write_text_private(path: Path, text: str) -> None:
    """Atomically replace ``path`` with ``text`` (UTF-8), keeping its mode."""
    replace_atomically(path, text.encode("utf-8"))


def copy_preserving_mode(source: Path, destination: Path) -> None:
    """Copy ``source`` to ``destination`` atomically with ``source``'s permission bits."""
    source = Path(source)
    replace_atomically(Path(destination), source.read_bytes(), mode=existing_mode(source))
