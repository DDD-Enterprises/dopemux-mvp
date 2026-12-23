# Independence basis (L2)

- The implementer (Claude Opus 5.5 in a Claude Code session) wrote commit e6ecd1068. The auditor is a separate OS process and session (`claude -p`, `--no-session-persistence`, session_id 73b6ac4e-e50a-4418-a834-9110738e6ebb), model claude-sonnet-5-5.
- The auditor had zero tools and no MCP servers (init event), so it saw only the prompt built by `AUDIT_PROMPT_BUILDER.py`; it shares no context with the implementer session.
- docs/ops/embedded-audit.md (Local Claude Code / CLI route) accepts this when the auditing session is not the one that wrote the diff. Model-family separation is enforced only at L3 (scripts/audit/local_audit_acceptance.py); this PR is L2.
