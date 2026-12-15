# AUDITOR REPORT — PR #1533 L3 final audit (J04, MACRO-DMX-RUNNER-MEMORY-2B-001-R2)

- **Auditor**: Grok CLI (grok 1.0.106 (f5c6f2a85b5a) [stable]), `grok-4.7` (receipt grok-4.7-build), contained with `init.tools == []`
- **Implementer**: Claude Code only (Anthropic Claude models), a different runner and model family
- **Audited head**: `4392d220664956d15aa9c78f3fea3395901bf347` · **Base**: `479233ea1da9626c2b4597f740842df0d8d954a7` (the merge-base with main)
- **Subject**: the whole PR diff, sha256 `e0eacb989d4f13b53f70f888158dd026d989082313ed4c5232cd6a617694eb77` (228 files, 152 outside proof/); end nonce, subject hash and head echoed correctly
- **Verdict**: **PASS_WITH_RISKS**, 3 non-blocking findings (docs) · validation inside the audit: NOT_RUN (no tools)
- **Instruction-like scan** (trusted scanner): detected=False, matches=0
- **Evidence label**: **AUDITOR_WRITTEN_RAW_RETAINED**: raw Grok streams (redacted per REDACTIONS.md), stderr and both probes are in `review_bundle/`

## What the PR does

Wave 2B of runner memory parity: Grok, Command Code and Copilot read and write dope-memory and ConPort under their own verified
principals through Wave 2A's authenticated stdio bridge (renderers, `dopemux mcp generate --runner/--global` behind a per-runner
gate, honouring the catalog's `agents:` exposure); Claude Code moves onto the bridge (`claude_memory_route: bridge`); Claude Code,
Codex and Grok share one hook core (`dopemux runner-hooks`); `dopemux mcp doctor --runners` reports each runner's installed memory
config. OpenCode and AGY are out of scope. Lane L3.

## Operator approval of the audit route

"1,2" 2026-12-14T23:25:18Z (contained Grok grok-4.7 for J04; Amendment 37), "yes" 2026-12-15T03:35:20Z (re-audit after the docs
fix; Amendment 39), "yes" 2026-12-15T04:59:52Z (accept run 2; Amendment 40). Claude Code session c311455f.

## Runs

Run 1 (head `1b7dbff46`) returned PASS_WITH_RISKS with one docs finding, fixed in `708d7e809`. The Codex bot then found the
gate-refusal preview leak, fixed in `4392d2206`, and K-4, recorded. Run 2 at `4392d2206` governs.

## Auditor return (verbatim JSON)

