# Runner Memory Parity Wave 2B Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** revision 2, 2026-11-11, after W0 (J01). Revision 1 was approved by the operator on 2026-11-05 ("Approve plan"), including corrections C1-C6. The operator set revision 2's scope on 2026-11-11 (rows C14 and C15). Rows C16-C24 are interface facts from W0, except C17 and C18, which are the supervisor's calls; the operator approved both on 2026-11-12 ("Approve both"). Authority NONE. Approval starts nothing: each step runs under a MacroPacket and its own authorization line.

**Goal:** Grok, Command Code and Copilot CLI (then Claude Code) read and write dope-memory and ConPort under their own verified principals, with an installed-config doctor. Claude Code, Codex and Grok share one hook core. OpenCode and AGY are out of 2B.

**Scope by runner (operator, 2026-11-11):**

| Runner | Memory identity | Hook core | W0 class |
|---|---|---|---|
| Claude Code | yes (Task 11) | yes (Task 10) | marker `CLAUDECODE` |
| Codex | yes (2A, unchanged) | yes (Task 10) | own-file, no marker |
| Grok | yes | yes (Task 9) | marker `GROK_SESSION_ID` |
| Command Code | yes | no | marker `COMMANDCODE_SCRATCHPAD`, start-only evidence |
| Copilot CLI | yes | no | marker `COPILOT_AGENT_SESSION_ID` |
| OpenCode | out | out | blocked |
| AGY | out | out | blocked, never run |

**Architecture:** One memory route for every runner in scope: 2A's stdio bridge, started by a tracked launcher. A runner table in `src/dopemux/auth/` says who each runner is and how it is told apart. Renderers write per-runner files from the catalog behind 2A's gate, now generalized per runner. A runner-neutral hook core with translator tables serves the three runners whose hooks W0 saw fire and block.

**Tech Stack:** Python 3.12, click, stdlib `json` and `tomllib`, hand-assembled TOML inside managed regions (the Codex pattern), POSIX `sh`, pytest.

**Spec:** `docs/91-rfc/rfc-2026-10-31-runner-memory-parity-2b.md` (accepted; approved text `4f153b947`), as corrected by the table below.

**Pinned against:** main `264c97b23` (2026-11-12), which contains PR 1500 (`f16e0da2c`, merged 2026-11-07). Every `file:line` below was checked against `a1ed8fba8` on 2026-11-11 (one moved: `tokens.py`, by one line), then against `264c97b23` on 2026-11-12, where PR 1465 moved `mcp_commands.py` from line 1253 on by 12 and `fleet_catalog.py` from line 877 on by up to 36; those anchors are corrected below. The plan branch itself is still based on `583720375`; build work branches from current main.

**Evidence for revision 2:** `proof/MACRO-DMX-RUNNER-MEMORY-2B-001/W0/W0_FINDINGS.md` and `.json`, and the fixtures under `tests/unit/runner_memory_2b/fixtures/`.

## Global Constraints

- Principals: `runner:grok`, `runner:commandcode`, `runner:copilot`. Claude Code keeps `runner:claude`; Codex keeps `runner:codex`. No `runner:agy` or `runner:opencode` is issued or rendered.
- Every runner in scope reaches the memory servers through the bridge. No direct-HTTP memory entry is added for any of the three.
- A shared file (`.mcp.json`, `~/.claude.json`) never carries a principal. A runner's own single-reader file always does (C18).
- Markers are exact variable names from W0, never a prefix. `CLAUDE*` is not a marker: this operator's shell exports two `CLAUDE*` names to every runner.
- A block is signalled per runner: exit 2 with the reason on stderr for Claude Code and Codex; a JSON reply (`decision: deny`) at exit 0 for Grok. Nothing else is proven (C16).
- Nothing in 2B touches OpenCode's or AGY's files, except removing what Task 6 names.
- `mcp_catalog.yaml` and `src/dopemux/mcp/default_catalog.yaml` stay byte-identical.
- New tests go under `tests/unit/`. CI's unit gate does not run `tests/arch`, `tests/mcp` or `tests/` root files.
- CI runs Python 3.12.13. `tests/conftest.py` keeps every test off the real keychain.
- No write to a red-lane path. Every file under `.github/workflows/` except `embedded-audit.yml` and `pr-steward.yml` is hard-blocked, so no task adds a CI lane.
- Home-directory writes only through operator-run commands, dry run first, with a backup. Hand-added entries are never touched.
- The doctor prints key names only, never a value from a config file.
- The read-only facade stays ChatGPT's. No CLI runner is wired to it.
- Hooks fail open. The bridge fails closed.
- One writer per file. Lane L3, one final independent audit after freeze, no intermediate model audits, `advisor` 0 for every child.
- Test command in a worktree, which has no `.venv` of its own: `PYTHONPATH=<worktree>/src <main checkout>/.venv/bin/python -m pytest <paths> -v`. Check that `dopemux.__file__` resolves to the worktree.
- Commit after each task. Each message ends with the session's attribution line.

## Review Focus

Most likely to bite first. Each line has its test in the named task.

1. **A runner started from inside another runner.** Claude launching Grok or Codex is routine here, and W0 showed the child inherits `CLAUDECODE`. Grok's own file names its principal, so it still resolves; a shared-file entry with two markers refuses. The row is never stored under the wrong principal. (Task 4)
2. **A worktree with no `.envrc.dopemux-mcp` or no `.venv`.** Most worktrees have neither. Memory fails with a message naming the fix, the runner does not hang, hooks stay silent. (Tasks 4, 9)
3. **A keychain the MCP child cannot read:** locked, sandboxed, or token missing. The first request gets a JSON-RPC error inside the timeout, and the exit is 2. (Task 4)
4. **Hand-edited runner config:** comments in JSONC, extra entries, malformed TOML. Renderers preserve what they do not own and refuse a file they cannot parse, writing nothing. (Tasks 5, 7)
5. **An edit that does not arrive as `file_path`.** In W0 no runner edited that way: Codex used `apply_patch` with the path inside the patch text, Claude and Grok used a shell command. Patch paths reach the red-lane guard; shell commands get a warning, not a block (C17). A new tool name with a path in its payload still reaches the guard. (Task 9)

---

## Corrections to the design

The design was written before 2A finished, and section 8 requires planning against what was built. Rows marked **OK?** change approved text and need the operator's approval. The rest are interface facts.

