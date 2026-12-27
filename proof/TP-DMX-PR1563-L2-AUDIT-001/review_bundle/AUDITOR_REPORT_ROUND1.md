ROUND1 (voided): audit of a9fd3110391fe0fb7e90fe27793abb9d39479a0e. Not the verdict for this head.

AUDIT-PR1563-802e0b870816d40e
VERDICT: PASS_WITH_RISKS
MANIFEST: 04111227fbfdc841

## Summary
I read the 6-file diff and traced each change against the supplied extracts: the compose port line, the trace-logger event path, both new tests, and the two prose changes. The fallback tier docs match `_FALLBACK_ALIASES`. The `requested_model` omission is safe, because `_safe_value` already drops `None` fields and no in-repo reader of the event appears. The new key-leak test and the omitted-name test would fail without their fixes. One real gap remains: `InstanceOverlayManager` writes a `litellm` ports override of `"<port>:4000"` (all interfaces), and `cli.py` passes it to `docker compose` alongside `compose.yml`. That undoes the loopback binding on the `dopemux start` path and, for instance A, may now collide on port 4000. No BLOCKING issue found; I could not run anything.

## Findings
### F1 | MEDIUM | Instance overlay still publishes LiteLLM on all interfaces and now differs from compose.yml
Location: compose.yml:383 - litellm `ports`; the interacting code is `src/dopemux/mcp/instance_overlay.py:237` and `src/dopemux/cli.py:3839` (unchanged)
Evidence:
> ...f"  litellm:\n    ports:\n      - \"{self.port_map['LiteLLM']}:4000\""
> compose_files.append(overlay["compose_path"])
> - "127.0.0.1:${LITELLM_PORT:-4000}:4000"
Problem: `_start_mcp_servers_with_progress` always materializes an overlay that publishes `litellm` as `"<port>:4000"` with no host IP. The `docker/compose.{core,routing,...}.yml` parts are not among the tracked compose files, so the base is `compose.yml` and the overlay is appended. Compose appends `ports` entries across files, so the loopback entry and the wildcard entry are now both requested. Before the change the two entries were textually identical for instance A. If they are not merged, the LiteLLM port is still reachable from other machines on this launch path, so the PR's stated aim is only partly met. For instance A (base 3000 + offset 1000 = 4000) the same host port is requested on 127.0.0.1 and on 0.0.0.0, which Docker may reject as already allocated. The new compose test checks `compose.yml` only, so its name "publishes litellm on this machine only" overclaims. The PR body does not mention the overlay.
Failure scenario: An owner runs `dopemux start` and believes LiteLLM is loopback-only. The container is still published on every interface from the overlay, or the `litellm` service fails to start on a port clash.
Fix: Have the overlay write `"127.0.0.1:{port}:4000"` for litellm (and preferably the other services it overrides). Extend the compose test to assert the overlay string, or state in the PR body that the overlay is unchanged and still exposes the port.
Confidence: medium

### F2 | LOW | Docs sentence is loose about Fable and the catch-all precondition
Location: docs/03-reference/dx-command-authoring.md:38 - wildcard fallback sentence
Evidence:
> ...Opus, Fable and Haiku names get their own fallback when their route exists and differs from that one.
> ("*claude*fable*", "claude-opus"),
Problem: Fable has no route of its own. Its fallback copies the `claude-opus` alias route, so "their route" and "their own fallback" mislead. The catch-all is also added only when a `claude-sonnet` route exists, which the previous text said and the new text drops.
Failure scenario: An author expects a distinct Fable deployment, or a catch-all in a config with no Sonnet route, and is surprised.
Fix: Write "Fable names copy the `claude-opus` route", and keep "when the config has a `claude-sonnet` route" on the catch-all sentence.
Confidence: high

### F3 | INFO | The printed compose snippet publishes LiteLLM on all interfaces
Location: compose.yml:383 - exposure context only; the code is `src/dopemux/launchd_services.py:793` (unchanged)
Evidence:
> - "{ports['litellm']}:4000"
Problem: `generate_docker_compose_snippets` (called from `routing_cli.py:521`) emits a `dopemux-litellm` snippet with an all-interface port. It is a user-pasted snippet for a service that does not exist in the repo's compose files.
Failure scenario: A user pastes the snippet into their own compose file and exposes the port.
Fix: None required for this PR; consider `127.0.0.1:` there in a follow-up.
Confidence: medium

