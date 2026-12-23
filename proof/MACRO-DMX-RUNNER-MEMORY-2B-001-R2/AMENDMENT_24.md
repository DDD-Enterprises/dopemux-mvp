# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 24: W11F write surface widened for the repo_root parity fix and the pre-flip tests

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-09).

**In answer to (verbatim, the team lead's option 1):** "**Recommended: amend, then dispatch.** Amendment 24 would add `src/dopemux/mcp/fleet_catalog.py` (pass `repo_root` through the renderer and the parity check) and the 3 old-state tests to W11F's allowed files. The child may update only the assertions that are about the route. Then I dispatch W11F as the 12th of 13 child dispatches, Sonnet 5.5, medium effort. This doesn't use a correction round, which stays at 5 of 6."

**Operator's answer (verbatim):** "1"

## Why

The team lead ran a dry run of W11F on a scratch export of HEAD `fb6ce9239`. It set `claude_memory_route: bridge` in both catalogs and regenerated `.mcp.json` with `mcp_commands._build_local_mcp_json(defaults, catalog, repo_root=<root>)`. The catalogs were identical (`cmp`). `conport` and `dope-memory` rendered as `sh` bridge entries, and `task-orchestrator` was unchanged. The suites in W11F's `commit.verify`, plus `tests/arch/test_mcp_fleet_catalog_contract.py` and `tests/unit/runner_memory_2b`, gave **5 failed, 1014 passed, 9 skipped**. All 5 are outside W11F's three-file `write_surface`:

| Test | Cause |
|---|---|
| `tests/unit/runner_memory_2b/test_claude_route.py::test_default_catalog_route_is_direct` | asserts the pre-flip route |
| `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py::test_should_render_the_default_claude_code_entries_as_the_stdio_launcher` | its committed-file check renders without `repo_root` (pre-flip) |
| `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py::test_should_not_wire_the_claude_code_bridge_function_into_any_default_path` | asserts the route is `direct` and no `sh` entry |
| `tests/unit/test_mcp_fleet_catalog.py::test_root_catalog_defaults_render_committed_mcp_json` | `fleet_catalog.render_per_worktree_mcp_json` has no `repo_root`, so it renders the direct form |
| `tests/arch/test_mcp_fleet_catalog_contract.py::test_generated_mcp_json_parity_is_checked_against_catalog_renderer` | `validate_generated_mcp_json_parity` calls that renderer without `repo_root` |

The last two are the gap Amendment 21 recorded ("W11F must pass `repo_root` and check fleet parity").

## Ruling

1. **Write surface.** W11F's `write_surface` and allowlist are now these seven paths:
   - `mcp_catalog.yaml`, `src/dopemux/mcp/default_catalog.yaml`, `.mcp.json` (unchanged)
   - `src/dopemux/mcp/fleet_catalog.py`
   - `tests/unit/test_mcp_fleet_catalog.py`
   - `tests/unit/runner_memory_2b/test_claude_route.py`
   - `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py`
2. **`fleet_catalog.py`, only these two functions:**
   - `render_per_worktree_mcp_json(server_names, catalog, *, repo_root: Path | None = None)` passes `repo_root=repo_root` to `mcp_commands._build_local_mcp_json`. The default stays `None`, so existing callers render as before.
   - `validate_generated_mcp_json_parity(repo_root)` passes `repo_root=repo_root` to that renderer.
   - `generate_fleet_output_files` and the profile projection (`local_payload`) are **not** changed. Whether the fleet preview should show the bridge form is an open item for the team lead.
3. **Tests, only these named tests; only assertions about the route or `repo_root` may change:**
   - `test_claude_route.py::test_default_catalog_route_is_direct`: renamed to `test_default_catalog_route_is_bridge`, and asserts `bridge`.
   - `test_generator_gate.py::test_should_render_the_default_claude_code_entries_as_the_stdio_launcher`: the per-entry stdio-launcher checks (no `repo_root`) stay. Only the committed `.mcp.json` comparison gains `repo_root=REPO_ROOT`.
   - `test_generator_gate.py::test_should_not_wire_the_claude_code_bridge_function_into_any_default_path`: the `inspect.getsource` loop stays unchanged. The default-route block now asserts the route is `bridge`, `conport` and `dope-memory` render with `command == "sh"` when `repo_root=REPO_ROOT`, and `task-orchestrator` does not. The test may be renamed to say the bridge is reached only through the catalog route.
   - `test_mcp_fleet_catalog.py::test_root_catalog_defaults_render_committed_mcp_json`: passes `repo_root=REPO_ROOT`. `test_fleet_renderer_matches_existing_mcp_command_renderer` may pass `repo_root=REPO_ROOT` to both sides. No other test in that file changes.
   - No assertion may be deleted to make a test pass. Any other failing test is a blocker (`NEEDS_SUPERVISOR`).
4. **Regenerating `.mcp.json`.** `dopemux mcp init|start|ensure` stays forbidden (C10). The child writes the file from the in-process renderer: `json.dumps(mcp_commands._build_local_mcp_json(defaults, catalog, repo_root=<worktree root>), indent=2) + "\n"`, where `defaults` is `catalog["defaults"]["per_worktree"]`. The only diff to `.mcp.json` should be the `conport` and `dope-memory` entries.
5. **Verify.** `commit.verify` gains `PYTHONPATH=src ../../.venv/bin/python -m pytest -q -p no:cacheprovider tests/arch/test_mcp_fleet_catalog_contract.py tests/unit/runner_memory_2b`. Run it with `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset. `tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet` stays a known pre-existing failure (Amendment 21).

## Counters

This amendment is a packet ruling made before dispatch. It is not a correction round. W11F will be the 12th of 13 child dispatches. Correction rounds 5 of 6 (unchanged). Intermediate audits 0. The final audit is still held for J04.

## Rollback

`git revert` the commit that adds this file. W11F's packet returns to its three-file surface, which the dry run shows cannot pass its verify.
