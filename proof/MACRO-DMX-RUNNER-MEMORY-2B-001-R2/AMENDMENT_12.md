# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 12: W05B runs on the CLI runner, by the team lead

**Status: RECORDED ON THE OPERATOR'S WORDS (2026-12-08).** No child packet is dispatched.

## What the operator ruled

The team lead's message offered two choices (verbatim):

> 1. **Follow the packet:** open W05B in the Claude desktop app on Opus 5.5 at `xhigh`, in this worktree. [...]
> 2. **Change the route:** say "run W05B here at xhigh on CLI". I'd record it as Amendment 12 (W05B's runner changed from desktop to CLI, team lead running it, by your instruction). You'd also need to set effort to `xhigh` first. [...]

Operator's answer (verbatim): "2".

## Ruling

1. W05B's `preferred_route.runner` changes from `claude-code-desktop` to the Claude Code CLI (`CLAUDE_CODE_ENTRYPOINT=cli`). The model stays `claude-opus-5-5`. `allowed_fallbacks` stays `[]`.
2. The team lead session runs W05B itself. No child, no subagent, so C03 (advisor budget 0, no delegation) holds. The team lead also commits it (C02 is unchanged).
3. Effort: the packet names `xhigh`. The only runtime receipt seen is the `/model` output, which set the effort to `high`. No later effort change was seen. The operator answered "2" after the message said effort had to be `xhigh`. This is recorded as an **open deviation** and is not claimed as waived. It has no bearing on the proof's mechanics: W05B makes no model call, and its three commands are fixed by T03. The operator can reject the run on this ground; the rollback is below.

## Unchanged

T01-T05, the write surface `proof/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/W05B/`, the J04 audit and its DIFFERENT_FAMILY independence, and the W06 dependency on W05B (T05).

## Rollback

`git revert` the commit that adds this file and `W05B/`. W05B then reverts to NOT_RUN, and W06 stays blocked.

## Counters

Child dispatches: 6 of 13 (unchanged). Correction rounds: 4 of 6 (unchanged). Intermediate audits: 0. Advisor calls by children: 0.