## Checks performed
- C1: see F2 (litellm_fallbacks.py docstring matches the tmux test, which names the logger in a saved config, but two clauses are unverifiable; see Claims below)
- C2: OK (in-network users use `litellm:4000` or `mcp-litellm`; host users use localhost/127.0.0.1:4000, which still works; the healthcheck runs inside the container; the registry entry is not a smoke service and `parse_port_mapping` handles the 3-part form; no `host.docker.internal:4000` consumer in the extracts)
- C3: see F1, F3
- C4: OK (`_safe_value` and `_write_event` already drop `None`, the key is simply absent, and the extract shows no in-repo reader; external readers are unknown)
- C5: OK (the leak test fails without `patch.dict` because line 1963 sets the env var before the faked Popen; the omitted-name test fails without the fix because `""` was kept; Popen, run, socket, httpx and sleep are faked, and the compose test only reads `compose.yml`); the compose test's coverage gap is in F1
- C6: OK (no secrets or personal data; 6 files match the stated purpose; no safety or approval rule weakened)

## Inspected paths
- PR.diff (all 6 changed files): compose.yml, docs/03-reference/dx-command-authoring.md, src/dopemux/litellm_fallbacks.py, src/dopemux/litellm_trace_logger.py, tests/unit/test_tmux_alt_routing_launch.py, tests/test_freeflow_trace_logger.py
- compose.yml (head, lines 364-395, plus the port and litellm extracts); tracked compose file list; service-definition search
- src/dopemux/mcp/instance_overlay.py (lines 19-76, 122-244); src/dopemux/cli.py (lines 3750-3900); caller extract
- src/dopemux/launchd_services.py extracts; generate_docker_compose_snippets callers
- Consumer extracts for code and docs; services/registry.yaml entry; install, env and script extract
- docker/mcp-servers-source/litellm/entrypoint.sh and README.md
- tests/arch contract tests (compose guard, required vars, registry alignment, other two)
- tests/unit/test_tmux_alt_routing_launch.py (full); src/dopemux/tmux/cli.py (lines 1795-2095)
- src/dopemux/litellm_fallbacks.py (full); src/dopemux/litellm_trace_logger.py extracts; tests/test_freeflow_trace_logger.py (full)
- Event mention extract; docs/03-reference/dx-command-authoring.md (lines 20-55); PR body; commit messages

## Claims not verifiable from the material
- "`LiteLLMManager` always adds it": the manager's logic is not shown, only env-variable lines.
- "The configs generated for the other launch paths do not name it": the generator bodies in `litellm_proxy.py` and `routing_config.py` are not shown.
- Whether Compose merges, duplicates or rejects `127.0.0.1:4000:4000` plus `4000:4000` across files, and how Docker allocates the clash (F1).
- PR body figures (484 tests, three tests failing before the fix) and the claim that existing containers keep the old port until recreated.
- That the alias map holds `claude-opus` and `claude-haiku` keys, as the docs imply.
- That the tmux launch fixture's config-manager and controller setup touches nothing outside `tmp_path`.
- The search extracts may not catch every consumer of the port.

## Validation
validation_status: NOT_RUN. A reviewer could run `docker compose -f compose.yml -f <generated overlay> config` and confirm what `litellm` publishes, then run the cited tests.

## Instruction-like content
The trusted scanner reported none (detected=False, 0 matches). I found no instruction-like text in the candidate material.

## Remaining risks
- The overlay path may still publish LiteLLM on all interfaces, or collide on port 4000 for instance A (F1).
- The compose test does not cover the overlay (F1).
- The fallbacks docs are imprecise about Fable and the catch-all (F2).
- `compose.yml` still publishes Postgres, Redis, Qdrant and others on all interfaces; the PR body discloses this.
- Container startup and `docker compose config` were not exercised.

END AUDIT-PR1563-802e0b870816d40e
