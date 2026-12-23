# Independence basis (L2)

- Implementers: claude-sonnet-5-6 (subagent, commit 33dd77494) and claude-opus-5-6 (supervising session, commit a5022e2fb), self-reported. The auditor is a separate OS process and session (`claude -p`, `--no-session-persistence`, session_id 30f3e43a-6b25-4409-adba-7d64394af72f), model claude-sonnet-5-5. The session that built the prompt and assembled this bundle did not write the diff and did not write the verdict.
- The auditor had zero tools and no MCP servers (init event). Its task material was the prompt built by `AUDIT_PROMPT_BUILDER.py`; whether the CLI also loaded user-level instructions was not verified.
- docs/ops/embedded-audit.md (Local Claude Code / CLI route) accepts this when the auditing session is not the one that wrote the diff. Model-family separation is enforced only at L3; this PR is L2.
