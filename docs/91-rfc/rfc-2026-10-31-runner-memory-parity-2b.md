---
id: rfc-2026-10-31-runner-memory-parity-2b
title: Runner Memory Parity, Wave 2B - The Other Five Runners on the Memory Spine
type: rfc
status: accepted
author: claude-code
date: '2026-10-31'
created: 2026-10-31
updated: 2026-12-09
last_review: '2026-10-31'
next_review: '2027-01-29'
owner: '@hu3mann'
derived_from:
- docs/91-rfc/rfc-2026-10-30-runner-memory-parity-2a.md (revision 2, sha256 c83aea50…; section 2 defines the 2B scope)
- docs/90-adr/adr-mcpint-002-agent-exposure-and-read-plane.md
- docs/90-adr/adr-mcpint-003-implicit-context-channels.md (implicit context stays Claude-only until another runner has a hook runtime)
prelude: Wave 2B design. Gives Grok, AGY, Command Code, OpenCode and Copilot CLI the same verified memory access Codex and Claude Code get in 2A, through 2A's stdio bridge, per-runner config files that keep each runner's identity out of files other runners read, an installed-config doctor, and hook parity through one shared hook core.
summary: Wave 2B extends 2A's per-runner identity to five more runners. Every runner reaches dope-memory and ConPort through 2A's stdio bridge with its own principal. Renderers write per-runner files, a doctor reads what each runner actually has installed, and one hook core serves every runner through thin translators. The read-only facade stays ChatGPT's.
---
# Runner Memory Parity, Wave 2B

Status: **approved by the operator on 2026-10-31** ("Approve 2B design"; the approved text is commit `4f153b947`, sha256 `15a981d8…`, plus this status change). Nothing is built yet: the plan waits for 2A's W03, W04 and W07 (section 8). It builds on Wave 2A revision 2 (`feat/runner-memory-2a`), which is part-built: W09, W01, W02 and W06 are committed, and W03, W04, W05, W07 and W08 wait on the keychain test. Facts are from that branch at `f0a3242d6` and from three read-only research passes on 2026-10-31 (repo generator and doctor; facade and hooks; each runner's published docs). Runner-doc facts carry the source page in the research notes, read on 2026-10-31; most pages show no version.

## Revision 2 (2026-12-09): corrections folded in

Revision 1 is the text below, with the sections this revision changes marked in place. The
plan `claudedocs/plans/2026-11-05-runner-memory-parity-2b.md` (revision 2, sha256
`7479fa61…`) holds rows C1-C25 and is the build authority; this section folds each row into
the design. Where this section and a body section disagree, this section wins.

**Scope as decided and built.** Claude Code, Codex and Grok get memory identity and hooks.
Copilot CLI and Command Code get memory identity only. OpenCode and AGY are out of Wave 2B
(operator, 2026-11-11; C14, C15). The body's "five runners" reads as "Grok, Command Code and
Copilot" new in 2B. Revision 1 was approved on 2026-11-05 including C1-C6; the operator
approved C17 and C18 on 2026-11-12; C14 and C15 are the operator's rulings of 2026-11-11.
Rows C7-C13, C16 and C19-C25 are interface facts or W0 findings.

