# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 17: W07 BLOCKED; the home-config writer moves to mcp_commands.py

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-09). Rulings 1–2 below change where W07 places code, not a packet rule.

**Operator's words (verbatim):** "1" — in answer to (verbatim, the team lead's previous message): "1. **Recommended: move the writer into `mcp_commands.py`.** That file is in W07's permitted files, so no test needs to change. W05's test keeps protecting the pure module, and the lazy import goes away. I'd send this to the W07 child as a correction (round 5 of 6) and record it as Amendment 17. 2. **Allow editing the test instead.** ... Reply **\"1\"** to approve the move, or **\"2\"** to allow the test edit."

## W07 return (child `a9bda660fec5ab02f`, Sonnet 5.5, medium effort)

Status `BLOCKED`. The child put `ChangeSummary`, `write_home_config`, `home_config_path` and `HOME_CONFIG_RUNNERS` in `src/dopemux/mcp/runner_configs.py`, as plan Task 7's file list says. That breaks W05's `tests/unit/runner_memory_2b/test_runner_renderers.py::test_module_exposes_no_writer` (outside W07's write surface), and `runner_configs.py` gained a lazy import of `mcp_commands`. The child did not edit the test and asked the team lead to rule.

**Team-lead verification (not taken from the child's report):** the new test file passes (25); `tests/unit/runner_memory_2b/` plus `tests/unit/runner_memory_2a_r2_w07` give 876 passed, 1 failed (the test above); the catalog and launcher regression set gives 111 passed; `git diff --check` is clean; a privacy scan of the diff and the new files found no home path, user name or e-mail address; only the three allowlisted paths changed. Observed model: UNKNOWN (no runtime receipt).

## Rulings

1. **Placement.** `ChangeSummary`, `write_home_config`, `home_config_path` and `HOME_CONFIG_RUNNERS` move to `src/dopemux/commands/mcp_commands.py`. `runner_configs.py` goes back to pure renderers: no file writes, no import of `mcp_commands`. W05's `test_module_exposes_no_writer` stays unchanged and must pass. The new test file imports these names from `dopemux.commands.mcp_commands`. Signatures and behaviour are unchanged.
2. **Open items from the return, accepted as built:**
   - (a) `.opencode.jsonc` is still written by the in-repo path whatever `--runner` says.
   - (b) `--runner codex|grok` without `--global` uses the in-repo path; `--runner claude` is rejected.
   - (c) `--global` together with `--agent-matrix` or `--profile` is rejected.
   - (d) Copilot `type` versus `tools` stays UNKNOWN (Amendment 15, ruling 1).

## Counters

Child dispatches 8 of 13 (unchanged; the correction goes to the same child). Correction rounds 5 of 6 (this one). Intermediate audits 0. The final audit is held for J04.

## Rollback

`git revert` the commit that adds this file. The ruling falls away and W07 returns to BLOCKED, waiting on the operator.
