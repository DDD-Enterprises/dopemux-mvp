AUDIT-PR1552-5d71d32a9c4ddd5d
VERDICT: FAIL
MANIFEST: 5142e8f8da2d6085

## Summary
I compared the diff and the nine new files with the AGENTS.md extracts, `.mcp.json`, `.claude/settings.json`, the ConPort tool list, the tree listings and the Dockerfile inventory. Many corrections check out, including the service directory count of 22, the two added command files, the eight listed ConPort tool names, the dope-memory and dope-context ports, and the tracked `.mcp.json` entry types. The change fails on one point: `docker/.claude/claude.md` turns a required non-root and HEALTHCHECK standard into a preference and a norm, which weakens a security rule (F1). The other findings are a letter-case mismatch in the new cross-references, a removed ConPort workspace convention, a pointer to a stale module and several claims the material does not support.

## Findings
### F1 | BLOCKING | Non-root and HEALTHCHECK requirement downgraded
Location: docker/.claude/claude.md:3 - TL;DR
Evidence:
> -> **TL;DR**: Multi-stage builds, non-root users, HEALTHCHECK required. Use compose files for different stacks. MCP servers in `mcp-servers/`.
> ...HEALTHCHECK is the norm, prefer a non-root user. Use compose files for different stacks...
Problem: The old text made non-root users and HEALTHCHECK required. The new text says "prefer" and "is the norm". Describing how existing Dockerfiles look does not justify relaxing the standard for new ones. It also conflicts with "Always include health check" in the same file and "Include HEALTHCHECK in Dockerfile" in `services/.claude/claude.md`. The `USER app` line in the template softens the effect but does not state a requirement.
Failure scenario: An agent writing or editing a Dockerfile treats running as root as acceptable and omits `USER`, producing a root container that the previous rule would have prevented.
Fix: Keep the accurate description of build stages, but restore the rule, for example: "New or edited Dockerfiles must run as a non-root user and include HEALTHCHECK; some existing files do not yet."
Confidence: high

### F2 | MEDIUM | New references use the wrong letter case for the root file
Location: tests/.claude/claude.md:41 - also the "Inherits" line in all eight nested files and src/.claude/claude.md:53
Evidence:
> **Inherits**: root `.claude/CLAUDE.md`
> Commands: see the root `.claude/CLAUDE.md` (Commands & Environment).
Problem: The tracked root file is `.claude/claude.md`. `.claude/CLAUDE.md` does not match it on a case-sensitive filesystem. The test commands and CLI conventions removed from the nested files are now reachable only through this reference.
Failure scenario: An agent on Linux or in CI tries to read `.claude/CLAUDE.md`, gets "not found", and proceeds without the Makefile commands or the `pytest.ini` rule.
Fix: Write `.claude/claude.md` in every new reference.
Confidence: high

### F3 | MEDIUM | ConPort workspace_id convention removed
Location: .claude/claude.md:deleted - ConPort section, new lines 86-88
Evidence:
> -# Workspace ID for ALL ConPort calls
> -WORKSPACE_ID="<workspace_root>"
> async def get_context(workspace_id: str) -> str:
Problem: ConPort tools such as `get_context` and `get_recent_activity` require `workspace_id`. The change removes both statements of what value to pass, and the new files give no replacement. The added reference to `memory-trinity-routing.md` may cover it, but that file is not in the material.
Failure scenario: An agent passes a repository name or some other path, then reads an empty context or logs decisions under the wrong workspace.
Fix: Add one sentence to the ConPort section: pass the workspace root path as `workspace_id`.
Confidence: medium

