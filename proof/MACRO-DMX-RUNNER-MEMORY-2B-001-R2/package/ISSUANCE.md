# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Issuance Record (build, plan Tasks 3-12)

**Issued**: 2026-11-12 by the Control Tower supervisor session that ran W0 and revised the plan (Claude Code desktop, `claude-opus-5-5`, effort `xhigh`).
**Why**: W0 is done and J01 is met. The operator set the scope on 2026-11-11 (OpenCode and AGY out; Copilot and Command Code memory identity only) and approved C17 and C18 on 2026-11-12 ("Approve both"). This revision issues the build, as 2A's R2 did.
**Plan**: `claudedocs/plans/2026-11-05-runner-memory-parity-2b.md` revision 2, sha256 `7479fa612d67037bd105edaf948266d8516f21ad2ad5584ed933f52ec9fc462b`, rows C1-C25.
**Design**: `docs/91-rfc/rfc-2026-10-31-runner-memory-parity-2b.md`, sha256 `27b455c764424d11daa316291c0cbc73bce910dad826d8cd8b3280cc60e82366` (W12 folds in revision 2).
**Evidence**: `proof/MACRO-DMX-RUNNER-MEMORY-2B-001/W0/W0_FINDINGS.json` sha256 `29b121982fcf6586f9ab1480e616db510cea216db3d8dfa19b26586c66b2e06e`, `W0_FINDINGS.md` sha256 `925b912e4a8a53d1d674fca730f227db27bd3a0f1bfd2a936309ccb219156c9f`, fixtures under `tests/unit/runner_memory_2b/fixtures/`.
**Base**: main `264c97b23ec1b3e007e62079d4f6d2632ad71775`. Authority NONE. **Nothing has run.**

## Execution gate

```
AUTHORIZE_MACRO_DMX_RUNNER_MEMORY_2B_001_R2_EXECUTION=YES
```

It authorizes, inside this packet:

1. Creating `.worktrees/runner-memory-2b-r2` on a new local branch `feat/runner-memory-2b-r2` from main `264c97b23`.
2. The team lead's import commit (below).
3. W03-W12, W05B and W11F, each with one local commit.
4. W05B's three list commands (`grok mcp list --json`, `grok inspect --json`, `commandcode mcp get conport`) under a temporary HOME, with no model call.

Still separate: Task 0 (its own packet, PR and audit); bringing Task 0 into the build branch; J02, your 2A how-to steps (probe item, tokens, image rebuild, ConPort migration 008, generate, live Codex run); J03, issuing the four runner tokens; push, PR, ready, merge; signing; the audit route; any home-directory apply (`generate --global --apply`, `runner-hooks install --apply`); any live model session; deleting the keychain probe item.

## Build branch and import

The plan branch stays local as the W0 record. The build branch starts from current main, and its first commit copies these files from `plan/runner-memory-2b` with `git checkout plan/runner-memory-2b -- <paths>`. That reads files, not history.

- `claudedocs/plans/2026-11-05-runner-memory-parity-2b.md`
- `docs/91-rfc/rfc-2026-10-31-runner-memory-parity-2b.md`
- `proof/MACRO-DMX-RUNNER-MEMORY-2B-001/W0/`
- `tests/unit/runner_memory_2b/`
- `task-packets/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/`

Not imported: `task-packets/MACRO-DMX-RUNNER-MEMORY-2B-001/`, the W0 package. Its two child packets name a home-directory path, and this repository is public. Its `SHA256SUMS.txt` on the plan branch is the record. Before committing the import, the team lead checks that each imported file's sha256 matches the plan branch and that no imported file holds a home path, user name or e-mail address.

## Workstreams

