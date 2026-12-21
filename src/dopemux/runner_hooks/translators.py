"""Per-runner translators: one hook payload in, one ``NormalizedEvent`` out.

Tool tables hold exactly the names the W0 fixtures captured (plan row C23, packet
T04). Only a file-edit or patch tool of the runner's table gets paths, so only those
reach the red-lane guard and the edit advisories; any other tool, whatever keys its
input carries, gets none (Amendment 05 T06). Runner-specific block conventions live
in ``core.BLOCK``, not here.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any, Mapping, Optional, Tuple

from . import events
from .events import EventName, NormalizedEvent, ToolKind

TOOL_KINDS: Mapping[str, Mapping[str, ToolKind]] = {
    "claude": {"Edit": "file_edit", "Write": "file_edit", "NotebookEdit": "file_edit", "Bash": "shell"},
    "codex": {"apply_patch": "patch"},
    "grok": {
        "run_terminal_command": "shell",
        # Amendment 04 T11: Grok's own file-edit tools, named by its saved hooks page, not
        # by a captured payload (a live check is listed for J04). Grok only; no read tool.
        "search_replace": "file_edit",
        "hashline_edit": "file_edit",
        "write": "file_edit",
        "StrReplace": "file_edit",
        "Write": "file_edit",
        "EditNotebook": "file_edit",
    },
}

# Amendment 04 T12: a Grok file-edit tool names its file under a key the page does not
# fix (`path`, `target_notebook`, ...), so any top-level string value under a key that
# contains one of these words (lower-cased) is an edit path.
_GROK_PATH_KEY_WORDS = ("file", "path", "notebook")

_EVENT_ALIASES: Mapping[str, EventName] = {
    "sessionstart": "session_start",
    "pretooluse": "pre_tool",
    "pretool": "pre_tool",
    "posttooluse": "post_tool",
    "posttool": "post_tool",
    "posttoolusefailure": "post_tool_failure",
    "posttoolfailure": "post_tool_failure",
    "stop": "stop",
}

# mcp__<server>__<tool> (Claude, Codex) or <server>__<tool> (Grok); `-` or `_` inside the server part.
_MCP_NAME = re.compile(
    r"^(?:mcp__)?(?P<server>[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*)__(?P<tool>[A-Za-z0-9][A-Za-z0-9_-]*)$"
)
_MEMORY_SERVERS = ("dope-memory", "conport")

_PATCH_HEADER = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (?P<path>.+?)\s*$", re.MULTILINE)


def event_name(raw: str) -> Optional[EventName]:
    """Map a runner's event spelling (``PreToolUse``, ``pre_tool_use``, ``pre_tool``) to ours."""
    key = re.sub(r"[^a-z]", "", str(raw).lower())
    return _EVENT_ALIASES.get(key)


def patch_paths(patch_text: str) -> tuple[str, ...]:
    """Paths named by ``*** Add|Update|Delete File:`` and ``*** Move to:`` headers, in order, once each."""
    if not isinstance(patch_text, str):
        return ()
    return tuple(dict.fromkeys(m.group("path") for m in _PATCH_HEADER.finditer(patch_text)))


def memory_tool(name: str) -> Optional[Tuple[str, str]]:
    """``(server, tool)`` when ``name`` is a dope-memory or ConPort tool in any of the three shapes."""
    match = _MCP_NAME.match(name or "")
    if not match:
        return None
    server = match.group("server").replace("_", "-")
    if server not in _MEMORY_SERVERS:
        return None
    return server, match.group("tool")


def _pick(payload: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in payload and payload[key] is not None:
            return payload[key]
    return None


def _tool_kind(runner: str, tool_name: str) -> ToolKind:
    kind = TOOL_KINDS.get(runner, {}).get(tool_name)
    if kind:
        return kind
    return "mcp" if _MCP_NAME.match(tool_name or "") else "other"


def _with_grok_path_keys(paths: tuple[str, ...], tool_input: Mapping[str, Any]) -> tuple[str, ...]:
    """``paths`` plus every top-level string under a file, path or notebook key (T12), once each."""
    extra = [
        value
        for key, value in tool_input.items()
        if isinstance(key, str)
        and isinstance(value, str)
        and value
        and any(word in key.lower() for word in _GROK_PATH_KEY_WORDS)
    ]
    return tuple(dict.fromkeys([*paths, *extra]))


def translate(runner: str, event: str, payload: Mapping[str, Any]) -> NormalizedEvent:
    """Normalize one payload. Raises ``ValueError`` for an event name it does not know."""
    name = event_name(event)
    if name is None:
        raise ValueError(f"unknown hook event: {event!r}")
    raw_name = _pick(payload, "tool_name", "toolName")
    tool_name = raw_name if isinstance(raw_name, str) else ""
    raw_input = _pick(payload, "tool_input", "toolInput")
    tool_input = raw_input if isinstance(raw_input, dict) else {}
    kind = _tool_kind(runner, tool_name) if tool_name else "other"

    paths: tuple[str, ...] = ()
    command: Optional[str] = None
    if kind == "shell":
        value = tool_input.get("command")
        command = value if isinstance(value, str) else None
    elif kind == "patch":
        paths = patch_paths(tool_input.get("command"))
    elif kind == "file_edit":
        # The guard's own reader (T09), so a harmless file_path cannot hide a notebook_path.
        paths = tuple(events.hook_modules().tool_edit_paths(tool_input))
        if runner == "grok":
            paths = _with_grok_path_keys(paths, tool_input)

    session = _pick(payload, "session_id", "sessionId")
    return NormalizedEvent(
        runner=runner,
        event=name,
        tool_kind=kind,
        tool_name=tool_name,
        file_paths=paths,
        command=command,
        session_id=session if isinstance(session, str) and session else None,
    )


def shell_red_lane_mentions(command: str, root: Path) -> tuple[str, ...]:
    """Words of ``command`` that name a red-lane path; for a warning only, never a block.

    Each word that looks like a path is asked of the guard itself, so no red-lane
    rule is repeated here. Blocking on a mention would also stop reads such as
    ``rg`` and ``cat`` (plan row C17).
    """
    if not isinstance(command, str) or not command:
        return ()
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    guard = events.hook_modules().surface_guard_block
    found: list[str] = []
    for word in words:
        word = word.lstrip("<>&|;(").rstrip(";&|)")
        # A word with a control character is script text, not a path; the guard refuses
        # every such "path", which would report (and echo) any multi-line argument.
        if "/" not in word or word in found or not word.isprintable():
            continue
        if guard("Write", {"file_path": word}, Path(root)):
            found.append(word)
        if len(found) >= 16:
            break
    return tuple(found)
