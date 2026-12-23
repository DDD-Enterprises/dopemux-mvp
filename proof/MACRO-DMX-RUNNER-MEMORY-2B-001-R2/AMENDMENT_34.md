# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 34: budget extension and W15 (two Codex review findings on f678e7d41)

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-13).

## In answer to

After Amendment 33 was pushed (head `f678e7d41`), the Codex review bot raised two P2 findings. The team lead confirmed both in the code and, with child dispatches at 14 of 14 and correction rounds at 7 of 7, offered: A, grant one more child dispatch and one more correction round and fix both (recommended); B, fix only the regression; C, record both as known limitations. The same message also asked about a separate governance PR (#1542) and a push for it.

Operator (verbatim): "do all - best/highest quality option"

The team lead reads this as option A for this macro (the recommended, highest-quality option that fixes both findings). The rest of the message concerns PR #1542 and does not apply to this macro. Pushing W15 still needs the operator's word.

## Budget extension

**One** further child dispatch (15) and **one** further correction round (8), for W15 only. All other caps are unchanged. If W15 needs any further correction, the macro returns to the operator.

## Findings and rulings (team-lead design; W15 implements them as written)

1. **Project-local runner configs use a launcher that only dopemux-mvp has** (`PRRT_kwDOPyIw987C_jxz`, `src/dopemux/commands/mcp_commands.py:1055`). `generate --agent-matrix --apply` (`_apply_in_repo_agent_configs`) accepts any git repository, but `fleet_catalog._codex_server_entries` and `runner_configs.merge_grok_config_toml` render `MEMORY_BRIDGE_LAUNCH`, which runs `$(git rev-parse --show-toplevel)/scripts/runner/dopemux-run.sh`. In an ordinary project that script does not exist, so both memory entries exit 127. On `main` the in-repo Codex entry ran `python -m dopemux.mcp.http_stdio_bridge`, so this is a regression.
   Ruling: one helper in `mcp_commands` decides the launch root for a target repository: `None` (keep the checkout-relative `MEMORY_BRIDGE_LAUNCH`) when `<repo>/scripts/runner/dopemux-run.sh` is a file; otherwise the dopemux checkout from `_global_launch_root()`, which renders the existing `memory_bridge_global_launch(root)` form (absolute launcher path plus `--root`; the working directory stays the project's). When no checkout with a launcher can be found, refuse with the existing `_global_launch_root` message and write nothing. Thread an optional `global_root` keyword through `_codex_server_entries`, `render_codex_managed_region`, `merge_codex_config_toml` and `render_codex_config_fragment` (default `None`, so existing callers and output are unchanged). `_apply_in_repo_agent_configs` computes the root once and passes it to the Codex merge, the Grok merge and their previews. The Codex region check in `fleet_catalog` (the `render_codex_managed_region(load_root_catalog(repo_root), released_only=True)` comparison) uses the same helper for `repo_root`; if the helper refuses, the check reports a mismatch error instead of raising. Acceptance: in a temp git repo without the launcher, the written `.codex/config.toml` and `.grok/config.toml` memory entries use the global form naming a checkout whose launcher exists, the region check passes on that output, and `dopemux mcp doctor --runners` classifies those entries `BRIDGE_OK`; in a repo with the launcher (this checkout), output is byte-identical to before.
2. **Runner doctor ignores Grok's own-entry precedence** (`PRRT_kwDOPyIw987C_8-H`, `src/dopemux/mcp/runner_doctor.py:412`). Grok reads its own files before the shared ones, and its same-named entries win, but `inspect_runner` classifies the shared `.mcp.json` / `~/.claude.json` memory entries anyway, so a stale shared entry turns Grok `ATTENTION` although its effective entries are correct.
   Ruling: for Grok only, read every source first, then inspect. A shared-file memory entry whose name also has a dict entry in a parseable Grok-own file is overridden: instead of the route classification (`_memory_finding`), it gets a new code `OVERRIDDEN_BY_OWN` ("Grok's own entry overrides this shared entry"), which `status_of` treats like `BRIDGE_OK`; `STALE_7890` and `MISSING_INTERPRETER` are not reported for an overridden entry. `LITERAL_SECRET` is still reported for every entry in every file. If any Grok-own file is unparseable, nothing is treated as overridden. `SHADOWED_BY_SHARED`, the other runners, and the JSON/text formats (apart from the new code) are unchanged. Acceptance: Grok own bridge entries plus a shared direct-HTTP entry give no `ATTENTION` from entries; a shared entry with a literal secret still does; an unparseable own file keeps today's behaviour.

## Write allowlist (W15)

`src/dopemux/commands/mcp_commands.py`, `src/dopemux/mcp/fleet_catalog.py`, `src/dopemux/mcp/runner_configs.py`, `src/dopemux/mcp/runner_doctor.py`, tests: `tests/unit/runner_memory_2b/` (new `test_w15_review_fixes.py`; existing tests only where an assertion depends on the old behaviour). Docs: `docs/02-how-to/runner-memory-other-runners.md` only if it states that in-repo entries need the checkout launcher. Nothing else.

## Acceptance (the team lead re-runs these)

- `tests/unit/runner_memory_2b`, `tests/unit/runner_memory_2a_r2_w07`, `tests/unit/runner_memory_2a_r2_w04`, `tests/unit/test_mcp_bridge_runtime.py`, `tests/test_mcp_config_generation.py`, `tests/unit/test_mcp_launcher.py`, `tests/unit/test_mcp_runtime_launcher.py`, `tests/unit/test_mcp_launcher_render.py`, `tests/unit/test_mcp_reap.py`, `tests/unit/test_mcp_config_repair.py`, `tests/mcp`: all pass except the catalog guard ruled expected in Amendment 28. `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset.
- `git diff --check` clean; no home path, user name or email in tracked files.

## Stop conditions

Stop and return NEEDS_SUPERVISOR with the diff preserved if: a fix needs a file outside the allowlist; a ruling contradicts the code; a test outside the listed suites breaks; or anything would print a token, secret or caller label.

## Counters

W15 is child dispatch 15 (extension) and correction round 8 (extension). Intermediate audits 0. The final audit is held for J04, which waits for W15, its push (operator), answers on the two threads, and the bot reviews of the new head settling.

## Rollback

`git revert` the W15 commit and the commit that adds this file.
