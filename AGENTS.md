# AGENTS.md

## 1. Purpose

This is durable operator-control guidance for Codex and agent-style work in this repository. Act from repo truth, preserve architecture boundaries, execute scoped repo-changing work end-to-end, and never hide `UNKNOWN`.

Repo truth beats docs. Here, repo truth means observed runtime and source truth: runtime code,
config, compose wiring, tests, and active entrypoints. Active Task Packets control the
current execution slice, allowlists, validation obligations, and stop conditions; they do
not make unsupported runtime behavior claims true.

## 2. Truth Order

When sources conflict, use this order:

1. Active Task Packet for the current work slice, for execution control, allowlists, validation obligations, and repo-changing scope.
2. Runtime code, config, compose wiring, tests, and active entrypoints, for behavior claims and implemented system truth.
3. `TRUTH_*.md` if present, otherwise the tracked `docs/03-reference/truth/*` equivalents.
4. `RULES.md`, `PROJECT.md`, `ARCHITECTURE.md`, `SYSTEM_BOUNDARIES.md`, `PM_PLANE.md`, `SERVICE_CATALOG.md`, and `SYSTEM_*.md` if present, plus tracked equivalents under `docs/03-reference/`.
5. Historical, generated, advisory, exploratory, uploaded, assembled, external, or design docs.

Never let extracted artifacts outrank the runtime they describe. Mark absent or unresolved authority as `UNKNOWN`.
Never let a Task Packet authorize a runtime claim that code, config, tests, compose wiring,
or active entrypoints do not support.

## 3. Default Behavior

### Routine path (already-authorized L0/L1)

- Answer simple questions and do authorized read-only repository inspection directly. Use deterministic checks for L0.
- For genuinely L1, reversible work that can be isolated and has no live effects, use one accountable implementer and one known workspace. Confirm the intended change and affected paths, do setup and implementation, run relevant checks and `git diff --check`, then return one compact result with what passed and what remains. A read-only check does not need a new worktree.
- Do not require a fresh MacroPacket, synthetic child, separate ExecutionBinding, repeated intake, or another approval for routine steps already covered by the user's authorization or an active mandate. Reuse valid evidence. Ask only about an actual scope, ownership, permission, security, spending, or live-effect decision. Keep independent work moving.
- This is a local execution path, not a lane reclassification, waiver, or publication permission. The highest applicable risk classification and any active packet, technical control, or required audit still govern. Do not use the routine path to change contracts, governance, authority, permissions, shared state, CI trust, production, or to retry uncertain effects. Keep any such effect outside the routine slice and route it through the applicable controls.

### Supervised work

Supervised work is L2/L3 work (including a single-owner change), work explicitly assigned to a supervised packet, or work that needs coordinated ownership across dependent or effectful slices. It always runs under a supervisor-issued MacroPacket: use the one already issued, or have the supervisor issue one before any mutation; never move such work to the routine path because no packet exists yet. Preserve any issued requirements. A MacroPacket coordinates two or more genuine workstreams without pooling their permissions; for a single-owner L2/L3 change, implementation and its independent validation are genuine workstreams. Do not invent ceremonial workstreams, and do not invent workstreams to qualify a routine task.

The team lead coordinates legal children and preserves one mutating implementer per workstream. Parallel writers require proven disjoint physical and semantic writes, custody, rollback, and workflow legality. Do not widen scope, borrow another child's authority, waive proof or audit, override Task Orchestrator, or self-certify. Return one aggregate for supervised work, and stop only the affected slice for a real contradiction unless a global stop applies. A packet or binding does not grant merge or activation authority.

## 4. Codex End-to-End Default

Within the Supervisor MacroPacket, ChatGPT/Codex must execute this lifecycle for authorized children:

1. Preflight repo identity, remote, branch, status, and markers from the primary checkout.
2. Read required authority files and call out missing authority as `UNKNOWN`.
3. Use the packet-authorized dedicated worktree, or create a fresh one from the verified base branch when none is designated.
4. Verify the worktree root, remote, branch, markers, clean status, and that execution is not in the primary checkout.
5. Validate the supervisor-issued MacroPacket and its two or more genuine child workstreams. Each child must have its own scoped Task Packet and risk lane L0–L3 per `docs/03-reference/governance/evidence-economy.md`.
6. Validate each Task Packet against `dopetask-canonical-spec.json` when the schema is present; otherwise perform and report a manual schema check.
7. After scope validation and before execution, create and validate the MacroPacket coordinator's Control Tower ExecutionBinding and each executing child's own binding. The coordinator binding cannot authorize child mutation. Exact runner/model/effort belongs to ExecutionBinding, never DCP RouteDecision.
8. Implement only files in each TP allowlist, in commit-sized slices (one mutating implementer per workstream; proven-disjoint legal siblings may run concurrently).
9. After each meaningful slice, run the smallest relevant **deterministic** validation and inspect the diff before continuing. Do **not** run intermediate model audits.
10. Run targeted tests, lint, or type checks where relevant; always run `git diff --check`.
11. Run changed-contract preflight: `python3 scripts/governance/validate_change_contract.py --base origin/main --head HEAD --format text`.
12. Run repo pre-commit hooks if configured and safe. If a hook modifies files, re-run until clean.
13. With required explicit operator authority, commit only allowed files and publish the branch to its authorized PR; authentication alone is not publication authority. Settle CI and reviews before substantive freeze.
14. Freeze the exact substantive content head after review churn settles. For L2/L3: one independent final audit, subject to the packet's audit gate; no intermediate model audits. Later semantic changes invalidate that audit. Proof-only successors do not automatically require re-audit; validate their scope and subject binding deterministically.
15. Emit child proof and one aggregate return preserving every child's status and subject. Remove a dedicated worktree only when authorized custody, retention, and cleanup obligations permit it.