| ID | Plan | Work | Lane | Runs after | Route | Caps (min / tokens / tool uses) |
|---|---|---|---|---|---|---|
| W03 | Task 3 | Runner table, exact markers, per-runner gate | L3 | — | Sonnet child | 90 / 1.0M / 200 |
| W04 | Task 4 | Bridge principal truth table, launcher | L3 | W03 | Sonnet child | 90 / 1.0M / 200 |
| W05 | Task 5 | Grok and Command Code renderers | L2 | W04, J02 | Sonnet child | 90 / 1.0M / 200 |
| W05B | Task 5 Step 5 | Precedence proof, list commands only | L2 | W05 | supervisor | 60 / n/a / 120 |
| W06 | Task 6 | Copilot user-file route, proxy file removed | L2 | W05B | Sonnet child | 90 / 1.0M / 200 |
| W07 | Task 7 | `generate --runner` and `--global` | L3 | W06 | Sonnet child | 90 / 1.0M / 200 |
| W08 | Task 8 | Installed-config doctor | L2 | W07 | Sonnet child | 120 / 1.5M / 250 |
| W09 | Task 9 | Hook core and Grok hooks | L3 | W04, J-T0 | Sonnet child | 120 / 1.5M / 250 |
| W10 | Task 10 | Claude Code and Codex onto the core | L3 | W09 | Sonnet child | 120 / 1.5M / 250 |
| W11 | Task 11 Steps 1-5 | `claude_memory_route`, default `direct` | L3 | W08, W10 | Sonnet child | 90 / 1.0M / 200 |
| W12 | Task 12 | Docs, ADR drafts, design revision 2 | L2 | W11 | Sonnet child | 90 / 1.0M / 200 |
| W11F | Task 11 Step 6 | The flip: one revertable commit | L3 | W12 | supervisor | 60 / n/a / 120 |

After W04 there are two tracks with no shared files: memory (W05 → W05B → W06 → W07 → W08), waiting for J02, and hooks (W09 → W10), waiting for J-T0. Only one workstream mutates at a time, so whichever track is unblocked runs first. Files shared inside a track are ordered by dependencies.

Macro caps (PROPOSED, excluding operator gates and the audit): 30 h, 14,000,000 subagent tokens, 13 child dispatches (10 plus up to 3 retries), 4 correction rounds, 0 intermediate audits, `advisor` 0.

## Joins

| Join | Holds until | Blocks |
|---|---|---|
| J-T0-GUARD | Task 0 merged to main, and you say how the build branch takes it | W09 |
| J02-LIVE-CODEX | Your 2A how-to through step 10, with a passing live Codex acceptance | W05 onward |
| J-MEMORY | Memory suites pass, W05B PASS for both runners | — |
| J-HOOKS | Hook suites pass, no Step-1 golden file changed | — |
| J03-TOKENS | `runner:claude`, `runner:grok`, `runner:commandcode`, `runner:copilot` issued | the merge only |
| J04-FREEZE | Push and PR authorized, ready, CI and bot reviews settled, no new `make test` failure against main's baseline | the final audit |

## Package members

