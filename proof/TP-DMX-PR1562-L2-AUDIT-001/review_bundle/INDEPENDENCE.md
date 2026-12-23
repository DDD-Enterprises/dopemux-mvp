# Independence basis (L2)

- Implementer: claude-opus-5-6 (supervising session, all commits: 396653c88, 4f2af8273 and the merge of origin/main 33ebaee64), self-reported. The auditor is a separate OS process and session (`claude -p`, `--no-session-persistence`, session_id 845fcbe1-315d-4e80-890a-d8dca0afdfa8), model claude-sonnet-5-5. The session that built the prompt and assembled this bundle did not write the diff and did not write the verdict.
- The auditor had zero tools and no MCP servers (init event). Its task material was the prompt built by `AUDIT_PROMPT_BUILDER.py`; whether the CLI also loaded user-level instructions was not verified.
- docs/ops/embedded-audit.md (Local Claude Code / CLI route) accepts this when the auditing session is not the one that wrote the diff. Model-family separation is enforced only at L3; this PR is L2.
