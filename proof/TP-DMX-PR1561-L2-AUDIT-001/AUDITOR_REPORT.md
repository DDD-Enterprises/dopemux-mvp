AUDIT-PR1561-91e4913a2af9b744
VERDICT: PASS_WITH_RISKS
MANIFEST: faf479af9680ff8c

## Summary
I read the diff and the whole-file versions of the fallback, trace-logger, manager and proxy modules. I also read the extracts of the CLI, tmux, routing and freeflow generators, the tests, and the repository search extracts. I traced every generator that emits `fallbacks`, every site that loads a saved config, the callback rewrite in `_prepare_config`, the new pre-call event, and the Fable-to-Opus mapping. The list-form fix and the instance-path callback look correct, and `_prepare_config` callers still work. The wildcard copies reach only providers the config already allows. No BLOCKING finding. Remaining risks:
- A saved per-instance config written by the old manager can still carry the old class callback into launch paths that do not repair it (F1).
- The new event can only fire on a path where today's shipped configs have no wildcard (F4).
- Docs, test-strength and logging-robustness issues, all limited in reach.

## Findings
### F1 | MEDIUM | Saved configs that still name the old logger class are repaired only in LiteLLMManager
Location: src/dopemux/cli.py:1540 - repair call after loading `<instance_dir>/litellm.config.yaml`; the same gap is at src/dopemux/tmux/cli.py:1986 and src/dopemux/litellm_proxy.py:782
Evidence:
> repair_saved_fallbacks(config_data)
> config_source = instance_dir / "litellm.config.yaml"
> _OLD_TRACE_CALLBACK_PATH = "dopemux.litellm_trace_logger.DopemuxLiteLLMTraceLogger"
Problem: The old `LiteLLMManager._prepare_config` wrote `callbacks: [...DopemuxLiteLLMTraceLogger]` into `.dopemux/litellm/<id>/litellm.config.yaml`. That is the same directory layout the CLI and tmux start paths read as a saved config. Those paths, and `LiteLLMProxyManager._prepare_config`, convert `fallbacks` but never the old class callback. Per the reported facts, LiteLLM 1.99 exits at startup on a class callback. If the instance ids overlap, such a saved config is loaded, rewritten and launched with plain `litellm --config`, and the proxy exits. If the config already holds the new instance path, those launches would load the logger, which contradicts the docstring that only `LiteLLMManager` loads it.
Failure scenario: A user ran the agent orchestrator with the old code and has a leftover config for instance `A`. They then run `dopemux start --alt-routing`. The saved config keeps the stale class callback and the proxy exits at startup, which is the failure this PR is meant to remove.
Fix: Add a shared saved-config repair that also drops `_OLD_TRACE_CALLBACK_PATH` from `litellm_settings.callbacks`, and call it from the four load sites. Alternatively, state in the PR that only `LiteLLMManager` repairs it.
Confidence: low

### F2 | LOW | Docs say every generated proxy config has wildcard fallbacks
Location: docs/03-reference/dx-command-authoring.md:38 - last sentence of the `model:` bullet
Evidence:
> Every generated proxy config also has wildcard fallbacks for unlisted names.
> def test_no_fallback_without_a_usable_claude_route():
Problem: `add_unlisted_model_fallbacks` adds nothing when the `claude-sonnet` alias does not resolve to a route, and its own test covers that case. The agent orchestrator's hand-built config (`"model_name": "default-model"`) also has no wildcards. "Every" is an overclaim. The docstring list of non-logger proxies also omits the `--alt-routing` and tmux start paths.
Failure scenario: An author pins a new model but skips the alias list, relying on "every config has wildcards". On a config without a Sonnet route, the name fails with "no healthy deployments".
Fix: Reword to "Generated proxy configs add wildcard fallbacks when the config has a `claude-sonnet` route."
Confidence: high