| Row | Revision 1 said | Revision 2 says |
|---|---|---|
| C1 | The gate needs both servers in `enforce` | The gate accepts `log` or `enforce` (`_GATE_ACCEPTED_AUTH_MODES`); `enforce` stays out of scope. Since Amendment 08 it also needs `auth_hash_file` `ok` on both servers |
| C2 | 2A already put `runner:claude` in `.mcp.json` | It did not. `.mcp.json` has direct entries and no principal. Claude Code's move to the bridge is its own last, one-commit change; the catalog key `claude_memory_route` (`direct` or `bridge`) exists and is `direct` |
| C3 | Rule 3 lets `runner:claude` stay in `.mcp.json` | A shared file never carries a principal. A runner with neither a marker nor its own file is refused by the bridge, not misattributed |
| C4 | Markers only | A nested-launch rule: two markers refuse unless `--principal` names one of them |
| C5 | Only hooks get an interpreter shim | One launcher, `scripts/runner/dopemux-run.sh`, for both: fail-closed for the bridge, fail-open for hooks |
| C6 | Build starts after 2A's W03, W04, W07 | Added gate J02: 2A's live Codex acceptance passes before the memory renderers and Claude's move |
| C7 | Catalog rows gain a `bridge` exposure | Routing is code-side (`MEMORY_BRIDGE_SERVERS`); no such catalog value |
| C8 | `generate --global --runner` reuses 2A's path | Built new (W07): `generate --runner` and `--global`, with `_backup_path` and an atomic write |
| C9 | The doctor adds what 2A's lacks | 2A added nothing; the whole report is new (`dopemux mcp doctor --runners`) |
| C10 | Hook core in `src/dopemux/hooks/`, command `dopemux hooks run` | `src/dopemux/runner_hooks/` and `dopemux runner-hooks run`; the old name was taken |
| C11 | Tracked `.grok/` files | `.gitignore` ignored `.grok/`; the rule became `.grok/*` with negations for the generated files |
| C12 | The guard reads `file_path` | Confirmed, so `NotebookEdit` (`notebook_path`) was unguarded; fixed ahead of 2B by PR 1513 on `main` (Task 0) |
| C13 | The gate is 2A's generator gate | The real gate is `evaluate_codex_memory_gate`; it was generalised to `evaluate_runner_memory_gate` |
| C14 | Five new runners | OpenCode and AGY are out; their W0 findings are in the how-to |
| C15 | Hook core for all five | Copilot and Command Code get memory identity only, no hook file |
| C16 | One deny convention | Per runner: exit 2 with the reason on stderr blocks Claude Code and Codex; a JSON deny at exit 0 blocks Grok |
| C17 | The guard reads the edit path from the payload | No runner edited through `file_path`. Translators read paths from `apply_patch` headers; a shell command naming a red-lane path gets a warning only |
| C18 | `marker` runners omit `--principal` | A runner's own file always passes `--principal`; only the shared `.mcp.json` entry omits it |
| C19 | Marker names come from W0 | `CLAUDECODE`, `GROK_SESSION_ID`, `COMMANDCODE_SCRATCHPAD`, `COPILOT_AGENT_SESSION_ID`; Codex has none |
| C20 | One switch stops Grok importing Claude's files | The switch leaves `.mcp.json` loaded. Grok's own `.grok/config.toml` entries outrank it by name; proved in W05B |
| C21 | Copilot gets a generated `.github/mcp.json` | Copilot's entry goes in `~/.copilot/mcp-config.json` only; no `.github/mcp.json` is generated, and the proxy YAML was removed |
| C22 | Command Code's slug is unknown | The slug is `@sindresorhus/slugify` 2.2.1 of the real path (Amendment 13 replaced the plan's per-character rule); non-ASCII paths are refused |
| C23 | MCP tool names are the same everywhere | Three shapes (`mcp__a-b__t`, `mcp__a_b__t`, `a-b__t`); translators match all three |
| C24 | Codex moves onto the core only if its hooks fire | `.codex/hooks.json` fired with the project trusted and hook trust bypassed; Codex moves, and the how-to names the trust step |
| C25 | Task 5 creates the tracked `.grok/config.toml` | The render and the parity check exist; the gated `generate --agent-matrix --apply` writes the file once the gate holds |

**Facade (section 5.5), as built.** The facade server registers 6 tools. Its consumer is
ChatGPT. It is not wired to any CLI runner. The catalog entry says so.

**Hooks (section 5.6), corrected.** `dopemux native-hooks register` is not replaced in
Wave 2B. It stays, and it registers nothing when the shared-core hooks are already present
(operator-accepted ruling J2, Amendment 06). The words "replaces `native-hooks register`"
in section 5.6 and in the W6b row below are withdrawn.

**Documentation.** The per-runner steps are in `docs/02-how-to/runner-memory-other-runners.md`.
ADR-MCPINT-002 and ADR-MCPINT-003 carry proposed amendment drafts, status proposed.

