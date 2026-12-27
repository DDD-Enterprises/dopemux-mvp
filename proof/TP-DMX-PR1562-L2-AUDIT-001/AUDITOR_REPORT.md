AUDIT-PR1562-4e3dbcadc0894514
VERDICT: PASS_WITH_RISKS
MANIFEST: ed2f5fc647deef3c

## Summary
I read the combined diff and the full new versions of the five source files. I traced all four config-load points (cli, tmux, `LiteLLMProxyManager`, `LiteLLMManager`), the de-duplication logic, the `OSError` handler, the bind change and the new tests against the repository extracts. No BLOCKING or HIGH finding. The code does what the PR says. The callback rename and de-duplication keep user callbacks in order and drop only repeats of the trace-logger path. The `OSError` catch is correctly scoped and sits outside the quota and sensitivity checks. The one MEDIUM finding is that a kept docstring and the PR body now misdescribe which launch paths load the trace logger. Three LOW findings and two INFO items remain, including the localhost bind change on which the owner has not yet ruled.

## Findings
### F1 | MEDIUM | "Only LiteLLMManager loads the trace logger" is no longer accurate
Location: src/dopemux/litellm_fallbacks.py:9 - module docstring kept unchanged; `repair_saved_config` at line 89 now rewrites the old path on the cli, tmux and `LiteLLMProxyManager` paths
Evidence:
> Only proxies started through ``LiteLLMManager`` load that logger. The default,
> - Only `LiteLLMManager` loads the trace logger, so quota, spend and sensitivity checks do not run on the other launch paths.
> ...settings["callbacks"] = TRACE_CALLBACK_PATH
Problem: Before this change a saved or hand-written config naming the old class path made LiteLLM exit at startup on the cli, tmux and proxy-manager paths. Now that path is rewritten to the instance, so a config that names the logger loads it on all four paths, not only under `LiteLLMManager`. In that case:
- The pre-call hook injects `X-Dopemux-Trace-Id` into upstream requests (`extra_headers.setdefault(TRACE_HEADER_NAME, trace_id)`).
- The hook also runs the quota, spend and sensitivity checks and ledger writes for any route whose `model_info` carries freeflow metadata.
- The hook writes JSONL events if the log-path environment variable is inherited.
The docstring says the default and `--alt-routing`-style paths do not load it, and the PR body says the checks "do not run on the other launch paths". Both statements are too absolute.
Failure scenario: An operator or agent reads the docstring or PR body and believes a saved instance-A config on `--alt-routing` has no enforcement. A config previously saved by `LiteLLMManager` (old path) with freeflow `model_info` now starts, and requests can be blocked by `FreeflowQuotaExceeded` or recorded in the ledger. This is the opposite of what was documented.
Fix: Reword the docstring and PR body to "a proxy loads the logger only if its config names it; `LiteLLMManager` always adds it, and saved configs that name it now load it on every path."
Confidence: medium

### F2 | LOW | The new launch test leaks `LITELLM_MASTER_KEY` into the process environment
Location: tests/unit/test_tmux_alt_routing_launch.py:35 - fixture sets env with `monkeypatch` for only one variable
Evidence:
> monkeypatch.setenv("DOPEMUX_LITELLM_DB_URL", "postgresql://localhost/test")
> ...os.environ["LITELLM_MASTER_KEY"] = litellm_master_key
Problem: `start_tmux` assigns `os.environ["LITELLM_MASTER_KEY"]` directly at line 1963, before the faked `Popen` raises. The fixture does not isolate that variable, and the Click runner restores only the keys it was given. The generated key therefore stays set for the rest of the pytest session. The repository already has an order-dependent failure, so this adds a possible source of order-dependent tests.
Failure scenario: A later test that reads `LITELLM_MASTER_KEY` from the environment sees a stale key when run after this file.
Fix: Use `monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)` or `patch.dict(os.environ)` in the fixture, as the integration test does.
Confidence: medium

### F3 | LOW | Docs condition for wildcard fallbacks is incomplete
Location: docs/03-reference/dx-command-authoring.md:38 - reworded sentence
Evidence:
> ...Generated proxy configs also add wildcard fallbacks for unlisted names when they have a `claude-sonnet` route.
>         if pattern != CATCH_ALL and route_name == catch_all_route:
Problem: Only the `*` catch-all depends on the `claude-sonnet` alias. The opus, haiku and fable wildcards depend on their own tier alias and route. They are added even when no `claude-sonnet` route exists, because `catch_all_route` is then `None` and never equals `route_name`. The sentence is accurate for the configs the repository generates today but is not the actual rule.
Failure scenario: Minor. A reader expects no wildcard entries at all in a config without a sonnet route.
Fix: Say "the catch-all needs a `claude-sonnet` route; each tier pattern needs that tier's alias route."
Confidence: medium