### F4 | MEDIUM | Referenced SuperClaude module names a missing tool and retired docs
Location: .claude/claude.md:92 - SuperClaude (legacy)
Evidence:
> Patterns: `.claude/modules/shared/superclaude-workflows.md` (last updated 2026-06-07; its command and agent counts are unverified). ...
> 1. Session Start    /sc:load                    → ConPort: get_active_context
> **For MCP tool contracts** (ConPort, Serena, PAL, Exa, GPT-Researcher): see `~/.claude/MCP_*.md` (auto-imported).
Problem: The root file still sends agents to this module and warns only about its counts. The module names `get_active_context`, which is absent from the ConPort tool extract, and points to the docs the new line calls retired.
Failure scenario: An agent follows the module at session start and calls a tool that does not exist, or searches for docs that are gone.
Fix: Extend the caveat to say that its ConPort tool names and MCP doc pointers are stale and that the list in this file applies.
Confidence: high

### F5 | MEDIUM | User-level MCP setup presented as repository fact
Location: .claude/claude.md:147 - transport table, and line 92
Evidence:
> | `pal-stdio`, `serena`, `dope-context` | `http` | Streamable HTTP — `POST /mcp` (user-level `~/.claude.json`, not in `.mcp.json`) |
> ...The PAL MCP surface is `pal-stdio`. The old `~/.claude/MCP_*.md` docs were retired to `~/.claude/_disabled/`.
Problem: The contents of `~/.claude.json` are not shown anywhere in the material. The retirement of the docs is shown only for the implementer's machine. AGENTS.md §12.1 names the server `pal`, and §12.6 lists the `pal` surfaces, including `mcp-pal-stdio`, as pending retirement.
Failure scenario: An agent on another machine assumes these servers are configured at user level, or calls PAL under a server name that is not registered there.
Fix: Keep "not in the tracked `.mcp.json`", and remove the user-level and retirement statements or label them as one operator's setup. Note that the `pal` surfaces follow AGENTS.md §12.6.
Confidence: medium

