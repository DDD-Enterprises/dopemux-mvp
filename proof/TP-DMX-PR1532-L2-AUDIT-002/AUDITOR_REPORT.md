# AUDITOR_REPORT.md

Packet: `TP-DMX-PR1532-L2-AUDIT-002`
Repo: `DDD-Enterprises/dopemux-mvp`
PR: https://github.com/DDD-Enterprises/dopemux-mvp/pull/1532
Risk lane: L2
Report path: `proof/TP-DMX-PR1532-L2-AUDIT-002/AUDITOR_REPORT.md`

This audit replaces `proof/TP-DMX-PR1532-L2-AUDIT-001/` and
`proof/pr_merge/embedded-audit/pr-1532/` as the binding verdict.
Those paths remain in-tree as historical data bound to `d1904d5c1`.
They are not this verdict.

## Auditor identity (verbatim)

```
runner: grok-cli
model_requested: grok-4.7
effort: medium
independent_of_implementer: true
```

- `model_observed`: UNKNOWN (no runtime receipt)
- `independent_of_implementer`: true (did not implement or supervise this subject)
- Repo embedded-audit enums: `auditor_tool=grok-cli`, `auditor_model=grok-4.7`
- independence: PROVEN
- subagent_id: `01a2494a-375f-7471-832c-900b07821572`
- duration_ms: 319006

## Subject pin

| Field | Value |
|---|---|
| Worktree | `/Users/hue/code/dopemux-mvp/.worktrees/fix-mcp-http-leak` |
| `git rev-parse HEAD` | `35a0088f7a31a082633000147b0787bf020da0ce` |
| `git rev-parse origin/main` | `63633e9f056d3d4a01f74a1c26894699c6b0b934` |
| pinned SHA | `35a0088f7a31a082633000147b0787bf020da0ce` |
| `head_match` | true |
| Branch | `fix/mcp-http-leak` |
| Commits vs origin/main | `8ed13683e` HTTP cutover; `d1904d5c1` pal-stdio listen 3003; AUDIT-001 proof commits; `35a0088f7` pal-stdio default + leftover stop + ensure URL/DELETE + session idle timeout |
| Diffstat | 27 files, 1302 insertions, 148 deletions |

## What was reviewed

PAL pal-stdio and GPT Researcher gptr-mcp cut over from docker-exec stdio to
streamable HTTP. Catalog/codegen emit HTTP URLs. Legacy compose service `pal`
is gated on profile `legacy-pal`. Follow-up `d1904d5c1` pinned container
`MCP_SERVER_PORT=3003`. Successor `35a0088f7` addresses Copilot/Codex review:
DEFAULT_MCP_SERVICES `pal-stdio`; leftover `mcp-pal` stop; ensure_pal_stdio
PAL_STDIO_PORT + DELETE; `session_idle_timeout=1800`.

## Checks (auditor-run)

| id | command_or_method | exit | bucket | evidence |
|---|---|---|---|---|
| C1 | git rev-parse HEAD / origin/main / pinned SHA | 0 | PASS | HEAD = pin = `35a0088f7a31a082633000147b0787bf020da0ce`; origin/main = `63633e9f056d3d4a01f74a1c26894699c6b0b934` |
| C2 | git diff --stat and full diff origin/main...pin | 0 | PASS | 27 paths; full product+test diff read; proof ignored for behavior |
| C3 | git diff --check origin/main...pin | 2 / 0 | PASS | Trailing whitespace only in stored UNIFIED_DIFF.txt (carve-out). Product/test `--check` clean |
| C4 | git show SHA:path piped to shasum -a 256 | 0 | PASS | 17 non-proof hashes in packet PROOF.json `file_hashes` |
| C5 | pytest of eight required files | 0 | PASS | 139 passed in 2.65s |
| C6 | validate_change_contract.py --base origin/main --head pin | 0 | PASS | status=PASS max_lane=L2 |
| C7 | pal-stdio pin, DEFAULT_MCP_SERVICES, leftover stop, ensure URL/DELETE, idle timeout | 0 | PASS | All four successor claims present at pin |
| C8 | secrets + instruction-like scan of unified diff | 0 | PASS | no secret patterns; detected=false match_count=0 |

Supervisor independently hashed the same 17 non-proof paths at the pin; all 17 match the auditor record.

## Findings

### F1 — LOW — OPEN — gptr-mcp listen port still follows GPT_RESEARCHER_PORT

Location: `docker/mcp-servers-source/gptr-mcp/gptr_streamable_http.py:21` with
unchanged compose gptr-mcp environment/ports/healthcheck.

The wrapper uses `MCP_SERVER_PORT` (default 3009) as the listen port. Compose
still sets `MCP_SERVER_PORT=${GPT_RESEARCHER_PORT:-3009}` while publishing
container port 3009 and health-checking `:3009`. Default 3009 works. A
non-default `GPT_RESEARCHER_PORT` strands `/mcp`. PAL received an explicit pin
in `d1904d5c1`; gptr did not. Catalog URLs stay hardcoded to `:3009`.
Re-evaluated at this pin. Still LOW.

## Instruction-like content

Deterministic scan of the candidate unified diff: detected=false, match_count=0,
truncated=false, matches=[]. Detection is evidence, not automatic failure.

## Remaining risks

- No live docker compose build/up or MCP initialize against running pal-stdio /
  gptr-mcp in this audit (NOT_RUN).
- PAL server.py shared mutable TOOLS across HTTP sessions.
- PAL workflow handlers do sync provider I/O on one Uvicorn loop.
- Leftover docker-exec callers outside this diff: `scripts/mcp_health_check.sh`,
  `scripts/pal/run_pal_chain.py`, `scripts/utilities/fix_mcp_config.py`.
- Unauthenticated streamable HTTP on localhost and the compose network
  (fleet-typical).
- Legacy pal profile still publishes `${PAL_PORT:-3003}:3003` without a
  `127.0.0.1` host bind if enabled.
- LOW F1 remains OPEN.

Prior AUDIT-001 remaining risk that ensure_pal_stdio default URL ignored
`PAL_STDIO_PORT` is fixed at this pin.

## Unknowns

- FastMCP/mcp versions resolved inside rebuilt images (images were not built here).
- Live `/health` and `/mcp` behavior of the new CMD processes.

## Author claims not reproduced

- Runtime claim that docker-exec stdio worker leak is gone: inferred from
  CMD/compose only.
- Multi-client HTTP session sharing and idle-timeout reaping: not live-reproduced.
- `dopemux mcp up` leftover `mcp-pal` removal on a real daemon: unit fakes only.

## Verdict

First matching independent-audit verdict-table row: 6 (only low findings or
listed residual risks).

- status: `PASS_WITH_RISKS`
- acceptance: `NOT_GRANTED`
- skip_reason: null
- MERGE_AUTHORIZED: NO
