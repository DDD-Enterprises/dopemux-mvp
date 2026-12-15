---
id: runner-memory-other-runners
title: Memory Identity for Grok, Command Code and Copilot (Wave 2B Operator Steps)
type: how-to
owner: '@hu3mann'
date: 2026-12-09
author: '@hu3mann'
last_review: '2026-12-09'
next_review: '2027-03-09'
prelude: Per-runner operator steps for Wave 2B memory identity on Grok, Command Code and Copilot CLI. Covers the token, the generated config, the home-directory write with a dry run first, Grok folder trust, the live check and rollback. States what is built, what is not run, that Copilot and Command Code have no hooks in 2B, and why OpenCode and AGY are out.
---
# Memory Identity for Grok, Command Code and Copilot (Wave 2B)

This guide is the per-runner companion to
[`runner-memory-identity.md`](runner-memory-identity.md) (Wave 2A). It covers the three
runners 2B releases for memory identity: Grok, Command Code and Copilot CLI. Design:
`docs/91-rfc/rfc-2026-10-31-runner-memory-parity-2b.md` (revision 2). Plan:
`claudedocs/plans/2026-11-05-runner-memory-parity-2b.md`. Evidence:
`proof/MACRO-DMX-RUNNER-MEMORY-2B-001/W0/W0_FINDINGS.md` and the amendments under
`proof/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/`.

**Nothing below has been run live.** Every live behaviour is `NOT_RUN` until you run the
step and read the result. This guide describes what is built on the branch, not what is
planned.

## What is and is not built

Built (committed on `feat/runner-memory-2b-r2`):

- A runner table with one principal and one isolation class per runner
  (`src/dopemux/auth/runners.py`): `runner:grok`, `runner:commandcode` and `runner:copilot`.
- Renderers for Grok (a managed region of `.grok/config.toml`), for Command Code's
  local-scope file and for Copilot's user file (`src/dopemux/mcp/runner_configs.py`).
- `dopemux mcp generate` with `--runner` and `--global`, behind a per-runner memory gate.
- `dopemux mcp doctor --runners`, a read-only report of each runner's installed memory
  config and each server's `/health` auth state.
- The shared hook core and a tracked Grok hook file, `.grok/hooks/dopemux.json`.
- Claude Code on the bridge: both catalogs set `claude_memory_route: bridge`, so the tracked
  `.mcp.json` runs `conport` and `dope-memory` through the bridge with no `--principal` (the
  bridge reads `CLAUDECODE` and refuses a session that carries two runner markers). A repo
  without `scripts/runner/dopemux-run.sh` keeps direct entries. Claude Code needs a
  `runner:claude` token (`dopemux auth issue runner:claude --apply`); without it, its memory
  servers refuse at start-up.

Not built or not run:

- **The tracked `.grok/config.toml` does not exist yet.** It is written by the gated
  `generate --agent-matrix --runner grok --apply` once the gate holds.
- **No live acceptance has run for any of the three runners.**

## How each runner is told apart

The bridge needs to know which runner is calling, so a runner never writes under another
runner's principal. The table comes from the W0 live captures (`W0_FINDINGS.md`).

| Runner | Principal | Class | Environment marker in its MCP child | Its own memory file |
|---|---|---|---|---|
| Grok | `runner:grok` | marker | `GROK_SESSION_ID` | `~/.grok/config.toml` (or the project `.grok/config.toml`) |
| Command Code | `runner:commandcode` | marker | `COMMANDCODE_SCRATCHPAD` | `~/.commandcode/projects/<slug>/mcp.json` |
| Copilot CLI | `runner:copilot` | marker | `COPILOT_AGENT_SESSION_ID` | `~/.copilot/mcp-config.json` |

A runner started from inside another runner carries two markers. The runner's own file
always passes `--principal`, so it still resolves. The shared `.mcp.json` entry carries no
principal, and a session with two markers there is refused rather than misattributed.

## Step 1. Issue the token

One token per runner, valid on both memory servers. Every `dopemux auth` command that
writes is a dry run until you add `--apply`. No command prints a token.

```bash
dopemux auth issue runner:grok            # dry run
dopemux auth issue runner:grok --apply
dopemux auth issue runner:commandcode --apply
dopemux auth issue runner:copilot --apply
dopemux auth list                         # principals and dates, never tokens
```

