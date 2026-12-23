AUDIT-PR1563-fb0f221c7fa4e56c
VERDICT: PASS_WITH_RISKS
MANIFEST: c1432932c7e5a992

## Summary
I read the diff, the full new `instance_overlay.py`, the `compose.yml` extracts, the consumer greps, the new tests and the supervisor's `docker compose config` output. No overlay, generator or compose entry I could see publishes ConPort, Serena, dope-context, dope-memory or LiteLLM on all interfaces. The scratch example (`('127.0.0.1','4000')` plus `('(all)','4000')`) supports the overlay comment's claim that Compose adds ports rather than replacing them. The docs sentence about wildcard fallbacks matches `_FALLBACK_ALIASES` and its skip rule. The `requested_model` omission loses no data, because the old value was an empty string, and nothing in the repo reads that event. One MEDIUM finding remains: the new "does not leak a master key" test presets the key, so it may pass with or without the fix. Other findings are LOW or INFO, and the deterministic results show no secrets and no weakened rules.

## Findings
### F1 | MEDIUM | Master-key leak test may pass vacuously
Location: tests/unit/test_tmux_alt_routing_launch.py:66 - test_launch_does_not_leak_a_master_key
Evidence:
> def test_launch_does_not_leak_a_master_key(monkeypatch, request):
> monkeypatch.setenv("LITELLM_MASTER_KEY", "before")
> assert os.environ["LITELLM_MASTER_KEY"] == "before"
Problem: The test sets the key before launching and checks it is unchanged afterwards. The material does not show the tmux launch code that writes `LITELLM_MASTER_KEY`. If that code only creates the key when it is absent, which is the usual way a key leaks, this test passes without the new `patch.dict(os.environ)`. It would catch only an unconditional overwrite. The PR body's "new tests failed before the fixes" is therefore not shown for this test.
Failure scenario: A later change drops `patch.dict(os.environ)` from the fixture and a generated key leaks into later tests. This test still passes, so the regression goes unnoticed.
Fix: Remove the key first with `monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)`, invoke the launch, then assert `"LITELLM_MASTER_KEY" not in os.environ`.
Confidence: medium

### F2 | LOW | Unrelated tests placed under a file docstring that describes only the tmux launch
Location: tests/unit/test_tmux_alt_routing_launch.py:72 - test_compose_publishes_litellm_on_this_machine_only
Evidence:
> """``dopemux tmux start --alt-routing`` with every process and network call faked."""
> def test_compose_publishes_litellm_on_this_machine_only():
Problem: The compose-file test and the printed-snippets test do not exercise `tmux start --alt-routing`. They sit in a module whose docstring says every test fakes process and network calls for that command. This misleads anyone searching for where the loopback publishing is tested.
Failure scenario: A maintainer reorganising the tmux tests deletes or skips the module and silently drops the compose and snippet loopback checks.
Fix: Move those two tests to a compose or launchd test module, or widen the docstring.
Confidence: medium

### F3 | LOW | New docstring text implies a loaded logger gives events on any launch path
Location: src/dopemux/litellm_fallbacks.py:9 - rewritten paragraph about which proxies load the trace logger
Evidence:
> logger writes an ``unlisted_model_fallback`` event for each request that uses one.
> saved or hand-written config that does will load it on any path.
> if target is None:
Problem: `_write_event` returns without writing when the `DOPEMUX_LITELLM_JSONL_LOG_PATH` variable is unset. The material shows only `LiteLLMManager` setting it (item 40). A proxy that loads the logger through a saved config on another launch path therefore has no event log, although the docstring says the logger writes an event for each such request. The line 8 wording was already there, but the new text makes the gap more visible.
Failure scenario: A reader trusts the docstring, launches with a saved config naming the logger on a non-Manager path, and finds no fallback events.
Fix: Add "when `DOPEMUX_LITELLM_JSONL_LOG_PATH` is set (`LiteLLMManager` sets it)".
Confidence: medium

### F4 | INFO | Tracked proof artifact of the old overlay is not regenerated
Location: src/dopemux/mcp/instance_overlay.py:204 - write_compose_override (the generator whose output this file holds)
Evidence:
> proof/TP-DOPMUX-AUTO-MCP-PROVISION-0001/INSTANCE_OVERLAY_A/mcp.compose.override.yml
Problem: This tracked file is a copy of an earlier generated overlay. `generate_provision_proof.py` writes it, but nothing here shows it was regenerated. Its content is not in the material, so I cannot say whether it holds all-interface ports for the five services. The change did not introduce this. No code in the material consumes the file.
Failure scenario: Someone passes the stale file to `docker compose -f` as an override and republishes the services on all interfaces.
Fix: Regenerate the proof file or mark it historical. No code change is needed.
Confidence: low

