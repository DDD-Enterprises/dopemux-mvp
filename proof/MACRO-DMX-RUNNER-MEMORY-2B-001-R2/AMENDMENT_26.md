# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 26: W11F open items closed (team-lead edit)

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-09).

## In answer to

The team lead listed two open items after W11F (Amendments 24 and 25):
1. The stdio-launcher test in `test_generator_gate.py` had a name and docstring that still described `dopemux mcp launch` entries for the tracked `.mcp.json`.
2. The fleet preview (`generate_fleet_output_files`) and the profile projection (`generate_profile_output_files`) still rendered the direct form after the flip.

Operator (verbatim): "1,2 then push"

## Ruling

Both items are fixed by a team-lead edit. This is not a child dispatch and not a correction round.

1. The test is renamed to `test_should_render_the_launcher_entries_when_no_repo_root_is_given`. Its docstring now says the launcher form holds only without `repo_root`, and that the tracked `.mcp.json` is rendered for this checkout. No assertion changed.
2. `generate_fleet_output_files` gains a keyword-only `repo_root: Path | None = None` and passes it to `render_per_worktree_mcp_json`. `generate_profile_output_files` passes its existing `repo_root` to `render_per_worktree_mcp_json` and passes `claude_memory_route` and `repo_root` to `_render_local_entry` for per-worktree profile servers. `dopemux mcp generate --agent-matrix` passes the checkout from `get_repo_root(fallback_cwd=False)`. If a caller passes no `repo_root`, the output is unchanged.

## Files

- `src/dopemux/mcp/fleet_catalog.py`
- `src/dopemux/commands/mcp_commands.py`
- `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py` (rename and docstring only)
- `tests/unit/runner_memory_2b/test_claude_route.py` (3 new tests)

## Validation (team lead)

| Check | Result |
|---|---|
| `test_claude_route.py` | 20 passed |
| Control: the new tests on a clean `git archive` of HEAD | 2 failed (both bridge tests), 18 passed; the "stays direct" guard passes on HEAD as expected |
| runner_memory_2b, runner_memory_2a_r2_w07, test_mcp_fleet_catalog, test_mcp_commands_catalog, test_mcp_profile_rendering, arch fleet contract, test_mcp_launcher_render, tests/mcp | 1264 passed, 1 failed |
| The one failure | `tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet`, which already failed before W11 (Amendment 21) |
| `git diff --check`, privacy scan | clean |

All runs had `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset.

## Counters

Child dispatches: 12 of 13 (unchanged). Correction rounds: 5 of 6 (unchanged). Intermediate audits: 0. The final audit is still held for J04.

## Rollback

`git revert` the commit that adds this file. Without the flip context, `generate_fleet_output_files` and `generate_profile_output_files` then render the direct form again.
