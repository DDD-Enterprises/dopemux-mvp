# AUDITOR REPORT — PR #1547 L2 embedded audit (TP-DMX-PR1547-L2-AUDIT-001)

- **Auditor**: Grok CLI (grok 1.0.112 (87734434fd21) [stable]), `grok-4.7`, contained with `init.tools == []`
- **Implementer**: Claude Code only (Anthropic Claude), a different runner and model family
- **Audited head**: `3c01004b6dfe6fee1536b6d84fcc786500724a99` · **Base**: `f8fb9ab53360482dab00369493a593fe81f6fa47` (the merge-base with main; main `0be7bba78` has the same tree)
- **Subject**: the whole PR diff, sha256 `a470f1d0cb79f6ef14b42ce555f78afcce0eed2902a0317729e006df2aff21f4` (3 files), plus read-only context at the head; end nonce, subject hash and head echoed correctly
- **Verdict**: **PASS_WITH_RISKS**, 1 non-blocking finding (L-1, LOW) · validation inside the audit: NOT_RUN (no tools)
- **Lane**: L2 (change-contract validator); the audit header asked for the stricter L3 standard
- **Instruction-like scan** (trusted scanner): detected=False, matches=0
- **Evidence label**: **AUDITOR_WRITTEN_RAW_RETAINED**: the raw Grok stream (redacted per REDACTIONS.md), stderr and the tool probe are in `review_bundle/`

## What the PR does

Closes #1546 (K-5 from PR 1533). The memory bridge (`http_stdio_bridge._run_streamable` → `launcher.bridge_backend`) now reads
`DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY` before anything is started: only literal `true`/`false` are accepted (else
`BRIDGE_POLICY_INVALID`), and with `true` for dope-memory, `ensure_backend(api_only=True)` refuses a cold start unless the target
envrc sets `DOPE_MEMORY_EVENTBUS_ENABLED=false` (`BRIDGE_POLICY_CONFLICT`). A running sidecar is still left to the runtime checks;
`mcp launch` is unchanged.

## Operator approval of the audit route

"yes" 2026-12-15T14:50:28Z (contained Grok grok-4.7), "1" 2026-12-15T16:32:53Z (accept L-1, build the bundle). Claude Code session c311455f.

## Auditor return (verbatim JSON)

```json
{
  "verdict": "PASS_WITH_RISKS",
  "subject_sha256": "a470f1d0cb79f6ef14b42ce555f78afcce0eed2902a0317729e006df2aff21f4",
  "head": "3c01004b6dfe6fee1536b6d84fcc786500724a99",
  "end_nonce": "8d5be8286a6c5578f1878824",
  "findings": [
    {
      "id": "L-1",
      "severity": "LOW",
      "file": "src/dopemux/mcp/launcher.py",
      "line_or_hunk": "ensure_backend api_only gate immediately before _build_image_if_missing and lifecycle(\"start\")",
      "quote": "if api_only and desired_eventbus is not False:",
      "problem": "The gate allows a cold start from the envrc bool confirmed under the instance lock, then calls _build_image_if_missing and lifecycle(\"start\", repo=target.root, ...) without passing that bool. A probed backend is returned with no _verify_memory_eventbus call. Start therefore applies whatever the target envrc says when lifecycle reads it, which can differ from the value the gate approved.",
      "failure_scenario": "DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY=true and the envrc has DOPE_MEMORY_EVENTBUS_ENABLED=false, so the gate passes. _build_image_if_missing then runs docker image inspect (timeout 30s). During that call the envrc line is removed or set to true. lifecycle starts dope-memory with compose.yml ENABLE_EVENTBUS=true. probe succeeds and ensure_backend returns. qualify raises before get_token, and bridge_backend only detaches, so the ingestion-enabled container is left running.",
      "fix": "Pass the lock-confirmed desired_eventbus into the start path so the override is built from that bool, and on the api_only path require inspect_dope_memory_eventbus_mode false before ensure_backend returns.",
      "blocking": false
    }
  ],
  "checks": {
    "1": "PASS — With the policy on, image build and lifecycle start run only when the in-lock envrc intent is literal false, so cold start, a stopped or stale-record container, and a drift or image recreate are refused for true or omitted ingestion; a post-gate edit of that file is the residual in L-1.",
    "2": "PASS — Non-literal policy values raise BRIDGE_POLICY_INVALID before attach, build_target, and ensure; a missing, unreadable, or non-literal DOPE_MEMORY_EVENTBUS_ENABLED raises before lifecycle, and get_token runs only after bridge_backend yields and qualify returns.",
    "3": "PASS — _bridge_api_only and bridge_runtime._policy both accept only literal true or false, treat absence as off, and apply the true policy to dope-memory only; the bridge passes os.environ, so the reads differ only if that environment changes between them.",
    "4": "PASS — launch and ensure_orchestrator omit api_only, conport is passed api_only false, a probed warm sidecar still returns before the gate, and the new remedies name the policy, the eventbus key, and the envrc filename only.",
    "5": "PASS — The launcher tests call real ensure_backend and fail if the gate is removed or moved after image build or lifecycle, and the bridge tests call real bridge_backend with an explicit env and fail unless a bad policy skips attach and ensure.",
    "6": "PASS — The gate, BRIDGE_POLICY_INVALID, BRIDGE_POLICY_CONFLICT, and dope-memory-only scope match the code; the conflict remedy's word stopped is loose for a container that was never created.",
    "7": "PASS — qualify still rejects intent true and requires live ENABLE_EVENTBUS false before get_token, compose.yml still defaults ENABLE_EVENTBUS to true, and a running sidecar with the flag omitted still returns from ensure_backend for the warm-contract check."
  },
  "coverage": {
    "code_files_reviewed": [
      "src/dopemux/mcp/launcher.py",
      "tests/unit/runner_memory_2b/test_k5_bridge_api_only_before_start.py",
      "tests/unit/test_mcp_launcher.py"
    ],
    "code_files_not_reviewed": [],
    "context_reviewed": "ALL"
  },
  "auditor_model": "grok-4.7"
}
```

