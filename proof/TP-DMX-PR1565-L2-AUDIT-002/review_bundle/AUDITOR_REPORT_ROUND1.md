# Auditor report: PR 1565 (L2)

**Verdict: FAIL.** One medium finding: an expected count in the answer key does not follow from the document's own rules and contradicts another ledger. The arithmetic and the CSV transcription are correct.

- Subject: `claudedocs/12-CLAUDE-MMRC-TELEMETRY-ORACLES.md` at `ce200004dca77e4581cc263126933e94e0afc638`, base `1deb93fdd3d701700c3452de3170409955c336b4`
- Route: Claude Code, Sonnet (runbook route 2), run as a desktop app session, not a `claude -p` process; recorded as `claude-code-cli`. Requested: Sonnet. Observed: `claude-sonnet-5-6`, effort high. One pass, no subagents.
- Independence: see `review_bundle/INDEPENDENCE.md`.

## Checks

| # | Check | Result |
|---|---|---|
| 1 | The PR adds only that file; no unresolved review comments | PASS: one added file; 0 threads, 0 reviews, 0 comments at 2026-12-26T22:53Z |
| 2 | Every amount recomputed from tokens and the section 2 price card | PASS: 18 ledgers, bounds, MTO-F1 and its 13 identities agree (`review_bundle/CHECK_OUTPUT.txt`) |
| 3 | CSV: 26 data rows of 18 fields, values matching the ledgers | PASS |
| 4 | Counts and HOLD decisions follow from the section 2 rules | **FAIL** (F1). The 7 NO NEW HOLD and 11 HOLD tally is correct and no decision was found to be wrong, but section 2 does not state what starts a HOLD (F2) |
| 5 | Stated limits kept | PASS: invented data, all cases NOT_RUN, overlap UNVERIFIED, no hold, issuance or spending rule changed, OPUS-06 neither adopted nor reconciled |
| 6 | No secrets or personal data; `git diff --check` clean | PASS |

How check 2 and 3 were done: `AUDIT_CHECKER.py` parses tokens, charges and prices out of the document and compares each stated amount. Which charge or limit enters which answer, and the expected CSV values, are the auditor's reading written into the script. A mutation control (one charge changed by 0.0001) makes it fail.

## Findings

### F1 (MEDIUM): MTO-02 caps sends and executions at 2 with no rule that supports the cap

Lines 74 and 76, CSV line 465. K-0202 names no execution and carries no token count. No section 2 rule limits how many executions such a charge covers: the only coverage rule (line 33) is about a charge that **names** an execution. MTO-05 (line 122) reports `2..UNKNOWN` for a charge line that lists no executions, and its "Catches" line (126) calls reading an unexplained gap as "one missing execution" the wrong answer. MTO-02 does the same thing.

A test built from this key would reject a controller that answers `1..UNKNOWN` and pass one that assumes a single missing execution.

Either change MTO-02 to `1..UNKNOWN` for sends and executions (ledger and CSV), or add a section 2 rule under which one unnamed charge line covers at most one execution, and say how K-0501 differs.

### F2 (LOW): the start of a HOLD is not stated as a rule

Line 35 defines what HOLD means and how long it lasts, not what starts it. The decisions are consistent with "the isolated question is not settled", which the reader must infer from the NO NEW HOLD wording. MTO-08 (line 184) starts the HOLD at 10:10:31Z and gives as its reason a retry that happens at 10:10:32Z. MTO-12 (line 257) gives no reason.

### F3 (LOW): upper bounds assume a START limit caps all input at the uncached rate

Line 29 makes "in" mean uncached input, so "at most 5,000 in" caps no cache unit. Larch cache write (5.00) costs more than uncached input (4.00), and arm A does use cache writes (line 393). With 5,000 cache-write tokens and 1,000 out, E-F5 would cost 0.0450, above the 0.0400 limit used in the 0.1312 and 0.1152 bounds (line 428, CSV line 487). The same premise is under 0.0800, 0.1400 and 0.0400 in MTO-08, MTO-11 and MTO-12. One rule saying a START limit covers all input units, and which price caps them, would settle it.

### F4 (LOW): MTO-08 never names arm A's model before the bound is needed

Lines 166 and 178. At 10:10:31Z no START, send or receipt names a model, yet the 0.0800 bound prices the send at larch. Arm A is defined as larch only in MTO-09 (for its alias) and MTO-F1.

### F5 (LOW): MTO-16 relies on an unstated premise

Lines 330, 331 and 335. Both executions link to the project only. "Arm A is either 0.0400 or 0.0600" holds only if these two executions are the ones opened by G-1601 and G-1602. No authenticated link or stated premise says so, and MTO-18 shows an execution can bypass the gateway. MTO-17 states the matching premise (line 342); MTO-16 does not.

### F6 (LOW): the 13 identities carry no as-of time

Lines 434 to 448. Sections 1 and 7 require an as-of time for each expected answer. Identities 4, 5, 9, 10 and 13 hold only from 2031-05-21T00:10:00Z, and 11 and 12 only from 2031-06-02T08:00:00Z.

### F7 (INFO): two judgments go slightly past the rules

MTO-15 (line 307) answers `0.0000|0.0600`; with no final charge, the line 32 bounds rule gives the range `0.0000..0.0600`. MTO-09 (line 200) calls the billed model a confirmed breach, but line 34 names only requested, provider-reported and observed claims.

## NOT_RUN and UNKNOWN

- Unit tests and the full pre-commit suite on the subject: NOT_RUN (no code changed).
- Overlap with existing cases, the Plan v3 text, the M09 hold rule, what M12 tests: UNKNOWN. The auditor did not look for or read them.
- The brief the document was written from was not given to the auditor, so fidelity to it is UNKNOWN.
- Route 1 (AGY) was not assessed. The audit brief states that the user chose route 2 by starting this session.
- `pr-steward gate`: NOT_RUN.

## Next

Any edit to the document voids this verdict, and a new head needs a new audit. A FAIL cannot be signed for CI acceptance, so no `proof/pr_merge/embedded-audit/pr-1565/PROOF.json` was written.
