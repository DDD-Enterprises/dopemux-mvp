# Off-repo custody

Originals are in the auditing session's scratchpad (not durable); copies of the raw stream and prompt are in ~/.dopemux/audit-custody/pr-1563/round2/. The diff and context are rebuildable with `git diff 6bbd8bf961fbf26350939b88bc93a8b759e0e9aa..a3e70d61b33abe3a7ccfbe00b9746f71fc9fd866` and `git show a3e70d61b33abe3a7ccfbe00b9746f71fc9fd866:<path>`.

- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1563r2/run/raw.ndjson` sha256 `00734dfa381d101a6ea2b030ed2965b268ef824e9d386541cdd6d0b4cf418610`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1563r2/run/prompt.txt` sha256 `31074cdc5e68b74f25d196512af5f4a28b2a203110183c486c97ae5ebed5a71c`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1563r2/run/AUDITOR_REPORT.md` sha256 `ebab24e683b8e87dec07910c1e4e9ab78cbb9ae9c910ca68c84ff289b59e49b3`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1563r2/run/stderr.txt` sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

The raw stream is withheld because its init event lists local paths; `CLAUDE_STREAM_FILTERED.ndjson` keeps the containment fields, the reply and the result event.
