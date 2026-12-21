# Off-repo custody

Originals kept outside the repository (the diff and the context are rebuildable with `git diff 77e0d7275de400f874192037ec3f5331b97a2788..e6ecd106803de40827214e0fcb11cacd18965502` and `git show e6ecd106803de40827214e0fcb11cacd18965502:<path>`):

- `~/Documents/dopemux-gov-convergence-r3.2/audit-claude-cli/pr1552/r3/raw.ndjson` sha256 `0247be1f61ff49d13deae5aac0ab29fe02a606f5c4c5b8fea1bbaf095a939a4a`
- `~/Documents/dopemux-gov-convergence-r3.2/audit-claude-cli/pr1552/r3/prompt.txt` sha256 `58b9834d57cda22e0c739c2989d35b120f333adab956c5a023af94e4c2a66306`
- `~/Documents/dopemux-gov-convergence-r3.2/audit-claude-cli/pr1552/r3/AUDITOR_REPORT.md` sha256 `6d64c7675f78636806256f43d8bbccec36b3989a6888770a672e2052b75cd5ed`
- `~/Documents/dopemux-gov-convergence-r3.2/audit-claude-cli/pr1552/r3/stderr.txt` sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- `~/Documents/dopemux-gov-convergence-r3.2/audit-claude-cli/pr1552/r2/raw.ndjson` sha256 `b1c813f2987a9d5fb0367bdbeb182fb87b7e8beaf3a10676701877c6c021a858`
- `~/Documents/dopemux-gov-convergence-r3.2/audit-claude-cli/pr1552/r2/prompt.txt` sha256 `02fcfc3d90feaa181a42e5c19835e379e3e0239f5254b694099f466da7ff1a62`
- `~/Documents/dopemux-gov-convergence-r3.2/audit-claude-cli/pr1552/r2/AUDITOR_REPORT.md` sha256 `564e70dd8705d8dfbc967a8ee250e832550aeae4f06021ffd58fff00ec0389d0`
- `~/Documents/dopemux-gov-convergence-r3.2/audit-claude-cli/pr1552/r2/stderr.txt` sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

The raw stream is withheld because its init event lists local paths, plugins, memory paths and rate-limit data; `CLAUDE_STREAM_FILTERED.ndjson` keeps the containment fields, the reply and the result event.
