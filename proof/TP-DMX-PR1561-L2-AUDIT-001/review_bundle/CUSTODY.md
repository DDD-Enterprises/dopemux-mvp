# Off-repo custody

Originals are in the auditing session's scratchpad (not durable); copies of the raw stream and prompt are in ~/.dopemux/audit-custody/pr-1561/round2/; round 1 is archived in ../round1/. The diff and context are rebuildable with `git diff f44e7b59658625d0febf124c1f4008c48324e5ce..c61f1162052b04f0dde1b469fea934e703572496` and `git show c61f1162052b04f0dde1b469fea934e703572496:<path>`.

- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1561r2/run/raw.ndjson` sha256 `16f1ed2964a85f881a055fee77fb9ede9931fa27b56b7686504697bb0cc2f589`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1561r2/run/prompt.txt` sha256 `24bcd4c8e3cdc205c93c5b0f036fab1dbb9b26fa5cc23e79eb956f6190ba4e10`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1561r2/run/AUDITOR_REPORT.md` sha256 `f99647c5a4410c2d0d0273515591ce916d89a01397531853aa9d943b4e4de30b`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1561r2/run/stderr.txt` sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

The raw stream is withheld because its init event lists local paths; `CLAUDE_STREAM_FILTERED.ndjson` keeps the containment fields, the reply and the result event.
