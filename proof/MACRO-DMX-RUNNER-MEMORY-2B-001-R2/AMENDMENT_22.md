# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 22: team-lead schema edit for `claude_memory_route`

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-09).

## What was found

W12's child ran `tests/arch/test_mcp_fleet_catalog_contract.py` as an extra check (it is not in W12's `commit.verify`) and reported 2 failures. The team lead ran the same file on a full `git archive` copy of HEAD `6478bfccb`. The same 2 tests fail there:

- `test_root_catalog_conforms_to_schema`
- `test_bundled_default_catalog_stays_in_sync_with_root_catalog`

Error: `Additional properties are not allowed ('claude_memory_route' was unexpected)`. W11 (`e7209215a`) added the top-level key `claude_memory_route` to both catalogs. It did not add the key to `schemas/mcp/fleet-catalog.schema.json`, which sets `additionalProperties: false` at the top level. W11's verify did not run `tests/arch`. The failure is W11's, not W12's. It is pushed on PR #1533 (head `6478bfccb`).

## Counter correction

The team lead told the operator "correction round 5 of 6" and "12 of 13 dispatches". Both were wrong. Amendment 21 has correction rounds at 5 of 6, and the memory note has W12 as the 11th of 13 child dispatches. W11F has not been dispatched (held 2026-12-09). The team lead put the correct numbers to the operator before acting.

## Operator's ruling (verbatim)

To the question "How should the schema fix be done?", the operator picked "Team-lead edit (Recommended)": "I add `claude_memory_route` (enum direct/bridge) to the schema myself and record it as a team-lead edit in Amendment 22. Uses no round, so 1 correction round stays for W11F."

## Edit

`schemas/mcp/fleet-catalog.schema.json` gains one top-level property, `claude_memory_route`, with `enum: ["direct", "bridge"]` and a description. It is not required, so catalogs without the key still validate. Nothing else in the file changed.

## Validation (team lead, in the worktree)

| Check | Result |
|---|---|
| `pytest tests/arch/test_mcp_fleet_catalog_contract.py tests/unit/test_mcp_fleet_catalog.py tests/unit/runner_memory_2b tests/unit/runner_memory_2a_r2_w07` | 1028 passed, exit 0 |
| Root catalog with `direct` and `bridge` against the schema | both valid |
| Root catalog with `other` against the schema | refused |
| `git diff --check` | clean |

This is not an independent check. It was run by the team lead who made the edit.

## Counters

Child dispatches 11 of 13 (unchanged). Two packets remain (W11F, W12 return pending commit). Correction rounds 5 of 6 (unchanged; this edit is not a correction round). Intermediate audits 0. The final audit is still held for J04.

## Rollback

`git revert` the commit that adds this file and the schema edit. The 2 arch tests then fail again on HEAD.
