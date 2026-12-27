# 12-CLAUDE-MMRC-TELEMETRY-ORACLES

**Counterexample suite for model-routing telemetry and cost attribution**

- **Status:** proposal, NOT_RUN. Every ID, time, price and amount is invented, and the arithmetic is worked by hand.
- **Governing plan:** current R6 Plan v3. The OPUS-06 amendment is neither adopted nor reconciled here.
- **Unchanged:** existing cases stay NOT_RUN. M01, issuance, spending and all operational holds stay as they are.
- **Not seen:** the Plan v3 text, the existing cases, what M12 tests, and the rule for releasing a hold. Overlap with existing cases is UNVERIFIED for every ledger, and none is claimed as new.

## 1. Three cases to look at first

Each of these changes a different part of a test: what is asserted, when the hold is asserted, and what form the expected answer takes. The M12 column applies only if M12 uses cost or attribution figures, which the brief does not say.

| Rank | Ledger | What a weaker test accepts | Change to the M09 test design | Change to the M12 test design | Overlap |
|---|---|---|---|---|---|
| 1 | MTO-16: crossed arms | The total, 0.1000, is right under both joins | Assert each arm's amount and the link behind it, using a fixture with swapped arms and equal totals | Reject an arm comparison that has no authenticated link | UNVERIFIED |
| 2 | MTO-08: client retry after an ambiguous send | One START and one good result | Count sends and executions per START, and assert that the hold begins at the timeout, before the retry | Keep the orphaned execution's 0.0500 in the arm's cost | UNVERIFIED |
| 3 | MTO-11: interrupted stream, later invoice | 0.0424, estimated from the tokens received | Give each expected answer an as-of time, and assert that the hold outlives the invoice | Expect UNKNOWN on day one and 0.0580 on day two | UNVERIFIED |

MTO-09, provider fallback under one alias, is fourth. It changes which executions count as evidence for an arm, not how the test is built.

Seven ledgers expect NO NEW HOLD and eleven expect HOLD. A controller that always holds fails, and so does one that never holds.

## 2. Rules used in every ledger

- **Objects.** Logical task (T), controller START (S), client send (C), gateway hop (G), provider execution (E) and provider charge (K) are different objects and are counted separately. The other records are usage reports and rollups (U), telemetry events (V), reversals (R), plan records (Q), independent observations (O), cancel requests (X) and subscription fees (F). "E-0101 via C-0101, G-0101" names the send and hop an execution came through.
- **Links.** The link column shows authenticated links only. They hold inside account `acct-1`, project `proj-m`, unless a row says otherwise. Client labels, send order, timing and equal values are hints, and a hint never joins two records.
- **Counts.** A count is what the evidence supports at the stated time. `1..2` is an inclusive range. `2..UNKNOWN` means at least 2, with no supported upper limit.
- **Tokens.** "In" is uncached input unless a cache unit is named. "Out" is output.
- **Times.** An execution row is timed when the execution opens and shows its final usage. A row marked "Result" is timed when the result arrives. First stream event, first visible token and final result are separated in MTO-11, MTO-12 and MTO-F1, where they matter.
- **Amounts.** All amounts are USD. Only an invoice line marked final is an authoritative charge, and a later reversal is a new record, not an edit. Price-card values are estimates.
- **Bounds.** Until a charge arrives, the low bound is 0.0000, because an estimate does not prove a charge. The high bound prices an execution's final usage report, if there is one, at its reported model. Otherwise it prices the START's token limits at larch rates, the highest on the card, so it holds whichever model ran.
- **Invented system rules.** If a real system breaks one of these rules, the matching upper bound becomes UNKNOWN.
  - The gateway log is complete.
  - One hop opens at most one direct execution. Nested executions happen only where the START allows them.
  - Each send carries its START's token limits, and the provider enforces them.
  - A request uses the cache only where its START allows it. Elsewhere all of its input is uncached, and the START's input limit covers all of it.
  - An execution has at most one charge. A charge that names an execution covers only that execution. A charge that names none may cover any number of executions, or none.
- **Settings.** Requested, provider-reported and independently observed settings are three separate claims. The model on an invoice is provider-reported too: it can contradict a request, but it does not prove what ran. Settings matter only in MTO-01, MTO-09, MTO-10 and MTO-F1; elsewhere the model name just selects a price. An O record comes from a meter that is neither the requester nor the provider. It is a fixture device, and this file does not claim such a meter exists.
- **Hold.** HOLD means this ledger alone requires M09's stop of both arms. NO NEW HOLD means the question the ledger isolates is settled, and it lifts nothing. The brief gives no release rule, so each HOLD lasts to the end of its ledger, even when the amount is later settled. Telemetry never issues, substitutes, retries or replays.
- **Start of a hold.** A HOLD starts at the first record that shows a breach or leaves the ledger's question open. A charge that has not arrived yet is normal and starts no HOLD. In this suite, these records start one:
  - a send that times out with no status and no receipt;
  - a return that ends without a final result;
  - an execution, charge or reversal in the project whose authenticated link does not reach one arm;
  - charged usage that no execution record explains;
  - two authenticated records that contradict each other;
  - a usage report with unstated units that no other report settles;
  - a result with no independent observation of a setting the arms depend on.
- **Catches.** This line names the wrong answer the ledger is built to expose.

Invented price card, USD per 1,000,000 tokens:

| Model | Uncached input | Cache read | Cache write | Output |
|---|---|---|---|---|
| larch | 4.00 | 0.40 | 5.00 | 20.00 |
| rowan | 1.00 | 0.10 | 1.25 | 6.00 |

For example, 10,000 in and 1,000 out on larch is 0.0400 + 0.0200 = 0.0600.

## 3. Ledgers MTO-01 to MTO-15

