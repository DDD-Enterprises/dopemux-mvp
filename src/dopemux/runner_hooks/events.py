"""Normalized hook events and the loader for the ``.claude/hooks`` helper modules.

The helper modules (the DCP surface guard, the MCP health probe, the proof and
denylist nudges, the untracked-work probe) live outside the package, so they are
loaded the way ``dopemux.claude.native_hooks`` loads them: by putting the hooks
directory on ``sys.path``. Each one that cannot be imported is replaced by a
no-op, so a missing helper makes the core quieter, never louder (fail open).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, List, Literal, Optional

EventName = Literal["session_start", "pre_tool", "post_tool", "post_tool_failure", "stop"]
ToolKind = Literal["file_edit", "patch", "shell", "mcp", "read", "other"]


@dataclass(frozen=True)
class NormalizedEvent:
    runner: str
    event: EventName
    tool_kind: ToolKind
    tool_name: str
    file_paths: tuple[str, ...]
    command: str | None
    session_id: str | None


@dataclass(frozen=True)
class HookModules:
    """The helper functions the core calls; every field is replaceable in tests."""

    tool_edit_paths: Callable[[dict], List[str]]
    surface_guard_block: Callable[[str, dict, Path], Optional[str]]
    surface_guard_warnings: Callable[..., List[str]]
    file_repo_root: Callable[[str, Path], Path]
    emit_mcp_health: Callable[..., Optional[str]]
    emit_untracked_work_advisory: Callable[..., Optional[str]]
    on_proof_write: Callable[..., Optional[str]]
    on_facade_edit: Callable[..., Optional[str]]


# The checkout this file belongs to: src/dopemux/runner_hooks/events.py -> parents[3].
_OWN_CHECKOUT = Path(__file__).resolve().parents[3]

_cached: Optional[HookModules] = None


def _import(module: str, name: str, fallback: Any) -> Any:
    try:
        return getattr(__import__(module, fromlist=[name]), name)
    except Exception:  # noqa: BLE001 - a missing helper must never break a hook
        return fallback


def hook_modules() -> HookModules:
    """Load the helper functions once (stubs for any that cannot be imported)."""
    global _cached
    if _cached is not None:
        return _cached
    hooks_dir = _OWN_CHECKOUT / ".claude" / "hooks"
    if hooks_dir.is_dir() and str(hooks_dir) not in sys.path:
        sys.path.insert(0, str(hooks_dir))
    _cached = HookModules(
        tool_edit_paths=_import("dcp_surface_guard", "tool_edit_paths", lambda _inp: []),
        surface_guard_block=_import("dcp_surface_guard", "surface_guard_block", lambda _t, _i, _r: None),
        surface_guard_warnings=_import("dcp_surface_guard", "surface_guard_warnings", lambda *_a, **_k: []),
        file_repo_root=_import("dcp_surface_guard", "file_repo_root", lambda _p, fallback: Path(fallback)),
        emit_mcp_health=_import("mcp_health_probe", "emit_mcp_health", lambda *_a, **_k: None),
        emit_untracked_work_advisory=_import("untracked_work_probe", "emit_untracked_work_advisory", lambda *_a, **_k: None),
        on_proof_write=_import("proof_tracking_guard", "on_proof_write", lambda *_a, **_k: None),
        on_facade_edit=_import("dcp_denylist_nudge", "on_facade_edit", lambda *_a, **_k: None),
    )
    return _cached
