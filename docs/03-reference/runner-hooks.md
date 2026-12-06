---
id: runner-hooks
title: Runner-Neutral Hooks and Runner Memory Identity (Wave 2B, Hooks Track)
type: reference
owner: '@hu3mann'
author: '@hu3mann'
date: '2026-12-06'
last_review: '2026-12-06'
next_review: '2027-03-06'
prelude: 'What the Wave 2B hooks track built: one hook core for Claude Code, Codex and Grok, the launcher that starts it, the runner table and bridge principal rules it shares with the memory work, how each runner is blocked, and what has not been run live. Read it before changing a hook file, the launcher or the red-lane guard wiring.'
---
# Runner-Neutral Hooks and Runner Memory Identity (Wave 2B, hooks track)

Wave 2B (`MACRO-DMX-RUNNER-MEMORY-2B-001-R2`) gives each runner in scope a memory identity and,
for three of them, hooks. This page describes what the hooks track (workstreams W03, W04, W09
and W10) built. The memory track (W05 to W08) is not built; see [Not built](#not-built).

Nothing here has been run in a live Claude Code, Codex or Grok session. Every statement about
runner behaviour is from code and tests, or from the saved runner documentation named in the
evidence files. Live behaviour is `NOT_RUN` until the operator checks it (J04).

## Scope

| Runner | Memory identity | Hooks |
|---|---|---|
| Claude Code | yes (`runner:claude`, marker `CLAUDECODE`) | yes |
| Codex | yes (`runner:codex`, own config file) | yes |
| Grok | yes (`runner:grok`, marker `GROK_SESSION_ID`) | yes |
| Copilot CLI | yes (`runner:copilot`, marker `COPILOT_AGENT_SESSION_ID`) | no |
| Command Code | yes (`runner:commandcode`, marker `COMMANDCODE_SCRATCHPAD`) | no |
| OpenCode, AGY | out of scope | out of scope |

The table is data in `src/dopemux/auth/runners.py`. Markers are exact variable names, never
prefixes: `CLAUDE_CMD` and `CLAUDE_CODE_OAUTH_TOKEN` are exported to every runner on the
operator's machine and must not read as Claude Code.

## How a hook call runs

```
runner hook file  ->  scripts/runner/dopemux-run.sh --fail-open --
                      -m dopemux.runner_hooks.core --runner NAME --event EVENT
```

| Runner | Hook file | Written by |
|---|---|---|
| Claude Code | `.claude/settings.json` | tracked; `dopemux runner-hooks install --runner claude` |
| Codex | `.codex/hooks.json` | tracked; `dopemux runner-hooks install --runner codex` |
| Grok | `.grok/hooks/dopemux.json` | tracked; `dopemux runner-hooks install --runner grok` |

* `dopemux runner-hooks install --runner R` prints a runner's hook block. `--apply` writes it.
  `--global` targets the file under the home directory. In a checkout that carries
  `scripts/runner/dopemux-run.sh` the commands start the launcher; anywhere else, and with
  `--global`, they name the running interpreter and carry `PYTHONSAFEPATH=1` themselves.
* `dopemux runner-hooks run --runner R --event E` is the same entry point from the CLI.
* `dopemux native-hooks register` stays. It writes nothing when the core hooks are present.

### The launcher

`scripts/runner/dopemux-run.sh` looks for `$ROOT/.venv/bin/python`, then the `.venv` of the main
checkout with `PYTHONPATH=$ROOT/src` first (what a linked worktree without a venv needs). It
never uses `python` or `python3` from `PATH`: that may be an interpreter without dopemux.

* `--fail-open` (hooks): with no interpreter found it exits 0 and prints nothing.
* `--fail-closed` (the memory bridge): with no interpreter found it exits 2 with a message
  naming the fix (`uv sync`). The bridge must never run without its identity.
* A malformed call exits 64.
* It exports `PYTHONSAFEPATH=1` before it starts Python (see [The shadowing defect](#the-shadowing-defect)).

There is no installed-`dopemux` or `python3` fallback for hooks. Without a usable `.venv` a hook
exits 0 silently, and the guard is off for that call.

## What a hook does

The core is `src/dopemux/runner_hooks/` (`core.py`, `events.py`, `translators.py`). It reads one
payload on stdin, normalizes it per runner, and answers in the runner's own convention.

Rules the core keeps:

1. **Hooks fail open.** A malformed payload, a missing helper or any exception exits 0 with no
   output. The only way to stop a call is a block decision.
2. **Every block is the DCP surface guard's.** The core never matches red-lane paths itself. Each
   path a call names goes to `surface_guard_block` separately, and any one block blocks the call.
   It never blocks from the file's repo root, from a path it resolved itself, or from the hook's
   working directory.
3. **Only edits reach the guard.** Only the `file_edit` and `patch` tool kinds carry file paths.
   Reads do not. A shell command that names a red-lane path gets a warning, not a block.
4. **A runner with no entry in the block table is never blocked and never answered.**

### How each runner is blocked

| Runner | Block |
|---|---|
| Claude Code | exit 2, the reason on stderr |
| Codex | exit 2, the reason on stderr |
| Grok | exit 0 with a JSON `deny` reply on stdout |

Exit 2 with the reason on stderr blocks in Claude Code and Codex; the JSON deny at exit 0 blocks
Grok only. Claude Code and Codex are answered by the native adapter
(`dopemux.claude.native_hooks`) for everything else (workflow kernel, orchestrator hooks, plan and
skill warnings) once the red-lane block has not fired. The block comes first and needs nothing but
the guard, so it holds even when the adapter cannot be imported. Other adapter denies keep their
JSON form.

### Grok's edit tools

Grok's own edit tools reach the guard (Amendment 04). The tool names and input keys come from a
saved documentation page. The input key of `search_replace` is `UNKNOWN`.

### Session advisories

Codex reads its MCP health from `.codex/config.toml` and Grok from `.grok/config.toml`; Claude Code
reads `.mcp.json`. Grok's `SessionStart` cannot carry context, so its session advisories wait for
the first tool event. The health snapshot is cached on its resolved endpoints and on the file it
was read from, so one runner's line is never served to another.

## The shadowing defect

`python -m dopemux.runner_hooks.core` puts the current directory first on `sys.path`. Started from
a directory that holds a `dopemux` folder (for example `tests/`), it imported that folder instead
of the package, exited 1, and the guard was silently off. Fixed in two places:

* the launcher exports `PYTHONSAFEPATH=1`;
* the pinned command that `runner-hooks install` writes carries `PYTHONSAFEPATH=1` as a prefix.

`python -P` is not used: it exits 2 on Python 3.9, and exit 2 blocks every tool call. A regression
test starts the real hook command from a directory that holds a `dopemux` folder, for all three
runners, each beside a clean-directory control that must block. It skips when no `.venv` exists,
so whether CI runs it is `UNKNOWN`. Because the launcher exports the variable, every Python process
it starts inherits it, including the memory bridge.

## Memory identity (W03, W04)

The memory bridge (`src/dopemux/mcp/http_stdio_bridge.py`) resolves which principal it speaks for
from the runner markers in its environment and an optional `--principal`:

| Markers present | `--principal` | Result |
|---|---|---|
| none | given | that principal (Wave 2A behaviour) |
| none | absent | refuse |
| one | absent, or the same as the marker | the marker's principal |
| one | different | refuse |
| two or more | one of them | that principal (a runner started from another) |
| two or more | not one of them, or absent | refuse |

Every doubtful case refuses: a refusal costs a runner its memory until fixed, while a row stored
under the wrong principal cannot be undone. A refusal answers the first JSON-RPC request with an
error and exits 2. Codex scrubs its MCP child's environment, so its own config entry always passes
`--principal runner:codex`. The launcher supports `--fail-closed` for the bridge (W04); the config
entries that start the bridge through it are W05 and are not built.

## Evidence

All under `proof/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/`:

* `W03_RETURN.md`, `W04_RETURN.md`, `W09_RETURN.md`, `W10_RETURN.md`
* `AMENDMENT_01.md` to `AMENDMENT_06.md` (06 is the shadowing fix)
* `package/` (the issued macro and task packets) and `PACKAGE_MOVE.md` (why it sits under `proof/`)
* tests: `tests/unit/runner_memory_2b/` (golden files under `golden/claude/` and `golden/codex/`)

No audit has run. One independent audit is planned for the whole macro (J04).

## Not built

* The memory track, W05 to W08: per-runner bridge config entries (`runner_configs.py`, W05, with
  W05B recording which config file Grok and Command Code really read), the Copilot user config
  (W06), `generate --runner/--global` home-config writing (W07), and per-runner doctor checks
  (W08). It waits on the operator's Wave 2A steps and a passing live Codex check (J02):
  [`runner-memory-identity.md`](../02-how-to/runner-memory-identity.md).
* Live checks of all three runners on the new commands, including whether Codex asks to trust
  `.codex/hooks.json` again, and whether Grok also loads `.claude/settings.json` hooks (a Grok
  payload would then reach the core as `--runner claude`).
* Hooks for Copilot CLI and Command Code (identity only, by operator scope).

## Known open items

* `search_replace` input key for Grok: `UNKNOWN`.
* The health probe reads `[mcp_servers.<name>]` tables from the Codex and Grok TOML files; that
  shape is an assumption, not live-verified.
* The shadowing regression test skips without a `.venv`.
* `tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet`
  is a known failure of the catalog guard.
