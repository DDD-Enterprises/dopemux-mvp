"""Deterministic memory capture client with a per-project canonical ledger."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import os
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    yaml = None


LOGGER = logging.getLogger(__name__)
_SCHEMA_INIT_LOCK = threading.Lock()
_SCHEMA_READY_LEDGER_PATHS: set[str] = set()
_WMA_MIGRATION_APPLIERS: dict[str, Callable[..., list[str]]] = {}

CAPTURE_MODE_PLUGIN = "plugin"
CAPTURE_MODE_CLI = "cli"
CAPTURE_MODE_MCP = "mcp"
CAPTURE_MODE_AUTO = "auto"
CAPTURE_MODES = {
    CAPTURE_MODE_PLUGIN,
    CAPTURE_MODE_CLI,
    CAPTURE_MODE_MCP,
    CAPTURE_MODE_AUTO,
}

# Keep in sync with services/working-memory-assistant/promotion/promotion.py
# PROMOTABLE_EVENT_TYPES (the promotion engine is the canonical contract).
PROMOTABLE_CAPTURE_EVENT_TYPES = frozenset(
    {
        "decision.logged",
        "task.created",
        "task.completed",
        "task.failed",
        "task.blocked",
        "blocker.cleared",
        "error.encountered",
        "workflow.phase_changed",
        "manual.memory_store",
        "work.untracked_detected",
        "work.untracked_converted",
    }
)


# Wave 2A R2 W06: this writer opens the SQLite ledger directly and carries no
# token, so it records a self-asserted internal principal (never verified).
# Callers that are not the CLI (native_hooks) pass their own principal.
PRINCIPAL_CLI = "internal:cli"
PRINCIPAL_HOOKS = "internal:hooks"
_INTERNAL_PRINCIPAL_RE = re.compile(r"^internal:[a-z0-9][a-z0-9_.-]{0,63}\Z")


# The chronicle ledger is bind-mounted into the dope-memory container, which
# pins DOPEMUX_SQLITE_JOURNAL_MODE=DELETE. WAL keeps its shared memory in a
# -shm file that the host and the container VM cannot share, so this writer
# must follow the same setting instead of forcing WAL into the file header.
JOURNAL_MODE_ENV = "DOPEMUX_SQLITE_JOURNAL_MODE"
DEFAULT_JOURNAL_MODE = "DELETE"
_ALLOWED_JOURNAL_MODES = frozenset(
    {"DELETE", "TRUNCATE", "PERSIST", "MEMORY", "WAL", "OFF"}
)


def _resolve_journal_mode() -> str:
    """Return the SQLite journal mode for ledger writes (default DELETE)."""
    raw = os.getenv(JOURNAL_MODE_ENV, "").strip()
    if not raw:
        return DEFAULT_JOURNAL_MODE
    mode = raw.upper()
    if mode in _ALLOWED_JOURNAL_MODES:
        return mode
    LOGGER.warning(
        "Ignoring invalid %s=%r; using %s journal mode",
        JOURNAL_MODE_ENV,
        raw,
        DEFAULT_JOURNAL_MODE,
    )
    return DEFAULT_JOURNAL_MODE


def _apply_journal_mode(conn: sqlite3.Connection) -> None:
    """Set the ledger journal mode without failing the capture.

    Leaving WAL needs exclusive access, so it raises "database is locked"
    while another process (for example a server run outside compose, which
    defaults to WAL) holds the ledger open. The event is still written in the
    ledger's existing mode.
    """
    mode = _resolve_journal_mode()
    try:
        conn.execute(f"PRAGMA journal_mode = {mode}").fetchone()
    except sqlite3.OperationalError as exc:
        LOGGER.warning(
            "Could not set journal mode %s on the chronicle ledger (%s); "
            "keeping its current mode",
            mode,
            exc,
        )


class CaptureError(RuntimeError):
    """Raised when capture cannot proceed safely."""


def _resolve_write_principal(principal: Optional[str]) -> str:
    """Return the self-asserted principal to record, failing closed on bad input."""
    if principal is None:
        return PRINCIPAL_CLI
    if not isinstance(principal, str) or not _INTERNAL_PRINCIPAL_RE.match(principal):
        raise CaptureError(
            "Invalid write principal: local writers may only self-assert "
            "'internal:<name>' matching ^internal:[a-z0-9][a-z0-9_.-]{0,63}$"
        )
    return principal


@dataclass(frozen=True)
class CaptureResult:
    """Structured result for a capture write."""

    event_id: str
    inserted: bool
    ledger_path: Path
    repo_root: Path
    mode: str
    source: str
    event_type: str


def _repo_root_from_start(start_path: Path) -> Path:
    """Walk upward to find a deterministic project root marker."""
    current = start_path.resolve()
    if current.is_file():
        current = current.parent

    candidates = [current, *current.parents]
    for candidate in candidates:
        if (candidate / ".git").exists() or (candidate / ".dopemux").exists():
            return candidate

    raise CaptureError(
        "Unable to resolve repository root from current path. "
        "Capture fails closed outside a repo/workspace."
    )


def resolve_repo_root_strict(start_path: Optional[Path] = None) -> Path:
    """Resolve project root and fail closed when no markers exist."""
    return _repo_root_from_start(start_path or Path.cwd())


def _read_capture_mode_from_project_config(repo_root: Path) -> Optional[str]:
    """Read capture.mode from .dopemux/config.yaml if present."""
    config_path = repo_root / ".dopemux" / "config.yaml"
    if not config_path.exists() or yaml is None:
        return None

    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except Exception:
        return None

    capture_cfg = raw.get("capture")
    if not isinstance(capture_cfg, dict):
        return None

    mode = capture_cfg.get("mode")
    if isinstance(mode, str):
        mode = mode.strip().lower()
        if mode in CAPTURE_MODES:
            return mode
    return None


def resolve_capture_mode(
    mode: str = CAPTURE_MODE_AUTO,
    *,
    repo_root: Optional[Path] = None,
) -> str:
    """Resolve capture mode from explicit argument, env, project config, then auto."""
    normalized = (mode or CAPTURE_MODE_AUTO).strip().lower()
    if normalized not in CAPTURE_MODES:
        raise CaptureError(
            f"Invalid capture mode '{mode}'. Expected one of: {sorted(CAPTURE_MODES)}"
        )
    if normalized != CAPTURE_MODE_AUTO:
        return normalized

    env_mode = os.getenv("DOPEMUX_CAPTURE_MODE", "").strip().lower()
    if env_mode in CAPTURE_MODES and env_mode != CAPTURE_MODE_AUTO:
        return env_mode

    root = repo_root or resolve_repo_root_strict()
    cfg_mode = _read_capture_mode_from_project_config(root)
    if cfg_mode and cfg_mode != CAPTURE_MODE_AUTO:
        return cfg_mode

    capture_context = os.getenv("DOPEMUX_CAPTURE_CONTEXT", "").strip().lower()
    if capture_context == CAPTURE_MODE_PLUGIN:
        return CAPTURE_MODE_PLUGIN
    if capture_context == CAPTURE_MODE_MCP:
        return CAPTURE_MODE_MCP

    # Claude Code style markers (best-effort)
    if os.getenv("CLAUDE_SESSION_ID") or os.getenv("CLAUDECODE"):
        return CAPTURE_MODE_PLUGIN

    return CAPTURE_MODE_CLI


def _default_source_for_mode(mode: str) -> str:
    if mode == CAPTURE_MODE_PLUGIN:
        return "claude_hook"
    if mode == CAPTURE_MODE_MCP:
        return "mcp"
    return "cli"


def _resolve_wma_schema_path(repo_root: Path) -> Path:
    schema_path = (
        repo_root
        / "services"
        / "working-memory-assistant"
        / "chronicle"
        / "schema.sql"
    )
    if not schema_path.exists():
        raise CaptureError(f"WMA schema not found: {schema_path}")
    return schema_path


def _resolve_wma_migrations_dir(repo_root: Path) -> Path:
    migrations_dir = (
        repo_root
        / "services"
        / "working-memory-assistant"
        / "chronicle"
        / "migrations"
    )
    if not migrations_dir.exists():
        raise CaptureError(f"WMA migrations directory not found: {migrations_dir}")
    return migrations_dir


def _resolve_wma_sqlite_migrations_module_path(repo_root: Path) -> Path:
    module_path = (
        repo_root
        / "services"
        / "working-memory-assistant"
        / "chronicle"
        / "sqlite_migrations.py"
    )
    if not module_path.exists():
        raise CaptureError(f"WMA sqlite migration module not found: {module_path}")
    return module_path


def _load_wma_sqlite_migration_applier(
    repo_root: Path,
) -> Callable[..., list[str]]:
    module_path = _resolve_wma_sqlite_migrations_module_path(repo_root)
    module_key = str(module_path.resolve())
    cached = _WMA_MIGRATION_APPLIERS.get(module_key)
    if cached is not None:
        return cached

    spec = importlib.util.spec_from_file_location(
        "dopemux_wma_sqlite_migrations",
        str(module_path),
    )
    if spec is None or spec.loader is None:
        raise CaptureError(
            f"Failed to load sqlite migration module from {module_path}"
        )

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    if not hasattr(module, "apply_chronicle_migrations"):
        raise CaptureError(
            "apply_chronicle_migrations missing in WMA sqlite migration module"
        )

    applier = module.apply_chronicle_migrations
    _WMA_MIGRATION_APPLIERS[module_key] = applier
    return applier


def _load_wma_redactor(repo_root: Path) -> Any:
    redactor_path = (
        repo_root
        / "services"
        / "working-memory-assistant"
        / "promotion"
        / "redactor.py"
    )
    if not redactor_path.exists():
        raise CaptureError(f"WMA redactor not found: {redactor_path}")

    spec = importlib.util.spec_from_file_location(
        "dopemux_wma_redactor",
        str(redactor_path),
    )
    if spec is None or spec.loader is None:
        raise CaptureError(f"Failed to load redactor module from {redactor_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    if not hasattr(module, "Redactor"):
        raise CaptureError("Redactor class missing in WMA redactor module")

    return module.Redactor()


def _resolve_ledger_path(repo_root: Path) -> Path:
    override = os.getenv("DOPEMUX_CAPTURE_LEDGER_PATH", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (repo_root / ".dopemux" / "chronicle.sqlite").resolve()


def _ensure_schema_initialized(
    conn: sqlite3.Connection,
    repo_root: Path,
    schema_path: Path,
    migrations_dir: Path,
    ledger_path: Path,
) -> None:
    ledger_key = str(ledger_path.resolve())
    if ledger_key in _SCHEMA_READY_LEDGER_PATHS:
        return

    with _SCHEMA_INIT_LOCK:
        if ledger_key in _SCHEMA_READY_LEDGER_PATHS:
            return
        migration_applier = _load_wma_sqlite_migration_applier(repo_root)
        try:
            migration_applier(
                conn,
                schema_path=schema_path,
                migrations_dir=migrations_dir,
                logger=LOGGER,
            )
        except Exception as exc:
            raise CaptureError(
                f"Failed to initialize/migrate chronicle schema for {ledger_path}: {exc}"
            ) from exc
        _SCHEMA_READY_LEDGER_PATHS.add(ledger_key)


def _normalize_payload(raw_payload: Any) -> dict[str, Any]:
    if raw_payload is None:
        return {}
    if isinstance(raw_payload, dict):
        return raw_payload
    return {"value": raw_payload}


def _stable_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _normalize_promotable_event_type(event_type: str) -> str:
    normalized = event_type.strip().lower()
    if "." not in normalized:
        normalized = normalized.replace("_", ".")
    return normalized


def _deterministic_event_id(
    *,
    event_type: str,
    session_id: Optional[str],
    ts_utc: str,
    payload: dict[str, Any],
) -> str:
    """Generate deterministic event_id from semantic content only.
    
    Per Packet D §3.3: event_id is content-addressed, excluding adapter-specific
    metadata (source, project_id) to enable cross-adapter convergence.
    
    Fingerprint formula: event_type | session_id_or_empty | ts_bucket | stable_json(payload)
    
    Note: session_id_or_empty MUST be empty string ("") when session_id is None,
    not a sentinel value, to keep event_id stable across adapters and environments.
    """
    # Bucket to second precision for retry-idempotency.
    ts_bucket = ts_utc[:19]
    # Normalize session_id to empty string if None (per Packet D clarification)
    session_id_normalized = session_id or ""
    fingerprint = "|".join(
        [
            event_type,
            session_id_normalized,
            ts_bucket,
            _stable_json(payload),
        ]
    )
    return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()


def _emit_to_event_stream(event: dict[str, Any]) -> None:
    """Best-effort Redis stream fan-out for downstream consumers."""
    try:
        import redis  # type: ignore
    except Exception:
        LOGGER.debug("redis package unavailable; skipping event stream emit")
        return

    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    stream_name = os.getenv("DOPE_MEMORY_INPUT_STREAM", "activity.events.v1")
    redis_password = os.getenv("REDIS_PASSWORD")

    try:
        # Bounded socket timeouts so an unreachable / blackholed REDIS_URL
        # cannot stall a synchronous caller (e.g. a fail-open Claude hook) on
        # the OS TCP timeout. Mirrors native_hooks._open_activity_redis_client. The
        # ledger write has already happened before this fan-out, so a slow or
        # dead Redis degrades to a fast best-effort skip, never a hang.
        client = redis.Redis.from_url(
            redis_url,
            password=redis_password,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=2,
        )
        envelope = {
            "id": event["id"],
            "ts": event["ts_utc"],
            "workspace_id": event["workspace_id"],
            "instance_id": event["instance_id"],
            "session_id": event.get("session_id") or "",
            "type": event["event_type"],
            "source": event["source"],
            "data": _stable_json(event["payload"]),
        }
        if event.get("write_principal"):
            envelope["write_principal"] = event["write_principal"]
            envelope["write_principal_self_asserted"] = "1"
        client.xadd(stream_name, envelope)
    except Exception as exc:  # pragma: no cover - best effort
        LOGGER.debug("event stream emit failed: %s", exc)


def emit_promotable_capture_event(
    event_type: str,
    payload: dict[str, Any],
    *,
    source: str,
    mode: str = CAPTURE_MODE_AUTO,
    repo_root: Optional[Path] = None,
    emit_event_bus: Optional[bool] = False,
    lane: Optional[str] = None,
    session_id: Optional[str] = None,
    ttl_days: int = 7,
    principal: Optional[str] = None,
) -> CaptureResult:
    """Write a high-signal capture event only when WMA can promote its type."""

    normalized_type = _normalize_promotable_event_type(event_type)
    if normalized_type not in PROMOTABLE_CAPTURE_EVENT_TYPES:
        raise CaptureError(f"Unsupported promotable capture event type: {event_type}")

    event: dict[str, Any] = {
        "event_type": normalized_type,
        "source": source,
        "payload": payload,
        "ttl_days": ttl_days,
    }
    if session_id:
        event["session_id"] = session_id

    return emit_capture_event(
        event,
        mode=mode,
        repo_root=repo_root,
        emit_event_bus=emit_event_bus,
        lane=lane,
        principal=principal,
    )


def try_emit_promotable_capture_event(
    event_type: str,
    payload: dict[str, Any],
    *,
    source: str,
    mode: str = CAPTURE_MODE_AUTO,
    repo_root: Optional[Path] = None,
    emit_event_bus: Optional[bool] = False,
    lane: Optional[str] = None,
    session_id: Optional[str] = None,
    ttl_days: int = 7,
    principal: Optional[str] = None,
) -> Optional[CaptureResult]:
    """Best-effort wrapper for source-event capture; callers stay authoritative."""

    try:
        return emit_promotable_capture_event(
            event_type,
            payload,
            source=source,
            mode=mode,
            repo_root=repo_root,
            emit_event_bus=emit_event_bus,
            lane=lane,
            session_id=session_id,
            ttl_days=ttl_days,
            principal=principal,
        )
    except Exception as exc:
        LOGGER.debug("promotable capture emit failed for %s: %s", event_type, exc)
        return None


def emit_capture_event(
    event: dict[str, Any],
    *,
    mode: str = CAPTURE_MODE_AUTO,
    repo_root: Optional[Path] = None,
    emit_event_bus: Optional[bool] = None,
    lane: Optional[str] = None,
    principal: Optional[str] = None,
) -> CaptureResult:
    """Redact + write raw activity event to canonical per-project ledger.

    ``principal`` is the self-asserted ``internal:<name>`` recorded on the row
    (default ``internal:cli``); native_hooks passes ``internal:hooks``. It is
    never read from ``event``, so a payload cannot choose its own identity.
    """
    write_principal = _resolve_write_principal(principal)
    root = repo_root.resolve() if repo_root else resolve_repo_root_strict()
    selected_mode = resolve_capture_mode(mode, repo_root=root)
    source = str(event.get("source") or _default_source_for_mode(selected_mode))

    event_type = str(
        event.get("event_type")
        or event.get("type")
        or ""
    ).strip()
    if not event_type:
        raise CaptureError("event_type is required")

    # Lane policy enforcement (CLI-INT-005)
    from .lane_policy import LanePolicy

    # Detect lane only from explicit inputs for deterministic CLI/plugin behavior.
    lane_id = lane or event.get("lane")

    # Enforce lane policy only when a lane is explicitly provided.
    if lane_id:
        policy = LanePolicy(root)
        if not policy.should_capture(lane_id, event_type):
            # Policy denied - return non-inserted result
            resolved_ledger_path = _resolve_ledger_path(root)
            return CaptureResult(
                event_id="",
                inserted=False,
                ledger_path=resolved_ledger_path,
                repo_root=root,
                mode=selected_mode,
                source=source,
                event_type=event_type,
            )

    payload = _normalize_payload(event.get("payload", event.get("data")))
    ts_utc = str(event.get("ts_utc") or event.get("ts") or datetime.now(timezone.utc).isoformat())
    session_id = event.get("session_id")
    instance_id = str(event.get("instance_id") or os.getenv("DOPEMUX_INSTANCE_ID", "A"))

    project_id = str(root)
    workspace_id = str(event.get("workspace_id") or project_id)

    redactor = _load_wma_redactor(root)
    redacted_payload = redactor.redact_payload(payload)

    # Generate event_id BEFORE injecting project_id (Packet D §3.3)
    # project_id is machine-specific and must not affect event identity
    event_id = str(
        event.get("event_id")
        or event.get("id")
        or _deterministic_event_id(
            event_type=event_type,
            session_id=session_id,
            ts_utc=ts_utc,
            payload=redacted_payload,
        )
    )

    # Inject project_id AFTER event_id generation for storage/routing only
    redacted_payload["project_id"] = project_id

    ledger_path = _resolve_ledger_path(root)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    schema_path = _resolve_wma_schema_path(root)
    migrations_dir = _resolve_wma_migrations_dir(root)

    conn = sqlite3.connect(str(ledger_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        _apply_journal_mode(conn)
        _ensure_schema_initialized(
            conn,
            root,
            schema_path,
            migrations_dir,
            ledger_path,
        )
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO raw_activity_events (
                id, workspace_id, instance_id, session_id,
                ts_utc, event_type, source,
                payload_json, redaction_level, ttl_days, created_at_utc,
                write_principal, write_principal_self_asserted
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                event_id,
                workspace_id,
                instance_id,
                session_id,
                ts_utc,
                event_type,
                source,
                json.dumps(redacted_payload, ensure_ascii=True),
                "strict",
                int(event.get("ttl_days", 7)),
                datetime.now(timezone.utc).isoformat(),
                write_principal,
            ),
        )
        conn.commit()
        inserted = cur.rowcount > 0
    finally:
        conn.close()

    should_emit_event_bus = emit_event_bus
    if should_emit_event_bus is None:
        should_emit_event_bus = (
            os.getenv("DOPEMUX_CAPTURE_EMIT_EVENTBUS", "false").strip().lower()
            in {"1", "true", "yes", "on"}
        )

    if should_emit_event_bus:
        _emit_to_event_stream(
            {
                "id": event_id,
                "workspace_id": workspace_id,
                "instance_id": instance_id,
                "session_id": session_id,
                "event_type": event_type,
                "source": source,
                "payload": redacted_payload,
                "ts_utc": ts_utc,
                "write_principal": write_principal,
            }
        )

    return CaptureResult(
        event_id=event_id,
        inserted=inserted,
        ledger_path=ledger_path,
        repo_root=root,
        mode=selected_mode,
        source=source,
        event_type=event_type,
    )
