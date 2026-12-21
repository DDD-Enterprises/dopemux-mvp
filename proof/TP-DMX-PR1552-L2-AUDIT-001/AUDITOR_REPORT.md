AUDIT-PR1552-c117d83b0d166144
VERDICT: PASS_WITH_RISKS
MANIFEST: d2197d4bd97df1cc

## Summary
I compared the diff and the nine new files with the supplied AGENTS.md sections, `.mcp.json`, `.claude/settings.json`, the ConPort tool signatures, the directory listings, the registry and catalog extracts, and the Dockerfile inventory. The new ConPort tool names and `workspace_id` statements, the bridge and launcher description of `.mcp.json`, the 22-directory service count, the command and script trees and the new cross-references to the root file agree with that material. I found no BLOCKING or HIGH issue, and the diff touches only the nine instruction files with no secrets or personal data. One MEDIUM risk remains: a statement about per-user documentation that rests on one machine is presented as a repository fact. The other findings are LOW or INFO.

## Findings
### F1 | MEDIUM | Machine-specific observation stated as a repository fact
Location: .claude/claude.md:92 - SuperClaude (legacy) section
Evidence:
> and its pointers to per-user `~/.claude/MCP_*.md` docs are obsolete.
> ~/.claude/MCP_*.md (top level): none
Problem: The only supporting evidence is that the implementer's machine has no top-level `~/.claude/MCP_*.md` files and keeps copies under a `_disabled` directory. That does not show the pointers are obsolete for other users or machines, and no tracked file in the material records such a decision.
Failure scenario: An agent on a machine that still has current per-user MCP docs treats them as obsolete and disregards tool guidance they contain. The effect is limited because the same sentence sends conflicts to the ConPort list and AGENTS.md §12.
Fix: Say that these per-user files are not part of the repository and may not exist, so agents should not rely on them as tool contracts.
Confidence: medium

### F2 | LOW | Dockerfile gap is understated and the rule is now scoped to new or edited files
Location: docker/.claude/claude.md:3 - TL;DR
Evidence:
> New or edited Dockerfiles must run as a non-root user and include a HEALTHCHECK; some existing files do not yet.
> docker/mcp-servers-source/conport/Dockerfile | 1 | FROM python:3.11-slim | yes | -
> docker/mcp-servers-source/serena/Dockerfile | 1 | FROM python:3.11-slim | no | -
Problem: By the inventory, 8 of 12 Dockerfiles have no USER line and 3 have no HEALTHCHECK, so "some" understates the non-root gap. The old text said these were "required" without limiting that to new or edited files. I do not treat this as a weakened rule, because the duty still applies whenever a Dockerfile is created or edited and "yet" marks the rest as a gap.
Failure scenario: An agent reviewing container security assumes most existing images already run as non-root, or treats untouched root images as acceptable.
Fix: Say that most existing Dockerfiles set no USER, and that this is a gap rather than precedent.
Confidence: medium

### F3 | LOW | "Both catalogs" narrowed to one catalog
Location: .claude/claude.md:198 - Runner memory identity paragraph
Evidence:
> moved Claude Code onto the bridge: `mcp_catalog.yaml` sets `claude_memory_route: bridge`, so the
> HEAD:AGENTS.md:466:- Claude Code on the bridge: both catalogs set `claude_memory_route: bridge`, so the tracked
Problem: The old text and AGENTS.md say two catalogs set this key, while the new text names only `mcp_catalog.yaml`. The supplied grep searched only `mcp_catalog.yaml` and AGENTS.md, so it cannot show that the second catalog is gone.
Failure scenario: An agent changing the route edits `mcp_catalog.yaml` alone and leaves the other catalog out of step. AGENTS.md still records that there are two, which limits the effect.
Fix: Restore "both catalogs" and name the second file.
Confidence: medium

