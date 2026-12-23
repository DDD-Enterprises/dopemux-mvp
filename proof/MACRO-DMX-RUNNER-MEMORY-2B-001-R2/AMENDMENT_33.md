# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 33: bridge port after a sidecar restart, recorded as a known limitation

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-11).

## In answer to

After W14 was pushed (head `04af51ca3`), the Codex review bot raised a P1 (thread `PRRT_kwDOPyIw987C_S6Y`, `src/dopemux/mcp/http_stdio_bridge.py:595`). The team lead confirmed it and offered: A, fix it now with a further dispatch and correction round; B, record it as a known limitation with a follow-up issue; C, undo W13's automatic start.

Operator (verbatim): "1 B, 2 explain the governance changes"

"1 B" is the ruling recorded here. "2 ..." concerns a separate local governance change and does not apply to this macro.

## Finding

The bridge reads each server's port from `.envrc.dopemux-mcp` (`discover_profile`), and `bridge_runtime.runtime_session` re-checks that binding on every exchange. Ports are lease-based: `lifecycle._resolve_ports` documents that "the returned port replaces the envrc's (the envrc is informational)". Since W13 the bridge starts a stopped sidecar itself; if the old port was taken while the sidecar was down, the start leases a new port, the envrc keeps the old one, and the bridge's ownership check refuses. The runner then shows no memory tools. It fails closed: no token is sent. The same gap existed before W13 whenever a manual `dopemux mcp start` moved a port.

## Ruling

Known limitation, not fixed in this PR. Reasons: rare (needs the old port taken while the sidecar is down), fail-closed, present before W13, and a proper fix changes the bridge's token-guarding qualification, which belongs in its own scoped change with its own audit.

- Follow-up issue: #1541.
- How-to note added to `docs/02-how-to/runner-memory-identity.md` ("Before step 10"), with the workaround `dopemux mcp repair-config --apply` then reconnect. The workaround is NOT_RUN live: `repair-config` plans envrc ports through the lease allocator, which keeps this identity's existing lease, but this was read from code, not observed.
- The review thread is answered with the issue link and resolved.
- The final audit is told about this limitation.

This is a team-lead documentation edit: not a child dispatch, not a correction round.

## Counters

Child dispatches 14 (all used). Correction rounds 7 (all used). Intermediate audits 0. The final audit is held for J04, which waits for the bot reviews of the new head and CI to settle.

## Rollback

`git revert` the commit that adds this file and the how-to note. Issue #1541 stays open regardless.