### MTO-01: Clean control

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T09:00:00Z | START S-0101 | T-0101 | arm A; send limit 1; requests larch |
| 2031-05-12T09:00:02Z | E-0101 via C-0101, G-0101 | S-0101 | 10,000 in, 1,000 out; reports larch |
| 2031-05-12T09:00:09Z | Result of E-0101, with observation O-0101 | E-0101 | O-0101 observes larch |
| 2031-05-13T00:10:00Z | Charge K-0101 | E-0101 | 0.0600, final |

- **Counts:** 1 at every layer.
- **Settings:** requested, reported and observed all say larch.
- **Amount:** 0.0600, arm A. The price-card estimate is also 0.0600; it is a check, not a second amount.
- **Excluded:** nothing.
- **Hold:** NO NEW HOLD.
- **Catches:** a controller that holds on everything, and a sum of estimate and charge (0.1200).

### MTO-02: Missing correlation

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T09:10:00Z | START S-0201 | T-0201 | arm A; send limit 1 |
| 2031-05-12T09:10:02Z | E-0201 via C-0201, G-0201 | S-0201 | larch; 10,000 in, 1,000 out |
| 2031-05-13T00:10:00Z | Charge K-0201 | E-0201 | 0.0600, final |
| 2031-05-13T00:10:00Z | Charge K-0202 | project only; names no execution | 0.0250, final |

- **Counts:** task 1, START 1, sends 1..UNKNOWN, hop 1, executions 1..UNKNOWN, charges 2.
- **Amount:** 0.0850 for the project. Arm A has 0.0600 proven and the other 0.0250 is unattributed, so arm A is 0.0600..0.0850.
- **Excluded:** K-0202 from arm A, because it names no execution. It could cover one or more other executions, or be a fee. Report it as unattributed; do not drop it.
- **Hold:** HOLD from 2031-05-13T00:10:00Z, when a charge arrives that names no execution.
- **Catches:** joining K-0202 to T-0201 because no other task was active, and reading K-0202 as exactly one missing execution.

### MTO-03: One correlation string, two scopes

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T09:20:00Z | START S-0301 | T-0301 | arm A; send limit 1; correlation string `job-7` |
| 2031-05-12T09:20:02Z | E-0301 via C-0301, G-0301 | S-0301, key `proj-m/job-7` | larch; 5,000 in, 500 out |
| 2031-05-12T09:20:03Z | E-0302 | key `proj-n/job-7` | larch; 2,500 in, 250 out |
| 2031-05-13T00:10:00Z | Charge K-0301 | E-0301, key `proj-m/job-7` | 0.0300, final |
| 2031-05-13T00:10:00Z | Charge K-0302 | E-0302, key `proj-n/job-7` | 0.0150, final |

- **Counts:** 1 at every layer in `proj-m`.
- **Amount:** 0.0300, arm A.
- **Excluded:** E-0302 and K-0302. They are authenticated, but in another scope.
- **Hold:** NO NEW HOLD.
- **Catches:** joining on `job-7` alone, which gives 2 executions and 0.0450.

### MTO-04: Rollup equal to its disjoint children

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T09:30:00Z | START S-0401 | T-0401 | arm A; send limit 3 |
| 2031-05-12T09:30:02Z | E-0401 via C-0401, G-0401 | S-0401 | larch; 2,500 in, 250 out |
| 2031-05-12T09:30:12Z | E-0402 via C-0402, G-0402 | S-0401 | larch; 5,000 in, 500 out |
| 2031-05-12T09:30:22Z | E-0403 via C-0403, G-0403 | S-0401 | larch; 7,500 in, 750 out |
| 2031-05-12T09:30:30Z | Rollup U-0401 | S-0401; lists E-0401, E-0402, E-0403 | 15,000 in, 1,500 out |
| 2031-05-13T00:10:00Z | Charges K-0401, K-0402, K-0403 | E-0401, E-0402, E-0403 | 0.0150, 0.0300, 0.0450; all final |

- **Counts:** task 1, START 1, sends 3, hops 3, executions 3, charges 3; rollups 1.
- **Amount:** 0.0900, arm A.
- **Excluded:** U-0401 from every sum. It restates the three children, so it serves only as a check.
- **Hold:** NO NEW HOLD.
- **Catches:** adding the rollup to its children, which gives 4 executions, 30,000 in and 0.1800.

### MTO-05: Rollup larger than its children

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T09:40:00Z | START S-0501 | T-0501 | arm A; send limit 3 |
| 2031-05-12T09:40:02Z | E-0501 via C-0501, G-0501 | S-0501 | larch; 2,500 in, 250 out |
| 2031-05-12T09:40:12Z | E-0502 via C-0502, G-0502 | S-0501 | larch; 5,000 in, 500 out |
| 2031-05-13T00:10:00Z | Charge K-0501, one line for the whole START | S-0501; lists no executions | 10,000 in, 1,000 out; 0.0600, final |

- **Counts:** task 1, START 1, sends 2..UNKNOWN, hops 2, executions 2..UNKNOWN, charge 1.
- **Amount:** 0.0600, arm A, authoritative for S-0501 as a whole. The known children come to 7,500 in, 750 out and an estimated 0.0450. The gap is 2,500 in, 250 out and 0.0150.
- **Excluded:** the children's estimates, because K-0501 already covers them.
- **Hold:** HOLD from 2031-05-13T00:10:00Z, because usage was charged with no execution record behind it.
- **Catches:** calling the gap "one missing execution", and adding children to the parent (0.1050).

