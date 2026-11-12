# W04 return — bridge principal resolution and the tracked launcher

**Status**: READY_FOR_AUDIT (child's word; acceptance is not the team lead's). Audit NOT_RUN, held for J04.
**Commit**: `23e594f44` on `feat/runner-memory-2b-r2`. Rollback: `git revert 23e594f44`.
**Route**: requested `claude-code-agent` / `claude-sonnet-5-5` / effort UNKNOWN (Agent tool selector `sonnet`, `developer` agent, fresh context). Observed model UNKNOWN: no runtime receipt.

## Attempts

| Round | Result | Duration | Subagent tokens | Tool uses | Advisor calls |
|---|---|---|---|---|---|
| First attempt | NEEDS_SUPERVISOR: two files outside the write surface (C07) | 308,911 ms | 119,835 | 31 | 0 |
| Correction round (Amendment 02) | READY_FOR_AUDIT | 89,230 ms | 131,724 | 7 | 0 |

Caps: 90 min, 1,000,000 tokens, 200 tool uses. The retry was not used.

## Team lead's checks (re-run, not taken from the child)

| Command | Exit | Bucket |
|---|---|---|
| `pytest tests/unit/runner_memory_2a_r2_w04 tests/unit/runner_memory_2a_r2_w07 tests/unit/runner_memory_2b`, supervisor shell (`CLAUDECODE` set) | 0 | PASS, 217 passed |
| Same, with the four runner marker names unset (as in CI) | 0 | PASS, 217 passed |
| `pytest` W03's suites plus catalog, config-generation, `tests/arch`, `tests/mcp`, `tests/test_dcp_surface_guard.py`, both environments | 1 | FAIL, 891 passed, 1 skipped, 1 failed: the known guard test below, not caused by W04 |
| `sh -n scripts/runner/dopemux-run.sh` | 0 | PASS |
| `git ls-files -s scripts/runner/dopemux-run.sh` | — | PASS, mode 100755 |
| `cmp mcp_catalog.yaml src/dopemux/mcp/default_catalog.yaml` | 0 | PASS |
| `git diff --check` | 0 | PASS |
| `git status --porcelain` before commit | — | PASS: every path inside the allowlist as widened by Amendment 02 |
| References to the renamed test outside proof bundles | — | none (one in PR 1498's archived audit prompt, which is a record) |

The supervisor read the bridge diff and the launcher. `resolve_principal` follows the eight rows; each refusal names the fix. The launcher tries the checkout's `.venv`, then the main checkout's `.venv` with the worktree's `src` first, never `python` from PATH.

## Known failure carried to J04

`tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet` asserts that `mcp_catalog.yaml` is not in `git diff origin/main...HEAD`. It fails on every branch that changes the catalog: W03 does (plan Task 3), and W11, W12 and W11F will. It began failing here once W03's catalog change was committed; W03's own wider run passed because that edit was still uncommitted. 2A hit the same test and the operator ruled in 2A's Amendment 05 to leave it and disclose it. For 2B it is a J04 item: under "no new failure against main's baseline" it counts as new, so it needs the operator's ruling again or a fix.

## Judgement calls accepted (Amendment 02)

- A malformed launcher call exits 64, not 2.
- `MEMORY_BRIDGE_PYTHON` and `MEMORY_BRIDGE_MODULE` are removed; no other user found.
- `test_should_use_the_interpreter_the_legacy_bridge_mode_uses` is renamed `test_should_never_use_python_from_path_for_a_memory_bridge_entry`, because its old name now states the opposite of what it checks.

## Incident

After the W04 commit, a stray `git checkout 7b9abfe10` appended to the supervisor's commit command detached the build worktree's HEAD at W03's commit for under a minute. The branch never moved (`feat/runner-memory-2b-r2` stayed at `23e594f44`), no commit or file was lost, and the untracked `AMENDMENT_02.md` was untouched. The supervisor checked out the branch again and re-ran the W04 suites: 217 passed.