| # | Design says | As built | This plan | |
|---|---|---|---|---|
| C1 | Gate needs both servers in `enforce` | `_GATE_ACCEPTED_AUTH_MODES = ("log", "enforce")` (`mcp_commands.py:974`). `enforce` is blocked by five items (how-to step 11); Claude on direct HTTP is one of them | Keep `log` or `enforce`. 2B cannot require a mode that 2B itself helps unblock. `enforce` stays out of scope | **OK?** |
| C2 | 2A already put `runner:claude` in `.mcp.json` | `.mcp.json` has direct entries and no principal. `_render_claude_memory_bridge_entry` is unused on purpose (operator ruling, `AMENDMENT_02.md`: "Later, with 2B") | Add Task 11: move Claude Code as its own last, one-commit-revertable flip, after tokens exist | **OK?** |
| C3 | Rule 3 lets `runner:claude` stay in `.mcp.json` | Nothing is there yet | Tighten: a shared file never carries a principal. A runner with neither marker nor own file gets refused by the bridge, not misattributed | **OK?** |
| C4 | Markers only; nesting not considered | The bridge reads no runner environment | Add the nested-launch rule (Task 4 truth table) and test nesting in W0 | **OK?** |
| C5 | Only hooks get an interpreter shim | Bridge entries use bare `python`, a 2A residual risk (GROK-2 on PR 1498); `dopemux` is rarely importable from it | One launcher for both, fail-closed for the bridge and fail-open for hooks (Task 4) | **OK?** |
| C6 | Build starts after 2A's W03, W04, W07 | Those merged, but no token exists and the bridge has never run live | Add J02: 2A's live Codex acceptance passes before the memory renderers and Claude's move. It does not hold Tasks 3-4, because the launcher in Task 4 may be what that run needs | **OK?** |
| C7 | Catalog rows gain a `bridge` exposure | No such value. Routing is code-side: `MEMORY_BRIDGE_SERVERS` (`mcp_commands.py:636`), Codex row `full` | Follow that. The in-scope runners' memory rows become `full` (revision 2: Grok, Command Code, Copilot) | |
| C8 | `generate --global --runner` reuses 2A's path | `generate` has neither option. The only home writer is `sync-globals`, for `~/.claude.json` | Build it (Task 7), reusing `_backup_path` and `_atomic_write_json` | |
| C9 | W5 adds what 2A's doctor lacks | 2A added nothing to the doctor | Build the whole report, including `/health` state (Task 8) | |
| C10 | Hook core in `src/dopemux/hooks/`, CLI `dopemux hooks run` | That package exists with 4 live modules, and `cli.py:6363` already registers a `hooks` command | Use `src/dopemux/runner_hooks/` and `dopemux runner-hooks run` | |
| C11 | Tracked `.grok/` files | `.gitignore:428` ignores `.grok/` | Change to `.grok/*` with negations for the two generated files (Task 3) | |
| C12 | Guard reads `file_path` | Confirmed, so `NotebookEdit` (`notebook_path`) is unguarded today | Fix it in Task 0 | |
| C13 | The gate is 2A's generator gate | The gate is `evaluate_codex_memory_gate`; `src/dopemux/mcp/gate.py` is an unrelated `DiscoveryGate` | Generalize the real one (Task 3) | |

### Revision 2: corrections from W0

| # | Revision 1 says | W0 found | This plan | |
|---|---|---|---|---|
| C14 | Five new runners | OpenCode: `opencode run` ignored the project's `"enabled": false`, its plugin did not fire, and its model searched the home directory. AGY: no project MCP file, never run | Both out of 2B (operator, 2026-11-11). Tasks 5-9 drop them | |
| C15 | Hook core for all five | Copilot's project hooks did not fire headless (cause unknown; its docs say repository hooks need workspace trust). Command Code never ran a tool call (no login, then no credits) | Copilot and Command Code get memory identity only (operator, 2026-11-11). No hook file is generated for either | |
| C16 | One deny convention, taken from the fixture | A JSON deny at exit 0 blocked in Grok only. Exit 2 with the reason on stderr blocked in Claude Code and Codex. The repo's own `_deny_tool` already exits 2 | Per-runner block table in the hook core (Task 9) | |
| C17 | The guard reads the edit path from the payload | No runner edited through `file_path`. Today's guard checks only `Edit`, `Write` and `NotebookEdit`, so Codex's `apply_patch` edits are unguarded now | Translators read paths from `apply_patch` headers and send them to the guard. A shell command that names a red-lane path gets a warning only: blocking would also stop reads such as `rg` and `cat` | approved 2026-11-12 |
| C18 | `marker` runners omit `--principal` | A runner started from Claude Code carries `CLAUDECODE` plus its own marker. With no `--principal`, two markers refuse, so Grok started from Claude would lose memory | A runner's own single-reader file always passes `--principal`; the truth table's "two or more, one of them" row then resolves it. Only the shared `.mcp.json` entry omits it | approved 2026-11-12 |
| C19 | Marker names come from W0 | `CLAUDECODE`, `GROK_SESSION_ID`, `COMMANDCODE_SCRATCHPAD`, `COPILOT_AGENT_SESSION_ID`. Codex scrubs its MCP child's environment and has no marker | Task 3 uses exactly these. Codex stays `own-file` with `--principal` in `~/.codex/config.toml`, as 2A built it | |
| C20 | One switch stops Grok importing Claude's files | The switch leaves `.mcp.json` loaded. Grok's order, highest first: `.grok/config.toml`, `~/.grok/config.toml`, `~/.claude.json`, `.mcp.json` | Grok's `conport` and `dope-memory` entries in `.grok/config.toml` outrank the shared ones by name. Task 5 proves that with `grok mcp list --json`, no model call | |
| C21 | Copilot gets a generated `.github/mcp.json` | `copilot mcp list` showed user servers only; neither `.mcp.json` nor `.github/mcp.json` was ever listed | Copilot's entry goes in `~/.copilot/mcp-config.json` only (Task 7). No `.github/mcp.json` is generated | |
| C22 | Command Code's slug is unknown | Lower-cased real path, each non-alphanumeric character replaced by `-`, no leading `-`. A settings-file `env` does not reach its MCP child. Local scope outranking project scope is stated by its own package text, not observed | Task 5 uses that slug rule and proves the order with `commandcode mcp get conport`, no model call | |
| C23 | MCP tool names are the same everywhere | `mcp__w0-probe__probe_ping` (Claude), `mcp__w0_probe__probe_ping` (Codex), `w0-probe__probe_ping` (Grok) | Translator tables match memory tools by all three shapes (Task 9) | |
| C24 | Codex moves onto the core only if its hooks fire | `.codex/hooks.json` fired with the project trusted and hook trust bypassed. Without those flags: not run. No `PostToolUse` fired for an MCP tool call | Codex moves (Task 10). The how-to names the trust step (Task 12) | |
| C25 | Task 5 creates the tracked `.grok/config.toml` | 2A writes the in-repo `.codex/config.toml` only when the memory gate holds (`dopemux mcp generate --help`), and `validate_codex_config_toml_parity` passes while the file is absent (`fleet_catalog.py:1276-1290`) | Task 5 builds the render and the parity check and follows that pattern. The tracked `.grok/config.toml` is written by the gated `generate --agent-matrix --apply` once the gate holds for `runner:grok` (after J02 and J03); no child creates it | |