## 0. What the operator decided

- 2026-10-30, for the whole Runner Memory Parity line: "make sure we are building for all cli and desktop runners. claude code is the primary target, but codex is the main implementer and grok, agy, cmd code, and opencode (as well as copilot cli) get a fair bit of use too". Identity strength: "Require verified identity".
- 2026-10-31, approving 2A revision 2, which fixed the 2B scope (2A section 2): "renderers for Grok, AGY and Command Code; OpenCode and Copilot renderer fixes; the installed-config doctor; the DCP read-only facade; hook parity".
- 2026-10-31, starting this design: "back to designing next wave", then "cnt" when asked whether to answer scoping questions first.
- 2026-10-31, after the builder check:
  - Hook payloads: "Capture live (Recommended)". W0 runs one short live session per runner with a logging hook, a few model calls each.
  - Partial release: "Yes, ship the rest (Recommended)". A runner that can't meet 5.3 stays preview-only and goes to a follow-up; the others ship.

Every other decision here is the supervisor's call and is open to change.

## 1. Why

After 2A, Codex and Claude Code write to dope-memory and ConPort under their own verified principals. The other five runners get nothing:

- **No config for three of them.** The catalog's `agents:` matrix knows `claude`, `codex`, `opencode`, `gemini`, `copilot` and `chatgpt` (`mcp_catalog.yaml:205-211`). There is no renderer, catalog key or template for Grok, AGY or Command Code.
- **Broken config for two.**
  - OpenCode renders only `pal-stdio`: its memory rows are `read-plane` and pass through a read-safe filter (`fleet_catalog.py:74`). Its renderer also reads `url` only, never `url_template`, so per-worktree servers can't render (`fleet_catalog.py:477-481`).
  - Copilot's output, `mcp-proxy-config.copilot.yaml`, is a proxy file nothing in the repo consumes. It emits write-capable ConPort, dope-memory and task-orchestrator entries without the read-safe check (`fleet_catalog.py:595-615`), against the ADR table (ADR-MCPINT-002:124). It also leaves `${CONPORT_MCP_PORT:-3005}`-style templates unexpanded.
- **No view of what is installed.** `dopemux mcp doctor` reads only the target repo and `~/.claude.json` (`doctor.py:961-1065`). No command reads any other runner's installed config.
- **Hooks for two runners only.** Claude Code registers 11 events (`.claude/settings.json`) and Codex 10 (`.codex/hooks.json`), all running `native_hooks.py`. Nothing in the repo proves Codex fires them. Grok, AGY, Command Code, OpenCode and Copilot have no hook wiring.
- **The red-lane guard sees only Claude tool names.** `surface_guard_block` matches `Edit`, `Write` and `NotebookEdit` with `tool_input.file_path` (`dcp_surface_guard.py:132-136`). It also resolves paths against the hook's working directory (`native_hooks.py:275`), so it fails open for any path outside that root. Other runners' file edits are not guarded.

## 2. What the runners support (published docs, read 2026-10-31)

| Runner | MCP config, project / user | HTTP header from env | Hooks | Context injection at session start | Reads project `.mcp.json` |
|---|---|---|---|---|---|
| Grok | `.grok/config.toml` / `~/.grok/config.toml` (TOML `[mcp_servers.*]`) | yes (`${VAR}`, `bearer_token_file`) | 15 events, JSON in `.grok/hooks/*.json` (project needs folder trust) | no (only on tool events) | yes, as a compatibility source below `config.toml`; can be switched off |
| AGY | `.agents/mcp_config.json` / `~/.gemini/config/mcp_config.json` | no (literal only; env expansion undocumented) | 6 events, `.agents/hooks.json` | yes (`injectSteps`) | not listed |
| Command Code | `.mcp.json` (its project scope) / `~/.commandcode/mcp.json`; local scope `~/.commandcode/projects/<slug>/mcp.json` overrides both | yes (`${VAR}`) | 4 events, `.commandcode/settings.json` | yes | yes, it is its project scope |
| OpenCode | `opencode.jsonc` / `~/.config/opencode/opencode.json` | yes (`{env:VAR}`) | JS plugins (`.opencode/plugins/`), not JSON hooks | not documented | not listed |
| Copilot CLI | `.mcp.json` or `.github/mcp.json` / `~/.copilot/mcp-config.json` | undocumented | 14 events, `.github/hooks/*.json` | yes (`additionalContext`) | yes |

