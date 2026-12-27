# AUDITOR REPORT — PR #1445 L2 embedded audit (TP-DMX-PR1445-L2-AUDIT-001)

- **Auditor**: Grok CLI (grok 2.0.25 (d45bc0d81417, public 1.0.116) [unified]), `grok-4.7`, contained with `init.tools == []`
- **Implementer**: Claude Code only (Anthropic Claude), a different runner and model family
- **Audited head**: `85f846f26c75cf8dde87857b32d0e2385af4701a` · **Base**: `1deb93fdd3d701700c3452de3170409955c336b4` (origin/main when the prompt was built; the head contains it)
- **Subject**: the net change of the branch against that base, excluding `proof/**`: sha256 `23faeb5143bb02e1d468ca36a954e90afaee2d8205d613af7ddcd1fc45fb2a1d` (29 files), plus read-only context at the head; end nonce, subject hash and head echoed correctly
- **Verdict**: **PASS_WITH_RISKS**, 6 non-blocking findings (N-1 HIGH, N-2 MEDIUM, N-3 MEDIUM, N-4 LOW, N-5 LOW, N-6 INFO) · checks 1 and 3 UNKNOWN · validation inside the audit: NOT_RUN (no tools)
- **Lane**: L2 (change-contract validator)
- **Instruction-like scan** (trusted scanner): detected=False, matches=0
- **Evidence label**: **AUDITOR_WRITTEN_RAW_RETAINED**: the raw Grok stream (redacted per REDACTIONS.md), stderr and the tool probe are in `review_bundle/`
- **Route caveat**: the CLI auto-updated to `grok 2.0.25 (d45bc0d81417, public 1.0.116) [unified]` and warned that the replaced system prompt is not applied to grok-4.7 on Cursor-managed inference; containment held by the empty tool list (see `review_bundle/GROK_RUN_RECORD.md`)

## What the PR does

Repairs the slash commands under `.claude/commands/` that named ConPort tools, statuses, scripts and models that do not exist: live
ConPort SSE tool names and argument shapes, schema statuses, research and `dx_session` records kept in custom data, dead scripts and
tools removed or repointed, `mcp__pal__` becomes `mcp__pal-stdio__`, the dead `/zen` commands deleted, Claude model pins refreshed. It
adds a drift gate (`tests/arch/test_claude_command_references.py`) with negative controls, points `_CONPORT_TOOL_SNAPSHOT` at the 17 live
tools, and rewrites the matching paragraph of the MCP integration guide.

## Operator approval of the audit route

"Audit #1445" 2026-12-27T11:08:53Z (contained Grok grok-4.7), "Accept, build bundle" 2026-12-27T14:30:39Z (accept N-1..N-6, build the bundle without a re-audit). Claude Code session c311455f.

## Auditor return (verbatim JSON; the one home-directory path in the N-1 quote is shown as `~`)

