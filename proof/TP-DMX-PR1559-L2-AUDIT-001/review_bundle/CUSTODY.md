# Off-repo custody

Originals are in the auditing session's scratchpad (not durable). The diff and context are rebuildable with `git diff 72383bea8696c6fda70588bc4b3644669312ca8f..a5022e2fbea70d311654673b7b47f2a4f18639e1` and `git show a5022e2fbea70d311654673b7b47f2a4f18639e1:<path>`.

- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1559/run/raw.ndjson` sha256 `2d88a6fea9a9539d2337c13cb40a72f3cb5c0cf809d5bf5f7e8ff6ebedcbd305`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1559/run/prompt.txt` sha256 `766c6378d8b2ebe51d7889088f9146688444b55a03a48b9c2bf16b113618954c`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1559/run/AUDITOR_REPORT.md` sha256 `fc7b455f38980f9d793e2ea24666c6a27c7d7e356034289683ead23dc420893c`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1559/run/stderr.txt` sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

The raw stream is withheld because its init event lists local paths; `CLAUDE_STREAM_FILTERED.ndjson` keeps the containment fields, the reply and the result event.