Codex and Claude Code are the 2A baseline.

## 3. Goals

| ID | Goal | Done when |
|---|---|---|
| G1 | Every runner writes memory as itself. | Each of the five runners is either released or blocked with a reason. Released: a live session reads and writes dope-memory and ConPort, and the stored principal is `runner:grok`, `runner:agy`, `runner:commandcode`, `runner:opencode` or `runner:copilot` respectively. Blocked: preview-only, with the W0 finding that blocks it, listed for a follow-up (operator ruling). |
| G2 | No runner can write under another runner's principal by reading a shared file. | No runner is released while it would load an entry that carries another runner's principal (5.3). Where runners set a unique environment marker, shared files carry no principal at all, and the bridge refuses a principal that disagrees with the marker. Tests cover each shared file in section 2. |
| G3 | Config comes from the generator, with 2A's gate. | `dopemux mcp generate` renders each runner's files. Write-capable memory entries are emitted only when 2A's gate holds for that runner's principal; otherwise preview only, naming the failed check. |
| G4 | The operator can see what each runner actually has. | A doctor reads each runner's installed project and user config read-only and reports drift from the generator, entries that bypass the bridge, shared-file principals, stale `:7890` entries, and literal secrets (by key name, never value). |
| G5 | Every runner gets the shared hook features its hook system can carry. | One hook core serves all runners through per-runner translators. Capture, the red-lane guard and the session-start advisories behave the same on every runner that supports the event (5.6). |
| G6 | The red-lane guard covers every runner's file edits. | The guard maps each runner's edit tools and path field, and resolves paths from the file, not the working directory. Tests cover each runner and the fail-open case. |
| G7 | Docs and ADRs match. | Per-runner how-to; ADR-MCPINT-002 and ADR-MCPINT-003 amendment drafts; the facade's tool count and consumer corrected; `.claude/CLAUDE.md`'s Stop-hook claim corrected. |

## 4. Non-goals