The memory servers, the 2A steps through step 9 and the sidecar rebuild must already be
done: see [`runner-memory-identity.md`](runner-memory-identity.md). `NOT_RUN`.

Rollback: `dopemux auth revoke <principal> --apply` removes the hash, the metadata and the
keychain item.

## Step 2. Generate the config (dry run first)

Every runner goes through one gate. `dopemux mcp generate` writes a runner's memory
entries only when all three checks hold (`evaluate_runner_memory_gate`,
`src/dopemux/commands/mcp_commands.py`):

1. Both servers answer `/health` with `auth_mode` `log` or `enforce`,
   `identity_required_writes` true and `auth_hash_file` `ok`; ConPort also needs
   `auth_principal_column` `ok`.
2. A keychain token exists for the runner's principal (the value is discarded unread).
3. The runner is not classed `blocked` in the runner table.

When a check fails, nothing is written and each failed check is named. The gate reads
`/health` at generation time only. The bridge's own start-up checks go further; read
[Before step 10](runner-memory-identity.md#before-step-10-what-the-bridge-checks-when-it-starts)
in the 2A guide.

### Grok: the in-repo file

```bash
dopemux mcp generate --agent-matrix --runner grok                          # dry run
dopemux mcp generate --agent-matrix --runner grok --apply --output-dir <dir>
```

`--apply` requires `--output-dir`. When the gate holds, the project `.grok/config.toml`
gets a managed region with the `conport` and `dope-memory` bridge entries, each with
`--principal runner:grok`. Grok's order, highest first, is `.grok/config.toml`,
`~/.grok/config.toml`, `~/.claude.json`, `.mcp.json`, so its own entries win over the
shared ones by name. W0B proved that for the project file with `grok mcp list --json` and
`grok inspect --json`, with no model call (`W05B/PRECEDENCE.md`: PASS).

### Global apply: Grok, Command Code and Copilot

The home-directory file is written only by `--global`, one runner at a time, and only
`--apply` writes it. Run the dry run first and read the names it prints.

```bash
dopemux mcp generate --global --runner grok                # dry run: prints the path and entry names
dopemux mcp generate --global --runner grok --apply
dopemux mcp generate --global --runner commandcode
dopemux mcp generate --global --runner commandcode --apply
dopemux mcp generate --global --runner copilot
dopemux mcp generate --global --runner copilot --apply
```

| Runner | File written |
|---|---|
| Grok | `~/.grok/config.toml` |
| Command Code | `~/.commandcode/projects/<slug>/mcp.json` |
| Copilot | `~/.copilot/mcp-config.json` |

What the writer does (`write_home_config`, `mcp_commands.py`):

- It keeps entries it does not own. Only the memory entries are set.
- It makes a backup next to the file (`<name>.backup-<timestamp>`) and replaces the file
  atomically. When nothing would change, it writes nothing.
- A file it cannot parse stops the command with nothing written.
- A gate failure stops the write and names the failed checks.
- A home-level file loads in every project, so its entries run the dopemux checkout's own
  launcher by absolute path (`dopemux-run.sh --root <checkout>`, found through
  `DOPEMUX_MVP_ROOT` or the checkout that runs the command). They work in any other project
  that ran `dopemux mcp init`, and the bridge starts that project's stopped sidecar itself.
  Without the launcher script in that checkout the writer refuses and writes nothing.

Per runner:

- **Command Code** writes a per-worktree file: `<slug>` is derived from the repo's real
  path (`@sindresorhus/slugify` 2.2.1 default rules; `commandcode_slug`, Amendment 13). A
  path with a non-ASCII character is refused, because the slug is UNKNOWN for it.
  Command Code's local scope outranking project scope is proved for the conport entry by
  `commandcode mcp get conport` (`W05B/PRECEDENCE.md`: PASS).
- **Copilot** has only its user file. `copilot mcp list` never listed `.mcp.json` or
  `.github/mcp.json` in W0, so no `.github/mcp.json` is generated, and the old
  `mcp-proxy-config.copilot.yaml` no longer exists (removed in W06). The entry shape is
  `command` and `args` only. Whether the real Copilot CLI needs a `type` or `tools` field
  is UNKNOWN until a live load.
- `--runner agy` and `--runner opencode` are refused (see below).

Rollback: restore the `.backup-<timestamp>` file the command printed. If there was no file
before, delete the file. For Grok's project file, `git checkout -- .grok/config.toml` once
it is tracked, or delete the region between its two marker lines.

## Step 3. Grok folder trust

Grok's project hook file `.grok/hooks/dopemux.json` and its project config need the folder
to be trusted in Grok. In W0, `grok inspect` reported `Project trusted: no` and still
listed the project's `.grok/config.toml` servers, so listing needs no trust. Whether tool
use or the hook file needs it was not observed. How to grant trust (the prompt or command)
was not recorded: UNKNOWN. Trust the folder in Grok the way its own prompt asks, then run
the live check.

To install or print the Grok hook block: `dopemux runner-hooks install --runner grok`
prints it; `--apply` writes it; `--global` targets the home directory instead of the
project. The command makes a `.bak` copy of an existing file.

## Step 4. Live check

Read-only first:

```bash
dopemux mcp doctor --runners               # text report
dopemux mcp doctor --runners --json
```

It reports, per runner, whether the memory entries go through the bridge with that
runner's principal, entries that bypass it, a principal in a shared file, drift from the
generator, literal secrets (by key name, never value), and each server's `/health` auth
state. It prints no value from any config file. It does **not** check Docker, container
ownership, the `.envrc` binding or the API-only variable: its text ends with a line saying
so, and `--json` carries `"bridge_startup": "NOT_CHECKED"`.

Then, per runner, the acceptance run, the same as step 10 of the 2A guide with the
runner's principal:

1. Start the runner in the checkout and confirm it lists the `conport` and `dope-memory`
   tools.
2. Make one write to each server.
3. Read the stored principal back (queries in step 10 of the 2A guide). It must be
   `runner:grok`, `runner:commandcode` or `runner:copilot`.
4. Check that `auth_unverified_calls` did not gain that runner's label.

Command Code's live session did not run in W0 (not logged in, then no credits), so its
acceptance needs credits. Without them it ships unaccepted. Copilot's MCP route and marker
were proven live in W0; its stored principal was not read back. `NOT_RUN` for all three.

Rollback: revoke the token (Step 1) and restore the config file (Step 2). Rows already
written keep their stored principal.

## Hooks: who has them in 2B

| Runner | Hooks in 2B | Why |
|---|---|---|
| Claude Code | yes, through the shared core | 11 events |
| Codex | yes, through the shared core | `.codex/hooks.json` |
| Grok | yes: `.grok/hooks/dopemux.json` | a JSON deny at exit 0 blocks in Grok |
| Command Code | **none** | W0 never ran a tool call (no login, then no credits) |
| Copilot | **none** | project hooks did not fire in a headless session; cause UNKNOWN |

Copilot and Command Code get memory identity only. No hook file or block test exists for
either. Reopening hook parity for them is a later wave.

### Codex's trust step for `.codex/hooks.json`

Codex fired the project `.codex/hooks.json` in W0 only when the project was marked trusted
and Codex's hook-trust check was bypassed. The W0 run used a config override of
`projects."<path>".trust_level="trusted"` and the flag `--dangerously-bypass-hook-trust`.
Without them the result is `NOT_RUN`. The override key form is the one W0 tried, not a
confirmed one. Treat the trust step as an operator action: mark the project trusted in
Codex and approve its hooks yourself. The bypass flag skips a Codex safety check, so it is
a test aid, not a recommended setting. Whether Codex fires a `PostToolUse` for an MCP tool
call is also open: none fired in W0.

## Runners that are out of Wave 2B

- **OpenCode** (operator, 2026-11-11). `opencode run` started home servers that the
  project file disabled, its project plugin logged nothing, and its model never called the
  MCP tool before the 180 s cap. No isolation or hook route is proven. `--runner opencode`
  is refused.
- **AGY** (operator, 2026-11-11). It has no project MCP file: the documented global file
  and plugins only, and the design's `.agents/mcp_config.json` was not read. It was
  excluded from the live session. `--runner agy` is refused.

Both stay out until a follow-up wave reopens them with new evidence.