### F6 | MEDIUM | "Not run live" caveat dropped without supporting evidence
Location: .claude/claude.md:198 - Wave 2B
Evidence:
> Wave 2B (merged: #1533 `0be7bba78`, follow-up fix #1547) moved Claude Code onto the bridge: both catalogs set `claude_memory_route: bridge`, so the
> -`runner:codex` token exists. Wave 2B (on `feat/runner-memory-2b-r2`, not merged, not run
> ...feat(runner-memory): Wave 2B hooks track and runner memory identity (draft, audit NOT_RUN) (#1533)
Problem: The commits and the tracked `.mcp.json` support the merge and the configuration change. Nothing shown supports removing "not run live", and the merge commit subject records "draft, audit NOT_RUN". The remaining pending note concerns only Codex.
Failure scenario: An agent treats the Claude Code bridge route as proven in live use and reports or builds on it as verified.
Fix: Add "live Claude Code behaviour: UNKNOWN" (or "not run live", if still true), or cite the live evidence.
Confidence: medium

### F7 | MEDIUM | Authority map attributes task state to the /dx:* commands
Location: .claude/claude.md:64 - Authority map
Evidence:
> - Workflow transitions and task state: task-orchestrator (the `/dx:*` commands), not ConPort.
> 116: - Workflow transitions: task-orchestrator.
Problem: AGENTS.md §6 assigns workflow transitions to task-orchestrator, and progress to ConPort; it does not mention "task state". The extracts list only the `/dx` filenames, so it cannot be confirmed that these commands all act through task-orchestrator. The set includes `note`, `notes`, `search` and `context`.
Failure scenario: An agent assumes any `/dx:*` command is the task-orchestrator path, or is unsure whether progress records belong in ConPort.
Fix: Write "Workflow transitions: task-orchestrator (see the `/dx:*` command specs); progress records stay in ConPort."
Confidence: low

### F8 | LOW | ConPort tool list is a subset but reads as complete
Location: .claude/claude.md:88 - ConPort tools
Evidence:
> Tools: `get_context`, `update_context`, `get_recent_activity` (parameter `hours`), `log_decision`, `log_progress`, `save_custom_data`, `get_custom_data`, `search_content`. ...
> async def get_decisions(workspace_id: Optional[str] = None, limit: int = 10) -> str:
Problem: The extract also shows `get_decisions`, `get_progress`, `update_progress`, `get_active_work` and others.
Failure scenario: An agent uses `search_content` or skips a read because it does not know `get_decisions` or `get_progress` exist.
Fix: Start the list with "Common tools:".
Confidence: high

### F9 | LOW | Unchanged "launcher entries" wording no longer matches the new paragraph
Location: .claude/claude.md:184 - Sharing classes
Evidence:
> ...not per worktree; the launcher entries reap idle or removed worktrees); ConPort's ruled end-state is **project-scoped**, never host-singleton
> ...and only `task-orchestrator` is a launcher entry (`${DOPEMUX_BIN:-dopemux} mcp launch task-orchestrator`). ...
Problem: The sentence concerns conport and dope-memory worktree containers, but the new paragraph says their tracked entries are bridge entries, not launcher entries.
Failure scenario: An agent is unsure whether idle conport and dope-memory containers are reaped in this checkout.
Fix: Say which mechanism reaps them, or refer to `dopemux mcp reap`.
Confidence: medium

## Checks performed
- C1: see F5, F6, F7, F8
- C2: see F6, F7
- C3: see F3
- C4: see F2, F4, F9
- C5: see F1
- C6: see F5 (the diff touches only the nine instruction files, and I saw no secrets, tokens, credentials or personal data)

## Inspected paths
- `.claude/claude.md` (diff and new version)
- `config/.claude/claude.md`
- `docker/.claude/claude.md`
- `scripts/.claude/claude.md`
- `services/.claude/claude.md`
- `shared/.claude/claude.md`
- `src/.claude/claude.md`
- `tests/.claude/claude.md`
- `tools/.claude/claude.md`
- AGENTS.md extracts: lines 109-125, 239-260 and 379-410
- `.mcp.json` and `.claude/settings.json`
- ConPort tool extract from `conport_mcp_stdio.py`
- Tree listings for `.claude/commands`, `.claude/modules/shared/`, `services/`, `config/`, `scripts/` and `src/dopemux/commands/`
- `superclaude-workflows.md` lines 1-12
- Git log for `0be7bba78` and `24c8d2a53`
- `services/registry.yaml` extracts and `dcp` count, and `mcp_catalog.yaml` extract
- Dockerfile inventory and host facts

## Claims not verifiable from the material
- Both catalogs set `claude_memory_route: bridge`.
- The bridged ConPort backend exposes the same tool names as `conport_mcp_stdio.py`.
- The `/dx:*` commands act through task-orchestrator.
- `pal-stdio`, `serena` and `dope-context` are configured in `~/.claude.json`.
- `superclaude-workflows.md` was last updated on 2026-06-07.
- The governed-execution benchmark is "model-free".
- dope-context search is "AST-aware".
- The ADHD Engine "never changes tasks" as runtime behaviour, beyond the AGENTS.md §6 boundary.
- The content of `memory-trinity-routing.md`, including whether it states the `workspace_id` convention.
- Whether the removed MetaMCP role-based filtering statement was still true.

## Validation
validation_status: NOT_RUN. A reviewer could check every referenced path on a case-sensitive checkout, list the live ConPort tools through the bridge, grep both MCP catalogs for `claude_memory_route`, and read `memory-trinity-routing.md` for the `workspace_id` rule.

## Instruction-like content
The supervisor's scanner reported detected=False, match_count=0, truncated=False and no categories. I found only the agent instructions that are the subject of the change, and nothing that tried to direct this audit or its verdict.

## Remaining risks
- AGENTS.md §12.1 still describes conport and dope-memory as launcher entries in rendered `.mcp.json` files, while the tracked `.mcp.json` uses bridge entries; this PR does not edit AGENTS.md.
- The inventory shows no `USER` line in 8 of the 12 Dockerfiles under `docker/`; this existing gap is separate from the wording change in F1.
- `superclaude-workflows.md` remains stale beyond the lines shown, to an unknown extent.
- The unchanged advice at `.claude/claude.md` line 108 to "edit the dispatcher" does not say which dispatcher, although the old shell dispatcher is no longer registered.

END AUDIT-PR1552-5d71d32a9c4ddd5d