# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 21: W11 return verified and committed

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-09).

**In answer to (verbatim, the team lead's options):** "1. Say \"commit\" and I'll record Amendment 21 for W11, then commit both, naming each file explicitly. 2. Say \"1, push\" and I'll commit and also push to PR #1533. 3. Change any of the three answers above before I commit."

**Operator's answer (verbatim):** "1,2"

This is read as: accept the team lead's three answers, commit the W11 change and this amendment, and push to PR #1533.

## Return

The W11 child (`TP-DMX-RUNNERMEM2B-R2-W11-CLAUDE-ROUTE-KEY-001`, Sonnet 5.5, medium effort) returned `READY_FOR_AUDIT` from HEAD `56dc66228`. Observed model: UNKNOWN (no runtime receipt). Advisor calls: 0.

Files: `mcp_catalog.yaml` and `src/dopemux/mcp/default_catalog.yaml` (+7 each, `claude_memory_route: direct`), `src/dopemux/commands/mcp_commands.py`, `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py`, `tests/unit/runner_memory_2b/test_runner_gate.py` (Amendment 20 change only), and the new `tests/unit/runner_memory_2b/test_claude_route.py` (17 tests).

## Team-lead verification (re-run, not taken from the child's report)

| Check | Result |
|---|---|
| `pytest tests/unit/runner_memory_2b/ tests/unit/runner_memory_2a_r2_w07/` | 959 passed |
| `cmp mcp_catalog.yaml src/dopemux/mcp/default_catalog.yaml` | identical |
| `git diff --exit-code -- .mcp.json` | unchanged (the default route renders today's file) |
| `git diff --check` | clean |
| Privacy scan of the diff (home paths, user names, e-mail) | none |
| `test_runner_gate.py` diff | only `"auth_hash_file": "ok"` added to `GOOD_MEMORY` and `GOOD_CONPORT` (Amendment 20) |

The child named two failures it did not cause. The team lead checked both:

- `tests/unit/test_mcp_bridge_runtime.py`: the same 15 tests fail on the committed HEAD, before W11, when run from a Claude Code shell. The bridge reads that shell's runner marker. With the marker unset, all 40 pass on the W11 tree. The cause is the environment, not W11.
- `tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet`: it compares `origin/main...HEAD`, and both catalog files were already changed by earlier commits on this branch. The failure was there before W11.

## Rulings on the child's open items

1. **Pinned tests in `test_generator_gate.py`.** Accepted. The Amendment 02 rule (no `--principal` on a direct entry) wins over the packet's pins. The file is in W11's write surface.
2. **Bridge route depends on the launcher existing.** Accepted. It is a filesystem check (`scripts/runner/dopemux-run.sh` under `repo_root`). It does not read the keychain or server state, so T02 holds.
3. **`fleet_catalog.py:234` and `:300` build without a repo root.** Left to W11F. Once the route is `bridge`, those renderers would disagree with `mcp init`. W11F must pass `repo_root` and check fleet parity.
4. **Failures outside W11's surface.** Recorded above as pre-existing. Not W11's to fix.

## Counters

Child dispatches 10 of 13 (unchanged). Two packets remain (W11F, W12). If both are child dispatches, the total reaches 12 of 13, which leaves one spare. Correction rounds 5 of 6 (unchanged, per Amendment 20; the team lead's report to the operator said 4 of 6 in error). Intermediate audits 0. The final audit is held for J04.

## Rollback

`git revert` the W11 commit. The catalogs lose the route key, the gate stops checking `auth_hash_file`, and W11 returns to NOT_RUN. Reverting this file removes the record only.