## Gates and order

| Gate | Holds until | Blocks |
|---|---|---|
| J00 | **Met 2026-11-07:** PR 1500 merged as `f16e0da2c` | Merging Task 0 |
| J01 | **Met 2026-11-12:** W0 findings reviewed, scope set, plan re-pinned, each runner classed, C17 and C18 approved | Tasks 3-12 |
| J02 | 2A how-to steps run through step 10, live Codex acceptance passes | Tasks 5-8 and 11 |
| J03 | `runner:claude`, `runner:grok`, `runner:commandcode` and `runner:copilot` tokens issued | Merging Task 11 |
| J04 | Freeze, CI and bot reviews settled, then one independent audit | Merge |

Order: Tasks 1-2 are done. Task 0 can start once authorized. After J01: 3, then 4. Then two tracks with no shared files: memory (5, 6, 7, 8, in sequence, after J02) and hooks (9, then 10). Then 11, then 12.

The J01 precedent is 2A's W00, which changed 16 things. Tasks 3-12 take runner-specific values from `W0_FINDINGS.json`; the MacroPacket for them is issued as a revision of `MACRO-DMX-RUNNER-MEMORY-2B-001` once the operator approves this revision.

---

### Task 0: Guard resolves paths from the file's own repo (PR to main, before 2B)

Design 5.6. Own PR, own audit route, own ruling. Opening it needs the operator's word; merging it waits for J00.

**Files:**
- Modify: `.claude/hooks/dcp_surface_guard.py:130-136` and `_repo_relative_candidates`
- Test: `tests/unit/dcp_surface_guard/test_file_repo_root.py`

**Interfaces:**
- Produces: `file_repo_root(file_path: str, fallback: Path) -> Path` and `tool_edit_path(tool_input: dict) -> str`, both in `dcp_surface_guard.py`. `surface_guard_block` keeps its signature. Task 9 reuses both.

- [ ] **Step 1: Write the failing tests**

```python
def test_sibling_worktree_red_lane_path_is_blocked(tmp_path):
    main, other = make_checkout(tmp_path / "main"), make_worktree(tmp_path / "wt")  # .git file
    target = other / "services/task-orchestrator/x.py"
    assert surface_guard_block("Edit", {"file_path": str(target)}, main) is not None

def test_new_file_in_missing_directory_is_blocked(tmp_path): ...       # no parent dirs exist
def test_notebook_path_is_read(tmp_path): ...                          # NotebookEdit, notebook_path
def test_symlink_into_red_lane_is_blocked(tmp_path): ...
def test_exempt_file_in_sibling_worktree_stays_allowed(tmp_path): ...  # services/dopecon-bridge/ddg_mcp_stdio.py
def test_path_outside_any_repo_is_allowed(tmp_path): ...               # no .git above it; same as today
```

- [ ] **Step 2: Run to verify they fail**

Run: `.venv/bin/python -m pytest tests/unit/dcp_surface_guard -v`. Expected: the first four FAIL, the last two PASS.

- [ ] **Step 3: Implement `file_repo_root` and `tool_edit_path`**

`os.path.realpath`, then the nearest existing ancestor, then walk up to the first directory holding a `.git` entry (no subprocess: this runs before every edit). Return `fallback` when none is found. `tool_edit_path` reads `file_path`, then `notebook_path`. Apply in `surface_guard_block` and `surface_guard_warnings`. Keep `project_root` for cache files.

- [ ] **Step 4: Run both suites**

Run: `.venv/bin/python -m pytest tests/unit/dcp_surface_guard tests/unit/runner_memory_2a_r2_w09 tests/test_dcp_surface_guard.py -v`. Expected: PASS, including the root file CI does not run.

- [ ] **Step 5: Commit**

---

### Task 1: W0 probe kit and config probes

**Done:** commit `f04bcd0c9` on `plan/runner-memory-2b`. Kept for the record.

Read-only for the repo. No model calls. Writes only under `proof/MACRO-DMX-RUNNER-MEMORY-2B-001/`.

**Files:**
- Create: `proof/MACRO-DMX-RUNNER-MEMORY-2B-001/W0/kit/probe_mcp_server.py`
- Create: `proof/MACRO-DMX-RUNNER-MEMORY-2B-001/W0/W0_FINDINGS.json`

**Interfaces:**
- Produces: `W0_FINDINGS.json`, one object per runner (`claude`, `codex`, `grok`, `agy`, `commandcode`, `opencode`, `copilot`). Tasks 3-11 read their values from it.

- [ ] **Step 1: Write the probe server**

A stdlib stdio MCP stub answering `initialize` and `tools/list`, writing one JSON record per start: working directory, git top-level, env key **names**, and values only for keys matching `^(CLAUDE|CODEX|GROK|AGY|ANTIGRAVITY|GEMINI|COMMAND|CMD|OPENCODE|COPILOT|TERM_PROGRAM)` that do not contain `TOKEN|KEY|SECRET|PASSWORD|AUTH`, are at most 32 characters and match `[A-Za-z0-9._-]*`. Also: whether `python` on PATH can import `dopemux`, and two keychain checks that record exit codes only. First, `/usr/bin/security find-generic-password -s dopemux-mcp -a runner:w0-absent` with no `-w`: 44 proves the keychain was reachable, and it reads no secret. Second, a real read of 2A's throwaway item (`-s dopemux-mcp-probe -a probe -w`), recording the exit code and byte length, never the value. A read is what the bridge does, so only this proves it works from that runner's MCP child. The second check runs before J02 deletes that item, and is `NOT_RUN` if the item is gone. It is named in the W0 authorization.

- [ ] **Step 2: Test the filter**

Unit-test the key filter inside the kit: a planted `API_KEY=PLANTED` and `CODEX_API_KEY=PLANTED` never appear in the record.

- [ ] **Step 3: Record each runner's config facts**

Using a temporary project and home: installed version; precedence against `.mcp.json` and `~/.claude.json`; whether stdio `env` expands; Copilot `.github/mcp.json` against `.mcp.json`; Command Code's stdio key names and local-scope slug; OpenCode's `remote` transport.

