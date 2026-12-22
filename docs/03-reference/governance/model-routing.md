---
id: MODEL_ROUTING_POLICY
title: Model Routing Policy
type: reference
status: draft
owner: '@hu3mann'
author: '@hu3mann'
date: '2026-06-06'
last_review: '2026-06-06'
next_review: '2026-09-06'
prelude: Repo-governed stage-routing policy for AI dev tools (Codex, Copilot, Claude Code, AGY, Gemini CLI, xAI, Moonshot, cheaperinference.com; OpenRouter retired) — cheap reads, strong planning, scoped implementation, independent audit.
tags: [governance, model-routing, agents, proof]
---
# Model Routing Policy

Machine-readable source of truth: [`config/ai/model-routing.policy.yaml`](../../../config/ai/model-routing.policy.yaml).
This document explains it for humans. The policy is **advisory governance**, not a
runtime router — it tells each tool which *stage* and model tier to use; it
does not dispatch model calls.

> **STATUS labels** used below: **OBSERVED** = verified in repo runtime/config;
> **PROPOSED** = governance intent, operator-tunable, not yet wired; **UNKNOWN** =
> unresolved and preserved as such; **VERIFY_WITH_VENDOR_DOCS** = asserted from
> memory, not from repo evidence — do not rely on these without checking vendor docs.

---

## Cost-first defaults and bounded delegation

Always choose cheapest adequate qualified model and lowest sufficient supported effort; deterministic shell/schema/hash/inventory tasks use no model. Explicit user/packet model, runner, same-route, approval, and no-fallback restrictions prevail. Strong supervisor delegates suitable bounded work with file/responsibility ownership, validation, and stop conditions; supervisor retains decisions, synthesis, escalation, and finality.

Repo Codex supervisor declares `gpt-6.1-sol` high. `[agents]` defaults declare `gpt-6-luna` medium. Custom role `model` / `model_reasoning_effort` override defaults and explicit spawn selection. These are configuration declarations; instructions still guide dispatch and actual identity/availability remain `UNKNOWN` without evidence. Fresh or bounded-history collaboration children accept explicit model/effort; full-history forks inherit supervisor and reject overrides. Report missing cheaper delegation controls instead of silently inheriting expensive model.

| Bounded task / role | Declared route | Effort / boundary |
|---|---|---|
| Evidence / research: dmx-explorer, researcher | gpt-6-luna | medium; read-only |
| Housekeeping / coordination: dmx-housekeeper, project-manager | gpt-6-luna | low; read-only |
| Allowlisted implementation: dmx-worker, developer | gpt-6.1-sol | medium; packet-scoped |
| Design: architect / advisory review: dmx-reviewer | gpt-6.1-sol | high; read-only; Codex never formal auditor |
| Claude architect / developer | claude-sonnet-5-5 | lowest sufficient supported effort; existing tool scopes |
| Claude project-manager / researcher | claude-haiku-4-5 | supported controls only; read-only |

GPT-6 Luna, GPT-6.1 Sol, Claude Sonnet 5.5 (`claude-sonnet-5-5`), and verified AGY 1.5.21 Gemini 4 tiers (`gemini-4-hydrogen-{low,medium}` mechanical, `gemini-4-neon-medium`/`gemini-4-carbon-medium` implement, `gemini-4-neon-high`/`gemini-4-carbon-high` audit/judgment) are candidates, not a global numeric price ranking. `gemini-3.8-flash-*` and `gemini-4-argon-*` were retired on 2026-11-30 and are forbidden. Claude Opus 5.5 (`claude-opus-5-5`) is escalation only; Claude 5.5 selectors run via `agy` retain `model_family: "anthropic-claude"` for L3 independence checks. Current prices, capability, availability, and actual identity remain `UNKNOWN` when unproven; selector syntax does not prove account access.

Cheap-model failure, insufficient confidence, contract ambiguity, or security/replay risk returns to supervisor. Record reason, narrow stronger slice, and bound retry under packet/evidence-economy limits. No hidden upgrade, fallback, retry, or provider substitution; stop when binding restrictions prohibit escalation. L0=0 model calls; L1≤1 implementer; L2/L3=1 implementer + one final independent frozen-head audit. Record budget exceptions; no intermediate audits or re-audits of unchanged proof-only content.

Other runners consume AGENTS.md §5 via loaded instructions and pin documented per-agent/per-invocation model and supported effort controls. OpenCode PAL is optional or packet-required within budget. Copilot accepted selectors remain unchanged. Report unavailable delegation/controls; never invent runtime keys. YAML remains advisory, not automatic enforcement. Formal audit candidate Sonnet 5.5 uses schema-compatible `sonnet` alias separately from actual ID evidence; Codex review cannot satisfy formal embedded audit.

