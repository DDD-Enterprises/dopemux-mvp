# AUDITOR REPORT — PR #1464 L3 embedded audit (TP-DMX-PR1464-L3-AUDIT-002)

- **Auditor**: grok 1.0.100 (a43f92cc35ed) [stable], `grok-4.5` (`--effort high`), operator-approved fallback route; empty tool list, replaced system prompt, sealed cwd holding only the prompt; prompt built by `scripts/audit/pal_clink_runner.py --build-prompt` (proof/** excluded)
- **Implementer**: Claude Code (Anthropic Claude); runner and model family differ from the auditor's.
- **Audited head**: `4534e6f7193a06d684a0543ff6c7a94e5dd97013` · **Base**: `93050d135ffc2592000c1d0edef82b2912935525` (main)
- **Verdict**: **PASS_WITH_RISKS**
- **Observed identity**: grok session `01a245af-551f-7681-9ef4-efb2fba02e4a`, `current_model_id=grok-4.5`, `reasoning_effort=high`
- **Containment**: init tools `[]`; tool_use blocks `[]`; session tool_definitions `[]`; system prompt replaced: True; sealed dir before/after `['AUDIT_PROMPT.txt']` / `['AUDIT_PROMPT.txt']`
- **Instruction-like scan**: detected=False, matches=0
- **Supersedes**: TP-DMX-PR1464-L3-AUDIT-001 (audited pre-review head 7908ae81c)

## Route approval

Operator chose 'Grok, one attempt' in Claude Code desktop session f10afffd-f9c0-4a2e-86ad-17f8109a3a3a for the head created by the Codex review fixes; same contained route the operator approved on 2026-10-22 ('Use Grok') after AGY gemini-4-argon-high returned HTTP 429. Precedents PR #1420, #1459 and TP-DMX-PR1464-L3-AUDIT-001.

Residual: Grok still injects home-level instruction files and the skill-name list as context (no secret values); changing that requires editing ~/.grok/config.toml, which was not authorized. MCP servers start but are unreachable because use_tool/search_tool are disallowed.

## Findings and risks (all OPEN, none above LOW)

| id | severity | status | body |
|---|---|---|---|
| F-001 | INFO | OPEN | scripts/check_docs_filename_hygiene.py — Apply path fail-closes before any rename when planned sources are missing (_exists_exact + FileNotFoundError), journals planned/temp/final with fsync, and adds --repair with conflict-first classification, sha256 checks, and relative-path / no-.. journal validation. |
| F-002 | INFO | OPEN | scripts/check_docs_filename_hygiene.py — Plain-ref rewrite moved to a single longest-key regex with whole-token boundaries, optional ./ prefix handling, strict UTF-8 bytes round-trip, non-UTF-8 skip+warn, and exclusion of .worktrees/ and .claude/worktrees/. |
| F-003 | INFO | OPEN | tests/scripts/test_docs_filename_hygiene_apply.py — New tmp_path-only suite covers missing-source fail-closed apply, token rewrite edges, CRLF/BOM preservation, non-UTF-8 skip, crash→journal→repair idempotency, truncated/corrupt/traversal journals, multi-conflict refusal, and CLI --repair acceptance. |
| F-004 | LOW | OPEN | scripts/check_docs_filename_hygiene.py — run_repair invokes rewrite_links_and_indices with old_text_by_path={}; behavior may diverge from --apply for placement/index rewrites that depend on pre-move text snapshots. |
| F-005 | LOW | OPEN | scripts/check_docs_filename_hygiene.py — main() resolves --repair JOURNAL via (repo_root / args.repair).resolve() without requiring the journal file to remain under repo_root after resolve (operator-supplied recovery path trust). |
| F-006 | INFO | OPEN | Embedded auditor could not execute the new tests or CI; behavioral claims rest on static diff review only. |

## Auditor return (verbatim JSON)

```json
{
  "status": "completed",
  "verdict": "PASS_WITH_RISKS",
  "findings": [
    {
      "severity": "info",
      "path": "scripts/check_docs_filename_hygiene.py",
      "summary": "Apply path fail-closes before any rename when planned sources are missing (_exists_exact + FileNotFoundError), journals planned/temp/final with fsync, and adds --repair with conflict-first classification, sha256 checks, and relative-path / no-.. journal validation."
    },
    {
      "severity": "info",
      "path": "scripts/check_docs_filename_hygiene.py",
      "summary": "Plain-ref rewrite moved to a single longest-key regex with whole-token boundaries, optional ./ prefix handling, strict UTF-8 bytes round-trip, non-UTF-8 skip+warn, and exclusion of .worktrees/ and .claude/worktrees/."
    },
    {
      "severity": "info",
      "path": "tests/scripts/test_docs_filename_hygiene_apply.py",
      "summary": "New tmp_path-only suite covers missing-source fail-closed apply, token rewrite edges, CRLF/BOM preservation, non-UTF-8 skip, crash→journal→repair idempotency, truncated/corrupt/traversal journals, multi-conflict refusal, and CLI --repair acceptance."
    }
  ],
  "risks": [
    {
      "severity": "low",
      "path": "scripts/check_docs_filename_hygiene.py",
      "summary": "run_repair invokes rewrite_links_and_indices with old_text_by_path={}; behavior may diverge from --apply for placement/index rewrites that depend on pre-move text snapshots."
    },
    {
      "severity": "low",
      "path": "scripts/check_docs_filename_hygiene.py",
      "summary": "main() resolves --repair JOURNAL via (repo_root / args.repair).resolve() without requiring the journal file to remain under repo_root after resolve (operator-supplied recovery path trust)."
    },
    {
      "severity": "info",
      "summary": "Embedded auditor could not execute the new tests or CI; behavioral claims rest on static diff review only."
    }
  ],
  "rationale": "PR 1464 at 4534e6f7193a06d684a0543ff6c7a94e5dd97013 hardens docs filename --apply/--repair with fail-closed missing-source handling, durable rename journaling, sha-verified conflict-aware repair, safer whole-path reference rewriting, and UTF-8/worktree safety. Diff-reviewed changes and accompanying tests align with that intent; no high-severity defect identified in the supplied unified diff. Residual risks are the empty old_text_by_path repair rewrite path, unconstrained journal file resolve, and NOT_RUN validation, so the verdict is PASS_WITH_RISKS rather than PASS.",
  "inspected_paths": [
    "scripts/check_docs_filename_hygiene.py",
    "tests/scripts/test_docs_filename_hygiene_apply.py"
  ],
  "evidence_refs": [
    "repo:DDD-Enterprises/dopemux-mvp",
    "pr:1464",
    "head_sha:4534e6f7193a06d684a0543ff6c7a94e5dd97013",
    "base_sha:93050d135ffc2592000c1d0edef82b2912935525",
    "diff:scripts/check_docs_filename_hygiene.py:_exists_exact,_append_journal,apply_renames,run_repair,_compile_path_ref_pattern,_rewrite_plain_path_refs,parse_args/--repair",
    "diff:tests/scripts/test_docs_filename_hygiene_apply.py:F1-F4 and review follow-up cases",
    "instruction_like_scan_summary:detected=false,match_count=0"
  ],
  "validation_status": "NOT_RUN"
}
```