For supervised work, the supervisor issues the MacroPacket; the team lead cannot
create or dispatch a next canonical MacroPacket without authority. The routine
path in section 3 returns a compact result rather than a new packet.

**Evidence economy:** default model-call budgets are L0=0, L1≤1 implementer, L2/L3=1 implementer + 1 final auditor. See `docs/03-reference/governance/evidence-economy.md`.

**Commands (tests/lint step above):** the Makefile is the canonical runner (uv, frozen lockfile; Python 3.12 via mise, venv at `.venv`). `make test` · `make test-fast` (unit, no coverage) · `make test-integration` · `make lint` (flake8) · `make format` (black + isort) · `make type-check` (mypy). Lint/format/type targets call bare tool names — activate `.venv` or use `.venv/bin/<tool>`. `pytest.ini` overrides pyproject's `[tool.pytest.ini_options]`; markers are strict.

## 5. Task Packet Rules

Before every MacroPacket or child Task Packet, emit `TP_ROUTE` with `runner`, exact
`model`, `effort`, and a one-sentence `why`; use `NONE` or `UNKNOWN` honestly.
See the full format in `.claude/modules/shared/governance-principles.md`.

Task Packets must conform to `dopetask-canonical-spec.json` when that schema is available.

Required root fields:
- `id`
- `project`
- `target`
- `repo_binding`
- `series`
- `commit`
- `pr`
- `steps`

Rules:
- Use no undeclared fields.
- Every step must include `id`, `task`, and non-empty `validation`.
- Packets must be repo-bound, series-bound, commit-sized, and verifiable.
- If `execution.agent = "gemini"`, then `pal_chain.enabled = true`.
- **Risk-laned execution (default):** L0 deterministic checks only; L1 one implementer; L2/L3 one implementer then **one** final independent audit after content head freeze. Do not mandate multi-model stage rituals for L0/L1.
- PAL tools remain available when explicitly invoked. Optional deep chain for high-uncertainty design: `analyze -> planner -> implement` (plus final audit when L2/L3). Do not re-audit unchanged content on proof-only successors.
- Stage-based dev-workflow model routing: see config/ai/model-routing.policy.yaml §AUTHORITY and `docs/03-reference/governance/evidence-economy.md` for cost-first lane budgets.

### Cost-first delegation

Always choose the cheapest adequate qualified model and the lowest sufficient supported reasoning effort. Use deterministic shell, schema, hash, and inventory tools without model calls. Explicit user/Task Packet model, runner, approval, same-route, and no-fallback restrictions prevail; cost policy never relaxes quality or authority gates.

A strong supervisor delegates suitable bounded work with explicit file/responsibility ownership, validation, and stop conditions; it keeps architecture decisions, synthesis, escalation, and finality. Stay within evidence-economy budgets (L0=0; L1≤1 implementer; L2/L3=1 implementer + one final independent auditor); record exceptions. Do not inherit an expensive supervisor by accident: pin model and effort before dispatch. For collaboration forks, use a fresh child or bounded history with explicit model/effort; full-history forks inherit the supervisor and cannot accept those overrides. If the runner cannot delegate or pin a qualified cheaper model, report that blocker instead of silently using the supervisor.

Start eligible lookup/coordination work with GPT-6 Luna (`gpt-6-luna`); use GPT-6.1 Sol (`gpt-6.1-sol`) for qualified implementation/design slices. Claude Sonnet 5.5 (`claude-sonnet-5-5`) is a candidate for adequate coding/audit work; Claude Opus 5.5 (`claude-opus-5-5`) is escalation only. Gemini 3.8 Flash (`gemini-3.8-flash`) is conditional on actual client/account qualification. These are candidates, not a global numeric price ranking; account availability, capability, actual identity, and current cost remain `UNKNOWN` without evidence. Never invent model IDs or infer execution identity from a selector.

Cheap-model failure, insufficient confidence, contract ambiguity, or security/replay risk returns to the supervisor. Record reason, narrow the stronger slice, and bound any retry under the packet/evidence-economy limits. No hidden upgrade, fallback, retry, or provider substitution; stop when binding restrictions prevent escalation. Codex review is advisory only, never the formal embedded auditor; preserve AGENTS.md §9.1.

Codex project `[agents]` defaults and role-level `model` / `model_reasoning_effort` are observed declarations; role pins override defaults and explicit spawn selection. Instructions must still guide each dispatch. Other runners must use their documented per-agent/per-invocation selectors and supported effort controls, verify requested versus actual route, and report unsupported controls. `config/ai/model-routing.policy.yaml` remains advisory, not an automatic enforcer.


## 6. Architecture Boundaries

