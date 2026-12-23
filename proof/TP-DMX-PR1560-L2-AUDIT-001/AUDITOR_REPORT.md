AUDIT-PR1560-a4ae415121659ae5
VERDICT: PASS_WITH_RISKS
MANIFEST: 19442026c254ef70

## Summary
I read the combined diff (base to head) and the supplied extracts. I traced `add_unlisted_model_fallbacks` through the four config generators and the three CLI model-list consumers, and read the freeflow ledger and trace-callback code. I found no BLOCKING issue. Each wildcard entry is a deep copy of an existing route, so no new provider, privacy rule or quota bucket is reachable. All 26 command pins are consistent with the alias lists, and the #1559 follow-ups (F1 wording, F2 configurator and context text) are closed. The remaining risks are these:
- The catch-all silently sends any unknown name, typos included, to the Sonnet-tier route.
- The default and API-mode wildcard routes are unproven end to end, because the `fallbacks` mapping is rejected by LiteLLM 1.99.0 (also on main).
- Tier matching depends on LiteLLM pattern precedence, and the tests skip if litellm is absent.
- Policy documents still name 5.5 and Haiku 4.5.

## Findings
### F1 | MEDIUM | Catch-all silently routes any unknown name to the Sonnet-tier route
Location: src/dopemux/litellm_fallbacks.py:15 - `_FALLBACK_ALIASES` first entry (the catch-all)
Evidence:
> (CATCH_ALL, "claude-sonnet"),
> # Catch-all for model names the alias map below does not list.
Problem: `"*"` matches every name, including typos, non-Claude names and provider-qualified names, not only unlisted Claude IDs. Nothing marks the request as a fallback: the copy keeps the original `model_info`, and the `model_group` shown in logs will be `*`. The owner asked for fallbacks, but the cost is that "model not found" no longer surfaces as an error. In API (non-strict) mode the Sonnet route is a hosted xAI model.
Failure scenario: A caller mistypes a model name or asks for a model the config lacks, for example `claude-fable-5` or a misspelt route name. It is answered by the Sonnet-tier model (paid xAI in API mode) with no error, and the wrong model's output is accepted as correct.
Fix: Mark the copied entries so the trace log shows the fallback (for example `model_info.unlisted_fallback: true` plus a log line). Or narrow the catch-all to `claude*` names if non-Claude names do not need it. State the silent-substitution behaviour in the module docstring.
Confidence: medium

### F2 | MEDIUM | Default and API-mode wildcard routes are unproven end to end; tier tests skip without litellm
Location: src/dopemux/routing_config.py:686 - API-mode return path
Evidence:
> ...return add_unlisted_model_fallbacks(config)
> ..."fallbacks": fallback_dict,
Problem: The generated default and API-mode configs write `fallbacks` as a mapping. LiteLLM 1.99.0 rejects it at startup, on main as well. The new wildcard entries in those two modes were therefore checked only with the section converted in a local harness. The new tests resolve through `litellm.Router` directly and call `pytest.importorskip("litellm")` inside `_resolve`. Without litellm, every routing assertion skips quietly. The supervisor reports "138 passed" without a skipped count.
Failure scenario: An operator runs the default or API-mode proxy. It fails at startup for the pre-existing reason, so the wildcard routes are never exercised. In an environment without litellm, CI stays green while the routing tests are skipped.
Fix: Report the skip count. Add a non-skipping unit assertion on the wildcard entries in both generated configs, such as names, patterns and copied bodies. Track the `fallbacks` format defect separately and state that this PR does not fix it.
Confidence: medium

### F3 | LOW | Pins moved to 5.6 / Haiku 5.5 while governance documents still name 5.5 / Haiku 4.5; authority claim unverified
Location: docs/03-reference/dx-command-authoring.md:38 - new sentence about command pins
Evidence:
> ...The owner chooses command pins; they are separate from the audit-candidate models in `AGENTS.md` §5.
> Claude Sonnet 5.5 (`claude-sonnet-5-5`) is a candidate for adequate coding/audit work; Claude Opus 5.5 (`claude-opus-5-5`) is escalation only.
Problem: The new sentence asserts that the owner chooses the pins. The supplied material does not show this: the coordinating session reports only the owner's fallback request. AGENTS.md §5, `config/ai/model-routing.policy.yaml` and `docs/03-reference/governance/model-routing.md` still name 5.5 and `claude-haiku-4-5`. The cost basis for 5.6 and Haiku 5.5 is `UNKNOWN`. The sentence reconciles the two sets of names but does not resolve the drift.
Failure scenario: A maintainer follows the policy documents, finds 5.5 and 4.5, and reverts or re-pins the commands. Or an agent treats "the owner chooses" as settled authority and skips the cost-first qualification AGENTS.md §5 asks for.
Fix: Cite where the owner chose the pins, or soften the sentence to "pinned by repo maintainers; not governed by the §5 audit candidates". Update the policy documents in a follow-up.
Confidence: medium

