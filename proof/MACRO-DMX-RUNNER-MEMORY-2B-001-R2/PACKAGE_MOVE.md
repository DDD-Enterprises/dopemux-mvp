# MACRO-DMX-RUNNER-MEMORY-2B-001-R2: the issued package moved under `proof/`

**Operator words (verbatim, 2026-12-06):** "commit and pr all unmerged work from this thread, ensure documentation is written, then advise on model and effort and routing for next phase"

**Recorded by:** the team lead (Control Tower supervisor session, Sonnet 5.5). This is a record, not an amendment. It changes where the issued package sits, not what any packet says, allows or forbids.

## What moved

`task-packets/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/` (16 files) is now `proof/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/package/`, with the inner layout unchanged (`MACRO_PACKET.json`, `EXECUTION_BINDING.json`, `ISSUANCE.md`, `SHA256SUMS.txt`, `WORKSTREAMS/<W>/TASK_PACKET.json`). It was a `git mv`, so every file is byte-identical.

## Why

The docs gates (`docs-frontmatter-guard`, `docs-graph-validator`, `docs-prohibited-patterns`, filename hygiene) scan every Markdown file under `task-packets/`. `ISSUANCE.md` fails frontmatter and the filename check (it wants `issuance.md`), and the gates' auto-fix would rewrite an issued file. `proof/` is not scanned by them, and the merged 2A macro packages already live there. This was recorded as a J04 item on 2026-11 and is done now because the work is going into a pull request.

## Checks

* `shasum -a 256 -c SHA256SUMS.txt` before the move: no mismatch.
* The same command in `package/` after the move: 14 of 14 `OK` (the file lists the 14 packet files; it does not list itself or `ISSUANCE.md`).
* Nothing in `src/`, `tests/` or `scripts/` names the old path.

## What was not edited

The issued bindings and the authorization record still name the old path as text. They are history of where the package sat when it was issued, and editing them would change their hashes:

* `dispatch/AUTHORIZATION.md`
* `dispatch/W03_EXECUTION_BINDING.json`, `W04_…`, `W09_…`, `W10_…`
* `package/EXECUTION_BINDING.json`, `package/ISSUANCE.md`

Read `task-packets/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/<path>` in any of them as `proof/MACRO-DMX-RUNNER-MEMORY-2B-001-R2/package/<path>`. New bindings (W05 onward) name the new path.