```json
{
  "verdict": "PASS_WITH_RISKS",
  "subject_sha256": "e0eacb989d4f13b53f70f888158dd026d989082313ed4c5232cd6a617694eb77",
  "head": "4392d220664956d15aa9c78f3fea3395901bf347",
  "end_nonce": "f9f8a544f67ce0326b8d87f4",
  "findings": [
    {
      "id": "J-1",
      "severity": "MEDIUM",
      "file": "docs/03-reference/runner-hooks.md",
      "line_or_hunk": "new file, Memory identity (W03, W04)",
      "quote": "the config entries that start the bridge through it are W05 and are not built.",
      "problem": "W05 through W08 landed. The tracked .mcp.json and .codex/config.toml already start conport and dope-memory through dopemux-run.sh --fail-closed, and the catalogs set claude_memory_route to bridge.",
      "failure_scenario": "An operator reads this reference, treats the bridge configs as absent, and skips the runner:claude token or the generate gate, or reverts a working entry.",
      "fix": "Say the bridge entries are built and name .mcp.json, the Codex and Grok managed regions, and the home-file writers.",
      "blocking": false
    },
    {
      "id": "J-2",
      "severity": "MEDIUM",
      "file": "docs/91-rfc/rfc-2026-10-31-runner-memory-parity-2b.md",
      "line_or_hunk": "Revision 2 table, row C2",
      "quote": "the catalog key `claude_memory_route` (`direct` or `bridge`) exists and is `direct`",
      "problem": "Revision 2 says it wins over the body, and this cell still says the route is direct. Both catalogs set claude_memory_route: bridge, and the tracked .mcp.json is the principal-free bridge form.",
      "failure_scenario": "A reader follows revision 2 and believes Claude Code is still on direct HTTP in this checkout.",
      "fix": "Change that cell to bridge, and name the exception for a repo that lacks scripts/runner/dopemux-run.sh.",
      "blocking": false
    },
    {
      "id": "J-3",
      "severity": "INFO",
      "file": "docs/90-adr/adr-mcpint-002-agent-exposure-and-read-plane.md",
      "line_or_hunk": "Proposed amendment, exposure matrix",
      "quote": "Claude Code stays on direct HTTP until its separate move",
      "problem": "The proposed Wave 2B amendment still describes Claude Code as on direct HTTP. The move is in this diff. The section status is proposed, not accepted, so it does not change the accepted ADR.",
      "failure_scenario": "Someone treats the draft matrix as current and leaves Claude on a direct entry after merge.",
      "fix": "Update the draft to the bridge route before the operator accepts it.",
      "blocking": false
    }
  ],
  "checks": {
    "1": "PASS. Generated shared entries omit --principal, own-file entries carry only that runner's principal, and resolve_principal refuses a mismatch or two markers with no matching --principal before discovery or get_token.",
    "2": "PASS. The gate discards the token unread, the doctor and dry-run print names rather than values, the Grok gate-failure preview is only the managed region, and private writes keep the existing mode.",
    "3": "PASS. PreToolUse red-lane edits and Codex apply_patch still block with exit 2 or a Grok JSON deny, and reads, unknown tools, and shell mentions follow the approved warn-only and fail-open rules.",
    "4": "PASS. The per-runner gate requires auth_hash_file ok and a token and refuses before any write; unparseable files and gate failures write nothing; foreign entries and modes are preserved; the launch root stays checkout-relative only when dopemux-run.sh exists.",
    "5": "PASS. bridge_backend redirects stdout to stderr, attaches for the session, starts a stopped sidecar, and only then discovers the profile and reads the token; a LaunchError does not call get_token.",
    "6": "PASS. The doctor matches Grok own-over-shared precedence, flags direct HTTP, a shared principal, a missing or exposure-denied entry, and unqualified health, and reports unreachable health and bridge startup as unknown rather than OK.",
    "7": "PASS. The new tests call the real resolver, launcher script, guard, renderers, and doctor, and autouse fixtures clear runner markers so an inherited CLAUDECODE does not change the result.",
    "8": "FAIL. AGENTS.md and the operator how-tos match the bridge route, but runner-hooks.md still says the W05 bridge entries are not built and the RFC C2 row still says the catalog route is direct.",
    "9": "PASS. No further identity, secret, fail-open, or config-clobber defect appears in the code or the proof records beyond those stale sentences and the recorded limitations."
  },
  "known_limitations_assessment": "K-1 through K-4 stay acceptable as non-blocking. Each fails closed or is structural: a port move refuses before a token is sent, generated paths are machine-specific only in a repo that lacks the launcher, the catalog-history test fails because the catalogs were authorized to change, and dopemux mcp launch refuses a bridge-shaped entry while the bridge itself uses bridge_backend. None lets a caller write as another principal or send a token.",
  "coverage": {
    "code_files_reviewed": [
      ".claude/claude.md",
      ".claude/hooks/mcp_health_probe.py",
      ".claude/settings.json",
      ".codex/config.toml",
      ".codex/hooks.json",
      ".gitignore",
      ".grok/hooks/dopemux.json",
      ".mcp.json",
      "AGENTS.md",
      "claudedocs/plans/2026-11-05-runner-memory-parity-2b.md",
      "config/repo_hygiene/root_hygiene_policy.json",
      "docs/02-how-to/mcp-integration-guide.md",
      "docs/02-how-to/mcp-setup-other-repos.md",
      "docs/02-how-to/runner-memory-identity.md",
      "docs/02-how-to/runner-memory-other-runners.md",
      "docs/03-reference/runner-hooks.md",
      "docs/90-adr/adr-mcpint-002-agent-exposure-and-read-plane.md",
      "docs/90-adr/adr-mcpint-002-amendment-runner-identity.md",
      "docs/90-adr/adr-mcpint-003-implicit-context-channels.md",
      "docs/91-rfc/rfc-2026-10-31-runner-memory-parity-2b.md",
      "mcp-proxy-config.copilot.yaml",
      "mcp_catalog.yaml",
      "schemas/mcp/fleet-catalog.schema.json",
      "scripts/repo_control_plane_extract.py",
      "scripts/runner/dopemux-run.sh",
      "src/dopemux/auth/runners.py",
      "src/dopemux/auth/tokens.py",
      "src/dopemux/claude/native_hooks.py",
      "src/dopemux/cli.py",
      "src/dopemux/commands/mcp_commands.py",
      "src/dopemux/commands/runner_hooks_commands.py",
      "src/dopemux/mcp/config_repair.py",
      "src/dopemux/mcp/default_catalog.yaml",
      "src/dopemux/mcp/fleet_catalog.py",
      "src/dopemux/mcp/http_stdio_bridge.py",
      "src/dopemux/mcp/launcher.py",
      "src/dopemux/mcp/mcp_json.py",
      "src/dopemux/mcp/runner_configs.py",
      "src/dopemux/mcp/runner_doctor.py",
      "src/dopemux/private_files.py",
      "src/dopemux/runner_hooks/__init__.py",
      "src/dopemux/runner_hooks/core.py",
      "src/dopemux/runner_hooks/events.py",
      "src/dopemux/runner_hooks/render.py",
      "src/dopemux/runner_hooks/translators.py",
      "tests/arch/test_mcp_fleet_catalog_contract.py",
      "tests/unit/runner_memory_2a_r2_w03/test_auth_commands.py",
      "tests/unit/runner_memory_2a_r2_w03/test_auth_helper.py",
      "tests/unit/runner_memory_2a_r2_w04/conftest.py",
      "tests/unit/runner_memory_2a_r2_w04/test_identity_and_compat.py",
      "tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py",
      "tests/unit/runner_memory_2b/__init__.py",
      "tests/unit/runner_memory_2b/conftest.py",
      "tests/unit/runner_memory_2b/doctor_fixtures/env.mcp.json",
      "tests/unit/runner_memory_2b/doctor_fixtures/header.mcp.json",
      "tests/unit/runner_memory_2b/doctor_fixtures/jsonc.mcp.json",
      "tests/unit/runner_memory_2b/doctor_fixtures/nested_toml.config.toml",
      "tests/unit/runner_memory_2b/doctor_fixtures/unparseable.config.toml",
      "tests/unit/runner_memory_2b/doctor_fixtures/url_userinfo.mcp.json",
      "tests/unit/runner_memory_2b/fixtures/claude/PostToolUse.edit.json",
      "tests/unit/runner_memory_2b/fixtures/claude/PostToolUse.json",
      "tests/unit/runner_memory_2b/fixtures/claude/PostToolUse.mcp.json",
      "tests/unit/runner_memory_2b/fixtures/claude/PreToolUse.blocked.json",
      "tests/unit/runner_memory_2b/fixtures/claude/PreToolUse.edit.json",
      "tests/unit/runner_memory_2b/fixtures/claude/PreToolUse.json",
      "tests/unit/runner_memory_2b/fixtures/claude/PreToolUse.mcp.json",
      "tests/unit/runner_memory_2b/fixtures/claude/SessionStart.json",
      "tests/unit/runner_memory_2b/fixtures/claude/Stop.json",
      "tests/unit/runner_memory_2b/fixtures/codex/PostToolUse.edit.json",
      "tests/unit/runner_memory_2b/fixtures/codex/PostToolUse.json",
      "tests/unit/runner_memory_2b/fixtures/codex/PreToolUse.blocked.json",
      "tests/unit/runner_memory_2b/fixtures/codex/PreToolUse.edit.json",
      "tests/unit/runner_memory_2b/fixtures/codex/PreToolUse.mcp.json",
      "tests/unit/runner_memory_2b/fixtures/codex/SessionStart.json",
      "tests/unit/runner_memory_2b/fixtures/codex/Stop.json",
      "tests/unit/runner_memory_2b/fixtures/commandcode/SessionStart.json",
      "tests/unit/runner_memory_2b/fixtures/commandcode_slugs.json",
      "tests/unit/runner_memory_2b/fixtures/grok/PostToolUse.edit.json",
      "tests/unit/runner_memory_2b/fixtures/grok/PostToolUse.json",
      "tests/unit/runner_memory_2b/fixtures/grok/PostToolUse.mcp.json",
      "tests/unit/runner_memory_2b/fixtures/grok/PreToolUse.blocked.json",
      "tests/unit/runner_memory_2b/fixtures/grok/PreToolUse.edit.json",
      "tests/unit/runner_memory_2b/fixtures/grok/PreToolUse.json",
      "tests/unit/runner_memory_2b/fixtures/grok/PreToolUse.mcp.json",
      "tests/unit/runner_memory_2b/fixtures/grok/SessionStart.json",
      "tests/unit/runner_memory_2b/fixtures/grok/Stop.json",
      "tests/unit/runner_memory_2b/golden/claude/PermissionRequest.json",
      "tests/unit/runner_memory_2b/golden/claude/PostToolUse.edit.json",
      "tests/unit/runner_memory_2b/golden/claude/PostToolUse.json",
      "tests/unit/runner_memory_2b/golden/claude/PostToolUse.mcp.json",
      "tests/unit/runner_memory_2b/golden/claude/PostToolUse.read_proof.json",
      "tests/unit/runner_memory_2b/golden/claude/PostToolUse.write_proof.json",
      "tests/unit/runner_memory_2b/golden/claude/PostToolUseFailure.json",
      "tests/unit/runner_memory_2b/golden/claude/PreCompact.json",
      "tests/unit/runner_memory_2b/golden/claude/PreToolUse.blocked.json",
      "tests/unit/runner_memory_2b/golden/claude/PreToolUse.edit.json",
      "tests/unit/runner_memory_2b/golden/claude/PreToolUse.edit_mcp_json.json",
      "tests/unit/runner_memory_2b/golden/claude/PreToolUse.edit_red_lane.json",
      "tests/unit/runner_memory_2b/golden/claude/PreToolUse.json",
      "tests/unit/runner_memory_2b/golden/claude/PreToolUse.mcp.json",
      "tests/unit/runner_memory_2b/golden/claude/PreToolUse.read_mcp_json.json",
      "tests/unit/runner_memory_2b/golden/claude/PreToolUse.read_red_lane.json",
      "tests/unit/runner_memory_2b/golden/claude/SessionEnd.json",
      "tests/unit/runner_memory_2b/golden/claude/SessionStart.json",
      "tests/unit/runner_memory_2b/golden/claude/Stop.json",
      "tests/unit/runner_memory_2b/golden/claude/SubagentStart.json",
      "tests/unit/runner_memory_2b/golden/claude/SubagentStop.json",
      "tests/unit/runner_memory_2b/golden/claude/UserPromptSubmit.json",
      "tests/unit/runner_memory_2b/golden/claude/workflow.PreToolUse.json",
      "tests/unit/runner_memory_2b/golden/claude/workflow.PreToolUse_limit_deny.json",
      "tests/unit/runner_memory_2b/golden/claude/workflow.SessionStart.json",
      "tests/unit/runner_memory_2b/golden/claude/workflow.Stop_block.json",
      "tests/unit/runner_memory_2b/golden/codex/PermissionRequest.json",
      "tests/unit/runner_memory_2b/golden/codex/PostToolUse.apply_patch_proof.json",
      "tests/unit/runner_memory_2b/golden/codex/PostToolUse.edit.json",
      "tests/unit/runner_memory_2b/golden/codex/PostToolUse.json",
      "tests/unit/runner_memory_2b/golden/codex/PreCompact.json",
      "tests/unit/runner_memory_2b/golden/codex/PreToolUse.apply_patch_harmless.json",
      "tests/unit/runner_memory_2b/golden/codex/PreToolUse.apply_patch_mcp_json.json",
      "tests/unit/runner_memory_2b/golden/codex/PreToolUse.apply_patch_move_into_red_lane.json",
      "tests/unit/runner_memory_2b/golden/codex/PreToolUse.apply_patch_red_lane.json",
      "tests/unit/runner_memory_2b/golden/codex/PreToolUse.blocked.json",
      "tests/unit/runner_memory_2b/golden/codex/PreToolUse.edit.json",
      "tests/unit/runner_memory_2b/golden/codex/PreToolUse.mcp.json",
      "tests/unit/runner_memory_2b/golden/codex/SessionEnd.json",
      "tests/unit/runner_memory_2b/golden/codex/SessionStart.json",
      "tests/unit/runner_memory_2b/golden/codex/Stop.json",
      "tests/unit/runner_memory_2b/golden/codex/SubagentStart.json",
      "tests/unit/runner_memory_2b/golden/codex/SubagentStop.json",
      "tests/unit/runner_memory_2b/golden/codex/UserPromptSubmit.json",
      "tests/unit/runner_memory_2b/golden/codex/workflow.Stop_block.json",
      "tests/unit/runner_memory_2b/test_a38_review_fixes.py",
      "tests/unit/runner_memory_2b/test_a39_review_fixes.py",
      "tests/unit/runner_memory_2b/test_bridge_principal.py",
      "tests/unit/runner_memory_2b/test_claude_route.py",
      "tests/unit/runner_memory_2b/test_copilot_route.py",
      "tests/unit/runner_memory_2b/test_generate_runner_global.py",
      "tests/unit/runner_memory_2b/test_hook_output_parity.py",
      "tests/unit/runner_memory_2b/test_launcher.py",
      "tests/unit/runner_memory_2b/test_runner_doctor.py",
      "tests/unit/runner_memory_2b/test_runner_gate.py",
      "tests/unit/runner_memory_2b/test_runner_hooks.py",
      "tests/unit/runner_memory_2b/test_runner_renderers.py",
      "tests/unit/runner_memory_2b/test_runner_table.py",
      "tests/unit/runner_memory_2b/test_w13_review_fixes.py",
      "tests/unit/runner_memory_2b/test_w14_review_fixes.py",
      "tests/unit/runner_memory_2b/test_w15_review_fixes.py",
      "tests/unit/test_mcp_bridge_runtime.py",
      "tests/unit/test_mcp_commands_catalog.py",
      "tests/unit/test_mcp_fleet_catalog.py",
      "tests/unit/test_mcp_fleet_catalog_profile_quarantine.py",
      "tests/unit/test_mcp_launcher_render.py"
    ],
    "code_files_not_reviewed": [],
    "proof_reviewed": "ALL"
  },
  "auditor_model": "grok-4.5"
}
```

