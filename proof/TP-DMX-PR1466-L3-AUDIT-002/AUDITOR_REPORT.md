# AUDITOR REPORT — PR #1466 L3 embedded audit (TP-DMX-PR1466-L3-AUDIT-002)

- **Auditor**: grok 1.0.104 (c886b8920efa) [stable], `grok-4.5` (`--effort high`), operator-approved route; empty tool list, replaced system prompt, sealed cwd holding only the prompt; prompt built by `scripts/audit/pal_clink_runner.py --build-prompt` (proof/** excluded)
- **Implementer**: Claude Code (Anthropic Claude); runner and model family differ from the auditor's.
- **Audited head**: `9b2a84968f65adb54b3c0178cda979b89c591721` · **Base**: `e096156650d49c41a32252fd23dd5600a79637d3` (main)
- **Verdict**: **PASS_WITH_RISKS**
- **Observed identity**: grok session `01a24680-b4bd-7c63-872f-93333442cfe5`, `current_model_id=grok-4.5`, `reasoning_effort=high`
- **Containment**: init tools `[]`; tool_use blocks `[]`; session tool_definitions `[]`; system prompt replaced: True; sealed dir before/after `['AUDIT_PROMPT.txt']` / `['AUDIT_PROMPT.txt']`
- **Instruction-like scan**: detected=False, matches=0
- **Supersedes**: TP-DMX-PR1466-L3-AUDIT-001 (Audited the pre-merge head; superseded by this packet because merging main added unaudited code to the branch (delta_touches_code).)

## Route approval

Operator approved the contained grok-cli/grok-4.5 route with the reply 'yes both' on 2026-12-05 for this head. Same route the operator approved for PR #1464 ('Grok, one attempt') after AGY gemini-4-argon-high returned HTTP 429 quota exhaustion; precedents #1420, #1459, #1464. One audit attempt only; no retry or fallback was used.

Residual: Grok still injects home-level instruction files and the skill-name list as context (no secret values); changing that requires editing ~/.grok/config.toml, which was not authorized. MCP servers start but are unreachable because use_tool/search_tool are disallowed.

## Findings and risks (all OPEN, none above LOW)

| id | severity | status | body |
|---|---|---|---|
| F1-L3-coverage | INFO | OPEN | L3 path rules correctly broaden secret dotted variants (.env.production), .github/actions/, and auth-family directory/basename tokens; negative cases (author.py, PLAN-AUTH directory names) remain non-L3 in the provided tests. |
| F2-L0-tightening | INFO | OPEN | L0 proof/task-packet classification and _PROOF_ONLY_ALLOWED now require _SAFE_SEG segments, blocking '.', '..', empty, and non-text proof payloads; critical PR1447-style proof paths remain L0 per tests. |
| F3-fail-closed-ranking | INFO | OPEN | max_lane raises on unknown lane tokens; evaluate() fails closed on empty path sets to _DEFAULT_LANE with an explicit note and model_audit_required. |
| L0-vs-allowlist-breadth | LOW | OPEN | classify_path L0 still admits any safe-segment *.txt|*.json|*.md under proof/<pkg>/, while _PROOF_ONLY_ALLOWED remains a narrower named-artifact closure. Residual mismatch is reduced versus prior arbitrary-depth/script acceptance but is not fully eliminated. |

## Auditor return (verbatim JSON)

```json
{
  "status": "completed",
  "verdict": "PASS_WITH_RISKS",
  "findings": [
    {
      "id": "F1-L3-coverage",
      "severity": "info",
      "summary": "L3 path rules correctly broaden secret dotted variants (.env.production), .github/actions/, and auth-family directory/basename tokens; negative cases (author.py, PLAN-AUTH directory names) remain non-L3 in the provided tests."
    },
    {
      "id": "F2-L0-tightening",
      "severity": "info",
      "summary": "L0 proof/task-packet classification and _PROOF_ONLY_ALLOWED now require _SAFE_SEG segments, blocking '.', '..', empty, and non-text proof payloads; critical PR1447-style proof paths remain L0 per tests."
    },
    {
      "id": "F3-fail-closed-ranking",
      "severity": "info",
      "summary": "max_lane raises on unknown lane tokens; evaluate() fails closed on empty path sets to _DEFAULT_LANE with an explicit note and model_audit_required."
    },
    {
      "id": "L0-vs-allowlist-breadth",
      "severity": "low",
      "summary": "classify_path L0 still admits any safe-segment *.txt|*.json|*.md under proof/<pkg>/, while _PROOF_ONLY_ALLOWED remains a narrower named-artifact closure. Residual mismatch is reduced versus prior arbitrary-depth/script acceptance but is not fully eliminated."
    }
  ],
  "risks": [
    "validation_status=NOT_RUN: tests in tests/governance/test_validate_change_contract_lanes.py were not executed in this embedded audit (tools disabled; candidate not checked out).",
    "_DEFAULT_LANE is referenced by evaluate() but not defined in the supplied diff; behavior is pinned only by the new empty-set test expecting non-L0 and model_audit_required=true.",
    "Overlapping legacy L3 auth/oauth/permission/migrate rule plus new auth token rules may over-classify some benign paths; covered negatives are limited to the listed cases.",
    "Diff-only review without full-file/provenance workflow receipts beyond the trusted SHA pair; fail-closed residual uncertainty remains on unshown helpers."
  ],
  "rationale": "PR 1466 at head 9b2a84968f65adb54b3c0178cda979b89c591721 (base e096156650d49c41a32252fd23dd5600a79637d3) changes only scripts/governance/validate_change_contract.py and adds tests/governance/test_validate_change_contract_lanes.py. The diff is a fail-closed hardening of lane classification: stronger L3 secret/CI-action/auth matching, safer L0 proof segment grammar that rejects traversal and non-artifact proof files, unknown-lane ValueError in max_lane, and empty-change-set escalation in evaluate(). Accompanying pure-function tests encode the three stated defects (F1–F3) with positive and negative cases, including retention of critical proof-only paths at L0. No instruction-like content was reported by the deterministic scanner. Concrete static review supports acceptance with residual risks because validation was not run and a small L0-versus-allowlist breadth gap plus unseen _DEFAULT_LANE definition remain.",
  "inspected_paths": [
    "scripts/governance/validate_change_contract.py",
    "tests/governance/test_validate_change_contract_lanes.py"
  ],
  "evidence_refs": [
    "trusted:repo=DDD-Enterprises/dopemux-mvp",
    "trusted:pr=1466",
    "trusted:head_sha=9b2a84968f65adb54b3c0178cda979b89c591721",
    "trusted:base_sha=e096156650d49c41a32252fd23dd5600a79637d3",
    "diff:scripts/governance/validate_change_contract.py:_SAFE_SEG,_PROOF_L0_ARTIFACT,_PATH_RULES L3/L0 updates",
    "diff:scripts/governance/validate_change_contract.py:max_lane unknown-token ValueError",
    "diff:scripts/governance/validate_change_contract.py:evaluate empty lanes -> _DEFAULT_LANE",
    "diff:scripts/governance/validate_change_contract.py:_PROOF_ONLY_ALLOWED uses _SAFE_SEG",
    "diff:tests/governance/test_validate_change_contract_lanes.py:F1/F2/F3 parametrized cases",
    "meta:instruction_like_scan_summary.detected=false"
  ],
  "validation_status": "NOT_RUN"
}
```
