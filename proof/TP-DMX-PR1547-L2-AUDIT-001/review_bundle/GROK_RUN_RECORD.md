# Grok run record (auditor)

Label: **AUDITOR_WRITTEN_RAW_RETAINED**. The raw stream, stderr and the tool probe were written to local storage and are copied
here with the redactions listed in `REDACTIONS.md`.

| Evidence | Where | What it shows |
|---|---|---|
| Raw stream | `GROK_OUTPUT_RAW.txt` (JSON Lines) | `init.tools == []`, 0 tool_use blocks; result success, 526 s, reported cost USD 0.323642 |
| Verdict | `GROK_VERDICT.json` | the JSON object in the final text (`GROK_RESPONSE.txt`), parsed unchanged: PASS_WITH_RISKS, 1 non-blocking finding (L-1, LOW), checks 1-7 PASS |
| Tool probe | `GROK_PROBE_RAW.txt` | content-free prompt, `init.tools == []`, 0 tool_use |

## Model identity

- Requested: `grok-4.7`. The stream's init event reports `grok-4.7`; the usage receipt reports ['grok-4.7-build'].
- The verdict's self-reported `auditor_model` is `grok-4.7`; a model's self-report is not identity evidence.
- Provider-attested identity beyond the init event: **UNKNOWN**. Recorded as `auditor_model: grok-4.7`.

## Containment

`--disallowed-tools` (the denylist committed with the PR 1533 J04 bundle), `--deny` for the named tools, a no-tools system prompt,
`--no-subagents`, `--disable-web-search`, `--max-turns 2`, and a sealed dir holding only the prompt and its inputs. The probe and
the run both report `init.tools == []` and 0 tool_use blocks. The harness still loads home-level context, so this is containment
by an empty tool list, not by an empty context.

## Note on local custody

The local evidence directory was found wiped (cause UNKNOWN) before this audit; the denylist and system prompt were restored from
`proof/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/review_bundle/` and the containment probe was re-run on grok 1.0.112.
