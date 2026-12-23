# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 31: budget extension and W14 (five review findings on a396924d1)

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-11).

## In answer to

After W13 was pushed (head `a396924d1`), the account `hu3mann` left five review threads. The team lead confirmed all five in the code; all five come from code 2B added or changed. With child dispatches at 13 of 13 and correction rounds at 6 of 6, the team lead offered: A, grant one more child dispatch and one more correction round and fix all five; B, fix items 1-3 only; C, fix none and record them as risks.

Operator (verbatim): "A"

## Budget extension

The operator grants **one** further child dispatch (14) and **one** further correction round (7), for W14 only. All other caps are unchanged. If W14 needs any further correction, the macro returns to the operator again.

## Findings and rulings (team-lead design; W14 implements them as written)

1. **Repair path reverts the bridge** (`PRRT_kwDOPyIw987C95j8`). `mcp_json.render_catalog_entry` calls `_render_local_entry(name, spec)` with no route, so `repair-config` and `doctor` treat the catalog's `claude_memory_route: bridge` entries as drift and `repair-config --apply` writes the old `mcp launch` entries back.
   Ruling: `render_catalog_entry` and its callers in the repair and doctor paths pass `claude_memory_route` (from the same catalog, via the existing `_claude_memory_route`) and the checkout root (`repo_root`) to `_render_local_entry`, exactly as `generate` does. Keep the `render_fn` injection for tests. Acceptance: on a checkout whose catalog says `bridge`, repairing a freshly rendered `.mcp.json` is a no-op and `doctor` reports no drift for conport or dope-memory; with `direct`, behaviour is unchanged.
2. **Hook install loosens `~/.claude/settings.json` permissions** (`PRRT_kwDOPyIw987C95jB`, `cli.py` near line 4445).
3. **Home-level runner config writer loosens permissions** (`PRRT_kwDOPyIw987C95k4`, `write_home_config` near `mcp_commands.py` line 2106, both the backup and the TOML and JSON replacements).
   Ruling for 2 and 3: one shared helper in a new module `src/dopemux/private_files.py` that replaces a file atomically without loosening its mode. The temp file is created next to the target with `os.open(..., O_WRONLY | O_CREAT | O_EXCL, 0o600)`, written, flushed and fsynced, then given the destination's existing permission bits (`st_mode & 0o777`) or `0o600` when the destination is new, then renamed over it. Backups are created the same way, with the original's mode. Use it in the hook installer (settings file and its `.bak`), in `write_home_config` (backup, TOML and JSON), and in the JSON writer it calls if that writer is only used for these files; otherwise give `write_home_config` its own call. No other writers change. Tests check modes with a `0o022` umask: a `0o600` file stays `0o600` (and its backup is `0o600`), a `0o644` file stays `0o644`, a new file is `0o600`, and no temp file is left behind on success or on a write error.
4. **Runner doctor says OK with no memory entries** (`PRRT_kwDOPyIw987C95lg`, `runner_doctor.py` `status_of`). Ruling: `inspect_runner` adds a finding `MEMORY_ENTRY_MISSING` for each memory server (`conport`, `dope-memory`) that has no bridge entry in the files the runner would read, so `status_of` returns `ATTENTION`. It applies only where the runner is expected to use the bridge: always for the in-scope runners other than Claude, and for Claude only when the catalog route is `bridge`. Out-of-scope runners are unchanged.
5. **Unverified-call counts never reported** (`PRRT_kwDOPyIw987C95mS`, `runner_doctor.py` near line 415). Both servers return `auth_unverified_calls` as a caller-to-count mapping. Ruling: accept either an integer or a mapping; for a mapping, sum the non-negative integer values (ignore anything else); report the total only. Caller labels are never printed or put in JSON. Update the fixtures that use a bare integer so at least one uses the mapping shape the servers send.

## Write allowlist (W14)

`src/dopemux/private_files.py` (new), `src/dopemux/cli.py` (the runner-hooks install function only), `src/dopemux/commands/mcp_commands.py`, `src/dopemux/mcp/mcp_json.py`, `src/dopemux/mcp/config_repair.py`, `src/dopemux/mcp/runner_doctor.py`, `src/dopemux/mcp/runner_configs.py` (only if a signature must carry a value through), tests: `tests/unit/runner_memory_2b/` (new `test_w14_review_fixes.py`, plus fixtures under `doctor_fixtures/` and existing doctor tests where an assertion depends on the old integer-only or empty-config behaviour), and `tests/unit/test_mcp_config_repair.py` (added tests only). Nothing else.

## Acceptance (the team lead re-runs these)

- The tests named above, plus: `tests/unit/runner_memory_2b`, `tests/unit/runner_memory_2a_r2_w07`, `tests/unit/runner_memory_2a_r2_w04`, `tests/unit/test_mcp_bridge_runtime.py`, `tests/test_mcp_config_generation.py`, `tests/unit/test_mcp_launcher.py`, `tests/unit/test_mcp_runtime_launcher.py`, `tests/unit/test_mcp_launcher_render.py`, `tests/unit/test_mcp_reap.py`, `tests/unit/test_mcp_config_repair.py`, `tests/mcp`: all pass except the catalog guard ruled expected in Amendment 28. `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset.
- `git diff --check` clean; no home path, user name or email in tracked files.

## Stop conditions

Stop and return NEEDS_SUPERVISOR with the diff preserved if: a fix needs a file outside the allowlist; a ruling contradicts the code; a test outside the listed suites breaks; or anything would print a token, secret or caller label.

## Counters

W14 is child dispatch 14 (extension) and correction round 7 (extension). Intermediate audits 0. The final audit is held for J04, which waits for W14, its push (operator), answers on the five threads, and the bot reviews of the new head settling.

## Rollback

`git revert` the W14 commit and the commit that adds this file.