### F3 | LOW | New pre-call event writes an unbounded client-supplied name and can fail the request
Location: src/dopemux/litellm_trace_logger.py:339 - `unlisted_model_fallback` event in `async_pre_call_deployment_hook`
Evidence:
> requested_model=metadata.get("model_group"),
> _write_event(
Problem: `_write_event` is now called inside the pre-call deployment hook. Before, it ran only in `log_*` callbacks. A filesystem error from `mkdir` or `open` now raises inside the request path and fails the call, which the PR does not state. `requested_model` is whatever model string a client sent to the wildcard. It is logged without a length cap, so a client with the master key can write large or accidentally sensitive strings to the JSONL log. No prompt content is involved, and the test confirms only the two model names are logged.
Failure scenario: A disk-full or permission error on the events path makes every wildcard-routed request fail. A client sends a very long model string and bloats the log.
Fix: Wrap the event write in try/except, and truncate `requested_model` to a fixed length (e.g. 200 characters).
Confidence: medium

### F4 | INFO | The event and the logger never coexist on a shipped launch path
Location: src/dopemux/litellm_fallbacks.py:9 - docstring on where the logger loads
Evidence:
> Only proxies started through ``LiteLLMManager`` load that logger. The default,
> "model_name": "default-model",
Problem: The only `start_instance` caller is the agent orchestrator, and its config has no wildcard entries and no freeflow `model_info`. Loading the logger there activates none of the quota, spend or sensitivity checks. It adds only the `X-Dopemux-Trace-Id` upstream header and trace events. The `unlisted_model_fallback` event therefore cannot fire on any shipped path. The PR body and docstrings disclose this and the owner chose it, so it needs no change. It does mean C4 enforcement is not newly activated in practice.
Failure scenario: None.
Fix: None required.
Confidence: medium

### F5 | LOW | Weak or missing coverage for two claims
Location: tests/unit/test_litellm_unlisted_model_fallbacks.py:182 - strict-free case of the LiteLLM acceptance test
Evidence:
> assert fallbacks or source == "strict-free"
> assert (router.fallbacks or []) == fallbacks
Problem: For `strict-free` the list can be empty, so `[] == []` passes and the list shape is not exercised for that source. Constructing a `Router` does not show that the proxy config loader accepts the shape. The `isinstance(..., list)` assertion carries the regression, and I could not see whether `Router` also accepts a mapping. The tmux `repair_saved_fallbacks` call has no launch test, as the PR admits. The real `LiteLLMManager` to `litellm` launch with `TRACE_CALLBACK_PATH` was not run end to end; the harness added the callback itself.
Failure scenario: A future edit empties or reshapes the strict-free output, or breaks the tmux path, and no test fails.
Fix: Use a strict-free fixture that keeps at least one fallback, and add a tmux launch test that mirrors the `--alt-routing` one.
Confidence: medium

## Checks performed
- C1: see F2
- C2: see F5
- C3: OK
- C4: see F3, F4
- C5: OK
- C6: see F1
- C7: see F1
- C8: see F3
- C9: OK
- C10: OK
- C11: see F2
- C12: OK

## Inspected paths
- docs/03-reference/dx-command-authoring.md (diff, lines 20-55)
- src/dopemux/cli.py (diff, lines 1240-1390, 1480-1625, 2200-2345)
- src/dopemux/tmux/cli.py (diff, lines 1955-2105)
- src/dopemux/freeflow.py (diff, lines 1-1026, 1155-1386)
- src/dopemux/litellm_fallbacks.py (whole file)
- src/dopemux/litellm_manager.py (whole file)
- src/dopemux/litellm_proxy.py (whole file)
- src/dopemux/litellm_trace_logger.py (whole file)
- src/dopemux/routing_config.py (diff, lines 96-160, 343-537, 571-777)
- tests/integration/test_start_crit_gaps.py (diff, lines 25-80, 284-314)
- tests/test_freeflow_trace_logger.py (whole file)
- tests/test_litellm_manager.py (whole file)
- tests/unit/test_litellm_unlisted_model_fallbacks.py (whole file)
- Extracts relied on:
  - src/dopemux/agent_orchestrator.py, lines 90-165 and 380-430
  - src/dopemux/launchd_services.py extracts
  - the manager and integration test extracts
  - the routing and freeflow router test extracts
  - docker/mcp-servers-source/litellm/litellm.config.yaml, lines 85-122
  - templates/routing.yaml, lines 390-425
  - the repository search extracts, including launch sites, `fallbacks` reads, callbacks, logger references and `model_info`
  - the version constraint
  - the installed LiteLLM 1.88.6 utils extracts
  - the PR body and commit messages

## Claims not verifiable from the material
- That LiteLLM 1.99.0 exits at startup on a mapping `fallbacks` or a class callback (reported by the coordinating session, not re-run). Only 1.88.6 and the mapping form are stated for the lock version; the class callback on older versions is unknown.
- That the CLI `instance_dir` equals the manager's `<project>/.dopemux/litellm/<id>`. The definition lies outside the extracts.
- That `CustomLogger.__init__` in LiteLLM has no import-time side effects. Only the lazy ledger is visible here.
- That LiteLLM picks the most specific wildcard and which tier wins for a name matching two. The tests exercise this only under the installed LiteLLM.
- The "PR 1560 audit F1/F2/F4/F5" references.
- That `.claude/commands` pins all start with `claude-`, which the enforcing test relies on.

## Validation
validation_status: NOT_RUN. A reviewer could run `litellm --config` on a config written by the old `LiteLLMManager._prepare_config` through the `--alt-routing` path, and start a real `LiteLLMManager` instance with the wildcard configs under LiteLLM 1.99.

## Instruction-like content
The deterministic scanner reported no matches, and I found no instruction-like text in the candidate material. The PR body's PASS and NOT_RUN statements are implementer claims, and I did not rely on them.

## Remaining risks
- Stale old-class callbacks in per-instance saved configs on non-manager paths (F1).
- Wildcard fallbacks and the logger do not coexist on any shipped path, so unlisted-name use is not logged in practice (F4).
- Per the PR body, LiteLLM never called `log_success_event` for async calls, so `usage_events` stays empty and free-mode request limits may undercount.
- Unlisted Fable names now go to the Opus tier, which may cost more than the Sonnet tier did. This is owner-chosen.
- The trace logger now moves to the end of any existing callback list. This is likely harmless but unverified.
- The tmux path and the end-to-end `LiteLLMManager` launch are untested (F5).
- `has_fallbacks` in `_launch_process` reads `router_settings.fallbacks`, but the generators write `litellm_settings.fallbacks`. This was already the case, so the startup event likely always reports false.

END AUDIT-PR1561-91e4913a2af9b744
