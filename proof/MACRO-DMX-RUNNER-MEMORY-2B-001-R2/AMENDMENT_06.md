# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 06: hooks must not import a shadowing `dopemux` folder

**Operator words (verbatim, 2026-12-06):** "ok finish the rest of those tasks and pause and request fable for thbe next design phase"

**In answer to (verbatim, the team lead's status report):** "I need three answers, which I'd put as: 1. Guard fix as Amendment 06. This widens W10's files to the launcher and its test file. It uses correction round 4 of 4, so I recommend raising the cap to 6. 2. Red-lane block reply. I'd accept the new stderr form (exit 2), which matches plan row C16. Other denies keep the old JSON form. 3. `native-hooks register`. I'd keep it for now. The plan says `install` replaces it, but removing it breaks tests outside W10's files. Reply "go with your recommendations" or give me different answers."

**How the words were read (team lead's reading, open to correction):** the reply did not repeat the phrase "go with your recommendations". The team lead read "finish the rest of those tasks" as acceptance of the three recommendations above, including the cap raise from 4 to 6. If the operator meant otherwise, say so; the commits made under this reading are separate and revertible.

**Recorded by:** the team lead (Control Tower supervisor session, Sonnet 5.5), before the correction is sent to W10's child.

## The finding

Found by the team lead's own cwd sweep of W10's uncommitted work. `python -m dopemux.runner_hooks.core` puts the current directory first on `sys.path`. Run from `tests/`, it imports the folder `tests/dopemux/` instead of the package, exits 1 ("No module named 'dopemux.runner_hooks'"), and the red-lane guard is silently off. Today's Claude command blocks from `tests/`. Committed W09's Grok hook file has the same fault. Tested fix: `PYTHONSAFEPATH=1` (all three runners then block from `tests/`). `python -P` is not allowed: it exits 2 on Python 3.9, and exit 2 blocks every tool call.

## Rulings recorded

1. **Shadowing fix** — W10 rules T09-T11 below. Correction round 4 of 4 is used for it.
2. **Macro cap** — correction rounds raised from 4 to 6 (operator's word, read as above). Child dispatches stay at 13; W10's counters do not change (dispatch 5 stays one dispatch, resumed by message).
3. **J1** — accepted: the red-lane block reply goes to stderr with exit 2 through the core (plan row C16). Other adapter denies keep the JSON form. The golden `claude/PreToolUse.edit_red_lane.json` stays bound to `main()` only.
4. **J2** — accepted: `dopemux native-hooks register` stays. It stops registering a second set when the core hooks are present. Its removal is not part of W10. The plan sentence "install replaces register" is for W12 to correct.

## W10 rules added (T09-T11), alongside T01-T08

- **T09** In `scripts/runner/dopemux-run.sh`, set `PYTHONSAFEPATH=1` and export it before each of the two `exec "$py" "$@"` lines. Nothing else in the launcher changes. Never use `-P` or `-I`.
- **T10** In `cli.py`, the pinned `sys.executable -m dopemux.runner_hooks.core …` form that `runner-hooks install` writes carries `PYTHONSAFEPATH=1` as an environment prefix, so the same fix holds when the launcher is not used.
- **T11** A regression test proves, for each of Claude Code, Codex and Grok, that the hook command as written in the tracked or generated file still blocks an edit of a red-lane path when started from a directory that holds a `dopemux` package. The test needs a control that must block (the same call from a clean directory) and a case that fails on the code without T09/T10. It may skip when no `.venv` exists, and the return must say so. Existing launcher tests in `tests/unit/runner_memory_2b/test_launcher.py` must still pass.

## Write surface and allowlist added

`scripts/runner/dopemux-run.sh` and `tests/unit/runner_memory_2b/test_launcher.py`. The new regression test goes in `tests/unit/runner_memory_2b/test_hook_output_parity.py` (already in the surface), or in `test_launcher.py`. No other path.

## Counters after this amendment

Child dispatches 4 of 13 (W03, W04, W09, W10; W10's resumed retry counted under the same dispatch as recorded earlier). Correction rounds: 4 of 6 once W10's child is sent this correction. Intermediate audits 0. Advisor calls 0 for children. The issued packet files keep their hashes.
