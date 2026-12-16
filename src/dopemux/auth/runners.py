"""Runner table: which memory principal each runner uses and how it is told apart.

Stdlib only, pure data, no I/O. Values come from the W0 findings (plan rows
C14-C19), never from a runner's docs.

Isolation, i.e. how the bridge learns which runner is calling:

* ``marker``   the runner exports an environment variable that names it.
* ``own-file`` the runner reads only its own config file, which always passes
               ``--principal``; it needs no marker (Codex scrubs its MCP child's
               environment).
* ``blocked``  no safe way to attribute the caller; the gate refuses.

Markers are exact variable names, never prefixes: ``CLAUDE_CMD`` and
``CLAUDE_CODE_OAUTH_TOKEN`` are exported to every runner on the operator's
machine and must not read as Claude Code. OpenCode and AGY are out of Wave 2B
(C14) and have no entry.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Literal, Mapping, Tuple

Isolation = Literal["marker", "own-file", "blocked"]


@dataclass(frozen=True)
class RunnerSpec:
    name: str
    principal: str
    # (env name, required value or None); the runner is present when any entry matches.
    markers: Tuple[Tuple[str, str | None], ...]
    isolation: Isolation


RUNNERS: Mapping[str, RunnerSpec] = {
    spec.name: spec
    for spec in (
        RunnerSpec("claude", "runner:claude", (("CLAUDECODE", None),), "marker"),
        RunnerSpec("codex", "runner:codex", (), "own-file"),
        RunnerSpec("grok", "runner:grok", (("GROK_SESSION_ID", None),), "marker"),
        RunnerSpec("commandcode", "runner:commandcode", (("COMMANDCODE_SCRATCHPAD", None),), "marker"),
        RunnerSpec("copilot", "runner:copilot", (("COPILOT_AGENT_SESSION_ID", None),), "marker"),
    )
}


def markers_present(env: Mapping[str, str]) -> Tuple[RunnerSpec, ...]:
    """Every runner with a marker in ``env``, in table order.

    A marker matches on its exact name; a required value, when the entry has
    one, must also be equal. A runner with no markers never matches.
    """
    found = []
    for spec in RUNNERS.values():
        for name, required in spec.markers:
            if name in env and (required is None or env[name] == required):
                found.append(spec)
                break
    return tuple(found)