Installed today: Codex 0.162.0-alpha.20, Grok 1.0.70, AGY 1.5.0, Command Code 1.88.2, OpenCode 1.18.30, Copilot 1.0.91.

Already settled, recorded with evidence, not re-run: nothing in the repo consumes `mcp-proxy-config.copilot.yaml`; no path in this plan matches `FORBIDDEN_PATHS` or Steward's security-release paths.

- [ ] **Step 4: Commit the kit and partial findings**

---

### Task 2: W0 live capture and findings (operator present)

**Done:** commits `924f230ee` through `aeb51e326` on `plan/runner-memory-2b`. Every runner's one live retry is spent. Not run: nested Claude and Codex, Claude started from Codex, any runner started from Grok, a failed tool call (`PostToolUseFailure`). Kept for the record.

Operator ruling: one short live session per runner, a few model calls each, on that runner's own account.

**Files:**
- Create: `tests/unit/runner_memory_2b/fixtures/<runner>/<event>.json`
- Create: `proof/MACRO-DMX-RUNNER-MEMORY-2B-001/W0/W0_FINDINGS.md`
- Modify: `proof/MACRO-DMX-RUNNER-MEMORY-2B-001/W0/W0_FINDINGS.json`

**Interfaces:**
- Consumes: Task 1's probe server.
- Produces: hook payload fixtures for Tasks 9 and 10, and the classing for J01.

- [ ] **Step 1: Run the probe server under each runner in a temporary project**

Record the marker each runner sets in MCP children, the working directory, and whether the keychain exit is 44 or a sandbox failure. Also record whether a stdio server that exits 2 at start hangs the runner.

- [ ] **Step 2: Run the nested cases**

Start Grok, AGY and Codex from inside Claude Code's Bash tool, and Claude from inside Codex. Record which markers each MCP child sees.

- [ ] **Step 3: Check settings-file env**

For each runner with a settings file, record whether an `env` set there reaches MCP children. If it does, that file can supply a marker the runner does not set itself.

- [ ] **Step 4: Capture hook payloads**

One logging hook per runner, covering each event 2B uses, including one blocked file edit. Record whether Codex fires `.codex/hooks.json`. Remove secrets, then save fixtures.

- [ ] **Step 5: Class each runner and write the findings**

`marker`: a marker unique to it. `own-file`: no marker, but its own file outranks every shared file. `blocked`: neither, or the MCP child cannot reach the keychain. List every change to this plan. This is J01.

- [ ] **Step 6: Commit**

---

### Task 3: W1 runner table and per-runner gate

**Files:**
- Create: `src/dopemux/auth/runners.py`
- Modify: `src/dopemux/auth/tokens.py:20-30`
- Modify: `src/dopemux/commands/mcp_commands.py:1006`, `:1125-1135`, `:1292-1342`
- Modify: `mcp_catalog.yaml`, `src/dopemux/mcp/default_catalog.yaml`
- Modify: `.gitignore:428`
- Test: `tests/unit/runner_memory_2b/test_runner_table.py`, `test_runner_gate.py`

**Interfaces:**
- Consumes: `W0_FINDINGS.json`.
- Produces, stdlib-only in `src/dopemux/auth/runners.py`:

```python
Isolation = Literal["marker", "own-file", "blocked"]

@dataclass(frozen=True)
class RunnerSpec:
    name: str
    principal: str
    markers: tuple[tuple[str, str | None], ...]  # (env name, required value or None)
    isolation: Isolation

RUNNERS: Mapping[str, RunnerSpec]
def markers_present(env: Mapping[str, str]) -> tuple[RunnerSpec, ...]: ...
```

- Produces in `mcp_commands.py`: `evaluate_runner_memory_gate(repo_path: Path, runner: str) -> RunnerMemoryGate` and `_check_principal_isolation(spec: RunnerSpec) -> GateCheck`. `CodexMemoryGate` stays as an alias and `evaluate_codex_memory_gate` as a one-line wrapper, so 2A's tests stay untouched.

- [ ] **Step 1: Write the failing tests**

```python
def test_every_runner_principal_fits_the_principal_pattern(): ...
def test_known_principals_include_all_runners(): ...
def test_markers_present_returns_every_match():
    env = {RUNNERS["claude"].markers[0][0]: "1", RUNNERS["grok"].markers[0][0]: "1"}
    assert {s.name for s in markers_present(env)} == {"claude", "grok"}
def test_gate_passes_in_log_mode_with_a_token(): ...
def test_gate_names_principal_isolation_for_a_blocked_runner():
    assert "principal-isolation" in failed_names(evaluate_runner_memory_gate(repo, "blocked-fixture"))
def test_every_agent_matrix_has_the_nine_keys(): ...
def test_new_runners_get_only_the_memory_rows(): ...  # conport, dope-memory `full`; all others `none`
def test_markers_are_exact_names_not_prefixes():
    assert markers_present({"CLAUDE_CMD": "x", "CLAUDE_CODE_OAUTH_TOKEN": "x"}) == ()
def test_codex_has_no_marker_and_is_own_file(): ...
def test_no_spec_exists_for_agy_or_opencode(): ...
def test_gitignore_tracks_only_the_two_grok_files(tmp_repo):
    # .grok/config.toml and .grok/hooks/dopemux.json tracked; .grok/sessions/x ignored
```

- [ ] **Step 2: Run to verify they fail**, then **Step 3: Implement**, then **Step 4: Run** `tests/unit/runner_memory_2b` and `tests/unit/runner_memory_2a_r2_w07`. Expected: PASS.

Marker values (C19): claude `CLAUDECODE`, grok `GROK_SESSION_ID`, commandcode `COMMANDCODE_SCRATCHPAD`, copilot `COPILOT_AGENT_SESSION_ID`, codex none. Add agent keys `grok` and `commandcode`; no `agy` key. Copilot's memory rows change from `read-plane` to `full`; OpenCode's rows stay as they are. Update the catalog header comment. `_apply_in_repo_agent_configs` loops over the runners named by Task 7's `--runner`, defaulting to `codex`. `.gitignore`: replace `.grok/` with `.grok/*`, `!.grok/config.toml`, `!.grok/hooks/`, `.grok/hooks/*`, `!.grok/hooks/dopemux.json`. No root hygiene change is needed: 2B generates no tracked `.agents/` or `.commandcode/` file.

- [ ] **Step 5: Commit**

---

### Task 4: W2 bridge principal and launcher

**Files:**
- Modify: `src/dopemux/mcp/http_stdio_bridge.py:600-626`
- Create: `scripts/runner/dopemux-run.sh`
- Modify: `src/dopemux/commands/mcp_commands.py:643-666`
- Modify: `tests/unit/runner_memory_2a_r2_w04/test_identity_and_compat.py:360`
- Test: `tests/unit/runner_memory_2b/test_bridge_principal.py`, `test_launcher.py`

