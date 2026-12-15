# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 38: two review findings on d2505700d

**Status:** RECORDED ON THE OPERATOR'S WORD (2026-12-14).

## In answer to

After head `d2505700d` was pushed, the Codex review bot opened two threads. J04-FREEZE needs bot reviews settled, so the audit was held. The team lead confirmed both in the code:

1. **P1 (thread `PRRT_kwDOPyIw987EHv9e`, `src/dopemux/mcp/runner_configs.py`).** The Grok, Command Code and Copilot memory renderers wrote the read-write bridge entry for every memory server that exists in the catalog. They did not read the catalog's `agents.<runner>` exposure, as the Codex (`_codex_server_lines`) and OpenCode (`render_opencode_mcp_servers`) renderers do through `fleet_catalog._agent_exposure`. AGENTS.md §12.5 makes the catalog `agents:` rows authoritative for exposure and `none` means no agent surface. Today's catalogs give all three runners `full` on both servers, so current output was right. But an operator who set `agents.grok: none` would still have got write access on the next `generate --apply`.
2. **P2 (thread `PRRT_kwDOPyIw987EHv9h`, `src/dopemux/mcp/runner_doctor.py`).** `inspect_runner` called `_sources()` outside its error handling. For Command Code `_sources()` calls `mcp_commands.home_config_path`, which raises `MCPFleetCatalogError` for a non-ASCII checkout path (`runner_configs.commandcode_slug`, Amendment 13). `run_runner_doctor` inspects every runner and catches nothing, so `dopemux mcp doctor --runners` aborted for all runners in such a checkout.

Correction rounds (9 of 9) and child dispatches (15 of 15) were spent. The team lead asked: "Will you grant one more correction round so I can fix both findings myself (option 1)?"

Operator (verbatim): "ywa"

The team lead reads this as "yea", yes to option 1 (`w` is next to `e` on the keyboard). If that reading is wrong, the operator can say so and this amendment and its fix commit are reverted.

## Rulings

1. **Budget extension:** one further correction round (10), done as a team-lead edit. No child dispatch (dispatches stay 15 of 15). All other caps are unchanged.
2. **P1 fix:** the three renderers give a memory server a bridge entry only when the server's exposure for that runner is `full`, or the server has no `agents:` field (no recorded restriction). That is the set the Codex in-repo write uses (`_CODEX_RELEASED_EXPOSURES`). `read-plane`, `none`, a whole-server `none` and a matrix with no row for the runner all get no entry: the bridge entry can write. In `.grok/config.toml` the managed region is regenerated without it, and the parity check reports a stale region. In the two JSON files the generator owns the memory keys, so a denied server's key is removed; a memory server the catalog does not declare is left as it was.
3. **P2 fix:** when a runner's config path cannot be worked out, `inspect_runner` returns one `CONFIG_PATH_UNKNOWN` finding for that runner (status `ATTENTION`) and the doctor goes on to the other runners. The finding does not quote the path. `CONFIG_PATH_UNKNOWN` is added to `FINDING_CODES`.
4. **Tests:** `tests/unit/runner_memory_2b/test_a38_review_fixes.py`, written first and seen failing (19 of 27) before the fix.
5. **Not changed:** the doctor still expects a bridge entry for both memory servers from every in-scope runner, whatever the catalog's exposure says. A runner set to `none` therefore shows `MEMORY_ENTRY_MISSING`, which is loud rather than unsafe. That is recorded as a limitation, not fixed here.

## Acceptance (the team lead re-runs these)

- The new tests and the runner-memory and bridge test files pass.
- Full `make test` on the new head, from a Claude Code terminal, against the `479233ea1` baseline: no new failure apart from the Amendment 28 catalog guard.
- `git diff --check` clean; no home path, user name or email in tracked files.
- The Codex bot settles on the new head before J04 is frozen.

## Still pending

Amendment 34's reading of "do all - best/highest quality option" and Amendment 35's same-dispatch resume of W15 have not been ratified.

## Counters

Child dispatches 15 of 15. Correction rounds 10 of 10 (this extension). Intermediate audits 0.

## Rollback

`git revert` the fix commit and the commit that adds this file.
