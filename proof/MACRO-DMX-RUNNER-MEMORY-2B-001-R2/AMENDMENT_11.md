# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 11: W05 return, three rulings and one W06 rule

**Status: TEAM-LEAD RULINGS inside the issued write surfaces. No operator words are claimed, and none are needed: no write surface, risk lane, budget or gate changes.**

**Subject:** W05 committed as `0fb62ce8c` on `feat/runner-memory-2b-r2`. The child returned `READY_FOR_AUDIT` with two open items; the team lead found a third.

## What the team lead verified (not taken from the child's report)

- The packet's pins (plan, RFC, W0 findings) match; the base `264c97b…` is an ancestor; `dopemux` imports from the worktree.
- `test_runner_renderers.py`: 22 passed. `tests/unit/runner_memory_2b/` with `tests/unit/test_mcp_fleet_catalog.py`: 373 passed. `git diff --check` clean. A privacy search of the three files printed nothing.
- Two control runs, each restored byte for byte afterwards: with the hand-authored-table guard turned into a no-op, 2 tests failed; with the principal removed from an own-file entry, 8 tests failed.
- Both import orders of `fleet_catalog` and `runner_configs` work, so the lazy import breaks the cycle.
- Allowlist: the commit holds `runner_configs.py` (new, 164 lines), `fleet_catalog.py` (+11) and `test_runner_renderers.py` (new, 204 lines) and nothing else. `.codex/config.toml` is modified and was left out.
- The child's failing-first evidence is a collection error (the module did not exist), not one failure per test. The team lead accepts that for a new module and records it.

## Rulings

**Ruling 1 — no Grok preview output key in W05.** Plan Task 5 lists `generate_fleet_output_files` (`fleet_catalog.py:783-801` at the packet base) as a file to modify, but its Interfaces block names no output key. Adding a key would fail `tests/unit/test_mcp_fleet_catalog.py:107-117`, which asserts the exact key list, is in W05's own verify command and is outside W05's surface. The omission stands. W07 owns `generate --runner`; its surface is `mcp_commands.py`, `runner_configs.py` and its own test file, so W07 builds the Grok preview inside those files and adds no catalog output key. If W07 finds it needs one, it returns `NEEDS_SUPERVISOR` and an amendment adds `fleet_catalog.py` and `test_mcp_fleet_catalog.py` to its surface.

**Ruling 2 — `test_blocked_runner_renders_preview_only_naming_the_failed_check`.** The plan gives only the name. The renderers are pure and take no gate, so the child's reading (the renderer still gives a principal-carrying preview; the gate fails with a "principal isolation" detail; nothing is written) is accepted for W05. W07 adds the gated test: `generate --runner <blocked>` writes preview output only and names the failed check. That is added to W07's validation as rule **T-W07-GATE**, inside its existing surface.

**Ruling 3 — `validate_grok_config_toml_parity` has no caller.** Plan Task 5 says the parity function is "wired into the existing parity checks". The only existing callers of `validate_codex_config_toml_parity` are tests: `tests/arch/test_mcp_fleet_catalog_contract.py:708` and `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py`. W05's surface holds neither, so the child could not wire it and did not. W05's own tests do cover the function, so this is a coverage gap in the contract suite, not a hole in the function. Ruling: **W06 rule T11** below.

## W06 rule T11 (added to T01–T10)

Add `test_grok_config_parity` to `tests/arch/test_mcp_fleet_catalog_contract.py`, shaped like the existing Codex parity test: it asserts `fleet_catalog.validate_grok_config_toml_parity(REPO_ROOT) == []`, and passes while `.grok/config.toml` is absent. The file is already in W06's write surface. W06's validation also runs `tests/arch/test_mcp_fleet_catalog_contract.py` explicitly, because CI's unit gate does not run `tests/arch` (packet rule C11).

## Other facts carried forward

- Catalog exposure for Grok and Command Code is not consulted: the catalog has no `agents:` row for them yet (plan C7). The renderers emit `conport` and `dope-memory` whenever the catalog lists them.
- Command Code local-scope entries carry only `command` and `args`. The stdio `env` expansion is UNKNOWN in the W0 findings, so none is written.
- The Command Code local-scope-over-project precedence is the runner's own package text, not observed (C22). Plan Task 5 Step 5 and W05B prove it live.
- `.codex/config.toml` stays uncommitted. Whether it ships in this PR is still open.

## Counters

Child dispatches 6 of 13. Seven packets remain (W05B, W06, W07, W08, W11, W11F, W12), which reaches exactly 13. Correction rounds 4 of 6 (none used for W05). Intermediate audits 0. Advisor calls by the W05 child 0 (reported by the child, not independently verified). Observed model UNKNOWN: no runtime receipt.
