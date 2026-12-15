# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 40: J04 accepted at 4392d2206, open records

**Status:** RECORDED ON THE OPERATOR'S WORD (2026-12-15T04:59:52Z).

## In answer to

After the Amendment 39 docs commit (`708d7e809`) and the preview fix (`4392d2206`) were pushed, CI settled with only the three audit-dependent checks failing. The Codex review bot completed on `4392d2206` with one finding, K-4 below. It was triaged under Amendment 39 ruling 4: recorded, not fixed. Its thread was answered and resolved. Nothing was pushed after that.

The J04 audit then ran a second time on the whole PR diff at `4392d2206`, by the same contained Grok route:

- PR diff sha256 `e0eacb989d4f13b53f70f888158dd026d989082313ed4c5232cd6a617694eb77`, 228 files, 152 outside `proof/`.
- The stream reports `init.tools == []` and 0 tool_use blocks in one turn.
- Grok echoed the end nonce, the subject hash and the head, and listed all 152 non-proof files as reviewed (proof: ALL).
- Requested model `grok-4.7`; the usage receipt says `grok-4.7-build`; the verdict self-reports `grok-4.5`, which is not identity evidence.

Verdict: `PASS_WITH_RISKS`. Checks 1-7 and 9 passed. Check 8 (docs) failed with three non-blocking findings:

- J-1 (MEDIUM): `docs/03-reference/runner-hooks.md`.
- J-2 (MEDIUM): `docs/91-rfc/rfc-2026-10-31-runner-memory-parity-2b.md`, Revision 2 row C2.
- J-3 (INFO): `docs/90-adr/adr-mcpint-002-agent-exposure-and-read-plane.md`, proposed amendment.

Each still describes Claude Code as on direct HTTP or the memory track as unbuilt. The team lead confirmed all three and found a fourth: `docs/02-how-to/runner-memory-identity.md`, in the `dopemux mcp init` step.

The team lead asked: "Do you want me to accept this PASS_WITH_RISKS audit, open the docs follow-up issue, and build the proof bundle at `4392d2206` for you to sign (option 1)?"

Operator (verbatim): "yes"

## Rulings

1. **J04 governs at `4392d2206`:** run 2, `PASS_WITH_RISKS`. Run 1 at `1b7dbff46` (`PASS_WITH_RISKS`; one docs finding, partly fixed by `708d7e809`) is superseded.
2. **Accepted risks, open:**
   - J-1, J-2, J-3 and the fourth stale sentence: follow-up issue #1545, a docs-only PR after merge.
   - K-4 (Codex bot, `4392d2206`, follow-up issue #1544): with the bridge route, `dopemux mcp launch conport|dope-memory` refuses with `LAUNCH_MCP_JSON_NOT_MANAGED`, because `launcher._is_launcher_entry` accepts only `["mcp","launch",name]`, and its `repair-config --apply` remedy cannot clear it. The bridge itself does not use that check (`launcher.bridge_backend`). It fails closed.
   - K-1, K-2 and K-3 stay as recorded (Amendments 33, 34 and 28).
3. **Proof bundle:** a proof-only successor commit adds this amendment, `AUDITOR_REPORT.md`, `PROOF.json` and `review_bundle/` in this directory, plus the attestation `proof/pr_merge/embedded-audit/pr-1533/PROOF.json`. The 1.2 MB PR diff and the prompt that embeds it stay in off-repo custody: `git diff 479233ea1 4392d2206` rebuilds the diff, and its sha256 pins it.
4. **Signature, push of the bundle and merge:** operator.

## Still pending

Amendment 34's reading of "do all - best/highest quality option" and Amendment 35's same-dispatch resume of W15 have not been ratified. The audit treated their rulings as the team lead's.

## Counters

Child dispatches 15 of 15. Correction rounds 11 of 11. Intermediate audits 0. Final audits run: 2 (run 1 superseded, run 2 governs).

## Rollback

`git revert` the proof-only commit that adds this file.
