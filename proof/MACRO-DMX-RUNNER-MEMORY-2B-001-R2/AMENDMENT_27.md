# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 27: live Claude Code bridge write, and a pre-existing ledger defect

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-10).

## In answer to

After the `runner:claude` token was issued (2026-12-10T01:48:46Z), the team lead asked for live evidence that Claude Code reaches memory through the bridge from this worktree. The first probe write failed with `disk I/O error`. The team lead traced the cause and asked whether to restart the worktree's dope-memory sidecar and retry.

Operator (verbatim): "yes"

The team lead then offered to record the result as this amendment.

Operator (verbatim): "write ammendment 2 and also spin off a fix for main with a sonnet worker that will publish and get the fix merged"

The team lead reads "ammendment 2" as Amendment 27, the next free number. Issued amendments are not rewritten.

## Evidence: Claude Code through the bridge

A Claude Code session started in this worktree (not resumed; a resumed session keeps its original folder).

| Check | Result |
|---|---|
| `/mcp` header | `Project MCPs (<worktree>/.mcp.json)` |
| Bridge processes | `http_stdio_bridge --server conport` and `--server dope-memory`, children of the Claude process whose working directory is the worktree |
| Bridge environment | `CLAUDECODE=1`, `PYTHONPATH=<worktree>/src`; no `--principal` flag, the principal comes from the marker (Amendment 02) |
| `--fail-closed` start | both bridges stayed up, so the token lookup did not refuse |
| Probe write (dope-memory `memory_store`) | entry `029fd54ac2e2789f2e348e693e02106a38d05c9fc0ab4ec15e015d0cbf6c560a`, 2026-12-10T05:38:54Z, `research` / `manual_note`, tags `["bridge-probe"]` |
| Stored principal | `write_principal = runner:claude`, `write_principal_self_asserted = 0` |

Read read-only (`mode=ro`) from the worktree's ledger in the sidecar `dopemux-dopemux-mvp-9773-dope-memory`.

Not exercised: a ConPort write through the bridge (Claude or Codex), and a write without a token.

Two earlier probe calls were rejected by input checks (`category 'test'`, `entry_type 'manual'`). The team lead's prompt was wrong; nothing was stored.

## Finding: pre-existing ledger defect (not introduced by Wave 2B)

- The sidecar's `/data` is a virtiofs bind of `<checkout>/.dopemux`. The ledger is `chronicle.sqlite`. compose pins the server to `DOPEMUX_SQLITE_JOURNAL_MODE=DELETE`.
- Host-side `src/dopemux/memory/capture_client.py` opens the same file and runs `PRAGMA journal_mode = WAL` on every capture (native hooks as `internal:hooks`, untracked-work as `internal:cli`). The file header then says WAL (bytes 18/19 = 2).
- WAL's `-shm` shared memory cannot be shared between the macOS host and the Docker VM. The server's next write failed with `disk I/O error` at 2026-12-10T04:25:44Z. A host hook recorded that failure in the same ledger 0.2 s later.
- The WAL line came in with `7ee1cefcd`; the DELETE pin with `ea4f5831c`. Both are on `main`.
- The main checkout's ledger (sidecar `dcd6`) also had a WAL header on 2026-12-10. Its writes are expected to fail the same way.

## Recovery used

`dopemux mcp restart --services dope-memory` for this worktree only (dry run first; exit 0; same container and port). The server's fresh connection set DELETE before writing, and the header read `1 1` after the probe. This lasts only until the next host capture sets WAL again.

## Fix outside this macro

The fix goes to `main` in its own PR, branch `fix/chronicle-capture-journal-mode`, by one Sonnet worker. Team-lead design ruling: the host capture uses `DOPEMUX_SQLITE_JOURNAL_MODE` when set and valid, and DELETE otherwise. It never forces WAL. The worker may open the PR and handle CI and bot reviews. It may not merge. An independent audit by a non-Claude family runs before the team lead takes the PR to merge on the operator's word above.

This dispatch is a separate operator mandate. It does not count against this macro's budgets and does not change this branch.

## Counters

Child dispatches: 12 of 13 (unchanged). Correction rounds: 5 of 6 (unchanged). Intermediate audits: 0. The final audit is still held for J04.

## Rollback

`git revert` the commit that adds this file. The sidecar restart needs no rollback.
