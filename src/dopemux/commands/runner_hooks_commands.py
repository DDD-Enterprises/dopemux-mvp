"""``dopemux runner-hooks``: the runner-neutral hook entry point (plan Task 9)."""

from __future__ import annotations

import sys

import click

from ..runner_hooks import core


@click.group("runner-hooks")
def runner_hooks() -> None:
    """Runner-neutral hooks for Claude Code, Codex and Grok."""


@runner_hooks.command("run")
@click.option("--runner", default="", help="Runner name: claude, codex or grok.")
@click.option("--event", default="", help="Hook event name, e.g. PreToolUse.")
def run_cmd(runner: str, event: str) -> None:
    """Read one hook payload on stdin and answer in the runner's convention.

    Fails open: a missing option, bad payload or internal error exits 0 with no
    output. Only a red-lane block exits 2 (Claude Code, Codex) or replies with a
    JSON deny at exit 0 (Grok).
    """
    if not runner or not event:
        sys.exit(0)
    sys.exit(core.run_from_streams(runner, event))
