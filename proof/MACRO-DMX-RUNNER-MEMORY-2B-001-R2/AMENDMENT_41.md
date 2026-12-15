# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 41: K-5 accepted as an open risk, fix as the next PR

**Status:** RECORDED ON THE OPERATOR'S WORD (2026-12-15T08:09Z).

## In answer to

The operator signed `proof/pr_merge/embedded-audit/pr-1533/PROOF.json` (principal `hue@local`, good signature). The signature was committed as `cb5cf7b02`, and `scripts/audit/local_audit_acceptance.py --risk-lane L3` returned ACCEPTED at `cb5cf7b02` with no reasons (audited head `4392d2206`). On the operator's word ("do it"), `d0eaabd2f` and `cb5cf7b02` were pushed.

CI at `cb5cf7b02`: `independent embedded audit` and `recheck` pass. `PR Steward / final readiness` fails on `SECURITY_RELEASE_APPROVAL_REQUIRED` and `solo_owner:SOLO_OWNER_PHRASE_MISSING_OR_MISMATCH`, both operator gates.

The Codex review bot then raised one P1 on `cb5cf7b02` (`src/dopemux/mcp/http_stdio_bridge.py:596`), recorded here as K-5:

- `_run_streamable` enters `launcher.bridge_backend()` before `bridge_runtime.runtime_session()`.
- `bridge_backend` calls `ensure_backend`, which starts a stopped dope-memory sidecar with the target envrc's `DOPE_MEMORY_EVENTBUS_ENABLED` setting. Nothing on that path reads `DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY`.
- The policy conflict (`BRIDGE_POLICY_CONFLICT`) is raised only in `runtime_session`'s `qualify()` (`bridge_runtime.py:156`), after the start.
- On the error path `bridge_backend` only detaches its attach record. The ingestion-enabled container keeps running.

The team lead verified each link by reading the code. The existing policy tests replace `bridge_backend` with a no-start stub (`tests/unit/test_mcp_bridge_runtime.py:143`), so none covers the order. W13 (`09b480412`) introduced the path; on `main` the bridge starts no container. The path was inside the audited diff, and J04 run 2 did not flag it.

The team lead classed it as fail-open: the refusal leaves the forbidden effect running. Amendment 39 ruling 4 would mean a same-round fix, but that rule was given for findings before the audit. A fix now changes `src/`, which voids the signed audit at `4392d2206` (`delta_touches_code`), and needs a round 12 past the 15/15 and 11/11 budgets.

Exposure: it needs both non-default settings at once, the policy `true` and ingestion `true` in the target envrc. On the operator's machine the main checkout's envrc sets `DOPE_MEMORY_EVENTBUS_ENABLED=false`. After merge, Claude Code also reaches this path through the bridge route, and the bridge prepares the backend before it reads a token.

The team lead asked: "Which do you want for the Codex P1: fix now (1), merge as signed and record the risk (2), or merge as signed with the fix as the next PR before the token (3)?"

Operator (verbatim): "3"

## Rulings

1. **K-5 is an accepted open risk at `4392d2206`.** The signed J04 audit and its acceptance stand. No change to `src/` or `tests/` on this PR.
2. **Follow-up issue #1546.** The fix lands as the next PR after this one merges, before the operator issues the `runner:claude` token and before anyone enables the dope-memory event bus with the API-only policy set. It checks the policy and the target ingestion intent before `bridge_backend()`, with a test that fails today.
3. **The Codex thread** is answered with this ruling and the issue number, then resolved.
4. **This amendment** is a proof-only successor (this directory only), so the local acceptance stays valid. It is pushed before the operator posts the steward phrase, which binds to the exact head.
5. **Merge, the steward security release and the phrase:** operator.

## Still pending

Amendments 34 and 35 are unratified, as Amendment 40 records. Open risks: J-1, J-2, J-3 and the fourth sentence (#1545), K-4 (#1544), K-5 (#1546), K-1 to K-3.
