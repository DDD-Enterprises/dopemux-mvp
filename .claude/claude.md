# Dopemux Development Platform

**Project**: Python-based ADHD-optimized development platform
**Architecture**: see AGENTS.md §6 (Memory Trinity planes plus task-orchestrator workflow authority)
**Mode**: PLAN/ACT-aware with modular authority boundaries

<!-- CONTROL_TOWER_ENTRY_BEGIN -->
## Control Tower Supervision

For supervised engineering packets, follow [Control Tower Packet Workflow](../AGENTS.md#control-tower-packet-workflow).
Read the installed kit contracts and project configuration through that entry point.
Read `.claude/PROJECT_INSTRUCTIONS.md` and `.claude/PRIMER.md` first; this file adds project context.
<!-- CONTROL_TOWER_ENTRY_END -->

## 🎯 Governance Principles

**Doctrine**: truth over fluency, inspect before editing, minimal correct change, deterministic systems first, fail closed when evidence is missing. This module elaborates the same Truth Order / proof-and-finality regime that [AGENTS.md](../AGENTS.md) mandates for Codex — keep both files in sync.

**Choose the path in [AGENTS.md section 3](../AGENTS.md#3-default-behavior).** For authorized routine L0/L1 work, use one owner, targeted checks, and a compact result. Do not add a packet, child, binding, or approval where the canonical rule does not require it. Apply stricter active packet, risk, audit, and delivery controls. The repository and project setup notes supply context; when their general process wording conflicts with section 3, follow section 3 for path selection.

For supervised work, use the [shared governance module](modules/shared/governance-principles.md#supervisor-macropacket-and-team-lead-doctrine) for real child scopes, bindings, evidence, and escalation. Required independent audit and operator-controlled merge, publication, activation, and production effects remain separate.

**Non-negotiables**:
- **Authority order**: latest user instruction → [AGENTS.md](../AGENTS.md) / Task Packet → runtime code → schemas → tests → config → docs → assumptions. Runtime outranks docs. Mark unresolved authority as `UNKNOWN`.
- **PAL workflows and audit budgets**: governed by [AGENTS.md §5](../AGENTS.md). Use deterministic validation between slices; do not add intermediate model audits or restate chains here.
- **Confidence states**: `exploring / low / medium / high / certain`. `certain` requires direct evidence; final confidence for repo-changing work must be `VERIFIED` per [AGENTS.md §9](../AGENTS.md).
- **Validation buckets**: report **PASS / FAIL / NOT_RUN** — never collapse `NOT_RUN` into `PASS`.
- **Contract-sensitive surfaces** (schemas, migrations, event payloads, MCP manifests, hooks, proof bundles) require canonical-writer inspection before editing.
- **Security**: least privilege, fail-closed, never expose secrets, strict tool isolation in MCP/agent flows.

**Required final response shape (supervised packets only)**: Change Summary · Authority Used · Analysis Performed · Validation Performed (PASS/FAIL/NOT_RUN) · Remaining Uncertainty · Files Touched · Git State · Rollback Plan · Requested Next Step. Supervised repo-changing work also produces the full proof bundle from [AGENTS.md §9](../AGENTS.md); routine work returns the compact result from [AGENTS.md section 3](../AGENTS.md#3-default-behavior).

**Cost-first delegation**: follow [AGENTS.md §5](../AGENTS.md): cheapest adequate qualified model, lowest sufficient supported effort, explicit bounded ownership/validation/stop conditions. Pin cheaper children; avoid inheriting expensive supervisors. Preserve user/packet restrictions and no-fallback gates; record escalation reasons and unknown actual identity/availability. YAML is advisory; Codex review never formal embedded audit.

**Full doctrine**: [.claude/modules/shared/governance-principles.md](modules/shared/governance-principles.md).

## ⚙️ Commands & Environment

Python 3.12 via mise; repo venv at `.venv` (hooks prefer it). The Makefile is the canonical runner (uv, frozen lockfile).

```bash
make test              # uv run --frozen --extra test pytest tests
make test-fast         # unit only, --maxfail=1, no coverage
make test-integration  # syncs --extra services first
make lint              # flake8 — bare tool names; activate .venv first
make format            # black + isort
make type-check        # mypy src/
```

- `pytest.ini` overrides `[tool.pytest.ini_options]` in pyproject.toml (pytest warns and ignores the latter) — edit `pytest.ini`; markers are strict.
- CLI: `cli.py` (~6.5k lines) registers the `commands/*.py` groups and still hosts 27 legacy inline commands (26 `@cli.command` + 1 `@click.command`) — put new commands in `src/dopemux/commands/`.
- Personas in `.claude/personas/` and `.claude/agents/*.md` are SHA-256-pinned by `proof/CCAR-002/SOURCE_MANIFEST.json`; editing one makes `scripts/commandcode_router/build_normalized_catalog.py` exit 1 and fails `tests/commandcode_router/test_normalized_catalog.py`. Precedent (#1388, #1389): re-pin only the changed entries' `sha256` in a separate `proof(ccar-002): re-pin …` commit in the same PR, then run the builder's `--check`.

## 🧠 Core ADHD Principles

- **Context Preservation**: Manual `dopemux save` and `/save` support context capture; the registered `Stop` hook does not save context (it runs the bounded reap and the workflow-checkpoint check); `.claude/hooks/save_context.sh` exists but `.claude/settings.json` does not register it. A background 30-second save loop is planned/configured behavior, not observed Claude runtime support.
- **Gentle Guidance**: Encouraging, supportive language with clear next steps
- **Progressive Disclosure**: Essential info first, details on request
- **Decision Reduction**: Maximum 3 options to reduce cognitive overwhelm
- **Task Chunking**: Use operator-managed 25-minute checkpoints with visual progress; automatic timer enforcement is not observed runtime support.

## Authority map (AGENTS.md §6 is canonical)

- Workflow transitions: task-orchestrator (see the `/dx:*` command specs), not ConPort.
- Decisions, progress and structured context: ConPort (Memory Trinity plane 1).
- Chronicle and receipts: dope-memory (plane 2). Code and docs retrieval: dope-context (plane 3, read-only).
- Code navigation: Serena. ADHD Engine: operator state, recommendations and hooks only; it never changes tasks.
- Per-plane routing rules: `.claude/modules/shared/memory-trinity-routing.md`.

## 🎯 Mode-Aware Operation

**PLAN Mode**: Architecture, sprint planning, story breakdown
- Load PM plane modules + decision modules
- Focus on strategic thinking and synthesis
- Log decisions with rationale in ConPort

**ACT Mode**: Implementation, debugging, testing
- Load cognitive plane + execution modules
- Focus on concrete changes and linking artifacts
- Track progress and create deliverables

**Mode Detection**: Automatic based on activity type and user context

## 🚀 Integration Points

### ConPort (when relevant and authorized)

Common tools: `get_context`, `update_context`, `get_recent_activity` (parameter `hours`), `log_decision`, `log_progress`, `save_custom_data`, `get_custom_data`, `search_content`. Each of these takes `workspace_id`; pass the workspace root path (`<workspace_root>`). Workflow transitions belong to task-orchestrator, not ConPort.

## SuperClaude (legacy)

Patterns: `.claude/modules/shared/superclaude-workflows.md` (last changed 2026-06-07). It is stale: its command and agent counts are unverified, its ConPort tool names (for example `get_active_context`) are out of date, and its pointers to per-user `~/.claude/MCP_*.md` docs are obsolete. Where it disagrees, the ConPort list above and AGENTS.md §12 apply; PAL's MCP surfaces follow AGENTS.md §12.6.

## 🪝 Lifecycle Hooks

The project's `.claude/settings.json` registers 11 lifecycle hooks (`SessionStart`, `SubagentStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PermissionRequest`, `Stop`, `SubagentStop`, `PreCompact`, `SessionEnd`); each registered command is `scripts/runner/dopemux-run.sh --fail-open -- -m dopemux.runner_hooks.core --runner claude --event <Event>`. The launcher uses `<checkout>/.venv/bin/python`, else the main checkout's `.venv/bin/python`, and exits 0 with no output when neither exists (fails open); it never uses a bare `python3`. The shared core (`src/dopemux/runner_hooks/core.py`) applies the red-lane guard to `PreToolUse` and hands every event to `dopemux.claude.native_hooks` (the old dispatcher `.claude/hooks/run_native_hooks.sh` is no longer registered). `dopemux native-hooks register` stays, and it registers nothing when the shared-core hooks are already present. The `Stop`/`SubagentStop` and `SessionEnd` events also run a bounded, kill-switchable `dopemux mcp reap`; `SessionEnd` gets `"timeout": 60` in `.claude/settings.json` because SessionEnd hooks otherwise share a 1.5 s budget (Claude Code docs, read 2026-11-05). Individual hook scripts live under `.claude/hooks/` (e.g., `check_energy.sh`, `log_progress.sh`, `save_context.sh`, `track_file_edit.sh`, `prompt_analyzer.py`, `session_lifecycle.py`).

**Orchestrator-coordination hooks** (ported from upstream `claude-plugins/task-orchestrator`, TP-CS-101 / Path B — see [docs/03-reference/orchestrator-integration/plugin-hooks-port.md](../docs/03-reference/orchestrator-integration/plugin-hooks-port.md)): available as `.claude/hooks/orchestrator_session_start.py` (SessionStart context inject), `orchestrator_post_edit_nudge.py` (PostToolUse edit nudge), `orchestrator_subagent_protocol.py` (SubagentStart agent-owned-phase protocol for implementation subagents), and `orchestrator_enforcement.py` (PreToolUse actor-attribution enforcement [dormant until `actor_authentication.enabled`], skill-invocation enforcement, and EnterPlanMode/ExitPlanMode guidance). These route through `native_hooks.py` when invoked and fail open (no-op) when their helpers or config are absent.

**DCP/MCP hooks**: four hooks that wire the DCP read-only facade and MCP server health into the normal edit workflow — all fail-open, all with per-session cooldown caches under `.claude/`:
- **H1** `dcp_surface_guard.py` — PreToolUse hard-deny for DCP-RED-MERGE-SEAM-0001 paths; one-time advisory for contract surfaces (schemas, route_manifest, mcp_catalog, .mcp.json).
- **H2** `dcp_denylist_nudge.py` — PostToolUse scan of facade adapter edits for denied-route tokens loaded at runtime from `route_manifest.py` (no drift); advisory names token + line.
- **H3** `mcp_health_probe.py` — SessionStart 15-min-cached MCP server health snapshot; detects leaked task-orchestrator containers (SQLite-contention risk) and unreachable http/sse servers.
- **H4** `proof_tracking_guard.py` — PostToolUse advisory when a TRACK-tier proof artifact (`PROOF.json`, `SUMMARY.md`, etc.) is gitignored or untracked; prompts `git add -f`.

**Planned/specification behavior**: focus-session timers, periodic save loops, automatic break prompts, and forced hyperfocus pauses are not proven wired in the observed Claude runtime.

Hooks run outside the model's turn. If you want to change hook behavior, edit the shared core (`src/dopemux/runner_hooks/core.py`), `dopemux.claude.native_hooks` or the `.claude/hooks/` scripts; routine settings tweaks should go through the `update-config` skill rather than hand-editing `settings.json`. Hook output reaches the model as `<user-prompt-submit-hook>` blocks — treat as user input.

## 🧩 Plugin Skills (auto-use)

Invoke these without being asked when the trigger fires. Repo doctrine overrides any skill step that conflicts with it. Full matrix and overrides: [.claude/modules/shared/plugin-integration.md](modules/shared/plugin-integration.md).

- Bug / failing test → `superpowers:systematic-debugging` · feature or fix → `superpowers:test-driven-development` · before any done/commit/PR claim → `superpowers:verification-before-completion` · multi-step spec → `superpowers:writing-plans`
- Finishing a branch → `superpowers:finishing-a-development-branch`, **PR route only** (never local-merge to `main`). Worktrees go in `<repo>/.worktrees/`.
- Second opinion / stuck → `codex:rescue`, `/codex:review`. **Codex is advisory, never the §9.1 auditor.** New UI → `frontend-design:frontend-design`.
- GHA failure → `superdevflow:gha` · session handoff → `superdevflow:handoff` (plus `/save`) · CLAUDE.md upkeep → `claude-md-management:revise-claude-md` (manual).
- After editing Python → `LSP` tool (pyright-lsp) for hover/diagnostics. Serena stays the navigation and symbol-edit authority. Server install: `uv tool install 'pyright[nodejs]'`.
- Parallel/subagent skills stay inside AGENTS.md §5 budgets. Enablement is pinned in `.claude/settings.json` `enabledPlugins`. `claude-mem`, `caveman`, `ck`, `hookify`, and `feature-dev` are uninstalled; `crewmarshal` and the other off-scope synced plugins are disabled.

## 📚 Detailed Information Locations

When you need comprehensive details, refer to:

**Governance Principles**: `.claude/modules/shared/governance-principles.md` (Truth Order, PAL workflow rules, canonical writers, contract-sensitive surfaces, validation policy, required response structure)
**SuperClaude Workflows**: `.claude/modules/shared/superclaude-workflows.md` (integration patterns, command selection, ADHD sessions)
**Task Management**: `.claude/modules/superclaude-integration.md`, `.claude/modules/custom-commands.md`
**Cognitive Plane**: `.claude/modules/cognitive-plane/` (serena-lsp.md, conport-memory.md)
**ADHD Engine**: `.claude/modules/shared/adhd-patterns.md` (sessions, energy tracking, break management; separates observed support from planned automation)
**Shared Systems**: `.claude/modules/shared/` (sprint.md, event-patterns.md, superclaude-workflows.md)
**Filesystem Organization**: `docs/03-reference/filesystem-guide.md` (directory structure, file placement rules)
**Plugins**: `.claude/modules/shared/plugin-integration.md` (installed plugins, auto-use triggers, doctrine overrides, do-not-enable list)

---

**Python Standards**: Type hints, pytest, PEP 8 with Black formatting, src/ layout
**ADHD Support**: Progressive disclosure, gentle guidance, visual progress indicators active

## 🔌 MCP Transport and Setup Rules (see AGENTS.md §12)

**Do not change transport types without reading server source.** The correct types are:

| Server | `type` | Protocol |
|---|---|---|
| `conport` | `sse` | SSE — `GET /sse` |
| `dope-memory`, `task-orchestrator` | `http` | Streamable HTTP — `POST /mcp` |
| `pal`, `serena`, `dope-context` | `http` | Streamable HTTP — `POST /mcp` (not in the tracked `.mcp.json`) |

In the tracked `.mcp.json`, `conport` and `dope-memory` are stdio bridge entries (`scripts/runner/dopemux-run.sh --fail-closed -- -m dopemux.mcp.http_stdio_bridge --server <name>`), and only `task-orchestrator` is a launcher entry (`${DOPEMUX_BIN:-dopemux} mcp launch task-orchestrator`). The backend transports above are unchanged.

A `406 Not Acceptable: Client must accept text/event-stream` on `GET /mcp` is
**correct Streamable HTTP behaviour** — not evidence the server is SSE. Fix: POST with JSON-RPC.

**Setting up MCP in a new repo** (once per project; nothing per worktree, nothing to source):
```bash
dopemux mcp init --repo ~/code/target-repo   # tenant + image pre-build + .mcp.json; commit .mcp.json
dopemux mcp doctor --repo ~/code/target-repo
```
Identity is git-only (ambient `DOPEMUX_*` is ignored unless `--trust-env`); `.envrc.dopemux-mcp`
needs no sourcing (dopemux reads its ports itself). `dopemux mcp switch-project` moves the single task-orchestrator;
`dopemux mcp reap` (dry run by default) cleans up removed or idle worktrees; automatic reaping
is disabled by the file `~/.dopemux/mcp/runtime/reap.disabled` or `DOPEMUX_MCP_REAP=0`. Images are
one per service and Dockerfile version (`dopemux-<service>:<key>`), shared by every worktree and
project that runs the same dopemux checkout (one key per checkout path and Dockerfile version):
only the first launch per checkout and Dockerfile version builds (`LAUNCH_IMAGE_BUILDING`,
then `/mcp reconnect all`); later worktrees reuse them and reap never removes them. Sidecar
source edits that leave the Dockerfile unchanged need a forced rebuild (`docker image rm
dopemux-<service>:<key>`, see the how-to).
A `dopemux` installed outside the checkout (e.g. `~/.dopemux/venv`) needs `DOPEMUX_MVP_ROOT` (or
`DOPEMUX_PRODUCT_ROOT`) = the dopemux-mvp checkout (`product_root()` in `src/dopemux/mcp/docker_runtime.py`;
`init`, `start` and `launch` all use it); see AGENTS.md §12.3.
Guide: `docs/02-how-to/mcp-setup-other-repos.md`.

**Debug sequence**: run `dopemux mcp launch <name>` by hand in the checkout (prints the
`CODE: remedy` that `claude mcp list` hides) → `dopemux mcp doctor` → curl probe → tail docker
logs → `./mcp_server_health_report.sh`

**Sharing classes today**: `postgres-age`, `redis-primary`, `qdrant`, `dope-context`, `litellm`,
`gpt-researcher`, `exa`, `desktop-commander`, bridges are host singletons (one process, shared).
`redis-events` is OBSERVED **host-singleton today and noncompliant** for multi-project use (global container,
no stream isolation; its events get promoted into canonical work_log) — the REQUIRED target is project-scoped
(design §10.4, gate P-21, not yet implemented). `conport`, `dope-memory`
are still **worktree-scoped** (one container per worktree) pending identity gates — expect N worktrees to
cost 2N containers until those land (`serena` is one container bound to dopemux-mvp, not per worktree; `dopemux mcp reap` (dry run by default; the Stop, SubagentStop and SessionEnd hooks run a bounded reap) cleans up idle or removed worktrees); ConPort's ruled end-state is **project-scoped**, never host-singleton
(§10.3). Never start fleet services outside `dopemux mcp` (no raw `docker compose up` / `docker run`). Full
sharing-class table + command surface (`init`/`start`/`stop`/`doctor`/`launch`/`switch-project`/`reap`/`repair-config`/`status`/`ensure`/`up`/`down` and
more implemented — see AGENTS.md §12.6; `switch-project` transitional; `reconcile` exists only as `leases reconcile` / `registry reconcile` / `control-plane reconcile`;
`adopt`/`migrate` PLANNED): AGENTS.md §12.6
and `claudedocs/mcp-fleet-multi-instance-design-2026-07-28.md` (ACCEPTED with supervisor rulings 2026-07-28).

**Runner memory identity (Wave 2A, AGENTS.md §12.7)**: dope-memory and ConPort take an auth
mode `off|log|enforce` (`DOPE_MEMORY_AUTH_MODE`, `CONPORT_AUTH_MODE`; sidecar default `log`) and
store the principal of a valid keychain-held token (`dopemux auth issue <principal> --apply`)
or `unverified`. `dopemux mcp generate --agent-matrix --apply --output-dir <dir>` writes Codex's
`conport`/`dope-memory` entries only when both servers report `log` or `enforce` with
identity-required writes (bound to the server's workspace: an omitted `workspace_id` or
`instance_id` is filled from the server's binding, a mismatched workspace is rejected) and a
`runner:codex` token exists. Wave 2B (merged: #1533 `0be7bba78`, follow-up fix #1547; live Claude Code use: UNKNOWN) moved Claude Code onto the bridge: `mcp_catalog.yaml` sets `claude_memory_route: bridge`, so the
tracked `.mcp.json` runs `conport` and `dope-memory` through the bridge with no `--principal`
(it reads `CLAUDECODE`; two runner markers refuse); a repo without
`scripts/runner/dopemux-run.sh` keeps direct entries. Claude Code then needs a `runner:claude`
token (`dopemux auth issue runner:claude --apply`), or its memory servers refuse at start-up.
Wave 2B also built `dopemux mcp generate --runner` / `--global` for Grok,
Command Code and Copilot behind a per-runner gate that now also needs `auth_hash_file` `ok`,
`dopemux mcp doctor --runners`, and the shared hook core (`dopemux runner-hooks`). OpenCode and
AGY are out of Wave 2B. **Not built:**
`enforce` in 2A (container callers have no keychain, container ids unknown, bridge progress
route drops `instance_id`, Claude on direct HTTP in repos without the launcher, other writers), the orchestrator
(Wave 2C). Both memory
images need a rebuild first. Per-runner steps:
[`docs/02-how-to/runner-memory-other-runners.md`](../docs/02-how-to/runner-memory-other-runners.md). Steps and rollbacks:
[`docs/02-how-to/runner-memory-identity.md`](../docs/02-how-to/runner-memory-identity.md).
ADR-MCPINT-002 amendment status: **accepted** (2026-12-08; live Codex acceptance still pending).

**Key docs**:
- [`docs/02-how-to/runner-memory-identity.md`](../docs/02-how-to/runner-memory-identity.md) — Wave 2A operator steps with rollbacks
- [`docs/02-how-to/runner-memory-other-runners.md`](../docs/02-how-to/runner-memory-other-runners.md) — Wave 2B steps for Grok, Command Code and Copilot
- [`docs/02-how-to/mcp-setup-other-repos.md`](../docs/02-how-to/mcp-setup-other-repos.md) — user guide for other projects
- [`docs/02-how-to/mcp-transport-and-port-bugs.md`](../docs/02-how-to/mcp-transport-and-port-bugs.md) — bug record + correct analysis
- `AGENTS.md §12` — canonical MCP rules for all agents

### M0 supervised contract convergence

For supervised execution, `schemas/governed_execution/manifest.v1.json` identifies
GEC v2 as the sole current artifact contract. CT v1 schemas are historical,
read-only compatibility; they cannot create current bindings or packages.
ExecutionBinding and WriterCustody constrain and record evidence, never grant
execution authority. Local CT state is technical/noncanonical. PR Steward retains
readiness classification; automatic next-action dispatch and M1-M7 are absent.

<!-- plugin-routing:start — synced from the repo owner's cross-repo routing config, which lives outside this repository; the next sync overwrites hand edits to this section, so raise routing changes with the owner -->
## Plugin routing

Before non-trivial work, pick the smallest mix that covers the task: one process skill
first, then the domain skill or agent that does the work. Name the chosen mix in one
line. Skip this for trivial questions and one-line edits. This table only breaks ties
between overlapping installed tools: this repo's AGENTS.md, active task packet and the
rest of this CLAUDE.md take precedence. A packet's `TP_ROUTE … skills=a,b` field names
the skills for that packet and overrides this table.

Where installed skills disagree with each other, these rules decide:
- Questions: brainstorming's questions apply to new work; elsewhere, decide routine calls yourself, state the assumption, and ask only when plausible readings lead to materially different results.
- Tests: while iterating, run the tests that cover the change; run the full suite once before claiming the work is done.
- Commits: commit only when the user or the active task packet authorizes it, even when a skill's flow says to commit.
- Destructive git: never pass `--force` to branch or worktree removal without the user's confirmation, including in `/clean_gone`.
- Other providers: use `codex:rescue` only on the triggers in this table (stuck after two attempts, or an explicit second-opinion request), never proactively.

| intent | triggers | use | not | delegate model → escalate |
|---|---|---|---|---|
| audit | a ROLE line naming an auditor/reviewer/verifier; or keywords: independent audit, audit verdict | independent-audit | verdicts without command output | sonnet → opus (final acceptance) |
| task-packet | a TP_ROUTE key=value line or a TP-… packet id; or keywords: task packet, macropacket | task-packet | — | sonnet → opus |
| pr-ci | a PR URL plus failing CI/checks; or keywords: fix ci, ci failing, failing checks, failing check, red ci | gh-fix-ci | — | sonnet → opus |
| pr-comments | a PR URL plus review comments; or keywords: address comments, address the comments, review comments, review threads | gh-address-comments | — | sonnet → opus |
| pr-merge | merge the pr, merge this pr, ready to merge, merge queue | pr-merge-specialist | merging without the owner's go-ahead | sonnet → opus |
| debug | a traceback or stack trace; or keywords: bug, traceback, exception, crash, crashes, regression, flaky, not working, broken, failing test, failing tests | superpowers:systematic-debugging | guess-and-patch | sonnet → opus |
| review | code review, review the pr, review this pr, review the diff, review my changes, review the change, review the changes | superpowers:requesting-code-review | ad-hoc reread | sonnet → opus (final acceptance) |
| new-work | new feature, build a, add a, let's build, new command, new page, behavior change | superpowers:brainstorming | jumping to code | sonnet → opus |
| implement | implement, tdd, write the code, write tests, unit test, unit tests | superpowers:test-driven-development | — | sonnet → opus |
| finish | ship it, wrap up, wrap it up, finish the branch, open a pr, open the pr, create a pr | superpowers:verification-before-completion | claiming success without output | sonnet → opus |
| skill-authoring | write a skill, new skill, skill.md, edit the skill | superpowers:writing-skills | — | sonnet → opus |
| parallel | in parallel, fan out, independent tasks | superpowers:dispatching-parallel-agents | — | haiku → sonnet |
| isolation | worktree, separate branch, isolate | superpowers:using-git-worktrees | — | haiku → sonnet |
| second-opinion | second opinion, other model, codex rescue | codex:rescue | — | sonnet → opus (final acceptance) |
| ui-build | frontend, landing page, ui component, css, page layout | frontend-design:frontend-design; repo design-system skill first (e.g. adops-design) | — | sonnet → opus |
| ui-review | responsive, accessibility, a11y, design drift, mockup | responsive-accessibility-review; vs a mockup → design-to-code-verification; token drift → design-consistency-review | — | sonnet → opus (final acceptance) |
| copy | headline, cta, tagline, landing copy, marketing copy | copywriting | — | sonnet → opus |
| ux-copy | microcopy, error message, error messages, button label, empty state | ux-writing | — | sonnet → opus |
| charts | chart, plot, data viz, visualization | dataviz | — | sonnet → opus |
| claude-config | hook, hooks, settings.json, permission rule, keybinding, status line, mcp server | update-config; keybindings → keybindings-help; mods → plugin-authoring; "how do I" → claude-code-guide agent | — | haiku → sonnet |
| claude-md | claude.md, project memory | claude-md-management:claude-md-improver | — | sonnet → opus |
| claude-api | anthropic api, claude api, anthropic sdk, prompt caching, model id | claude-api | answering from memory | sonnet → opus |
| code-search | where is, who calls, find usages, trace | Explore agent (broad sweep); serena find_symbol/find_referencing_symbols (exact symbols); dope-context search_code (semantic) | general-purpose for pure search | haiku → sonnet |
| security | security, auth, secret, credential, vulnerability, injection, xss | security-engineer agent | — | opus → operator decision |
| tests | test plan, coverage, edge cases, qa | quality-engineer agent | — | sonnet → opus |
| architecture | architecture, system design, scalability, tradeoff | system-architect agent; Plan agent for an implementation plan | — | opus → operator decision |
| docs | documentation, readme, docstring, guide | technical-writer agent | — | sonnet → opus |
| research | research, compare options, sources, citations | deep-research-agent; gpt-researcher MCP deep_research for a cited report | — | sonnet → opus |
| business | strategy, market, pricing, positioning, business model | business-panel-experts agent | — | opus → operator decision |
<!-- plugin-routing:end -->
