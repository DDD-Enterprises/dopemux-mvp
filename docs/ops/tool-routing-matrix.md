---
id: ops-tool-routing-matrix
title: DevOps AutoPR Tool Routing Matrix
type: reference
owner: '@hu3mann'
author: '@codex'
date: '2026-05-25'
last_review: '2026-05-25'
next_review: '2026-08-23'
prelude: Tool and model routing matrix for macro-packet, implementation, embedded audit, and PR Steward intake.
---
# DevOps AutoPR Tool Routing Matrix

## Routing Rules

| Need | Preferred Tool | Fallback | Required Proof |
| --- | --- | --- | --- |
| Macro-packet authoring | GPT-5.5 Pro | human supervisor | Packet text, schema-valid generated packet, explicit allowlist. |
| Repo implementation | Codex in dedicated branch/worktree | Claude Code implementer through the same packet | Repo identity, branch, diff, command outputs, exit codes, proof. |
| Embedded audit | AGY CLI 1.5.21 sealed runner (`scripts/audit/agy_audit_runner.py`, default `gemini-4-neon-high`, escalate `gemini-4-carbon-high`; 13 Gate-3A-cleared selectors in `schemas/proof/embedded_audit.schema.json`) | Claude Code Sonnet/Opus, Grok CLI `grok-4.7`, OpenCode Kimi `kimi-k3`, Gemini CLI; PAL MCP clink bridge if no direct Tier 1 route is available; Copilot no-tools only with explicit fallback | Sealed invocation, route evidence, exit code, exact auditor model, report path, findings, risks, and L3 `model_family` independence proof. |
| PR review intake | PR Steward check-only workflow | human PR steward | Harvested PR metadata, review item ledger, thread dispositions, CI triage, merge readiness. |
| Second supervisor review | skipped when gates are READY | GPT-5.5 Pro acceptance reviewer | Gate evidence or escalation rationale. |

PR Steward v1 has no route for GitHub mutation. Posting PR comments, resolving review threads, approval, merge queue changes, and auto-merge remain outside the tool route.

## PAL MCP Clink Bridge Tier

PAL MCP clink is a persistent-auth bridge tier, not a direct CLI peer. It may be selected only when no Tier 1 direct route is `AVAILABLE` or `AVAILABLE_WITH_RISKS`, including fresh Codex sandboxes where direct CLIs are `NOT_INSTALLED`.

The router may inspect only audit-safe `*-audit.json` PAL clink configs and must reject default configs, mutation-capable configs, and Copilot clink configs. Static route classification must not invoke PAL MCP, execute external CLIs, or send repo content. The emitted `pal-mcp-clink` route is an operator handoff record only.

The host-side operator or runner must execute clink and save `PAL_CLINK_AUDIT_OUTPUT.json`. That output must be normalized into `AUDITOR_REPORT.md` before an embedded audit verdict can be used. PR Steward remains check-only and does not execute clink.

## Local Help Constraints

OBSERVED during this packet:

- `agy --help` (AGY CLI 1.5.21) proves `--model`, `--sandbox`, `--disable-slash-commands`, `--settings`, `--input-format stream-json`, `--output-format stream-json`, and `--print-timeout`; `agy models` lists available selectors (retired 2026-11-30 selectors `gemini-4-argon-*` and `gemini-3.8-flash-*` exit 1).
- `claude --help` proves `-p/--print` and `--model <model>`, including aliases such as `sonnet` and `opus`.
- `gemini --help` proves `-p/--prompt` and `--model`.
- `gh auth status` can fail even when `gh` is installed; PR Steward must fail closed on unauthenticated GitHub state.

## Anti-Guessing Rule

Do not hardcode AGY, Antigravity, Claude Code, Gemini CLI, or GitHub CLI flags unless local help output or official docs prove them for the current run. If invocation cannot be proven, record the audit as `SKIPPED` and set the run status to `NEEDS_SUPERVISOR`.