### F5 | INFO | Instance B publishes LiteLLM on both the default and its own port
Location: src/dopemux/mcp/instance_overlay.py:239 - litellm overlay entry
Evidence:
> litellm: 127.0.0.1:4000->4000, 127.0.0.1:4100->4000
> f"DOPEMUX_LITELLM_PORT={get_p('LiteLLM')}",
Problem: `mcp.env` writes `DOPEMUX_LITELLM_PORT`, but `compose.yml` reads `LITELLM_PORT`. The base `127.0.0.1:4000:4000` therefore stays next to the instance's own port. Instance B and instance A would both bind 127.0.0.1:4000. This predates the change: the bind was `4000:4000` before. Every rendered `docker compose config` shows loopback only.
Failure scenario: With instance A running, `dopemux start` for instance B fails on the port 4000 conflict.
Fix: Out of scope here. Emit `LITELLM_PORT` in `mcp.env`, or have the overlay replace the base port.
Confidence: high

## Checks performed
- C1: see F3 (the `dx-command-authoring.md` sentence matches the code; the overlay comment is supported by the scratch merge example; the docstring has the F3 nuance and unverifiable parts below)
- C2: OK (F4 is a stale artifact I could not inspect)
- C3: OK (every in-repo consumer found uses localhost or 127.0.0.1, or reaches services by compose service name; LiteLLM's loss of non-local access is disclosed in the PR body)
- C4: see F5
- C5: see F1, F2
- C6: OK (an empty string carried no information, and no in-repo reader of the event exists)
- C7: OK (no secrets found, no rule weakened, changed files match the stated purpose)

## Inspected paths
- PR.diff (all nine changed files)
- compose.yml (changed line, extracts 2-7)
- src/dopemux/mcp/instance_overlay.py (whole file)
- src/dopemux/launchd_services.py (lines 780-829)
- src/dopemux/litellm_trace_logger.py (extracts)
- src/dopemux/litellm_fallbacks.py (whole file; docstring change)
- docs/03-reference/dx-command-authoring.md (lines 20-55)
- tests/mcp/test_provision.py, tests/unit/test_tmux_alt_routing_launch.py, tests/test_freeflow_trace_logger.py (whole files)
- Supporting extracts: compose.yml port list, `network_mode`/external lines, tracked compose files, consumer greps (items 11, 12, 15, 18, 20-24), `cli.py` 3740-3920, `provision.py`, `docker_runtime.py` 373-483, the contract tests, and the trace-logger grep (item 40)
- Supervisor's compose-config output, PR body and commit messages

## Claims not verifiable from the material
- That `LiteLLMManager` always adds the trace logger to its config (only its import of the trace-logger module is shown).
- That configs generated for the default, launchd API-mode, `--grok`, `--codex` and `--altp` launch paths do not name the logger. The supporting evidence is only the grep in item 33.
- That the tmux launch code sets `LITELLM_MASTER_KEY` in `os.environ`, or that it does so when the key is absent or present, and so that the new test fails without the fix.
- The PR body's "735 related tests" and "new tests failed before the fixes".
- What `docker_runtime.py` lines 700 and 764 (`-p`) publish and for which service, and whether `coldstart/compose_orchestrator.py` adds ports.
- The content of the tracked proof overlay file.
- That existing containers keep their old binding until recreated.
- That allocator-mode overlays render loopback only (the supervisor ran only the legacy port map).

## Validation
validation_status: NOT_RUN. A reviewer could run `docker compose config` with the instance's `mcp.env` and an allocator-backed catalog, and run the master-key test after deleting `patch.dict(os.environ)` to see whether it still passes.

## Instruction-like content
The trusted scanner reported detected=False with no matches; I found no text in the candidate that addresses the auditor or asks for a verdict.

## Remaining risks
- LiteLLM is no longer reachable from other machines through the published port; the PR discloses this. No in-repo consumer was found.
- Instance B and instance A collide on 127.0.0.1:4000 (F5, pre-existing).
- The new master-key test may not detect the leak it is named for (F1).
- Postgres, Redis, Qdrant and other services still publish on all interfaces; the PR discloses this and it is out of scope for the five services.
- A stale tracked proof overlay may still show all-interface ports (F4).

END AUDIT-PR1563-fb0f221c7fa4e56c
