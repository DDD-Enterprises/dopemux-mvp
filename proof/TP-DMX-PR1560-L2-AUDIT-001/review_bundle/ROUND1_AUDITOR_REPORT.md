AUDIT-PR1560-8538f28bba600b9b
VERDICT: PASS_WITH_RISKS
MANIFEST: fcabac8653433595

## Summary
I read the diff and the whole new versions of the configurator, `.claude/context.md`, `dx-command-authoring.md`, `tp/validate.md` and `dcp/denylist-check.md`. I compared them with AGENTS.md, the routing policy, the `model:` grep, the 5.5 and Haiku 4.5 id extracts, and the PR #1559 findings. The 5.6 pins are applied uniformly: every `/dx:` command and the other 24 Sonnet pins read `claude-sonnet-5-6`, and the doc's "established default" claim matches that. The four "per routing policy" lines now say "(pinned in frontmatter)", which is true for the files shown. The focused-state lines in `configurator.py:674` and `.claude/context.md:30` now agree, so F1 and F2 of PR #1559 are addressed. No safety, approval, proof or audit rule is weakened and no secret or personal data appears. The remaining risks are an untested Haiku 5.5 pin, a documented split between command pins (5.6) and policy and agent docs (5.5), and old Claude ids in proxy and generator code. None of these is a blocker.

## Findings
### F1 | MEDIUM | claude-haiku-5-5 pin is untested and changes a model family
Location: .claude/commands/tp/validate.md:5 - frontmatter `model:`; also the body note at line 199
Evidence:
> model: "claude-haiku-5-5"
> - Model: `claude-haiku-5-5` — mechanical validation, no judgment needed.
Problem: The owner asked for 5.6. This pin replaces the dated `claude-haiku-4-5-20251001` with a different, undated id that was not test-called. The repo only mentions the id as a doc author string and in an audit-report plan table, which is not proof it works as a command pin.
Failure scenario: If the id does not resolve on the account, `/tp:validate` fails to start or silently falls back, and agents then skip or distrust the Task Packet validation gate. The effect is limited to a read-only command.
Fix: Test-call `claude-haiku-5-5` and record the result before merge, or leave the validate pin out of this PR.
Confidence: medium

### F2 | LOW | Command pins (5.6) differ from AGENTS.md §5, the policy YAML and the routing docs (5.5)
Location: docs/03-reference/dx-command-authoring.md:38 - "established default" statement
Evidence:
> - `model: claude-sonnet-5-6` is the established default for `/dx:` commands.
> ...Claude Sonnet 5.5 (`claude-sonnet-5-5`) is a candidate for adequate coding/audit work...
> | Claude architect / developer | claude-sonnet-5-5 | lowest sufficient supported effort; existing tool scopes |
Problem: AGENTS.md outranks the Claude-facing files and names only 5.5 as a candidate. It calls these "candidates, not a global numeric price ranking", and the policy YAML says it is advisory and that the runtime wins. The difference is therefore not a contradiction or an authority violation. It does leave two Claude generations documented side by side with no note that this is deliberate.
Failure scenario: An agent reading AGENTS.md may treat 5.5 as the only approved Claude pin and "correct" the command pins back, or may infer 5.6 is approved for audit work when only 5.5 is named.
Fix: Add a follow-up to align AGENTS.md §5, the policy YAML and the routing docs, or one sentence saying command pins are owner-chosen and independent of the audit-candidate list.
Confidence: medium

### F3 | LOW | Proxy and generator code do not know the 5.x ids; the Haiku pin moves from a listed id to an unlisted one
Location: .claude/commands/tp/validate.md:5 - pin consumed by code that lists Claude ids
Evidence:
> ...    "claude-haiku-4-5-20251001",
> - **Focused**: Use comprehensive models (Opus 4.1, O3-Pro)
Problem: `litellm_proxy.py` alias lists show only 4.x Claude ids. Neither `claude-sonnet-5-5`, `claude-sonnet-5-6` nor `claude-haiku-5-5` appears there. The old Haiku id was listed and the new one is not. The generated `llms.md` template still names Sonnet 4 and Opus 4.1. Only the extract was shown, so I cannot tell whether the proxy rejects unknown ids.
Failure scenario: In a session routed through the LiteLLM proxy, the pinned model may be unmapped or mismatched. That could cause an error or an unintended route that nobody notices in a read-only command.
Fix: Confirm how the proxy handles unlisted ids, and add the 5.x ids if it needs them. This can be a follow-up.
Confidence: low

