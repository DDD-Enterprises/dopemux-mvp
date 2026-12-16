# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 28: J04 test gate, catalog guard failure ruled expected

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-11).

## In answer to

J04-FREEZE requires "no new `make test` failure against main's baseline" (ISSUANCE.md, join table). The team lead ran the full suite on both sides and found one failure on this branch that `main` does not have. It offered three options: A, rule the failure expected (record only); B, change the guard test (another packet's test, last correction round); C, hold J04.

Operator (verbatim): "use grok then, A"

"use grok then" answers a separate question about a different change (the audit route for a local governance patch) and does not apply to this macro. "A" is the ruling recorded here.

## Evidence

Same command on both sides: `uv run --frozen --extra test pytest tests -p no:cacheprovider -q -rfE --timeout=600`, with `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset, run one after the other on 2026-12-10.

| Side | Commit | Result |
|---|---|---|
| main (detached worktree, removed afterwards) | `479233ea1` | 22 failed, 3 errors, 10188 passed, 32 skipped |
| this branch | `905a0c83b` | 23 failed, 3 errors, 11075 passed, 32 skipped |

Every failure or error on `main` also occurs on this branch. The only failure on this branch alone is:

`tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet`

| Evidence file (off-repo, `~/.local/share/dopemux/evidence/2b-j04-maketest/`) | sha256 |
|---|---|
| `baseline.failures.txt` | `0a524742bff5e089c7ca95009998a8d8e863e863d2c7eb01b82e711fe55dbc4d` |
| `branch.failures.txt` | `ffe3be1506f31417be85c85f48a3c7ee753107e61609b9e9d3af34da1e02905c` |
| `baseline.junit.xml` | `8a8aa1a4421d6087a16dde64a43bf541e13a9384c0b9f3a8b4feea5c92d98438` |
| `branch.junit.xml` | `616a2e8d571915874840a8e2a73a3ab09b737d8391d402e38cbe6e367fb4473e` |

## Why the failure is expected

- The test runs `git diff --name-only origin/main...HEAD` and fails if `mcp_catalog.yaml` or `src/dopemux/mcp/default_catalog.yaml` appears. It checks branch history, not behaviour. On `main` the diff is empty, so it always passes there.
- This branch changes both files in W03 (`7b9abfe10`), W11 (`e7209215a`) and W11F (`2ca116312`). All three packets list both files in their write allowlists. The edits are the Wave 2B runner table, the `claude_memory_route` key and the route flip.
- Amendment 21 already recorded this failure on the branch.
- CI does not run `tests/mcp`, so the failure does not appear on PR #1533.

## Ruling

The failure is a structural result of authorized writes and does not count as a new failure for J04. No code or test changes. The guard stays as it is for other branches. This is not a correction round and not a child dispatch.

## Still open for J04

- Mark PR #1533 ready for review (operator only), so bot reviews run, then settle them.
- The final audit route (operator only).

## Counters

Child dispatches: 12 of 13 (unchanged). Correction rounds: 5 of 6 (unchanged). Intermediate audits: 0. The final audit is still held for J04.

## Rollback

`git revert` the commit that adds this file. J04's test gate then reads as failing again.
