"""Generated hook files and their parity check (plan Task 9).

Only Grok's file is rendered here. Claude Code's and Codex's live hook files are
Task 10's, and Copilot, Command Code, OpenCode and AGY get none (plan rows C14,
C15). Every command goes through ``scripts/runner/dopemux-run.sh --fail-open``:
never bare ``dopemux``, never ``python`` from PATH. When the launcher is not in
the checkout the command exits 0 silently.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping, Tuple

HOOK_FILE: Mapping[str, str] = {"grok": ".grok/hooks/dopemux.json"}
HOOK_EVENTS: Mapping[str, Tuple[str, ...]] = {
    "grok": ("SessionStart", "PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop"),
}

_LAUNCHER = "scripts/runner/dopemux-run.sh"


def _hook_command(runner: str, event: str) -> str:
    return (
        'ROOT=$(git rev-parse --show-toplevel 2>/dev/null); '
        f'[ -x "$ROOT/{_LAUNCHER}" ] || exit 0; '
        f'exec "$ROOT/{_LAUNCHER}" --fail-open -- '
        f"-m dopemux.runner_hooks.core --runner {runner} --event {event}"
    )


def render_runner_hook_file(runner: str) -> str:
    """The exact text of ``runner``'s generated hook file; ``ValueError`` for a runner without one."""
    if runner not in HOOK_FILE:
        raise ValueError(f"no hook file is rendered for runner {runner!r}")
    hooks = {
        event: [{"hooks": [{"type": "command", "command": _hook_command(runner, event)}]}]
        for event in HOOK_EVENTS[runner]
    }
    return json.dumps({"hooks": hooks}, indent=2) + "\n"


def runner_hook_file_in_parity(runner: str, repo_root: Path) -> bool:
    """True when the tracked file under ``repo_root`` equals the rendered text."""
    target = Path(repo_root) / HOOK_FILE[runner]
    try:
        return target.read_text() == render_runner_hook_file(runner)
    except OSError:
        return False
