# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 02: W04 updates four 2A generator tests to the launcher, and 2A's bridge tests clear runner markers

**Operator words (verbatim, chat, 2026-11-12):** "Approve Amendment 02 (Recommended)"

**In answer to (verbatim):** "W04 (bridge principal and launcher) works and its 44 new tests pass, but it needs two files outside its allowed list. (1) Four 2A generator tests still expect the old bare-`python` bridge entry; plan row C5, which you approved, replaced that with the launcher, so they need updating to the launcher shape. One of them asserted 'same interpreter as the legacy entries' and becomes 'never uses python from PATH'. (2) 40 of 2A's bridge tests fail whenever pytest runs inside Claude Code, because the bridge now reads runner markers from the environment and those tests never clear them (CI has none, so CI passes). The fix is one auto-applied fixture in that test folder that clears the four marker names. Amendment 02 would let W04's child make both edits in its one correction round, and note for W11 that Claude's shared .mcp.json entry must carry no principal. Approve Amendment 02?"

**Recorded at:** 2026-11-12 (UTC), by the team lead (Control Tower supervisor session), after W04 returned NEEDS_SUPERVISOR.

## Why

W04's child stopped under C07 with two blockers. The supervisor re-ran both before asking:

1. `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py` asserts the 2A entry shape (`python -m dopemux.mcp.http_stdio_bridge ...`) in four tests: `test_should_render_the_codex_entries_through_the_stdio_route`, `test_should_render_the_claude_code_bridge_entry_through_its_own_function`, `test_should_render_entries_the_real_bridge_parser_accepts`, `test_should_use_the_interpreter_the_legacy_bridge_mode_uses`. Plan Task 4 and row C5 (approved 2026-11-05) replace that entry with `sh -c <launch string>`, so these four fail by design. The last one pinned "the bridge uses the legacy entries' interpreter", the decision C5 replaced.
2. `bridge.main` now resolves the principal from runner markers in `os.environ`. In a shell that exports `CLAUDECODE` (any Claude Code session), `--principal runner:codex` is the truth table's "one marker, different principal" row and refuses, correctly. 40 tests in `tests/unit/runner_memory_2a_r2_w04/` then fail. With the four marker names unset they pass, as in CI. Measured: 44 failed, 173 passed as-is; 4 failed (blocker 1), 213 passed with markers unset.

The supervisor also checked the one other reader of a marker name, `src/dopemux/memory/capture_client.py:171` (`CLAUDECODE`): its tests give the same result with and without the marker, so a narrow fixture is enough.

## What changes

W04's `write_surface` and `commit.allowlist` gain:

- `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py`: only the four tests named above. The three shape tests assert the launcher shape (`command == "sh"`, `args[:3] == ["-c", MEMORY_BRIDGE_LAUNCH, "dopemux-run"]`, then the bridge arguments, with `--principal` exactly when one is given). The fourth asserts that no memory bridge entry uses `python` from PATH and that the legacy `--base-url` entries are unchanged. `BRIDGE_ARGS` may change to match. No other test in the file changes.
- `tests/unit/runner_memory_2a_r2_w04/conftest.py`: one autouse fixture that removes the runner marker names, taken from `dopemux.auth.runners.RUNNERS` so the list cannot drift, with `monkeypatch.delenv(..., raising=False)`. Nothing else in the file changes.

W04's `commit.verify` runs its suites twice: once in the supervisor's shell (which exports `CLAUDECODE`) and once with the four marker names unset. Both must pass.

W11 gains one T-rule: `_render_claude_memory_bridge_entry` renders no `--principal` for the shared `.mcp.json` entry (C3, C18). W04 left it passing `runner:claude` because it is unused today.

The supervisor accepts two of W04's judgement calls as recorded: a malformed launcher call exits 64 (EX_USAGE), not 2, so a hook-style call never reads as a block; and the unused `MEMORY_BRIDGE_PYTHON` and `MEMORY_BRIDGE_MODULE` constants are removed (no other user found).

The edits are made by W04's child in its one correction round (A01). The issued packet files keep their hashes; this amendment is read alongside them.

## Counters at the hand-back

W04 child, first attempt: 308,911 ms, 119,835 subagent tokens, 31 tool uses, advisor calls 0. Caps: 90 min, 1,000,000 tokens, 200 tool uses.