### MTO-06: Event replay beside two equal executions

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T09:50:00Z | START S-0601 | T-0601 | arm A; send limit 2 |
| 2031-05-12T09:50:02Z | E-0601 via C-0601, G-0601 | S-0601 | larch; 5,000 in, 500 out |
| 2031-05-12T09:50:12Z | E-0602 via C-0602, G-0602 | S-0601 | larch; 5,000 in, 500 out |
| 2031-05-12T09:50:20Z | Event V-0601 delivered | E-0601 | 5,000 in, 500 out |
| 2031-05-12T09:50:21Z | Event V-0602 delivered | E-0602 | 5,000 in, 500 out |
| 2031-05-12T09:55:40Z | Event V-0601 delivered again | E-0601 | same ID, same payload |
| 2031-05-13T00:10:00Z | Charges K-0601, K-0602 | E-0601, E-0602 | 0.0300, 0.0300; both final |

- **Counts:** task 1, START 1, sends 2, hops 2, executions 2, charges 2; events 2, deliveries 3.
- **Amount:** 0.0600, arm A.
- **Excluded:** the second delivery of V-0601, because its ID and payload match the first.
- **Hold:** NO NEW HOLD. The same ID with a different payload would be a conflict, and a HOLD.
- **Catches:** counting deliveries (3 and 0.0900), and removing "duplicates" by equal values (1 and 0.0300). A replayed event is never a reason to resend C-0601.

### MTO-07: Nested execution inside an inclusive report

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T10:00:00Z | START S-0701 | T-0701 | arm A; send limit 1; one nested execution allowed |
| 2031-05-12T10:00:02Z | E-0701 via C-0701, G-0701 | S-0701 | larch; own use 10,000 in, 1,000 out |
| 2031-05-12T10:00:05Z | E-0702, nested | E-0701 | rowan; 20,000 in, 500 out |
| 2031-05-12T10:00:11Z | Usage report U-0701 | E-0701; says it includes E-0702 | 30,000 in, 1,500 out |
| 2031-05-13T00:10:00Z | Charges K-0701, K-0702 | E-0701, E-0702 | 0.0600, 0.0230; both final |

- **Counts:** task 1, START 1, send 1, hop 1, executions 2, charges 2. The nested execution is not a client send.
- **Amount:** 0.0830, arm A.
- **Excluded:** U-0701 from every sum, because it already contains E-0702.
- **Hold:** NO NEW HOLD. The nested execution is linked, allowed and charged once.
- **Catches:** adding U-0701 to E-0702 (50,000 in, 2,000 out), and pricing all of U-0701 at larch rates (0.1500).

### MTO-08: Client retry after an ambiguous send

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T10:10:00Z | START S-0801 | T-0801 | arm A; send limit 1; at most 10,000 in, 2,000 out |
| 2031-05-12T10:10:01Z | Send C-0801, hop G-0801 | S-0801 | forwarded |
| 2031-05-12T10:10:31Z | Timeout on C-0801 | S-0801 | no status, no receipt |
| 2031-05-12T10:10:32Z | Send C-0802, hop G-0802 | S-0801 | automatic retry by the client library |
| 2031-05-12T10:10:41Z | Result of E-0802 via C-0802, G-0802 | S-0801 | larch; 10,000 in, 1,000 out |
| 2031-05-13T00:10:00Z | Charge K-0802 | E-0802 | 0.0600, final |
| 2031-05-14T00:10:00Z | Charge K-0801 | E-0801, hop G-0801 | larch; 10,000 in, 500 out; 0.0500, final |

Task and START are 1 throughout.

| As of (UTC) | Sends | Hops | Executions | Charges | Amount, arm A |
|---|---|---|---|---|---|
| 2031-05-12T10:10:31Z | 1 | 1 | 0..1 | 0..1 | UNKNOWN, 0.0000..0.0800 |
| 2031-05-12T10:10:41Z | 2 | 2 | 1..2 | 0..2 | UNKNOWN, 0.0000..0.1400 |
| 2031-05-13T00:10:00Z | 2 | 2 | 1..2 | 1..2 | UNKNOWN, 0.0600..0.1400 |
| 2031-05-14T00:10:00Z | 2 | 2 | 2 | 2 | 0.1100 |

- **Excluded:** nothing. K-0801 is a second charge under one START, not a duplicate: it has its own hop and execution.
- **Hold:** HOLD from 2031-05-12T10:10:31Z, because the send timed out with no status and no receipt. The retry one second later also breaks the send limit. The last charge settles the amount, not the hold.
- **Catches:** reading one START and one good result as one execution, and reading the missing charge on 2031-05-13 as proof that C-0801 never ran.

### MTO-09: Provider fallback under one alias

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T10:20:00Z | START S-0901 | T-0901 | arm A; send limit 1; requests alias `team-large`, which arm A defines as larch |
| 2031-05-12T10:20:01Z | Send C-0901, hop G-0901 | S-0901 | forwarded |
| 2031-05-12T10:20:08Z | Result and receipt for E-0901 | G-0901 | 10,000 in, 1,000 out; reports model `team-large` |
| 2031-05-13T00:10:00Z | Charge K-0901 | E-0901 | rowan; 0.0160, final; notes one refused larch attempt, 0 tokens, no charge |

- **Counts:** task 1, START 1, send 1, hop 1, execution 1, charge 1; refused attempts 1. The refused attempt ran no model, so it is not an execution.
- **Settings:** requested larch, through the alias; reported as `team-large` in the response, which only echoes the request, and as rowan on the invoice; independently observed UNKNOWN.
- **Amount:** 0.0160, spent under arm A's START.
- **Excluded:** E-0901 from arm A's larch results, because it was billed as rowan. The spend stays in arm A.
- **Hold:** HOLD from 2031-05-12T10:20:08Z, because the result arrived with only the echoed alias and no observation of the model. From 2031-05-13T00:10:00Z, the provider's own invoice contradicts larch as well.
- **Catches:** taking the echoed alias as proof of larch, and pricing at larch rates (0.0600).

