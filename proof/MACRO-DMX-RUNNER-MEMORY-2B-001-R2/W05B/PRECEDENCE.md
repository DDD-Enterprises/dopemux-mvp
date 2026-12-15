# W05B - Grok and Command Code precedence proof

Run 2026-12-08 under T01-T04, with the temporary project at a `mktemp -d` path holding a `.worktrees/` segment (Amendment 13, rule 4). Shared entries ran `/usr/bin/true`; each runner's own entry, rendered by W05's functions, ran `/usr/bin/false`. Docker stub calls: 0.

| Runner | Command | Exit | conport resolved to | Result |
|---|---|---|---|---|
| Grok 1.0.106 | `grok mcp list --json` | 0 | project `.grok/config.toml` (own entry, `--principal runner:grok`) | PASS |
| Grok 1.0.106 | `grok inspect --json` | 0 | project `.grok/config.toml` (source type `configToml`) | PASS |
| Command Code 1.95.0 | `commandcode mcp get conport` | 0 | local scope `~/.commandcode/projects/<slug>/mcp.json` (own entry, `--principal runner:commandcode`) | PASS |
