# Independence basis (L2)

- Implementer: claude-opus-5-6 (supervising session, both commits 9aca9a53f and c43a8024d), self-reported. The auditor is a separate OS process and session (`claude -p`, `--no-session-persistence`, session_id 039b2f9e-e0d9-42a3-a98a-70f720f48023), model claude-sonnet-5-5. The session that built the prompt and assembled this bundle did not write the diff and did not write the verdict.
- The auditor had zero tools and no MCP servers (init event). Its task material was the prompt built by `AUDIT_PROMPT_BUILDER.py`; whether the CLI also loaded user-level instructions was not verified.
- docs/ops/embedded-audit.md (Local Claude Code / CLI route) accepts this when the auditing session is not the one that wrote the diff. Model-family separation is enforced only at L3; this PR is L2.