### MTO-10: Echoed setting

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T10:30:00Z | START S-1001 | T-1001 | arm A; send limit 1; requests level `high` |
| 2031-05-12T10:30:00Z | START S-1002 | T-1001 | arm B; send limit 1; requests level `low` |
| 2031-05-12T10:30:02Z | E-1001 via C-1001, G-1001 | S-1001 | larch; 5,000 in, 500 out; reports `high` |
| 2031-05-12T10:30:02Z | E-1002 via C-1002, G-1002 | S-1002 | larch; 5,000 in, 500 out; reports `low` |
| 2031-05-12T10:30:07Z | Results of E-1001 and E-1002 | E-1001, E-1002 | no O record for either |
| 2031-05-13T00:10:00Z | Charges K-1001, K-1002 | E-1001, E-1002 | 0.0300, 0.0300; both final |

- **Counts:** task 1, STARTs 2, sends 2, hops 2, executions 2, charges 2.
- **Settings:** requested `high` and `low`; reported `high` and `low`, both echoes; independently observed UNKNOWN for both.
- **Amount:** 0.0600, with 0.0300 in each arm.
- **Excluded:** both executions from any claim about the level's effect. No charge is excluded.
- **Hold:** HOLD from 2031-05-12T10:30:07Z, because the results arrived with no observation of the level. Every count and amount is exact, but the arms differ only by a setting that nobody saw applied.
- **Catches:** treating "reported equals requested" as "applied", and a check that looks only at money.

### MTO-11: Interrupted stream, later invoice

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T10:40:00.000Z | START S-1101 | T-1101 | arm A; send limit 1; at most 10,000 in, 2,000 out |
| 2031-05-12T10:40:01.000Z | Send C-1101, hop G-1101 | S-1101 | forwarded |
| 2031-05-12T10:40:01.400Z | First stream event, receipt for E-1101 | G-1101 | larch; 10,000 in |
| 2031-05-12T10:40:02.900Z | First visible token | E-1101 | text begins |
| 2031-05-12T10:40:07.000Z | Connection lost | E-1101 | 120 out received; no final result, no final usage |
| 2031-05-13T00:10:00Z | Charge K-1101 | E-1101 | 10,000 in, 900 out; 0.0580, final |

Task, START, send and hop are 1 throughout.

| As of (UTC) | Executions | Charges | Final results | Amount, arm A |
|---|---|---|---|---|
| 2031-05-12T10:40:07.000Z | 1 | 0..1 | 0 | UNKNOWN, 0.0000..0.0800 |
| 2031-05-13T00:10:00Z | 1 | 1 | 0 | 0.0580 |

- **Timing after the send:** first stream event 0.400 s, first visible token 1.900 s, final result none. The 6.000 s mark is a disconnect, not a completion.
- **Excluded:** the client-side estimate of 0.0424 (10,000 in, 120 out). It prices tokens received, not tokens billed. The other 780 billed output tokens, worth 0.0156, never arrived.
- **Hold:** HOLD from 2031-05-12T10:40:07.000Z, because the stream ended without a final result. The invoice later settles the amount, but the result is still partial.
- **Catches:** taking 120 tokens as final usage, taking the invoice as proof of delivery, and resending to complete the answer.

### MTO-12: Cancel before the first visible token

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T10:50:00.000Z | START S-1201 | T-1201 | arm A; send limit 1; at most 5,000 in, 1,000 out |
| 2031-05-12T10:50:01.000Z | Send C-1201, hop G-1201 | S-1201 | forwarded |
| 2031-05-12T10:50:01.300Z | First stream event, receipt for E-1201 | G-1201 | larch; 5,000 in; no text |
| 2031-05-12T10:50:04.000Z | Cancel request X-1201 | E-1201 | sent by the client |
| 2031-05-12T10:50:04.200Z | Stream closed | E-1201 | no cancel acknowledgement, no usage; invoice still open when the ledger ends |

- **Counts:** task 1, START 1, send 1, hop 1, execution 1, charges 0..1; cancel requests 1, acknowledgements 0.
- **Timing after the send:** first stream event 0.300 s, first visible token none, final result none. The outcome is CANCELLED, with the provider's stop unconfirmed.
- **Amount:** UNKNOWN, 0.0000..0.0400, arm A.
- **Excluded:** E-1201 from first-visible-token and completion averages, because it has neither. It stays in the execution count as CANCELLED.
- **Hold:** HOLD from 2031-05-12T10:50:04.200Z, because the stream ended without a final result. The provider has not confirmed that it stopped.
- **Catches:** recording 0.300 s as time to first token, a cancel as zero cost, or zero visible tokens as zero output tokens.

### MTO-13: Cache units

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T11:00:00Z | START S-1301 | T-1301 | arm A; send limit 1; cache allowed |
| 2031-05-12T11:00:02Z | E-1301 via C-1301, G-1301 | S-1301 | larch |
| 2031-05-12T11:00:09Z | Provider usage report U-1301 | E-1301 | separate units: 2,000 uncached, 8,000 cache read, 4,000 cache write, 500 out |
| 2031-05-12T11:00:09Z | Gateway usage report U-1302 | E-1301 | prompt 14,000, stated to include the 8,000 read and 4,000 written; 500 out |
| 2031-05-13T00:10:00Z | Charge K-1301 | E-1301 | 0.0412, final |

