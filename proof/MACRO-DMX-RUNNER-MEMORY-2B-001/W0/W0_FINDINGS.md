# W0 findings — MACRO-DMX-RUNNER-MEMORY-2B-001

**Status**: `NEEDS_SUPERVISOR`. Authority NONE. Audit NOT_RUN (held for J04). Captured 2026-11-10 UTC. Machine-readable detail: `W0_FINDINGS.json`. W0 classes runners and designs nothing; the plan changes below are for the operator at J01.

## Class per runner

| Runner | Class | Marker in MCP child | Live session | Keychain read from MCP child |
|---|---|---|---|---|
| Claude | marker | `CLAUDECODE` (plain terminal) | PASS | PASS |
| Codex | own-file | none: env is scrubbed | PASS | PASS |
| Grok | marker | `GROK_SESSION_ID` (3 contexts) | PASS | PASS |
| Command Code | marker | `COMMANDCODE_SCRATCHPAD` (3 contexts) | NOT_RUN: not logged in, then no credits on retry | PASS |
| Copilot | marker | `COPILOT_AGENT_SESSION_ID` (3 contexts, and live) | PASS on retry for MCP; FAIL for hooks (none fired) | PASS |
| OpenCode | blocked | `OPENCODE`, `OPENCODE_PID` | FAIL: stopped under L11 | PASS |
| AGY | blocked | NOT_RUN | NOT_RUN: excluded | NOT_RUN |

"Blocked" for OpenCode and AGY is about isolation and evidence, not a proven identity gap. Keychain result everywhere it ran: absent lookup exit 44, read exit 0, 24 bytes, no prompt reported.

## What the build tasks must change

1. **The deny convention is not shared.** One JSON reply (`decision: deny` plus `hookSpecificOutput.permissionDecision: deny`, exit 0) blocked the edit in Grok only. In Claude and Codex the hook logged its deny, the tool ran anyway, and `blocked.txt` was written. On the one retry (2026-11-11), exit 2 with the reason on stderr blocked the edit in both: no `PostToolUse` fired and `blocked.txt` stayed unchanged. So Task 9 needs exit 2 for Claude and Codex and the JSON reply for Grok. Whether a JSON-only deny at exit 0 can block in Claude or Codex is unknown. The tracked `PreToolUse.blocked` fixtures for Claude and Codex are from the first attempt; the retry payloads were not turned into fixtures.
2. **No runner edited through a `file_path` field.** Claude used `Bash`, Grok `run_terminal_command`, Codex `apply_patch` with the path inside the patch text. A guard that reads `tool_input.file_path` would have seen none of these edits. (Plan Review Focus item 5, Task 9.)
3. **MCP tool names differ per runner**: `mcp__w0-probe__probe_ping` (Claude), `mcp__w0_probe__probe_ping` (Codex, hyphen became underscore), `w0-probe__probe_ping` (Grok, no prefix).
4. **`CLAUDE*` is not a Claude marker.** The operator's shell exports `CLAUDE_CMD` and `CLAUDE_CODE_OAUTH_TOKEN` (names only were recorded) to every runner, and anything started from Claude Code inherits 33 `CLAUDE*` names. Task 4's truth table must name exact variables, and must expect two markers in nested runs.
5. **Codex has no marker at all**, so the launcher cannot tell Codex by env. It can only be told by its own config file.
6. **Grok's switch leaves `.mcp.json` loaded** (W0A). A Claude bridge entry there is still read by Grok. Task 8 assumed one switch.
7. **OpenCode cannot be isolated per project for sessions**: `opencode run` started home servers that the project file disabled. Its project plugin also logged nothing, so OpenCode has no working hook route yet.
8. **Settings-file env**: reaches MCP children in Claude; does not in Command Code. So a settings file cannot supply Command Code's marker.
9. **AGY has no project MCP file.** Its docs name a global file and plugins only; the design's `.agents/mcp_config.json` was not read (W0A) and a project-local plugin was not picked up. AGY updated itself twice during W0 (1.5.0, 1.5.1, 1.5.2).
10. **Codex fires project `.codex/hooks.json`** when the project is trusted and hook trust is bypassed. Without those flags: NOT_RUN.
11. **Command Code's local-scope slug** looks like the real path, lower-cased, non-alphanumerics replaced by `-`, no leading `-` (seen in its transcript directory; W0A missed the lower-casing).

12. **Copilot's project hooks did not fire in a headless session** (retry, 2026-11-11). The session ran, called the MCP tool and edited both files through one shell call, but `.github/hooks/w0.json` logged no event, so nothing was blocked. Cause unknown; its docs say repository hooks need workspace admission (trust), which the temporary project did not have. Copilot has no proven hook route yet, and its edit also went through a shell call (item 2).

## Not run or unknown

- Command Code's live session: not logged in, then "Insufficient credits" on the retry. No hook payloads beyond `SessionStart`. Copilot: no hook payloads at all.
- A failed tool call (`PostToolUseFailure`) for any runner.
- Claude, Codex nested and app-terminal contexts: Claude has no no-model start that respects isolation, and Codex's interactive start spawned no MCP child within 12 s.
- Claude started from Codex, and any runner started from Grok.
- Whether a startup-failing server hangs Command Code or Copilot.
- Observed model for Claude and Grok (payloads carry none). Codex's payload says `gpt-5.6-luna`.

## Deviations and incidents

- **OpenCode, L11**: its model never called the MCP tool. It ran `which probe_ping` and a search for `probe_ping` over the home directory, which failed on a size error. Nothing blocked it because the plugin did not fire. Session stopped at the 180 s cap. The three docker launches it attempted were refused; no container started.
- **Rehearsal, 2026-11-05**: the supervisor's first rehearsal launched the Docker gateway through `claude mcp list`. W0B stopped; the operator ruled "Isolate first"; the harness was rebuilt with per-run switches and a refusing `docker`.
- **Supervisor read of real configs (C04)**: server names and command words from three runner configs, during diagnosis of that stop. No secret was printed. The ruling later allowed server names.
- **Harness defects found by the run**: the Copilot model guess was unavailable, and the deny reply was wrong for Claude and Codex (item 1). The deny reply was fixed and retried for Claude and Codex (item 1). The Copilot retry ran on the account default model (item 12).
- **Sanitizing**: fixtures keep field names and shapes; ids, session paths, timestamps, home and project paths are placeholders. Scan terms and token patterns: no matches.

## Decisions for the operator at J01

1. Decided 2026-11-11: retry run; exit 2 blocks in Claude and Codex (item 1).
2. Decided 2026-11-11 (operator: "Leave it out"): OpenCode is out of 2B.
3. Decided 2026-11-11 (operator: "Leave it out"): AGY is out of 2B.
4. Decided 2026-11-11 (operator: "Yes, run them"): both retries run and spent. Copilot: MCP and marker proven live, hooks did not fire. Command Code: no credits, still start-only.
5. Decided 2026-11-11 (operator: "Yes, memory only"): Copilot and Command Code stay in 2B with memory identity only; no hook parity for either until a hook route is proven.

Resulting 2B scope: Claude, Codex and Grok with memory identity and hooks; Copilot and Command Code with memory identity only; OpenCode and AGY out. The plan is not yet revised to this scope; that happens with the re-pin after PR 1500 merges.
