"""Export, copy and digest source trees. Never mutates a repository."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import Iterator

DEFAULT_EXCLUDES = (
    "proof",
    "extraction",
    "out",
    "docs/archive",
    "audit_inputs",
    "claudedocs",
    "reports",
    "node_modules",
)
_IGNORED = (".git", "__pycache__")


class BreakerError(Exception):
    """Usage or environment error: the judge could not run at all."""


def _git(repo: Path, *args: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise BreakerError(f"git {args[0]} failed: {detail.strip()}") from exc
    return done.stdout.strip()


def resolve_sha(repo: Path, rev: str) -> str:
    return _git(repo, "rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}")


def _excluded(name: str, exclude: tuple[str, ...]) -> bool:
    padded = f"/{name}/"
    return any(
        padded.startswith(f"/{item}/")
        or (item == "node_modules" and f"/{item}/" in padded)
        for item in exclude
    )


def materialize(
    repo: Path, sha: str, dest: Path, exclude: tuple[str, ...] = DEFAULT_EXCLUDES
) -> Path:
    """Export commit ``sha`` of ``repo`` into the new or empty directory ``dest``."""
    commit = resolve_sha(repo, sha)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        raise BreakerError(f"destination is not empty: {dest}")

    def keep(member: tarfile.TarInfo, path: str) -> tarfile.TarInfo | None:
        if _excluded(member.name, exclude):
            return None
        try:
            return tarfile.data_filter(member, path)
        except tarfile.FilterError:
            return None  # links pointing outside the export are dropped

    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "tree.tar"
        _git(repo, "archive", "--format=tar", f"--output={archive}", commit)
        with tarfile.open(archive) as tar:
            tar.extractall(dest, filter=keep)
    return dest


def working_copy(tree: Path, dest: Path) -> Path:
    """Copy ``tree`` so test runs never touch the caller's directory."""
    if not Path(tree).is_dir():
        raise BreakerError(f"not a directory: {tree}")
    shutil.copytree(tree, dest, symlinks=True, ignore=shutil.ignore_patterns(*_IGNORED))
    return dest


def _files(tree: Path) -> Iterator[Path]:
    for root, dirs, names in os.walk(tree):
        dirs[:] = sorted(d for d in dirs if d not in _IGNORED)
        links = [d for d in dirs if Path(root, d).is_symlink()]
        for name in sorted(names + links):
            yield Path(root, name)


def tree_digest(tree: Path) -> str:
    digest = hashlib.sha256()
    for path in _files(tree):
        if path.is_symlink():
            data = os.readlink(path).encode()
        elif path.is_file():
            data = path.read_bytes()
        else:
            continue
        digest.update(path.relative_to(tree).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(data).digest())
    return digest.hexdigest()
