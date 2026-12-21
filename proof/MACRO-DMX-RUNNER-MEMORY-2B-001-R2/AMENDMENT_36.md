# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 36: W15 return and acceptance

**Status:** TEAM-LEAD ACCEPTANCE OF W15 (2026-12-13). Not an audit; J04 still holds the final independent audit.

## W15

- Route: Claude Code subagent `developer`, requested model `sonnet` (default effort); observed model UNKNOWN; advisor calls 0 (forbidden in its brief); no nested agents.
- First return: NEEDS_SUPERVISOR, diff uncommitted, because ruling 1 removed the premise of a 2A gate test outside the allowlist. Resolved by Amendment 35 in the same dispatch.
- Commit `9339c4602`: `src/dopemux/commands/mcp_commands.py`, `src/dopemux/mcp/fleet_catalog.py`, `src/dopemux/mcp/runner_configs.py`, `src/dopemux/mcp/runner_doctor.py`, `tests/unit/runner_memory_2b/test_runner_renderers.py`, `tests/unit/runner_memory_2b/test_w15_review_fixes.py` (new, 24 tests), `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py` (launcher stub only). 505 insertions, 20 deletions.

## Team-lead review

- Ruling 1: `memory_launch_root_for_repo` returns `None` when the repository has `scripts/runner/dopemux-run.sh`, otherwise the dopemux checkout via `_global_launch_root` (which refuses with its existing message). `_apply_in_repo_agent_configs` decides it once, before any write; Codex merge, Grok merge and the Codex preview use it. The Codex and Grok parity checks use the same helper and report a refusal as a mismatch. Output for a repository with the launcher is unchanged (byte-identical test).
- Ruling 2: Grok's own dict entries override same-named shared memory entries; an overridden entry gets `OVERRIDDEN_BY_OWN` (non-attention) plus any `LITERAL_SECRET`, and nothing is overridden when a Grok-own file is unparseable.

## Acceptance (re-run by the team lead)

`PYTHONPATH=src`, `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset: `tests/unit/runner_memory_2b tests/unit/runner_memory_2a_r2_w07 tests/unit/runner_memory_2a_r2_w04 tests/unit/test_mcp_bridge_runtime.py tests/test_mcp_config_generation.py tests/unit/test_mcp_launcher.py tests/unit/test_mcp_runtime_launcher.py tests/unit/test_mcp_launcher_render.py tests/unit/test_mcp_reap.py tests/unit/test_mcp_config_repair.py tests/mcp tests/arch/test_mcp_fleet_catalog_contract.py`: **1740 passed, 1 failed**. The failure is `tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet`, ruled expected in Amendment 28. `git diff --check`: PASS. Added-line privacy scan (home path, user name, email): PASS. Full `make test`, lint, type-check: NOT_RUN.

**W15: ACCEPTED.**

## Counters

Child dispatches 15 of 15, correction rounds 8 of 8 (both extensions used). Intermediate audits 0. Any further fix returns to the operator.

## Next

Push (operator), reply to and resolve threads `PRRT_kwDOPyIw987C_jxz` and `PRRT_kwDOPyIw987C_8-H`, let the bot reviews of the new head settle, then J04.