## Checks

- **Check 1**: PASS — With the policy on, image build and lifecycle start run only when the in-lock envrc intent is literal false, so cold start, a stopped or stale-record container, and a drift or image recreate are refused for true or omitted ingestion; a post-gate edit of that file is the residual in L-1.
- **Check 2**: PASS — Non-literal policy values raise BRIDGE_POLICY_INVALID before attach, build_target, and ensure; a missing, unreadable, or non-literal DOPE_MEMORY_EVENTBUS_ENABLED raises before lifecycle, and get_token runs only after bridge_backend yields and qualify returns.
- **Check 3**: PASS — _bridge_api_only and bridge_runtime._policy both accept only literal true or false, treat absence as off, and apply the true policy to dope-memory only; the bridge passes os.environ, so the reads differ only if that environment changes between them.
- **Check 4**: PASS — launch and ensure_orchestrator omit api_only, conport is passed api_only false, a probed warm sidecar still returns before the gate, and the new remedies name the policy, the eventbus key, and the envrc filename only.
- **Check 5**: PASS — The launcher tests call real ensure_backend and fail if the gate is removed or moved after image build or lifecycle, and the bridge tests call real bridge_backend with an explicit env and fail unless a bad policy skips attach and ensure.
- **Check 6**: PASS — The gate, BRIDGE_POLICY_INVALID, BRIDGE_POLICY_CONFLICT, and dope-memory-only scope match the code; the conflict remedy's word stopped is loose for a container that was never created.
- **Check 7**: PASS — qualify still rejects intent true and requires live ENABLE_EVENTBUS false before get_token, compose.yml still defaults ENABLE_EVENTBUS to true, and a running sidecar with the flag omitted still returns from ensure_backend for the warm-contract check.

## Team-lead verification of L-1

`ensure_backend` checks `desired_eventbus` under the instance lock (launcher.py, the `api_only` gate), then calls
`_build_image_if_missing` and `lifecycle("start", ...)` without that value, and returns a freshly started backend without
`_verify_memory_eventbus`. The finding is accurate. It needs a concurrent edit of the worktree's own envrc during a launch.

## Accepted risks (operator, "1")

- L-1 (LOW, #1548): if the target .envrc.dopemux-mcp is edited between the API-only gate and the cold start (image check up to 30 s), the sidecar can start with ingestion on and is left running after the runtime refusal. Needs a concurrent edit of the worktree's own envrc during a launch.
- No live run of the bridge against a real stopped dope-memory sidecar: NOT_RUN (unit tests with fakes for docker and lifecycle).
- Repo-wide make lint and make type-check: NOT_RUN; flake8 on the changed files is clean and mypy on launcher.py shows only an error that main has too.
- Auditor model identity beyond the init event is UNKNOWN; the audit ran without tools and judged the supplied diff and context only (validation_status NOT_RUN inside the audit).
- The audit header stated Lane L3 (team-lead estimate); the change-contract validator reports L2, which governs this packet.
- Open risks carried from PR 1533 are unchanged by this PR: J-1..J-3 and TL-1 (#1545), K-4 (#1544), K-1 (#1541), K-2, K-3; Amendments 34 and 35 unratified.
