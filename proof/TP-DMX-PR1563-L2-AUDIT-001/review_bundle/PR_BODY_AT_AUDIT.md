Closes the open findings from the PR 1562 audit.

- F1: the docstring now says a proxy loads the trace logger only when its config names it, which a saved config can do on any launch path.
- F2: the `tmux` launch test no longer leaks `LITELLM_MASTER_KEY` into later tests.
- F3: the docs say which route each wildcard fallback copies.
- F4: a missing requested model name is left out of the fallback event instead of logged as blank.
- F6: `compose.yml` publishes LiteLLM on `127.0.0.1`, like most other services there. Anyone who reaches that port from another machine will need another way in. Existing containers keep the old port until recreated.

**Added after a first audit of this PR** (a9fd31103, PASS_WITH_RISKS)
- `dopemux start` adds an instance overlay that published ConPort, Serena, dope-context, dope-memory and LiteLLM without a host IP. Compose kept those entries next to the `127.0.0.1` ones from `compose.yml`, so the services stayed reachable from the network. The overlay now uses `127.0.0.1` too. For LiteLLM, the mismatch came from this PR's own port change.
- The Compose snippets that dopemux prints for LiteLLM and CCR use `127.0.0.1`.
- The docs name the route each wildcard fallback copies, Fable included.

## Validation
- PASS: 735 related tests, run in groups, including the compose contract and MCP tests; `git diff --check`. The new tests failed before the fixes.
- PASS: `docker compose config` on `compose.yml` plus a generated overlay lists only `127.0.0.1` ports for those five services
- NOT_RUN: full suite, starting any container, embedded audit at this head

## Not changed
- `compose.yml` still publishes some other services on every interface, including Postgres, Redis and Qdrant.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

