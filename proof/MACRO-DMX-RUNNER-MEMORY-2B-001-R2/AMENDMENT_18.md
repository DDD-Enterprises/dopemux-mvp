# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 18: W07 return verified and committed; erratum to Amendment 17

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-09). Nothing here changes a packet rule.

**Operator's words (verbatim):** "commit" — in answer to (verbatim, the team lead's previous message): "Reply **\"commit\"** and I'll write Amendment 18 (W07 checked, plus the Amendment 17 correction). I'll commit it and W07's two files by naming them explicitly, then ask before pushing."

## 1. W07 return (correction round 5)

The child `a9bda660fec5ab02f` (Sonnet 5.5, medium effort) returned `READY_FOR_AUDIT`. Observed model: UNKNOWN (no runtime receipt). Advisor calls: 0.

**Commit:** `1805758ac` (`src/dopemux/commands/mcp_commands.py` +281/-29, new `tests/unit/runner_memory_2b/test_generate_runner_global.py`, 25 tests). Committed by explicit pathspec.

**Team-lead verification (not taken from the child's report; each exit read directly):**

| Command | Exit | Bucket |
|---|---|---|
| pytest `tests/unit/runner_memory_2b/test_generate_runner_global.py` | 0 (25 passed) | PASS |
| pytest `tests/unit/runner_memory_2b/ tests/unit/runner_memory_2a_r2_w07` | 0 (877 passed, including W05's `test_module_exposes_no_writer`) | PASS |
| pytest `tests/unit/test_mcp_commands_catalog.py tests/unit/test_mcp_fleet_catalog.py tests/arch/test_mcp_fleet_catalog_contract.py tests/unit/test_mcp_launcher_render.py` | 0 (111 passed) | PASS |
| import `dopemux.mcp.runner_configs` and `dopemux.commands.mcp_commands` together | 0 | PASS |
| `runner_configs.py` against HEAD | no difference | PASS |
| `rg 'write_text\|write_bytes\|open\(\|ChangeSummary\|write_home_config' src/dopemux/mcp/runner_configs.py` | 1 (no match) | PASS |
| `git diff --check` | 0 | PASS |
| privacy scan of the diff and the new test file (home paths, user names, e-mail addresses) | 1 (no match) | PASS |
| changed paths | `mcp_commands.py` and the new test file only | PASS |
| Independent audit | — | NOT_RUN (held for J04) |

## 2. Erratum to Amendment 17, ruling 1

Amendment 17 said `runner_configs.py` would have "no import of `mcp_commands`". That was wrong. W05 already has a module-level `from dopemux.commands import mcp_commands` at `runner_configs.py:24`, used by `memory_bridge_entries`, `_grok_region`, `_memory_server_names` and `_reject_hand_authored_memory_tables`. The ruling is read as: no writer in `runner_configs.py`, and no import added by W07. Both hold. The W05 import stays. `mcp_commands.py` imports `runner_configs` only inside its functions, so the two modules load without a cycle.

## Counters

Child dispatches 8 of 13 (unchanged). Four packets remain (W08, W11, W11F, W12). If every one is a child dispatch, the total reaches 12 of 13. Correction rounds 5 of 6 (unchanged). Intermediate audits 0. The final audit is held for J04.

## Rollback

`git revert` the commit that adds this file and `1805758ac`. W07 then returns to NOT_RUN.
