# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 35: W15 allowlist adds one 2A gate test

**Status:** TEAM-LEAD RULING (2026-12-13), inside the operator's Amendment 34 grant. Not a new dispatch or correction round.

## In answer to

W15 returned NEEDS_SUPERVISOR with its diff uncommitted. Ruling 1 of Amendment 34 makes a repository without `scripts/runner/dopemux-run.sh` expect the global launch form. `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py::test_should_pass_parity_for_a_region_written_with_released_only` writes a checkout-relative region into a temporary repo that has no launcher and expects parity `[]`, so the ruling removes the test's premise. The file is outside the W15 allowlist.

## Ruling

1. Add `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py` to the W15 write allowlist, for one change only: the two parity tests (`test_should_pass_parity_for_a_region_written_with_released_only` and `test_should_flag_a_region_that_carries_unreleased_servers`) create a launcher stub at `scripts/runner/dopemux-run.sh` in their temporary repo, so they keep testing what they tested before (the checkout-relative form). No assertion changes.
2. W15's readings are accepted: the Grok parity check in `runner_configs.validate_runner_config_parity` uses the same launch-root helper (it is in the allowlist, and without it the check would flag the file W15 writes); the Codex preview is rewritten inside `_apply_in_repo_agent_configs`; a refusal writes nothing into the repository; only `conport` and `dope-memory` shared entries can be overridden.

W15 continues in the same dispatch, commits, and returns.