## Checks

- **Check 1**: PASS. Generated shared entries omit --principal, own-file entries carry only that runner's principal, and resolve_principal refuses a mismatch or two markers with no matching --principal before discovery or get_token.
- **Check 2**: PASS. The gate discards the token unread, the doctor and dry-run print names rather than values, the Grok gate-failure preview is only the managed region, and private writes keep the existing mode.
- **Check 3**: PASS. PreToolUse red-lane edits and Codex apply_patch still block with exit 2 or a Grok JSON deny, and reads, unknown tools, and shell mentions follow the approved warn-only and fail-open rules.
- **Check 4**: PASS. The per-runner gate requires auth_hash_file ok and a token and refuses before any write; unparseable files and gate failures write nothing; foreign entries and modes are preserved; the launch root stays checkout-relative only when dopemux-run.sh exists.
- **Check 5**: PASS. bridge_backend redirects stdout to stderr, attaches for the session, starts a stopped sidecar, and only then discovers the profile and reads the token; a LaunchError does not call get_token.
- **Check 6**: PASS. The doctor matches Grok own-over-shared precedence, flags direct HTTP, a shared principal, a missing or exposure-denied entry, and unqualified health, and reports unreachable health and bridge startup as unknown rather than OK.
- **Check 7**: PASS. The new tests call the real resolver, launcher script, guard, renderers, and doctor, and autouse fixtures clear runner markers so an inherited CLAUDECODE does not change the result.
- **Check 8**: FAIL. AGENTS.md and the operator how-tos match the bridge route, but runner-hooks.md still says the W05 bridge entries are not built and the RFC C2 row still says the catalog route is direct.
- **Check 9**: PASS. No further identity, secret, fail-open, or config-clobber defect appears in the code or the proof records beyond those stale sentences and the recorded limitations.

