# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 29: fix the two Codex review findings (W13, correction round 6)

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-11).

## In answer to

After PR #1533 was marked ready (head `c1afe40fe`), the Codex review bot left two findings. The team lead checked both against the code, found both real, and offered: fix P1 and document P2, fix both, document both, or set Claude back to `direct`.

Operator (verbatim): "fix both"

## Findings (review threads on PR #1533)

- **P1** (`PRRT_kwDOPyIw987C9mIT`, `mcp_catalog.yaml:65`): on `main`, Claude's memory entries run `dopemux mcp launch <server>`, and `launcher.launch()` calls `ensure_backend()` (`src/dopemux/mcp/launcher.py:570`), which starts a stopped or reaped sidecar. The bridge path (`http_stdio_bridge._run_streamable`, line 589) only calls `discover_profile()` and `bridge_runtime.runtime_session()`, which need the envrc and a running container and start nothing. W11F's switch to the bridge therefore drops the automatic start. A second gap of the same cause: `launch()` writes an attach record under the instance lock so the reaper never removes a sidecar in use; the bridge writes none.
- **P2** (`PRRT_kwDOPyIw987C9mIe`, `src/dopemux/commands/mcp_commands.py:1054`): `MEMORY_BRIDGE_LAUNCH` runs `"$(git rev-parse --show-toplevel)/scripts/runner/dopemux-run.sh"`. The `--global` writers put that entry in Grok's and Copilot's home-level configs, which load in every project. In a repository that is not a dopemux-mvp checkout the script does not exist and the entry exits 127.

## Ruling (team-lead design; the child implements it as written)

### P1: the bridge prepares its backend the way `mcp launch` does

1. Add one function in `src/dopemux/mcp/launcher.py`, a context manager (suggested name `bridge_backend(service, *, cwd, env)`). In order, reusing the existing helpers and their error codes:
   `resolve_launch_root(None, cwd=cwd, service=service)` -> `build_target(...)` with `_load_catalog` -> under `instance_lock(target.runtime_dir)`: `attach(...)` and `_write_instance_marker(target)` -> release the lock -> `ensure_backend(target, wait_s=_wait_seconds(env), env=env)` -> `yield` -> on exit always `detach(record)`.
   No reaper call (the Stop and SessionEnd hooks still reap). The orchestrator is out of scope (memory servers only).
2. In `http_stdio_bridge._run_streamable`, enter that context manager **before** `discover_profile()`, and keep it open for the whole session. Order stays: backend ready -> `discover_profile` -> `runtime_session` -> `get_token`. No token is read before the backend is ready.
3. Nothing may print on stdout before the MCP exchange starts (stdout is the MCP channel): run the preparation under `contextlib.redirect_stdout(sys.stderr)`, as `launch()` does.
4. A `LaunchError` becomes a fail-closed startup refusal through `_fail_startup`, with the launcher's `CODE: remedy` text. `OSError` from attach or lock likewise. `get_token` must not be called on any refusal.
5. Keep the import of `launcher` lazy inside the function if a module-level import would create a cycle; check `bridge_runtime` for the same pattern.
6. No change to `bridge_runtime` qualification, the token path, or the principal logic.

### P2: home-level entries use the dopemux checkout's own launcher

1. `scripts/runner/dopemux-run.sh` accepts an optional leading `--root <dir>` before `--fail-open|--fail-closed`. With `--root`, `root` is that directory (it must be a git checkout, else `give_up`); without it, behaviour is exactly as now (`git rev-parse --show-toplevel` of the current directory). Everything after root resolution is unchanged. The working directory is never changed, so the bridge still finds the target project's `.envrc.dopemux-mcp` and identity.
2. In `mcp_commands.py`, add a global form alongside `MEMORY_BRIDGE_LAUNCH`, built from `docker_runtime.product_root()` at render time: `exec '<product_root>/scripts/runner/dopemux-run.sh' --root '<product_root>' --fail-closed -- -m dopemux.mcp.http_stdio_bridge "$@"`, both paths quoted with `shlex.quote`. Only the `--global` (home-level) writers use it. In-repo entries (Claude `.mcp.json`, Codex, `--agent-matrix`) keep `MEMORY_BRIDGE_LAUNCH` byte-for-byte, so parity gates and goldens for them do not change.
3. `runner_doctor` (line 238) must recognise both forms as bridge entries.
4. If the product root has no `scripts/runner/dopemux-run.sh`, the global writer refuses with a clear message instead of writing an entry that cannot start.
5. Absolute home paths appear only in the generated home-level files and in test temp dirs, never in tracked files or goldens (use placeholders or tmp_path in tests).

### Docs

`docs/02-how-to/runner-memory-identity.md` ("Before a runner can use the bridge") and `docs/02-how-to/runner-memory-other-runners.md`: one or two sentences each. The bridge now starts a stopped sidecar itself (as `mcp launch` does). Home-level entries run the dopemux checkout's launcher, so they work in other projects that ran `dopemux mcp init`.

## Write allowlist (W13)

`src/dopemux/mcp/launcher.py`, `src/dopemux/mcp/http_stdio_bridge.py`, `scripts/runner/dopemux-run.sh`, `src/dopemux/commands/mcp_commands.py`, `src/dopemux/mcp/runner_configs.py`, `src/dopemux/mcp/runner_doctor.py`, the two how-to files above, and tests under `tests/unit/runner_memory_2b/` (new file `test_w13_review_fixes.py`, plus edits to existing tests there only where an assertion names the old global launch string). Nothing else. No catalog, `.mcp.json`, golden-for-in-repo, workflow or proof file changes.

## Acceptance (the team lead re-runs these)

- New tests, at least: bridge prepares the backend before `discover_profile` (call order); a `LaunchError` refuses with the code, exit nonzero, and `get_token` is never called; attach before and detach after the session, also on error; nothing written to stdout during preparation; `dopemux-run.sh --root` picks that checkout's interpreter while `pwd` stays the caller's; without `--root` the old behaviour holds; the global writer renders the absolute form and in-repo writers render `MEMORY_BRIDGE_LAUNCH` unchanged; doctor accepts both forms; missing launcher in product root refuses.
- `tests/unit/runner_memory_2b`, `tests/unit/runner_memory_2a_r2_w07`, `tests/unit/runner_memory_2a_r2_w04`, `tests/unit/test_mcp_bridge_runtime.py`, `tests/test_mcp_config_generation.py`, the launcher tests under `tests/` that cover `launch()` and `ensure_backend`: all pass, with `CLAUDECODE` and `CLAUDE_CODE_ENTRYPOINT` unset.
- `git diff --check` clean; no home path, user name or email in tracked files.

## Stop conditions

The child stops and returns NEEDS_SUPERVISOR, with its uncommitted diff preserved, if: the ruling cannot be implemented without touching a file outside the allowlist; `ensure_backend` cannot run inside the bridge process without changing its contract; a test outside the listed suites breaks; or anything would put a token or secret in a log or on stdout.

## Counters

W13 is child dispatch 13 of 13 (the last) and correction round 6 of 6 (the last). If W13 needs a further correction, the macro returns to the operator. Intermediate audits: 0. The final audit is still held for J04, which now also waits for these two threads to be answered and resolved.

## Rollback

`git revert` the W13 commit and the commit that adds this file. The bridge then again needs a running sidecar, and home-level entries again work only inside dopemux-mvp checkouts.
