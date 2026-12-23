# W10 return — Claude Code and Codex hooks onto the shared core

**Status**: READY_FOR_AUDIT (child's word; acceptance is not the team lead's). Audit NOT_RUN, held for J04.
**Commit**: `db07ca8bf` on `feat/runner-memory-2b-r2` (54 files: 9 code/config/test files and 45 golden files). Rollback: `git revert db07ca8bf`. Nothing is pushed.
**Route**: requested `claude-code-agent` / `claude-sonnet-5-5` / effort UNKNOWN (Agent tool selector `sonnet`, fresh context). Observed model UNKNOWN: no runtime receipt. The team lead's own re-read and checks ran on Sonnet 5.5 after the session moved off the earlier model.
**Rules in force**: the W10 packet T01-T05, Amendment 05 (T06-T08), Amendment 06 (T09-T11), and W09's T08-T12.

## Attempts

| Round | Result | Duration | Subagent tokens | Tool uses | Advisor calls |
|---|---|---|---|---|---|
| First dispatch | stopped by the team lead at a usage limit; wrote nothing | UNKNOWN | UNKNOWN | UNKNOWN | 0 |
| Second dispatch (the retry) | HTTP 429 after writing only the parity test; resumed by message (same dispatch, not a new one). Finished with a full diff | 609,421 ms (resumed segment; first segment UNKNOWN) | 300,613 | 42 (about 68 by transcript for the whole run) | 0 |
| Correction round (Amendment 06) | READY_FOR_AUDIT | 134,870 ms | 261,434 (cumulative or not: UNKNOWN) | 8 by notification (the child said 9) | 0 |

Macro counters after W10: child dispatches 5 of 13 (W03, W04, W09, W10's first dispatch, and W10's retry; the resume by message was not counted), correction rounds 4 of 6 (cap raised from 4 by Amendment 06), intermediate audits 0, advisor 0. Amendment 06 says "4 of 13" for dispatches. That is an undercount: it left out W10's stopped first dispatch. The correct figure is 5. The amendment file is committed and is not edited; this record is the correction.

## Team lead's checks (re-run, not taken from the child)

All from the worktree root, main checkout's `.venv`, `PYTHONPATH=src`, `env -i` with `PATH=/usr/bin:/bin`.

| Check | Result | Bucket |
|---|---|---|
| Verify 1: `test_hook_output_parity.py` + `test_runner_hooks.py` | 246 passed | PASS |
| Verify 2: `runner_memory_2a_r2_w09`, `test_dcp_surface_guard.py`, `unit/dcp_surface_guard`, `unit/runner_memory_2b/` | 652 passed | PASS |
| Verify 2 with `CLAUDECODE=1` | 652 passed | PASS |
| 10 neighbour test files naming `native_hooks`, `runner_hooks`, `dopemux-run` or `NativeHookAdapter` | 222 passed | PASS |
| 16-row read/edit probe (`w10_probe.py`, each "allowed" row beside a control that must block) | RESULT PASS | PASS |
| cwd sweep: tracked PreToolUse command run from every Python directory (`w10_cwd_probe.py`) | 540 directories, 1,078 runs, 0 not blocked (before Amendment 06: 2 not blocked, both from `tests/`) | PASS |
| Golden files vs the pre-correction backup | 45 of 45 byte-identical; the 40 Step 1 files are the unchanged-adapter cuts | PASS |
| `git diff --check` | clean | PASS |
| Write surface | no path outside the packet allowlist plus Amendment 05 and 06 additions; the two hook files differ only in `command` strings | PASS |
| `flake8 --select=E9,F` on the runner_hooks package, `native_hooks.py` and both test files | clean | PASS |
| `flake8` on `cli.py` | messages identical to the committed file (existing issues, none new) | PASS |
| Full `make test` | — | NOT_RUN |
| Live Claude Code, Codex or Grok session on the new commands | — | NOT_RUN (J04) |

The child's note that it could not re-run its own golden hash list (the scratchpad was replaced) is closed by the byte comparison above.

## The shadowing defect (found by the team lead, fixed under Amendment 06)

`python -m dopemux.runner_hooks.core` puts the cwd first on `sys.path`. From `tests/`, it imported `tests/dopemux/` and exited 1, so the red-lane guard was off for Claude Code, Codex and Grok. It was found by the cwd sweep after W10's first diff, and it also affected the already-committed W09 Grok hook file (`63cb66744`). The fix is `PYTHONSAFEPATH=1` in `scripts/runner/dopemux-run.sh` (T09) and in the pinned form that `runner-hooks install` writes (T10). W09's Grok file is covered by the launcher fix, without a change to it. `-P` was ruled out: it exits 2 on Python 3.9, and exit 2 blocks every tool call.

The regression test (T11) has 6 cases: Claude, Codex and Grok, each as the tracked-file command and as the pinned install command. Each has a clean-directory control that must block. Without T09 and T10 it fails 5 of 6 (the sixth had skipped); with T09 off alone it fails the 3 launcher cases. It skips when no `.venv` exists, so CI coverage is UNKNOWN.

## Rulings recorded

- Amendment 05 (operator, earlier): only edits reach the guard. T06-T08.
- Amendment 06 (operator's words "ok finish the rest of those tasks and pause and request fable for thbe next design phase", read by the team lead as acceptance of the three recommendations): shadowing fix T09-T11; correction cap 4 to 6; J1 and J2 accepted. The reading is the team lead's. If the operator meant something narrower, the cap change and these acceptances are what to reverse.
- J1: the red-lane block reply is on stderr with exit 2 through the core (plan row C16). Other adapter denies keep the JSON form. The golden `claude/PreToolUse.edit_red_lane.json` stays bound to `main()` only.
- J2: `dopemux native-hooks register` stays and writes nothing when the core hooks are present. The plan sentence that `install` replaces it is for W12.

## Behaviour changes for the audit

- A shell command that names a red-lane path now warns instead of blocking.
- Codex `apply_patch` now gets the block, the contract-surface warning and the post-tool advisories.
- Codex health reads `.codex/config.toml` (the `[mcp_servers.<name>]` assumption is not live-verified).
- Guard helpers load from the running code's own checkout.
- No installed-`dopemux` or `python3` fallback: the hooks exit 0 silently when there is no usable `.venv`.
- `PYTHONSAFEPATH=1` is exported by the launcher, so every Python process the launcher starts inherits it, including the memory bridge (W04's launcher). The launcher tests pass; whether any launched process relied on the cwd being importable is UNKNOWN beyond them.
- B2: Grok may also load `.claude/settings.json` hooks; a Grok payload would then reach the core as `--runner claude`.
- `tests/test_native_hooks_workflow.py` runs a read-only `docker ps` through the real health probe. It did this before the change.

## Carried to J04

- Live Grok edit and read checks (T11, T12). The Grok `search_replace` input key is UNKNOWN.
- Live Claude Code, Codex and Grok sessions on the new commands, including whether Codex asks to trust `.codex/hooks.json` again.
- B2 compatibility loading of `.claude/settings.json` by Grok.
- The health probe's TOML assumption.
- CI coverage of the shadowing test (skips without a `.venv`).
- The effect of the exported `PYTHONSAFEPATH` on launcher-started processes.
- Move the R2 package from `task-packets/` to `proof/` before any push.
- The catalog test `tests/mcp/test_fleet_catalog_v2_runtime.py::test_live_catalog_files_are_untouched_by_this_packet`.
- W12: the plan's Review Focus 5 last sentence (superseded by Amendment 05), the "install replaces register" sentence, and docs still describing the old dispatcher.