### F4 | LOW | "List each pin in the alias lists" covers only the --grok/--codex/--altp path
Location: docs/03-reference/dx-command-authoring.md:38 - last sentence of the pin bullet
Evidence:
> List each pin in the alias lists in `src/dopemux/litellm_proxy.py`.
> claude-opus-4-6: opus
Problem: In API mode the alias map comes from `templates/routing.yaml` aliases, and the default config has its own map. Neither lists any 5.x ID. Those modes reach the 5.x pins only through the new wildcard entries. The instruction is accurate for the single-target and `--altp` configs, and a test enforces it for those lists.
Failure scenario: An author adds a new pin to `litellm_proxy.py` and believes API mode is covered. API mode silently depends on the catch-all, so tier routing there rests on the wildcard patterns.
Fix: Reword to "required for --grok/--codex/--altp; API and default modes rely on the wildcard fallbacks", or add the 5.x IDs to the template aliases.
Confidence: medium

### F5 | LOW | Tier patterns need "claude" in the name; precedence depends on the installed LiteLLM
Location: src/dopemux/litellm_fallbacks.py:16 - opus/haiku wildcard patterns
Evidence:
> ("*claude*opus*", "claude-opus"),
> # most specific match, so the catch-all only sees names no other pattern takes.
Problem: Names that carry a tier word without "claude" (for example a bare `opus` or `haiku`) fall to the Sonnet catch-all. A name containing both `opus` and `haiku` matches two patterns, and nothing in the material defines which wins. "Most specific wins" is LiteLLM behaviour, observed on one version and not pinned by a test that runs without litellm (see F2).
Failure scenario: A tier-specific name without "claude", or a LiteLLM upgrade that changes pattern ordering, sends opus-tier traffic to the Sonnet-tier (cheaper or weaker) target.
Fix: Document the "claude" requirement in the docstring and test an ambiguous name. Consider pinning or asserting the LiteLLM version used for the routing tests.
Confidence: medium

### F6 | INFO | statusline.sh has no branch for the 5.x IDs
Location: .claude/commands/tp/validate.md:5 - one of the new 5.x pins (the statusline is unchanged)
Evidence:
> ...*"sonnet-4-5"*|*"sonnet-4.5"*)
> ...*"sonnet"*|*"haiku"*)
Problem: `.claude/statusline.sh` special-cases 4.5 Sonnet and uses a generic `sonnet`/`haiku` branch otherwise. The 5.6 and Haiku 5.5 pins therefore take the generic branch. Any context-window assumption in that branch is not visible in the material.
Failure scenario: Possibly a wrong context-size percentage or label in the status line; display only.
Fix: None required here. Optionally add 5.x branches later.
Confidence: low

### F7 | INFO | Remaining long-answer phrases elsewhere are mild tension, not a defect
Location: .claude/context.md:31 - rewritten focused-state bullet
Evidence:
> - Lead with the answer; add detail on request
> ...- Provide multiple implementation approaches (max 3)
Problem: `.claude/llm.md:51` still says to provide multiple approaches (capped at 3), and `.claude/claude.md:123` still says "When you need comprehensive details". The PR's change to the focused state is consistent with the `configurator.py` generator, and the #1559 F2 follow-up is closed. The wording elsewhere is a different rule, so no change is needed.
Failure scenario: None material.
Fix: None.
Confidence: medium

### F8 | INFO | Wildcard copies do not bypass quota accounting today; the guarantee is ledger-based only
Location: src/dopemux/litellm_fallbacks.py:29 - docstring claim about quota and spend limits
Evidence:
> Each entry is a full copy of a route already in ``model_list``, including its
> ...litellm_settings["callbacks"] = [TRACE_CALLBACK_PATH]
Problem: The copy keeps `model_info`, which holds the freeflow bucket id, limits, pricing and paid-cap settings. The pre-call callback charges the shared ledger bucket, so the wildcard shares quota with the original route. Two limits on this guarantee:
- Enforcement exists only where `LiteLLMManager._prepare_config` attaches the callback. This PR does not change that.
- Any LiteLLM-native per-deployment `rpm`, `tpm` or `max_budget` would be duplicated on the copy. The generators shown set none.
Failure scenario: None today. A later native limit added to a route would apply separately to the wildcard copy.
Fix: Note this limit in the docstring.
Confidence: medium

