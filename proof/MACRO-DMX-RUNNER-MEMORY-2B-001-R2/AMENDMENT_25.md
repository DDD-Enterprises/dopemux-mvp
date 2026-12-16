# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 25: W11F return verified; team-lead edit to one test outside its surface

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-09).

**In answer to (verbatim, the team lead's question):** "W11F's flip breaks one test outside its 7 allowed files: tests/unit/test_mcp_commands_catalog.py:83 still renders .mcp.json without repo_root, so it expects the old direct form. It passes on clean HEAD. The fix is one argument (repo_root=repo_root). How should it be fixed?"

**Operator's answer (verbatim):** "Team-lead edit (Recommended)"

## Return

The W11F child (`TP-DMX-RUNNERMEM2B-R2-W11F-CLAUDE-BRIDGE-FLIP-001`, Sonnet 5.5, medium effort, background) returned `READY_FOR_AUDIT` from HEAD `154667071`. Observed model: UNKNOWN (no runtime receipt). Advisor calls: 0. It left 7 files uncommitted, all inside the Amendment 24 surface:

- `mcp_catalog.yaml`, `src/dopemux/mcp/default_catalog.yaml`: `claude_memory_route: direct` -> `bridge`. The two files are identical (`cmp` exit 0).
- `.mcp.json`: only `conport` and `dope-memory` change, from `${DOPEMUX_BIN:-dopemux} mcp launch <name>` to the `sh -c "exec .../scripts/runner/dopemux-run.sh --fail-closed -- -m dopemux.mcp.http_stdio_bridge"` form with `--server <name>`. `task-orchestrator` is unchanged.
- `src/dopemux/mcp/fleet_catalog.py`: `render_per_worktree_mcp_json` takes keyword-only `repo_root: Path | None = None`; `validate_generated_mcp_json_parity` passes it. Nothing else in that file changed.
- `tests/unit/runner_memory_2b/test_claude_route.py`, `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py`, `tests/unit/test_mcp_fleet_catalog.py`: only the route and `repo_root` asserts named in Amendment 24 changed. No assertion was deleted.

The child ran the named tests before any code change: 4 failed, 119 passed.

## Team-lead verification (re-run, not taken from the child's report)

The child's `commit.verify` did not include `tests/unit/test_mcp_commands_catalog.py`. The team lead ran it.
`test_committed_mcp_json_matches_root_catalog_defaults` failed after the flip and passes on a clean `git archive` of HEAD (33 passed). It renders `.mcp.json` without `repo_root`, so it still expected the direct form.

## Ruling

1. **Team-lead edit.** `tests/unit/test_mcp_commands_catalog.py:83` now passes `repo_root=repo_root` to `mcp_commands._build_local_mcp_json`. This is the only change in that file. It is the same change Amendment 24 allowed in `test_mcp_fleet_catalog.py`.
2. W11F's open items stay open; this amendment does not rule on them:
   - The stdio-launcher test in `test_generator_gate.py` still has a name and docstring saying Claude Code gets `dopemux mcp launch` entries. Its asserts are still correct, because that check renders without `repo_root`.
   - `generate_fleet_output_files` and the profile projection still render the direct form (left open by Amendment 24).
   - The packet's commit message and allowlist still list three files; Amendment 24 overrides them to seven, and this amendment adds the eighth.

## Validation after the edit (team lead, worktree root, `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset)

| Check | Result |
|---|---|
| `pytest tests/unit/runner_memory_2b tests/unit/runner_memory_2a_r2_w07 tests/unit/test_mcp_fleet_catalog.py tests/arch/test_mcp_fleet_catalog_contract.py tests/unit/test_mcp_launcher_render.py tests/unit/test_mcp_commands_catalog.py tests/unit/test_mcp_bridge_runtime.py tests/mcp` | 1296 passed, 1 failed |
| The one failure | `tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet`, which already failed before W11 (Amendment 21) |
| `cmp mcp_catalog.yaml src/dopemux/mcp/default_catalog.yaml` | exit 0 |
| `git diff --check` | exit 0 |
| Privacy scan of the diff (home paths, user name, e-mail pattern) | none found |
| `git status --short` | the 7 surface paths plus `tests/unit/test_mcp_commands_catalog.py` |

The final audit is NOT_RUN and held for J04.

## Counters

Child dispatches 12 of 13 (unchanged; W11F was the 12th). Correction rounds 5 of 6 (unchanged; this edit is not a correction round). Intermediate audits 0. The final audit is still held for J04.

## Rollback

`git revert` the W11F commit; this puts the route back to `direct` and undoes the one-line test edit. `git revert` the commit that adds this file to remove the record.