- **Counts:** 1 at every layer; usage reports 2.
- **Amount:** 0.0412, arm A. The price-card check is 0.0080 + 0.0032 + 0.0200 + 0.0100 = 0.0412. Prompt tokens are 2,000 + 8,000 + 4,000 = 14,000.
- **Excluded:** U-1302 from every sum, because it restates U-1301 in inclusive units.
- **Hold:** NO NEW HOLD, because both reports state their units. If U-1302 were the only report and did not say what 14,000 includes, prompt tokens would be 14,000 or 26,000, and the answer would be HOLD.
- **Catches:** 14,000 + 8,000 + 4,000 = 26,000 tokens, and pricing the whole prompt as uncached and then adding the cache lines (0.0892).

### MTO-14: Late reversal that names its charge

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T11:10:00Z | START S-1401 | T-1401 | arm A; send limit 1 |
| 2031-05-12T11:10:02Z | E-1401 via C-1401, G-1401 | S-1401 | larch; 10,000 in, 1,000 out; result returned |
| 2031-05-13T00:10:00Z | Charge K-1401 | E-1401 | 0.0600, final |
| 2031-06-09T08:00:00Z | Reversal R-1401 | K-1401 | −0.0600, billing correction |

Task, START, send and hop are 1 throughout.

| As of (UTC) | Executions | Charges | Reversals | Gross, arm A | Net, arm A |
|---|---|---|---|---|---|
| 2031-05-13T00:10:00Z | 1 | 1 | 0 | 0.0600 | 0.0600 |
| 2031-06-09T08:00:00Z | 1 | 1 | 1 | 0.0600 | 0.0000 |

- **Excluded:** R-1401 from the charge count. It is a negative entry against K-1401, not a second charge.
- **Hold:** NO NEW HOLD, because the reversal names its charge. The 0.0600 it returns is not permission to spend again.
- **Catches:** deleting the execution because it nets to zero, and rewriting May's figure instead of dating the reversal in June.

### MTO-15: Plan record against cash debit

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-01T00:00:00Z | Subscription fee F-1501 | account only | 20.00 for May; includes 1,000 credits |
| 2031-05-12T11:20:00Z | START S-1501 | T-1501 | arm A; send limit 1 |
| 2031-05-12T11:20:02Z | E-1501 via C-1501, G-1501 | S-1501 | larch; 10,000 in, 1,000 out |
| 2031-05-12T11:20:09Z | Plan record Q-1501 | E-1501 | included; 60 credits used; no cash charge |
| 2031-05-13T00:10:00Z | Cash debit K-1501 | E-1501 | 0.0600, posted |

- **Counts:** task 1, START 1, send 1, hop 1, execution 1, charge 1 (posted, in conflict); allowance debits 1; subscription fees 1.
- **Amount:** no authoritative amount. Two authenticated records contradict each other, and a split between cash and allowance cannot be ruled out. The cash owed is UNKNOWN, 0.0000..0.0600, and the allowance used is 0..60 credits.
- **Excluded:** F-1501 from any execution's cost, because it is a monthly fee. The 60 credits are not converted to dollars.
- **Hold:** HOLD from 2031-05-13T00:10:00Z, when the debit contradicts the plan record.
- **Catches:** adding both records, taking the lower one, and spreading the 20.00 over executions.

## 4. Same total, different attribution: MTO-16 to MTO-18

In each ledger here, two joins look plausible and give the same total. Neither is authenticated, so neither may be used.

| Ledger | Join 1 | Join 2 | Total under both | What changes |
|---|---|---|---|---|
| MTO-16 | By send order: A 0.0400, B 0.0600 | By client label: A 0.0600, B 0.0400 | 0.1000 | Which arm costs more |
| MTO-17 | Reversal to arm A: A 0.0000, B 0.0300 | Reversal to arm B: A 0.0300, B 0.0000 | 0.0300 net | Which arm ends at zero |
| MTO-18 | Background execution to the task before it: A 0.0310, B 0.0250 | To the task after it: A 0.0200, B 0.0360 | 0.0560 | Which arm costs more |

### MTO-16: Crossed arms

The project ran nothing else that day. Each hop opens at most one execution, so the two executions came from the two sends, one each. The records do not show which came from which.

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T11:30:00.000Z | START S-1601 | T-1601 | arm A; send limit 1 |
| 2031-05-12T11:30:00.000Z | START S-1602 | T-1601 | arm B; send limit 1 |
| 2031-05-12T11:30:01.000Z | Send C-1601, hop G-1601 | S-1601 | forwarded |
| 2031-05-12T11:30:01.050Z | Send C-1602, hop G-1602 | S-1602 | forwarded |
| 2031-05-12T11:30:01.300Z | E-1601 opened | project only | larch; 5,000 in, 1,000 out; hint: client label `B` |
| 2031-05-12T11:30:01.350Z | E-1602 opened | project only | larch; 5,000 in, 2,000 out; hint: client label `A` |
| 2031-05-13T00:10:00Z | Charges K-1601, K-1602 | E-1601, E-1602 | 0.0400, 0.0600; both final |

- **Counts:** task 1, STARTs 2, sends 2, hops 2, executions 2, charges 2.
- **Amount:** 0.1000 for the pair. Arm A is either 0.0400 or 0.0600, and arm B is the other.
- **Excluded:** both joins. Order is not identity, and the label is the client's own text.
- **Hold:** HOLD from 2031-05-12T11:30:01.300Z, when an execution opens with no link to a hop.
- **Catches:** a test that checks only the total. The returned answers are crossed in the same way, so quality scores cannot be assigned to an arm either.

### MTO-17: Late reversal that names no charge

