# MACRO-DMX-RUNNER-MEMORY-2B-001 — Operator authorization record

**When**: 2026-11-05, in the supervisor session.
**Asked**: "Authorize W0, including the live sessions and the keychain read?"
**Operator's answer**: "Authorize W0"
**Recorded as**: `AUTHORIZE_MACRO_DMX_RUNNER_MEMORY_2B_001_EXECUTION=YES`

The operator answered that question with a button rather than typing the line. The question named the two items the gate singles out, and the same turn described them in full, so this record treats the answer as the gate. If the operator reads it differently, they can say so and W0 stops.

## What it covers

W0A and W0B inside the packet, as `task-packets/MACRO-DMX-RUNNER-MEMORY-2B-001/ISSUANCE.md` lists them:

1. One short live session per runner, on that runner's own account, a few model calls each. Up to six accounts besides Claude: Codex, Grok, AGY, Command Code, OpenCode, Copilot.
2. Inside each runner's MCP child only, two keychain checks: one lookup of an account that does not exist, and one read of the throwaway item (service `dopemux-mcp-probe`, account `probe`). Only exit codes and the byte length are kept.

## What it does not cover

PR 1500's merge, Task 0 (the guard PR), push, PR, signing, the audit route, token issuance, every 2A how-to step, Tasks 3-12.

## Subject

| Item | SHA-256 or commit |
|---|---|
| Plan worktree HEAD at authorization | `de87b5f0c5f5e3d0eb777b1c6ae50e2112ba33f5` |
| Package base | `885f011030184f8db736aaa90f47eb2dc3e61df2` |
| `MACRO_PACKET.json` | `616b847bebc13987a95de176a6b655ebe9a359dfa07ad94048777481c4df1c4e` |
| `WORKSTREAMS/W0A/TASK_PACKET.json` | `609aac2110be92bf06f0610dbf9e9656b771c6b237c4d921802da5eb7c480132` |
| `WORKSTREAMS/W0B/TASK_PACKET.json` | `21de037f1ffc9be45a61ca0b3240e10974d75430d63999b1acc9c72e05f0467a` |
| Design | `27b455c764424d11daa316291c0cbc73bce910dad826d8cd8b3280cc60e82366` |
| Plan | `507bf59a1c2144534406a7b34def005a603cb5196104b51457c18a9793599867` |

The design and plan hashes and the branch's descent from the base were re-checked at authorization: PASS.

Authority NONE. This record constrains execution. It grants nothing beyond the operator's words above.
