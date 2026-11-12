# W03 return — runner table and per-runner memory gate

**Status**: READY_FOR_AUDIT (child's word; acceptance is not the team lead's). Audit NOT_RUN, held for J04.
**Commit**: `7b9abfe10` on `feat/runner-memory-2b-r2`. Rollback: `git revert 7b9abfe10`.
**Route**: requested `claude-code-agent` / `claude-sonnet-5-5` / effort UNKNOWN (Agent tool selector `sonnet`, `developer` agent). Observed model UNKNOWN: no runtime receipt.

## Attempts

| Round | Result | Duration | Subagent tokens | Tool uses | Advisor calls |
|---|---|---|---|---|---|
| First attempt | NEEDS_SUPERVISOR: two packet gaps (C07) | 321,914 ms | 111,415 | 39 | 0 |
| Correction round (Amendment 01) | READY_FOR_AUDIT | 56,653 ms | 118,595 | 10 | 0 |

Caps: 90 min, 1,000,000 tokens, 200 tool uses. The retry was not used.

## Team lead's checks (re-run, not taken from the child)

| Command | Exit | Bucket |
|---|---|---|
| `pytest tests/unit/runner_memory_2b/test_runner_table.py test_runner_gate.py` | 0 | PASS, 37 passed |
| `pytest tests/unit/runner_memory_2a_r2_w01 _w02 _w03 _w07` | 0 | PASS, 459 passed, 1 skipped (`fastmcp` not installed), same as the baseline |
| `pytest tests/arch/test_mcp_fleet_catalog_contract.py` | 0 | PASS, 47 passed |
| `pytest tests/unit/test_mcp_fleet_catalog.py tests/unit/test_mcp_commands_catalog.py tests/arch tests/mcp tests/test_dcp_surface_guard.py` | 0 | PASS, 479 passed |
| `cmp mcp_catalog.yaml src/dopemux/mcp/default_catalog.yaml` | 0 | PASS |
| `git diff --check` | 0 | PASS |
| `git status --porcelain` before commit | — | PASS: every path inside the allowlist as widened by Amendment 01 |
| Every test name in plan Task 3 and packet T06 present | — | PASS, 11 of 11 |
| `.gitignore` rules in a scratch repo | — | PASS: only `.grok/config.toml` and `.grok/hooks/dopemux.json` are visible under `.grok/` |
| Callers of `evaluate_codex_memory_gate` passing the removed `principal` argument | — | none found |

The child showed red first as a collection error (`ModuleNotFoundError: dopemux.auth.runners`), not per-test failures, for the new modules.

## Notes carried forward

- The plan's test name `test_every_agent_matrix_has_the_nine_keys` is kept, but each matrix has eight keys (no `agy`, C14). The test asserts eight and says why.
- The isolation check is named `principal-isolation:<runner>`; the test helper strips the suffix to match the plan's wording.
- `_apply_in_repo_agent_configs`'s runner loop moves to W07 (Amendment 01).
