# Grok run record (governing auditor)

Label: **AUDITOR_WRITTEN_RAW_RETAINED**. The round-3 raw stream, stderr and the probe stream were written to durable storage and
are copied here with the redactions listed in `REDACTIONS.md`.

| Evidence | Where | What it shows |
|---|---|---|
| Raw stream | `GROK_OUTPUT_RAW.txt` (JSON Lines) | `init.tools == []`, 0 tool_use blocks; result success, 201 s, reported cost USD 0.25287 |
| Verdict | `GROK_VERDICT.json` | the JSON object in the final text (`GROK_RESPONSE.txt`), parsed unchanged: PASS, 0 findings, checks 1-7 PASS |
| Probe | `GROK_PROBE_RAW.txt` | content-free prompt, `init.tools == []`, 0 tool_use |

## Model identity

- Requested: `grok-4.7`. The stream's init event reports `grok-4.7`; the usage receipt reports ['grok-4.7-build'].
- The verdict's self-reported `auditor_model` is `grok-4.5`; a model's self-report is not identity evidence.
- Provider-attested identity beyond the receipt: **UNKNOWN**. Recorded as `auditor_model: grok-4.7`, which the schema allows for `grok-cli`.

## Containment

`--disallowed-tools` (the denylist used for the PR 1509, 1514 and routine-path audits), `--deny` for the named tools, a no-tools
system prompt, `--no-subagents`, `--disable-web-search`, `--max-turns 2`, and a sealed dir holding only the prompt. The probe and
all three audit rounds report `init.tools == []` and 0 tool_use blocks. The harness still loads home-level context, so this is
containment by an empty tool list, not by an empty context.

## Rounds

| Round | Head | Verdict | Findings | Cost USD | Duration |
|---|---|---|---|---|---|
| 1 | `881a7545e` | PASS_WITH_RISKS | 3 non-blocking (A-1..A-3) | 0.290842 | 402 s |
| 2 | `34f5abbc8` | PASS_WITH_RISKS | 4 non-blocking (B-1..B-4) | 0.320562 | 372 s |
| 3 (governing) | `14cb5d99f` | PASS | 0 | 0.25287 | 201 s |

Each round audited the whole PR diff at its head; each later head fixed every earlier finding and was re-audited in full.
