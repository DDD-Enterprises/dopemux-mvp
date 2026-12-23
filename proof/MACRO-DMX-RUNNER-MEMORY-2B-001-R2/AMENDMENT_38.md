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

## Addendum (2026-12-14, same round, before push)

The text above is unchanged; this section adds to it.

1. **Write paths checked.** Every writer that uses these renderers was traced: `mcp_commands.write_home_config` (`--runner … --global`, all three runners) and the in-repo `.grok/config.toml` write in `_apply_in_repo_agent_configs`. Both write what the renderer returns, with no later check that would restore a removed entry. New tests drive both writers with a `none` row and assert that the entry is gone from the file on disk.
2. **Summary names removals.** `mcp_commands._changed_names` listed only added and changed entries, so the dry run did not name an entry it was about to remove. It now lists removed entries too. The CLI prints them under "entries:" and "Would change:".
3. **Ruling 5 is a team-lead proposal, not an operator ruling.** The operator's word covered "fix both". It did not cover accepting a leftover gap. The leftover goes both ways. A runner set to `none` that has no entry shows `MEMORY_ENTRY_MISSING`. A runner set to `none` whose old entry was never regenerated away shows `BRIDGE_OK`, so the doctor does not flag the leftover access. This is surfaced to the operator to fix in this round or record.
4. **Lint and type check on the touched files.** flake8 (via `uv run --with flake8`, no repo config, so line length ignored) shows no finding in changed lines. The remaining W291 findings in `mcp_commands.py` are older. mypy on `runner_configs.py` and `runner_doctor.py` reports 3 errors, all in an unchanged loop of `inspect_runner` (the `servers` variable is reused), none in changed lines.

## Addendum 2 (2026-12-14, same round): the doctor reads exposure

The team lead asked: "For the doctor still trusting a leftover entry for a runner set to `none`: should I fix it in this round, or record it as a known limitation?" and "Is 'ywa' meaning 'yea' correct, and may I push the three commits (`2400c7d5f`, `223a52a67`, `bfb66f16d`) to PR #1533's branch `feat/runner-memory-2b-r2`, then reply to and resolve the two Codex threads?"

Operator (verbatim): "fix it, yes"

The team lead reads this as: fix the doctor in this round (10; no further extension), "yea" confirmed, and push approved for this round's commits, including the doctor fix. Addendum 1 item 3 (Ruling 5 as a proposal) is superseded: the gap is fixed, not recorded.

1. `run_runner_doctor` reads the catalog once. For each runner it passes `runner_configs.allowed_memory_servers(catalog, runner)` to `inspect_runner`, the same rule the renderers use. If the catalog cannot be read, nothing is passed and today's expectation stays.
2. A memory entry the catalog does not let the runner reach is `EXPOSURE_DENIED` (status `ATTENTION`), whatever its shape and whether it sits in an own or a shared file. It is never `BRIDGE_OK`. An entry overridden by the runner's own entry stays `OVERRIDDEN_BY_OWN`.
3. `MEMORY_ENTRY_MISSING` is reported only for memory servers the runner is allowed to reach.
4. `EXPOSURE_DENIED` is added to `FINDING_CODES`. Six new tests were seen failing (5 of 6) before the change.