| Member | SHA-256 |
|---|---|
| `MACRO_PACKET.json` | `ec85ed9629cc409aa9f0ec5651af00d9998523a528b4fe5c1de609d3cd91a05b` |
| `EXECUTION_BINDING.json` (issuer) | `dbf75d37acf64c685b48e105673c5e96b55834186235e73d13fe0c1c462280fd` |
| `WORKSTREAMS/W03/TASK_PACKET.json` | `3987993ccf9f89e1d037d3c29075605a622abc128c6edd8d6b3d7e375497df35` |
| `WORKSTREAMS/W04/TASK_PACKET.json` | `2c7cb3fc92ed13e3fbe38d03a7db9353dc5cd479dab7292f00010ff0bec2412a` |
| `WORKSTREAMS/W05/TASK_PACKET.json` | `50b1d5e390c270827815ce7856d0c9c3338da4ed9f390847d657bd12f47635c5` |
| `WORKSTREAMS/W05B/TASK_PACKET.json` | `b881b9909560f9908677a5d06ca94677a5d4ffe5b6f56d6b2090929331b2e8ad` |
| `WORKSTREAMS/W06/TASK_PACKET.json` | `f7f1c70d50f75176784a379384dff1bd75155c21bde9026aae44629c4fbdaf79` |
| `WORKSTREAMS/W07/TASK_PACKET.json` | `525028c622e6931940b6842d838994f6fb450e20092ee59e2f3866e2165cbadc` |
| `WORKSTREAMS/W08/TASK_PACKET.json` | `c3c75f04d4c2f80726764be66cae8227b47d215871f27689a55d326acb110ebf` |
| `WORKSTREAMS/W09/TASK_PACKET.json` | `bb80de6ff9c83379505415b31711e18a15012549a4c3af28ba36f86d03fcdf18` |
| `WORKSTREAMS/W10/TASK_PACKET.json` | `50e197c49e69aa5ba6a3efc2d98d669a5ebf703b0014f07da4bedef175243d2b` |
| `WORKSTREAMS/W11/TASK_PACKET.json` | `a0e9d2939b3c72a453c6056c273fa347909eec27ebbd05240b4966f4a28952cd` |
| `WORKSTREAMS/W12/TASK_PACKET.json` | `7921c5064d2627c7ec801df0e97c8132e9cacf45ee2138ae9ce4f3dc9fc20f53` |
| `WORKSTREAMS/W11F/TASK_PACKET.json` | `7c401f8457e76f0d2eeaa6f5b63b16ffb3ad0e16483073f71a6ae2c7bab25607` |

## TP_ROUTE

```
TP_ROUTE   (issuer)
runner=claude-code-desktop
model=claude-opus-5-5
effort=xhigh
skills=task-packet
why=an L3 build macro that sets identity, hook-blocking and home-write boundaries; that judgment stays with the supervisor

TP_ROUTE   (W03, W04, W05, W06, W07, W08, W09, W10, W11, W12)
runner=claude-code-agent
model=claude-sonnet-5-5
effort=UNKNOWN
skills=superpowers:test-driven-development
why=bounded implementation against named tests and signatures in the plan; same route as 2A R2, which ran within its caps

TP_ROUTE   (W05B, W11F)
runner=claude-code-desktop
model=claude-opus-5-5
effort=xhigh
skills=NONE
why=W05B runs other runners' binaries under a temporary HOME; W11F is the highest-blast-radius commit in the wave

TP_ROUTE   (final audit, held until J04)
runner=UNKNOWN
model=UNKNOWN
effort=UNKNOWN
skills=independent-audit
why=one audit covers the whole wave after freeze, different family from the implementers; the operator picks the route
```

## Validation at issuance

| Check | Result |
|---|---|
| `task_packet.v2` schema, 12 workstream packets | PASS ×12 |
| `macro_packet.v2` and `execution_binding.v2` schemas | PASS ×2 |
| Negative controls (missing rollback; an intermediate audit; a macro claiming authority) | each rejected, as intended |
| `ct validate-macro` | PASS, STATIC_VALID, authority NONE |
| `ct bind-record` + `ct validate-binding` (issuer) | PASS |
| `SHA256SUMS.txt` | PASS |
| Scan for home paths, e-mail addresses and the W0 scan terms | PASS, no match |
| Shared files across workstreams | each ordered by dependencies; the two tracks share none |
| Child bindings | NOT_RUN: created per child at dispatch |
| Any code, test or runner behaviour | NOT_RUN |

## Disclosure

While re-pinning the plan, the supervisor amended its own local plan commit once, a minute after making it, to fix a table-row order (`b104e17ee`). Nothing had been pushed.

## Decisions for the operator

1. Authorize the build with the line above, or say what to change first. W03 and W04 can start straight after.
2. Task 0, the guard PR, has no packet yet. W09 waits for it.
3. J02 is yours to run, from the 2A how-to. The memory track (W05 onward) waits for it.
