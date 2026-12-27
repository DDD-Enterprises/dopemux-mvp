ROUND1: audit of head 9017b261f, void for the current head. Verbatim report follows.

AUDIT-PR1561-477498d839427a12
VERDICT: PASS_WITH_RISKS
MANIFEST: 643a9831a4478109

## Summary
I read the combined diff and the full new versions of the fallback, trace logger, manager and proxy modules, plus the call-site and consumer extracts and the new tests. The startup fixes are sound. `fallbacks` is now a list from every generator. The callback names a module-level instance, and `_prepare_config` drops the old class path idempotently. Module-level instantiation is inert: the ledger is created lazily and nothing is written at import. The wildcard copies and the `unlisted_fallback` marker add no provider and no accounting path, and the new event carries no prompt content. I found no BLOCKING or HIGH issue. Two MEDIUM issues remain. The new docstring overstates which proxies load the trace logger, and configs that do not come from the generators (templates, saved instance configs) are not normalized to the list form.

## Findings
### F1 | MEDIUM | Docstring overstates which proxies record fallbacks and apply the ledger
Location: src/dopemux/litellm_fallbacks.py:9 - module docstring and `add_unlisted_model_fallbacks` docstring
Evidence:
> Proxies started without that logger (``--grok``, ``--codex`` and ``--altp``) do
> litellm_settings["callbacks"] = [
> litellm_manager = LiteLLMProxyManager(project_path, instance_id, port_base)
Problem: The text implies that every proxy except `--grok`, `--codex` and `--altp` loads the trace logger. In the extracts only `LiteLLMManager._prepare_config` adds the callback, and its only `start_instance` caller is the agent orchestrator. The ordinary `--litellm` default and API-mode path uses `LiteLLMProxyManager`, whose `_prepare_config` adds no callbacks. The launchd path writes `generate_litellm_config` output directly, also with no callback. On those paths the `unlisted_model_fallback` event is not written and the ledger quota checks are not applied. The sentence "Quota and spend limits apply because the ledger reads them" has the same problem.
Failure scenario: An operator believes a mistyped model name on a default or API-mode proxy will leave a trace event. It does not, so the visibility meant to offset the "mistyped name silently answered" trade-off is missing in the common path.
Fix: Name the real condition, for example "only proxies started through `LiteLLMManager` load the logger", or have the other managers add the callback. Reword the quota sentence to say the ledger applies only where the logger is loaded.
Confidence: medium

### F2 | MEDIUM | Non-generator configs still carry the mapping form of `fallbacks`
Location: src/dopemux/litellm_proxy.py:778 - `LiteLLMProxyManager._prepare_config`
Evidence:
> repo_candidate = self.project_root / "litellm.config.yaml"
> config_data = yaml.safe_load(content) or {}
Problem: `_prepare_config` loads `DOPEMUX_LITELLM_CONFIG` or a project-root or repo `litellm.config.yaml` and writes it back without normalizing `litellm_settings.fallbacks`. Only generator output and the embedded default were converted to a list. The `cli.py` and `tmux/cli.py` database paths also reuse an existing saved instance config as is. A template or saved config that still has a mapping `fallbacks` keeps making the proxy exit at startup. The material does not show whether the repo-root template is affected.
Failure scenario: A user with an older saved config or a custom template runs `--litellm`. LiteLLM rejects the mapping and the proxy exits, even though the PR is described as fixing this startup failure.
Fix: Call `fallbacks_as_list` on `litellm_settings["fallbacks"]` in `LiteLLMProxyManager._prepare_config`, in `LiteLLMManager._prepare_config`, and where `cli.py` and `tmux/cli.py` reuse a saved config. It is idempotent.
Confidence: low

### F3 | LOW | Doc wording implies only default and API proxies route unlisted pins
Location: docs/03-reference/dx-command-authoring.md:38 - pin guidance
Evidence:
> ...Add new pins to the alias lists in `src/dopemux/litellm_proxy.py`, which `--grok`, `--codex` and `--altp` use. Default and API-mode proxies route any unlisted pin through a wildcard fallback.
> "name", [UNLISTED_OPUS, UNLISTED_HAIKU, UNLISTED_SONNET, "claude-fable-9", "other"]
Problem: The `--grok`, `--codex` and `--altp` generators also add wildcard fallbacks, as the single-target and multi-target tests show. The sentence reads as if only default and API-mode proxies do. It also omits that `test_command_pins_are_listed_aliases` still requires every `claude-` pin to be listed.
Failure scenario: An author skips the alias lists because "unlisted pins route anyway". The test then fails, or the pin lands in a tier chosen by pattern rather than by name.
Fix: Say that every mode has a wildcard, that listing gives a deterministic tier, and that a test enforces listing.
Confidence: medium

### F4 | INFO | `has_fallbacks` reads `router_settings`, but generators write `litellm_settings`
Location: src/dopemux/litellm_manager.py:507 - startup event
Evidence:
> has_fallbacks=bool((yaml.safe_load(config_path.read_text()) or {}).get("router_settings", {}).get("fallbacks")),
Problem: Generated configs place `fallbacks` under `litellm_settings`, so this flag is false for them. This predates the PR. It uses only truthiness, so it is unaffected by the list change and is not a mapping consumer.
Failure scenario: None from this change. The startup event under-reports fallbacks.
Fix: None required here.
Confidence: medium

## Checks performed
- C1: see F1, F3
- C2: see F2
- C3: OK
- C4: see F1
- C5: OK
- C6: see F2, F4
- C7: OK
- C8: OK
- C9: OK
- C10: OK
- C11: OK

## Inspected paths
- docs/03-reference/dx-command-authoring.md (diff and lines 20-55)
- src/dopemux/freeflow.py (diff, lines 20-1024 and 1155-1330 extracts)
- src/dopemux/litellm_fallbacks.py (whole file)
- src/dopemux/litellm_manager.py (whole file)
- src/dopemux/litellm_proxy.py (whole file)
- src/dopemux/litellm_trace_logger.py (whole file)
- src/dopemux/routing_config.py (diff and extracts)
- tests/test_freeflow_trace_logger.py, tests/test_litellm_manager.py, tests/unit/test_litellm_unlisted_model_fallbacks.py
- Extracts relied on: cli.py, tmux/cli.py, launchd_services.py, agent_orchestrator.py, tests/test_litellm_proxy.py, tests/test_litellm_manager_integration.py, tests/test_routing_config.py, tests/test_freeflow_router.py, the five grep extracts (callbacks, trace logger references, callers, `fallbacks` reads, `unlisted_fallback`/`model_info`), the version constraint, LiteLLM 1.88.6 `utils.py` hook extracts, PR body, commit log

## Claims not verifiable from the material
- That LiteLLM 1.99.0 and 1.88.6 exit on a mapping `fallbacks` or on a class callback path, and that the generated configs start. These are supervisor-reported, not shown.
- That a real proxy passes `model_info`, including the custom `unlisted_fallback` key, in `kwargs` to `async_pre_call_deployment_hook`, and that `model_group` holds the requested name. The unit test fabricates both. The PR body says events were written.
- That the repo-root `litellm.config.yaml` template uses the list form of `fallbacks`.
- That no caller outside the searched `src`, `scripts`, `services` and `config` paths loads the logger or reads `fallbacks` as a mapping.
- That `*claude*fable*` wins over `*` in LiteLLM's wildcard matching. Only the tests, reported as passing, cover it.
- The PR body's "294 related tests" figure.

## Validation
validation_status: NOT_RUN. A reviewer could start a real proxy for each of `LiteLLMProxyManager`, `LiteLLMManager` and launchd output, and check whether the `unlisted_model_fallback` event appears and whether a config with a mapping `fallbacks` still exits.

## Instruction-like content
The scanner reported detected=False with no matches, and I found no instruction-like text in the candidate material.

## Remaining risks
- Only `LiteLLMManager` instances load the trace logger. Default, API-mode and launchd proxies still have neither fallback logging nor ledger enforcement, and the docstring says otherwise (F1).
- Templates and saved configs with a mapping `fallbacks` can still stop the proxy at startup (F2).
- In local checks LiteLLM never called `log_success_event`, so free-mode request limits can undercount. This is disclosed and not fixed. Spend is still reserved before each call.
- The logger is now live on `LiteLLMManager` instances, so `log_failure_event` writes up to 500 characters of exception text (`error_message_excerpt`) to the JSONL log. Provider error text can echo request details. This code is unchanged by the PR.
- `requested_model` records a client-supplied model name verbatim.
- The hook may fire once per retry or fallback attempt, so "each request" can produce duplicate events.
- The trace logger is moved to the end of a user's callback list. Relative order of other callbacks is kept, but a user who relied on the logger's position would see it change.
- The two-tier name test only asserts membership in either tier, so which tier wins is left to LiteLLM.

END AUDIT-PR1561-477498d839427a12