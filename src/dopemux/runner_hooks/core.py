"""Run one hook call for any runner in scope (Claude Code, Codex, Grok).

Entry points: ``run_hook`` (pure: bytes in, ``(exit, stdout, stderr)`` out) and
``main`` (``python -m dopemux.runner_hooks.core --runner NAME --event EVENT``,
which is what the generated hook files start through ``dopemux-run.sh``).

For Claude Code and Codex the red-lane block is decided here and everything else is
answered by ``dopemux.claude.native_hooks`` (workflow kernel, orchestrator hooks,
plan and skill warnings), which takes its guard warnings and advisories from here.
For Grok the whole call is answered here.

Rules this module keeps (Amendment 03, T05 and T08-T10):

* Hooks fail open. A malformed payload, a missing helper or any exception exits 0
  with no output. The only way to stop a call is a block decision.
* Every block decision is the DCP surface guard's (``surface_guard_block``). Each
  path the call names goes to it separately and any one block blocks the call. The
  core never matches red-lane paths itself and never blocks from the file's
  repo root, a path it resolved, or the hook's working directory.
* The file's repo root (``file_repo_root``) is used for advisories only.
* A runner with no entry in ``BLOCK`` is never blocked and never answered: nothing
  else is proven (plan row C16).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, List, Literal, Mapping, Optional, Sequence

from . import events, translators
from .events import NormalizedEvent

BLOCK: Mapping[str, Literal["exit2_stderr", "json_deny_exit0"]] = {
    "claude": "exit2_stderr",
    "codex": "exit2_stderr",
    "grok": "json_deny_exit0",
}

# Runners whose hook calls the native adapter answers, once the red-lane block has not fired.
_NATIVE_ADAPTER_RUNNERS = frozenset({"claude", "codex"})

# Runners whose SessionStart cannot carry context: their session advisories wait for the first tool event.
_DEFERRED_SESSION_ADVISORIES = frozenset({"grok"})
_SESSION_ADVISORY_KEY = "runner_hooks.session_advisories"
_SESSION_ADVISORY_WINDOW_S = 24 * 3600

# The runner's own MCP config, read for the health line when the file exists (else `.mcp.json`).
_OWN_MCP_CONFIG: Mapping[str, str] = {"codex": ".codex/config.toml", "grok": ".grok/config.toml"}

_NATIVE_EVENT_NAMES: Mapping[str, str] = {
    "session_start": "SessionStart",
    "pre_tool": "PreToolUse",
    "post_tool": "PostToolUse",
    "post_tool_failure": "PostToolUseFailure",
    "stop": "Stop",
}
_ACTIVITY_STATUS: Mapping[str, str] = {"pre_tool": "attempt", "post_tool": "success", "post_tool_failure": "failure"}

Result = tuple[int, str, str]
_SILENT: Result = (0, "", "")


def _block_result(runner: str, reason: str) -> Result:
    if BLOCK[runner] == "exit2_stderr":
        return 2, "", reason + "\n"
    reply = {
        "decision": "deny",
        "reason": reason,
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        },
    }
    return 0, json.dumps(reply), ""


def _context_result(event: NormalizedEvent, parts: Sequence[str]) -> Result:
    text = "\n\n".join(p for p in parts if p)
    if not text:
        return _SILENT
    body = {"hookSpecificOutput": {"hookEventName": _NATIVE_EVENT_NAMES[event.event], "additionalContext": text}}
    return 0, json.dumps(body), ""


def guard_block(event: NormalizedEvent, root: Path) -> Optional[str]:
    """The guard's block reason for the first blocked path, else None (T08, T09)."""
    guard = events.hook_modules().surface_guard_block
    for path in event.file_paths:
        reason = guard("Write", {"file_path": path}, root)
        if reason:
            return reason
    return None


def guard_warnings(event: NormalizedEvent, root: Path) -> List[str]:
    warn = events.hook_modules().surface_guard_warnings
    out: List[str] = []
    for path in event.file_paths:
        out.extend(warn("Write", {"file_path": path}, root, event.session_id))
    return out


def shell_warning(event: NormalizedEvent, root: Path) -> List[str]:
    if event.tool_kind != "shell" or not event.command:
        return []
    mentions = translators.shell_red_lane_mentions(event.command, root)
    if not mentions:
        return []
    return [
        "Warning (not a block): this command names red-lane path(s) "
        f"({', '.join(mentions)}), which edits are hard-blocked from under DCP-RED-MERGE-SEAM-0001. "
        "Do not change them through the shell."
    ]


def _own_mcp_config(runner: str, root: Path) -> Optional[Path]:
    relative = _OWN_MCP_CONFIG.get(runner)
    if relative and (root / relative).is_file():
        return root / relative
    return None


def mcp_health_line(runner: str, root: Path) -> Optional[str]:
    """The MCP health line, read from the runner's own config when it has one."""
    return events.hook_modules().emit_mcp_health(root, config_path=_own_mcp_config(runner, root))


def untracked_work_line(root: Path, session_id: Optional[str]) -> Optional[str]:
    return events.hook_modules().emit_untracked_work_advisory(root, session_id)


def _session_advisories(event: NormalizedEvent, root: Path) -> List[str]:
    health = mcp_health_line(event.runner, root)
    untracked = untracked_work_line(root, event.session_id)
    return [p for p in (health, untracked) if p]


