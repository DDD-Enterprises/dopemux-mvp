# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 30: W13 return, two team-lead corrections, acceptance

**Status:** RECORDED BY THE TEAM LEAD (2026-12-11) under the operator's "fix both" (Amendment 29). No new operator words.

## W13 return

One child (Claude Code `developer` subagent, requested model `sonnet`, observed model UNKNOWN, advisor calls 0) implemented Amendment 29 and returned **NEEDS_SUPERVISOR** with the diff uncommitted and two blockers:

1. 56 tests in `tests/unit/runner_memory_2a_r2_w04/` (41) and `tests/unit/test_mcp_bridge_runtime.py` (15), both outside its test allowlist, now fail. They run `http_stdio_bridge.main` from a temp checkout, so the new backend preparation refuses (`LAUNCH_ROOT_NOT_GIT`). An inert stand-in for `launcher.bridge_backend`, next to the `runtime_session` stand-in they already use, makes them pass.
2. The ruled call `resolve_launch_root(None, cwd, service)` requires `.mcp.json` to hold the `mcp launch` entry for the service, which since W11F it does not. The child widened the launcher's managed check to also accept the exact bridge entry, and asked for a ruling.

## Team-lead rulings and edits (not a child dispatch, not a correction round)

**Blocker 2 overruled; the ruling's own error corrected.** The bridge's existing contract (Wave 2A, `test_mcp_bridge_runtime.py` fixture: "URL entries are valid: bridge protection must not require launcher entries") is that it works whatever `.mcp.json` holds, including none (Codex, Grok and Copilot read their own configs). Amendment 29 was wrong to name `resolve_launch_root`; the child's widening would still have refused projects with URL entries or no `.mcp.json`. Edit: `bridge_backend` now takes the git top-level of `cwd` directly (`_git_toplevel`, refusing with `LAUNCH_ROOT_NOT_GIT`), and the launcher's managed check is restored byte-for-byte, so `dopemux mcp launch` is not widened. The W13 tests that named the widened check were replaced by: the bridge preparation works with no `.mcp.json`, URL entries, or a hand-written entry; and `mcp launch` still refuses a bridge entry.

**Blocker 1 accepted.** The inert stand-in was added to the w04 `conftest.py` and to the `runtime_case` fixture of `test_mcp_bridge_runtime.py`. These suites test protocol and runtime qualification after preparation; the real preparation is covered by `test_w13_review_fixes.py`.

**Correction to Amendment 29's P1 text.** It said the bridge "writes none" (no attach record). That is wrong: `bridge_runtime.runtime_session` already attaches for the whole session. The new attach in `bridge_backend` also covers the start-up window before that, and both records are removed on exit. Issued amendments are not rewritten; this note governs.

The child's other notes are accepted: doctor reports `DRIFT` when a home-level entry's launcher script is gone; `--root` resolves to the git top-level of the directory given; the identity how-to paragraph sits under "Before step 10. What the bridge checks when it starts". Still open (outside W13): `docs/02-how-to/runner-memory-other-runners.md` and the worktree `.claude/CLAUDE.md` still describe the Claude route as `direct`, stale since W11F.

## Validation (team lead, after the edits)

All with `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset.

| Check | Result |
|---|---|
| `tests/unit/runner_memory_2b`, `runner_memory_2a_r2_w07`, `runner_memory_2a_r2_w04`, `test_mcp_bridge_runtime.py`, `tests/test_mcp_config_generation.py`, `test_mcp_launcher.py`, `test_mcp_runtime_launcher.py`, `test_mcp_launcher_render.py`, `test_task_orchestrator_launcher.py`, `test_mcp_reap.py`, `test_mcp_config_repair.py`, `test_docs_no_envrc_recipe.py`, `tests/mcp` | 1648 passed, 1 failed |
| The one failure | `test_live_catalog_files_are_untouched_by_this_packet`, ruled expected in Amendment 28 |
| `dopemux-run.sh --root <worktree>` from a folder outside any git repo | exit 0; working directory unchanged; the worktree's interpreter and `src` used |
| `dopemux-run.sh` without `--root` from that folder | exit 2 with the old message (unchanged behaviour) |
| `sh -n`, `git diff --check`, privacy scan of changed files | clean |
| Full-tree `make test`, lint, type-check | NOT_RUN |

## Counters

Child dispatches 13 of 13 (all used). Correction rounds 6 of 6 (all used). Intermediate audits 0. The final audit is held for J04, which now waits for: the push of this work (operator), answers on the two review threads, and the bot reviews of the new head settling.

## Rollback

`git revert` the W13 commit and the commit that adds this file. The bridge then again needs a running sidecar, and home-level entries again work only inside dopemux-mvp checkouts.
