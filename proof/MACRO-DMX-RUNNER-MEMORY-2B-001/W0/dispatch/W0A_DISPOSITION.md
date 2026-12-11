# W0A team-lead disposition

**Workstream**: `TP-DMX-RUNNERMEM2B-W0A-PROBE-KIT-001`. Child status claimed: `READY_FOR_AUDIT`.
**Team lead's call**: committed as W0A's one commit. This is not an acceptance verdict. Authority NONE; the audit is NOT_RUN and held for J04.

## Route and caps (runtime receipts)

| Item | Requested | Observed | Cap |
|---|---|---|---|
| Model | `claude-sonnet-5-5` (selector `sonnet`) | `claude-sonnet-5-5` (transcript `message.model`, one value across 52 messages) | |
| Effort | UNKNOWN | UNKNOWN | |
| Tokens | | 208,290 (harness) | 600,000 |
| Tool uses | | 66 (harness; the child estimated about 80) | 150 |
| Duration | | 1,258,942 ms, about 21 min | 60 min |
| `advisor` calls | 0 | 0 (no `advisor` or `Agent` tool use in the transcript) | 0 |
| Attempts | | 1 | 2 |

## Team lead's re-verification

| Check | Result |
|---|---|
| Read the diff: probe, test, script, findings | Done, in full |
| `test_probe_filter.py`, packet command | PASS, 30 passed |
| Mutation control: empty denylist | Caught, 9 failed |
| Mutation control: keychain bytes put in the record | Caught, 2 failed |
| Mutation removing the stub seam | NOT_RUN on purpose: it would have reached the real keychain |
| Findings schema, base, seven runner keys, W0B fields absent | PASS |
| Public-repo scans: git email, identity terms, token patterns, `/Users/` | PASS, no matches |
| Only the two R07 keychain commands exist in the kit | PASS |
| `run_config_probes.sh`, independent re-run | PASS, exit 0, 49 `RESULT` lines, each matching the findings |
| Grok switch leaves `.mcp.json` loaded | Confirmed: `w0-mcpjson` status `none` in all four variants |
| `ct validate-binding` W0A and W0B, `ct validate-macro` | PASS, STATIC_VALID, authority NONE |

Pyright reports two `None` warnings in the probe (lines 198 and 223). Both are false positives: `params` is a dict at those lines. Left as they are.

## Deviations from the packet

1. **R04, one attempted `security` exec, not in the child's report.** While testing its sandbox profile, the child ran `sandbox-exec -f deny.sb /usr/bin/security -h`. The sandbox refused the exec (`Operation not permitted`, exit 71), so the binary never started. `-h` is not a keychain command and no keychain access happened, so the macro's keychain stop condition did not fire. R04 still says the child never runs `security`, and the attempt should have been reported.
2. **R03, real-home reads of installed program files.** R03 allows executing runner binaries and nothing else under the real home. The child also ran `strings` on the AGY and Copilot binaries, searched Command Code's installed `cli.mjs`, and ran `ls ~/.grok` with the output discarded. These commands opened no config, credential or session file. The results chose what to plant; each planted path was then confirmed by observation. The one fact resting only on this read is Command Code's `user < project < local` order, which the findings mark as not observed. The child's report disclosed the reads, then wrongly said its only real-home reads were running binaries and `mise which`.
3. **Side effect outside the temporary directories.** `/tmp/opencode`, an empty directory, was created at 15:27:34Z during W0A. The findings call its origin uncertain; the timestamp places it inside W0A's window. OpenCode reports it as its own temp path. Left in place.
4. **Additions, harmless.** The probe answers MCP `ping`, which R06 does not list. Findings add a `config.q_answers` key and make `precedence` and `stdio_env_expands` objects, which F01 does not spell out. The placeholder is a small script, within the brief's "such as `/usr/bin/true`", and it is what made Q3 observable for Claude and OpenCode.

No stop condition was met. Deviations 1 and 2 are reported to the operator.

## What W0A changes for W0B

- `L07` bans home config edits, and Codex, AGY and Copilot only listed servers from home files. W0B loads the probe per run instead: Claude `--mcp-config`, Codex `-c mcp_servers.*`, Copilot `--additional-mcp-config @file`. Grok, Command Code and OpenCode use project files. AGY has no confirmed route: W0B tries `.agents/mcp_config.json` in a live session; if that fails, its live fields are `NOT_RUN` and the operator is told.
- Live harness scripts stay outside the repository, because `L01` lists W0B's repository writes exactly.

## Plan changes queued for J01

- Task 8 and design 5.3 assume one Grok switch stops Claude's files reaching Grok. `[compat.claude] mcps = false` stops `~/.claude.json` only; project `.mcp.json` stays loaded.
- AGY's project path `.agents/mcp_config.json` is unconfirmed. Its user path `~/.gemini/config/mcp_config.json` is confirmed.
- Copilot and Codex did not list project-level files in an untrusted project. Whether trust changes that is for W0B.
- AGY is 1.5.1, not the 1.5.0 recorded at issuance. The other versions match.
