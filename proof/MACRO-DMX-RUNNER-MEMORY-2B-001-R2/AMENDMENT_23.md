# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 23: W12 return verified and committed

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-09).

**In answer to (verbatim, the team lead's options):** "1. **\"1, push\"**: I write Amendment 23, commit W12 by explicit paths, and push all three commits to PR #1533. 2. **\"push\"**: push only the schema fix now, so PR #1533's catalog contract tests pass again. W12 waits. 3. **\"hold\"**: change nothing more for now."

**Operator's answer (verbatim):** "1"

This is read as option 1: record this amendment, commit W12's nine files by explicit paths, and push the schema fix (Amendment 22), the W12 commit and this amendment to PR #1533.

## Return

The W12 child (`TP-DMX-RUNNERMEM2B-R2-W12-DOCS-001`, Sonnet 5.5, medium effort, the 11th of 13 child dispatches) returned `READY_FOR_AUDIT` from HEAD `6478bfccb`. Observed model: UNKNOWN (no runtime receipt). Advisor calls: 0.

Files (all inside W12's write surface): the new `docs/02-how-to/runner-memory-other-runners.md`, and changes to `docs/02-how-to/runner-memory-identity.md`, `AGENTS.md`, `.claude/claude.md`, `mcp_catalog.yaml`, `src/dopemux/mcp/default_catalog.yaml` (facade comment only), `docs/90-adr/adr-mcpint-002-agent-exposure-and-read-plane.md`, `docs/90-adr/adr-mcpint-003-implicit-context-channels.md` (proposed-amendment sections, status `proposed`), and `docs/91-rfc/rfc-2026-10-31-runner-memory-parity-2b.md` (revision 2).

The child's one blocker (2 arch schema tests failing because of W11's `claude_memory_route`) was W11's, not W12's. Amendment 22 fixed it.

## Team-lead verification (re-run, not taken from the child's report)

| Check | Result |
|---|---|
| Changed paths against W12's `write_surface` | all 9 inside, none outside |
| `pre-commit run docs-frontmatter-guard --files` (the 7 changed Markdown files) | Passed, exit 0 |
| `cmp mcp_catalog.yaml src/dopemux/mcp/default_catalog.yaml` | identical |
| `pytest tests/unit/test_mcp_fleet_catalog.py tests/arch/test_mcp_fleet_catalog_contract.py tests/unit/runner_memory_2b` (on HEAD `55bea872c`) | 945 passed, exit 0 |
| `git diff --check` | clean |
| Privacy scan of the diff and the new file (home paths, user names, e-mail) | none |
| `shasum -a 256` of the RFC | `c90d4fa5c9c42c2f7b4f5219f8e9049af90deeee2bf9397453f84a8f6dd76e30` |

The child's RFC hash (`074d85fb...`) was taken before its last one-phrase edit to the C12 row. The hash above is of the file as committed.

`markdownlint` was not run (NOT_RUN). The final audit is held for J04 (NOT_RUN).

## Open items the child raised (not ruled; carried forward)

1. "install replaces register": the plan (lines 599, 613) and a comment in `src/dopemux/cli.py` still say "register". Both are outside W12's surface. W12 fixed the RFC.
2. The `dcp-readonly-facade` `agents:` rows still say `read-plane` for codex, opencode, gemini and copilot. That conflicts with "not wired to CLI runners". Changing it is a contract change, so it is noted in the ADR-002 draft only.
3. C1-C6 approval is taken from the plan header ("Approve plan", 2026-11-05). C17 and C18 approval (2026-11-12) is also from the plan header.
4. Grok folder trust: UNKNOWN in the how-to.
5. Codex trust step: the W0 override key form is flagged "tried, not confirmed".
6. Copilot entry shape (`type` or `tools`): UNKNOWN (Amendment 15 ruling 1).
7. The facade README still says "12 tools". It is outside W12's surface. The ADR-002 draft notes the mismatch.

None blocks W11F. Items 1, 2 and 7 need a later packet or a contract decision.

## Counters

Child dispatches 11 of 13 (unchanged). One packet remains: W11F. Correction rounds 5 of 6 (unchanged). Intermediate audits 0. The final audit is still held for J04.

## Rollback

`git revert` the W12 commit and the commit that adds this file. The docs return to their state at `55bea872c`. Nothing outside docs, the catalog comment and `AGENTS.md`/`.claude/claude.md` text is touched.