### F4 | LOW | A missing `model_group` now logs `requested_model: ""` instead of omitting the field
Location: src/dopemux/litellm_trace_logger.py:345 - `str(... or "")[:MAX_LOGGED_MODEL_NAME]`
Evidence:
> requested_model=str(metadata.get("model_group") or "")[
> ...if subvalue is not None
Problem: `_safe_value` drops only `None`, so an empty string is now written where the field used to be absent. This is a small, untested schema change for consumers of the JSONL event. The new tests cover the 5000-character and the `{}` metadata cases only for non-failure behaviour, not the emitted value.
Failure scenario: A log consumer that tests for the presence of `requested_model` treats an empty value as a real model name.
Fix: Truncate only when a value exists, e.g. build the string conditionally and pass `None` when `model_group` is missing.
Confidence: high

### F5 | INFO | Localhost bind change is outside the "audit follow-ups" scope and awaits an owner ruling
Location: src/dopemux/tmux/cli.py:2037 - `--host` changed from `0.0.0.0` to `127.0.0.1`
Evidence:
> ...--host", "127.0.0.1"],
> ...Anyone who reached that proxy from another machine will need another way in.
Problem: The change is in its own commit and is disclosed in the PR body. It tightens exposure and matches `cli.py:1618`, `litellm_proxy.py:430` and `litellm_manager.py:488`. It is a behaviour change for anyone using the proxy from another host, and the owner has not ruled on it. I found no in-repo consumer that depends on the old bind. `ANTHROPIC_BASE_URL` and the router upstream URL use `127.0.0.1`, and the `host.docker.internal` hits in the extract are not for LiteLLM. The tmux pane exports use `localhost:4000`, which was also IPv4-only before.
Failure scenario: None found in-repo. An external user who reached the proxy over the LAN loses access without a warning.
Fix: Merge only with the owner's ruling, or split the commit out if the owner declines.
Confidence: high

### F6 | INFO | Other launch paths still listen on all interfaces
Location: src/dopemux/tmux/cli.py:2037 - context for the bind audit
Evidence:
> exec litellm --config /app/config.yaml --port 4000 --host 0.0.0.0
> ...- "${LITELLM_PORT:-4000}:4000"
Problem: The container entrypoint binds `0.0.0.0` (container-internal, as intended). `compose.yml:383` publishes the port without a loopback prefix, so the compose LiteLLM is reachable from other hosts. `LiteLLMProxyManager` also honours a `DOPEMUX_LITELLM_HOST` override. These are unchanged by this PR and the PR does not claim otherwise. All other Python launch sites in the extract use `127.0.0.1`.
Failure scenario: None from this PR. A reader who takes "the proxy now binds to localhost" as a repository-wide statement would be wrong.
Fix: None required here. Consider a separate change to publish the compose port on `127.0.0.1`.
Confidence: high

## Checks performed
- C1: see F1, F3
- C2: see F4
- C3: see F1
- C4: OK
- C5: OK
- C6: see F5, F6
- C7: see F2
- C8: see F3
- C9: OK
- C10: OK

## Inspected paths
- docs/03-reference/dx-command-authoring.md (diff and extract 29)
- src/dopemux/litellm_fallbacks.py (diff and full file)
- src/dopemux/litellm_trace_logger.py (diff and full file)
- src/dopemux/litellm_manager.py (diff and full file)
- src/dopemux/litellm_proxy.py (diff and full file)
- src/dopemux/cli.py (diff and extracts 6-9)
- src/dopemux/tmux/cli.py (diff and extracts 10-12)
- tests/unit/test_tmux_alt_routing_launch.py (diff and full file)
- tests/unit/test_litellm_unlisted_model_fallbacks.py (diff and full file)
- tests/test_freeflow_trace_logger.py (diff and full file)
- Extracts relied on: tests/test_litellm_manager.py, tests/integration/test_start_crit_gaps.py (25-80, 225-320), compose.yml, litellm `entrypoint.sh`, launchd_services extracts, the 0.0.0.0, launch-site, port-4000 consumer, callbacks, trace-logger-reference, `repair_saved_config`, config-load and manager-construction extracts, installed LiteLLM `utils.py` extracts, PR body and commit log

## Claims not verifiable from the material
- That LiteLLM exits at startup on a class callback path or a mapping-form `fallbacks`. No LiteLLM source for that behaviour is included.
- "Seven of the new tests failed before the fixes", "307 related tests" and the LiteLLM 1.99.0 mock-proxy results. These are coordinator reports.
- That the completed-request handler is not called by LiteLLM, so free-mode limits may undercount.
- Whether `_resolve_config_manager` and `_get_controller` in the launch test read or write files outside the temporary directory. Their code is not in the material.
- The behaviour of `RoutingConfig.generate_litellm_config` in strict-free mode, which `test_strict_free_mode_keeps_allowed_fallbacks_as_a_list` relies on. That code is not shown.
- Whether a `litellm` subprocess started by the cli, tmux or proxy-manager paths can import `dopemux.litellm_trace_logger`. Only the manager sets `PYTHONPATH`.
- Whether LiteLLM de-duplicates a callback instance listed twice.
- Whether a saved config could carry the old path under `success_callback` or `failure_callback`. The callbacks grep shows only `callbacks`.

## Validation
validation_status: NOT_RUN — a reviewer could run the listed pytest files plus a case with `[new, old]` and `[old, old]` callback lists, and run the launch test under a clean environment with a temporary `HOME` to confirm nothing outside the temporary directory is touched.

## Instruction-like content
The deterministic scanner reported no matches. I found no instruction-like text in the diff, extracts, PR body or commit messages.

## Remaining risks
- The localhost bind change on `--alt-routing` awaits the owner's ruling (F5).
- Repair removes duplicates of the logger path only when the old path is present, so a hand-written config listing the new path twice passes through unchanged on the cli, tmux and proxy-manager paths. `LiteLLMManager` removes such duplicates.
- A permanently unwritable log path now logs one warning per unlisted-model request. The other trace-logger events still call `_write_event` unguarded.
- Free-mode request limits may undercount because LiteLLM did not call the completed-request handler in local checks (disclosed in the PR body).
- The compose-published LiteLLM port is still exposed on all host interfaces (F6).

END AUDIT-PR1562-4e3dbcadc0894514