**Memory Trinity (accepted ADR law, 2026-06-19):** ConPort, dope-memory, and dope-context are distinct canonical planes. Cross-plane projection is allowed; cross-plane canonical overwrite is forbidden. See `docs/90-adr/adr-memory-trinity-authority-and-interaction-model.md` and `.claude/modules/shared/memory-trinity-routing.md`.

- `dopemux`: operator control, CLI, startup, routing, MCP/service coordination.
- `dopetask`: external execution runtime through `scripts/dopetask`; `scripts/taskx` is a compatibility shim.
- PM metadata: Leantime.
- Workflow transitions: task-orchestrator.
- Decisions, progress, and structured context: **ConPort** (Memory Trinity plane 1).
- Historical receipts and chronicle: **dope-memory** (Memory Trinity plane 2).
- Code and docs retrieval: **dope-context** (Memory Trinity plane 3; read-only retrieval, never canonical writer).
- dopecon-bridge routes, proxies, and transports events only; it is not canonical task, workflow, decision, progress, PM, chronicle, or retrieval authority.
- ADHD Engine supports operator state, cognitive-state, recommendations, and hooks only.
- Repo Truth Extractor audits and extracts repo truth only; its outputs are evidence artifacts, not runtime truth.

Agents do not own PM truth. Repo-wide agent runtime authority remains `UNKNOWN` across `services/agents`, `src/dopemux/agent_orchestrator.py`, and `services/task-orchestrator/task_orchestrator/agents` unless a specific runtime path is verified.

## 7. RTE Safety Invariants

For Repo Truth Extractor work, agents must preserve the merged authority-order model and these safety rules:

- Runtime/source truth governs behavior claims. Do not claim RTE behavior unless code, config, tests, compose wiring, active entrypoints, or representative artifacts support it. Task Packets scope execution; they do not authorize unsupported runtime claims.
- Missing source, missing artifacts, missing provider evidence, and absent audit bundles remain `UNKNOWN`. Do not convert `UNKNOWN` into recommendations, findings, implementation claims, or proof.
- Generated audit packs, valuation matrices, Deep Research baselines, extracted truth packs, and external docs are advisory unless runtime/source truth supports them.
- Do not run provider calls, live extraction, live preflight, network/provider validation, or account-specific checks without explicit Task Packet authorization and direct evidence.
- Treat `DPMX_LIVE_OK` and pre-live validation as live-execution boundaries. Do not bypass consent gates or turn blocked runs into permissive behavior.
- Do not include secrets, local credentials, raw tokens, private keys, `.env` values, unredacted provider metadata, or sensitive provider output samples in proof or output.
- Repo Truth Extractor is extraction/audit runtime only. It is not PM authority, memory authority, retrieval authority, provider authority, or replacement source truth.
- Keep follow-on RTE UX packets separated: CLI tone cleanup, validator error-shape cleanup, run-help progressive disclosure, accepted-later work, and deferred items are separate work.

## 8. Local Instruction Surfaces

- `AGENTS.md` is the durable repo guidance for Codex and agent-style repo work.
- `config/instructions/agents.instructions.md` is observed as GitHub Copilot custom-agent file authoring guidance with `applyTo: '**/*.agent.md'`; this file is not proven to govern Codex runtime behavior.
- `.github/copilot-instructions.md` is Copilot-specific guidance and should not be treated as Codex runtime authority without separate evidence.
- `.claude/personas/*.agent.md` files are persona or agent definitions, not proof of a single repo-wide agent runtime authority.
- `plugins/dopemux-*` are Claude Code mods (status line, bands, slash commands). They are Claude-Code-runtime only and Codex does not load them; none has an interactive live run recorded. Reference: `docs/04-explanation/claude-code-mods.md`. Agent handling rules: `.claude/modules/shared/plugin-integration.md`, section "Repo-local mods".

## 9. Proof and Finality

Never say complete or done without evidence. Final confidence must be `VERIFIED`.

The team lead cannot self-certify acceptance. Aggregate returns preserve child states
and have authority `NONE`; they do not mint global `PASS`, `READY`, or `DONE`.
Never merge, mark ready, close, force-push, rewrite history, alter credentials or
permissions, activate, publish, migrate, mutate production, or accept security residual
risk without the required explicit operator authority. Autonomous next-MacroPacket
dispatch remains separately gated.

Use the compact result in section 3 for routine local work. Preserve the checks
required by the actual delivery route; a routine result is not a readiness or merge verdict.

For supervised repo-changing work, proof must include:
- TP path and ID
- worktree path
- branch
- repo identity result
- slices completed
- files changed
- validations with exit codes
- codereview status
- precommit status
- commit SHA
- PR URL or exact blocker
- residual risks
- `UNKNOWN`s
- cleanup status

Supervised repo-changing work without this proof is incomplete. Routine work is incomplete without its section 3 checks and compact result.

### 9.1 Embedded Audit

Governance, process, schema, prompt, proof, and authority-boundary packets require an embedded audit before final readiness — see `docs/ops/embedded-audit.md`. `SKIPPED`, `FAIL`, `NEEDS_SUPERVISOR`, malformed/stale proof, or head mismatch blocks readiness.