def _first_for_session(event: NormalizedEvent, root: Path) -> bool:
    """True once per session; a broken limiter stays quiet rather than repeating."""
    try:
        from dopemux.claude.activity_ratelimit import should_emit_heartbeat

        return bool(
            should_emit_heartbeat(
                _SESSION_ADVISORY_KEY,
                session_id=event.session_id,
                project_root=root,
                cooldown_seconds=_SESSION_ADVISORY_WINDOW_S,
            )
        )
    except Exception:  # noqa: BLE001
        return False


def _capture(event: NormalizedEvent, root: Path) -> None:
    """Content-free activity ping naming the runner; never carries tool input."""
    status = _ACTIVITY_STATUS.get(event.event)
    if status is None:
        return
    try:
        from dopemux.claude import native_hooks

        native_hooks._emit_activity_event(
            hook_event_name=_NATIVE_EVENT_NAMES[event.event],
            status=status,
            tool_name=event.tool_name or None,
            session_id=event.session_id,
            project_root=root,
            runner=event.runner,
        )
    except Exception:  # noqa: BLE001
        return None


def post_tool_advisories(event: NormalizedEvent, root: Path) -> List[str]:
    """Proof-tracking and facade-denylist advisories, each read against the file's own repo (T10)."""
    mods = events.hook_modules()
    parts: List[str] = []
    for path in event.file_paths:
        absolute = path if os.path.isabs(path) else os.path.join(root, path)
        repo = mods.file_repo_root(absolute, root)
        real = os.path.realpath(absolute)
        for nudge in (mods.on_proof_write, mods.on_facade_edit):
            text = nudge(repo, real, event.session_id)
            if text:
                parts.append(text)
    return parts


def _handle(event: NormalizedEvent, root: Path) -> Result:
    if event.event == "session_start":
        if event.runner in _DEFERRED_SESSION_ADVISORIES:
            return _SILENT
        return _context_result(event, _session_advisories(event, root))

    if event.event == "pre_tool":
        _capture(event, root)
        reason = guard_block(event, root)
        if reason:
            return _block_result(event.runner, reason)
        parts = guard_warnings(event, root) + shell_warning(event, root)
        if event.runner in _DEFERRED_SESSION_ADVISORIES and _first_for_session(event, root):
            parts = _session_advisories(event, root) + parts
        return _context_result(event, parts)

    if event.event in ("post_tool", "post_tool_failure"):
        _capture(event, root)
        if event.event == "post_tool":
            return _context_result(event, post_tool_advisories(event, root))
    return _SILENT


def _run_native_adapter(runner: str, event: str, payload: Mapping[str, Any], root: Path) -> Result:
    """Claude Code and Codex: the red-lane block here, every other answer from the native adapter.

    The block comes first and needs nothing but the guard, so it holds even when the
    adapter cannot be imported.
    """
    named = payload.get("hook_event_name")
    data = dict(payload, hook_event_name=named if isinstance(named, str) and named else event)
    if translators.event_name(data["hook_event_name"]) == "pre_tool":
        normalized = translators.translate(runner, data["hook_event_name"], data)
        reason = guard_block(normalized, root)
        if reason:
            _capture(normalized, root)
            return _block_result(runner, reason)

    from dopemux.claude import native_hooks

    adapter = native_hooks.NativeHookAdapter(project_root=root, runner=runner)
    code, response = adapter.handle_event(data)
    return code, json.dumps(response) if response else "", ""


def run_hook(runner: str, event: str, stdin: bytes, root: Path) -> tuple[int, str, str]:
    """One hook call. Returns ``(exit_code, stdout, stderr)``; never raises."""
    try:
        if runner not in BLOCK:
            return _SILENT
        payload: Any = json.loads(stdin.decode("utf-8")) if stdin else None
        if not isinstance(payload, dict):
            return _SILENT
        if runner in _NATIVE_ADAPTER_RUNNERS:
            return _run_native_adapter(runner, event, payload, Path(root))
        if translators.event_name(event) is None:
            return _SILENT
        return _handle(translators.translate(runner, event, payload), Path(root))
    except Exception:  # noqa: BLE001 - fail open
        return _SILENT


def _root_from_payload(stdin: bytes) -> Path:
    try:
        payload = json.loads(stdin.decode("utf-8"))
        for key in ("cwd", "workspaceRoot"):
            value = payload.get(key) if isinstance(payload, dict) else None
            if isinstance(value, str) and value and os.path.isdir(value):
                return Path(value)
    except Exception:  # noqa: BLE001
        pass
    return Path.cwd()


def run_from_streams(runner: str, event: str) -> int:
    """Read stdin, run the hook, write its output; returns the exit code."""
    try:
        raw = sys.stdin.buffer.read()
        code, out, err = run_hook(runner, event, raw, _root_from_payload(raw))
    except Exception:  # noqa: BLE001
        return 0
    if out:
        sys.stdout.write(out)
        sys.stdout.flush()
    if err:
        sys.stderr.write(err)
        sys.stderr.flush()
    return code


def _option(argv: Sequence[str], name: str) -> str:
    for index, arg in enumerate(argv):
        if arg == name and index + 1 < len(argv):
            return argv[index + 1]
        if arg.startswith(name + "="):
            return arg[len(name) + 1 :]
    return ""


def main(argv: Optional[Sequence[str]] = None) -> int:
    """``--runner NAME --event EVENT``; missing or odd arguments exit 0 (fail open)."""
    args = list(sys.argv[1:] if argv is None else argv)
    runner, event = _option(args, "--runner"), _option(args, "--event")
    if not runner or not event:
        return 0
    return run_from_streams(runner, event)


if __name__ == "__main__":
    sys.exit(main())
