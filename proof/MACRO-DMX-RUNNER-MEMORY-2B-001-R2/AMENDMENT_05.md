# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 05: only edits reach the guard

**Operator words (verbatim, AskUserQuestion answer, 2026-11-27, about 05:45Z by the session clock):** "Edits only (Recommended)"

**In answer to (verbatim):** "W09 (hook core + Grok hooks) is committed locally as 63cb66744 and its checks pass. My own probe then found that the new core treats any tool carrying file_path as an edit: a plain Read of a red-lane file (all of services/task-orchestrator/, src/conport/, most of .github/workflows/) is blocked, and a Read of .mcp.json gets the edit warning. Today's Claude hook allows both. Only Grok runs on the core now, but W10 moves Claude Code and Codex onto it. The behaviour follows the plan's line "a new tool name with a path still reaches the guard", so changing it needs your word. How should W10 handle it?"

The option read: "Only tools the tables list as file edits or patches reach the guard, its warnings and the post-edit nudges, for all three runners. Same as today's Claude hook. Drops the plan line about unknown tool names. W10's child makes the change; W10's files gain W09's test file (four tests change) and a golden case for a Claude Read of a red-lane file. Recorded as Amendment 05."

**Recorded by:** the team lead (Control Tower supervisor session), after committing W09 (`63cb66744`) and its return record (`a00e5ff5e`), before W10 was dispatched.

## The finding

`W09_RETURN.md`, section "OPEN finding: a read is treated as an edit", holds the probe and its control. In short, at `63cb66744`:

- `translators.translate` gives `file_paths` to every tool whose input carries `file_path` or `notebook_path`, whatever the tool is.
- The core treats those paths as edits in three places: the hard block, the contract-surface warning, and the post-tool proof-tracking and facade-denylist advisories.
- Today's Claude hook passes the real tool name to the guard, which accepts only `Edit`, `Write` and `NotebookEdit` (`native_hooks.py:505`), and runs the post-tool advisories only after `Edit` or `Write` (`native_hooks.py:598`).

W10 as issued would have carried the wider behaviour to every Claude Code and Codex session in this repo. Its parity test could not see it, because no W0 fixture holds a Claude `Read`.

## W10 rules added

Read alongside W10's packet (T01-T05). W09's rules T08-T12 stand, except that T12's "together with whatever `tool_edit_paths` returns" now applies only to the tools T11 names, as it already did in code.

- **T06** In `translators.translate`, a tool gets `file_paths` only when its kind is `file_edit` (paths from `tool_edit_paths`, plus T12's keys for Grok) or `patch` (paths from `patch_paths`). A tool of any other kind gets `file_paths == ()`, whatever keys its input carries. So only those tools reach `surface_guard_block`, `surface_guard_warnings` and the post-tool advisories. This holds for Claude Code, Codex and Grok alike. Kinds come from the runner's own table (`TOOL_KINDS`); no table gains or loses a name here.
- **T07** Step 1's golden files (cut from the unchanged `native_hooks.py`, T01) gain three Claude cases, which must pass before and after the move and are never changed afterwards (T02):
  - PreToolUse `Read` with `file_path` naming a red-lane file: allowed, no deny.
  - PreToolUse `Read` of `.mcp.json`: no contract-surface warning.
  - PostToolUse `Read` of a file: no proof-tracking or facade-denylist advisory.
- **T08** W10's write surface and commit allowlist gain `tests/unit/runner_memory_2b/test_runner_hooks.py`. Only the tests that pin the old rule change: the four places that use a tool name from no table with a `file_path` input (lines 214, 316, 419 and 579 at `63cb66744`). No other test in that file is weakened or removed. After the change the file must still prove, for each runner: an edit tool from its table naming a red-lane path is blocked; a tool from no table carrying `file_path` or `notebook_path` has no paths and is not blocked; a read tool is not blocked. The return lists each changed test with its old and new name.

W10's route and allowances are unchanged. The issued packet files keep their hashes.

## What this gives up

- An edit tool whose name is in no table is not guarded. That is main's behaviour today for Claude Code, where the guard accepts three tool names. It is a change for the plan: Review Focus 5 ends "A new tool name with a path in its payload still reaches the guard", and that sentence no longer holds. The plan file is not edited here (only W12 edits it); correcting that sentence is listed for W12.
- Grok's six edit-tool names (T11) rest on a saved documentation page. With this rule a wrong or missing name means an unguarded Grok edit, not an over-block. The live Grok edit check stays NOT_RUN and stays on the J04 list, and matters more now.
- Codex's only table entry is `apply_patch`, the one edit tool W0 captured.

## How it is made

W10's child makes the change as part of its first attempt. It is not a correction round. Macro counters before W10: 3 child dispatches of 13, 3 correction rounds of 4.
