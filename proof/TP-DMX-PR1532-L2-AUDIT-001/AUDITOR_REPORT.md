# AUDITOR_REPORT.md

Packet: `TP-DMX-PR1532-L2-AUDIT-001`
Repo: `DDD-Enterprises/dopemux-mvp`
PR: https://github.com/DDD-Enterprises/dopemux-mvp/pull/1532
Risk lane: L2
Report path: `proof/TP-DMX-PR1532-L2-AUDIT-001/AUDITOR_REPORT.md`

## Auditor identity (verbatim)

```
runner: grok-cli
model_requested: grok-4.7
effort: medium
independent_of_implementer: true
```

- `model_observed`: UNKNOWN (no runtime receipt)
- `independent_of_implementer`: true (fresh worktree-isolated child; did not implement the subject)
- Repo embedded-audit enums: `auditor_tool=grok-cli`, `auditor_model=grok-4.7`

## Subject pin

| Field | Value |
|---|---|
| Worktree | `/Users/hue/code/dopemux-mvp/.worktrees/fix-mcp-http-leak` |
| `git rev-parse HEAD` | `d1904d5c108c52dc4ead2d67ee1cc59af9044578` |
| `git rev-parse origin/main` | `63633e9f056d3d4a01f74a1c26894699c6b0b934` |
| pinned SHA | `d1904d5c108c52dc4ead2d67ee1cc59af9044578` |
| `head_match` | true |
| Branch | `fix/mcp-http-leak` |
| Commits vs origin/main | `8ed13683e` serve PAL/GPTR streamable HTTP; `d1904d5c1` pin pal-stdio listen port 3003 |
| Diffstat | 15 files, 219 insertions, 146 deletions |

## What was reviewed

PAL pal-stdio and GPT Researcher gptr-mcp cut over from docker-exec stdio to streamable HTTP. Catalog/codegen emit HTTP URLs (`http://localhost:3003/mcp`, `http://localhost:3009/mcp`). Legacy `pal` compose service is gated on profile `legacy-pal`. Follow-up commit pins container `MCP_SERVER_PORT=3003` so `PAL_STDIO_PORT` only remaps the host publish.

## Checks (auditor-run)

| id | command_or_method | exit | bucket | evidence |
|---|---|---|---|---|
| C1 | git rev-parse HEAD / origin/main / pinned SHA | 0 | PASS | HEAD = pin = `d1904d5c108c52dc4ead2d67ee1cc59af9044578`; origin/main = `63633e9f056d3d4a01f74a1c26894699c6b0b934` |
| C2 | git diff --stat and full diff origin/main...pin | 0 | PASS | 15 paths; full diff read |
| C3 | git diff --check origin/main...pin | 0 | PASS | empty output |
| C4 | git show SHA:path piped to shasum -a 256 | 0 | PASS | hashes in packet PROOF.json `file_hashes` |
| C5 | pytest of five required files | 0 | PASS | 87 passed in 1.12s |
| C6 | validate_change_contract.py --base origin/main --head pin | 0 | PASS | status=PASS max_lane=L2 |
| C7 | compose pal-stdio port pin | 0 | PASS | `MCP_SERVER_PORT=3003`; host map `127.0.0.1:${PAL_STDIO_PORT:-3003}:3003` |
| C8 | secrets + instruction-like scan of unified diff | 0 | PASS | no secret patterns; detected=false match_count=0 |

Supervisor spot-checked two hashes at the pin: `compose.yml` `0c5fa3cc3bd4794f94365cb2af9686644f466580e1f85e0acf3ab40d745d84cb` and `pal_streamable_http.py` `96bc72096f739d0dc25c2a5a3221702936fb9ed16cc7da5f161034c71f7a152b`. Both match the auditor record.

## Findings

### F1 — LOW — OPEN — gptr-mcp listen port still follows GPT_RESEARCHER_PORT

Location: `docker/mcp-servers-source/gptr-mcp/gptr_streamable_http.py:21` with unchanged compose gptr-mcp environment/ports/healthcheck.

The wrapper uses `MCP_SERVER_PORT` (default 3009) as the listen port. Compose still sets `MCP_SERVER_PORT=${GPT_RESEARCHER_PORT:-3009}` while publishing container port 3009 and health-checking `:3009`. Default 3009 works. A non-default `GPT_RESEARCHER_PORT` strands `/mcp`. PAL received an explicit pin in `d1904d5c1`; gptr did not. Catalog URLs stay hardcoded to `:3009`.

## Instruction-like content

Deterministic scan of the candidate unified diff: detected=false, match_count=0, truncated=false.

## Remaining risks

- No live docker compose build/up or MCP initialize against running pal-stdio / gptr-mcp in this audit.
- Leftover docker-exec callers outside the 15-file diff: `scripts/mcp_health_check.sh`, `scripts/pal/run_pal_chain.py`, `scripts/utilities/fix_mcp_config.py`.
- `scripts/ensure_pal_stdio.sh` default PAL_URL is `http://127.0.0.1:3003/mcp` and does not follow `PAL_STDIO_PORT` (override `PAL_STDIO_URL`).
- Legacy pal profile still publishes `${PAL_PORT:-3003}:3003` without a `127.0.0.1` host bind if enabled.
- Unauthenticated streamable HTTP on localhost and the compose network (fleet-typical).

## Unknowns

- FastMCP/mcp versions resolved inside rebuilt images (images were not built here).
- Live `/health` and `/mcp` behavior of the new CMD processes.

## Author claims not reproduced

- Runtime claim that docker-exec stdio worker leak is gone: inferred from CMD/compose only.
- Multi-client HTTP session sharing: not live-reproduced.

## Verdict

First matching independent-audit verdict-table row: 6 (only low findings or listed residual risks).

- status: `PASS_WITH_RISKS`
- acceptance: `NOT_GRANTED`
- skip_reason: null
