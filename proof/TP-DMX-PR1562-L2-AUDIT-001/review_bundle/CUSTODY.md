# Off-repo custody

Originals are in the auditing session's scratchpad (not durable); copies of the raw stream and prompt are in ~/.dopemux/audit-custody/pr-1562/. The diff and context are rebuildable with `git diff b325b4b5e6817a56582556cf7c30777b76e6e7e4..33ebaee6461979b859941f5b0bbe64221feb4b01` and `git show 33ebaee6461979b859941f5b0bbe64221feb4b01:<path>`.

- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1562/run/raw.ndjson` sha256 `82a44866a18af01972accadd1109d08e183722086ac834db30ea76f4f8ca4faf`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1562/run/prompt.txt` sha256 `41765f08807218d6f0cb2a44719bc0e81f49b67ac2177ada38672493734d6be0`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1562/run/AUDITOR_REPORT.md` sha256 `af46f279ef1134efa8632011e37d0110790111edc755b77a807e2060567d9210`
- `/private/tmp/claude-501/s/207030468011/scratchpad/audit1562/run/stderr.txt` sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

The raw stream is withheld because its init event lists local paths; `CLAUDE_STREAM_FILTERED.ndjson` keeps the containment fields, the reply and the result event.
