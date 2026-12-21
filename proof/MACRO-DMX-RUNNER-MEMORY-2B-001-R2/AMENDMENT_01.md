# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 01: W03's write surface gains the catalog schema and two 2A test examples

**Operator words (verbatim, chat, 2026-11-12):** "Approve Amendment 01 (Recommended)"

**In answer to (verbatim):** "W03 (runner table) is done except for two gaps in my packet. (1) The catalog schema schemas/mcp/fleet-catalog.schema.json rejects the new grok and commandcode agent keys, and it was not in W03's allowed files. (2) Two 2A tests use runner:grok as their example of an unknown principal, which W03 now makes known. Amendment 01 would let W03's child, in its one allowed correction round, add grok and commandcode to that schema (nothing else in it), change those two test examples to runner:agy (which stays unknown, since AGY is out), and add the schema contract test to W03's checks. It also notes for W07 that the generator's runner loop is its job. Approve Amendment 01?"

**Recorded at:** 2026-11-12 (UTC), by the team lead (Control Tower supervisor session), after W03 returned NEEDS_SUPERVISOR.

## Why

W03's child stopped under C07, correctly, with two blockers. Both are gaps in the issued packet, not in its work. The supervisor re-ran both before asking:

1. `schemas/mcp/fleet-catalog.schema.json` sets `additionalProperties: false` on each row's `agents` object (line 248) and lists only claude, codex, opencode, gemini, copilot and chatgpt. With T03's new `grok` and `commandcode` keys, `tests/arch/test_mcp_fleet_catalog_contract.py` fails `test_root_catalog_conforms_to_schema` and `test_bundled_default_catalog_stays_in_sync_with_root_catalog` (2 failed, 45 passed). CI's unit gate does not run `tests/arch`, so the packet's checks missed it.
2. T02 makes `runner:grok` a known principal, but `tests/unit/runner_memory_2a_r2_w03/test_auth_helper.py:39` and `test_auth_commands.py:47` use it as their example of an unknown one. The W03 suite run gives 2 failed, 457 passed, 1 skipped against a baseline of 459 passed, 1 skipped.

## What changes

W03's `write_surface` and `commit.allowlist` gain:

- `schemas/mcp/fleet-catalog.schema.json`: only `grok` and `commandcode` properties, each `$ref` to the same exposure definition the existing agent keys use. No other change to the schema.
- `tests/unit/runner_memory_2a_r2_w03/test_auth_helper.py` and `tests/unit/runner_memory_2a_r2_w03/test_auth_commands.py`: only the unknown-principal example changes, from `runner:grok` to `runner:agy`. AGY is out of 2B (C14), so `runner:agy` stays unknown. No assertion is weakened.

W03's `commit.verify` gains `tests/arch/test_mcp_fleet_catalog_contract.py`, which must pass.

W07 gains one T-rule: `_apply_in_repo_agent_configs` loops over the runners named by `--runner`, defaulting to `codex` (plan Task 3's last paragraph; it needs W07's option, so W03 left it). `mcp_commands.py` is already in W07's write surface.

The edits are made by W03's child in its one correction round (A01). Nothing else in the macro changes. The issued packet files keep their hashes; this amendment is read alongside them.

## Counters at the hand-back

W03 child, first attempt: 321,914 ms, 111,415 subagent tokens, 39 tool uses, advisor calls 0. Caps: 90 min, 1,000,000 tokens, 200 tool uses.
