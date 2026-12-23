# W09 return — runner-neutral hook core and Grok hooks

**Status**: READY_FOR_AUDIT (child's word; acceptance is not the team lead's). Audit NOT_RUN, held for J04. One finding from the team lead's own probe is OPEN (below) and holds W10's dispatch.
**Commit**: `63cb66744` on `feat/runner-memory-2b-r2` (11 files, all in the W09 allowlist). Rollback: `git revert 63cb66744`. Nothing is pushed.
**Route**: requested `claude-code-agent` / `claude-sonnet-5-5` / effort UNKNOWN (Agent tool selector `sonnet`, fresh context). Observed model UNKNOWN: no runtime receipt.
**Rules in force**: the W09 packet, Amendment 03 (T08-T10) and Amendment 04 (T11-T12).

## Attempts

| Round | Result | Duration | Subagent tokens | Tool uses | Advisor calls |
|---|---|---|---|---|---|
| First attempt | NEEDS_SUPERVISOR: Grok hook-file shape not evidenced (B1, C07) | 699,534 ms | 223,908 | 48 | 0 |
| Correction round (Amendment 04) | READY_FOR_AUDIT | 69,536 ms | 237,937 | 5 | 0 |

Caps: 120 min, 1,500,000 tokens, 250 tool uses. The retry was not used. The correction round is spent.

- The figures are the harness notifications' own. Whether the second token figure is cumulative is UNKNOWN; either reading is under the cap.
- Advisor calls are counted from the child's transcript, not from its report: 44 Bash, 8 Read, 1 Write, 2 hand-backs, and no advisor or agent call.

## Team lead's checks (re-run, not taken from the child)

All from the worktree root with the main checkout's `.venv` and `PYTHONPATH=src`.

| Command | Exit | Bucket |
|---|---|---|
| `pytest tests/unit/runner_memory_2b/test_runner_hooks.py` (packet verify 1), clean environment | 0 | PASS, 103 passed |
| `pytest tests/unit/runner_memory_2a_r2_w09 tests/test_dcp_surface_guard.py tests/unit/dcp_surface_guard tests/unit/runner_memory_2b/` (verify 2), clean environment | 0 | PASS, 509 passed |
| Same, with `CLAUDECODE=1` | 0 | PASS, 509 passed |
| `git diff --check` | 0 | PASS |
| `git status --porcelain -uall` against the write surface, before the commit | — | PASS: no path outside it; 11 staged, 11 in the allowlist |
| `flake8 --select=E9,F` on the new package, the command file, the test file and `mcp_health_probe.py` | 0 | PASS |
| `runner_hook_file_in_parity("grok", ".")` | — | PASS, True |
| Scan of the new files for a home path, user name or e-mail address | — | PASS, none |
| The child's 14 neighbour suites, at `63cb66744`, clean environment (`PATH=/usr/bin:/bin`) | 1 | FAIL, 292 passed, 1 failed (below) |
| `tests/arch/test_mcp_fleet_catalog_contract.py tests/arch/test_service_env_contract.py`, at `63cb66744` | 0 | PASS, 80 passed |
| Full `make test` | — | NOT_RUN |
| A live Grok, Claude Code or Codex session through the core | — | NOT_RUN (J04) |

The one neighbour failure is `tests/test_cli.py::TestCLI::test_status_command_all_metrics` (`FileNotFoundError`). It is the stripped `PATH` of the team lead's clean run, not W09: the test fails the same way on the main checkout (`75dacb43f`, no W09 code) under that `PATH`, and passes here in the session environment. The child reported 293 passed in its own environment.

The team lead read the diff twice. Every block decision is `surface_guard_block`'s; `core._guard_block` asks it once per path as `("Write", {"file_path": path})`. `file_repo_root` appears only in the post-tool advisories (`core.py:169`).

## OPEN finding: a read is treated as an edit

Found by the team lead's probe after the commit. The child had named the consequence in judgement call 6 of its first hand-back; the team lead did not pick it up when writing Amendment 04.

`translators.translate` gives `file_paths` to every tool that carries `file_path` or `notebook_path`, whatever the tool. The core then treats those paths as edits. Probe at `63cb66744`, red-lane path `scripts/batch_resolve_and_merge.py`, with `Edit` as the control:

