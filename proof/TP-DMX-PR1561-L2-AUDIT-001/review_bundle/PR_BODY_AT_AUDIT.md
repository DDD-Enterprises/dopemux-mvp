## Problem
With LiteLLM 1.99, some proxies that dopemux generates exit at startup, for two reasons:
- The default and API-mode configs wrote `fallbacks` as one mapping. LiteLLM needs a list.
- The trace logger callback named a class. LiteLLM needs a logger instance. This affects only proxies started through `LiteLLMManager` (the agent orchestrator).

## What changed
- All generators write `fallbacks` as a list. The four places that load a saved or hand-written config convert the old form too.
- The callback names a module-level logger instance. Saved configs that still name the class are corrected when the proxy manager prepares them.
- Requests answered by a wildcard fallback write an `unlisted_model_fallback` trace event with the requested name and the model used (PR 1560 audit F1).
- Unlisted Fable names go to the Opus tier instead of the Sonnet catch-all.
- Clearer docs and docstrings, a test for a name that matches two tiers, and a wildcard test that runs without LiteLLM (PR 1560 audit F2, F4, F5).

## Validation
- PASS: 298 related tests, run in groups; `git diff --check`
- The `tmux` launch path uses the same repair call but has no launch test of its own.
- PASS: real LiteLLM 1.99.0 proxies on private ports with mock replies, for `--altp`, default, free-only and normal API configs. The test harness added the trace logger to the default, free-only and API configs; each then wrote the fallback events.
- NOT_RUN: full suite, live provider calls, embedded audit at this head. A first audit at 9017b261f returned PASS_WITH_RISKS; its F1 to F3 are fixed here

## Limits
- Correction: only `LiteLLMManager` loads the trace logger. The ordinary default (`--litellm`) and launchd API-mode proxies do not, and neither do `--grok`, `--codex` and `--altp`. Those paths log no fallbacks and do not apply the ledger's quota, spend or sensitivity checks. That was already so before this PR. The docstrings now say so.
- Not fixed here: in local checks LiteLLM never called the logger's completed-request handler, so `usage_events` stayed empty. Spend is still reserved before each call, but free-mode request limits may undercount. This needs its own change.

🤖 Generated with [Claude Code](https://claude.com/claude-code)



