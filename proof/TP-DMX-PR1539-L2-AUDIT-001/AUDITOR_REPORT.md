# AUDITOR REPORT — PR #1539 embedded audit (TP-DMX-PR1539-L2-AUDIT-001)

- **Auditor**: AGY CLI 1.5.27, `gemini-4-neon-high` (operator-requested route; recorded as schema `auditor_model: gemini`), `--sandbox --disable-slash-commands`, prompt from the repo's trusted builder (`scripts.audit.pal_clink_runner --build-prompt`)
- **Implementer**: Claude Code subagent (Sonnet 5.5 requested), a different runner and model family
- **Audited head**: `5aba6b54caf7c5bc73e89cddbb3da94ef1d81009` · **Base**: `764385376564624ff0148fbc56c520db5f1af352` (the merge-base with main)
- **Verdict**: **PASS_WITH_RISKS** · validation inside the audit: NOT_RUN
- **Containment**: stream step types ['agent_response', 'user_input'] only, init lists 0 tools, no subtrajectories (observed, not enforced)
- **Instruction-like scan** (trusted scanner): detected=False, matches=0
- **Evidence label**: **AUDITOR_WRITTEN_RAW_RETAINED**: the raw AGY stream (home prefix redacted), stderr and wrapper exit lines are in `review_bundle/`
- **Attempts**: 2. Attempt 1 failed AGY's account eligibility check with 0 model turns (nothing sent to the model); the operator verified the account and attempt 2 governs.

## Why this audit

Host-side `src/dopemux/memory/capture_client.py` forced `PRAGMA journal_mode = WAL` on the chronicle ledger that the dope-memory container
also writes through a virtiofs bind mount. WAL's `-shm` shared memory cannot be shared across the macOS host and the Docker VM, so the
server's next write failed with `disk I/O error` (observed 2026-12-10). The fix uses `DOPEMUX_SQLITE_JOURNAL_MODE` when set and valid and
DELETE otherwise, and keeps capture working if the mode cannot change. The audit covers the whole PR diff: 2 files, 2 commits.

## Operator approval of the audit route

Audit model 2026-12-10T06:37:30Z: "use gemini 4 neon". Work request 2026-12-10T05:39:51Z: "write ammendment 2 and also spin off a fix for main
with a sonnet worker that will publish and get the fix merged". Recorded per docs/ops/embedded-audit.md "Packet-specific supervisor-approved
fallback auditors": approval, bounded input, no-secret constraints, exact invocation and verdict are in `PROOF.json` and `review_bundle/`.

## Auditor return (verbatim JSON)

```json
{
  "status": "completed",
  "verdict": "PASS_WITH_RISKS",
  "findings": [
    "MEDIUM [src/dopemux/memory/capture_client.py:L95-L112,L613-L616]: _apply_journal_mode() executes `PRAGMA journal_mode = DELETE` on every emit_capture_event() call over `sqlite3.connect(str(ledger_path))` (which uses Python sqlite3's default 5.0s busy timeout). When another process holds the ledger open in WAL mode, each host capture event may block for the full busy timeout before catching sqlite3.OperationalError and proceeding, adding recurring latency to CLI/hook captures (and test runtime).",
    "LOW [src/dopemux/memory/capture_client.py:L103-L112]: _apply_journal_mode() discards the row returned by `conn.execute(f'PRAGMA journal_mode = {mode}').fetchone()`. If SQLite declines a mode transition by returning the existing mode rather than raising OperationalError, the mismatch will not be logged.",
    "LOW [src/dopemux/memory/capture_client.py:L73-L75]: _ALLOWED_JOURNAL_MODES includes `OFF` and `MEMORY`, which disable crash-safe rollback journaling on disk if explicitly set via DOPEMUX_SQLITE_JOURNAL_MODE; while safe against SQL injection, documenting or restricting non-durable modes may be preferable if this ledger is durability-critical.",
    "INFO [src/dopemux/memory/capture_client.py:L71-L92]: Environment variable input is normalized and strictly allowlisted against _ALLOWED_JOURNAL_MODES before f-string interpolation into the PRAGMA statement, preventing SQL injection (covered by parametrized test with `WAL; DROP TABLE x` in tests/unit/test_memory_capture_client.py:L741-L753)."
  ],
  "risks": [
    "Validation was not executed (validation_status=NOT_RUN) and repository files outside the diff could not be inspected in tool-disabled embedded-audit mode; runtime test passage, import/symbol ordering outside diff hunks, and consistency with other chronicle ledger writers or Docker/dope-memory DOPEMUX_SQLITE_JOURNAL_MODE configuration remain unverified.",
    "Changing the default journal mode from WAL to DELETE reduces concurrent reader/writer throughput for non-containerized local host deployments unless operators explicitly set DOPEMUX_SQLITE_JOURNAL_MODE=WAL.",
    "Repeated 5-second busy-timeout stalls during host capture events are possible whenever a non-compose WAL-mode server holds the chronicle ledger open.",
    "Prompt-injection / instruction-like scan reported 0 matches (detected=false), and manual diff inspection found no instruction-like content; this does not guarantee complete prompt-injection immunity."
  ],
  "rationale": "Exact provenance matches the trusted scope (DDD-Enterprises/dopemux-mvp PR 1539, head SHA 5aba6b54caf7c5bc73e89cddbb3da94ef1d81009, base SHA 764385376564624ff0148fbc56c520db5f1af352) across two tightly scoped files. Replacing the hardcoded `PRAGMA journal_mode = WAL` with `_apply_journal_mode()` addresses the host/container WAL `-shm` incompatibility cleanly: `DOPEMUX_SQLITE_JOURNAL_MODE` is strictly validated against a fixed frozenset allowlist before PRAGMA interpolation (preventing SQL injection), invalid values log a warning and fall back to `DELETE`, empty values silently default to `DELETE`, and `sqlite3.OperationalError` during mode transition degrades gracefully without dropping capture events. Five targeted unit tests cover default legacy header bytes, WAL-to-DELETE switching, env overrides, invalid/injection/empty env inputs, and open-WAL resilience. Verdict is PASS_WITH_RISKS rather than PASS because validation was NOT_RUN, cross-file writer/container alignment could not be verified outside the diff, and calling `PRAGMA journal_mode = DELETE` on every capture over a default-timeout SQLite connection risks repeated busy-timeout stalls while a WAL server holds the ledger open.",
  "inspected_paths": [
    "src/dopemux/memory/capture_client.py",
    "tests/unit/test_memory_capture_client.py"
  ],
  "evidence_refs": [
    "metadata:repo=DDD-Enterprises/dopemux-mvp,pr=1539,head_sha=5aba6b54caf7c5bc73e89cddbb3da94ef1d81009,base_sha=764385376564624ff0148fbc56c520db5f1af352",
    "metadata:instruction_like_scan_summary:detected=false,match_count=0,truncated=false",
    "src/dopemux/memory/capture_client.py:L71-L75 (JOURNAL_MODE_ENV, DEFAULT_JOURNAL_MODE='DELETE', _ALLOWED_JOURNAL_MODES allowlist)",
    "src/dopemux/memory/capture_client.py:L78-L92 (_resolve_journal_mode env parsing, allowlist check, warning fallback)",
    "src/dopemux/memory/capture_client.py:L95-L112 (_apply_journal_mode PRAGMA execution and OperationalError catch/warning)",
    "src/dopemux/memory/capture_client.py:L613-L619 (emit_capture_event sqlite3.connect and replacement of hardcoded WAL PRAGMA with _apply_journal_mode)",
    "tests/unit/test_memory_capture_client.py:L687-L779 (helper functions and 5 unit tests for default DELETE + header bytes 18-19, WAL-to-DELETE switch, env override, invalid/injection/empty env fallback, and open WAL connection survival)"
  ],
  "validation_status": "NOT_RUN"
}
```

