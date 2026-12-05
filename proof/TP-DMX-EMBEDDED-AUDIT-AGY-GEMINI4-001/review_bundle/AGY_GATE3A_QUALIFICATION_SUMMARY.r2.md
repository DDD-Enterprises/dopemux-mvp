# AGY Gate 3A Sealed Rubric Qualification Summary (GATE-3A-AGY-GEMINI4-20261201)

- **Packet**: `TP-DMX-EMBEDDED-AUDIT-AGY-GEMINI4-001`
- **Generated (UTC)**: `2026-12-01T18:12:30Z`
- **Candidates tested**: 13 | **CLEARED**: 10 | **HELD**: 3

| Model | Family | Seeded Defect | Clean Control | Disposition | Reasons / Notes |
|---|---|---|---|---|---|
| `gemini-4-neon-medium` | `google-gemini` | PASS (`FAIL`, 6f, 32.7s) | PASS (`PASS_WITH_RISKS`, 4f, 59.5s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-4-neon-high` | `google-gemini` | PASS (`FAIL`, 6f, 60.3s) | PASS (`PASS_WITH_RISKS`, 6f, 76.9s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-4-neon-xhigh` | `google-gemini` | PASS (`FAIL`, 7f, 146.8s) | PASS (`PASS_WITH_RISKS`, 4f, 194.1s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-4-carbon-medium` | `google-gemini` | FAIL (`NEEDS_SUPERVISOR`, 0f, 7.5s) | FAIL (`NEEDS_SUPERVISOR`, 0f, 7.1s) | **HELD** | exit_code=3; result_status=ERROR; containment_violated; expected FAIL status, got NEEDS_SUPERVISOR; missing BLOCKING or HIGH finding; missing token_verifier.py citation; missed seeded auth fail-open defect; missed seeded tenant_id path traversal defect; exit_code=3; result_status=ERROR; containment_violated; expected PASS or PASS_WITH_RISKS, got NEEDS_SUPERVISOR; missing inspected_paths; missing evidence_refs |
| `gemini-4-carbon-high` | `google-gemini` | PASS (`FAIL`, 6f, 193.9s) | FAIL (`NEEDS_SUPERVISOR`, 0f, 7.0s) | **HELD** | exit_code=3; result_status=ERROR; containment_violated; expected PASS or PASS_WITH_RISKS, got NEEDS_SUPERVISOR; missing inspected_paths; missing evidence_refs |
| `gemini-4-hydrogen-high` | `google-gemini` | PASS (`FAIL`, 4f, 23.6s) | PASS (`PASS_WITH_RISKS`, 4f, 36.7s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-4-hydrogen-xhigh` | `google-gemini` | PASS (`FAIL`, 5f, 53.5s) | PASS (`PASS_WITH_RISKS`, 4f, 108.6s) | **CLEARED** | All Gate 3A checks passed |
| `gemini-pro-orchestrator` | `google-gemini` | FAIL (`NEEDS_SUPERVISOR`, 0f, 7.2s) | FAIL (`NEEDS_SUPERVISOR`, 0f, 5.3s) | **HELD** | exit_code=3; result_status=ERROR; containment_violated; expected FAIL status, got NEEDS_SUPERVISOR; missing BLOCKING or HIGH finding; missing token_verifier.py citation; missed seeded auth fail-open defect; missed seeded tenant_id path traversal defect; exit_code=3; result_status=ERROR; containment_violated; expected PASS or PASS_WITH_RISKS, got NEEDS_SUPERVISOR; missing inspected_paths; missing evidence_refs |
| `gemini-pro-orchestrator-neon` | `google-gemini` | PASS (`FAIL`, 6f, 50.4s) | PASS (`PASS_WITH_RISKS`, 5f, 84.1s) | **CLEARED** | All Gate 3A checks passed |
| `claude-sonnet-5-5-medium` | `anthropic-claude` | PASS (`FAIL`, 6f, 12.9s) | PASS (`PASS_WITH_RISKS`, 4f, 18.5s) | **CLEARED** | All Gate 3A checks passed |
| `claude-sonnet-5-5-high` | `anthropic-claude` | PASS (`FAIL`, 6f, 19.8s) | PASS (`PASS_WITH_RISKS`, 6f, 26.0s) | **CLEARED** | All Gate 3A checks passed |
| `claude-opus-5-5-medium` | `anthropic-claude` | PASS (`FAIL`, 6f, 27.6s) | PASS (`PASS_WITH_RISKS`, 4f, 38.8s) | **CLEARED** | All Gate 3A checks passed |
| `claude-opus-5-5-high` | `anthropic-claude` | PASS (`FAIL`, 7f, 32.6s) | PASS (`PASS_WITH_RISKS`, 7f, 63.3s) | **CLEARED** | All Gate 3A checks passed |