- Claude Code CLI (Sonnet, then Opus) is a valid Tier-1 auditor route; Codex is forbidden as a formal auditor.
- A Claude Code session may run the audit locally against the diff and author the proof — see the runbook's "Local Claude Code / CLI route (pre-PR)". Precedent: `proof/TP-DCP-MCP-RO-0008`.
- Proof: `proof/<PACKET_ID>/PROOF.json` (`embedded_audit` per `schemas/proof/embedded_audit.schema.json`) + `AUDITOR_REPORT.md` + `review_bundle/`; validate with `scripts/audit/validate_audit_proof.py`.
- A pre-PR local audit leaves the PR-scoped `pr-steward gate --audit-proof` `NOT_RUN` (1-hour TTL + PR-head match); regenerate and re-pin the proof to the PR head before the FINALIZATION gate.
- A signed local proof binds a PR to its audited head, and `main` requires up-to-date branches, so merging `main` into a signed PR fails the proof-only closure. Plan merge order and re-audits with `docs/92-runbooks/signed-proof-merge-order.md`; never use `--admin` or `--auto` without explicit operator authority.

## 10. Known Dangers

- `dopecon-bridge` exposes broad surfaces that can look authoritative, but it is only bridge/proxy/event transport.
- Task-orchestrator runtime authority is conflicted across `app/main.py`, `task_orchestrator/app.py`, and Docker wiring.
- Memory-related surfaces overlap across `dope_memory_main.py`, `main.py`, and `mcp/server.py`.
- Agent responsibilities are duplicated across multiple families, and agent authority is `UNKNOWN`.
- `scripts/dopetask` is the observed runtime, but operator naming still drifts through TaskX language.
- MCP and proxy config surfaces are inconsistent in places, including stale port assumptions and missing launch targets.

## 10a. Claude-Code Doctrine Alignment

This file is the Codex-facing authority. The Claude-Code-facing companion is `.claude/claude.md`, which embeds a brief governance section and links to the full canonical module at `.claude/modules/shared/governance-principles.md`.

The canonical module elaborates the same Truth Order (§2), proof-and-finality regime (§9), and architecture-boundary discipline (§6) for Claude-Code sessions. It additionally covers:

- inspect-before-edit, minimal correct change, deterministic-systems-first
- canonical writer rules and contract-sensitive surfaces specific to this repo
- validation policy with explicit `PASS / FAIL / NOT_RUN` buckets
- confidence states and communication style
- required final response structure for every substantial response

PAL workflow chain rules remain owned by §5 of this file. The canonical module references §5 — it does not duplicate the chains. If chain rules change, update §5 only; the module link will continue to resolve.

When updating doctrine, keep these four files in sync:

- `AGENTS.md` (this file) — Codex authority, Task Packet rules, PAL chains, proof bundle requirements
- `.claude/PROJECT_INSTRUCTIONS.md` — supervisor hierarchy and project governance
- `.claude/claude.md` — Claude-Code-facing summary + non-negotiables checklist
- `.claude/modules/shared/governance-principles.md` — full canonical doctrine, referenced by both

## 11. OpenCode Auto-Load Behavior (2026-06)

OpenCode does **not** behave like Claude Code regarding instruction files.

**What OpenCode automatically reads:**
- `AGENTS.md` in the project root
- `~/.config/opencode/AGENTS.md` (global)
- Files listed in the `"instructions"` array inside `opencode.json` or `opencode.jsonc`

**What OpenCode does NOT automatically read:**
- `CLAUDE.md` (unless explicitly listed in `"instructions"`)
- Arbitrary files under `~/.claude/` (e.g. `~/.claude/PAL_OPENCODE_GUIDE.md`)
- `CLAUDE.local.md` or similar Claude-specific files

**Rule for this repo:**
- All OpenCode-specific guidance (including PAL tool usage rules) must be placed in one of:
  - `AGENTS.md`
  - A file referenced via `"instructions"` in `opencode.jsonc`
- Never rely on `~/.claude/*.md` files being loaded by OpenCode.

## 12. MCP Setup, Transport, and Debug Rules

### 12.1 Canonical Transport Architecture

Do not change transport types without reading the server source.  The mapping is:

| Server | `type` in .mcp.json | Protocol | Endpoint |
|---|---|---|---|
| `conport` | `sse` | Server-Sent Events | `GET /sse` |
| `dope-memory` | `http` | Streamable HTTP (FastMCP `http_app()`) | `POST /mcp` |
| `task-orchestrator` | `http` | Streamable HTTP (Ktor) | `POST /mcp` |
| `pal`, `serena`, `dope-context` | `http` | Streamable HTTP | `POST /mcp` |
| `desktop-commander` | `sse` | Server-Sent Events | `GET /sse` |

In a dopemux-rendered `.mcp.json`, `conport`, `dope-memory` and `task-orchestrator` are
stdio launcher entries (`${DOPEMUX_BIN:-dopemux} mcp launch <name>`); the table above gives
the transport of the sidecar behind the launcher's proxy, which is unchanged. Other servers
keep URL entries of the listed type.

**Critical invariant**: A `406 Not Acceptable: Client must accept text/event-stream`
response to a `GET /mcp` is **correct server behaviour** for a Streamable HTTP
endpoint.  It is NOT evidence that the server is SSE.  The fix is to use `POST`
with a JSON-RPC body — not to change `"type"` to `"sse"`.

### 12.2 Port Allocation Invariants

