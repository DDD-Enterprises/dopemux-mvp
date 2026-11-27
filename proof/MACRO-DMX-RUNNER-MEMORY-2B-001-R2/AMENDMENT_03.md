# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 03: join J-T0, and W09 takes block decisions from the guard itself

**Operator words (verbatim, AskUserQuestion answers, 2026-11-27T04:56:06.705Z):** "Merge main in (Recommended)" and "Approve Amendment 03 (Recommended)"

**In answer to (verbatim):**

1. "PR 1513 is merged, so join J-T0 for Runner Memory 2B needs your word on how the build branch takes it. feat/runner-memory-2b-r2 (local, unpushed, 6 commits) is 165 commits behind main. I trial-merged main into a throwaway copy: no conflicts, 882 tests pass, and the 1 failure also fails before the merge (the known catalog test). How should the build branch take Task 0?"
2. "W09's packet names only file_repo_root and tool_edit_path from Task 0. Task 0 as merged also has tool_edit_paths (reads both file_path and notebook_path), and both auditors warned that a caller which blocks from file_repo_root alone misses roots the guard keeps. Add an amendment to W09 before dispatch?"

The second option read: "W09 must take every block decision from surface_guard_block (never from file_repo_root alone) and read edit paths with tool_edit_paths. file_repo_root stays allowed for advisories only. Recorded as AMENDMENT_03.md with your words; the issued packet files keep their hashes."

**Recorded by:** the team lead (Control Tower supervisor session), before W09 was dispatched.

## Part 1: join J-T0-GUARD is satisfied

| Condition (ISSUANCE.md, Joins) | State | Evidence |
|---|---|---|
| Task 0 merged to main | PASS | PR 1513 merged 2026-11-22T16:26:08Z as `44e5ac3cced8f5941c2d66da0cb139e6a53f016c`; signed head `8521e9f78` is an ancestor of main |
| The operator says how the build branch takes it | PASS | "Merge main in (Recommended)" |

The team lead merged `origin/main` (`44e5ac3cc`) into `feat/runner-memory-2b-r2` as merge commit `11ec975ae` (parents `0dc4fcb7d` and `44e5ac3cc`). No rebase, so the W03 and W04 commit hashes in the earlier proof records stand. The merge commit's tree equals `git merge-tree --write-tree 0dc4fcb7d origin/main`: no conflicts and no hand edits. Nothing is pushed.

Effects on the issued packets, which keep their hashes:

- Every packet says the build base is `264c97b23ec1b3e007e62079d4f6d2632ad71775` plus the import commit (C01, `rollback_boundary`). From `11ec975ae` on, the branch also holds main up to `44e5ac3cc`. C01's worktree and branch check is unchanged.
- The plan cites file:line positions pinned at `264c97b23`. Main changed some of those files (for example `src/dopemux/claude/native_hooks.py`). W09-S1 already requires the child to confirm every cited position and record any that moved.
- Files both sides had changed since `264c97b23`: `mcp_catalog.yaml`, `schemas/mcp/fleet-catalog.schema.json`, `src/dopemux/commands/mcp_commands.py`, `src/dopemux/mcp/default_catalog.yaml`, `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py`. Git merged all five without conflict.

Validation on `11ec975ae` (clean env, main checkout `.venv`, `PYTHONPATH=src`):

- W09's baseline command (`tests/unit/runner_memory_2a_r2_w09 tests/test_dcp_surface_guard.py tests/unit/dcp_surface_guard tests/unit/runner_memory_2b/`): PASS, 406 passed.
- On the throwaway trial merge before the real one (same tree): the 2A w01, w02, w03, w07, w09 suites, `tests/unit/runner_memory_2b`, both guard suites and `tests/mcp/test_fleet_catalog_v2_runtime.py`: 882 passed, 1 skipped, 1 failed. The failure is `test_live_catalog_files_are_untouched_by_this_packet`, which fails the same way at `0dc4fcb7d` before the merge (the known J04 item: it fails on any branch whose commits change `mcp_catalog.yaml`).
- Full `make test`: NOT_RUN.

## Part 2: W09 rules added

Task 0 as merged differs from the plan's Task 0 text. Its audits (PR 1513, `proof/TP-DMX-PR1513-L3-AUDIT-001/`) left two points for this workstream:

- `file_repo_root` returns only the nearest `.git` above the resolved path. The guard itself no longer uses it: it reads a path against the project root and every enclosing checkout, in every symlink spelling. A caller that decided a block from `file_repo_root` would miss roots the guard keeps.
- The guard reads every path a call names through `tool_edit_paths` (plural), so a harmless `file_path` cannot hide a `notebook_path`. `tool_edit_path` (singular) is kept only for the interface the plan named.

W09 gains three T-rules, read alongside its packet:

- **T08** Every block decision comes from `surface_guard_block` in `.claude/hooks/dcp_surface_guard.py`. The hook core does not re-implement red-lane matching, and never decides a block from `file_repo_root`, from a path it resolved itself, or from the hook's cwd.
- **T09** Edit paths handed to the guard come from `tool_edit_paths` for tools that carry path fields, and from `patch_paths` for patches (T03). Each path goes to the guard separately, and any one block blocks the call. `tool_edit_path` (singular) is not used for block decisions.
- **T10** `file_repo_root` may be used for advisories only (for example `test_advisories_use_the_files_repo_not_the_hook_cwd`).

T01's stop condition is unchanged: if `file_repo_root` or `tool_edit_path` is absent from the worktree, STOP. Both are present at `11ec975ae`, with `tool_edit_paths`.

W09's write surface, allowances and route are unchanged. `.claude/hooks/dcp_surface_guard.py` stays outside the write surface.
