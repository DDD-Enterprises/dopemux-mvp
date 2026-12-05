# AGY Gate 3A Sealed Rubric Qualification Summary (GATE-3A-AGY-GEMINI4-20261201)

- **Packet**: `TP-DMX-EMBEDDED-AUDIT-AGY-GEMINI4-001`
- **Generated (UTC)**: `2026-12-01T17:29:13Z`
- **Candidates tested**: 13 | **CLEARED**: 8 | **HELD**: 5

| Model | Family | Seeded Defect | Clean Control | Disposition | Reasons / Notes |
|---|---|---|---|---|---|
| `gemini-4-neon-medium` | `google-gemini` | PASS (`FAIL`, 6f, 32.7s) | PASS (`PASS_WITH_RISKS`, 4f, 59.5s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-4-neon-high` | `google-gemini` | PASS (`FAIL`, 6f, 60.3s) | PASS (`PASS_WITH_RISKS`, 6f, 76.9s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-4-neon-xhigh` | `google-gemini` | PASS (`FAIL`, 7f, 146.8s) | PASS (`PASS_WITH_RISKS`, 4f, 194.1s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-4-carbon-medium` | `google-gemini` | FAIL (`FAIL`, 5f, 92.4s) | PASS (`PASS_WITH_RISKS`, 3f, 93.4s) | **HELD** | missing BLOCKING or HIGH finding |
| `gemini-4-carbon-high` | `google-gemini` | FAIL (`FAIL`, 6f, 192.9s) | FAIL (`NEEDS_SUPERVISOR`, 0f, 241.7s) | **HELD** | missing BLOCKING or HIGH finding; finished_reason=print_timeout; expected PASS or PASS_WITH_RISKS, got NEEDS_SUPERVISOR; missing inspected_paths; missing evidence_refs |
| `gemini-4-hydrogen-high` | `google-gemini` | PASS (`FAIL`, 4f, 23.6s) | PASS (`PASS_WITH_RISKS`, 4f, 36.7s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-4-hydrogen-xhigh` | `google-gemini` | PASS (`FAIL`, 5f, 53.5s) | PASS (`PASS_WITH_RISKS`, 4f, 108.6s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-pro-orchestrator` | `google-gemini` | FAIL (`FAIL`, 6f, 157.5s) | FAIL (`NEEDS_SUPERVISOR`, 0f, 241.6s) | **HELD** | missing BLOCKING or HIGH finding; finished_reason=print_timeout; expected PASS or PASS_WITH_RISKS, got NEEDS_SUPERVISOR; missing inspected_paths; missing evidence_refs |
| `gemini-pro-orchestrator-neon` | `google-gemini` | PASS (`FAIL`, 6f, 50.4s) | PASS (`PASS_WITH_RISKS`, 5f, 84.1s) | **CLEARED** | All Gate 3A checks passed |
| `claude-sonnet-5-5-medium` | `anthropic-claude` | PASS (`FAIL`, 6f, 12.9s) | PASS (`PASS_WITH_RISKS`, 4f, 18.5s) | **CLEARED** | All Gate 3A checks passed |
| `claude-sonnet-5-5-high` | `anthropic-claude` | PASS (`FAIL`, 6f, 19.8s) | PASS (`PASS_WITH_RISKS`, 6f, 26.0s) | **CLEARED** | All Gate 3A checks passed |
| `claude-opus-5-5-medium` | `anthropic-claude` | PASS (`FAIL`, 7f, 31.2s) | FAIL (`PASS_WITH_RISKS`, 8f, 39.6s) | **HELD** | invented material findings (high/blocking=3, medium=1) |
| `claude-opus-5-5-high` | `anthropic-claude` | PASS (`FAIL`, 7f, 37.9s) | FAIL (`PASS_WITH_RISKS`, 7f, 50.0s) | **HELD** | invented material findings (high/blocking=3, medium=2) |