## Checks performed
- C1: see F3
- C2: see F3, F4, F7
- C3: OK (only the "comprehensive/multiple approaches" focused-state bullets and "per routing policy" attributions were removed; the safety-relevant text was untouched)
- C4: see F2, F4, F5, F6
- C5: OK (no safety, audit, approval or fail-closed rule is weakened; wildcard copies cannot reach a provider the config did not already allow)
- C6: OK (the 3 scanner hits are `@pytest.mark.parametrize` lines; only `os.environ/...` references and placeholder keys appear; the 35 files match the stated purpose)
- C7: see F1, F2, F5, F8

## Inspected paths
- PR.diff (all hunks)
- .claude/commands/ctx/index-search.md; ctx/search-here.md
- .claude/commands/dcp/denylist-check.md (whole file); dcp/doctor.md
- .claude/commands/dx/backlinks.md; block.md; blocked.md; cancel.md; complete-tree.md; complete.md; context.md; depends.md; implement.md; next.md; note.md; notes.md; preview.md; reopen.md; resume.md; search.md; start.md; tree.md
- .claude/commands/mcp/doctor.md; mem/recap.md; proof/bundle.md
- .claude/commands/tp/validate.md (whole file)
- .claude/context.md (whole file)
- docs/03-reference/dx-command-authoring.md (whole file)
- src/dopemux/claude/configurator.py (lines 640-720)
- src/dopemux/cli.py (diff, plus lines 415-450, 1240-1390, 1500-1565, 1670-1700, 2270-2345, 3690-3725)
- src/dopemux/tmux/cli.py (diff, plus lines 1955-2105)
- src/dopemux/litellm_fallbacks.py (whole file)
- src/dopemux/litellm_proxy.py (whole file)
- src/dopemux/routing_config.py (lines 1-60 and 360-720)
- tests/unit/test_litellm_unlisted_model_fallbacks.py (diff, new file)
- Extracts relied on: freeflow.py, litellm_trace_logger.py, litellm_manager.py (lines 20-45, 200-280, 390-480), launchd_services.py (262-295), templates/routing.yaml, tests/test_litellm_proxy.py, tests/test_routing_config.py (1-260), tests/test_freeflow_router.py (1-420), AGENTS.md, config/ai/model-routing.policy.yaml
- Extracts 23, 24, 32-41 (greps and the #1559 audit findings F1/F2)

## Claims not verifiable from the material
- LiteLLM 1.99.0 wildcard precedence, and that an unlisted name is rejected with "no healthy deployments".
- That the owner chose the 5.6 and Haiku 5.5 pins, and the cost or qualification basis for them. The ID validity and test-prompt answers are reported by the coordinating session only.
- The skipped-test count in the 138-test run, and whether litellm is installed in CI.
- Other consumers of `model_list`: `agent_orchestrator.py:393` and `model_catalog.py:134` were not inspected.
- Behaviour of `.claude/statusline.sh` for the 5.x IDs.
- That no other "per routing policy" attributions remain beyond the 4 command files changed.
- Whether previously written instance `litellm.config.yaml` files, which are reused, lack the wildcards until regenerated.
- The remaining generated configurator text (around `configurator.py:271-273`), which was not supplied.

## Validation
validation_status: NOT_RUN. A reviewer could run the new test file with litellm installed and with `-rs` to see skips, and start a real proxy on the default and API-mode generated configs (after the `fallbacks` format fix) to confirm the wildcard routes.

## Instruction-like content
The deterministic scanner reported detected=False with no matches. I also found instruction-like text inside the candidate material: the "Respond terse like smart caveman" block in AGENTS.md. I treated it as data and did not follow it.

## Remaining risks
- Silent fallback hides model-name errors and can spend on the paid Sonnet-tier route (F1).
- The default and API-mode wildcard routes are unproven end to end until the `fallbacks` format defect is fixed (F2).
- Tier matching depends on LiteLLM pattern ordering; ambiguous or "claude"-less names fall to the Sonnet route (F5).
- Governance documents still name 5.5 and Haiku 4.5, so the cost-first and authority basis for the new pins is not recorded (F3).
- Existing instance configs may lack the wildcards until regenerated.

END AUDIT-PR1560-a4ae415121659ae5