## Accepted risks (operator, Amendment 40)

- J04 check 8 FAIL: four stale doc sentences (J-1 runner-hooks.md, J-2 RFC revision 2 row C2, J-3 proposed ADR-MCPINT-002 amendment, TL-1 runner-memory-identity.md init step) still say Claude Code is on direct HTTP or the memory track is unbuilt; follow-up #1545.
- K-4: manual `dopemux mcp launch conport|dope-memory` refuses bridge-shaped entries (fails closed; the bridge is unaffected); follow-up #1544.
- K-1 (#1541, Amendment 33): after a sidecar port move with the old port taken, the bridge fails closed until repair-config and a reconnect.
- K-2 (Amendment 34): in a project without scripts/runner/dopemux-run.sh, generated Codex/Grok entries name the dopemux checkout's launcher by absolute path.
- K-3 (Amendment 28): the live-catalog history test fails by design on this branch.
- No live acceptance has run for any runner (Claude Code on the bridge, Grok, Command Code, Copilot): NOT_RUN. Claude Code needs a runner:claude token after merge or its memory servers refuse at start-up.
- Amendments 34 and 35 are not ratified by the operator.
- Auditor model identity beyond the usage receipt (grok-4.7-build) is UNKNOWN; the verdict self-reports grok-4.5.
- The audit ran without tools and judged the supplied diff and header only; validation_status NOT_RUN inside the audit. Repo-wide make lint and make type-check: NOT_RUN.