Examples: hashes/schema checks → deterministic tools; bounded status/lookup → qualified Luna/Haiku role; approved implementation → qualified Sol medium/Sonnet; failed cheap lookup → supervisor narrows stronger investigation with reason and bounded retry. Config parsing verifies declarations, not account execution.

Official sources: [OpenAI subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [Claude Code subagents](https://code.claude.com/docs/en/sub-agents), [Anthropic models](https://platform.claude.com/docs/en/models/overview), [Google Gemini models](https://ai.google.dev/gemini-api/docs/models).

---

## 1. Purpose

This policy assigns a **stage slot** (cheap_read → investigation → planner_strong →
implementer_standard → judge_strong → self_audit) and an appropriate model tier to
each AI development tool (Codex, OpenCode, Copilot, Claude Code, AGY, Gemini CLI,
xAI, Moonshot, cheaperinference.com) operating on this repo. OpenRouter is retained
in the machine-readable policy as an inactive/historical broker block (packet P5,
cheaperinference.com migration) — see `config/ai/model-routing.policy.yaml`.

The goal is to ensure cheap models gather facts but never make architecture or
security decisions, and that supervised implementation and judgment operate under
approved task-packet constraints with proof captured. Authorized routine L0/L1 work
follows the routine path in [AGENTS.md section 3](../../../AGENTS.md#3-default-behavior):
one owner, targeted checks, and a compact result, plus any audit its delivery route
requires. In this document, "approved packet" requirements (including the
`implementer_standard` `requires` list in `config/ai/model-routing.policy.yaml`) apply
to supervised work.

---

## 2. Authority status

This policy is **PROPOSED governance** with `authority: advisory_until_runtime_wiring_verified`.
It is a third, separate concern from the two OBSERVED runtime systems:

| System | Concern | Authority |
|--------|---------|-----------|
| `templates/routing.yaml` + `src/dopemux/routing_config.py` + `dopemux routing` | LiteLLM provider-**proxy** plumbing (which endpoint a request hits) | OBSERVED runtime |
| `model_map_v2_tp008.yaml` + RTE cost profiles + `config/pricing.yaml` | Repo-Truth-Extractor extraction **lane → model** assignment | OBSERVED runtime |
| **This policy** (`config/ai/model-routing.policy.yaml`) | Development-workflow **agent stage** routing | PROPOSED governance |

If a runtime path disagrees with this policy, the runtime wins and the conflict is
preserved, not laundered (repo truth beats docs).

---

## 3. Stage routing table

| Stage | Purpose | May edit? | May decide authority? |
|-------|---------|-----------|----------------------|
| `cheap_read` | read-only investigation, grep, inventory, status, housekeeping | no | no |
| `investigation` | bounded subsystem understanding; starts cheap, escalates to planner_strong | no | no |
| `planner_strong` | architecture, task packet design, validation strategy, rollback strategy | no | no |
| `implementer_standard` | scoped edits from an **approved packet** with file allowlist (supervised work), or authorized routine L0/L1 edits under AGENTS.md section 3 | **yes** | no |
| `judge_strong` | synthesis, readiness decision, proof review, merge-risk assessment | no | no |
| `self_audit` | independent audit before final handoff; formal verdict required | no | no |

Verdict values for `self_audit`: `PASS` · `PASS_WITH_RISKS` · `FAIL` ·
`NEEDS_SUPERVISOR` · `SKIPPED`. These align with the canonical machine schema at
[`schemas/proof/embedded_audit.schema.json`](../../../schemas/proof/embedded_audit.schema.json).

---

## 4. Provider routing table

| Provider | cheap_read | planner_strong | implementer_standard | judge_strong / self_audit |
|----------|-----------|---------------|---------------------|--------------------------|
| Codex | dmx-explorer: gpt-6-luna medium | architect: gpt-6.1-sol high | developer: gpt-6.1-sol medium | dmx-reviewer: advisory Sol high / formal audit FORBIDDEN |
| OpenCode | VERIFY_WITH_VENDOR_DOCS (session model / cheap_fast intent) | `.opencode/agents/pal-planner.md` | VERIFY_WITH_VENDOR_DOCS (session model / coding_balanced intent) | `.opencode/agents/pal-reviewer.md` |
| Copilot | `dopemux-reader.agent.md` | `dopemux-planner.agent.md` | `dopemux-implementer.agent.md` | `dopemux-auditor.agent.md` |
| Claude Code | project-manager/researcher: claude-haiku-4-5 | architect: claude-sonnet-5-5 | developer: claude-sonnet-5-5 | Sonnet candidate; Opus escalation only / independent audit when required |
| AGY | VERIFY_WITH_VENDOR_DOCS (Flash tier) | VERIFY_WITH_VENDOR_DOCS (Pro-high tier) | VERIFY_WITH_VENDOR_DOCS (Claude Sonnet in-AGY) | VERIFY_WITH_VENDOR_DOCS (Pro-high) |
| Gemini CLI | VERIFY_WITH_VENDOR_DOCS (Flash tier) | VERIFY_WITH_VENDOR_DOCS (Pro-high tier) | VERIFY_WITH_VENDOR_DOCS (coding_balanced) | VERIFY_WITH_VENDOR_DOCS (Pro-high / audit_strong) |
| xAI | VERIFY_WITH_VENDOR_DOCS (low-reasoning Grok) | VERIFY_WITH_VENDOR_DOCS (high-reasoning Grok) | VERIFY_WITH_VENDOR_DOCS (medium-reasoning Grok) | VERIFY_WITH_VENDOR_DOCS (high-reasoning Grok) |
| Moonshot | VERIFY_WITH_VENDOR_DOCS (Kimi thinking=off) | VERIFY_WITH_VENDOR_DOCS (Kimi thinking=on) | VERIFY_WITH_VENDOR_DOCS (coding_balanced) | VERIFY_WITH_VENDOR_DOCS (Kimi thinking=on) |
| OpenRouter (INACTIVE, packet P5) | VERIFY_WITH_VENDOR_DOCS (broker, pinned cheap) | VERIFY_WITH_VENDOR_DOCS (broker, pinned strong) | VERIFY_WITH_VENDOR_DOCS (broker, pinned coding) | VERIFY_WITH_VENDOR_DOCS (broker, pinned strong + deterministic provider) |
| cheaperinference.com (ACTIVE broker, packet P5) | VERIFY_WITH_VENDOR_DOCS (broker, pinned cheap) | VERIFY_WITH_VENDOR_DOCS (broker, pinned strong) | VERIFY_WITH_VENDOR_DOCS (broker, pinned coding) | VERIFY_WITH_VENDOR_DOCS (broker, pinned strong + deterministic provider) |

> **Copilot baseline (OBSERVED):** all routed agents (`reader`, `planner`,
> `implementer`, `auditor`) pin `model: 'Claude Sonnet 4.5'`; lane separation is
> enforced by tool scope.
>
> **OpenCode baseline (OBSERVED):** `opencode.jsonc` loads `AGENTS.md` +
> `config/instructions/pal-opencode-guide.md`; strong planning and self-audit are
> routed through `.opencode/agents/pal-planner.md` and
> `.opencode/agents/pal-reviewer.md`.
>
> **Note on OBSERVED model ids**: `gpt-5.4-mini`, `gpt-5.3-codex`, `gpt-5.2`,
> `grok-code-fast-1`, `grok-4-1-fast` are OBSERVED in `model_map_v2_tp008.yaml` /
> `tests/test_routing_config.py` as **RTE extraction lane selectors**. `gpt-5.5` is
> OBSERVED in `config/pricing.yaml`. These are NOT confirmed as accepted model
> selector strings for the tools above; use them as hints only.

---

## 5. Escalation triggers

Any cheap_read or investigation lane must escalate to a strong lane (or stop and
report) when any of these conditions is observed:

- **Authority boundary unclear** — ownership of a surface, contract, or decision is not resolved in repo docs
- **Security / auth / secrets / CI touched** — any change to or near secrets, credentials, CI config, or auth surfaces
- **Runtime contradicts docs** — observed code/config differs from what docs claim
- **PM / workflow / chronicle / retrieval boundary touched** — crossing into ConPort, dope-memory, task-orchestrator, dopecon-bridge, or ADHD Engine authority
- **Task scope changes** — evidence suggests the actual work differs from the packet's scope
- **Diff exceeds allowlist** — changes detected outside the packet's explicitly listed files
- **Proof stale or incomplete** — proof artifact is missing, outdated, or has unresolved NOT_RUN entries
- **Reviewer / auditor identity unknown** — cannot determine if the reviewing agent is independent
- **Confidence below required gate** — internal confidence is below MEDIUM for a non-trivial claim

---

## 6. Anti-patterns

> These are the ways model routing goes wrong. Avoid all of them.

**1. Cheap model makes architecture decision.**
A `cheap_read` or `investigation` lane answers "which approach should we take?" or
"is this safe to merge?" directly. These are `planner_strong` or `judge_strong`
questions. The cheap lane must stop and escalate.

**2. Implementer audits itself without independent audit.**
The `implementer_standard` agent declares its own work ready without a separate
`self_audit` pass by a different tool or model. Self-certification is not evidence.
L2/L3 proof requires one independent final frozen-head audit verdict; follow packet-specific audit requirements for other lanes.

**3. Agent / coder chooses its own model silently.**
A tool decides at runtime which model to use without recording the actual choice in
proof. The policy requires `actual_tool`, `actual_model`, and `provider` to be
captured — not just the intended route.

**4. Vendor docs guessed from memory.**
Claims like "grok-4-1-fast handles planning" are asserted without checking current
xAI documentation. Model availability, capability, and pricing change. Mark
unverified claims `VERIFY_WITH_VENDOR_DOCS`; do not launder them into `PROPOSED`.

**5. Bridge / proxy treated as authority.**
`dopecon-bridge` routes or retrieval output are promoted to canonical state.
Bridge routes are plumbing; retrieval is derived evidence. Neither is a source of
truth for architecture decisions, task scope, or proof verdicts.

**6. Model routing used to bypass Task Packet gates.**
A cheap_read stage is used to perform scoped implementation work to avoid writing a
Task Packet. Supervised repo-changing work, as defined in
[AGENTS.md section 3](../../../AGENTS.md#3-default-behavior), requires an approved
packet, file allowlist, and validation gates — regardless of which model is used.
Only authorized routine L0/L1 work takes the section 3 routine path; a cheaper model
never makes work routine.

**7. Multi-agent consensus theatre without evidence.**
Multiple agents are invoked and their outputs are averaged or synthesized into a
verdict without preserving individual responses, disagreements, or confidence levels.
Consensus must produce a findable audit trail; "three models agreed" with no log is
not evidence.

---

## 7. Task Packet integration

Task Packets declare their intended model routing in a `## Model Routing` section
(see [`task-packets/TEMPLATE_TASK_PACKET.md`](../../../task-packets/TEMPLATE_TASK_PACKET.md)):

```markdown
## Model Routing
- cheap_read:
- investigation:
- planner_strong:
- implementer_standard:
- judge_strong:
- self_audit:
Escalate to strong model if:
- authority boundary unclear
- security/auth/secrets/CI touched
- runtime contradicts docs
- diff exceeds allowlist
- proof stale or incomplete
- reviewer/auditor unknown
- confidence below required gate
```

The declared routes are **intent** only; what was actually used must be captured in
the proof bundle under `actual_tool`, `actual_model`, `provider`, `stage_slot`,
`fallback_used`, and `fallback_reason`.

---

## 8. Proof requirements

Every substantive supervised run must record the **actual** route, not just the
intended one. A routine L0/L1 run (AGENTS.md section 3) states in its compact result
the tool and model it actually used for any model call, or `UNKNOWN`, and does not
need the full field set. Required fields per supervised run:

- `actual_tool` — which tool was used (e.g., `claude_code`, `codex`, `copilot`)
- `actual_model` — the model that executed the stage
- `provider` — direct provider or `cheaperinference` broker (`openrouter` is INACTIVE, see §4)
- `stage_slot` — which stage this run operated in
- `requested_model` — what was requested (may differ from actual if fallback occurred)
- `fallback_used` — `true` / `false`
- `fallback_reason` — explanation if fallback occurred
- `reasoning_effort_or_thinking_mode` — e.g., `high`, `thinking=enabled`, `n/a`
- `data_policy_applied` — ZDR / data-collection policy if a broker (cheaperinference.com; formerly OpenRouter) was used
- `cost_policy_applied` — price cap or cost policy if relevant

The embedded audit object (in `proof/…/PROOF.json`) is governed by
[`schemas/proof/embedded_audit.schema.json`](../../../schemas/proof/embedded_audit.schema.json)
(canonical field `status`, plus `required` and `report_path`). The model-routing
policy references that schema rather than forking it. PROOF.json uses field name
`auditor_verdict` per TP spec; the canonical schema uses `status` — these name the
same verdict space.

---

## 9. Known limitations / unresolved facts

- **Copilot model tiers**: All four routed Copilot agents now pin
  `'Claude Sonnet 4.5'` (**OBSERVED**). A distinct cheap-vs-strong model split in
  VS Code Copilot remains **UNKNOWN** until vendor-verified alternatives are wired.

- **OpenCode stage model binding**: OpenCode planner/audit stages are explicitly
  routed through PAL subagents, but stage-specific model selector strings are still
  operator-configurable and remain **VERIFY_WITH_VENDOR_DOCS**.

- **Agent model naming drift**: The `auditor_model` schema enum lists
  `claude-sonnet-4.6` (`schemas/proof/embedded_audit.schema.json:45-54`) while
  the agents declare `Claude Sonnet 4.5`. Reconciling this naming is out of scope
  here and preserved as **UNKNOWN**.

- **Provider qualification**: Codex/Claude role pins are observed declarations with vendor selector documentation above. Account availability and actual identity remain separate runtime evidence. AGY, Gemini CLI, xAI, and Moonshot selectors remain **VERIFY_WITH_VENDOR_DOCS** until qualified; conditional Flash candidate is not account proof.

- **Runtime wiring**: No runtime system currently reads this file. The policy is
  advisory until a runtime routing component explicitly consumes it, at which point
  the `authority` field should be updated and the change committed with evidence.
