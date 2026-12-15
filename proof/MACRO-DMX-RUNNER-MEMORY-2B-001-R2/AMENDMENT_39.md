# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 39: J04 finding J-1 (stale docs) and the bot-finding rule

**Status:** RECORDED ON THE OPERATOR'S WORD (2026-12-14).

## In answer to

The J04 audit (contained Grok CLI, requested `grok-4.7`, usage receipt `grok-4.7-build`, effort high, no tools, one turn) ran once on frozen head `1b7dbff46`, PR diff sha256 `6d3ead2a5e81689dbb7f9d340e2fce7c596b509cbb8a77bb6897f6160bfaa19b`. It echoed the end nonce, the subject hash and the head, and listed all 151 non-proof files as reviewed. Verdict: `PASS_WITH_RISKS`. Checks 1-7 and 9 passed. Check 8 (docs) failed with one non-blocking MEDIUM finding:

- **J-1.** Both catalogs set `claude_memory_route: bridge` (W11F, `2ca116312`), and the tracked `.mcp.json` renders `conport` and `dope-memory` as the principal-free bridge. Five documents still say Claude Code is on direct HTTP, that `bridge` is not switched on, or that the memory track (W05-W08) is not built: `AGENTS.md`, `.claude/claude.md`, `docs/02-how-to/runner-memory-identity.md`, `docs/02-how-to/runner-memory-other-runners.md` and `docs/03-reference/runner-hooks.md`.

The team lead confirmed J-1 in the files. While checking, the team lead also found that no document tells the operator to issue a `runner:claude` token. The bridge refuses at start-up without one (`http_stdio_bridge._run_streamable`: `AuthError` becomes a start-up failure). So once this merges, Claude Code's memory servers in this repository stay unavailable until the token exists.

The team lead asked: "Do you want me to fix the five docs as round 11 and re-run the Grok audit, and apply that triage rule to any Codex bot findings on the new head?" The triage rule was put in the same message:

- fix in the same round, without asking again: a finding about identity, secrets, a check that should block but lets things through, or clobbering user config (the audit's blocking bar);
- record, and tell Grok as a known limitation with a follow-up issue, with no fix: anything else, such as docs wording, diagnostics noise or style;
- report every finding to the operator before the audit runs either way.

Operator (verbatim): "yes"

## Rulings

1. **Budget extension:** one further correction round (11), done as a team-lead edit, docs only. No child dispatch (dispatches stay 15 of 15).
2. **Fix:** the five documents state what the branch does:
   - both catalogs say `bridge`;
   - the tracked `.mcp.json` runs `conport` and `dope-memory` through the principal-free bridge, which reads `CLAUDECODE`;
   - a repo without `scripts/runner/dopemux-run.sh` keeps direct entries;
   - Claude Code needs a `runner:claude` token (`dopemux auth issue runner:claude --apply`), and without it the memory servers refuse at start-up;
   - the W05-W08 renderers, writers and doctor are built.

   Every live-acceptance statement stays `NOT_RUN`.
3. **Re-audit:** the J04 result at `1b7dbff46` is void for merge, because the docs change after it. After CI and the Codex bot settle on the new head, the same contained Grok route runs once more on the whole PR diff.
4. **Bot-finding rule:** the triage rule above applies to Codex bot findings on the new head, for this round.

## Acceptance (the team lead re-runs these)

- Doc and governance tests (`tests/docs`, `tests/governance`, frontmatter and link checks if present) pass.
- Full `make test` on the new head against the `479233ea1` baseline: no new failure apart from the Amendment 28 catalog guard.
- `git diff --check` clean; no home path, user name or email in tracked files.

## Still pending

Amendment 34's reading of "do all - best/highest quality option" and Amendment 35's same-dispatch resume of W15 have not been ratified.

## Counters

Child dispatches 15 of 15. Correction rounds 11 of 11 (this extension). Intermediate audits 0. Final audits run: 1 (J04 at `1b7dbff46`, PASS_WITH_RISKS, void after this change); 1 more authorized.

## Rollback

`git revert` the docs commit and the commit that adds this file.