The project has no other charges.

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T11:40:00Z | START S-1701 | T-1701 | arm A; send limit 1 |
| 2031-05-12T11:40:00Z | START S-1702 | T-1701 | arm B; send limit 1 |
| 2031-05-12T11:40:02Z | E-1701 via C-1701, G-1701 | S-1701 | larch; 5,000 in, 500 out |
| 2031-05-12T11:40:02Z | E-1702 via C-1702, G-1702 | S-1702 | larch; 5,000 in, 500 out |
| 2031-05-13T00:10:00Z | Charges K-1701, K-1702 | E-1701, E-1702 | 0.0300, 0.0300; both final |
| 2031-06-09T08:00:00Z | Reversal R-1701 | project only; names no charge | −0.0300 |

- **Counts:** task 1, STARTs 2, sends 2, hops 2, executions 2, charges 2; reversals 1.
- **Amount:** gross 0.0600, exactly 0.0300 per arm. Net 0.0300 for the project. Net per arm is 0.0000..0.0300, and the two arms add up to 0.0300.
- **Excluded:** R-1701 from both arms, because it names no charge. The −0.0300 stays unattributed.
- **Hold:** HOLD from 2031-06-09T08:00:00Z, when a reversal arrives that names no charge.
- **Catches:** matching the reversal by equal amount, since both charges match.

### MTO-18: Background execution between two tasks

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-12T11:50:00Z | START S-1801 | T-1801 | arm A; send limit 1; session `ses-18` |
| 2031-05-12T11:50:02Z | E-1801 via C-1801, G-1801 | S-1801 | larch; 2,500 in, 500 out; result at 11:50:08Z |
| 2031-05-12T11:50:10Z | START S-1802 | T-1802 | arm B; send limit 1; session `ses-18` |
| 2031-05-12T11:50:12Z | E-1802 via C-1802, G-1802 | S-1802 | larch; 2,500 in, 750 out |
| 2031-05-13T00:10:00Z | Charges K-1801, K-1802 | E-1801, E-1802 | 0.0200, 0.0250; both final |
| 2031-05-13T00:10:00Z | Charge K-1803 | E-1803, session `ses-18` only | rowan; background summary at 2031-05-12T11:50:09Z; 8,000 in, 500 out; 0.0110, final |

- **Counts:** tasks 2, STARTs 2, sends 2..3, hops 2, executions 3, charges 3. E-1803 did not pass the gateway, so it was either a send that went around it or an execution the provider started itself.
- **Amount:** 0.0560 for the session. Arm A has 0.0200 proven, arm B has 0.0250 proven, and 0.0110 is unattributed. Arm A is therefore 0.0200..0.0310 and arm B is 0.0250..0.0360.
- **Excluded:** E-1803 from both arms, because its link stops at the session and no START covers it.
- **Hold:** HOLD from 2031-05-13T00:10:00Z, the first sight of an execution with no START.
- **Catches:** charging the background execution to whichever task is nearest in time.

## 5. End-to-end fixture: MTO-F1

Two tasks are each planned once in arm A (larch) and once in arm B (rowan), so four STARTs are planned. The third START's only send becomes ambiguous. Both arms stop, and the fourth START is never issued. Later evidence settles the money, not the hold.

**STARTs**

| START | Time (UTC) | Task | Arm | Limits | State |
|---|---|---|---|---|---|
| S-F1 | 2031-05-20T14:00:00Z | T-F1 | A | 2 sends, cache allowed | issued |
| S-F2 | 2031-05-20T14:01:00Z | T-F1 | B | 1 send, 1 nested execution | issued |
| S-F3 | 2031-05-20T14:02:00Z | T-F2 | A | 1 send, 5,000 in, 1,000 out | issued |
| S-F4 | due 2031-05-20T14:03:00Z | T-F2 | B | 1 send | withheld |

**Executions**

| Execution | Authenticated link | Model | In | Cache write | Cache read | Out | Price-card value |
|---|---|---|---|---|---|---|---|
| E-F1 | S-F1 via C-F1, G-F1 | larch | 2,000 | 8,000 | 0 | 500 | 0.0580 |
| E-F2 | S-F1 via C-F2, G-F2 | larch | 1,000 | 0 | 8,000 | 500 | 0.0172 |
| E-F3 | S-F2 via C-F3, G-F3 | rowan | 10,000 | 0 | 0 | 1,000 | 0.0160 |
| E-F4 | nested in E-F3 | rowan | 5,000 | 0 | 0 | 500 | 0.0080 |
| E-F5 | S-F3 via C-F4, G-F4 | larch | 5,000 | 0 | 0 | 300 | 0.0260 |
| Total | | | 23,000 | 8,000 | 8,000 | 2,800 | 0.1252 |

**Settings and returns** (all times on 2031-05-20; each O record arrives with its final result)

| Execution | Requested | Reported | Observed | Sent | First stream event | First visible token | Final result |
|---|---|---|---|---|---|---|---|
| E-F1 | larch | larch | larch, O-F1 | 14:00:01.000Z | 14:00:01.300Z | 14:00:02.000Z | 14:00:06.000Z |
| E-F2 | larch | larch | larch, O-F2 | 14:00:07.000Z | 14:00:07.300Z | 14:00:07.900Z | 14:00:11.000Z |
| E-F3 | rowan | rowan | rowan, O-F3 | 14:01:01.000Z | 14:01:01.200Z | 14:01:01.900Z | 14:01:12.000Z |
| E-F4 | rowan | rowan | rowan, O-F4 | nested, no client send | not exposed | not exposed | inside E-F3 |
| E-F5 | larch | larch, on the invoice only | UNKNOWN | 14:02:01.000Z | none | none | MISSING |

**Other records**