| Runner | Tool | Input key | Core | Today's Claude hook (`native_hooks.py:505`, real tool name) |
|---|---|---|---|---|
| claude | `Edit` (control) | `file_path` | blocked, exit 2 | blocked |
| claude | `Read` | `file_path` | **blocked, exit 2** | allowed |
| claude | `NotebookRead` | `notebook_path` | **blocked, exit 2** | allowed |
| claude | `Grep` | `path` | allowed | allowed |
| codex | `read_file` | `file_path` | **blocked, exit 2** | allowed |
| grok | `read_file` or `Read` | `file_path` | **denied (JSON)** | not applicable |
| grok | `read_file` | `path` | allowed | not applicable |

The same cause has two more symptoms:

- A `Read` of `.mcp.json` gets the contract-surface warning through the core (baseline: 1 warning for `Edit`, 0 for `Read`).
- The post-tool proof-tracking and facade-denylist nudges run for any tool with a path. Today they run only after `Edit` or `Write` (`native_hooks.py:598`).

What it means:

- **Now**: only Grok runs on the core. A Grok read tool is denied on a red-lane file only if its input names the file under `file_path` or `notebook_path`. The key Grok's read tools use is UNKNOWN; the saved Grok page says its edit tools use `path`.
- **After W10 as issued**: Claude Code and Codex move onto the core, and a Claude `Read` of any red-lane file would be blocked. The red lane covers all of `services/task-orchestrator/` and `src/conport/` and most of `.github/workflows/`.
- W10's parity test would not see it. The W0 Claude fixtures hold only `Bash`, `ToolSearch` and the probe tool, so no golden file covers a `Read`.

The behaviour follows the plan's Review Focus 5 ("A new tool name with a path in its payload still reaches the guard") and W09's tests pin it in four places, each using a tool name that is in no table with a `file_path` input (`test_runner_hooks.py:214`, `:316`, `:419`, `:579`). That file is outside W10's write surface. Changing the behaviour changes a packet rule, so it needs the operator's word. W10 is not dispatched until that ruling is recorded.

## Blockers from the first attempt

- **B1** (Grok hook-file and reply shape not evidenced): closed by Amendment 04, part 1, from the Grok hooks page saved during W0. No code change.
- **B2** (informational): Grok's compatibility mode may also load this repo's `.claude/settings.json` hooks, so a Grok session could run both hook sets. Not W09's to change. Carried to W10 and J04.

## Judgement calls (the child's; none overruled)

1. `runner` is written into capture data, and into the heartbeat key, only when the runner is not `claude`. A 2A test pins Claude's payload keys to exactly three.
2. `dcp_denylist_nudge.py` and `proof_tracking_guard.py` are in the write surface and unmodified. The core hands them the file's own repo root and real path, which their existing code already handles; a test proves the advisory lands on the file's repo.
3. Hook helper modules load from the code's own checkout, not from the hook's cwd or the payload's root.
4. The guard accepts only `Edit`, `Write` and `NotebookEdit`, so the core asks it as `Write` with one `file_path` per call.
5. For `.grok/config.toml` and `.codex/config.toml`, the health probe assumes `[mcp_servers.<name>]` tables where a `url` means HTTP. Not live-verified.
6. `--runner` and `--event` are plain options and a missing one exits 0, because a usage error exits 2 and exit 2 blocks in Claude Code and Codex.
7. T12's key rule is a substring match on the lower-cased top-level key. A key such as `profile` also matches. That is the amendment's wording; it can only over-block a Grok edit whose input holds a red-lane path under such a key.
8. Grok's session advisories go out once, with the first tool event that is not blocked, using the existing heartbeat limiter with a 24-hour window. No new state file.

## Carried to J04

- A live Grok edit of a red-lane file through `search_replace`, `hashline_edit` or `write` (T11, T12): NOT_RUN.
- A live Grok read of a red-lane file is not denied: NOT_RUN.
- The input key of Grok's default-toolset `search_replace`: UNKNOWN.
- Grok compatibility loading of `.claude/settings.json` hooks (B2).
- The health probe's TOML assumption (judgement call 5).
- Standing items: the catalog test `test_live_catalog_files_are_untouched_by_this_packet`, and moving this R2 package from `task-packets/` to `proof/` before any push.
