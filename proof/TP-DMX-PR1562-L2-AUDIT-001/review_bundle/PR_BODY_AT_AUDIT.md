## What changed
**Audit follow-ups from PR 1561** (396653c88)
- F1: `repair_saved_config` also replaces the old trace logger path, at all four places that load a saved config.
- F2: the docs say fallbacks are added when a config has a `claude-sonnet` route.
- F3: a failed log write no longer fails the request, and logged model names are cut to 200 characters.
- F5: tests for the `tmux` alt-routing launch and for free-only mode keeping an allowed fallback.

**Network exposure** (4f2af8273)
- `dopemux tmux start --alt-routing` started its proxy on `0.0.0.0`. It now uses `127.0.0.1`, like the main CLI. Anyone who reached that proxy from another machine will need another way in.

## Validation
- PASS: 307 related tests, run in groups; `git diff --check`. Seven of the new tests failed before the fixes.
- PASS: LiteLLM 1.99.0 proxies on private ports with mock replies still route and log correctly
- NOT_RUN: full suite, live provider calls, embedded audit

## Not changed
- Only `LiteLLMManager` loads the trace logger, so quota, spend and sensitivity checks do not run on the other launch paths.
- LiteLLM did not call the completed-request handler in local checks, so free-mode request limits may undercount.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

