# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 37: J04 make-test gate fix and final audit route

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-14).

## In answer to

J04-FREEZE requires "no new `make test` failure against main's baseline". The team lead ran full `make test` (`uv run --frozen --extra test pytest tests`, `--timeout=300`, `-p no:cacheprovider`) on head `4fa1b16a2` and on main `479233ea1` (the merge base; the branch is 0 commits behind main), from a Claude Code terminal:

- subject: 39 failed, 11,158 passed, 32 skipped, 3 errors; baseline: 22 failed, 10,188 passed, 32 skipped, 3 errors;
- 17 failures new against the baseline, 0 fixed.

One is `tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet`, ruled expected in Amendment 28. The other 16 are test defects this branch introduced:

1. **15 in `tests/unit/test_mcp_bridge_runtime.py` depend on the caller's environment.** The bridge now checks the runner marker in its environment against `--principal` (`http_stdio_bridge`, `dopemux.auth.runners.markers_present`). The tests pass `--principal runner:codex` and do not clear an inherited `CLAUDECODE`, so from a Claude Code terminal the bridge refuses ("--principal runner:codex does not match the runner marker(s) in the environment (runner:claude)"). With `CLAUDECODE` unset, that file and the W13 file pass (78 passed). CI sets no marker, so CI passed.
2. **1 in `tests/unit/runner_memory_2b/test_w13_review_fixes.py` fails only in the full tree.** `test_an_unlocatable_product_root_refuses` patches `"dopemux.mcp.docker_runtime.product_root"` by string path; after other tests pop `dopemux` from `sys.modules`, that raises `AttributeError: module 'dopemux' has no attribute 'mcp'`. It passes alone.

The same message reported that AGY 1.5.30 cannot audit this subject contained. The diff is 1,181,758 bytes, against AGY's silent cap of about 192 KB per message. A probe with `--add-dir` on a sealed `git archive` export ran with `"permission_mode":"always-proceed"` and 60 tools (shell, file write, web search, browser), then stalled with no step until its 10-minute timeout. It wrote nothing.

The team lead asked:

1. "Will you grant one more correction round so I can fix those 16 test failures in #1533 myself, test files only?"
2. "Shall I run the J04 audit of #1533 with contained Grok on `grok-4.7` instead of AGY?"

Operator (verbatim): "1,2"

The team lead reads this as yes to both.

## Rulings

1. **Budget extension:** one further correction round (9), done as a team-lead edit. No child dispatch (dispatches stay 15 of 15). All other caps are unchanged.
2. **Fix (test files only):**
   - `tests/unit/test_mcp_bridge_runtime.py`: an autouse fixture removes every marker named in `dopemux.auth.runners.RUNNERS` from the environment, so the file behaves the same under CI and under any runner.
   - `tests/unit/runner_memory_2b/test_w13_review_fixes.py`: `test_an_unlocatable_product_root_refuses` patches the module object from `importlib.import_module("dopemux.mcp.docker_runtime")` (the module `mcp_commands` imports at call time), not a string path.
   - No source, docs or other test file changes.
3. **Final audit route (J04):** contained Grok CLI, model `grok-4.7`, effort high, no tools. The same shape as Wave 2A and PR #1542: system-prompt override, the disallowed-tool list, `--deny` on every tool family, no subagents, no web search, max 2 turns. A content-free probe must show `init.tools == []` before the real run. The prompt carries the whole PR diff if it fits grok-4.7's context, which is UNKNOWN until a size probe. Otherwise it carries every non-`proof/` change plus all amendments, and the proof states which paths were in scope. One run. Grok is a different family from every implementer in this wave (Claude Code). The AGY route is not used.

## Acceptance (the team lead re-runs these)

- The two files pass with and without `CLAUDECODE` set.
- Full `make test` on the new head, from a Claude Code terminal, against the `479233ea1` baseline: no new failure apart from the Amendment 28 catalog guard.
- `git diff --check` clean; no home path, user name or email in tracked files.

## Still pending

Amendment 34's reading of "do all - best/highest quality option" and Amendment 35's same-dispatch resume of W15 were surfaced for ratification and have not been answered. They are not ratified.

## Counters

Child dispatches 15 of 15. Correction rounds 9 of 9 (this extension). Intermediate audits 0.

## Rollback

`git revert` the fix commit and the commit that adds this file.
