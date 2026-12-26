# Auditor report: PR 1565, second audit (L2)

**Verdict: PASS_WITH_RISKS.** The seven findings of the first audit are resolved. No new finding above INFO.

- Subject: `claudedocs/12-CLAUDE-MMRC-TELEMETRY-ORACLES.md` at `795cb69f557132e66dae5ee56249aa8d6b223c11`, base `1deb93fdd3d701700c3452de3170409955c336b4`
- First audit: **FAIL** at `ce200004dca77e4581cc263126933e94e0afc638` (packet `TP-DMX-PR1565-L2-AUDIT-001`). Its report is copied to `review_bundle/AUDITOR_REPORT_ROUND1.md`; the file names in that copy refer to the first bundle.
- Route: Claude Code, Sonnet (runbook route 2), run as a desktop app session, not a `claude -p` process; recorded as `claude-code-cli`. Requested: Sonnet. Observed: `claude-sonnet-5-6`, effort high. One pass, no subagents.
- Independence: same auditor session as the first audit. See `review_bundle/INDEPENDENCE.md`.

## Checks

| # | Check | Result |
|---|---|---|
| 1 | The PR adds only that file; no unresolved review comments | PASS: one added file; 0 threads, 0 reviews, 0 comments at 2026-12-26T23:33Z |
| 2 | Every amount recomputed from tokens and the price card | PASS: 18 ledgers, bounds, MTO-F1 and its 13 identities (`review_bundle/CHECK_OUTPUT.txt`, 295 of 295) |
| 3 | CSV: 26 data rows of 18 fields, values matching the ledgers | PASS |
| 4 | Counts and HOLD decisions follow from the section 2 rules | PASS: the 11 HOLD times each fall on the first record matching a listed trigger, the 7 NO NEW HOLD ledgers contain no such record, and MTO-F1 starts its HOLD at the timeout |
| 5 | Stated limits kept | PASS: invented data, all cases NOT_RUN, overlap UNVERIFIED, no hold, issuance or spending rule changed, OPUS-06 neither adopted nor reconciled |
| 6 | No secrets or personal data; `git diff --check` clean | PASS |

The checker's expected values changed in two places, each after reading the rules: MTO-02 sends and executions (`1..UNKNOWN`: line 38 puts no limit on a charge that names none, and MTO-18 shows an execution can miss the gateway) and MTO-15 (`0.0000..0.0600`: a posted debit is not a final invoice line, lines 31 and 32). Which record starts each HOLD was identified by hand and written into the script. Two mutation controls make it fail.

## The first audit's findings

| ID | First severity | Now | Evidence |
|---|---|---|---|
| F1 | MEDIUM | Resolved | Lines 38, 87, 89, 91 and CSV line 481: `1..UNKNOWN`, consistent with MTO-05 |
| F2 | LOW | Resolved | Lines 41 to 48 list the triggers; every HOLD line gives a reason; MTO-10's HOLD moved to its result row (lines 224, 231) |
| F3 | LOW | Resolved | Lines 36 and 37; cache is used only by S-1301 and S-F1, and no START with token limits allows it |
| F4 | LOW | Resolved | Line 32: a limit-based bound is priced at larch rates, so MTO-08 needs no model name |
| F5 | LOW | Resolved | Line 338 states that nothing else ran in the project |
| F6 | LOW | Resolved | Line 448 gives the as-of time, and all 13 identities hold at it |
| F7 | INFO | Resolved | Line 321 and CSV line 499 give the range; line 39 makes the invoice model provider-reported |

## New findings (all INFO, no expected answer is affected)

### R2-1: an upper bound is priced at a model that is only reported

Line 32 prices a final usage report at its reported model, while line 39 says a reported model does not prove what ran. MTO-09 also shows a reported name (`team-large`) that has no price. The only bound priced at rowan is E-F3, which has an independent observation (line 422).

### R2-2: the allowance exclusion is not in the bounds rule

Line 32 would price E-F4's final usage into the 14:02:31Z bound. It is left out on the strength of line 440 alone.

### R2-3: K-0501 names no execution

Line 38 says such a charge may cover any number of executions, or none. That K-0501 covers E-0501 and E-0502 (line 137) rests on its description as one line for the whole START (line 133).

## Remaining risks

- The trigger list (lines 41 to 48) and the bounds rules are the author's inventions for this suite. They were not compared with Plan v3 or with M09's real stop rule, which were not read.
- Same auditor session for both audits; same model family as the author; model identity not provider-attested.

## NOT_RUN and UNKNOWN

- Unit tests and the full pre-commit suite on the subject: NOT_RUN (no code changed).
- Overlap with existing cases, the Plan v3 text, the M09 hold rule, what M12 tests, fidelity to the authoring brief: UNKNOWN.
- Route 1 (AGY) was not assessed. The first audit brief states that the user chose route 2.
- `pr-steward gate`: NOT_RUN.

Any edit to the document voids this verdict. Acceptance and merge are not granted by this report.
