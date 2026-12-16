# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 04: Grok's own file-edit tools reach the red-lane guard

**Operator words (verbatim, AskUserQuestion answer, 2026-11-27T05:20:40.757Z):** "Approve Amendment 04 (Recommended)"

**In answer to (verbatim):** "W09 (hook core + Grok hooks) is built and passes (88 new tests, 494 in its verify suite); its child stopped on one unknown, which I settled from the Grok hooks doc saved during W0: the hook-file and reply formats it used are correct. My diff re-read found a real gap though: Grok's hard block will not fire on Grok's own file edits. Grok edits files with search_replace, hashline_edit and write, whose inputs name the file under keys like `path`, not `file_path`, and the core only reads `file_path`/`notebook_path`. W0 never captured such an edit (Grok used the shell), and shell commands only warn. The packet limits Grok's tool table to W0-captured names, so closing this needs your word. How should W09 proceed?"

The option read: "W09's child gets its one correction round: for Grok's doc-named edit tools (search_replace, hashline_edit, write, StrReplace, Write, EditNotebook), every input value under a key naming a file, path or notebook goes to the guard; plus one unused-import lint fix. Marked as doc-evidenced, not live-captured, with a live Grok edit check listed for J04. Then I commit W09 and go on to W10."

**Recorded by:** the team lead (Control Tower supervisor session), after W09's child returned NEEDS_SUPERVISOR and the team lead re-read its diff.

## Part 1: W09's blocker B1 is settled by evidence

W09's child stopped (C07) because no repo file records the JSON shape of a Grok hook file or how Grok takes context from a hook. The team lead holds the Grok hooks page saved during W0, outside the repo, in the W0 evidence folder as `docs/10-hooks.md` (103,892 bytes, sha256 `7a0138b61ced3decb5fdc99c9c82cbff694109ab77791fda5bceafddeab7ba5f`). It states:

| Question | What the saved page says | What W09 built |
|---|---|---|
| Hook file shape | `{"hooks": {"<Event>": [{"matcher": ..., "hooks": [{"type": "command", "command": ...}]}]}}`; `matcher` is optional | the same shape, no matcher |
| Project location | `<project>/.grok/hooks/*.json`, runs only after the project is trusted | `.grok/hooks/dopemux.json` |
| Deny reply | `{"decision": "deny", "reason": ...}` on stdout; `hookSpecificOutput.permissionDecision` is an accepted second spelling | both spellings, exit 0 |
| Context for the model | `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": ...}}` | the same |
| Non-zero exit | fails open and drops `additionalContext` | the core exits 0 except for the Claude and Codex block |

The W0 harness also wrote its Grok hook file in this shape, and those hooks fired in the live run (W0_FINDINGS.md, finding 1). B1 is closed. No code change follows from it.

## Part 2: the gap, and the rule that closes it

The same page lists Grok's tools. `Edit`, `Write` and `MultiEdit` map to `search_replace`; the client-side names are `StrReplace`, `Write` and `EditNotebook`; the daemon route names a file tool `search_replace` or `write`; `hashline_edit` is the other edit tool. It says `StrReplace` and `Write` name the file in `path`, `EditNotebook` names it in `target_notebook`, and "A hook that reads `tool_input.file_path` or `tool_input.content` reads nothing for these tools."

W09's core hands the guard only what `tool_edit_paths` returns, which reads `file_path` and `notebook_path`. For a Grok file edit it would hand the guard nothing, so the hard block could not fire. Grok's one tool in W09's table is `run_terminal_command`, and a shell command only warns (C17). W0 did not capture a Grok file edit: Grok made its test edit through the shell (W0_FINDINGS.md, finding 2).

W09 gains two rules, read alongside its packet and Amendment 03:

- **T11** For runner `grok`, these tool names are file edits: `search_replace`, `hashline_edit`, `write`, `StrReplace`, `Write`, `EditNotebook`. This is an exception to T04 ("tool tables from the W0 fixtures only"): the names come from the saved Grok page, not from a captured payload.
- **T12** For those tools, every top-level string value of the tool input whose key names a file, a path or a notebook (the key, lower-cased, contains `file`, `path` or `notebook`) is an edit path, together with whatever `tool_edit_paths` returns. Each goes to `surface_guard_block` separately and any one block blocks the call (T08, T09 unchanged). Values under other keys, such as the text being written, never go to the guard.

The key rule is broader than the two keys the page names (`path`, `target_notebook`) because the page does not give the key for `search_replace` on the default toolset. That key is UNKNOWN.

What this does not do: it adds no rule for Claude Code or Codex, it does not change the guard, and it does not make a Grok read tool a file edit.

## Evidence class, and what stays open

T11 and T12 rest on a saved documentation page, not on a live capture. The live retries for every runner are spent (W0). So:

- NOT_RUN: a live Grok session editing a red-lane file through `search_replace`, `hashline_edit` or `write`. It is listed for J04.
- UNKNOWN: the input key Grok's default-toolset `search_replace` uses for the file.
- If a live check shows another key or tool name, the fix is in W09's translator table and one test.

## How it is made

W09's child makes the change in its one correction round (A01), with one lint fix: an unused import at `tests/unit/runner_memory_2b/test_runner_hooks.py:24` (flake8 F401). W09's write surface, allowances and route are unchanged. The issued packet files keep their hashes.

## Counters at the hand-back

W09 child, first attempt: 699,534 ms, 223,908 subagent tokens, 48 tool uses, advisor calls 0 (self-reported). Caps: 120 min, 1,500,000 tokens, 250 tool uses.