- The task orchestrator and everything 2C owns, including the orchestrator hooks (context replay, subagent protocol, actor attribution).
- Wiring the DCP read-only facade into CLI runners (5.5).
- New hook behaviour no runner has today: a session-start memory recap, a stop-time context save, memory write-back. Claude Code has none of them either (`native_hooks.py:616-668`). The Memory Bridge mod (PR #1483) may cover a recap; a later wave decides.
- The workflow kernel's gates and Claude-only features (plan-mode and skill warnings).
- Gemini CLI as a client. It is not in the operator's runner list; its catalog key stays as it is.
- Remote or multi-host use, and Windows.

## 5. Decisions

### 5.1 Identity

- New principals: `runner:grok`, `runner:agy`, `runner:commandcode`, `runner:opencode`, `runner:copilot`. They fit the existing principal pattern (`^(runner|internal):…`). Tokens are issued with 2A's `dopemux auth issue <principal> --apply`, one per runner, valid on both memory servers.
- Nothing changes on the servers. 2A already accepts any principal in the hash file.

### 5.2 One route: 2A's stdio bridge

Every runner reaches the memory servers through 2A's stdio bridge (`src/dopemux/mcp/http_stdio_bridge.py`), which reads the principal's token from the keychain and sends it as a bearer header. Direct HTTP with an env-sourced header is not used, even for runners that support it (Grok, Command Code, OpenCode):

- AGY cannot take a header from the environment, and Copilot's support is undocumented. One route keeps all five identical.
- A token in an environment variable is visible to every child process of the runner. The bridge keeps it in the keychain.
- The bridge resolves ports at run time from the worktree's `.envrc.dopemux-mcp`, which it finds by walking up from its working directory to the git top-level. So a rendered entry is the same in every worktree and can be a tracked file. This also removes the Codex renderer's skip of per-worktree servers (`fleet_catalog.py:263`) for bridge entries.
- This needs the runner to start its MCP servers inside the project. W0 records the working directory each runner gives its MCP children, for project and user entries. A runner that starts them elsewhere gets an untracked per-worktree entry with an explicit project path instead (supervisor's call).

### 5.3 Keeping each runner's principal out of shared files

Project `.mcp.json` is read by Claude Code, Command Code (its project scope), Grok (compatibility source) and Copilot. `~/.claude.json` is read by Claude Code and Grok. 2A renders Claude Code's bridge entry, with `runner:claude`, into `.mcp.json`. Without a fix, Command Code, Grok and Copilot in the same worktree would write as Claude. This already applies to 2A (section 9).

Rules, in order (supervisor's call):

1. **Principal from the runner, not the file.** W0 records which environment marker each runner sets in the MCP server processes it starts. For a runner with a marker unique to it, the bridge takes the principal from that marker, and the rendered entry carries no principal. A principal-free entry in a shared file is then safe: Claude Code, Command Code, Grok and Copilot can all read the same `.mcp.json` line and each write as itself. If an entry does pass `--principal` and it disagrees with the marker, the bridge exits with a clear error and writes nothing.
2. **Otherwise, a principal only in a file one runner reads.** For a runner with no unique marker, its memory entries carry `--principal` and go into its own file, under the same server names (`conport`, `dope-memory`), so its precedence rules make its entry win:
   - Grok: `.grok/config.toml` ranks above compatibility sources. The renderer also sets Grok's switch that stops it importing Claude's files.
   - AGY: `.agents/mcp_config.json` (AGY does not read `.mcp.json`, per its docs).
   - OpenCode: the existing `opencode.jsonc` managed region.
   - Copilot: `.github/mcp.json`. Its precedence against `.mcp.json` is undocumented; W0 settles it.
   - Command Code: its only file above the shared `.mcp.json` is the local scope in the home directory (`~/.commandcode/projects/<slug>/mcp.json`). W0 records how the slug is derived (likely one per worktree). The file is written per worktree by an operator-run command with a dry run first, and the doctor finds it by the same derivation.
3. **Claude Code's own entry.** If Claude Code has a unique marker, 2B makes its `.mcp.json` bridge entry principal-free (W4). If it has none, its `runner:claude` entry stays in `.mcp.json`. Every other runner that reads `.mcp.json` must then shadow it under rule 2 before that runner is released.
4. **Otherwise, not released.** A runner that would still load another runner's principal stays preview-only, and the doctor reports it.

### 5.4 Renderers and the doctor

- **Catalog.** New `agents:` keys `grok`, `agy`, `commandcode`. ConPort and dope-memory rows gain a `bridge` exposure for every runner released in 2B. `mcp_catalog.yaml` and `src/dopemux/mcp/default_catalog.yaml` stay byte-identical.
- **Renderers.**
  - New: Grok (`.grok/config.toml` managed region), AGY (`.agents/mcp_config.json`) and Command Code (local scope, operator-run).
  - Fixed: OpenCode renders bridge entries for the memory servers and reads `url_template`. Copilot moves from the proxy YAML to Copilot CLI's own format in `.github/mcp.json`, with the read-safe filter applied. The proxy YAML is removed once nothing consumes it (W0 confirms).
  - Each repo file follows the existing managed-region and parity-check pattern (`validate_*_parity`, `fleet_catalog.py:1135-1191`).
- **Gate.** 2A's gate (2A 5.7) applies per runner: both servers report `enforce` with identity-required writes, and a keychain token exists for that runner's principal. A third check is added: 5.3 rule 1 or rule 2 holds for that runner (from W0's record; for Command Code under rule 2, its local-scope file exists for the worktree). If any check fails, the renderer writes the preview only and names the failed check.
- **Which repos.** The renderers write runner files only in the repo they run in, and only for runners named with `--runner` (or listed in that repo's config). dopemux-mvp commits its generated files. `dopemux mcp init` in another repo does not add them by default (supervisor's call).
- **Home-directory writes.** User-scope files are written only by `dopemux mcp generate --global --runner <name> --apply` after a dry run. The command makes a backup and never touches hand-added entries (2A W07 B02).
- **Installed-config doctor.** `dopemux mcp doctor --runners` (or a subcommand; builder's choice) parses each runner's known project and user config files read-only. Per runner it reports:
  - whether the memory servers go through the bridge with that runner's principal;
  - entries that reach a memory server directly over HTTP, bypassing identity;
  - any principal found in a shared file;
  - drift from the generator's render;
  - stale `:7890` entries;
  - literal secrets in headers or env, by key name only.

  It never prints a value from these files. It also reports 2A's server-side state: servers left in `log` mode and the unverified callers they have seen (2A 5.5). W5 first checks 2A's committed doctor and adds only what is missing.

### 5.5 The read-only facade

2A listed "the DCP read-only facade" for 2B. Research changes what that means:

- The facade server registers 6 tools that read local repo state and proof bundles (`services/dcp-readonly-facade/src/mcp/server.py:40-75`).
- The 12 older tools, including the memory and ConPort searches, are library functions nothing registers (`src/dcp_facade/tools.py:42-505`). ADR-MCPINT-002 (:47-52) and the catalog (the `dcp-readonly-facade` entry in `mcp_catalog.yaml`, then at lines 357-376 and now at 369-391) still say "12 tools".
- Its intended client is ChatGPT, over the remote path (ADR-DCP-MCP-RO-0009). No runner config references it.

With 5.2, every CLI runner gets verified, attributed access to the memory servers, including reads. The facade's stated role in ADR-MCPINT-002 was the read path for agents *without* attribution, so CLI runners no longer need it. **Supervisor's call:** 2B does not wire the facade into any CLI runner. It corrects the docs: the facade's tool count and its consumer in the catalog and ADR-MCPINT-002, and the OpenCode comment that memory servers are "deferred to the facade" (`opencode.jsonc:11`). The facade stays ChatGPT's.

### 5.6 Hook parity

- **One core, thin translators.** A runner-neutral entry point (`dopemux hooks run --runner <name> --event <event>`, exact shape the builder's) does three things:
  1. reads the runner's hook payload on stdin and maps it to one internal shape: event, tool kind (file edit, shell, read, other), file path, command;
  2. calls the existing logic in `native_hooks.py` and `src/dopemux/` (capture, `red_lane_rules`, untracked work, MCP health);
  3. writes the result in the runner's own convention: an exit code, a JSON decision field, `additionalContext`, `injectSteps`, or a thrown error for OpenCode.

  Each runner's translator is a table of event names, tool names and output fields. Claude Code and Codex move onto the same entry point, keeping their current behaviour.
- **Features in parity:**
  - tool-activity capture: Redis event and error capture, principal `internal:hooks`, plus the runner's name as a self-asserted field;
  - the red-lane guard: block on file-edit tools;
  - the contract-surface, denylist and proof-tracking advisories on file edits;
  - the untracked-work and MCP-health advisories at session start, where the runner can inject then;
  - the MCP-health probe reads the runner's own config, not only `.mcp.json`.
- **Per runner, from section 2:**
  - Grok cannot inject at session start, so its session-start advisories go out with its first tool event.
  - OpenCode's plugin API documents no session-start injection, so it gets capture and the guard only.
  - Project-level hooks in Grok and Copilot need folder trust. The how-to says so.
- **Hook files.** Generated, tracked and parity-checked like the MCP files:
  - Grok `.grok/hooks/dopemux.json`
  - AGY `.agents/hooks.json`
  - Command Code `.commandcode/settings.json`
  - Copilot `.github/hooks/dopemux.json`
  - OpenCode `.opencode/plugins/dopemux.ts`: a few lines that call the CLI.

  User-level installs are operator-run with a dry run first.
- **One shim finds the interpreter** (supervisor's call). Every hook file calls one tracked shim script, a runner-neutral version of `.claude/hooks/run_native_hooks.sh`. It finds the git top-level, prefers the repo `.venv`, and runs the core. If the interpreter or module is missing, it exits 0 with no output (fail open, as hooks are today), and the doctor reports the missing interpreter. No hook file calls `dopemux` from `PATH`, which can be stale.
- **Two steps** (supervisor's call). W6a adds the core, the shim and the five new runners' translators and hook files, and leaves Claude Code's and Codex's live hook files untouched. W6b then moves Claude Code and Codex onto the core, behind tests that compare their current outputs. *(Revision 2: `native-hooks register` is not replaced; it stays and registers nothing when the shared-core hooks are present. See above.)* It was noted that `register` writes a `hooks.command[]` shape that differs from the repo's own `.claude/settings.json`.
- **The guard's fail-open is fixed first, as its own change** (supervisor's call). Resolving each path against the git top-level of the file's own directory, not the hook process's working directory, fixes the fail-open for Claude Code today. It goes to `main` as a small PR before 2B, and 2B reuses it.
- **Codex hooks.** The repo has no evidence Codex fires `.codex/hooks.json`. W0 records whether the installed Codex runs them; if not, Codex keeps its file and the gap is documented.

### 5.7 Red lane

2B is expected to touch no red-lane path (`services/working-memory-assistant/`, `docker/mcp-servers-source/conport/`, `services/dopecon-bridge/`). W0 confirms this against every workstream's file list. If any red-lane edit turns out to be needed, it needs its own ADR, as ADR-227 did for 2A.

## 6. Security

- **Protects against:** one runner writing memory as another through a shared config file; a runner reaching a memory server directly without a token, which the doctor now shows; unguarded file edits to red-lane paths from runners other than Claude Code.
- **Does not protect against:** a same-user process reading the keychain; a runner that sets no unique environment marker and is launched with another runner's principal by hand; a hostile hook file in a repo the operator has trusted.
- The doctor reads config files that can hold API keys. It parses them in memory, reports key names only, and is tested with fixture files.
- Repo hook files run code once a runner trusts the folder. They call only `dopemux hooks run` from the repo's own environment.

## 7. Workstreams (proposed)

| ID | Work | Writes (indicative) |
|---|---|---|
| W0 | Read-only verification, with the operator for live checks. Per runner (including Claude Code and Codex): installed version; config precedence against `.mcp.json` and `~/.claude.json`; the environment marker it sets for MCP children; the working directory it gives them; whether stdio `env` expands. Also Copilot `.github/mcp.json` against `.mcp.json`; Command Code's stdio key names and local-scope slug; OpenCode's `remote` transport; whether Codex fires `.codex/hooks.json`; whether anything consumes the Copilot proxy YAML; the 2B red-lane check. Config probes use a temporary project and home directory and make no model calls. Then one short live session per runner with a logging hook captures real payloads for each event 2B uses, including a blocked file edit (operator ruling). Captured payloads become the translators' test fixtures, with any secrets removed. | `proof/` findings and payload fixtures |
| W1 | Catalog keys and `bridge` exposure; the principal list in 2A's auth helper; the gate's third check. | `mcp_catalog.yaml`, `src/dopemux/mcp/default_catalog.yaml`, `src/dopemux/mcp/fleet_catalog.py`, `src/dopemux/auth/`, tests |
| W2 | Bridge principal check against the launching runner (5.3 rule 2), if W0 finds markers. | `src/dopemux/mcp/http_stdio_bridge.py`, tests |
| W3 | Renderers for Grok, AGY, Command Code; global apply path. | `src/dopemux/mcp/fleet_catalog.py`, `src/dopemux/commands/mcp_commands.py`, tests |
| W4 | OpenCode and Copilot renderer fixes; Codex bridge entries if 2A W07 leaves them out. | the same files, `opencode.jsonc`, `.github/mcp.json`, tests |
| W5 | Installed-config doctor. | `src/dopemux/mcp/doctor.py` or a new module, `src/dopemux/commands/mcp_commands.py`, tests |
| W6a | Hook core, shim, and translators and hook files for the five new runners. Claude Code's and Codex's live hook files untouched. | `src/dopemux/hooks/` (new core), the shim, the five new hook files, tests |
| W6b | Claude Code and Codex onto the core, behind output-comparison tests; `native-hooks register` kept, and a no-op where the core hooks are present (revision 2). | `src/dopemux/claude/native_hooks.py`, `.claude/settings.json`, `.codex/hooks.json`, `src/dopemux/cli.py`, tests |
| W7 | Docs: per-runner how-to, ADR-MCPINT-002 and -003 amendment drafts, facade corrections, the `.claude/CLAUDE.md` Stop-hook claim. | `docs/`, `AGENTS.md`, `.claude/claude.md` |

Order: W0 first. W1, then W2 and W3 and W4 (W3 and W4 share `fleet_catalog.py` and run one after the other). W5 after W3 and W4. W6a can run after W0 alongside W1-W5, since its files don't overlap; W6b after W6a. W7 last. One writer at a time per file. The guard path fix (5.6) is not a 2B workstream: it lands on `main` first.

## 8. Constraints

- **Depends on 2A:** the bridge (W04), the auth helper (W03), the gate (W07) and enforce mode on both servers. 2B's plan and MacroPacket are written only after 2A's W03, W04 and W07 are committed; they pin that commit and plan against the built interfaces, not the ones 2A's design describes. If 2A's keychain result changes how the bridge reads tokens, 2B follows it. 2B is built on `feat/runner-memory-2a` and merges after it.
- **Governance:** one MacroPacket, lane L3 (catalog, hooks, the guard), one final independent audit after freeze.
- **Tests:** new tests go under `tests/unit/`. `tests/test_dcp_surface_guard.py` sits at the `tests/` root, which CI does not run, so it is run explicitly. CI runs Python 3.12.13.
- **Home directory:** writes there (global runner configs, user hook files) happen only through operator-run commands with a dry run first.
- **Probes:** W0's config checks make no model calls. Its payload capture runs one short live session per runner, a few model calls each, on that runner's own account (operator ruling).

## 9. Effect on Wave 2A

- **Shared `.mcp.json`.** Once 2A W07 writes Claude Code's bridge entry with `runner:claude` into `.mcp.json`, Command Code, Grok and Copilot in that worktree read it. Until 2B ships, their memory writes would be stored as `runner:claude`. Recommended for 2A W07: record this in its residual risks. If W0's environment-marker finding comes first, add the bridge's principal check (W2) to 2A.
- **Codex renderer and per-worktree servers.** The Codex renderer skips any server that is not `scope: singleton` (`fleet_catalog.py:263`), and ConPort and dope-memory are per-worktree. 2A W07 must render the bridge entries without that skip. Otherwise Codex gets no memory entries.

## 10. Operator steps

Approve this design. Run W0's live checks with the team lead. Issue the five tokens. Trust the repo folder in Grok and Copilot. Run the global apply per runner after its dry run. Accept the two ADR amendments. Do the live acceptance run per runner. Approve the audit route.

## 11. Left to the builder

The hook entry point's exact command shape and internal payload fields; translator table layout; the doctor's command name and output format; managed-region markers for the new files; the shim's path; test layout; error wording.

## 12. Calls made after the builder check

The operator answered the two questions that changed what gets built (section 0). The rest are the supervisor's calls, in the sections named:

- The principal comes from the launching runner's environment marker where one exists; shared files then carry no principal (5.3 rules 1-4, G2).
- The bridge finds the project by walking up to the git top-level; a runner that starts MCP servers outside the project gets an untracked per-worktree entry (5.2).
- Renderers write runner files only in the repo they run in, only for named runners (5.4).
- One shim finds the interpreter for every hook file and fails open (5.6).
- W6 is split: new runners first, then Claude Code and Codex (5.6, 7).
- The guard path fix goes to `main` first as its own change (5.6, 7).
- 2B's plan waits for 2A's W03, W04 and W07 to be committed and pins that commit (8).
- The doctor's server-side report is added only where 2A's doctor lacks it (5.4).
