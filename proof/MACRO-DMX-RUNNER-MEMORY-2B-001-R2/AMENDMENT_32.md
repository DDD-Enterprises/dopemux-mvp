# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 32: W14 return and acceptance

**Status:** RECORDED BY THE TEAM LEAD (2026-12-11) under the operator's "A" (Amendment 31). No new operator words.

## W14 return

One child (Claude Code `developer` subagent, requested model `sonnet`, observed model UNKNOWN, advisor calls 0) returned **READY_FOR_AUDIT** with no blockers and nothing committed. It implemented the five rulings inside the allowlist:

1. `mcp_json.render_catalog_entry` and `plan_mcp_json_repairs` take `repo_root`; the default renderer passes the catalog's `claude_memory_route` and the root; `config_repair.plan_repair` passes `repo_root`.
2. and 3. New `src/dopemux/private_files.py` (`replace_atomically`, `write_text_private`, `copy_preserving_mode`): temp file `O_EXCL` at `0600`, fsync, `fchmod` to the destination's mode (or `0600` when new), rename; removed on any error. Used by `runner_hooks_install` (settings file and `.bak`) and `write_home_config` (backup, TOML, JSON; same bytes as before). `_atomic_write_json` is unchanged for its other callers.
4. `runner_doctor` adds `MEMORY_ENTRY_MISSING` per memory server with no entry in the files a runner reads; Claude is expected to have them only when the catalog route is `bridge`.
5. `auth_unverified_calls` accepts an integer or the servers' caller-to-count mapping; only the total is kept.

## Team-lead rulings on the child's design notes

- Accepted: `MEMORY_ENTRY_MISSING` is withheld when one of the runner's files is unparseable (it already reports `UNPARSEABLE`, and that file may hold the entry).
- Accepted: if the catalog cannot be read, the doctor treats Claude's route as `direct`; this only withholds the new Claude expectation, and the catalog error is reported elsewhere.
- Noted for the operator: `doctor --runners` now reports `ATTENTION` for an in-scope runner with no memory entries, including a runner that is not installed. That is what the finding asked for.

## Validation (team lead)

All with `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset, the worktree's `.venv`.

| Check | Result |
|---|---|
| Acceptance suites from Amendment 31 plus `test_task_orchestrator_launcher.py` and `test_docs_no_envrc_recipe.py` | 1685 passed, 1 failed |
| The one failure | the catalog guard ruled expected in Amendment 28 |
| Repair plan against this worktree's real `.mcp.json` (read-only, file hash unchanged) | with `repo_root`: no changes; without it (the old behaviour): `CATALOG_FIELD_DRIFT` for conport and dope-memory |
| `private_files` under umask `022` in a scratch folder | a `0600` file stays `0600`, its backup is `0600`, a new file is `0600`, no temp file left |
| `git diff --check`, privacy scan of new files | clean |
| Full-tree `make test`, lint, type-check | NOT_RUN |

## Counters

Child dispatches 14 (13 + 1 extension, all used). Correction rounds 7 (6 + 1 extension, all used). Intermediate audits 0. The final audit is held for J04, which waits for the push (operator), answers on the five threads, and the bot reviews of the new head settling.

## Rollback

`git revert` the W14 commit and the commit that adds this file.
