# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 19: W08 return verified and committed

**Status:** TEAM-LEAD RECORD. Nothing here changes a packet rule. The W08 dispatch was on the operator's words "1, dispatch w08" (2026-12-09). The commit follows the same pattern as W05 and W06: the team lead verifies the return and commits by explicit pathspec. Nothing is pushed without the operator.

## 1. W08 return

The child `a84578d54ec3d185f` (Sonnet 5.5, medium effort, packet `TP-DMX-RUNNERMEM2B-R2-W08-RUNNER-DOCTOR-001`) returned `READY_FOR_AUDIT`. Observed model: UNKNOWN (no runtime receipt). Advisor calls: 0. Attempts: 1, with one fix to a test assertion the child wrote.

**Files:** `src/dopemux/commands/mcp_commands.py` (+36, 0 deletions: the `doctor` command's `--runners` and `--json` path and a `_mcp_doctor_runners` helper), new `src/dopemux/mcp/runner_doctor.py` (486 lines), new `tests/unit/runner_memory_2b/test_runner_doctor.py` (50 tests), new `tests/unit/runner_memory_2b/doctor_fixtures/` (6 files, all fake values using `PLANTED-SECRET-VALUE`).

## 2. Team-lead checks (re-run, not taken from the child)

| Check | Result |
|---|---|
| `pytest tests/unit/runner_memory_2b/test_runner_doctor.py` | 50 passed, exit 0 |
| `pytest tests/unit/runner_memory_2b/ tests/unit/test_mcp_doctor_repo_aware.py tests/unit/test_mcp_commands_catalog.py tests/unit/test_mcp_fleet_catalog.py tests/arch/test_mcp_fleet_catalog_contract.py tests/unit/test_mcp_launcher_render.py` | 1006 passed |
| `git diff --check` (with the new files intent-added) | exit 0 |
| Privacy scan of the diff and new files (home paths, user name, e-mail) | none found |
| `git status --short` | only the four paths above |
| `_fetch_health` and `_health_port` in `mcp_commands.py` | still one definition each, not edited; the doctor reuses them (T03, T05) |

## 3. Rulings on the child's open items

1. `tests/unit/test_mcp_doctor_repo_aware.py` was not touched, because the CLI tests live in `test_runner_doctor.py`. **Accepted.** It still passes.
2. Which config files the doctor reads for each runner was the child's choice, because the plan does not list them (Claude: `.mcp.json` and `~/.claude.json`; Codex: `.codex/config.toml` and `~/.codex/config.toml`; Grok: `.grok/config.toml`, `~/.grok/config.toml` and the two shared files; Command Code and Copilot: the home file from `home_config_path`). **Accepted.** These match the writers from W05 to W07.
3. A `/health` value outside the documented words prints `unexpected`, and a missing field prints `missing`. **Accepted** (T06).
4. A memory entry that is neither the bridge nor a direct URL is reported as DRIFT. **Accepted**, recorded as an interpretation.
5. `STALE_7890` flags any entry that mentions `:7890`, not only task-orchestrator entries. **Accepted.** Port 7890 is held by another project, so any memory entry that names it is stale.
6. `LITERAL_SECRET` is judged by key name, plus userinfo in a URL and `--token=` style arguments. Only the key name is printed. **Accepted.**
7. `--runners` exits 0 whenever the report is produced. **Accepted**: the doctor reports and does not gate.
8. `MISSING_INTERPRETER` checks only the entry's `command`. **Accepted.**

## Counters

Child dispatches 9 of 13 (W08 is the ninth). Three packets remain (W11, W11F, W12). If every one is a child dispatch, the total reaches 12 of 13. Correction rounds 5 of 6 (unchanged). Intermediate audits 0. The final audit is held for J04.

## Rollback

`git revert` the commit that adds this file and the W08 commit. W08 then returns to NOT_RUN.