**Interfaces:**
- Consumes: `markers_present`.
- Produces: `resolve_principal(cli_principal: str | None, env: Mapping[str, str]) -> str`, raising `BridgeStartupError`. Called from `main` after argument checks and reported through `_fail_startup`.
- Produces: `_memory_bridge_command(server: str, principal: str | None) -> tuple[str, list[str]]`, now returning `("sh", ["-c", <launch string>, "dopemux-run", "--server", server, ...])`, with `--principal` left out when `principal` is None.
- Produces: `scripts/runner/dopemux-run.sh --fail-open|--fail-closed -- <python args>`.

Truth table:

| Markers present | `--principal` | Result |
|---|---|---|
| none | given | that principal (2A behaviour) |
| none | absent | refuse |
| one | absent | the marker's principal |
| one | same as marker | that principal |
| one | different | refuse |
| two or more | one of them | that principal (the nested case: Grok's own file, started from Claude) |
| two or more | not one of them | refuse |
| two or more | absent | refuse |

Refusing costs a runner its memory until fixed. Storing a wrong principal cannot be undone, so every doubtful row refuses.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("markers,cli,expected", TRUTH_TABLE)
def test_resolve_principal(markers, cli, expected): ...

def test_a_refusal_answers_the_first_request_and_exits_2(): ...       # JSON-RPC -32000 on stdout
def test_child_with_inherited_parent_marker_cannot_write_as_parent(): ...
def test_grok_started_from_claude_resolves_to_grok_from_its_own_file():
    env = {"CLAUDECODE": "1", "GROK_SESSION_ID": "x"}
    assert resolve_principal("runner:grok", env) == "runner:grok"
def test_shared_file_entry_with_two_markers_refuses():
    with pytest.raises(BridgeStartupError):
        resolve_principal(None, {"CLAUDECODE": "1", "GROK_SESSION_ID": "x"})
def test_codex_env_with_no_marker_needs_its_principal(): ...
def test_no_envrc_error_names_dopemux_mcp_init(): ...
def test_security_failure_or_timeout_fails_startup_without_hanging(): ...  # stubbed SECURITY_BIN

def test_launcher_prefers_the_worktree_venv(fixture_repo): ...
def test_launcher_falls_back_to_the_main_checkout_venv_with_pythonpath(fixture_worktree): ...
def test_launcher_fail_open_exits_0_silently_without_an_interpreter(fixture_repo): ...
def test_launcher_fail_closed_exits_2_with_a_message(fixture_repo): ...
def test_launcher_never_uses_python_from_path(fixture_repo): ...
```

- [ ] **Step 2: Run to verify they fail**

- [ ] **Step 3: Implement**

`--principal` stops being required with `--server`; `--principal` without `--server` stays a parser error. The launcher finds the root with `git rev-parse --show-toplevel`, tries `$ROOT/.venv/bin/python`, then the `.venv` beside `git rev-parse --git-common-dir` with `PYTHONPATH=$ROOT/src`, then gives up. Launch string: `exec "$(git rev-parse --show-toplevel)/scripts/runner/dopemux-run.sh" --fail-closed -- -m dopemux.mcp.http_stdio_bridge "$@"`, a constant with nothing interpolated. W0 saw every MCP child start with the project as its working directory, so no runner needs an explicit-path entry.

- [ ] **Step 4: Run** `tests/unit/runner_memory_2b` and `tests/unit/runner_memory_2a_r2_w04`, `_w07`. Expected: PASS.

- [ ] **Step 5: Commit**

---

### Task 5: W3 renderers for Grok and Command Code

**Files:**
- Create: `src/dopemux/mcp/runner_configs.py`
- Modify: `src/dopemux/mcp/fleet_catalog.py:783-801`, `:1220-1316`
- Test: `tests/unit/runner_memory_2b/test_runner_renderers.py`

**Interfaces:**
- Consumes: `RUNNERS`, `_memory_bridge_command`, `_locate_marked_region`, `_toml_string`, `_toml_string_array`.
- Produces in `runner_configs.py`:
  - `memory_bridge_entries(runner: str, shared_file: bool = False) -> dict[str, tuple[str, list[str]]]`: passes `--principal` unless `shared_file` is true (C18).
  - `merge_grok_config_toml(existing_text: str, catalog: dict) -> str`, markers `# BEGIN dopemux-managed mcp_servers` and `# END dopemux-managed mcp_servers`. It sets no import switch: the same-named entries are what outrank the shared files (C20).
  - `commandcode_slug(real_path: Path) -> str`: lower-cased, each non-alphanumeric character replaced by `-`, no leading `-` (C22).
  - `render_commandcode_local_scope(existing: dict | None, catalog: dict) -> dict`: no repo file; written only by Task 7.
  - `validate_runner_config_parity(repo_path: Path, catalog: dict) -> list[str]`, wired into the existing parity checks.

- [ ] **Step 1: Write the failing tests**

```python
def test_own_file_entry_always_has_its_principal(): ...      # grok, commandcode, copilot, codex
def test_shared_file_entry_has_no_principal(): ...
def test_commandcode_slug_matches_the_observed_shape():
    assert commandcode_slug(Path("/private/var/T/w0b-X_1")) == "private-var-t-w0b-x-1"
def test_merge_grok_keeps_hand_added_servers_and_comments(): ...
def test_merge_grok_rejects_a_hand_authored_conport_table(): ...
def test_merge_grok_refuses_malformed_toml_and_writes_nothing(): ...
def test_blocked_runner_renders_preview_only_naming_the_failed_check(): ...
def test_parity_reports_drift_in_grok_config(): ...
def test_parity_passes_while_grok_config_is_absent(): ...   # C25, as validate_codex_config_toml_parity does
```

- [ ] **Step 2: Run to verify they fail**, **Step 3: Implement**, **Step 4: Run** `tests/unit/runner_memory_2b` and `tests/unit/test_mcp_fleet_catalog.py`. Expected: PASS.

- [ ] **Step 5: Prove the two precedence claims, with no model call**

In a temporary project and home holding a shared `.mcp.json` entry and the runner's own entry of the same name: `grok mcp list --json` and `grok inspect --json` resolve `conport` to `.grok/config.toml`; `commandcode mcp get conport` resolves to the local-scope file. Record both in the proof bundle. If either fails, stop: that runner would read the shared entry, and the task returns to the supervisor.

- [ ] **Step 6: Commit**

---

### Task 6: W4 Copilot route and proxy-file removal

**Files:**
- Modify: `src/dopemux/mcp/fleet_catalog.py:644-700`, `:783-801`, `:1262-1275` (the OpenCode functions at `:509-642` are not touched)
- Modify: `src/dopemux/commands/mcp_commands.py:1292-1342`
- Delete: `mcp-proxy-config.copilot.yaml`
- Modify: `scripts/repo_control_plane_extract.py:27,129`, `config/repo_hygiene/root_hygiene_policy.json:181`, `docs/02-how-to/mcp-integration-guide.md:38`
- Modify: `tests/unit/test_mcp_commands_catalog.py:527`, `tests/arch/test_mcp_fleet_catalog_contract.py:703,733`
- Test: `tests/unit/runner_memory_2b/test_copilot_route.py`

**Interfaces:**
- Consumes: `memory_bridge_entries`.
- Produces: `render_copilot_user_config(existing: dict | None, catalog: dict) -> dict`, owning only the `conport` and `dope-memory` keys of `~/.copilot/mcp-config.json`; written only by Task 7. Removes `render_copilot_proxy_config` and `validate_copilot_proxy_config_parity`. No tracked Copilot file is generated (C21), so there is no Copilot parity check.

OpenCode is out of 2B (C14): `opencode.jsonc` and its renderer are not touched, and the fixes revision 1 listed for it are dropped.

- [ ] **Step 1: Write the failing tests**

```python
def test_copilot_entry_goes_through_the_bridge_with_its_principal(): ...
def test_copilot_render_preserves_other_servers(): ...
def test_opencode_render_is_byte_identical_to_before(): ...
def test_copilot_output_has_no_write_capable_direct_entry(): ...
def test_copilot_output_has_no_unexpanded_shell_templates(): ...
def test_proxy_yaml_is_gone_from_generate_outputs(): ...
```

- [ ] **Step 2: Run to verify they fail**, **Step 3: Implement**, **Step 4: Run** the new tests plus `tests/unit/test_mcp_commands_catalog.py` and `tests/unit/test_mcp_fleet_catalog.py`. Expected: PASS.

- [ ] **Step 5: Commit**

---

### Task 7: W3 `generate --runner` and `--global`

**Files:**
- Modify: `src/dopemux/commands/mcp_commands.py:1143-1176`, `:1266`
- Modify: `src/dopemux/mcp/runner_configs.py`
- Test: `tests/unit/runner_memory_2b/test_generate_runner_global.py`

**Interfaces:**
- Consumes: `_backup_path` (`mcp_commands.py:778`), `_atomic_write_json` (`:766`).
- Produces: `generate` options `--runner NAME` (repeatable) and `--global` (requires `--runner`). `write_home_config(runner: str, repo: Path, home: Path, apply: bool) -> ChangeSummary`, where `ChangeSummary` lists entry names added or changed, the path, and the backup path.

Paths: Grok `~/.grok/config.toml`; Command Code `~/.commandcode/projects/<slug>/mcp.json`; Copilot `~/.copilot/mcp-config.json`. `--runner agy` and `--runner opencode` are usage errors that name C14.

- [ ] **Step 1: Write the failing tests** (all with a temporary home)

```python
def test_dry_run_is_the_default_and_writes_nothing(): ...
def test_dry_run_prints_entry_names_and_no_values(): ...  # planted secret absent from output
def test_apply_makes_a_backup_then_writes_atomically(): ...
def test_hand_added_entries_survive_apply(): ...
def test_unparseable_file_refuses_and_writes_nothing(): ...
def test_global_without_runner_is_a_usage_error(): ...
@pytest.mark.parametrize("runner", ["agy", "opencode"])
def test_out_of_scope_runner_is_a_usage_error(runner): ...
def test_gate_failure_writes_nothing_and_names_the_check(): ...
```

- [ ] **Step 2: Run to verify they fail**, **Step 3: Implement**, **Step 4: Run** the new tests. Expected: PASS. **Step 5: Commit**

---

### Task 8: W5 installed-config doctor

**Files:**
- Create: `src/dopemux/mcp/runner_doctor.py`
- Modify: `src/dopemux/commands/mcp_commands.py:1938-1983`
- Test: `tests/unit/runner_memory_2b/test_runner_doctor.py`, fixtures with planted secrets

**Interfaces:**
- Consumes: `RUNNERS`, the render functions from Tasks 5-6, the `/health` fetch inside `_check_memory_server_health`.
- Produces: `dopemux mcp doctor --runners [--json]`, and:

```python
def inspect_runner(spec: RunnerSpec, repo: Path, home: Path) -> RunnerReport: ...
def read_server_auth_state(repo: Path) -> dict[str, ServerAuthState]: ...
```

Finding codes: `BRIDGE_OK`, `DIRECT_HTTP`, `SHARED_PRINCIPAL`, `OWN_FILE_NO_PRINCIPAL`, `SHADOWED_BY_SHARED`, `DRIFT`, `STALE_7890`, `LITERAL_SECRET`, `MISSING_INTERPRETER`, `UNPARSEABLE`, `SERVER_LOG_MODE`, `UNVERIFIED_CALLS`, `OUT_OF_SCOPE`.

`SHADOWED_BY_SHARED`: a runner that reads a shared file has no own entry of the same name, so it would use the shared one. OpenCode and AGY are reported as `OUT_OF_SCOPE` with no file read.

- [ ] **Step 1: Write the failing tests**

```python
PLANTED = "PLANTED-SECRET-VALUE"

@pytest.mark.parametrize("fixture", ["header", "env", "url_userinfo", "nested_toml", "jsonc"])
def test_no_config_value_reaches_output(fixture, capsys): ...       # text and --json
def test_unparseable_config_is_reported_by_path_only(capsys): ...   # parser errors echo text
def test_direct_http_entry_is_reported(): ...
@pytest.mark.parametrize("shared_file", [".mcp.json", "~/.claude.json"])
def test_principal_in_a_shared_file_is_reported(shared_file): ...
def test_stale_7890_is_reported(): ...
def test_log_mode_and_unverified_calls_are_reported(): ...
def test_unreachable_health_is_unknown_not_ok(): ...
def test_missing_interpreter_is_reported(): ...
def test_own_file_entry_without_a_principal_is_reported(): ...
def test_grok_without_its_own_entry_is_reported_as_shadowed(): ...
def test_out_of_scope_runners_are_named_and_not_read(): ...
```

- [ ] **Step 2: Run to verify they fail**, **Step 3: Implement**, **Step 4: Run** the new tests. Expected: PASS.

Exceptions from the parsers are caught and replaced: their messages can quote the file.

- [ ] **Step 5: Commit**

---

### Task 9: W6a hook core and Grok

Claude Code's and Codex's live hook files stay untouched. Grok is the only new runner with hooks (C15). No hook file is generated for Copilot, Command Code, OpenCode or AGY.

**Files:**
- Create: `src/dopemux/runner_hooks/__init__.py`, `events.py`, `translators.py`, `core.py`, `render.py`
- Create: `src/dopemux/commands/runner_hooks_commands.py`
- Modify: `src/dopemux/cli.py` (register the group)
- Modify: `src/dopemux/claude/native_hooks.py:131-191` (`_emit_activity_event` gains `runner: str = "claude"`, recorded in `data`)
- Modify: `.claude/hooks/mcp_health_probe.py:135`, `dcp_denylist_nudge.py:62-70`, `proof_tracking_guard.py:53-60`
- Create (generated): `.grok/hooks/dopemux.json`
- Test: `tests/unit/runner_memory_2b/test_runner_hooks.py`

**Interfaces:**
- Consumes: `file_repo_root`, `tool_edit_path`, `surface_guard_block`, `surface_guard_warnings`, `emit_mcp_health`, `emit_untracked_work_advisory`, Task 2's fixtures, `dopemux-run.sh --fail-open`.
- Produces:

```python
@dataclass(frozen=True)
class NormalizedEvent:
    runner: str
    event: Literal["session_start", "pre_tool", "post_tool", "post_tool_failure", "stop"]
    tool_kind: Literal["file_edit", "patch", "shell", "mcp", "read", "other"]
    tool_name: str
    file_paths: tuple[str, ...]
    command: str | None
    session_id: str | None

def run_hook(runner: str, event: str, stdin: bytes, root: Path) -> tuple[int, str, str]: ...  # exit, stdout, stderr

BLOCK: Mapping[str, Literal["exit2_stderr", "json_deny_exit0"]]  # claude, codex: exit2_stderr; grok: json_deny_exit0
def patch_paths(patch_text: str) -> tuple[str, ...]: ...  # `*** Add|Update|Delete File: <path>` and `*** Move to: <path>`
def shell_red_lane_mentions(command: str, root: Path) -> tuple[str, ...]: ...  # literal red-lane prefixes; warning only
```

Tool tables, from the W0 fixtures: Claude `Edit`, `Write`, `NotebookEdit` (file_edit), `Bash` (shell); Codex `apply_patch` (patch); Grok `run_terminal_command` (shell). Memory tools match `mcp__<server>__<tool>` with `-` or `_` in the server part, and `<server>__<tool>` (C23).

- Produces: `dopemux runner-hooks run --runner NAME --event EVENT`, and `render_runner_hook_file(runner: str) -> str` plus its parity check, both under `runner_hooks/`.
- Produces: `emit_mcp_health(project_root, config_path: Path | None = None)`, defaulting to `.mcp.json`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("runner,event,fixture", ALL_CAPTURED_PAYLOADS)
def test_translator_normalizes_real_payload(runner, event, fixture): ...

@pytest.mark.parametrize("runner,exit_code", [("claude", 2), ("codex", 2), ("grok", 0)])
def test_blocked_edit_uses_the_runners_convention(runner, exit_code): ...  # reason on stderr at 2; JSON deny at 0

def test_apply_patch_paths_reach_the_guard():
    patch = "*** Begin Patch\n*** Update File: services/task-orchestrator/x.py\n@@\n*** End Patch"
    assert patch_paths(patch) == ("services/task-orchestrator/x.py",)
def test_apply_patch_into_red_lane_is_blocked_for_codex(): ...
def test_apply_patch_move_target_is_checked_too(): ...
def test_shell_command_naming_a_red_lane_path_warns_and_does_not_block(): ...
@pytest.mark.parametrize("name", ["mcp__dope-memory__x", "mcp__dope_memory__x", "dope-memory__x"])
def test_memory_tool_names_are_recognized_in_all_three_shapes(name): ...

def test_unknown_tool_with_a_path_field_reaches_the_guard(): ...
def test_shell_tool_is_not_treated_as_a_file_edit(): ...
def test_malformed_payload_exits_0_silently(): ...
def test_capture_records_the_runner_and_no_tool_input(): ...
def test_grok_session_advisories_go_out_once_with_the_first_tool_event(): ...
@pytest.mark.parametrize("runner", ["copilot", "commandcode", "opencode", "agy"])
def test_no_hook_file_is_rendered_for_a_runner_without_hooks(runner): ...
def test_mcp_health_reads_the_runners_own_config(): ...
def test_advisories_use_the_files_repo_not_the_hook_cwd(): ...
def test_generated_hook_files_call_only_the_launcher(): ...  # no bare dopemux, no PATH python
```

- [ ] **Step 2: Run to verify they fail**, **Step 3: Implement**, **Step 4: Run** the new tests and `tests/unit/runner_memory_2a_r2_w09`. Expected: PASS.

Core loads the `.claude/hooks` modules with the same `sys.path` insert `native_hooks.py:22-28` uses; moving them is out of scope. Tool tables hold every name W0 captured. The Claude and Codex `PreToolUse.blocked` fixtures are from W0's first attempt, where the deny was ignored; their payload shape is what the tests use, not their outcome.

- [ ] **Step 5: Commit**

---

### Task 10: W6b Claude Code and Codex onto the core

A mistake here reaches every session in this repo, so outputs are pinned before anything moves.

**Files:**
- Modify: `src/dopemux/claude/native_hooks.py`, `src/dopemux/runner_hooks/translators.py`
- Modify: `.claude/settings.json`, `.codex/hooks.json`
- Modify: `src/dopemux/cli.py:4145-4257`
- Test: `tests/unit/runner_memory_2b/test_hook_output_parity.py`, `golden/`

**Interfaces:**
- Consumes: `run_hook`, the Claude and Codex fixtures.
- Produces: `dopemux runner-hooks install --runner NAME [--global] [--apply]`, replacing `dopemux native-hooks register`. Claude-only behaviour (workflow kernel, orchestrator hooks, plan and skill warnings) stays in `native_hooks.py`.

- [ ] **Step 1: Pin current outputs first**

Commit golden files from the unchanged `native_hooks.py`: stdout and exit code for each of the 11 Claude events and 10 Codex events, including block paths. The test passes before any change.

- [ ] **Step 2: Move the entry point onto the core and swap the commands in both hook files**

Codex moves: W0 saw `.codex/hooks.json` fire and block with the project trusted (C24). This is where Codex's `apply_patch` edits first reach the red-lane guard (C17), so the Codex golden files gain block cases that do not exist today; they are added as new files, and no existing golden file changes.

- [ ] **Step 3: Run**

Run: `.venv/bin/python -m pytest tests/unit/runner_memory_2b/test_hook_output_parity.py -v`. Expected: PASS with no golden file changed.

- [ ] **Step 4: Replace `native-hooks register`**

It writes a `hooks.command[]` shape that differs from the event-keyed `.claude/settings.json`, omits SubagentStart, and never touches `.codex/hooks.json`. Test that `runner-hooks install` output equals the tracked `.claude/settings.json` hook block.

- [ ] **Step 5: Commit**

---

### Task 11: Move Claude Code onto the bridge

The operator's "Later, with 2B" (`AMENDMENT_02.md`). W0 classed Claude `marker` (`CLAUDECODE`), so this runs.

Who else reads `.mcp.json` once it holds bridge entries with no principal: Grok and Command Code, each outranked by its own entry of the same name (Task 5, Step 5); Copilot, never seen to read it (C21) and, if it does, resolved by its own marker. A Claude session started from inside another runner carries two markers and is refused, by design.

Why this is last and separate: the bridge fails closed, so regenerating the tracked `.mcp.json` before tokens exist would cut every Claude session off from memory at merge.

**Files:**
- Modify: `mcp_catalog.yaml`, `src/dopemux/mcp/default_catalog.yaml`
- Modify: `src/dopemux/commands/mcp_commands.py:648-666`, `:667`, `:935`, `:1416`
- Modify: `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py:614`, `:699`
- Modify (generated, in its own commit): `.mcp.json`
- Test: `tests/unit/runner_memory_2b/test_claude_route.py`

**Interfaces:**
- Consumes: `memory_bridge_entries`.
- Produces: catalog key `claude_memory_route: direct | bridge`, default `direct`. `_render_local_entry` honours it. Deterministic from the catalog, not from local keychain state, so parity stays stable.

- [ ] **Step 1: Write the failing tests**

```python
def test_direct_route_renders_as_today(): ...
def test_bridge_route_entry_has_no_principal(): ...
def test_bridge_route_applies_only_where_the_launcher_exists(tmp_repo): ...  # other repos stay direct
def test_task_orchestrator_entry_is_unchanged(): ...
def test_every_mcp_json_reader_is_marker_or_shadowed(): ...
def test_claude_started_from_grok_is_refused_not_misattributed(): ...
```

- [ ] **Step 2: Run to verify they fail**, **Step 3: Implement with the default still `direct`**, **Step 4: Run** the new tests and `_w07`. Expected: PASS. **Step 5: Commit**

- [ ] **Step 6: The flip, last and alone**

One commit: `claude_memory_route: bridge` in both catalogs plus the regenerated `.mcp.json`. J03 holds before it merges. Rollback: revert that commit.

---

### Task 12: W7 docs

**Files:**
- Create: `docs/02-how-to/runner-memory-other-runners.md`
- Modify: `docs/90-adr/adr-mcpint-002-agent-exposure-and-read-plane.md`, `adr-mcpint-003-implicit-context-channels.md` (amendment drafts, status proposed)
- Modify: `mcp_catalog.yaml:357-376` and the default catalog (facade tool count, consumer)
- Modify: `AGENTS.md` section 12.7, `.claude/claude.md` (Claude bridge state, Stop-hook claim)
- Modify: `docs/02-how-to/runner-memory-identity.md`
- Modify: `docs/91-rfc/rfc-2026-10-31-runner-memory-parity-2b.md` (fold in C1-C24 as revision 2)

- [ ] **Step 1: Per-runner how-to**

For Grok, Command Code and Copilot: token, generate, global apply with dry run, folder trust for Grok, live check, rollback. State plainly that Copilot and Command Code have no hooks in 2B, and that OpenCode and AGY are out, each with its W0 finding (operator ruling: partial release is fine). Name Codex's trust step for `.codex/hooks.json` (C24).

- [ ] **Step 2: Correct the facade facts:** 6 registered tools, consumer ChatGPT, not wired to CLI runners.

- [ ] **Step 3: Check**

Run the `docs-frontmatter-guard` pre-commit hook on the changed docs. Expected: PASS. markdownlint may be NOT_RUN (its Node install fails); report it as such.

- [ ] **Step 4: Commit**

---

## Operator steps

| When | Step |
|---|---|
| Now | Authorize the macro revision for Tasks 3-12. Decide PR 1500's 10 open findings |
| Now | Approve Task 0's PR and its audit route (J00 is met) |
| After W0 | Delete the keychain probe item, but not before J02's step that needs it |
| J02 | Run 2A's how-to through step 10: probe item, tokens, image rebuild, ConPort migration 008, generate, live Codex run |
| J03 | Issue `runner:claude`, `runner:grok`, `runner:commandcode` and `runner:copilot` |
| After Task 7 | Dry run, then global apply, per runner. Trust the folder in Grok |
| Before merge | Live acceptance per runner: stored principal is correct. Command Code needs credits for this; without them it ships unaccepted and the how-to says so. Accept both ADR amendments. Choose the audit route |

## Carried findings

- **AGY-1 (PR 1498):** no task supplies a proxy token, so it stays unreachable. It must be decided before anything does.
- **GROK-2 (PR 1498), bare `python`:** closed by Task 4.
- **GROK-1 (PR 1498), unauthenticated `/health`:** Tasks 3 and 8 still read it. No new exposure; stays open.
- **AGY-6 (PR 1498), trailing newline:** closed by PR 1500.
- **PR 1500's `filelock` floor and `st_ino`:** outside 2B. The `st_ino` change is in red-lane server files.

- **W0, not run:** nested Claude and Codex, Claude started from Codex, any runner started from Grok, `PostToolUseFailure` for every runner, and whether a JSON-only deny at exit 0 blocks in Claude Code or Codex. None blocks a task; each is a stated gap for the audit.
- **W0, Copilot hooks:** did not fire headless; cause unknown. Reopening hook parity for Copilot or Command Code is a later wave.
- **W0, operator's shell:** it exports `CLAUDE_CMD` and `CLAUDE_CODE_OAUTH_TOKEN` to every runner. Only the names were recorded. Whether a token should be in every runner's environment is the operator's call and outside 2B.

## Routing

| Work | Runner | Model | Why |
|---|---|---|---|
| Tasks 0, 3-12 | claude-code-agent | `claude-sonnet-5-5`, effort UNKNOWN | bounded implementation against explicit tests; same route as 2A |
| J01 review, Task 5 Step 5, Task 11 flip | supervisor | `claude-opus-5-5`, xhigh | judgment on identity classing and on the highest-blast-radius change |
| Final audit | operator picks, after J04 | UNKNOWN | must differ from the implementer in model and runtime family |