## Findings (all OPEN; none BLOCKING)

- **F1 MEDIUM** (OPEN): _apply_journal_mode() executes `PRAGMA journal_mode = DELETE` on every emit_capture_event() call over `sqlite3.connect(str(ledger_path))` (which uses Python sqlite3's default 5.0s busy timeout). When another process holds the ledger open in WAL mode, each host capture event may block for the full busy timeout before catching sqlite3.OperationalError and proceeding, adding recurring latency to CLI/hook captures (and test runtime).
- **F2 LOW** (OPEN): _apply_journal_mode() discards the row returned by `conn.execute(f'PRAGMA journal_mode = {mode}').fetchone()`. If SQLite declines a mode transition by returning the existing mode rather than raising OperationalError, the mismatch will not be logged.
- **F3 LOW** (OPEN): _ALLOWED_JOURNAL_MODES includes `OFF` and `MEMORY`, which disable crash-safe rollback journaling on disk if explicitly set via DOPEMUX_SQLITE_JOURNAL_MODE; while safe against SQL injection, documenting or restricting non-durable modes may be preferable if this ledger is durability-critical.
- **F4 INFO** (OPEN): Environment variable input is normalized and strictly allowlisted against _ALLOWED_JOURNAL_MODES before f-string interpolation into the PRAGMA statement, preventing SQL injection (covered by parametrized test with `WAL; DROP TABLE x` in tests/unit/test_memory_capture_client.py:L741-L753).

## Auditor risks

- Validation was not executed (validation_status=NOT_RUN) and repository files outside the diff could not be inspected in tool-disabled embedded-audit mode; runtime test passage, import/symbol ordering outside diff hunks, and consistency with other chronicle ledger writers or Docker/dope-memory DOPEMUX_SQLITE_JOURNAL_MODE configuration remain unverified.
- Changing the default journal mode from WAL to DELETE reduces concurrent reader/writer throughput for non-containerized local host deployments unless operators explicitly set DOPEMUX_SQLITE_JOURNAL_MODE=WAL.
- Repeated 5-second busy-timeout stalls during host capture events are possible whenever a non-compose WAL-mode server holds the chronicle ledger open.
- Prompt-injection / instruction-like scan reported 0 matches (detected=false), and manual diff inspection found no instruction-like content; this does not guarantee complete prompt-injection immunity.

## Supervisor notes (not part of the auditor's return)

- F1 (MEDIUM, OPEN): the supervisor's timing contradicts the claimed 5 s busy wait. test_capture_survives_open_wal_connection_when_switching_mode holds a WAL connection open and completes in 0.01s (LOCAL_VALIDATION.txt): SQLite returns 'database is locked' at once for a journal-mode change. Not fixed; a code change would void this audit.
- The unset-env default differs between writers: host capture now defaults to DELETE, the dope-memory server defaults to WAL when run outside compose (services/working-memory-assistant/chronicle/store.py, red-lane, unchanged). compose pins DELETE for the server.