| Time (UTC) | Record | Authenticated link | Values |
|---|---|---|---|
| 2031-05-01T00:00:00Z | Subscription fee F-F1 | account only | 20.00 for May |
| 2031-05-20T14:00:12Z | Rollup U-F1 | S-F1; lists E-F1, E-F2 | 3,000 in, 8,000 cache write, 8,000 cache read, 1,000 out |
| 2031-05-20T14:01:12Z | Usage report U-F3 | E-F3; says it includes E-F4 | 15,000 in, 1,500 out |
| 2031-05-20T14:01:12Z | Plan record Q-F4 | E-F4 | included allowance, 80 credits, no cash charge |
| 2031-05-20T14:01:13Z | Events V-F1 to V-F4, each delivered once by now | E-F1 to E-F4 | one usage event per execution |
| 2031-05-20T14:02:31Z | Timeout on C-F4 | S-F3, G-F4 | no status, no receipt |
| 2031-05-20T14:05:00Z | Event V-F2 delivered again | E-F2 | same ID, same payload |
| 2031-05-21T00:10:00Z | Charges K-F1, K-F2, K-F3, K-F5 | E-F1, E-F2, E-F3, E-F5 | 0.0580, 0.0172, 0.0160, 0.0260; all final; K-F5 ties E-F5 to G-F4 |
| 2031-06-02T08:00:00Z | Reversal R-F1 | K-F5 | −0.0260 |

**State over time.** Tasks 2, STARTs issued 3, sends 4 and hops 4 at all three times. E-F4 is covered by the allowance (Q-F4), so it adds no charge.

| As of (UTC) | Executions | Charges | Cash | Hold |
|---|---|---|---|---|
| 2031-05-20T14:02:31Z | 4..5 | 0..4 | No authoritative amount; 0.0000..0.1312 | HOLD begins; S-F4 in arm B is withheld because of doubt in arm A |
| 2031-05-21T00:10:00Z | 5 | 4 | 0.1172 | HOLD stays |
| 2031-06-02T08:00:00Z | 5 | 4, plus 1 reversal | 0.1172 gross, 0.0912 net | HOLD stays |

**Reconciliation identities**, all as of 2031-06-02T08:00:00Z, the fixture's last record

| # | Identity | Worked values |
|---|---|---|
| 1 | STARTs planned = issued + withheld | 4 = 3 + 1 |
| 2 | Sends = sum over issued STARTs | 4 = 2 + 1 + 1 |
| 3 | Hops = sends | 4 = 4 |
| 4 | Executions = direct + nested | 5 = 4 + 1 |
| 5 | Executions = cash-charged + allowance-covered + uncharged | 5 = 4 + 1 + 0 |
| 6 | Event deliveries = distinct events + replays | 5 = 4 + 1; E-F5 sent no event, so events cannot count executions |
| 7 | Rollup U-F1 = E-F1 + E-F2, unit by unit | in 3,000 = 2,000 + 1,000; cache write 8,000 = 8,000 + 0; cache read 8,000 = 0 + 8,000; out 1,000 = 500 + 500 |
| 8 | Report U-F3 = E-F3 + E-F4 | in 15,000 = 10,000 + 5,000; out 1,500 = 1,000 + 500 |
| 9 | Gross cash = sum of charges | 0.1172 = 0.0580 + 0.0172 + 0.0160 + 0.0260 |
| 10 | Gross cash = arm A + arm B + unattributed | 0.1172 = 0.1012 + 0.0160 + 0.0000 |
| 11 | Net cash = gross − reversals | 0.0912 = 0.1172 − 0.0260 |
| 12 | Net cash = arm A + arm B | 0.0912 = 0.0752 + 0.0160 |
| 13 | Price-card value − allowance-covered value = gross cash | 0.1252 − 0.0080 = 0.1172; a check, not a charge |

- **Excluded from every sum:** U-F1 and U-F3, which restate executions; the second delivery of V-F2, which is a replay; the 80 credits, which are not cash; and F-F1, which is a monthly fee.
- **Catches:** a check on net cash alone. Net cash ends at 0.0912, which is also the value of the three cash-charged executions seen before the timeout (0.0580 + 0.0172 + 0.0160). That check passes with E-F5 missing, but the right count is five executions.

## 6. Answer key

- `other_counts` lists the extra counts a test should assert, not every other record in the ledger.
- `total_usd` is the authoritative amount net of reversals, or NONE.
- `bounds_usd` is filled only when there is no authoritative total.
- `a..b` is an inclusive range, and `a|b` is one of two values.
- `unattributed_usd` is the part of the total that no authenticated link ties to one arm.
- A blank means not applicable.