```json
{
  "verdict": "PASS_WITH_RISKS",
  "subject_sha256": "23faeb5143bb02e1d468ca36a954e90afaee2d8205d613af7ddcd1fc45fb2a1d",
  "head": "85f846f26c75cf8dde87857b32d0e2385af4701a",
  "end_nonce": "1c320bc9063c74f8a2ac41fa",
  "findings": [
    {
      "id": "N-1",
      "severity": "HIGH",
      "file": ".claude/commands/dx/implement.md",
      "line_or_hunk": "Step 1 get_progress hunk; Step 2.2 save_custom_data hunk",
      "quote": "Use mcp__conport__get_progress with workspace_id \"~/code/dopemux-mvp\" and limit 100",
      "problem": "Progress reads and updates still target the hardcoded workspace ~/code/dopemux-mvp, while the new session writes use workspace_id \"$(git rev-parse --show-toplevel)\". Before this change both sides used the same hardcoded workspace. On any checkout whose toplevel is not that path, the task lookup and the session record address different workspaces. The path itself is pre-existing; the split is introduced by this change.",
      "failure_scenario": "Repo checked out at /tmp/dopemux-mvp -> get_progress queries workspace ~/code/dopemux-mvp and can miss or select the wrong task, while save_custom_data stores dx_session/last_session under /tmp/dopemux-mvp, so /dx:next and /dx:context read a session for a task list from another workspace.",
      "fix": "Use the same workspace expression, \"$(git rev-parse --show-toplevel)\", for every get_progress and update_progress call in dx/implement.md, and extend the drift gate so progress calls cannot keep a fixed workspace while the paired session record uses the git toplevel.",
      "blocking": false
    },
    {
      "id": "N-2",
      "severity": "MEDIUM",
      "file": ".claude/commands/research-report.md",
      "line_or_hunk": "resolve research_id hunk; same skip text in dx/context.md and dx/next.md",
      "quote": "If neither is available (the read returns `Not found`), tell me to run `/research-deep \"...\"` first and stop.",
      "problem": "The commands treat a missing custom-data record as a tool result containing `Not found`. The SSE tool get_custom_data calls _get_json, which does resp.raise_for_status(). The REST handler returns HTTP 404 with {\"error\": \"Not found\"}, so the MCP call raises instead of returning that body. The specified skip or stop branch does not match the live error.",
      "failure_scenario": "/research-report with no argument and no research/last_research row -> get_custom_data raises on HTTP 404 rather than returning `Not found`, so the command does not follow its written stop path. The same mismatch hits the optional ConPort phase in /dx:context and /dx:next when no session has been saved.",
      "fix": "Tell the commands to treat a failed get_custom_data call, or an error whose text indicates the record is missing, as absence, and keep the success path reading record.value only after a successful response.",
      "blocking": false
    },
    {
      "id": "N-3",
      "severity": "MEDIUM",
      "file": "tests/arch/test_claude_command_references.py",
      "line_or_hunk": "check_mcp_tool_refs",
      "quote": "if server in captured and tool not in captured[server]:",
      "problem": "The drift gate checks that a captured server's tool name exists, plus a few narrow payload, status, and shared-record shapes. It does not check ConPort argument keys against server.py. A command can name a live tool and still pass a key the tool rejects, such as query_text, status_filter, or summary. The current fully shown calls use the live keys, so this hole does not by itself show a present bad call, but a regression of the argument shapes this PR repairs would stay green.",
      "failure_scenario": "A command is edited back to mcp__conport__search_content with query_text, or log_decision with summary and no topic/decision -> check_mcp_tool_refs returns [] because the tool name is captured, and the suite passes while the live tool rejects the call.",
      "fix": "Parse ConPort call arguments in the command files and require the keys server.py declares, including updates for update_progress and query for search_content, with a negative control that fails on query_text, status_filter, and summary.",
      "blocking": false
    },
    {
      "id": "N-4",
      "severity": "LOW",
      "file": "tests/arch/test_claude_command_references.py",
      "line_or_hunk": "check_progress_statuses / _STATUS_ARG",
      "quote": "_STATUS_ARG = re.compile(r'\"?\\bstatus\"?\\s*[:=]\\s*\"([A-Z][A-Z_]*)\"')",
      "problem": "Status checking only sees a quoted uppercase value within 300 characters after a progress tool name. dx/implement.md Step 4.2 writes \"status\": STORED_STATUS, which this regex does not see. The mapping table currently stores only schema values, so the live command is safe, but an unquoted or out-of-window bad status would not fail the gate.",
      "failure_scenario": "Step 4.2 is changed to \"status\": USER_SELECTED_STATUS and the user answers DONE -> the database CHECK rejects DONE, while check_progress_statuses still returns [] because STORED_STATUS-style tokens are unquoted.",
      "fix": "Also flag progress status assignments whose value is not a quoted member of the schema set, or require the stored status to be a quoted schema literal.",
      "blocking": false
    },
    {
      "id": "N-5",
      "severity": "LOW",
      "file": "docs/02-how-to/mcp-integration-guide.md",
      "line_or_hunk": "Drift-gate coverage paragraph",
      "quote": "checks `mcp__<server>__<tool>` and `/mcp <server> <tool>` references against every captured (live/seed) tool list in `mcp_tool_surfaces.json`, plus model pins and `scripts/` paths.",
      "problem": "The paragraph is accurate for the checks it names, and it correctly says stdio tool names cannot be verified. It omits that the same test also checks unknown servers, update_context payload keys, progress statuses, and the research/dx_session record shapes. The omission understates the gate; it does not claim a check the code lacks.",
      "failure_scenario": "A reader treats the paragraph as the full gate contract and assumes a bad progress status or a mismatched last_session key is outside the test, then removes those checks without expecting the documented gate to change.",
      "fix": "Name the server, status, context-payload, and shared-record checks in the same paragraph.",
      "blocking": false
    },
    {
      "id": "N-6",
      "severity": "INFO",
      "file": ".claude/commands/followup.md",
      "line_or_hunk": "log_progress JSON hunk",
      "quote": "\"description\": \"[followup] followup:<slug> <follow-up text>\"",
      "problem": "The live log_progress tool has no linked_item_type or linked_item_id. Dropping those keys is required for the call to match the tool. The follow-up slug now survives only inside the description, which the implementer disclosed. This is a capability loss, not a rejected call.",
      "failure_scenario": "A later command looks up the follow-up by a custom_data id followup:<slug> -> no such link exists, and only a description substring remains.",
      "fix": "If the link is still required, store it with save_custom_data under an agreed category and key, and say so in followup.md.",
      "blocking": false
    }
  ],
  "checks": {
    "1": "UNKNOWN \u2014 Every ConPort call whose arguments are in the diff uses a live SSE tool and the keys server.py declares, including update_progress.updates, log_decision topic/decision/rationale, get_progress status, search_content workspace_id/query, and save/get_custom_data; the unchanged save_custom_data JSON bodies in caveat.md and scratch.md are not in the supplied hunks, so those two payloads cannot be confirmed.",
    "2": "PASS \u2014 The changed commands store only PLANNED, IN_PROGRESS, COMPLETED, and BLOCKED, and /dx:implement maps DONE to COMPLETED and CONTEXT_SWITCH to PLANNED before the write.",
    "3": "UNKNOWN \u2014 research/last_research and dx_session/last_session use the same workspace expression, category, key, and fields, get_custom_data returns value for a category-and-key read, and Step 4.5 resends the Step 2.2 fields; the caveat and scratch write category and key are not visible in the supplied text.",
    "4": "PASS \u2014 The head command list and the derived mcp token list contain no zen, zen-continue, mcp__pal__, sequential_thinking, or task-master-ai reference, and the changed commands no longer name adr_new.py, docs_manifest.py, or set-profile.sh.",
    "5": "PASS \u2014 The gate's tool, server, model, script, status, context-payload, and shared-record checks are offline, rooted at the test file, and backed by negative controls that fail if those checks stop reporting; ConPort argument keys are mostly unchecked, which is recorded as N-3 and does not by itself show a current dead tool name passing.",
    "6": "PASS \u2014 _CONPORT_TOOL_SNAPSHOT contains exactly the 17 names registered with @mcp.tool() in server.py and the 17 conport tools in mcp_tool_surfaces.json, and the shown consumer matches command tool names against that snapshot rather than the old conport_* names.",
    "7": "PASS \u2014 The diff adds no secret, token, email, or new home path; ~/code/dopemux-mvp remains only on dx/implement.md lines that already contained it, and the rewritten docs paragraph matches the 17-name snapshot and the disclosed stdio capture hole.",
    "8": "PASS \u2014 No further blocking defect is visible in the diff; the remaining risks are the new workspace split in /dx:implement, the Not found handling, and the unverified caveat and scratch write bodies."
  },
  "coverage": {
    "code_files_reviewed": [
      ".claude/commands/adr-new.md",
      ".claude/commands/bootstrap.md",
      ".claude/commands/caveat.md",
      ".claude/commands/decision.md",
      ".claude/commands/doc-new.md",
      ".claude/commands/doc-pull.md",
      ".claude/commands/dx/context.md",
      ".claude/commands/dx/implement.md",
      ".claude/commands/dx/next.md",
      ".claude/commands/dx/note.md",
      ".claude/commands/followup.md",
      ".claude/commands/mem-query.md",
      ".claude/commands/mem-search.md",
      ".claude/commands/mem/save.md",
      ".claude/commands/mem/summarize.md",
      ".claude/commands/pattern.md",
      ".claude/commands/plan-tasks.md",
      ".claude/commands/plan.md",
      ".claude/commands/research-deep.md",
      ".claude/commands/research-report.md",
      ".claude/commands/runbook-update.md",
      ".claude/commands/safe.md",
      ".claude/commands/scratch.md",
      ".claude/commands/search-decisions.md",
      ".claude/commands/zen-continue.md",
      ".claude/commands/zen.md",
      "docs/02-how-to/mcp-integration-guide.md",
      "src/dopemux/mcp/fleet_catalog.py",
      "tests/arch/test_claude_command_references.py"
    ],
    "code_files_not_reviewed": [],
    "context_reviewed": "ALL"
  },
  "auditor_model": "grok-4.7"
}
```

## Checks

- **Check 1**: UNKNOWN — Every ConPort call whose arguments are in the diff uses a live SSE tool and the keys server.py declares, including update_progress.updates, log_decision topic/decision/rationale, get_progress status, search_content workspace_id/query, and save/get_custom_data; the unchanged save_custom_data JSON bodies in caveat.md and scratch.md are not in the supplied hunks, so those two payloads cannot be confirmed.
- **Check 2**: PASS — The changed commands store only PLANNED, IN_PROGRESS, COMPLETED, and BLOCKED, and /dx:implement maps DONE to COMPLETED and CONTEXT_SWITCH to PLANNED before the write.
- **Check 3**: UNKNOWN — research/last_research and dx_session/last_session use the same workspace expression, category, key, and fields, get_custom_data returns value for a category-and-key read, and Step 4.5 resends the Step 2.2 fields; the caveat and scratch write category and key are not visible in the supplied text.
- **Check 4**: PASS — The head command list and the derived mcp token list contain no zen, zen-continue, mcp__pal__, sequential_thinking, or task-master-ai reference, and the changed commands no longer name adr_new.py, docs_manifest.py, or set-profile.sh.
- **Check 5**: PASS — The gate's tool, server, model, script, status, context-payload, and shared-record checks are offline, rooted at the test file, and backed by negative controls that fail if those checks stop reporting; ConPort argument keys are mostly unchecked, which is recorded as N-3 and does not by itself show a current dead tool name passing.
- **Check 6**: PASS — _CONPORT_TOOL_SNAPSHOT contains exactly the 17 names registered with @mcp.tool() in server.py and the 17 conport tools in mcp_tool_surfaces.json, and the shown consumer matches command tool names against that snapshot rather than the old conport_* names.
- **Check 7**: PASS — The diff adds no secret, token, email, or new home path; ~/code/dopemux-mvp remains only on dx/implement.md lines that already contained it, and the rewritten docs paragraph matches the 17-name snapshot and the disclosed stdio capture hole.
- **Check 8**: PASS — No further blocking defect is visible in the diff; the remaining risks are the new workspace split in /dx:implement, the Not found handling, and the unverified caveat and scratch write bodies.

## Team-lead verification

- **N-1**: confirmed against `.claude/commands/dx/implement.md`: reads and updates use a fixed workspace path (lines 33 and 44, a path that was already on main); the session saves use `$(git rev-parse --show-toplevel)` (lines 130 and 296). The split is new in this PR.
- **N-2**: confirmed: the SSE `get_custom_data` calls `_get_json`, which raises on HTTP 404.
- **N-3 to N-6**: accepted as stated by the auditor; none claims a present bad call.
- **Checks 1 and 3 UNKNOWN**: the `save_custom_data` bodies in `caveat.md` and `scratch.md` were outside the supplied hunks and stay unconfirmed.

## Accepted risks (operator, "Accept, build bundle")

- N-1 (HIGH label, non-blocking): /dx:implement reads progress under a fixed workspace but writes the session record under the git toplevel; on any checkout whose toplevel is not that path the task lookup and the session record address different workspaces. Pre-existing path, split introduced by this PR.
- N-2 (MEDIUM): /research-report, /dx:context and /dx:next say a missing custom-data record 'returns Not found', but the live get_custom_data raises on HTTP 404, so the written skip/stop branch does not match the live error.
- N-3 (MEDIUM): the drift gate does not check ConPort argument keys against server.py; a regression to rejected keys would stay green.
- N-4 (LOW): the status check misses an unquoted status token (dx/implement.md Step 4.2 stores STORED_STATUS, schema-valid today).
- N-5 (LOW): the mcp-integration-guide paragraph understates what the gate checks (omits server, status, payload and shared-record checks).
- N-6 (INFO): /followup no longer links its record by custom_data id; the slug survives only in the description (disclosed in the PR).
- Audit checks 1 and 3 are UNKNOWN: the save_custom_data bodies in caveat.md and scratch.md were not in the supplied hunks, so those two payloads are unconfirmed.
- Auditor model identity beyond the init event is UNKNOWN; the audit ran without tools and judged the supplied diff and context only (validation_status NOT_RUN inside the audit).
- The Grok CLI auto-updated to grok 2.0.25 (d45bc0d81417, public 1.0.116) [unified] and warned that the replaced system prompt is not applied to grok-4.7 on Cursor-managed inference; containment held by an empty tool list (init.tools == [], 0 tool uses), not by the system prompt.
- NOT_RUN: live ConPort qualification of the repaired commands; full make test; repo-wide make lint and make type-check. black --check fails on two changed files (the new test and fleet_catalog.py, which also fails at main); black is not run by CI or pre-commit.
- The PR description is stale: it predates the later #1462 content (zen removal, custom-data persistence, status fixes). It is not part of the audited subject.
- One review thread stays open on purpose: it points at the previous per-PR proof bound to an older head; the signed proof for this head answers it.