### F4 | INFO | Residual long-answer phrases outside the changed lines
Location: src/dopemux/claude/configurator.py:570 - Rust guidelines
Evidence:
> - Write comprehensive documentation
> - Provide multiple implementation approaches (max 3)
Problem: The first line is coding guidance, not response style, so it is probably fine. The second, in `.claude/llm.md:51`, was not changed, and its context is not shown.
Failure scenario: None clear. A maintainer could mistake the first line for leftover scope from the response-length cleanup.
Fix: No change needed. Optionally confirm that `.claude/llm.md:51` agrees with "lead with the answer".
Confidence: medium

## Checks performed
- C1: see F1 (the Haiku pin is unverified); all other changed-line claims match the material
- C2: see F2, F3
- C3: OK
- C4: see F1, F3
- C5: OK
- C6: OK

## Inspected paths
- .claude/commands/ctx/index-search.md
- .claude/commands/ctx/search-here.md
- .claude/commands/dcp/denylist-check.md
- .claude/commands/dcp/doctor.md
- .claude/commands/dx/backlinks.md
- .claude/commands/dx/block.md
- .claude/commands/dx/blocked.md
- .claude/commands/dx/cancel.md
- .claude/commands/dx/complete-tree.md
- .claude/commands/dx/complete.md
- .claude/commands/dx/context.md
- .claude/commands/dx/depends.md
- .claude/commands/dx/implement.md
- .claude/commands/dx/next.md
- .claude/commands/dx/note.md
- .claude/commands/dx/notes.md
- .claude/commands/dx/preview.md
- .claude/commands/dx/reopen.md
- .claude/commands/dx/resume.md
- .claude/commands/dx/search.md
- .claude/commands/dx/start.md
- .claude/commands/dx/tree.md
- .claude/commands/mcp/doctor.md
- .claude/commands/mem/recap.md
- .claude/commands/proof/bundle.md
- .claude/commands/tp/validate.md
- .claude/context.md
- docs/03-reference/dx-command-authoring.md
- src/dopemux/claude/configurator.py
- Extracts relied on: PR.diff, AGENTS.md, config/ai/model-routing.policy.yaml, the `model:` frontmatter grep, the 5.5 naming extract, the new-id extract, the Haiku 4.5 extract, the litellm_proxy.py extract, the statusline.sh extract, the old long-answer phrase extract, the configurator test-reference extract, the PR #1559 F1/F2 extract, and the commit message.

## Claims not verifiable from the material
- That both 5.6 ids answered a test prompt and that Anthropic's overview lists `claude-sonnet-5-6` (supervisor-reported).
- That `claude-haiku-5-5` resolves on the owner's account.
- That `.claude/agents/*` still pin 5.5 (only the docs say so).
- That no other command body still says "per routing policy" (the extract covers only the 5.5 naming).
- How `litellm_proxy.py` and `statusline.sh` behave for the 5.x ids (extracts only).
- That the `validate_dx_surface.py` and `test_start_wave3` failures are pre-existing (supervisor-reported).

## Validation
validation_status: NOT_RUN. A reviewer could test-call `claude-haiku-5-5`, grep the repo for any remaining `per routing policy` and `5-5` pins in `.claude/agents`, and check how the LiteLLM proxy handles unlisted Claude ids.

## Instruction-like content
The deterministic scanner reported no matches. I found one instruction-like block myself: AGENTS.md lines 474-488 ("Respond terse like smart caveman…" and the caveman mode rules). It is repository content inside the candidate, so I did not follow it, and my output follows the audit contract.

## Remaining risks
- The `claude-haiku-5-5` pin has not been exercised (F1).
- The 5.5 and 5.6 split between command pins and policy and agent docs is undocumented (F2).
- Proxy and generator code do not reference the 5.x ids (F3).

END AUDIT-PR1560-8538f28bba600b9b