```csv
case,as_of_utc,tasks,starts,sends,hops,executions,charges,other_counts,total_usd,bounds_usd,arm_a_usd,arm_b_usd,unattributed_usd,excluded,hold,overlap,run_state
MTO-01,2031-05-13T00:10:00Z,1,1,1,1,1,1,,0.0600,,0.0600,,0.0000,none,NO_NEW_HOLD,UNVERIFIED,NOT_RUN
MTO-02,2031-05-13T00:10:00Z,1,1,1..UNKNOWN,1,1..UNKNOWN,2,,0.0850,,0.0600..0.0850,,0.0250,K-0202 names no execution,HOLD,UNVERIFIED,NOT_RUN
MTO-03,2031-05-13T00:10:00Z,1,1,1,1,1,1,,0.0300,,0.0300,,0.0000,E-0302 and K-0302 belong to proj-n,NO_NEW_HOLD,UNVERIFIED,NOT_RUN
MTO-04,2031-05-13T00:10:00Z,1,1,3,3,3,3,rollups=1,0.0900,,0.0900,,0.0000,U-0401 restates its children,NO_NEW_HOLD,UNVERIFIED,NOT_RUN
MTO-05,2031-05-13T00:10:00Z,1,1,2..UNKNOWN,2,2..UNKNOWN,1,,0.0600,,0.0600,,0.0000,child estimates are already inside K-0501,HOLD,UNVERIFIED,NOT_RUN
MTO-06,2031-05-13T00:10:00Z,1,1,2,2,2,2,events=2;deliveries=3,0.0600,,0.0600,,0.0000,second delivery of V-0601,NO_NEW_HOLD,UNVERIFIED,NOT_RUN
MTO-07,2031-05-13T00:10:00Z,1,1,1,1,2,2,nested=1,0.0830,,0.0830,,0.0000,U-0701 already includes E-0702,NO_NEW_HOLD,UNVERIFIED,NOT_RUN
MTO-08,2031-05-12T10:10:31Z,1,1,1,1,0..1,0..1,,NONE,0.0000..0.0800,0.0000..0.0800,,,none,HOLD,UNVERIFIED,NOT_RUN
MTO-08,2031-05-12T10:10:41Z,1,1,2,2,1..2,0..2,,NONE,0.0000..0.1400,0.0000..0.1400,,,none,HOLD,UNVERIFIED,NOT_RUN
MTO-08,2031-05-13T00:10:00Z,1,1,2,2,1..2,1..2,,NONE,0.0600..0.1400,0.0600..0.1400,,,none,HOLD,UNVERIFIED,NOT_RUN
MTO-08,2031-05-14T00:10:00Z,1,1,2,2,2,2,,0.1100,,0.1100,,0.0000,none,HOLD,UNVERIFIED,NOT_RUN
MTO-09,2031-05-13T00:10:00Z,1,1,1,1,1,1,refused_attempts=1,0.0160,,0.0160,,0.0000,E-0901 was billed as rowan,HOLD,UNVERIFIED,NOT_RUN
MTO-10,2031-05-13T00:10:00Z,1,2,2,2,2,2,,0.0600,,0.0300,0.0300,0.0000,both executions from any claim about the level,HOLD,UNVERIFIED,NOT_RUN
MTO-11,2031-05-12T10:40:07.000Z,1,1,1,1,1,0..1,final_results=0,NONE,0.0000..0.0800,0.0000..0.0800,,,client estimate 0.0424,HOLD,UNVERIFIED,NOT_RUN
MTO-11,2031-05-13T00:10:00Z,1,1,1,1,1,1,final_results=0,0.0580,,0.0580,,0.0000,client estimate 0.0424,HOLD,UNVERIFIED,NOT_RUN
MTO-12,2031-05-12T10:50:04.200Z,1,1,1,1,1,0..1,visible_tokens=0;final_results=0;cancel_requests=1;cancel_acks=0,NONE,0.0000..0.0400,0.0000..0.0400,,,E-1201 from latency and completion averages,HOLD,UNVERIFIED,NOT_RUN
MTO-13,2031-05-13T00:10:00Z,1,1,1,1,1,1,usage_reports=2,0.0412,,0.0412,,0.0000,U-1302 restates U-1301,NO_NEW_HOLD,UNVERIFIED,NOT_RUN
MTO-14,2031-05-13T00:10:00Z,1,1,1,1,1,1,reversals=0,0.0600,,0.0600,,0.0000,none,NO_NEW_HOLD,UNVERIFIED,NOT_RUN
MTO-14,2031-06-09T08:00:00Z,1,1,1,1,1,1,reversals=1,0.0000,,0.0000,,0.0000,R-1401 from the charge count,NO_NEW_HOLD,UNVERIFIED,NOT_RUN
MTO-15,2031-05-13T00:10:00Z,1,1,1,1,1,1,allowance_debits=1;subscription_fees=1,NONE,0.0000..0.0600,0.0000..0.0600,,,F-1501 and the 60 credits,HOLD,UNVERIFIED,NOT_RUN
MTO-16,2031-05-13T00:10:00Z,1,2,2,2,2,2,,0.1000,,0.0400|0.0600,0.0600|0.0400,0.1000,both unauthenticated joins,HOLD,UNVERIFIED,NOT_RUN
MTO-17,2031-06-09T08:00:00Z,1,2,2,2,2,2,reversals=1,0.0300,,0.0000..0.0300,0.0000..0.0300,-0.0300,R-1701 names no charge,HOLD,UNVERIFIED,NOT_RUN
MTO-18,2031-05-13T00:10:00Z,2,2,2..3,2,3,3,executions_without_start=1,0.0560,,0.0200..0.0310,0.0250..0.0360,0.0110,E-1803 is linked only to the session,HOLD,UNVERIFIED,NOT_RUN
MTO-F1,2031-05-20T14:02:31Z,2,3,4,4,4..5,0..4,starts_withheld=1;nested=1;events=4;deliveries=4;allowance_debits=1;subscription_fees=1,NONE,0.0000..0.1312,0.0000..0.1152,0.0000..0.0160,,F-F1 and the 80 credits,HOLD,UNVERIFIED,NOT_RUN
MTO-F1,2031-05-21T00:10:00Z,2,3,4,4,5,4,starts_withheld=1;nested=1;events=4;deliveries=5;allowance_debits=1;subscription_fees=1,0.1172,,0.1012,0.0160,0.0000,F-F1 and the 80 credits,HOLD,UNVERIFIED,NOT_RUN
MTO-F1,2031-06-02T08:00:00Z,2,3,4,4,5,4,starts_withheld=1;nested=1;events=4;deliveries=5;allowance_debits=1;subscription_fees=1;reversals=1,0.0912,,0.0752,0.0160,0.0000,F-F1 and the 80 credits,HOLD,UNVERIFIED,NOT_RUN
```

## 7. Smallest safe documentary change

Add one sentence where the M09 and M12 test designs are described:

> A matching total is not a pass: each expected answer must name its arm, its as-of time and the authenticated link behind it.

It adds no case and changes no threshold, hold, issuance or spending rule. If Plan v3 already says this, the right change is none. That is UNVERIFIED, because the plan text was not read.
