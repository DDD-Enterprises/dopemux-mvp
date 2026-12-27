# Independence basis (L2)

- Implementer: claude-opus-5-6 (supervising session, all commits: 8dc3205cc, a3e70d61b and the merge of origin/main a9fd31103), self-reported. The auditor is a separate OS process and session (`claude -p`, `--no-session-persistence`, session_id 1f4aac45-1a88-4c17-9817-51a7dbd14532), model claude-sonnet-5-5. The session that built the prompt and assembled this bundle did not write the diff and did not write the verdict. It was a subagent launched by the implementing session, which set the questions and the context list.
- The auditor had zero tools and no MCP servers (init event). Its task material was the prompt built by `AUDIT_PROMPT_BUILDER.py`; whether the CLI also loaded user-level instructions was not verified.
- docs/ops/embedded-audit.md (Local Claude Code / CLI route) accepts this when the auditing session is not the one that wrote the diff. Model-family separation is enforced only at L3; this PR is L2.
