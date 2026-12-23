# AGY run record (governing auditor)

Label: **AUDITOR_WRITTEN_RAW_RETAINED**. The raw stream, stderr and the wrapper's exit line were written to durable storage
and are copied here (`AGY_OUTPUT_RAW.txt` with the home prefix redacted, `AGY_STDERR.txt`, `AUDIT_INVOCATION.txt`).

| Evidence | Where | What it shows |
|---|---|---|
| Raw stream | `AGY_OUTPUT_RAW.txt` (JSON Lines) | init lists 0 tools; step types ['agent_response', 'user_input'] only, 268 step updates, no subtrajectories; final `result` status SUCCESS, 71 s, usage {"input_tokens": 22030, "output_tokens": 9686, "thinking_tokens": 8270, "cache_read_tokens": 0, "total_tokens": 31716} |
| Verdict | `AGY_VERDICT.json` | the JSON object in the `result.response` string, parsed unchanged |
| Exit | `AUDIT_INVOCATION.txt` | wrapper line `agy exit=0 2026-12-10T06:47:01Z` (observed, not inferred) |
| CLI log | `AGY_CLI_LOG_EXCERPT.txt` (5 model-identity lines; the full log stays in custody `cli-20261209_234548.log` because it names the signed-in account) | CLI 1.5.27, print mode, `promptLength=9885`, `model="gemini-4-neon-high"` (line 58), label "Gemini 4 Neon (High)" (line 88). The prompt file is 9886 bytes and ends with one newline, which the shell substitution drops, so the whole prompt was sent |
| Conversation store | custody `bcfe9f0e-39b3-4aad-be14-8afa072bbd97.db` (not committed: binary) | sha256 in `CUSTODY.md` |

## Model identity

- Requested: `gemini-4-neon-high` (operator route: "use gemini 4 neon").
- Log: `Model ID gemini-4-neon-high not in local config, defaulting` (line 1), then `Resolving model gemini-4-neon-high` (line 87).
- Provider-attested identity: **UNKNOWN**. Recorded as the schema family value `auditor_model: gemini`, as for PR #1524, #1521 and #1518.

## Containment

Observed, not enforced: `--sandbox --disable-slash-commands`; the sealed dir held only the prompt; the stream's init lists 0 tools and
has no tool steps and no system-message steps.