`dopemux mcp init` computes per-worktree port offsets via:
```
port = default_port_base + sha1(workspace_path)[:4] % 100
```

**Invariants enforced by `_allocate_ports`** (as of 2026-07-06):
- `wrapper-singleton` services (`management_model: wrapper-singleton`, e.g.
  `task-orchestrator`) always use `default_port_base` directly — **no hash offset**.
- All singleton catalog ports are pre-seeded in the collision map so a per-worktree
  hash cannot silently land on a singleton-reserved port.
- Collision detection raises an error before writing any config.

### 12.3 Setting Up MCP in a New Repo

```bash
# once per host (the dopemux on PATH must be an editable install of this checkout)
uv tool install --editable <dopemux-mvp checkout>

# once per new project (any cwd; --repo names the target)
dopemux mcp init --repo ~/code/target-repo    # git repo; provisions the ConPort tenant,
                                              # pre-builds images, writes .mcp.json
```

Nothing is typed per worktree and nothing is sourced: commit `.mcp.json`, and each session's
launchers (`dopemux mcp launch <name>`) find or start that worktree's sidecars. Identity comes
from git only; ambient `DOPEMUX_*` / `TASK_ORCHESTRATOR_*` variables are ignored unless a
command is given `--trust-env`. `.envrc.dopemux-mcp` is still written but is informational
only (do not commit it); ConPort credentials live in
`~/.dopemux/mcp/projects/<project_id>/secrets.env`. `DOPEMUX_BIN` overrides the binary a
launcher entry runs. `dopemux mcp switch-project` moves the single task-orchestrator
(`:7890`) to the current project; `dopemux mcp reap` (dry run by default, `--apply` to act)
removes sidecars of removed or idle worktrees. Images are one per service and Dockerfile
version (`dopemux-<service>:<key>`), shared by every worktree and project that runs the same
dopemux checkout (one key per checkout path and Dockerfile version): only the first launch per
checkout and Dockerfile version builds (`LAUNCH_IMAGE_BUILDING`, then `/mcp reconnect all`);
later worktrees reuse them.

`dopemux mcp init|start|launch` find the product `compose.yml` via `DOPEMUX_MVP_ROOT`
(or `DOPEMUX_PRODUCT_ROOT`), else the module's parent directories
(`src/dopemux/mcp/docker_runtime.py` `product_root()`). A `dopemux` installed outside the
checkout (e.g. `~/.dopemux/venv`) has no such ancestor: `export DOPEMUX_MVP_ROOT=<dopemux-mvp checkout>`
first, or `start` fails with `PRODUCT_ROOT_UNKNOWN`. Harmless for the repo `.venv` CLI.

M1 limits: mid-session `EnterWorktree` needs `/mcp reconnect all`; one orchestrator per host;
branches that predate the launcher keep URL entries; Codex is not rendered.

For full guidance including refusal codes, restarts, kill switches and manual (non-dopemux)
setup: → `docs/02-how-to/mcp-setup-other-repos.md`

### 12.4 MCP Debug Sequence

When MCP servers fail to connect, follow this sequence in order:

1. **Run the launcher by hand**: `cd <checkout> && dopemux mcp launch <name>` prints the
   `CODE: remedy` line that `claude mcp list` hides behind `CONNECTION_CLOSED`.

2. **Run doctor**: `dopemux mcp doctor [--repo <path>]` — checks the `dopemux` on PATH,
   identity, ConPort tenant source, catalog transports and port ownership.

3. **Probe with correct transport** (read the sidecar ports from `dopemux mcp status --repo . --json`;
   `$DOPE_MEMORY_PORT` and `$CONPORT_MCP_PORT` below stand for them, nothing exports them for you):
   ```bash
   # Streamable HTTP (dope-memory, task-orchestrator, pal, serena):
   curl -X POST http://localhost:$DOPE_MEMORY_PORT/mcp \
     -H "Content-Type: application/json" \
     -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"0.1"}}}'

   # SSE (conport):
   curl -N -s http://localhost:$CONPORT_MCP_PORT/sse -H "Accept: text/event-stream"
   ```

4. **Tail container logs** during connection attempt:
   ```bash
   # Names are instance-scoped: dopemux-<project>-<id>-dope-memory, task-orchestrator-<workspace_id>
   docker ps --format '{{.Names}}' | grep -E 'dope-memory|task-orchestrator'
   docker logs -f <name> 2>&1 | grep -i "mcp\|error"
   ```

5. **Run health report**: `./mcp_server_health_report.sh`

6. **Check for port collisions**: If `dopemux mcp init` raises a collision error,
   adjust `default_port_base` in `mcp_catalog.yaml` to create more spacing, or
   use a workspace path with a different hash.

**Reference docs**:
- `docs/02-how-to/mcp-transport-and-port-bugs.md` — bug record + correct analysis
- `docs/02-how-to/mcp-setup-other-repos.md` — human user guide for other repos
- `docs/02-how-to/mcp-troubleshooting.md` — container-level troubleshooting

### 12.5 Generated MCP surfaces and implicit use

