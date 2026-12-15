# Grok run record (governing auditor)

Label: **AUDITOR_WRITTEN_RAW_RETAINED**. The raw streams of both runs, stderr and both probes were written to durable storage
and are copied here with the redactions listed in `REDACTIONS.md`.

| Evidence | Where | What it shows |
|---|---|---|
| Raw stream, run 2 | `GROK_OUTPUT_RAW.txt` (JSON Lines) | `init.tools == []`, 0 tool_use blocks; result success, 362 s, reported cost USD 1.805036 |
| Verdict | `GROK_VERDICT.json` | the JSON object in the final text (`GROK_RESPONSE.txt`), parsed unchanged: PASS_WITH_RISKS, 3 non-blocking findings, check 8 FAIL, others PASS |
| Tool probe | `GROK_PROBE_RAW.txt` | content-free prompt, `init.tools == []`, 0 tool_use |
| Size probe | `GROK_SIZE_PROBE_RAW.txt` | content-free filler, three markers echoed, 283312 input tokens |

## Model identity

- Requested: `grok-4.7`. The stream's init event reports `grok-4.7`; the usage receipt reports ['grok-4.7-build'].
- The verdict's self-reported `auditor_model` is `grok-4.5` (run 1 self-reported `grok-4.7`); a model's self-report is not identity evidence.
- Provider-attested identity beyond the receipt: **UNKNOWN**. Recorded as `auditor_model: grok-4.7`.

## Containment

`--disallowed-tools` (the denylist used for the PR 1509, 1514, 1542 and routine-path audits), `--deny` for the named tools, a
no-tools system prompt, `--no-subagents`, `--disable-web-search`, `--max-turns 2`, and a sealed dir holding only the prompt and its
inputs. Both probes and both runs report `init.tools == []` and 0 tool_use blocks. The harness still loads home-level context, so
this is containment by an empty tool list, not by an empty context.

## Runs

| Run | Head | Verdict | Findings | Cost USD | Duration |
|---|---|---|---|---|---|
| 1 | `1b7dbff46` | PASS_WITH_RISKS | 1 non-blocking (docs) | 1.8062 | 232 s |
| 2 (governing) | `4392d2206` | PASS_WITH_RISKS | 3 non-blocking (docs) | 1.805036 | 362 s |

Each run audited the whole PR diff at its head.
