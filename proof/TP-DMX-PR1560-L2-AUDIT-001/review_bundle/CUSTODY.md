# Off-repo custody

Originals are in the auditing session's scratchpad (not durable). The diff and context are rebuildable with `git diff 265084319b384a8faf9acedec754cbf38998e39d..c43a8024db01395ddb11795beb7f0498b92c9dec` and `git show c43a8024db01395ddb11795beb7f0498b92c9dec:<path>`.

- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1560r2/run/raw.ndjson` sha256 `a6e7e5f63bbfb10b68d7d341f99b19345636268a9a8cb36aae6540a10b39ba91`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1560r2/run/prompt.txt` sha256 `144cd95561b653eda666d49a0aa0cb91522efeb63f319661abd2c716c746b41f`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1560r2/run/AUDITOR_REPORT.md` sha256 `e2fa0935f03938ada1a017b7dcde34eddd7ed0b0da83abe895b2c5a451cfc7d0`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1560r2/run/stderr.txt` sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

The raw stream is withheld because its init event lists local paths; `CLAUDE_STREAM_FILTERED.ndjson` keeps the containment fields, the reply and the result event.

## Assembler privacy scan

`PROOF_ASSEMBLER.py` wrote the whole bundle and then exited 1: its email pattern matched the diff text
`+@pytest.mark.parametrize` (12 hits in AUDIT_PROMPT.txt, PR.diff, TRUSTED_BUILDER_PROMPT.txt and
VALIDATION_secret-scan.txt). A rescan by the supervisor that excludes only that exact token found no
email address and no home path. The assembler was not changed or rerun.