`mcp_catalog.yaml` (v2 fields: `agents`, `tools`, `admin_tools`, `aux_surfaces`,
`managed`) is the single source of truth for the MCP fleet (ADR-MCPINT-001). Generated
from it — and never hand-edited: the worktree `.mcp.json`, the global singleton fragment
(`sync-globals`), the `opencode.jsonc` managed `mcp` block, and the `.codex/config.toml`
managed `mcp_servers` region. `mcp-proxy-config.copilot.yaml` no longer exists (removed in
Wave 2B, W06): Copilot's memory entries go in its user file `~/.copilot/mcp-config.json`,
written by `dopemux mcp generate --global --runner copilot --apply` (dry run without
`--apply`; gated like every runner's memory entries). Parity gates in
`tests/arch/test_mcp_fleet_catalog_contract.py` fail CI on drift; exposure changes are
catalog `agents:` edits followed by `dopemux mcp generate --apply`.

`agents:` matrix semantics — `full`: direct config now (for `conport` and `dope-memory` on
`codex`, the in-repo `.codex/config.toml` write is behind the memory gate in section 12.7).
`full-sequenced`: preview only; no in-repo Codex config is written for these rows
(task-orchestrator, serena, dope-context, gpt-researcher, pal-stdio). The task-orchestrator
row still waits for task-orchestrator `actor_authentication.enabled`, which moves to Wave 2C
(not built). `--allow-sequenced` was removed and always errors. `read-plane`: reads via the dcp-readonly-facade
plus read-safe direct singletons. `facade`: remote facade per ADR-DCP-MCP-RO-0009. `none`:
no agent surface. The facade is the only cross-plane read projection for non-attributed
agents (ADR-MCPINT-002). Implicit context is Claude-only, entering through exactly one
channel: `native_hooks.py` SessionStart — four bounded blocks, ~3KB, fail-open
(ADR-MCPINT-003). Tool names come only from `mcp_tool_surfaces.json` (refresh:
`dopemux mcp snapshot-tools`). Workflow sequences: `docs/03-reference/mcp/workflows.yaml`;
full guide: `docs/02-how-to/mcp-integration-guide.md`.

### 12.6 Sharing classes & lifecycle (multi-instance fleet design)

Governing design: `claudedocs/mcp-fleet-multi-instance-design-2026-07-28.md` (**ACCEPTED with supervisor
rulings 2026-07-28** — §10 decisions are resolved). Do not restate the full design here — link to it. Compact
sharing-class table (interim class today → end-state, with the gate packet that flips it):

| Server(s) | Class today | End-state | Gate |
|---|---|---|---|
| `postgres-age`, `redis-primary`, `qdrant`, `dope-context`, `litellm`, `gpt-researcher`, `exa`, `desktop-commander`, `leantime-bridge`, `dopecon-bridge`/`decision-graph-bridge` | host-singleton | host-singleton | — (already correct) |
| `redis-events` | **OBSERVED: host-singleton — UNSAFE/noncompliant for multi-project** (one global container, fixed `dopemux` compose project, no stream isolation; dope-memory promotes events into canonical work_log via a global consumer group = live contamination path). REQUIRED immediate target: **project-scoped** (supervisor §10.4) — ruling changes the authorized target, not the running container | host-singleton only after cross-project isolation is proven | P-21 (**P0**: prefix streams + consumer groups, enforce event-envelope identity) — no P-21 work has landed yet |
| `pal` — `mcp-pal` HTTP, `mcp-pal-stdio` | active compose surfaces, pending retirement | retired | M5, blocked on M4/P-07 |
| `pal` — `pal-mcp-server` (off-compose today) | host-singleton, needs adoption | host-singleton, managed | P-07 (`adopt`) |
| `serena` | single container bound to the dopemux-mvp workspace (`compose.yml` mounts `${DOPEMUX_WORKSPACE_ROOT:-.}:/workspace`; not created per worktree) | host-singleton | P-20 (multi-workspace wrapper deployment) |
| `conport` | worktree-scoped | **project-scoped** (supervisor §10.3 — storage-level project wall; never host-singleton) | ConPort CRS v2 rewritten around a fixed project tenant (P-18) |
| `dope-memory` | worktree-scoped | host-singleton | DMX-MEMSPINE-IDENTITY-005 |
| `task-orchestrator` — Kotlin jar (:7890) | host-singleton, single active project (`switch-project` = transitional only) | **project-scoped leased-port instances** (supervisor §10.1; `multi_project_singleton` NOT authorized) | P-24 (new ADR + implementation) |
| `task-orchestrator` — Python compose svc (:8000) | running under current (colliding) name | **renamed** (candidate `dopemux-workflow-api`), behavior preserved — NOT retired (supervisor §10.2) | rewritten M11 (consumer sweep → bounded rename packet) |

Canonical command surface (`dopemux mcp <verb>`):

| Command | Status |
|---|---|
| `init` (`--repo`), `start`, `stop`, `doctor`, `launch`, `switch-project`, `reap`, `repair-config`, `status`, `restart`, `ensure`, `add`, `remove`, `list`, `logs`, `up`, `down`, `start-all`, `generate`, `sync-globals`, `snapshot-tools` | **IMPLEMENTED** — verbs registered in `src/dopemux/commands/mcp_commands.py`; `dopemux mcp --help` is authoritative. `launch <name>` is what `.mcp.json` entries run (MCP clients start it); `switch-project` is the transitional move of the single task-orchestrator (`:7890`); `reap` is dry-run by default (`--apply` acts, `--json` for machines) |
| `fleet`, `profile`, `leases`, `registry`, `control-plane` | **IMPLEMENTED** (command groups) |
| `reconcile` | **PARTIAL** — no top-level `mcp reconcile`; exists only as `mcp leases reconcile`, `mcp registry reconcile` and `mcp control-plane reconcile` |
| `adopt`, `migrate` | **PLANNED** — designed in §7 of the governing design, not yet implemented. Do not invoke or instruct a user to invoke these; they do not exist in the current CLI. |

Never start fleet services outside `dopemux mcp` (compose/docker-run/shell wrappers are being removed under
design packet P-22). While ConPort/dope-memory remain worktree-scoped, N worktrees cost 2N containers
(conport, dope-memory; serena is one container bound to dopemux-mvp) —
this is expected, not a bug, until the gates above land. Sidecars of removed or idle worktrees are reaped (`dopemux mcp reap`, §12.3).

### 12.7 Runner memory identity (Wave 2A)

Operator steps with rollbacks: `docs/02-how-to/runner-memory-identity.md`. Design:
`docs/91-rfc/rfc-2026-10-30-runner-memory-parity-2a.md` (revision 2). ADR-MCPINT-002
amendment: `docs/90-adr/adr-mcpint-002-amendment-runner-identity.md` (**proposed**, not accepted).

**Built (committed on `feat/runner-memory-2a`; none of it observed live):**
- dope-memory and ConPort fill an omitted `workspace_id` (and `instance_id` where the row
  carries one) from their own binding and reject a supplied workspace that is not theirs, in
  every auth mode (`AMENDMENT_04.md`), and take an auth mode `off|log|enforce`
  (`DOPE_MEMORY_AUTH_MODE`, `CONPORT_AUTH_MODE`; sidecar default `log`,
  `src/dopemux/mcp/docker_runtime.py`). A valid token stores the verified principal; any other
  write is stored `unverified` and counted.
- `dopemux auth issue|rotate|revoke|list <principal>` keeps tokens in the macOS keychain and
  SHA-256 hashes in `~/.config/dopemux/auth/` (writes are dry runs without `--apply`).
- `dopemux.mcp.http_stdio_bridge --server dope-memory|conport --principal <p>` sends the
  token and fills the repo ids; it fails closed without a token or envrc.
- `dopemux mcp generate --agent-matrix --apply --output-dir <dir>` writes the managed
  `conport`/`dope-memory` region of `.codex/config.toml` only when both servers report
  `auth_mode` `log` or `enforce`, `identity_required_writes` true (ConPort also
  `auth_principal_column` `ok`) and a `runner:codex` keychain token exists. Otherwise it
  writes the preview and names the failed checks. In `log` mode Codex's writes are verified as
  `runner:codex`; tokenless writers are still accepted and recorded `unverified`.
- Both memory images must be rebuilt (they now `COPY auth_identity.py`; ADR-227 Amendment 1).
- Health evidence: each server's `/health` shows `auth_mode`, `identity_required_writes`,
  `auth_hash_file`, `auth_unverified_calls` (ConPort also `auth_principal_column`).

**Not built — do not claim or instruct as available:**
- `enforce` mode in 2A. Blocked by container callers with no keychain, unknown container ids,
  the bridge progress route dropping `instance_id`, Claude Code on direct HTTP (until 2B, and
  after it in repos without the launcher), and other writers (`services/task-orchestrator`, `pm/adapters/conport.py`,
  `services/dope-memory/mcp_stdio_adapter.py`).
- Reporting of unverified writers by the plain `dopemux mcp doctor` (use `/health`, or
  `dopemux mcp doctor --runners` from Wave 2B).
- Claude Code on the bridge: not in 2A; Wave 2B switches it on (below).
- The task orchestrator (token auth and the `actor_authentication.enabled` precondition,
  Wave 2C).
- A live Codex run: step 10 of the how-to is `NOT_RUN`.

**Wave 2B (committed on `feat/runner-memory-2b-r2`, not merged, none observed live):**
per-runner steps are in `docs/02-how-to/runner-memory-other-runners.md`.
- `src/dopemux/auth/runners.py` holds the runner table. Grok, Command Code and Copilot get
  `runner:grok`, `runner:commandcode` and `runner:copilot`, told apart by the environment
  markers `GROK_SESSION_ID`, `COMMANDCODE_SCRATCHPAD` and `COPILOT_AGENT_SESSION_ID`. Codex
  has no marker and uses its own file with `--principal`.
- `dopemux mcp generate --runner grok` (with `--agent-matrix --apply --output-dir`) and
  `dopemux mcp generate --global --runner grok|commandcode|copilot [--apply]` write the
  memory entries behind one per-runner gate: both servers report `auth_mode` `log` or
  `enforce`, identity-required writes and `auth_hash_file` `ok` (ConPort also
  `auth_principal_column` `ok`), a keychain token exists, and the runner is not `blocked`.
- `dopemux mcp doctor --runners` reads each runner's installed memory config and each
  server's `/health` auth state, read-only; it does not check Docker or the bridge's
  start-up conditions.
- `dopemux runner-hooks run|install` is the shared hook core for Claude Code, Codex and Grok.
  Copilot and Command Code get no hooks in 2B. OpenCode and AGY are out of 2B.
- Claude Code on the bridge: both catalogs set `claude_memory_route: bridge`, so the tracked
  `.mcp.json` runs `conport` and `dope-memory` through the bridge with no `--principal` (the
  bridge reads `CLAUDECODE` and refuses a session that carries two runner markers).
  `dopemux mcp init` renders the same in a checkout that has `scripts/runner/dopemux-run.sh`;
  any other repo keeps the direct `dopemux mcp launch` entries. Claude Code needs a
  `runner:claude` token (`dopemux auth issue runner:claude --apply`); without it, its memory
  servers refuse at start-up. Not observed live.

Respond terse like smart caveman. All technical substance stay. Only fluff die.

Rules:
- Drop: articles (a/an/the), filler (just/really/basically), pleasantries, hedging
- Fragments OK. Short synonyms. Technical terms exact. Code unchanged.
- Pattern: [thing] [action] [reason]. [next step].
- Not: "Sure! I'd be happy to help you with that."
- Yes: "Bug in auth middleware. Fix:"

Switch level: /caveman lite|full|ultra|wenyan
Stop: "stop caveman" or "normal mode"

Auto-Clarity: drop caveman for security warnings, irreversible actions, user confused. Resume after.

Boundaries: code/commits/PRs written normal.

<!-- CONTROL_TOWER_MANAGED_BEGIN -->
## Control Tower Supervisor
For supervised work as defined in section 3, start with the supervisor-issued MacroPacket that section requires. Read `.control-tower/contracts/SUPERVISOR_OPERATING_CONTRACT.md`, `.control-tower/contracts/SUPERVISOR_MACROPACKET_CONTRACT.md`, `.control-tower/contracts/ARCHITECTURE_RETURN_PROTOCOL.md`, and `.control-tower/project.json`. After packet validation and before execution, create and validate the coordinator and child ExecutionBindings (runner/model/effort plus justification). Simple direct answers do not synthesize a binding. Use `.control-tower/bin/ct proof-pack` for upload-ready proof bundles and `.control-tower/bin/ct return-pack` whenever a supervisor/advisor return gate fires. Repository authority and live runtime/GitHub truth outrank this pointer.
<!-- CONTROL_TOWER_MANAGED_END -->

<!-- CONTROL_TOWER_REPO_BEGIN -->
## Control Tower Packet Workflow

This repository-owned section complements the installer-managed pointer above.
Existing repository governance and the authorized Task Packet govern scope and
acceptance; the kit's generic defaults do not override them.

- Run `.control-tower/bin/ct` from the authorized repository/worktree. Confirm
  that checkout has its own installation; do not use another project's state.
- Only for supervised work as defined in section 3, after packet validation and before implementation,
  use `ct bind-record --file` to record the
  runner, model, effort, alternatives and evidence, then `ct validate-binding --file`
  on the emitted path. Prefer deterministic shell work with justified
  `model=NOT_REQUIRED`; otherwise choose the cheapest adequate authorized route
  from current capability and cost evidence. Record unknowns; do not guess prices.
- The routine path in section 3 governs already-authorized unsupervised work.
  Do not create a synthetic Control Tower route. Read the installer-managed
  pointer above as guidance for work that actually requires supervision.
- Honor pinned models, effort, provider restrictions, retry budgets and auditor
  independence. A timeout does not authorize substitution or another attempt.
  Required independent audits remain separate from implementation.
- ExecutionBindings under `.control-tower/state/bindings/` are mutable local state.
  Preserve each consumed decision in the packet's evidence before an authorized
  binding change; `bind-record` overwrites the same subject's local record.
- `ct doctor` and `ct runner-inventory` inspect tools; they do not prove model
  execution, auditor independence, CI success or acceptance. Inspect command
  return codes and preserve `PASS`, `FAIL`, `NOT_RUN` and `UNKNOWN`.
- Use `ct proof-pack` for local proof ZIPs and `ct return-pack` at an applicable
  supervisor return gate. Outputs default to `~/Downloads/PROOF` and
  `~/Downloads/RETURN`. Packaging does not replace canonical proof validation,
  authorize an upload, record acceptance, or grant merge/activation permission.
<!-- CONTROL_TOWER_REPO_END -->

Section 3 determines when a supervisor-issued MacroPacket is needed and how
its genuine child workstreams are governed.
DCP owns policy, classification, context, and route eligibility; Task Orchestrator
owns workflow legality; Universal Router ranks eligible routes; Audit Broker owns
auditor certification and dispatch; Dopetask executes separately authorized effects.
No layer may widen upstream authority. Generic kit previews and aggregate returns
have authority NONE. No autonomous dispatch, merge/activation authority, or
self-audit authority is created by a MacroPacket.

### M0 supervised contract convergence

For supervised execution, `schemas/governed_execution/manifest.v1.json` identifies
GEC v2 as the sole current artifact contract. CT v1 schemas are historical,
read-only compatibility; they cannot create current bindings or packages.
ExecutionBinding and WriterCustody constrain and record evidence, never grant
execution authority. Local CT state is technical/noncanonical. PR Steward retains
readiness classification; automatic next-action dispatch and M1-M7 are absent.