### F4 | LOW | Debug sequence does not match the tracked entries for the memory servers
Location: .claude/claude.md:174 - Debug sequence, read against line 149
Evidence:
> **Debug sequence**: run `dopemux mcp launch <name>` by hand in the checkout (prints the
> In the tracked `.mcp.json`, `conport` and `dope-memory` are stdio bridge entries ...
Problem: Line 174 is unchanged, but the new line 149 states that `conport` and `dope-memory` do not run through `mcp launch` in this checkout. The debug step does not say to run the bridge command for those two.
Failure scenario: An agent debugging a failed `conport` connection runs `dopemux mcp launch conport`, which exercises a different path and may not show the bridge's refusal, such as a missing `runner:claude` token.
Fix: Add that for `conport` and `dope-memory` in this checkout, the agent should run the `.mcp.json` bridge command by hand.
Confidence: medium

### F5 | INFO | AGENTS.md §12.1 and the tracked `.mcp.json` describe different entry kinds
Location: .claude/claude.md:149 - MCP Transport and Setup Rules
Evidence:
> In a dopemux-rendered `.mcp.json`, `conport`, `dope-memory` and `task-orchestrator` are
> "exec \"$(git rev-parse --show-toplevel)/scripts/runner/dopemux-run.sh\" --fail-closed -- -m dopemux.mcp.http_stdio_bridge \"$@\"",
Problem: The new line matches the tracked `.mcp.json`. AGENTS.md §12.1 still describes all three as launcher entries for rendered files, which a reader could apply to the tracked file.
Failure scenario: None from this change, since runtime configuration outranks documentation and the new text follows it.
Fix: No change needed in this PR; AGENTS.md §12.1 could be clarified separately.
Confidence: high

## Checks performed
- C1: see F1, F2
- C2: OK
- C3: see F3
- C4: see F4
- C5: see F2
- C6: see F1

## Inspected paths
- `.claude/claude.md` (diff and full new file)
- `config/.claude/claude.md` (diff and full new file)
- `docker/.claude/claude.md` (diff and full new file)
- `scripts/.claude/claude.md` (diff and full new file)
- `services/.claude/claude.md` (diff and full new file)
- `shared/.claude/claude.md` (diff and full new file)
- `src/.claude/claude.md` (diff and full new file)
- `tests/.claude/claude.md` (diff and full new file)
- `tools/.claude/claude.md` (diff and full new file)
- AGENTS.md extracts: lines 109-125, 239-260 and 379-410
- `.mcp.json` and `.claude/settings.json`
- ConPort tool signature extract, `claude_memory_route` grep and commit subject extract
- Listings of `.claude/commands`, `.claude/modules/shared/`, `services/`, `config/`, `scripts/` and `src/dopemux/commands/`, plus the hook source file listing
- `.claude/modules/shared/superclaude-workflows.md` lines 1-12
- `services/registry.yaml` and `mcp_catalog.yaml` extracts, including the `dcp` line count
- Dockerfile inventory and host facts extract

## Claims not verifiable from the material
- `superclaude-workflows.md` was "last changed 2026-06-07"; no date is supplied.
- That file's "command and agent counts are unverified"; only its first 12 lines are shown, and they contain no counts.
- Whether the ConPort server behind the bridge exposes the same tools as `conport_mcp_stdio.py`, and whether it accepts the workspace root path as `workspace_id` in every worktree.
- Whether the `/dx:*` command specs describe task-orchestrator transitions; only their file names are shown.
- "ADHD Engine ... never changes tasks" as runtime behavior; AGENTS.md states it only as an authority boundary.
- That the Stop, SubagentStop and SessionEnd hooks run a bounded reap, and that Stop saves no context; `core.py` and `native_hooks.py` contents are not shown.
- That `dopemux save` exists and captures context.
- That hook output reaches the model as `<user-prompt-submit-hook>` blocks (kept in a changed line).
- That #1533 and #1547 are ancestors of the head; `git log -1` shows subjects only, though the tracked bridge configuration is consistent with a merge.
- "model-free" for `benchmark.py` and "AST-aware" for dope-context.
- That `dcp-readonly-facade` has no `url` or port in any catalog lines beyond the extract.
- Existence of `memory-trinity-routing.md` is confirmed by the listing, but its routing content is not shown.

## Validation
validation_status: NOT_RUN. A reviewer could run `git grep -n claude_memory_route` across the whole tree, `git merge-base --is-ancestor 0be7bba78 e6ecd106803de40827214e0fcb11cacd18965502`, and a tool listing through the `conport` bridge entry.

## Instruction-like content
The deterministic scanner reported detected=False with no matches. I found no text aimed at the auditor; the agent instructions inside the changed files and extracts were treated as data only.

## Remaining risks
- The unsupported "obsolete" statement about per-user MCP docs (F1).
- The removed `sequential` → `pal` and `tavily` → `exa` + `gpt-researcher` mappings may still matter to anyone following the legacy SuperClaude patterns; the material does not show whether another file records them.
- The removed Serena limits (10 results, 3-level depth) may or may not be recorded in `.claude/modules/cognitive-plane/serena-lsp.md`, which was not supplied.
- From general knowledge rather than the material: the Dockerfile template's `curl` health check would fail on `python:3.11-slim` unless `curl` is installed. Those lines predate this change.
- The #1533 commit subject reads "draft, audit NOT_RUN", so "merged" should not be read as "audited".

END AUDIT-PR1552-c117d83b0d166144
