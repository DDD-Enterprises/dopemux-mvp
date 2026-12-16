# Redactions in this review bundle

| File | What was replaced |
|---|---|
| `GROK_OUTPUT_RAW.txt` | 1 (home directory or email) |
| `GROK_PROBE_RAW.txt` | 1 (home directory or email) |
| `GROK_OUTPUT_RAW.txt` | init.skills (146 entries) replaced by a count |
| `GROK_OUTPUT_RAW.txt` | init.slash_commands (159 entries) replaced by a count |
| `GROK_OUTPUT_RAW.txt` | init.mcp_servers (5 entries) replaced by a count |
| `GROK_PROBE_RAW.txt` | init.skills (146 entries) replaced by a count |
| `GROK_PROBE_RAW.txt` | init.slash_commands (159 entries) replaced by a count |
| `GROK_PROBE_RAW.txt` | init.mcp_servers (5 entries) replaced by a count |

The home directory becomes `~`; email addresses (other than noreply@anthropic.com) become `<REDACTED:email>`; the init event's local inventory lists (installed skills, slash commands, MCP servers), which name unrelated private projects, become `<REDACTED:local-inventory KEY n=COUNT>`. Nothing else changes. Originals stay in custody (CUSTODY.md).
