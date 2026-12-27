# Grok run record (auditor)

Label: **AUDITOR_WRITTEN_RAW_RETAINED**. The raw stream, stderr and the tool probe were written to local storage and are copied
here with the redactions listed in `REDACTIONS.md`.

| Evidence | Where | What it shows |
|---|---|---|
| Raw stream | `GROK_OUTPUT_RAW.txt` (JSON Lines) | `init.tools == []`, 0 tool_use blocks; result success, 113 s, 1 turn, reported cost USD 0.0 |
| Verdict | `GROK_VERDICT.json` | the JSON object in the final text (`GROK_RESPONSE.txt`): PASS_WITH_RISKS, 6 non-blocking findings (N-1 HIGH, N-2 MEDIUM, N-3 MEDIUM, N-4 LOW, N-5 LOW, N-6 INFO); checks 2, 4, 5, 6, 7, 8 PASS; checks 1 and 3 UNKNOWN |
| Tool probe | `GROK_PROBE_RAW.txt` | content-free prompt, `init.tools == []`, 0 tool_use |

## Model identity

- Requested: `grok-4.7`. The stream's init event reports `grok-4.7`; the usage receipt names ['grok-4.7']. `apiKeySource` is `oauth`.
- The verdict's self-reported `auditor_model` is `grok-4.7`; a model's self-report is not identity evidence.
- Provider-attested identity beyond the init event: **UNKNOWN**. Recorded as `auditor_model: grok-4.7`.

## Route differences from the earlier Grok audits (PR 1533 J04, PR 1547)

- The CLI auto-updated before this run: `grok 2.0.25 (d45bc0d81417, public 1.0.116) [unified]` (the earlier audits ran `grok 1.0.112 (87734434fd21) [stable]`).
- `GROK_STDERR.txt` carries two warnings. (1) Ten of the disallowed names remove nothing on this route. (2) **The replaced system prompt does
  not apply to grok-4.7 on Cursor-managed inference, which puts its own system instructions first.** So the no-tools system prompt in
  `GROK_SYSTEM_PROMPT.txt` was not what governed this run; the auditor's own instructions were the prompt's output contract.
- Containment still held by the tool list: the probe and the run both report `init.tools == []` and 0 tool_use blocks, `--deny` and
  `--disallowed-tools` named the tool classes, and the sealed dir held only the prompt.

## Containment

`--disallowed-tools` (the denylist committed with the PR 1533 J04 bundle), `--deny` for the named tools, `--no-subagents`,
`--disable-web-search`, `--max-turns 2`, and a sealed dir holding only the prompt. The harness still loads home-level context, so this is
containment by an empty tool list, not by an empty context.
