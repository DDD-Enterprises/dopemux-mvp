"""Repo-aware MCP lifecycle reconciler: plan, preflight, start/stop/status.

Uses Packet 001 doctor for preflight. Never adopts unlabeled containers.
"""

from __future__ import annotations

import contextlib
import enum
import json
import re
import shlex
import shutil
import socket
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import (
    Any,
    Callable,
    ContextManager,
    Dict,
    List,
    Mapping,
    Optional,
    Sequence,
    Set,
    Tuple,
    Union,
)

from . import conport_tenant as ct
from . import docker_inspect as di
from . import docker_runtime as dr
from .doctor import DoctorReport, run_mcp_doctor
from .envrc import load_envrc, merge_envrc_into_environ, safe_port_int
from .locks import (
    instance_lock,
    locked_reload_and_save,
    provision_lock,
    registry_lock,
    reserved_port_lock,
    save_state_locked,
)
from .port_diagnostics import instance_id_for_path
from .port_leases import PortLeaseRegistry, default_lease_registry_path
from .runtime_registry import (
    RegistryError,
    RuntimeRegistry,
    build_instance_record,
    default_registry_path,
)
from .runtime_state import (
    ENVRC_FILENAME,
    PROJECT_MCP_FILENAME,
    ProjectIdentityView,
    load_mcp_json,
    resolve_identity_view,
)

SCHEMA_VERSION = "1.0"


class _EventbusPin(enum.Enum):
    UNPINNED = "unpinned"


# `run_lifecycle(expected_dope_memory_eventbus=...)` default: no value
# confirmed by the caller. None is a real pinned value (the flag is
# omitted), so it cannot be the default.
EVENTBUS_UNPINNED = _EventbusPin.UNPINNED

PROJECT_SCOPED_DEFAULT = ("conport", "dope-memory", "task-orchestrator")

# Doctor finding codes that block start mutations
BLOCKING_FINDING_CODES = frozenset(
    {
        "PROJECT_IDENTITY_UNKNOWN",
        "WORKTREE_ROOT_UNKNOWN",
        "PROJECT_ROOT_UNKNOWN",
        "MCP_JSON_PARSE_ERROR",
        "ENVRC_PARSE_ERROR",
        "MCP_JSON_MISSING",
        "TRANSPORT_MISMATCH",
        "PORT_RESERVED_COLLISION",
        "PORT_INTRA_CONFIG_COLLISION",
        "PORT_OWNED_BY_OTHER_PROJECT",
        "DOCKER_UNAVAILABLE",
        "DOCKER_CONTAINER_WRONG_PROJECT",
        "DOCKER_CONTAINER_UNLABELED_UNKNOWN",
        "DOCKER_CONTAINER_PORT_COLLISION",
        "TASK_ORCHESTRATOR_WRONG_PROJECT_RUNTIME",
    }
)

# For start/restart a doctor container finding (computed against the envrc ports
# before allocation) is carried only while its container publishes a port in the
# RESOLVED port map; see `_split_deferred_doctor`.
DEFERRED_DOCTOR_CODE_PREFIX = "DOCKER_CONTAINER_"

# Informational doctor codes that should not block (lifecycle neutralizes compose hazards)
NON_BLOCKING_EVEN_IF_IN_SET = frozenset(
    {
        # These become non-blocking when we use generated override (not raw compose)
        "COMPOSE_REQUIRED_IN_CWD",
        "COMPOSE_CONTAINER_NAME_DEFAULT_COLLISION_RISK",
        "COMPOSE_MEMORY_VOLUME_RELATIVE_CWD_RISK",
        "COMPOSE_WORKSPACE_ID_MISSING_RISK",
        "COMPOSE_INSTANCE_ID_ONLY_INSUFFICIENT",
        "DUAL_ALLOCATION_BRAINS",
        "INSTANCE_OVERLAY_NOT_WIRED_TO_INIT",
        "PORT_HASH_BUCKET_COLLISION_RISK",
        "PORT_REBIND_MISSING",
        "PORT_NOT_LISTENING",
        "PORT_LISTENING",
        "PORT_OWNERSHIP_UNKNOWN",
        "PORT_EXPECTED",
        "DOCKER_CONTAINER_NOT_FOUND",
        "GLOBAL_SERVICE_DEAD",
        "GLOBAL_LOCAL_DUPLICATE",
        "TASK_ORCHESTRATOR_PROJECT_IDENTITY_UNKNOWN",
    }
)


def _port_is_free(port: int, host: str = "127.0.0.1") -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    try:
        return sock.connect_ex((host, port)) != 0
    finally:
        sock.close()


def _service_instance_id(slug: str, worktree_hash: str, service: str) -> str:
    return f"{slug}-{worktree_hash}-{service}"


@dataclass
class LifecycleResult:
    schema_version: str
    operation: str
    dry_run: bool
    status: str
    project_identity: Dict[str, Any]
    services: List[Dict[str, Any]]
    blocking_findings: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[Dict[str, Any]] = field(default_factory=list)
    registry_path: str = ""
    runtime_artifacts: List[str] = field(default_factory=list)
    recommended_next_actions: List[str] = field(default_factory=list)
    exit_code: int = 0
    registry: Optional[Dict[str, Any]] = None
    docker: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "schema_version": self.schema_version,
            "operation": self.operation,
            "dry_run": self.dry_run,
            "status": self.status,
            "project_identity": self.project_identity,
            "services": self.services,
            "blocking_findings": self.blocking_findings,
            "warnings": self.warnings,
            "registry_path": self.registry_path,
            "runtime_artifacts": self.runtime_artifacts,
            "recommended_next_actions": self.recommended_next_actions,
        }
        if self.registry is not None:
            d["registry"] = self.registry
        if self.docker is not None:
            d["docker"] = self.docker
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"


def resolve_target_repo(
    repo: Optional[str | Path], *, cwd: Optional[Path] = None
) -> Path:
    """Explicit ``repo`` wins; otherwise the git top-level of ``cwd`` (default process cwd)."""
    if repo is not None:
        path = Path(repo).expanduser().resolve()
    else:
        base = Path(cwd).expanduser().resolve() if cwd is not None else Path.cwd().resolve()
        path = base
        if base.is_dir():
            try:
                proc = subprocess.run(
                    ["git", "rev-parse", "--show-toplevel"],
                    cwd=base,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                proc = None
            if proc is not None and proc.returncode == 0 and proc.stdout.strip():
                path = Path(proc.stdout.strip()).resolve()
    if not path.is_dir():
        raise FileNotFoundError(f"Target path not found: {path}")
    return path


def select_services(
    requested: Optional[Sequence[str]],
    mcp_servers: Mapping[str, Any],
    catalog: Mapping[str, Any],
) -> List[str]:
    if requested:
        return [s.strip() for s in requested if s.strip()]
    # Prefer local .mcp.json project-scoped entries
    names = []
    for name in mcp_servers.keys():
        spec = (catalog.get("servers") or {}).get(name) or {}
        if isinstance(spec, dict) and spec.get("scope") == "per-worktree":
            names.append(name)
        elif name in PROJECT_SCOPED_DEFAULT:
            names.append(name)
    if not names:
        names = list(PROJECT_SCOPED_DEFAULT)
    return names


def _doctor_blocking_findings(
    doctor: DoctorReport,
    *,
    services: Sequence[str],
    strategy_neutralizes_compose: bool = True,
) -> List[Dict[str, Any]]:
    blocking = []
    for f in doctor.findings:
        code = f.get("code") or ""
        if code in NON_BLOCKING_EVEN_IF_IN_SET and strategy_neutralizes_compose:
            continue
        # Only block PORT_RESERVED_COLLISION for formula when configured ports differ —
        # filter: block if service is requested and finding mentions reserved for configured
        if code == "PORT_RESERVED_COLLISION":
            evidence = " ".join(f.get("evidence") or [])
            # Block configured collisions always; formula-only is warn if envrc has safe ports
            if "source=formula" in evidence and "source=configured" not in evidence:
                # Downgrade pure-formula reserved collision if we have configured ports from envrc
                continue
        if code in BLOCKING_FINDING_CODES:
            # Scope transport mismatch etc. to requested services when service field set
            svc = f.get("service")
            if svc and svc not in services and code == "TRANSPORT_MISMATCH":
                continue
            if svc and svc not in services and code.startswith("DOCKER_CONTAINER"):
                continue
            # Another project's orchestrator on :7890 blocks only a start that
            # includes task-orchestrator; conport/dope-memory start regardless (T6).
            if svc and svc not in services and code.startswith("TASK_ORCHESTRATOR_"):
                continue
            blocking.append(f)
        elif f.get("severity") == "FAIL" and code not in NON_BLOCKING_EVEN_IF_IN_SET:
            # Extra hard FAILs
            if code.startswith("MCP_DOCTOR"):
                continue
            svc = f.get("service")
            if svc and svc not in services:
                continue
            if code in BLOCKING_FINDING_CODES:
                blocking.append(f)
    return blocking


def _extract_ports(env: Mapping[str, str], services: Sequence[str], catalog: Mapping[str, Any]) -> Dict[str, int]:
    ports: Dict[str, int] = {}
    for name in services:
        spec = (catalog.get("servers") or {}).get(name) or {}
        if not isinstance(spec, dict):
            continue
        for key in [spec.get("port_var")] + [
            e.get("var") for e in (spec.get("extra_port_vars") or []) if isinstance(e, dict)
        ]:
            if not key:
                continue
            p = safe_port_int(env, str(key))
            if p is not None:
                ports[str(key)] = p
    return ports


class PortAllocationBlocked(RuntimeError):
    """Lease allocation refused; ``findings`` carries the allocator's reasons."""

    def __init__(self, message: str, findings: Optional[List[Dict[str, Any]]] = None) -> None:
        super().__init__(message)
        self.findings: List[Dict[str, Any]] = list(findings or [])


def _port_vars_for(name: str, catalog: Mapping[str, Any]) -> List[str]:
    spec = (catalog.get("servers") or {}).get(name) or {}
    if not isinstance(spec, dict):
        return []
    out = [spec.get("port_var")] + [
        e.get("var") for e in (spec.get("extra_port_vars") or []) if isinstance(e, dict)
    ]
    return [str(v) for v in out if v]


def _leased_ports(
    lease_reg: PortLeaseRegistry,
    identity: ProjectIdentityView,
    wanted: Sequence[str],
) -> Dict[str, int]:
    """Active leases that belong to this project/worktree, keyed by port env var."""
    found: Dict[str, int] = {}
    for lease in lease_reg.active_leases():
        var = lease.get("port_var")
        if var not in wanted or not lease.get("port"):
            continue
        if lease_reg.identity_matches(
            lease,
            worktree_root=identity.worktree_root,
            project_root=identity.project_root,
            worktree_hash=identity.worktree_hash,
            project_id=identity.project_id,
        ):
            found[str(var)] = int(lease["port"])
    return found


def _service_for_port_var(var: str, catalog: Mapping[str, Any]) -> Optional[str]:
    for name in (catalog.get("servers") or {}):
        if var in _port_vars_for(str(name), catalog):
            return str(name)
    return None


def _leases_held_by_other_service(
    leased: Mapping[str, int],
    catalog: Mapping[str, Any],
    docker: Optional[di.DockerInspectResult],
    project_id: Optional[str],
) -> Dict[str, str]:
    """``{port_var: owner}`` for leased ports published by another service's container.

    Same condition as the ``DOCKER_CONTAINER_PORT_COLLISION`` service-label check
    in ``_collision_checks``: managed, this ``dopemux.project_id``, and a
    ``dopemux.service`` that is not the service the port variable belongs to.
    """
    if docker is None or not docker.available or not project_id:
        return {}
    owners: Dict[int, di.DockerContainerInfo] = {}
    for c in docker.containers:
        for published in c.published_ports or []:
            owners[int(published)] = c
    held: Dict[str, str] = {}
    for var, port in leased.items():
        owner = owners.get(int(port))
        if owner is None:
            continue
        labels = owner.labels or {}
        service = _service_for_port_var(var, catalog)
        owner_service = labels.get("dopemux.service") or ""
        if (
            labels.get(dr.LABEL_MANAGED) == "true"
            and labels.get("dopemux.project_id") == project_id
            and service
            and owner_service
            and owner_service != service
        ):
            held[var] = f"{owner.name} (service={owner_service})"
    return held


def _ports_published_by_this_instance(
    docker: Optional[di.DockerInspectResult], identity: ProjectIdentityView
) -> Set[int]:
    """Host ports the running, managed containers of this worktree instance publish."""
    if docker is None or not docker.available:
        return set()
    out: Set[int] = set()
    for c in docker.containers:
        labels = c.labels or {}
        if (
            labels.get(dr.LABEL_MANAGED) == "true"
            and labels.get("dopemux.project_id") == identity.project_id
            and labels.get("dopemux.worktree_hash") == identity.worktree_hash
        ):
            out.update(int(p) for p in (c.published_ports or []))
    return out


def _resolve_ports(
    identity: ProjectIdentityView,
    selected: Sequence[str],
    catalog: Mapping[str, Any],
    *,
    lease_path: Path,
    source: str = "dopemux mcp start",
    env: Optional[Mapping[str, str]] = None,
    allocate: bool = True,
    dry_run: bool = False,
    planned: Optional[List[PortLeaseRegistry]] = None,
    is_free_fn: Optional[Callable[[int], bool]] = None,
    docker: Optional[di.DockerInspectResult] = None,
) -> Dict[str, int]:
    """Port map ``{port_env_var: port}`` for ``selected`` services.

    Order without ``allocate``: active leases bound to this project/worktree
    win over informational envrc/process ports; variables without leases retain
    their env values. With ``allocate``
    the next paragraph decides which env ports count, and the rest are allocated
    and persisted as new leases under ``registry_lock``. The lock is held
    only for the release/allocate-and-save step. Task Orchestrator is a reserved
    singleton port, never leased, and is left to the caller's default.

    With ``allocate`` (Task B7-2), an env/envrc port of a leased service counts only
    when this identity holds an active lease for that variable on that very port
    (``_leased_ports``). Otherwise it is a preferred value for the locked
    allocation: an existing lease of this identity for the variable wins; with none
    (``init`` wrote the envrc, then a ``stop`` released the leases) the preferred
    port is leased when no other lease holds it and the socket is free (a port this
    worktree's own running sidecar publishes counts as free), else a fresh one, and
    the returned port replaces the envrc's (the envrc is informational). Without
    ``allocate`` (status, doctor, stop) no registry mutation is performed.
    A dry run calculates the real allocation plan against an in-memory registry
    and never creates a lease lock file, releases persisted leases or saves.
    When a dry run allocates and ``planned`` is given, that in-memory registry
    (stale leases released, planned leases added) is appended to it, so the
    caller validates the plan against the state a real start would leave and
    not against the untouched file.

    With ``docker`` and ``allocate``, a leased port that a same-project container
    of another service publishes (a cross-service collision an older
    one-service-at-a-time allocation could write) is released and re-allocated
    instead of failing the start.
    """
    ports = _extract_ports(env or {}, selected, catalog)
    if not allocate:
        if identity.worktree_root and identity.project_root:
            lease_vars = [v for n in selected if n != "task-orchestrator"
                          for v in _port_vars_for(n, catalog)]
            ports.update(
                _leased_ports(
                    PortLeaseRegistry.load(lease_path), identity, lease_vars
                )
            )
        return ports
    if identity.worktree_root and identity.project_root:
        lease_vars = [
            v
            for n in selected
            if n != "task-orchestrator"
            for v in _port_vars_for(n, catalog)
        ]
        held = _leased_ports(PortLeaseRegistry.load(lease_path), identity, lease_vars)
        for var in lease_vars:
            if var in ports and held.get(var) != ports[var]:
                # Not backed by this identity's lease for that port: a preference
                # only. `existing_envrc=env` below still offers it to the allocator,
                # which reuses this identity's lease for the variable if it has one,
                # else leases the preferred port if it is free and unclaimed.
                del ports[var]
    lease_services = [
        n
        for n in selected
        if n != "task-orchestrator" and any(v not in ports for v in _port_vars_for(n, catalog))
    ]
    if not lease_services or not identity.worktree_root or not identity.project_root:
        return ports

    wanted = [v for n in lease_services for v in _port_vars_for(n, catalog)]
    current = _leased_ports(PortLeaseRegistry.load(lease_path), identity, wanted)
    leased = {var: port for var, port in current.items() if var not in ports}
    stale = _leases_held_by_other_service(leased, catalog, docker, identity.project_id)
    for var, port in leased.items():
        if var not in stale:
            ports.setdefault(var, port)
    lease_services = [
        n for n in lease_services if any(v not in ports for v in _port_vars_for(n, catalog))
    ]
    if not lease_services:
        return ports

    from .port_allocator import allocate_ports, port_is_free

    # B7-2: a port this worktree's own running sidecar publishes is not "taken": a
    # preferred envrc port it holds (its lease was lost) is leased as it is.
    own_ports = _ports_published_by_this_instance(docker, identity)
    base_is_free = is_free_fn or port_is_free

    def own_or_free(port: int) -> bool:
        return int(port) in own_ports or base_is_free(port)

    alloc_is_free: Optional[Callable[[int], bool]] = (
        own_or_free if own_ports else is_free_fn
    )

    # Exactly the call `mcp_commands._allocate_ports` makes (allocate_ports_map):
    # no `identity=`, so the allocator derives the same lease identity as `init`.
    from contextlib import nullcontext

    with (nullcontext() if dry_run else registry_lock(lease_path)):
        leases = PortLeaseRegistry.load(lease_path)
        if stale:
            for lease in leases.active_leases():
                var = str(lease.get("port_var") or "")
                if (
                    var in stale
                    and int(lease.get("port") or 0) == leased[var]
                    and leases.identity_matches(
                        lease,
                        worktree_root=identity.worktree_root,
                        project_root=identity.project_root,
                        worktree_hash=identity.worktree_hash,
                        project_id=identity.project_id,
                    )
                ):
                    leases.mark_released(lease_id=str(lease.get("lease_id")))
            if not dry_run:
                leases.save()
        result = allocate_ports(
            lease_services,
            catalog,
            worktree=identity.worktree_root,
            project_root=identity.project_root,
            existing_envrc=env,
            registry=leases,
            persist=not dry_run,
            dry_run=dry_run,
            source=source,
            is_free_fn=alloc_is_free,
        )
    if result.status == "BLOCKED":
        msgs = "; ".join(f["message"] for f in result.blocking_findings if f.get("message"))
        raise PortAllocationBlocked(
            msgs or "Port allocation blocked", result.blocking_findings
        )
    if dry_run and planned is not None:
        # The allocator skips registry writes in a dry run but still reports
        # the leases it would create; apply them to the in-memory copy only.
        for entry in result.leases:
            leases.upsert_lease(entry)
        planned.append(leases)
    for var, port in result.ports.items():
        ports.setdefault(str(var), int(port))
    return ports


def runtime_dir_for_paths(
    *, project_root: str | Path, worktree_hash: str, registry_path: Optional[Path] = None
) -> Path:
    """The one rule for a worktree's runtime dir: ``<registry dir>/<slug>-<worktree_hash>``."""
    slug = dr.project_slug(Path(project_root).name)
    base = registry_path or default_registry_path()
    return base.parent / f"{slug}-{worktree_hash}"


def runtime_dir_for(
    identity: ProjectIdentityView, *, registry_path: Optional[Path] = None
) -> Path:
    """Per-worktree runtime dir: ``<registry dir>/<slug>-<worktree_hash>``.

    Shared by the start path, the launcher and reap so they agree on one path.
    """
    worktree_root = identity.worktree_root
    project_root = identity.project_root or worktree_root
    if not worktree_root or not project_root:
        raise ValueError("identity has no worktree_root/project_root")
    worktree_hash = identity.worktree_hash or instance_id_for_path(worktree_root)
    return runtime_dir_for_paths(
        project_root=project_root, worktree_hash=worktree_hash, registry_path=registry_path
    )


def _port_to_expected_service(
    port: int,
    *,
    services: Sequence[str],
    ports: Mapping[str, int],
    catalog: Mapping[str, Any],
) -> Optional[str]:
    """Map a host port back to the requested MCP service that owns it."""
    for svc in services:
        svc_ports = _ports_for_service(svc, ports, catalog)
        if any(int(p) == int(port) for p in svc_ports.values()):
            return svc
    # Fallback: port env-var naming conventions
    for var, p in ports.items():
        if int(p) != int(port):
            continue
        key = str(var).upper()
        if key.startswith("CONPORT"):
            return "conport"
        if key.startswith("DOPE_MEMORY") or key.startswith("DOPEMEMORY"):
            return "dope-memory"
        if key.startswith("TASK_ORCHESTRATOR"):
            return "task-orchestrator"
    return None


def _collision_checks(
    *,
    services: Sequence[str],
    ports: Mapping[str, int],
    container_names: Mapping[str, str],
    docker: di.DockerInspectResult,
    project_id: str,
    worktree_root: str,
    worktree_hash: str,
    catalog: Optional[Mapping[str, Any]] = None,
) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    catalog = catalog or {}
    if not docker.available:
        findings.append(
            {
                "code": "DOCKER_UNAVAILABLE",
                "severity": "FAIL",
                "message": docker.error or "Docker unavailable",
                "service": None,
            }
        )
        return findings

    by_name = {c.name: c for c in docker.containers}
    port_owners: Dict[int, di.DockerContainerInfo] = {}
    for c in docker.containers:
        for p in c.published_ports:
            port_owners[p] = c

    for svc, cname in container_names.items():
        if svc not in services:
            continue
        existing = by_name.get(cname)
        if not existing:
            # also match prefix
            for c in docker.containers:
                if c.name == cname or c.name.endswith(cname):
                    existing = c
                    break
        if existing:
            labels = existing.labels or {}
            managed = labels.get(dr.LABEL_MANAGED) == "true"
            if not managed:
                findings.append(
                    {
                        "code": "DOCKER_CONTAINER_UNLABELED_UNKNOWN",
                        "severity": "FAIL",
                        "service": svc,
                        "message": (
                            f"Container {existing.name} exists without dopemux.managed=true; "
                            "refusing to adopt"
                        ),
                    }
                )
            elif labels.get("dopemux.project_id") and labels.get("dopemux.project_id") != project_id:
                findings.append(
                    {
                        "code": "DOCKER_CONTAINER_WRONG_PROJECT",
                        "severity": "FAIL",
                        "service": svc,
                        "message": f"Container {existing.name} belongs to another project",
                    }
                )
            elif labels.get("dopemux.service") and labels.get("dopemux.service") != svc:
                findings.append(
                    {
                        "code": "DOCKER_CONTAINER_WRONG_PROJECT",
                        "severity": "FAIL",
                        "service": svc,
                        "message": f"Container {existing.name} labels service mismatch",
                    }
                )

    for var, port in ports.items():
        owner = port_owners.get(port)
        if not owner:
            continue
        labels = owner.labels or {}
        managed = labels.get(dr.LABEL_MANAGED) == "true"
        expected_svc = _port_to_expected_service(
            int(port), services=services, ports=ports, catalog=catalog
        )
        expected_cname = container_names.get(expected_svc or "", "")
        # Only treat as "ours" when name matches the *expected* MCP service/container —
        # never the owner's own name fragment (avoids accepting <repo>_db on MCP ports).
        expected_name_substrings = [
            s
            for s in (
                expected_svc or "",
                expected_cname,
                "task-orchestrator" if expected_svc == "task-orchestrator" else "",
            )
            if s
        ]
        ownership = di.classify_container_ownership(
            owner,
            project_root=worktree_root,
            workspace_id=worktree_root,
            project_id=project_id,
            expected_ports=[int(port)],
            expected_name_substrings=expected_name_substrings,
            project_slug_hints=[project_id, Path(worktree_root).name if worktree_root else ""],
        )
        owner_svc_label = labels.get("dopemux.service") or ""
        # Explicit service-label mismatch on our port → always collision
        if (
            managed
            and expected_svc
            and owner_svc_label
            and owner_svc_label != expected_svc
            and labels.get("dopemux.project_id") == project_id
        ):
            findings.append(
                {
                    "code": "DOCKER_CONTAINER_PORT_COLLISION",
                    "severity": "FAIL",
                    "service": expected_svc,
                    "message": (
                        f"Port :{port} ({var}) held by same-project container "
                        f"{owner.name} labeled service={owner_svc_label} "
                        f"(expected {expected_svc})"
                    ),
                }
            )
            continue
        # The launcher's owner rule (`_check_sidecar_owner`) for same-project
        # containers: a worktree-scoped sidecar is ours only with our worktree hash.
        # Another project's owner falls through to PORT_OWNED_BY_OTHER_PROJECT below.
        owner_hash = labels.get("dopemux.worktree_hash")
        if (
            managed
            and labels.get("dopemux.project_id") == project_id
            and labels.get("dopemux.scope", "worktree") == "worktree"
            and owner_hash
            and owner_hash != worktree_hash
        ):
            findings.append(
                {
                    "code": "DOCKER_CONTAINER_PORT_COLLISION",
                    "severity": "FAIL",
                    "service": expected_svc,
                    "message": (
                        f"Port :{port} ({var}) held by same-project container "
                        f"{owner.name} of another worktree ({owner_hash})"
                    ),
                }
            )
            continue
        if (
            managed
            and not labels.get("dopemux.project_id")
            and ownership == "WRONG_PROJECT"
        ):
            findings.append(
                {
                    "code": "DOCKER_CONTAINER_PORT_COLLISION",
                    "severity": "FAIL",
                    "service": expected_svc,
                    "message": (
                        f"Port :{port} ({var}) held by managed container "
                        f"{owner.name} whose project root does not match"
                    ),
                }
            )
            continue
        if ownership in {"MATCH", "COMPOSE_MATCH"}:
            # Require that COMPOSE_MATCH is not just port+slug with wrong service name
            if ownership == "COMPOSE_MATCH" and expected_name_substrings:
                name_l = (owner.name or "").lower()
                if not any(s.lower() in name_l for s in expected_name_substrings if s):
                    findings.append(
                        {
                            "code": "DOCKER_CONTAINER_PORT_COLLISION",
                            "severity": "FAIL",
                            "service": expected_svc,
                            "message": (
                                f"Port :{port} ({var}) occupied by same-project container "
                                f"{owner.name} that is not the expected MCP service "
                                f"{expected_svc or var}"
                            ),
                        }
                    )
                    continue
            # Owned by this project (explicit labels or compose secondary) — not a foreign collision
            continue
        if not managed:
            findings.append(
                {
                    "code": "DOCKER_CONTAINER_PORT_COLLISION",
                    "severity": "FAIL",
                    "service": expected_svc,
                    "message": (
                        f"Port :{port} ({var}) occupied by unlabeled container {owner.name}"
                    ),
                }
            )
        elif labels.get("dopemux.project_id") and labels.get("dopemux.project_id") != project_id:
            findings.append(
                {
                    "code": "PORT_OWNED_BY_OTHER_PROJECT",
                    "severity": "FAIL",
                    "service": labels.get("dopemux.service") or expected_svc,
                    "message": (
                        f"Port :{port} owned by project {labels.get('dopemux.project_id')} "
                        f"via {owner.name}"
                    ),
                }
            )
        # Same project + managed + matching service → OK (already_running path)
    return findings


def _to_start_gate(
    identity: ProjectIdentityView,
    docker: di.DockerInspectResult,
    *,
    catalog: Mapping[str, Any],
    ports: Mapping[str, int],
    is_free: Callable[[int], bool],
    prior_blocking: Sequence[Mapping[str, Any]] = (),
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Task Orchestrator fixed-port identity gate (Packet 005): ``(blocking, warnings)``.

    ``prior_blocking`` (findings the caller already holds) only suppresses a
    duplicate ``start_block_code`` entry, as when this ran inline.

    Start is allowed only when the fixed port is free or proven to serve this
    project. Runs under ``reserved_port_lock(7890)`` (host-wide, serialized
    with launchers and ``switch-project``, D7; re-entrant, so a caller already
    holding it does not deadlock). Fail-closed: any error, including taking the
    lock, is ``TASK_ORCHESTRATOR_START_BLOCKED_UNKNOWN_OWNER``.
    """
    blocking: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    try:
        with reserved_port_lock(7890):
            from .task_orchestrator_identity import (
                evaluate_fixed_port_state,
                identity_from_docker_labels,
            )

            to_spec = (catalog.get("servers") or {}).get("task-orchestrator") or {}
            to_port = ports.get(
                str(to_spec.get("port_var") or "TASK_ORCHESTRATOR_HTTP_PORT")
            ) or int(to_spec.get("default_port_base") or 7890)
            docker_identity = None
            if docker.available:
                from .task_orchestrator_identity import identity_from_container_heuristics

                matches = di.find_containers_for_service(
                    docker,
                    service_name="task-orchestrator",
                    expected_ports=[int(to_port)],
                    name_hints=["task-orchestrator", "orchestrator"],
                )
                for c in matches:
                    st = di.classify_container_ownership(
                        c,
                        project_root=identity.project_root,
                        workspace_id=identity.workspace_id,
                        project_id=identity.project_id,
                        expected_ports=[int(to_port)],
                        expected_name_substrings=["task-orchestrator"],
                        project_slug_hints=[
                            identity.project_id or "",
                            Path(identity.project_root or "").name,
                        ],
                    )
                    if st in {"MATCH", "WRONG_PROJECT"}:
                        docker_identity = identity_from_docker_labels(
                            c.labels or {},
                            port=int(to_port),
                            container_name=c.name,
                        )
                        break
                    if st in {"COMPOSE_MATCH", "UNLABELED"} and docker_identity is None:
                        docker_identity = identity_from_container_heuristics(
                            container_name=c.name,
                            labels=c.labels or {},
                            port=int(to_port),
                            target_project_root=identity.project_root,
                            target_project_id=identity.project_id,
                        )
                        if st == "COMPOSE_MATCH" or docker_identity.has_project_proof():
                            break
            to_eval = evaluate_fixed_port_state(
                port=int(to_port),
                target_project_id=identity.project_id,
                target_project_root=identity.project_root,
                target_workspace_id=identity.workspace_id,
                target_instance_id=identity.instance_id,
                target_worktree_hash=identity.worktree_hash,
                is_free_fn=is_free,
                docker_identity=docker_identity,
                skip_http=True,  # upstream jar has no /info|/health (006R)
                for_start=True,
            )
            for f in to_eval.findings:
                if f.get("severity") == "FAIL" or f.get("code", "").startswith(
                    "TASK_ORCHESTRATOR_START_BLOCKED"
                ):
                    blocking.append(
                        {
                            "code": f.get("code")
                            or to_eval.start_block_code
                            or "TASK_ORCHESTRATOR_START_BLOCKED_UNKNOWN_OWNER",
                            "severity": "FAIL",
                            "message": f.get("message") or "TO start blocked",
                            "service": "task-orchestrator",
                        }
                    )
                elif f.get("severity") in {"WARN", "UNKNOWN"}:
                    warnings.append(
                        {
                            "code": f.get("code"),
                            "severity": f.get("severity"),
                            "message": f.get("message"),
                            "service": "task-orchestrator",
                        }
                    )
            if not to_eval.start_allowed and to_eval.start_block_code:
                if not any(
                    b.get("code") == to_eval.start_block_code
                    for b in [*prior_blocking, *blocking]
                ):
                    blocking.append(
                        {
                            "code": to_eval.start_block_code,
                            "severity": "FAIL",
                            "message": (
                                f"task-orchestrator start blocked "
                                f"(match={to_eval.match} port={to_port})"
                            ),
                            "service": "task-orchestrator",
                        }
                    )
            elif to_eval.start_allowed and to_eval.match == "OK":
                warnings.append(
                    {
                        "code": "TASK_ORCHESTRATOR_START_ALLOWED",
                        "severity": "INFO",
                        "message": "task-orchestrator already running for target project",
                        "service": "task-orchestrator",
                    }
                )
            elif to_eval.start_allowed and to_eval.match == "FREE":
                warnings.append(
                    {
                        "code": "TASK_ORCHESTRATOR_START_ALLOWED",
                        "severity": "INFO",
                        "message": f"task-orchestrator fixed port :{to_port} free; start allowed",
                        "service": "task-orchestrator",
                    }
                )
    except Exception as exc:  # noqa: BLE001
        blocking.append(
            {
                "code": "TASK_ORCHESTRATOR_START_BLOCKED_UNKNOWN_OWNER",
                "severity": "FAIL",
                "message": f"TO identity preflight failed: {exc}",
                "service": "task-orchestrator",
            }
        )

    return blocking, warnings


def _split_deferred_doctor(
    findings: Sequence[Dict[str, Any]],
    docker: di.DockerInspectResult,
    ports: Mapping[str, int],
    expected_names: Sequence[str] = (),
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """``(kept, dropped)`` doctor container findings, judged against the resolved ports.

    A finding is kept when docker cannot be read, when it names no container
    (``evidence[0]`` is the container name), when that container bears one of
    ``expected_names`` (this run's container names: it is adoptable by name
    wherever it publishes), or when it publishes a resolved port. It is dropped
    only when an unrelated container holds just a stale envrc port or is gone.
    """
    if not docker.available:
        return list(findings), []
    resolved = {int(p) for p in ports.values() if isinstance(p, int)}
    kept: List[Dict[str, Any]] = []
    dropped: List[Dict[str, Any]] = []
    for f in findings:
        evidence = f.get("evidence") or []
        name = str(evidence[0]) if evidence else ""
        ours_by_name = any(name == e or name.endswith(e) for e in expected_names if e)
        held = any(
            (c.name == name or c.name.endswith(name))
            and resolved & {int(p) for p in c.published_ports}
            for c in docker.containers
        )
        (kept if not name or ours_by_name or held else dropped).append(f)
    return kept, dropped


def _resolved_port_findings(
    selected: Sequence[str],
    ports: Mapping[str, int],
    catalog: Mapping[str, Any],
) -> List[Dict[str, Any]]:
    """Duplicate and reserved ports in the resolved map (retained leases included)."""
    from .port_allocator import singleton_reserved_ports

    reserved = singleton_reserved_ports(catalog)
    reserved.setdefault(7890, "task-orchestrator")
    findings: List[Dict[str, Any]] = []
    seen: Dict[int, Tuple[str, str]] = {}
    for name in selected:
        spec = (catalog.get("servers") or {}).get(name) or {}
        if not isinstance(spec, dict):
            continue
        variables = [spec.get("port_var")] + [
            e.get("var")
            for e in (spec.get("extra_port_vars") or [])
            if isinstance(e, dict)
        ]
        for var in filter(None, variables):
            port = ports.get(str(var))
            if not isinstance(port, int):
                continue
            if name != "task-orchestrator" and port in reserved:
                findings.append(
                    {
                        "code": "PORT_RESERVED_COLLISION",
                        "severity": "FAIL",
                        "service": name,
                        "message": (
                            f"resolved port :{port} ({var}) is a reserved "
                            "singleton port"
                        ),
                    }
                )
            other = seen.get(port)
            if other is not None and other[0] != name:
                findings.append(
                    {
                        "code": "PORT_INTRA_CONFIG_COLLISION",
                        "severity": "FAIL",
                        "service": name,
                        "message": (
                            f"resolved ports collide: {other[1]}={port} and "
                            f"{var}={port}"
                        ),
                    }
                )
            else:
                seen.setdefault(port, (name, str(var)))
    return findings


@dataclass
class _Facts:
    """The mutable preflight facts of a lifecycle run and the findings derived from them."""

    registry: RuntimeRegistry
    docker: di.DockerInspectResult
    ports: Dict[str, int]
    blocking: List[Dict[str, Any]]
    warnings: List[Dict[str, Any]]


def _mutable_facts(
    op: str,
    *,
    orchestrator_gate: bool,
    dry_run: bool = False,
    identity: ProjectIdentityView,
    target: Path,
    selected: Sequence[str],
    catalog: Mapping[str, Any],
    reg_path: Path,
    docker_runner: Optional[Callable[..., Any]],
    doctor_env: Mapping[str, str],
    is_free: Callable[[int], bool],
    container_names: Mapping[str, str],
    project_id: str,
    worktree_root: str,
    blocking: Sequence[Dict[str, Any]],
    warnings: Sequence[Dict[str, Any]],
    deferred_doctor: Sequence[Dict[str, Any]] = (),
) -> _Facts:
    """Registry, docker snapshot and ports, with their findings appended (deduplicated).

    ``blocking``/``warnings`` are the findings that do not change (identity, envrc,
    ``.mcp.json``, doctor). One helper for the preflight and for the re-check under
    the instance lock (B2 fix round 1), so both compute the same thing. The
    task-orchestrator gate (``orchestrator_gate``) runs only in the preflight: the
    orchestrator part never runs under the instance lock and re-checks its owner
    under the reserved lock itself.
    """
    blocking = list(blocking)
    warnings = list(warnings)

    # Load registry
    if op == "status":
        registry = RuntimeRegistry.load(reg_path, create_missing=False)
    else:
        registry = RuntimeRegistry.load(reg_path, create_missing=False)
        if registry.parse_status == "ERROR" and op in {"start", "stop", "restart"}:
            blocking.append(
                {
                    "code": "REGISTRY_PARSE_ERROR",
                    "severity": "FAIL",
                    "message": f"Registry unreadable: {registry.error}",
                    "service": None,
                }
            )

    docker = di.inspect_running_containers(runner=docker_runner)

    planned_leases: List[PortLeaseRegistry] = []
    try:
        ports = _resolve_ports(
            identity,
            selected,
            catalog,
            lease_path=default_lease_registry_path(),
            env=doctor_env,
            allocate=op in {"start", "restart"},
            dry_run=dry_run,
            planned=planned_leases,
            is_free_fn=is_free,
            docker=docker,
        )
    except PortAllocationBlocked as exc:
        blocking.append(
            {
                "code": "PORT_ALLOCATION_BLOCKED",
                "severity": "FAIL",
                "message": str(exc),
                "service": None,
            }
        )
        blocking.extend(exc.findings)
        ports = _extract_ports(doctor_env, selected, catalog)

    # Task Orchestrator fixed-port identity gate (Packet 005). `_start_services`
    # repeats it under the reserved lock right before the TO start.
    if (
        orchestrator_gate
        and op in {"start", "restart"}
        and "task-orchestrator" in selected
    ):
        to_blocking, to_warnings = _to_start_gate(
            identity,
            docker,
            catalog=catalog,
            ports=ports,
            is_free=is_free,
            prior_blocking=blocking,
        )
        blocking.extend(to_blocking)
        warnings.extend(to_warnings)

    # Lease registry consistency (start only — recommend repair-config on mismatch)
    if op == "start":
        try:
            from .port_leases import PortLeaseRegistry

            # A dry run that planned an allocation is checked against that
            # plan: the file still holds the leases the plan releases or
            # replaces.
            if planned_leases:
                lease_reg = planned_leases[0]
            else:
                lease_reg = PortLeaseRegistry.load()
            if lease_reg.parse_status == "ERROR":
                blocking.append(
                    {
                        "code": "LEASE_REGISTRY_PARSE_ERROR",
                        "severity": "FAIL",
                        "message": f"Lease registry unreadable: {lease_reg.error}",
                        "service": None,
                    }
                )
            elif lease_reg.parse_status == "OK":
                # Reserved singleton ports (TO:7890) are never project-leased (006R)
                from .port_allocator import singleton_reserved_ports

                reserved = singleton_reserved_ports(catalog)
                reserved.setdefault(7890, "task-orchestrator")
                for var, port in ports.items():
                    if int(port) in reserved:
                        # Ignore invalid foreign leases on reserved ports; do not block start.
                        warnings.append(
                            {
                                "code": "ALLOCATOR_RESERVED_SINGLETON_PORT",
                                "severity": "INFO",
                                "message": (
                                    f"{var}={port} is reserved singleton "
                                    f"({reserved[int(port)]}); not lease-gated"
                                ),
                                "service": reserved.get(int(port)),
                            }
                        )
                        continue
                    ours = [
                        L
                        for L in lease_reg.active_leases()
                        if L.get("port_var") == var
                        and (
                            L.get("worktree_root") == (identity.worktree_root or str(target))
                            or L.get("worktree_hash") == identity.worktree_hash
                        )
                    ]
                    foreign = lease_reg.find_active_by_port(int(port))
                    if foreign and not lease_reg.identity_matches(
                        foreign,
                        worktree_root=identity.worktree_root or str(target),
                        project_root=identity.project_root,
                        worktree_hash=identity.worktree_hash,
                    ):
                        blocking.append(
                            {
                                "code": "LEASE_BELONGS_TO_OTHER_PROJECT",
                                "severity": "FAIL",
                                "message": f"Port {port} ({var}) leased to another project",
                                "service": None,
                            }
                        )
                    elif ours and int(ours[0].get("port") or 0) != int(port):
                        blocking.append(
                            {
                                "code": "LEASE_ENVRC_MISMATCH",
                                "severity": "FAIL",
                                "message": (
                                    f"Envrc {var}={port} != lease {ours[0].get('port')}; "
                                    "run `dopemux mcp repair-config --apply`"
                                ),
                                "service": None,
                            }
                        )
                    elif not ours:
                        warnings.append(
                            {
                                "code": "LEGACY_ENVRC_WITHOUT_LEASE",
                                "severity": "WARN",
                                "message": f"No lease for envrc {var}={port}",
                                "service": None,
                            }
                        )
                    else:
                        if not is_free(int(port)):
                            pass
        except Exception as exc:  # noqa: BLE001
            warnings.append(
                {
                    "code": "LEASE_UNKNOWN_OWNER",
                    "severity": "WARN",
                    "message": f"Lease check skipped: {exc}",
                    "service": None,
                }
            )

    # Missing required ports for selected services
    for name in selected:
        spec = (catalog.get("servers") or {}).get(name) or {}
        if not isinstance(spec, dict):
            blocking.append(
                {
                    "code": "CATALOG_SERVICE_UNKNOWN",
                    "severity": "FAIL",
                    "message": f"Service `{name}` not in catalog",
                    "service": name,
                }
            )
            continue
        pvar = spec.get("port_var")
        if pvar and pvar not in ports and name != "task-orchestrator":
            # TO has fixed default 7890
            if name == "task-orchestrator":
                ports.setdefault(str(pvar), int(spec.get("default_port_base") or 7890))
            else:
                blocking.append(
                    {
                        "code": "PORT_UNSET",
                        "severity": "FAIL",
                        "message": f"Required port env {pvar} unset for {name}",
                        "service": name,
                    }
                )
        if name == "task-orchestrator" and pvar:
            ports.setdefault(str(pvar), int(spec.get("default_port_base") or 7890))

    collision_findings = _collision_checks(
        services=selected,
        ports=ports,
        container_names=container_names,
        docker=docker,
        project_id=project_id,
        worktree_root=worktree_root,
        worktree_hash=identity.worktree_hash or instance_id_for_path(worktree_root),
        catalog=catalog,
    )
    if op in {"start", "restart"}:
        blocking.extend(collision_findings)
        blocking.extend(_resolved_port_findings(selected, ports, catalog))
        kept, dropped = _split_deferred_doctor(
            deferred_doctor, docker, ports, list(container_names.values())
        )
        blocking.extend(kept)
        for f in dropped:
            warnings.append(
                {
                    "code": "DOCTOR_PORT_FINDING_REEVALUATED",
                    "severity": "INFO",
                    "service": f.get("service"),
                    "message": (
                        f"doctor {f.get('code')} (computed against the envrc port "
                        "before allocation) is re-evaluated against the resolved "
                        f"ports: {f.get('message')}"
                    ),
                }
            )

    # Deduplicate blocking by code+service+message
    seen_b = set()
    uniq_blocking = []
    for f in blocking:
        key = (f.get("code"), f.get("service"), f.get("message"))
        if key in seen_b:
            continue
        seen_b.add(key)
        uniq_blocking.append(f)
    blocking = uniq_blocking

    return _Facts(
        registry=registry,
        docker=docker,
        ports=ports,
        blocking=blocking,
        warnings=warnings,
    )


def _docker_unavailable_finding(
    snapshot: di.DockerInspectResult, service: Optional[str] = None
) -> List[Dict[str, Any]]:
    """``[DOCKER_UNAVAILABLE]`` when ``snapshot`` could not be read, else ``[]``.

    Fix round 4: a snapshot re-read under or after the instance lock must fail
    closed. An unreadable docker lists no container, which would read as "already
    stopped" or "not running" and release state or start blindly.
    """
    if snapshot.available:
        return []
    return [
        {
            "code": "DOCKER_UNAVAILABLE",
            "severity": "FAIL",
            "message": snapshot.error or "Docker unavailable",
            "service": service,
        }
    ]


def _docker_failed_part(
    op: str,
    services: Sequence[str],
    findings: List[Dict[str, Any]],
    *,
    not_done: str,
    identity_dict: Dict[str, Any],
    reg_path: Path,
) -> LifecycleResult:
    """FAIL for ``services`` whose docker snapshot could not be read (nothing was run)."""
    return LifecycleResult(
        schema_version=SCHEMA_VERSION,
        operation=op,
        dry_run=False,
        status="FAIL",
        project_identity=identity_dict,
        services=[
            {
                "service": svc,
                "action": "failed",
                "reason": f"docker could not be read; not {not_done}",
                "findings": list(findings),
                "commands": [],
            }
            for svc in services
        ],
        blocking_findings=list(findings),
        registry_path=str(reg_path),
        exit_code=1,
        recommended_next_actions=[
            "Check that Docker answers (dopemux mcp doctor), then retry.",
        ],
    )


#: Findings that still block a ``stop`` (it needs no envrc, ports or free ports).
_STOP_HARD_CODES = frozenset(
    {"REGISTRY_PARSE_ERROR", "PROJECT_IDENTITY_UNKNOWN", "DOCKER_UNAVAILABLE"}
)


def _stop_blocking(blocking: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """A stop's blocking findings: all of them when one is a hard one, else none.

    For stop, only hard safety blocks (it does not need an envrc when the registry
    has entries).
    """
    if any(f.get("code") in _STOP_HARD_CODES for f in blocking):
        return blocking
    return []


def _blocked_result(
    op: str,
    *,
    dry_run: bool,
    selected: Sequence[str],
    blocking: List[Dict[str, Any]],
    warnings: List[Dict[str, Any]],
    container_names: Mapping[str, str],
    labels_by_service: Mapping[str, Dict[str, str]],
    ports: Mapping[str, int],
    catalog: Mapping[str, Any],
    identity_dict: Dict[str, Any],
    reg_path: Path,
) -> LifecycleResult:
    """The FAIL (``BLOCKED`` when dry) result of a run stopped by ``blocking`` findings."""
    svc_plans = [
        {
            "service": s,
            "action": "blocked",
            "reason": "preflight blocked",
            "container_name": container_names.get(s),
            "ports": {k: v for k, v in ports.items() if s.split("-")[0] in k.lower() or True},
            "labels": labels_by_service.get(s, {}),
            "runtime_files": [],
            "commands": [],
            "preflight_findings": [f for f in blocking if f.get("service") in (None, s)],
        }
        for s in selected
    ]
    # simplify ports in plan
    for plan in svc_plans:
        plan["ports"] = _ports_for_service(plan["service"], ports, catalog)
    return LifecycleResult(
        schema_version=SCHEMA_VERSION,
        operation=op,
        dry_run=dry_run,
        status="BLOCKED" if dry_run else "FAIL",
        project_identity=identity_dict,
        services=svc_plans,
        blocking_findings=blocking,
        warnings=warnings,
        registry_path=str(reg_path),
        exit_code=1,
        recommended_next_actions=[
            "Fix blocking preflight findings (doctor --json), then retry.",
            "Do not start via cwd compose env injection.",
        ],
    )


def run_lifecycle(
    operation: str,
    *,
    repo: Optional[str | Path] = None,
    services: Optional[Sequence[str]] = None,
    catalog: Mapping[str, Any],
    dry_run: bool = False,
    registry_path: Optional[Path] = None,
    docker_runner: Optional[Callable[..., Any]] = None,
    cmd_runner: Optional[Callable[..., Any]] = None,
    skip_doctor: bool = False,
    process_env: Optional[Mapping[str, str]] = None,
    port_is_free_fn: Optional[Callable[[int], bool]] = None,
    product_root: Optional[Path] = None,
    trust_env: bool = False,
    hold_instance_lock: bool = True,
    expected_dope_memory_eventbus: Union[
        Optional[bool], _EventbusPin
    ] = EVENTBUS_UNPINNED,
) -> LifecycleResult:
    """Execute start|stop|restart|status for project-scoped MCP sidecars.

    ``hold_instance_lock`` (default): a non-dry ``stop`` runs under the worktree's
    ``instance_lock``, and so do the worktree-scoped services of a ``start`` or
    ``restart`` (one acquisition for a restart's stop and start). The
    task-orchestrator part always runs outside it (B2: the reserved and instance
    locks are never nested). Callers that
    already hold the instance lock (the launcher) pass ``False``.

    ``expected_dope_memory_eventbus``: the target
    ``DOPE_MEMORY_EVENTBUS_ENABLED`` value the caller already confirmed (the
    launcher, under the instance lock). A dope-memory start or restart whose
    own read of the target envrc differs is blocked with
    ``DOPE_MEMORY_EVENTBUS_CHANGED`` before anything is written, so the
    sidecar starts with exactly the confirmed value.
    """
    op = operation.lower().strip()
    if op not in {"start", "stop", "restart", "status"}:
        raise ValueError(f"unsupported operation: {operation}")

    target = resolve_target_repo(repo)
    is_free = port_is_free_fn or _port_is_free
    envrc = load_envrc(target / ENVRC_FILENAME)
    doctor_env = merge_envrc_into_environ(dict(process_env or {}), envrc, override=True)
    mcp_json = load_mcp_json(target / PROJECT_MCP_FILENAME)
    mcp_servers = mcp_json.get("servers") or {}
    identity = resolve_identity_view(target, envrc_values=doctor_env, trust_env=trust_env)

    selected = select_services(services, mcp_servers, catalog)
    reg_path = registry_path or default_registry_path()

    # Doctor preflight (read-only; never creates registry)
    doctor: Optional[DoctorReport] = None
    if not skip_doctor and op != "status":
        doctor = run_mcp_doctor(
            target,
            catalog=catalog,
            skip_docker=False,
            skip_port_probe=True,
            process_env=doctor_env,
            trust_env=trust_env,
            docker_runner=docker_runner,
        )
    elif op == "status":
        doctor = run_mcp_doctor(
            target,
            catalog=catalog,
            skip_docker=False,
            skip_port_probe=False,
            process_env=doctor_env,
            trust_env=trust_env,
            docker_runner=docker_runner,
            port_is_free_fn=is_free,
        )

    blocking: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    # Identity blockers
    if not identity.project_id or identity.identity_confidence == "UNKNOWN":
        blocking.append(
            {
                "code": "PROJECT_IDENTITY_UNKNOWN",
                "severity": "FAIL",
                "message": "project identity unknown",
                "service": None,
            }
        )
    if not identity.worktree_root:
        blocking.append(
            {
                "code": "WORKTREE_ROOT_UNKNOWN",
                "severity": "FAIL",
                "message": "worktree root unknown",
                "service": None,
            }
        )
    if not identity.project_root:
        blocking.append(
            {
                "code": "PROJECT_ROOT_UNKNOWN",
                "severity": "FAIL",
                "message": "project root unknown",
                "service": None,
            }
        )
    if not envrc.present or envrc.parse_status == "MISSING":
        # Ports come from the lease registry now; the envrc is optional.
        warnings.append(
            {
                "code": "ENVRC_MISSING",
                "severity": "INFO",
                "message": f"No {ENVRC_FILENAME}; ports resolved from the lease registry",
                "service": None,
            }
        )
    elif envrc.parse_status == "ERROR":
        blocking.append(
            {
                "code": "ENVRC_PARSE_ERROR",
                "severity": "FAIL",
                "message": "envrc parse error",
                "service": None,
            }
        )
    elif envrc.parse_status == "PARTIAL":
        warnings.append(
            {
                "code": "ENVRC_PARTIAL_PARSE",
                "severity": "WARN",
                "message": (
                    f"envrc partial parse: {len(envrc.values)} keys loaded, "
                    f"{len(envrc.errors)} malformed line(s)"
                ),
                "service": None,
            }
        )
    if not mcp_json.get("present"):
        blocking.append(
            {
                "code": "MCP_JSON_MISSING",
                "severity": "FAIL",
                "message": f"Missing {PROJECT_MCP_FILENAME}",
                "service": None,
            }
        )
    elif mcp_json.get("parse_status") == "ERROR":
        blocking.append(
            {
                "code": "MCP_JSON_PARSE_ERROR",
                "severity": "FAIL",
                "message": "mcp.json parse error",
                "service": None,
            }
        )

    deferred_doctor: List[Dict[str, Any]] = []
    if doctor:
        doctor_blocking = _doctor_blocking_findings(
            doctor, services=selected, strategy_neutralizes_compose=True
        )
        for f in doctor_blocking:
            code = f.get("code") or ""
            if op in {"start", "restart"} and code.startswith(
                DEFERRED_DOCTOR_CODE_PREFIX
            ):
                deferred_doctor.append(f)
            else:
                blocking.append(f)
        for f in doctor.findings:
            if f.get("severity") == "WARN":
                warnings.append(f)

    worktree_root = identity.worktree_root or str(target)
    project_root = identity.project_root or str(target)
    project_id = identity.project_id or Path(project_root).name
    worktree_hash = identity.worktree_hash or instance_id_for_path(worktree_root)
    project_hash = identity.project_hash or ""
    slug = dr.project_slug(Path(project_root).name)
    compose_proj = dr.compose_project_name(slug, worktree_hash)

    container_names = {
        svc: dr.container_name_for(slug, worktree_hash, svc) for svc in selected
    }
    # Match wrapper scripts/mcp-wrappers/task-orchestrator-*-{stdio,http}:
    # state_id = <project-slug>-<sha256(project_root)[:16]> (== ProjectIdentity.project_id)
    # container_name = task-orchestrator-${state_id}
    if "task-orchestrator" in selected:
        to_state_id = identity.project_id
        if not to_state_id and project_hash:
            # Fallback: identity-style slug (keeps . _ - like the wrapper), not docker slug.
            to_slug = re.sub(
                r"[^a-z0-9._-]+", "-", Path(project_root).name.lower()
            ).strip("-") or "workspace"
            to_state_id = f"{to_slug}-{project_hash}"
        if to_state_id:
            container_names["task-orchestrator"] = f"task-orchestrator-{to_state_id}"

    labels_by_service: Dict[str, Dict[str, str]] = {}
    for svc in selected:
        spec = (catalog.get("servers") or {}).get(svc) or {}
        transport = str(spec.get("transport") or "unknown") if isinstance(spec, dict) else "unknown"
        scope = "worktree"
        if isinstance(spec, dict) and spec.get("state_scope") == "per-repo":
            scope = "project"
        elif isinstance(spec, dict) and spec.get("scope") == "singleton":
            scope = "singleton"
        iid = _service_instance_id(slug, worktree_hash, svc)
        labels_by_service[svc] = dr.build_labels(
            project_id=project_id,
            workspace_id=identity.workspace_id or worktree_root,
            project_root=project_root,
            worktree_root=worktree_root,
            project_hash=project_hash,
            worktree_hash=worktree_hash,
            instance_id=iid,
            service=svc,
            scope=scope,
            transport=transport,
        )

    eventbus_mode: Optional[bool] = None
    if "dope-memory" in selected and op in {"start", "restart"}:
        eventbus_refusal: Optional[Tuple[str, str]] = None
        try:
            eventbus_mode = dr.read_dope_memory_eventbus_mode(target / ENVRC_FILENAME)
        except (OSError, UnicodeError, ValueError):
            eventbus_refusal = (
                "DOPE_MEMORY_EVENTBUS_INVALID",
                f"Target {ENVRC_FILENAME}: {dr.DOPE_MEMORY_EVENTBUS_KEY} "
                "must have exactly one literal true or false declaration",
            )
        else:
            if (
                expected_dope_memory_eventbus is not EVENTBUS_UNPINNED
                and eventbus_mode is not expected_dope_memory_eventbus
            ):
                eventbus_refusal = (
                    "DOPE_MEMORY_EVENTBUS_CHANGED",
                    "Target dope-memory ingestion setting no longer "
                    "matches the value the caller confirmed; no start "
                    "applied. Review target envrc and reconnect explicitly.",
                )
        if eventbus_refusal is not None:
            # Before mutable facts: an invalid or unconfirmed mode must not
            # allocate leases, build images, create locks or overwrite
            # runtime artifacts.
            return _blocked_result(
                op,
                dry_run=dry_run,
                selected=selected,
                blocking=[
                    {
                        "code": eventbus_refusal[0],
                        "severity": "FAIL",
                        "service": "dope-memory",
                        "message": eventbus_refusal[1],
                    }
                ],
                warnings=warnings,
                container_names=container_names,
                labels_by_service=labels_by_service,
                ports=_extract_ports(doctor_env, selected, catalog),
                catalog=catalog,
                identity_dict=identity.to_dict(),
                reg_path=reg_path,
            )

    existing_tenant_only = False
    if "conport" in selected and op in {"start", "restart"}:
        try:
            # Capture actual process policy once; neither envrc nor process_env
            # overrides may weaken it during this invocation.
            existing_tenant_only = ct.existing_tenant_only_mode()
            if existing_tenant_only:
                ct.qualify_existing_tenant(identity)
        except ct.TenantError as exc:
            return _blocked_result(
                op,
                dry_run=dry_run,
                selected=selected,
                blocking=[
                    {
                        "code": exc.code,
                        "severity": "FAIL",
                        "service": "conport",
                        "message": exc.detail,
                    }
                ],
                warnings=warnings,
                container_names=container_names,
                labels_by_service=labels_by_service,
                ports=_extract_ports(doctor_env, selected, catalog),
                catalog=catalog,
                identity_dict=identity.to_dict(),
                reg_path=reg_path,
            )

    # The mutable facts: registry, docker snapshot, ports and every finding derived
    # from them. A start/restart re-takes them under the instance lock before its
    # worktree part runs (B2 fix round 1), so a reap that finished in between is seen.
    facts_kw: Dict[str, Any] = dict(
        dry_run=dry_run,
        identity=identity,
        target=target,
        selected=selected,
        catalog=catalog,
        reg_path=reg_path,
        docker_runner=docker_runner,
        doctor_env=doctor_env,
        is_free=is_free,
        container_names=container_names,
        project_id=project_id,
        worktree_root=worktree_root,
        blocking=list(blocking),
        warnings=list(warnings),
        deferred_doctor=list(deferred_doctor),
    )
    facts = _mutable_facts(op, orchestrator_gate=True, **facts_kw)
    registry, docker, ports = facts.registry, facts.docker, facts.ports
    blocking, warnings = facts.blocking, facts.warnings

    identity_dict = identity.to_dict()

    if op == "status":
        return _status_result(
            identity_dict=identity_dict,
            selected=selected,
            registry=registry,
            docker=docker,
            doctor=doctor,
            container_names=container_names,
            ports=ports,
            labels_by_service=labels_by_service,
            project_id=project_id,
            worktree_root=worktree_root,
            catalog=catalog,
            is_free=is_free,
            reg_path=reg_path,
            warnings=warnings,
        )

    if blocking and op in {"start", "stop", "restart"}:
        # stop can proceed only for managed matching; but still block on registry error
        if op == "stop":
            blocking = _stop_blocking(blocking)
        if blocking:
            return _blocked_result(
                op,
                dry_run=dry_run,
                selected=selected,
                blocking=blocking,
                warnings=warnings,
                container_names=container_names,
                labels_by_service=labels_by_service,
                ports=ports,
                catalog=catalog,
                identity_dict=identity_dict,
                reg_path=reg_path,
            )

    try:
        product = product_root or dr.product_root()
    except FileNotFoundError as exc:
        return LifecycleResult(
            schema_version=SCHEMA_VERSION,
            operation=op,
            dry_run=dry_run,
            status="FAIL",
            project_identity=identity_dict,
            services=[],
            blocking_findings=[
                {
                    "code": "PRODUCT_ROOT_UNKNOWN",
                    "severity": "FAIL",
                    "message": str(exc),
                    "service": None,
                }
            ],
            registry_path=str(reg_path),
            exit_code=2,
        )

    # One runtime dir (and launch.lock) for every branch below.
    runtime_dir = runtime_dir_for_paths(
        project_root=project_root, worktree_hash=worktree_hash, registry_path=reg_path
    )
    # D7/D8: a CLI start/restart/stop holds the instance lock that reap takes before
    # stopping anything, so an automatic reap never removes this instance mid-step.
    # The launcher already holds it around its start (hold_instance_lock=False; the
    # lock is not re-entrant). Dry runs never lock.
    lock_instance = hold_instance_lock and not dry_run

    if op == "stop":
        stop_kw: Dict[str, Any] = dict(
            release_state=True,
            full_stop=not services,
            selected=selected,
            identity_dict=identity_dict,
            project_id=project_id,
            worktree_root=worktree_root,
            container_names=container_names,
            labels_by_service=labels_by_service,
            registry=registry,
            docker=docker,
            dry_run=dry_run,
            reg_path=reg_path,
            product=product,
            compose_proj=compose_proj,
            cmd_runner=cmd_runner,
            ports=ports,
            catalog=catalog,
            slug=slug,
            worktree_hash=worktree_hash,
            runtime_dir=runtime_dir,
        )
        if not lock_instance:
            return _stop_services(**stop_kw)
        # D8/D7: stop, lease release and runtime-dir removal are one step under the
        # instance lock (instance outside, registry inside), so a launcher mid-start
        # (it attaches under the same lock) is never cut off. _stop_services never
        # takes the reserved :7890 lock, so the orchestrator's stop may run here.
        with instance_lock(runtime_dir):
            # Fix round 3: the facts were read before the lock; a reap that finished
            # meanwhile removed the containers. Re-take them, as start/restart do, so
            # no `docker stop` targets a name that is already gone.
            now = _mutable_facts(op, orchestrator_gate=False, **facts_kw)
            # Fix round 4: an unreadable docker blocks (DOCKER_UNAVAILABLE is hard);
            # it would otherwise read as "already stopped" and release the state.
            now_blocking = _stop_blocking(
                now.blocking + _docker_unavailable_finding(now.docker)
            )
            if now_blocking:
                return _blocked_result(
                    op,
                    dry_run=dry_run,
                    selected=selected,
                    blocking=now_blocking,
                    warnings=now.warnings,
                    container_names=container_names,
                    labels_by_service=labels_by_service,
                    ports=now.ports,
                    catalog=catalog,
                    identity_dict=identity_dict,
                    reg_path=reg_path,
                )
            return _stop_services(
                **{
                    **stop_kw,
                    "registry": now.registry,
                    "docker": now.docker,
                    "ports": now.ports,
                }
            )

    # B2 (cycle 2): only the worktree-scoped services start and restart under the
    # instance lock. The task-orchestrator is project-scoped (reap never touches it)
    # and its start takes the reserved :7890 lock; switch-project calls this with
    # that lock held, so launch.lock around it would be instance -> reserved here and
    # reserved -> instance there (a deadlock). The two locks are never nested (see
    # locks.py). Its part runs outside the lock; a run in parts returns what one
    # call would.
    worktree_part = [s for s in selected if s != "task-orchestrator"]
    split = lock_instance and 0 < len(worktree_part) < len(selected)
    inside = worktree_part if split else selected
    outside = [s for s in selected if s == "task-orchestrator"] if split else []
    locking = lock_instance and bool(worktree_part)
    worktree_lock: ContextManager[Any] = (
        instance_lock(runtime_dir) if locking else contextlib.nullcontext()
    )

    def facts_under_lock() -> Tuple[Optional[LifecycleResult], Dict[str, Any]]:
        """Re-take the mutable facts once launch.lock is held (B2 fix round 1).

        The preflight ran unlocked: a reap that finished while this run waited for
        the lock has stopped the containers, released the leases and marked the
        entries stopped. ``(blocked result, {})`` when a finding now blocks the run,
        else ``(None, fresh registry/docker/ports)`` for the worktree part.
        """
        if not locking:
            return None, {}
        fresh = _mutable_facts(op, orchestrator_gate=False, **facts_kw)
        if fresh.blocking:
            return (
                _blocked_result(
                    op,
                    dry_run=dry_run,
                    selected=selected,
                    blocking=fresh.blocking,
                    warnings=fresh.warnings,
                    container_names=container_names,
                    labels_by_service=labels_by_service,
                    ports=fresh.ports,
                    catalog=catalog,
                    identity_dict=identity_dict,
                    reg_path=reg_path,
                ),
                {},
            )
        return None, {
            "registry": fresh.registry,
            "docker": fresh.docker,
            "ports": fresh.ports,
        }

    # Minor 1 (fix round 1): a missing image builds before launch.lock is taken, so
    # a long build never stalls the worktree's launchers on that lock.
    prebuilt = (
        _prebuild_images(
            inside,
            docker=docker,
            container_names=container_names,
            project_id=project_id,
            product=product,
            runtime_dir=runtime_dir,
            compose_proj=compose_proj,
            cmd_runner=cmd_runner,
            # a restart stops and starts the running ones again (fix round 3)
            include_running=op == "restart",
        )
        if locking
        else {}
    )
    start_kw: Dict[str, Any] = dict(
        identity=identity,
        identity_dict=identity_dict,
        project_id=project_id,
        project_root=project_root,
        worktree_root=worktree_root,
        project_hash=project_hash,
        worktree_hash=worktree_hash,
        slug=slug,
        compose_proj=compose_proj,
        container_names=container_names,
        labels_by_service=labels_by_service,
        ports=ports,
        doctor_env=doctor_env,
        registry=registry,
        docker=docker,
        dry_run=dry_run,
        reg_path=reg_path,
        product=product,
        catalog=catalog,
        cmd_runner=cmd_runner,
        is_free=is_free,
        target=target,
        docker_runner=docker_runner,
        envrc_values=dict(envrc.values),
        dope_memory_eventbus_enabled=eventbus_mode,
        eventbus_reconfigure=op == "restart",
        existing_tenant_only=existing_tenant_only,
    )

    if op == "restart":
        restart_stop_kw: Dict[str, Any] = dict(
            identity_dict=identity_dict,
            project_id=project_id,
            worktree_root=worktree_root,
            container_names=container_names,
            labels_by_service=labels_by_service,
            registry=registry,
            docker=docker,
            dry_run=dry_run,
            reg_path=reg_path,
            product=product,
            compose_proj=compose_proj,
            cmd_runner=cmd_runner,
            ports=ports,
            catalog=catalog,
            slug=slug,
            worktree_hash=worktree_hash,
        )

        def docker_now(
            part: Sequence[str], not_done: str
        ) -> Tuple[Dict[str, Any], Optional[LifecycleResult]]:
            """A docker snapshot read now for ``part`` (N1, fix rounds 2 to 4).

            The start half reads docker after the stops: the pre-stop snapshot still
            lists the sidecars just stopped, so the start would report them
            ``already_running`` and run no ``compose up``. The orchestrator stop reads
            it after the (possibly long) pre-build. Only docker is read again: a
            restart's stop releases no leases (no ``release_state``), so the ports
            stand, and the start's registry save reloads the file itself. Fails
            closed: an unreadable docker yields ``({}, FAIL for part)`` and nothing
            runs for that part (never the preflight snapshot instead). ``({}, None)``
            in a dry run.
            """
            if dry_run:
                return {}, None
            snapshot = di.inspect_running_containers(runner=docker_runner)
            unavailable = _docker_unavailable_finding(snapshot)
            if unavailable:
                return {}, _docker_failed_part(
                    op,
                    part,
                    unavailable,
                    not_done=not_done,
                    identity_dict=identity_dict,
                    reg_path=reg_path,
                )
            return {"docker": snapshot}, None

        # As in one call: every stop before any start, and a failed stop starts
        # nothing. The worktree stop and start share ONE lock acquisition.
        stops: List[LifecycleResult] = []
        starts: List[LifecycleResult] = []
        stop_res: Optional[LifecycleResult] = None
        if outside:
            now_kw, unread = docker_now(outside, "stopped")
            if unread is not None:
                # Nothing has been stopped yet: block the whole run, as a preflight
                # finding would (the worktree half is left untouched).
                return _blocked_result(
                    op,
                    dry_run=dry_run,
                    selected=selected,
                    blocking=unread.blocking_findings,
                    warnings=warnings,
                    container_names=container_names,
                    labels_by_service=labels_by_service,
                    ports=ports,
                    catalog=catalog,
                    identity_dict=identity_dict,
                    reg_path=reg_path,
                )
            stops.append(
                _stop_services(selected=outside, **{**restart_stop_kw, **now_kw})
            )
        with worktree_lock:
            blocked, fresh = facts_under_lock()
            if blocked is None:
                blocked = _eventbus_intent_blocked_result(
                    op, selected=selected, **{**start_kw, **fresh}
                )
            if blocked is None:
                stops.append(
                    _stop_services(selected=inside, **{**restart_stop_kw, **fresh})
                )
                stop_res = _merge_parts(stops, selected)
                if stop_res.status == "FAIL" and not dry_run:
                    stop_res.operation = "restart"
                    return stop_res
                now_kw, unread = docker_now(inside, "started")
                if unread is not None:
                    starts = [unread]
                else:
                    starts = [
                        _start_services(
                            selected=inside,
                            prebuilt=prebuilt,
                            **{**start_kw, **fresh, **now_kw},
                        )
                    ]
        if blocked is not None:
            # Only a re-check under the lock can block here, after the orchestrator
            # half (outside the lock) was stopped. One call would have blocked before
            # stopping anything, so an orchestrator this run stopped is started again
            # (outside launch.lock) and the worktree part is reported blocked.
            # A failed orchestrator stop starts nothing, as a failed stop never does;
            # whenever a stop actually ran, its entries are reported with the
            # blocked worktree part (final review, C2).
            if not any(
                entry.get("action") in {"stopped", "failed"}
                for part in stops
                for entry in part.services
            ):
                return blocked
            blocked.services = [
                e for e in blocked.services if e.get("service") in inside
            ]
            if not any(
                part.status != "FAIL"
                and any(entry.get("action") == "stopped" for entry in part.services)
                for part in stops
            ):
                return _merge_parts([blocked, *stops], selected)
            now_kw, unread = docker_now(outside, "started")
            restored = (
                unread
                if unread is not None
                else _start_services(
                    selected=outside, write_artifacts=False, **{**start_kw, **now_kw}
                )
            )
            return _merge_parts([blocked, restored], selected)
        if outside:
            now_kw, unread = docker_now(outside, "started")
            starts.append(
                unread
                if unread is not None
                else _start_services(
                    selected=outside, write_artifacts=False, **{**start_kw, **now_kw}
                )
            )
        start_res = _merge_parts(starts, selected)
        start_res.operation = "restart"
        if dry_run and stop_res is not None:
            start_res.services = [
                {
                    **s,
                    "restart_plan": {
                        "stop": next(
                            (x for x in stop_res.services if x.get("service") == s.get("service")),
                            {},
                        ),
                        "start": s,
                    },
                }
                for s in start_res.services
            ]
        return start_res

    # start
    with worktree_lock:
        blocked, fresh = facts_under_lock()
        if blocked is not None:
            return blocked
        starts = [
            _start_services(selected=inside, prebuilt=prebuilt, **{**start_kw, **fresh})
        ]
    if outside:
        starts.append(
            _start_services(selected=outside, write_artifacts=False, **start_kw)
        )
    return _merge_parts(starts, selected)


def _merge_parts(
    parts: Sequence[LifecycleResult], selected: Sequence[str]
) -> LifecycleResult:
    """What one ``_start_services``/``_stop_services`` call over ``selected`` returns (B2).

    One part is returned as is. Several parts (the worktree-scoped services under the
    instance lock, the task-orchestrator outside it) merge: service entries in
    ``selected`` order (stable, so each service keeps its own entry order), FAIL over
    PASS_WITH_WARNINGS over PASS (PLANNED for a dry run), the highest exit code.
    """
    if len(parts) == 1:
        return parts[0]
    first = parts[0]
    order: Dict[str, int] = {}
    for index, svc in enumerate(selected):
        order.setdefault(svc, index)
    services = sorted(
        (entry for part in parts for entry in part.services),
        key=lambda entry: order.get(str(entry.get("service")), len(selected)),
    )
    statuses = {part.status for part in parts}
    if first.dry_run:
        status = "PLANNED"
    elif "FAIL" in statuses:
        status = "FAIL"
    elif "PASS_WITH_WARNINGS" in statuses:
        status = "PASS_WITH_WARNINGS"
    else:
        status = "PASS"
    return LifecycleResult(
        schema_version=first.schema_version,
        operation=first.operation,
        dry_run=first.dry_run,
        status=status,
        project_identity=first.project_identity,
        services=services,
        blocking_findings=[f for part in parts for f in part.blocking_findings],
        warnings=[w for part in parts for w in part.warnings],
        registry_path=first.registry_path,
        runtime_artifacts=list(
            dict.fromkeys(a for part in parts for a in part.runtime_artifacts)
        ),
        recommended_next_actions=list(first.recommended_next_actions),
        exit_code=max(part.exit_code for part in parts),
    )


def _ports_for_service(service: str, ports: Mapping[str, int], catalog: Mapping[str, Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    spec = (catalog.get("servers") or {}).get(service) or {}
    if not isinstance(spec, dict):
        return out
    if spec.get("port_var") and spec["port_var"] in ports:
        out[str(spec["port_var"])] = ports[str(spec["port_var"])]
    for extra in spec.get("extra_port_vars") or []:
        if isinstance(extra, dict) and extra.get("var") in ports:
            out[str(extra["var"])] = ports[str(extra["var"])]
    # Friendly aliases for registry
    if service == "conport":
        if "CONPORT_HTTP_PORT" in ports:
            out["http"] = ports["CONPORT_HTTP_PORT"]
        if "CONPORT_MCP_PORT" in ports:
            out["sse"] = ports["CONPORT_MCP_PORT"]
        if "CONPORT_INFO_PORT" in ports:
            out["info"] = ports["CONPORT_INFO_PORT"]
    if service == "dope-memory" and "DOPE_MEMORY_PORT" in ports:
        out["http"] = ports["DOPE_MEMORY_PORT"]
    if service == "task-orchestrator" and "TASK_ORCHESTRATOR_HTTP_PORT" in ports:
        out["http"] = ports["TASK_ORCHESTRATOR_HTTP_PORT"]
    return out


def _urls_for_service(service: str, ports: Mapping[str, int]) -> Dict[str, str]:
    urls: Dict[str, str] = {}
    if service == "conport":
        if "CONPORT_HTTP_PORT" in ports:
            urls["http"] = f"http://localhost:{ports['CONPORT_HTTP_PORT']}"
        if "CONPORT_MCP_PORT" in ports:
            urls["sse"] = f"http://localhost:{ports['CONPORT_MCP_PORT']}/sse"
    if service == "dope-memory" and "DOPE_MEMORY_PORT" in ports:
        urls["http"] = f"http://localhost:{ports['DOPE_MEMORY_PORT']}/mcp"
        urls["health"] = f"http://localhost:{ports['DOPE_MEMORY_PORT']}/health"
    if service == "task-orchestrator" and "TASK_ORCHESTRATOR_HTTP_PORT" in ports:
        p = ports["TASK_ORCHESTRATOR_HTTP_PORT"]
        urls["http"] = f"http://127.0.0.1:{p}/mcp"
        urls["health"] = f"http://127.0.0.1:{p}/health"
    return urls


def _already_running_managed(
    docker: di.DockerInspectResult,
    cname: str,
    project_id: str,
    service: str,
) -> Optional[di.DockerContainerInfo]:
    if not docker.available:
        return None
    for c in docker.containers:
        if c.name != cname and not c.name.endswith(cname):
            continue
        labels = c.labels or {}
        if labels.get(dr.LABEL_MANAGED) != "true":
            return None
        if labels.get("dopemux.project_id") == project_id and labels.get("dopemux.service") == service:
            return c
        # name match but wrong labels handled by collision
        return None
    return None


def _resolve_conport_tenant(
    identity: ProjectIdentityView,
    envrc_values: Mapping[str, str],
    cmd_runner: Optional[Callable[..., Any]],
    *,
    existing_only: Optional[bool] = None,
) -> Tuple[Optional[ct.TenantCredentials], List[Dict[str, Any]]]:
    """D5 database phase for this start; ``(None, [FAIL])`` when conport must not start."""
    try:
        creds = ct.resolve_tenant(
            identity,
            envrc_values=envrc_values,
            psql=ct.default_psql_runner(runner=cmd_runner),
            existing_only=existing_only,
        )
    except ct.TenantError as exc:
        return None, [
            {"code": exc.code, "severity": "FAIL", "message": exc.detail or exc.code}
        ]
    except (OSError, ValueError) as exc:
        return None, [
            {
                "code": "CONPORT_TENANT_PROVISION_FAILED",
                "severity": "FAIL",
                "message": f"tenant resolution failed ({ct.os_error_detail(exc)})",
            }
        ]
    if creds is None:  # only with provision=False, which a start never passes
        return None, []
    if creds.source == "legacy_shared":
        finding = {
            "code": "CONPORT_LEGACY_SHARED_STORE",
            "severity": "WARN",
            "message": (
                f"conport uses the shared {ct.SHARED_DB} store ({creds.evidence}); "
                "migration to a project tenant is M2"
            ),
        }
    else:
        finding = {
            "code": "CONPORT_TENANT_SOURCE",
            "severity": "INFO",
            "message": f"conport tenant source: {creds.source}",
        }
    return creds, [finding]


def _run_tenant_gate(
    identity: ProjectIdentityView,
    container_name: str,
    cmd_runner: Optional[Callable[..., Any]],
    *,
    expected: bool,
    existing_only: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """D5 gate phase in this instance's conport container, under ``provision_lock``.

    The owed gate is re-read under the lock, so two starts never adopt at
    once and a start whose gate another start finished skips it. FAIL keeps
    the gate owed for the next start (never re-provisions). ``expected`` is
    False for the already-running retry, which stays silent when nothing is
    owed. Lock order: instance/reserved locks outside, ``provision_lock``
    inside; no registry lock is taken while it is held.
    """
    project_id = str(identity.project_id or "")
    if not project_id:
        return []
    try:
        path = ct.secrets_path(project_id)
    except ValueError:
        return []
    failed = False  # explicit: an empty detail must never read as success
    detail = ""
    try:
        strict = ct.existing_tenant_only_mode() if existing_only is None else existing_only
        if strict:
            with provision_lock(project_id):
                ct.qualify_existing_tenant(identity)
            return [
                {
                    "code": "CONPORT_TENANT_EXISTING_ONLY",
                    "severity": "INFO",
                    "message": "Existing tenant state qualified; automatic gate adoption disabled",
                }
            ]
        if not expected and ct.pending_gate_credentials(project_id) is None:
            return []
        with provision_lock(project_id):
            pending = ct.pending_gate_credentials(project_id)
            if pending is None:
                return [
                    {
                        "code": "CONPORT_TENANT_GATE_ADOPTED",
                        "severity": "INFO",
                        "message": "migration gate already completed by another start",
                    }
                ]
            ct.adopt_with_gate(container_name, pending, runner=cmd_runner)
            ct.mark_gate_done(project_id)
    except ct.TenantError as exc:
        if exc.code != "CONPORT_TENANT_GATE_FAILED":
            return [{"code": exc.code, "severity": "FAIL", "message": exc.detail or exc.code}]
        failed = True
        detail = exc.detail or "migration gate failed"
    except (OSError, ValueError) as exc:
        failed = True
        detail = f"migration gate could not run ({ct.os_error_detail(exc)})"
    if failed:
        return [
            {
                "code": "CONPORT_TENANT_GATE_FAILED",
                "severity": "FAIL",
                "message": (
                    f"{detail}; the tenant database stays and the next start retries "
                    f"the gate (never re-provisions); secrets file {path}"
                ),
            }
        ]
    return [
        {
            "code": "CONPORT_TENANT_GATE_ADOPTED",
            "severity": "INFO",
            "message": f"migration gate adopted and verified the tenant schema in {container_name}",
        }
    ]


@dataclass
class _ImageStep:
    """A sidecar image probe, and its build once that ran (D4)."""

    image: str
    findings: List[Dict[str, Any]]
    build_command: Optional[List[str]] = None  # set when the image is missing
    build_result: Optional[dr.RuntimeCommandResult] = None  # set once it was built


def _plan_image(
    svc: str,
    *,
    product: Path,
    cmd_runner: Optional[Callable[..., Any]],
    env: Mapping[str, str],
    build_command: Callable[[], List[str]],
    image: Optional[str] = None,
) -> _ImageStep:
    """Probe the shared image of ``svc`` (read-only); name the build when it is missing."""
    image_name = image or dr.compose_image_name(svc, product=product)
    present = dr.docker_image_exists(image_name, runner=cmd_runner, env=env)
    step = _ImageStep(image=image_name, findings=[])
    if present is False:
        step.build_command = build_command()
        step.findings.append(
            {
                "code": "IMAGE_MISSING_WILL_BUILD",
                "severity": "INFO",
                "message": (
                    f"image {image_name} not found; `compose build {svc}` "
                    f"will run first with a {dr.build_timeout_secs():.0f}s "
                    f"budget ({dr.BUILD_TIMEOUT_ENV})"
                ),
            }
        )
    elif present is None:
        step.findings.append(
            {
                "code": "IMAGE_PRESENCE_UNKNOWN",
                "severity": "WARN",
                "message": (
                    f"could not determine whether image {image_name} exists "
                    "(docker image inspect was inconclusive); running `up` "
                    "without a pre-build"
                ),
            }
        )
    return step


def _prebuild_images(
    services: Sequence[str],
    *,
    docker: di.DockerInspectResult,
    container_names: Mapping[str, str],
    project_id: str,
    product: Path,
    runtime_dir: Path,
    compose_proj: str,
    cmd_runner: Optional[Callable[..., Any]],
    include_running: bool = False,
) -> Dict[str, _ImageStep]:
    """Probe, and build when missing, the images of ``services`` before launch.lock (B2).

    A build can take ``build_timeout_secs()``; under the instance lock it would stall
    every launcher of the worktree (attach and ``ensure_backend`` wait for that lock
    without a bound). A start skips sidecars the preflight saw running, as
    ``_start_services`` skips their image step; a restart (``include_running``) does
    not, since it starts them again (building beside the old container only retags
    the shared image). The build uses the build-only inputs (``compose_build_inputs``)
    that the launcher and ``mcp init`` use; when they cannot be written, the step is
    a failed build (``IMAGE_BUILD_FAILED`` for that service), never an exception.
    """
    steps: Dict[str, _ImageStep] = {}
    for svc in services:
        if svc not in {"conport", "dope-memory"} or svc in steps:
            continue
        if not include_running and _already_running_managed(
            docker, container_names[svc], project_id, svc
        ):
            continue
        env = dr.env_with_compose_interpolation(product=product, scrub_ambient=True)
        image = dr.compose_image_name(svc, product=product)
        # The paths `compose_build_inputs` writes; naming them writes nothing.
        planned = dr.compose_build_command(
            product=product,
            override_path=runtime_dir / dr.BUILD_OVERRIDE_FILENAME,
            env_file=runtime_dir / "mcp.env",
            project_name=compose_proj,
            services=[svc],
        )
        step = _plan_image(
            svc,
            image=image,
            product=product,
            cmd_runner=cmd_runner,
            env=env,
            build_command=lambda: list(planned),
        )
        if step.build_command is None:
            steps[svc] = step
            continue
        try:
            dr.compose_build_inputs(runtime_dir, product=product)
        except OSError as exc:  # fail closed: a failed build of this service, no crash
            step.build_result = dr.RuntimeCommandResult(
                command=list(step.build_command),
                exit_code=1,
                stderr=f"build inputs in {runtime_dir} could not be written: {exc}",
            )
        else:
            step.build_result = dr.run_cmd(
                step.build_command,
                runner=cmd_runner,
                cwd=product,
                env=env,
                dry_run=False,
                timeout=dr.build_timeout_secs(),
            )
        steps[svc] = step
    return steps


def _eventbus_intent_blocked_result(
    operation: str, **kw: Any
) -> Optional[LifecycleResult]:
    """Reject stale target ingestion intent at a caller-held execution boundary.

    Restart calls this before stopping services, then start checks again before
    applying the plan. No lock is acquired here: the caller owns launch.lock when
    required, and task-orchestrator's reserved lock must remain outside it.
    """
    if "dope-memory" not in kw["selected"]:
        return None
    try:
        changed = (
            dr.read_dope_memory_eventbus_mode(kw["target"] / ENVRC_FILENAME)
            is not kw.get("dope_memory_eventbus_enabled")
        )
    except (OSError, UnicodeError, ValueError):
        changed = True
    if not changed:
        return None
    return _blocked_result(
        operation,
        dry_run=kw["dry_run"],
        selected=kw["selected"],
        blocking=[
            {
                "code": "DOPE_MEMORY_EVENTBUS_CHANGED",
                "severity": "FAIL",
                "service": "dope-memory",
                "message": (
                    "Target dope-memory ingestion setting changed or became unreadable "
                    "after preflight; no start applied. Review target envrc and rerun explicitly."
                ),
            }
        ],
        warnings=[],
        container_names=kw["container_names"],
        labels_by_service=kw["labels_by_service"],
        ports=kw["ports"],
        catalog=kw["catalog"],
        identity_dict=kw["identity_dict"],
        reg_path=kw["reg_path"],
    )


def _start_services(**kw: Any) -> LifecycleResult:
    selected: List[str] = kw["selected"]
    identity = kw["identity"]
    identity_dict = kw["identity_dict"]
    project_id = kw["project_id"]
    project_root = kw["project_root"]
    worktree_root = kw["worktree_root"]
    project_hash = kw["project_hash"]
    worktree_hash = kw["worktree_hash"]
    slug = kw["slug"]
    compose_proj = kw["compose_proj"]
    container_names = kw["container_names"]
    labels_by_service = kw["labels_by_service"]
    ports: Dict[str, int] = kw["ports"]
    doctor_env = kw["doctor_env"]
    registry: RuntimeRegistry = kw["registry"]
    docker: di.DockerInspectResult = kw["docker"]
    dry_run: bool = kw["dry_run"]
    reg_path: Path = kw["reg_path"]
    product: Path = kw["product"]
    catalog = kw["catalog"]
    cmd_runner = kw["cmd_runner"]
    is_free = kw["is_free"]
    target: Path = kw["target"]
    docker_runner = kw.get("docker_runner")
    envrc_values: Mapping[str, str] = kw.get("envrc_values") or {}
    prebuilt: Mapping[str, _ImageStep] = kw.get("prebuilt") or {}
    eventbus_mode: Optional[bool] = kw.get("dope_memory_eventbus_enabled")

    blocked = _eventbus_intent_blocked_result("start", **kw)
    if blocked is not None:
        return blocked

    if (
        "dope-memory" in selected
        and eventbus_mode is not None
        and not (dry_run and kw.get("eventbus_reconfigure"))
    ):
        existing = _already_running_managed(
            docker, container_names["dope-memory"], project_id, "dope-memory"
        )
        if (
            existing
            and dr.inspect_dope_memory_eventbus_mode(existing.id, runner=cmd_runner)
            is not eventbus_mode
        ):
            return _blocked_result(
                "start",
                dry_run=dry_run,
                selected=selected,
                blocking=[
                    {
                        "code": "DOPE_MEMORY_EVENTBUS_RESTART_REQUIRED",
                        "severity": "FAIL",
                        "service": "dope-memory",
                        "message": (
                            "Running dope-memory ingestion mode does not match or cannot be proven; "
                            f"run `dopemux mcp restart --repo {shlex.quote(str(target))} --services dope-memory`."
                        ),
                    }
                ],
                warnings=[],
                container_names=container_names,
                labels_by_service=labels_by_service,
                ports=ports,
                catalog=catalog,
                identity_dict=identity_dict,
                reg_path=reg_path,
            )

    compose_services = [s for s in selected if s in {"conport", "dope-memory"}]
    to_selected = "task-orchestrator" in selected

    runtime_base = runtime_dir_for(identity, registry_path=reg_path)
    memory_data = Path(worktree_root) / ".dopemux"
    # Project identity used for TO container naming (must match wrapper).
    to_state_id = ""
    if "task-orchestrator" in selected:
        to_cname = container_names.get("task-orchestrator") or ""
        if to_cname.startswith("task-orchestrator-"):
            to_state_id = to_cname[len("task-orchestrator-") :]
        else:
            to_state_id = identity.project_id or project_id or ""

    identity_env = {
        "DOPEMUX_INSTANCE_ID": identity.instance_id or worktree_hash,
        "DOPEMUX_PROJECT_ID": identity.project_id or project_id,
        "DOPEMUX_WORKSPACE_ID": identity.workspace_id or worktree_root,
        "DOPEMUX_PROJECT_ROOT": project_root,
        "DOPEMUX_WORKTREE_ROOT": worktree_root,
        "DOPEMUX_WORKSPACE_ROOT": worktree_root,
        "DOPE_MEMORY_WORKSPACE_ID": Path(worktree_root).name,
        "DOPE_MEMORY_INSTANCE_ID": identity.instance_id or worktree_hash,
        "TASK_ORCHESTRATOR_PROJECT_ROOT": project_root,
        "CONPORT_CONTAINER_NAME": container_names.get("conport", ""),
        **{k: str(v) for k, v in ports.items()},
    }
    if to_state_id:
        # Prefer project identity for TO naming; do not leak worktree instance id.
        identity_env["DOPEMUX_PROJECT_ID"] = to_state_id


    override_text = ""
    env_text = dr.generate_mcp_env(identity_env)
    if compose_services:
        override_text = dr.generate_compose_override(
            services=compose_services,
            identity=identity_env,
            ports=ports,
            container_names=container_names,
            labels_by_service=labels_by_service,
            memory_data_path=memory_data,
            images={svc: dr.compose_image_name(svc, product=product) for svc in compose_services},
            dope_memory_eventbus_enabled=eventbus_mode,
        )

    plan_doc = {
        "services": selected,
        "compose_project": compose_proj,
        "container_names": container_names,
        "ports": ports,
        "strategy": "compose_override+no_deps" if compose_services else "none",
        "task_orchestrator_strategy": "wrapper_singleton" if to_selected else None,
        "product_root": str(product),
        "memory_data_path": str(memory_data),
        "dope_memory_eventbus_enabled": eventbus_mode,
    }

    # The runtime dir's mcp.env, compose override and plan serve the compose
    # sidecars, whose start writes them under the instance lock. A start without a
    # compose service (the task-orchestrator alone, which runs outside that lock:
    # switch-project, ensure_orchestrator, `--services task-orchestrator`, the
    # orchestrator part of a split run) writes nothing there: it would replace a
    # sidecar start's override between its write and its `compose up` (B2 and the
    # final review, C1).
    skip_artifacts = not compose_services or not kw.get("write_artifacts", True)
    artifact_paths = dr.write_runtime_artifacts(
        runtime_base,
        env_text=env_text,
        override_text=override_text or "# no compose services\n",
        plan=plan_doc,
        dry_run=dry_run or skip_artifacts,
    )

    service_results: List[Dict[str, Any]] = []
    # Instance records this run produced; replayed onto a fresh, locked reload
    # of the registry so a concurrent start's records are not clobbered.
    pending: List[Dict[str, Any]] = []
    overall_fail = False
    overall_unknown = False

    # Plan/start compose services
    for svc in selected:
        cname = container_names[svc]
        svc_ports = _ports_for_service(svc, ports, catalog)
        labels = labels_by_service[svc]
        mode_finding = dr.dope_memory_eventbus_finding(eventbus_mode) if svc == "dope-memory" else None
        mode_findings = [mode_finding] if mode_finding else []
        existing = _already_running_managed(docker, cname, project_id, svc)
        if svc == "dope-memory" and dry_run and kw.get("eventbus_reconfigure"):
            # A restart preview plans recreation; the pre-stop snapshot cannot
            # prove that the requested override is already applied.
            existing = None
        # TO: also check wrapper name
        if svc == "task-orchestrator" and not existing:
            existing = _already_running_managed(
                docker, cname, project_id, svc
            )
            # unlabeled TO on fixed port is already blocked in collision

        if existing:
            existing_findings: List[Dict[str, Any]] = list(mode_findings)
            if svc == "conport" and not dry_run:
                existing_findings = _run_tenant_gate(
                    identity,
                    existing.name,
                    cmd_runner,
                    expected=False,
                    existing_only=kw.get("existing_tenant_only"),
                )
            gate_failed = any(f.get("severity") == "FAIL" for f in existing_findings)
            if gate_failed:
                overall_fail = True
            service_results.append(
                {
                    "service": svc,
                    "action": "already_running" if not dry_run else "already_running",
                    "reason": "managed container already running with matching labels",
                    "container_name": existing.name,
                    "container_names": [existing.name],
                    "ports": svc_ports,
                    "labels": labels,
                    "commands": [],
                    "probe_status": "UNKNOWN",
                    "registry_updated": False,
                    "findings": existing_findings,
                }
            )
            if not dry_run:
                _registry_upsert(
                    registry,
                    pending=pending,
                    svc=svc,
                    project_id=project_id,
                    identity=identity,
                    project_root=project_root,
                    worktree_root=worktree_root,
                    project_hash=project_hash,
                    worktree_hash=worktree_hash,
                    slug=slug,
                    compose_proj=compose_proj,
                    container_names=[existing.name],
                    ports=svc_ports,
                    labels=labels,
                    status="unhealthy" if gate_failed else "running",
                    last_start={"command": ["already_running"], "exit_code": 0},
                )
            continue

        commands: List[List[str]] = []
        image_name = ""
        image_findings: List[Dict[str, Any]] = list(mode_findings)
        will_build = False
        if svc in {"conport", "dope-memory"}:
            # R3: ambient identity/port/tenant exports never reach compose.
            interp_env = dr.env_with_compose_interpolation(product=product, scrub_ambient=True)
            override_file = Path(artifact_paths["compose.override.yml"])
            env_file = Path(artifact_paths["mcp.env"])
            # The override names one shared image per service and Dockerfile version
            # (D4); missing on this host, `up` would build inline and blow the up
            # budget. Probe (read-only) and build first. A step taken before the
            # instance lock (B2 fix round 1, `_prebuild_images`) is reused as is.
            step = prebuilt.get(svc) or _plan_image(
                svc,
                product=product,
                cmd_runner=cmd_runner,
                env=interp_env,
                build_command=lambda: dr.compose_build_command(
                    product=product,
                    override_path=override_file,
                    env_file=env_file,
                    project_name=compose_proj,
                    services=[svc],
                ),
            )
            image_name = step.image
            image_findings.extend(step.findings)
            will_build = step.build_command is not None and step.build_result is None
            if step.build_command is not None:
                commands.append(step.build_command)
            commands.append(
                dr.compose_up_command(
                    product=product,
                    override_path=override_file,
                    env_file=env_file,
                    project_name=compose_proj,
                    services=[svc],
                    no_deps=True,
                )
            )
        elif svc == "task-orchestrator":
            # Wrapper uses project resolution from env; set identity env
            cmd = dr.task_orchestrator_start_command(product, dry_run=False)
            commands.append(cmd)
        else:
            service_results.append(
                {
                    "service": svc,
                    "action": "blocked",
                    "reason": "service not supported by lifecycle reconciler",
                    "container_name": cname,
                    "ports": svc_ports,
                    "labels": labels,
                    "commands": [],
                    "findings": [],
                }
            )
            overall_fail = True
            continue

        if dry_run:
            service_results.append(
                {
                    "service": svc,
                    "action": "start",
                    "reason": "planned",
                    "container_name": cname,
                    "ports": svc_ports,
                    "labels": labels,
                    "runtime_files": (
                        [] if skip_artifacts else list(artifact_paths.values())
                    ),
                    "commands": [dr.redact_command(c) for c in commands],
                    "preflight_findings": list(image_findings),
                }
            )
            continue

        # Apply
        if svc in {"conport", "dope-memory"}:
            # Ensure data dir for memory
            if svc == "dope-memory":
                memory_data.mkdir(parents=True, exist_ok=True)
            build_result = step.build_result  # set when the build ran before the lock
            findings = list(image_findings)
            up_cmd = commands[-1]
            up_env = interp_env
            tenant: Optional[ct.TenantCredentials] = None
            if svc == "conport":
                # D5 database phase before the sidecar starts. The credentials
                # reach this compose `up` only, never mcp.env or the plan.
                tenant, tenant_findings = _resolve_conport_tenant(
                    identity,
                    envrc_values,
                    cmd_runner,
                    existing_only=kw.get("existing_tenant_only"),
                )
                findings.extend(tenant_findings)
                if tenant is None:
                    overall_fail = True
                    service_results.append(
                        {
                            "service": svc,
                            "action": "failed",
                            "reason": "conport tenant unresolved",
                            "container_names": [cname],
                            "ports": svc_ports,
                            "probe_status": "UNKNOWN",
                            "registry_updated": False,
                            "findings": findings,
                            "commands": [dr.redact_command(c) for c in commands],
                            "image": image_name,
                        }
                    )
                    continue
                up_env = dr.env_with_compose_interpolation(
                    product=product,
                    extra=ct.tenant_compose_env(tenant),
                    scrub_ambient=True,
                )
            if will_build:
                build_result = dr.run_cmd(
                    commands[0],
                    runner=cmd_runner,
                    cwd=product,
                    env=interp_env,
                    dry_run=False,
                    timeout=dr.build_timeout_secs(),
                )
            if build_result is not None and build_result.exit_code != 0:
                overall_fail = True
                tail = (build_result.stderr or build_result.stdout or "").strip()[-300:]
                findings.append(
                    {
                        "code": "IMAGE_BUILD_FAILED",
                        "severity": "ERROR",
                        "message": (
                            f"compose build {svc} exited "
                            f"{build_result.exit_code}: {tail}"
                        ),
                    }
                )
                service_results.append(
                    {
                        "service": svc,
                        "action": "failed",
                        "container_names": [cname],
                        "ports": svc_ports,
                        "probe_status": "UNKNOWN",
                        "registry_updated": False,
                        "findings": findings,
                        "commands": [dr.redact_command(c) for c in commands],
                        "result": build_result.to_dict(),
                        "build_result": build_result.to_dict(),
                        "image": image_name,
                    }
                )
                continue
            if build_result is not None:
                findings.append(
                    {
                        "code": "IMAGE_BUILT",
                        "severity": "INFO",
                        "message": f"built image {image_name}",
                    }
                )
            result = dr.run_cmd(
                up_cmd,
                runner=cmd_runner,
                cwd=product,
                env=up_env,
                dry_run=False,
                timeout=dr.up_timeout_secs(),
            )
            action = "started" if result.exit_code == 0 else "failed"
            if result.exit_code != 0:
                overall_fail = True
            probe = _probe_service(svc, ports, is_free)
            gate_failed = False
            if tenant is not None and tenant.gate_pending and result.exit_code == 0:
                # D5 gate phase: only once this instance's container answers.
                if probe == "OK":
                    gate = _run_tenant_gate(
                        identity,
                        cname,
                        cmd_runner,
                        expected=True,
                        existing_only=kw.get("existing_tenant_only"),
                    )
                    findings.extend(gate)
                    gate_failed = any(f.get("severity") == "FAIL" for f in gate)
                else:
                    findings.append(
                        {
                            "code": "CONPORT_TENANT_GATE_PENDING",
                            "severity": "INFO",
                            "message": (
                                f"conport probe {probe}; the migration gate runs on the next start"
                            ),
                        }
                    )
            if gate_failed:
                overall_fail = True
                action = "failed"
            if not dry_run and result.exit_code == 0:
                _registry_upsert(
                    registry,
                    pending=pending,
                    svc=svc,
                    project_id=project_id,
                    identity=identity,
                    project_root=project_root,
                    worktree_root=worktree_root,
                    project_hash=project_hash,
                    worktree_hash=worktree_hash,
                    slug=slug,
                    compose_proj=compose_proj,
                    container_names=[cname],
                    ports=svc_ports,
                    labels=labels,
                    status="running" if probe != "FAIL" and not gate_failed else "unhealthy",
                    last_start={
                        "command": [dr.redact_command(up_cmd)],
                        "exit_code": result.exit_code,
                    },
                    last_probe={"status": probe},
                )
            service_results.append(
                {
                    "service": svc,
                    "action": action,
                    "container_names": [cname],
                    "ports": svc_ports,
                    "probe_status": probe,
                    "registry_updated": result.exit_code == 0,
                    "findings": findings,
                    "commands": [dr.redact_command(c) for c in commands],
                    "result": result.to_dict(),
                    "build_result": build_result.to_dict() if build_result else None,
                    "image": image_name,
                }
            )
        elif svc == "task-orchestrator":
            # Run wrapper with project identity env so container name matches registry.
            env = dict(os_environ_safe(doctor_env))
            env["TASK_ORCHESTRATOR_PROJECT_ROOT"] = project_root
            env["DOPEMUX_PROJECT_ROOT"] = project_root
            env["DOPEMUX_WORKTREE_ROOT"] = worktree_root
            env["DOPEMUX_WORKSPACE_ROOT"] = worktree_root
            # Use lifecycle project identity (slug-hash), not envrc worktree instance id.
            to_id = project_id
            cname_expected = container_names.get("task-orchestrator") or ""
            if cname_expected.startswith("task-orchestrator-"):
                to_id = cname_expected[len("task-orchestrator-") :]
            env["DOPEMUX_PROJECT_ID"] = to_id
            # Wrapper prefers DOPEMUX_PROJECT_ID for naming; clear stale instance id override path
            env["DOPEMUX_INSTANCE_ID"] = to_id
            env["TASK_ORCHESTRATOR_HTTP_PORT"] = str(
                ports.get("TASK_ORCHESTRATOR_HTTP_PORT", 7890)
            )
            # D7: the gate ran on an earlier docker snapshot and released the
            # lock. Re-inspect and re-check under the lock, and keep holding it
            # through the start, so no other launcher, switch-project or start
            # takes :7890 in between. (The wrapper is idempotent when this
            # project's TO already serves the port.)
            with reserved_port_lock(7890):
                fresh = di.inspect_running_containers(runner=docker_runner)
                recheck, _ = _to_start_gate(
                    identity, fresh, catalog=catalog, ports=ports, is_free=is_free
                )
                if recheck:
                    overall_fail = True
                    service_results.append(
                        {
                            "service": svc,
                            "action": "blocked",
                            "reason": ":7890 owner re-checked under the reserved lock",
                            "container_names": [cname],
                            "ports": svc_ports,
                            "probe_status": "UNKNOWN",
                            "registry_updated": False,
                            "findings": recheck,
                            "commands": [],
                        }
                    )
                    continue
                result = dr.run_cmd(
                    commands[0],
                    runner=cmd_runner,
                    env=env,
                    cwd=Path(worktree_root),
                    dry_run=False,
                )
            action = "started" if result.exit_code == 0 else "failed"
            if result.exit_code != 0:
                overall_fail = True
            probe = _probe_service(svc, ports, is_free)
            # Identity may be unproven for TO wrapper (labels not applied by wrapper)
            if result.exit_code == 0 and probe != "FAIL":
                overall_unknown = True  # labels not guaranteed
            actual_name = cname
            if result.exit_code == 0:
                _registry_upsert(
                    registry,
                    pending=pending,
                    svc=svc,
                    project_id=project_id,
                    identity=identity,
                    project_root=project_root,
                    worktree_root=worktree_root,
                    project_hash=project_hash,
                    worktree_hash=worktree_hash,
                    slug=slug,
                    compose_proj=compose_proj,
                    container_names=[actual_name],
                    ports=svc_ports,
                    labels=labels,
                    status="running",
                    last_start={
                        "command": [dr.redact_command(commands[0])],
                        "exit_code": result.exit_code,
                        "note": dr.apply_labels_via_docker_run_note(),
                    },
                    last_probe={"status": probe},
                )
            service_results.append(
                {
                    "service": svc,
                    "action": action,
                    "container_names": [actual_name],
                    "ports": svc_ports,
                    "probe_status": "UNKNOWN" if result.exit_code == 0 else "FAIL",
                    "registry_updated": result.exit_code == 0,
                    "findings": [
                        {
                            "code": "TASK_ORCHESTRATOR_PROJECT_IDENTITY_UNKNOWN",
                            "severity": "UNKNOWN",
                            "message": (
                                "Wrapper-singleton start does not apply dopemux labels; "
                                "ownership proof is limited"
                            ),
                        }
                    ]
                    if result.exit_code == 0
                    else [],
                    "commands": [dr.redact_command(commands[0])],
                    "result": result.to_dict(),
                }
            )

    if not dry_run and registry.parse_status != "ERROR":
        # Final write of the start path: reload under the registry lock, apply
        # only this run's records, save. No docker call happens under the lock.
        def _apply_pending(fresh: RuntimeRegistry) -> None:
            for rec in pending:
                fresh.upsert_instance(rec)

        try:
            locked_reload_and_save(RuntimeRegistry, reg_path, _apply_pending)
        except (RegistryError, OSError):
            overall_fail = True

    if dry_run:
        status = "PLANNED"
        exit_code = 0
    elif overall_fail:
        status = "FAIL"
        exit_code = 1
    elif overall_unknown:
        status = "PASS_WITH_WARNINGS"
        exit_code = 0
    else:
        status = "PASS"
        exit_code = 0

    return LifecycleResult(
        schema_version=SCHEMA_VERSION,
        operation="start",
        dry_run=dry_run,
        status=status,
        project_identity=identity_dict,
        services=service_results,
        blocking_findings=[],
        warnings=[],
        registry_path=str(reg_path),
        runtime_artifacts=[] if skip_artifacts else list(artifact_paths.values()),
        exit_code=exit_code,
        recommended_next_actions=[
            "claude  # open a session here, or /mcp reconnect all in a running one",
            "dopemux mcp doctor --repo " + str(target),
        ],
    )


def os_environ_safe(base: Mapping[str, str]) -> Dict[str, str]:
    import os

    env = dict(os.environ)
    env.update({k: str(v) for k, v in base.items()})
    return env


def _registry_upsert(registry: RuntimeRegistry, **kw: Any) -> None:
    svc = kw["svc"]
    slug = kw["slug"]
    worktree_hash = kw["worktree_hash"]
    iid = _service_instance_id(slug, worktree_hash, svc)
    identity = kw["identity"]
    ports = kw["ports"]
    # Prefer friendly port map
    port_map = {k: v for k, v in ports.items() if not str(k).isupper() or True}
    urls = _urls_for_service(
        svc,
        {
            **(
                {
                    "CONPORT_HTTP_PORT": ports.get("http") or ports.get("CONPORT_HTTP_PORT"),
                    "CONPORT_MCP_PORT": ports.get("sse") or ports.get("CONPORT_MCP_PORT"),
                    "CONPORT_INFO_PORT": ports.get("info") or ports.get("CONPORT_INFO_PORT"),
                    "DOPE_MEMORY_PORT": ports.get("http") or ports.get("DOPE_MEMORY_PORT"),
                    "TASK_ORCHESTRATOR_HTTP_PORT": ports.get("http")
                    or ports.get("TASK_ORCHESTRATOR_HTTP_PORT"),
                }
            ),
            **{k: v for k, v in ports.items() if isinstance(v, int)},
        },
    )
    # Clean None from port helper
    clean_ports = {
        k: int(v)
        for k, v in ports.items()
        if v is not None and (isinstance(v, int) or str(v).isdigit())
    }
    rec = build_instance_record(
        instance_id=iid,
        project_id=kw["project_id"],
        workspace_id=identity.workspace_id or kw["worktree_root"],
        project_root=kw["project_root"],
        worktree_root=kw["worktree_root"],
        worktree_hash=worktree_hash,
        project_hash=kw["project_hash"],
        service=svc,
        scope=kw["labels"].get("dopemux.scope", "worktree"),
        status=kw["status"],
        ports=clean_ports,
        urls=urls,
        container_names=kw["container_names"],
        compose_project_name=kw["compose_proj"],
        labels=kw["labels"],
        last_start=kw.get("last_start"),
        last_probe=kw.get("last_probe"),
    )
    if registry.parse_status == "MISSING":
        from .runtime_registry import empty_registry

        registry.data = empty_registry()
        registry.parse_status = "OK"
    registry.upsert_instance(rec)
    sink = kw.get("pending")
    if sink is not None:
        sink.append(rec)


def _probe_service(service: str, ports: Mapping[str, int], is_free: Callable[[int], bool]) -> str:
    try:
        if service == "conport":
            p = ports.get("CONPORT_HTTP_PORT") or ports.get("http")
            if p is None:
                return "UNKNOWN"
            return "OK" if not is_free(int(p)) else "FAIL"
        if service == "dope-memory":
            p = ports.get("DOPE_MEMORY_PORT") or ports.get("http")
            if p is None:
                return "UNKNOWN"
            return "OK" if not is_free(int(p)) else "FAIL"
        if service == "task-orchestrator":
            p = ports.get("TASK_ORCHESTRATOR_HTTP_PORT") or ports.get("http")
            if p is None:
                return "UNKNOWN"
            return "OK" if not is_free(int(p)) else "FAIL"
    except Exception:  # noqa: BLE001
        return "UNKNOWN"
    return "UNKNOWN"


def _stop_services(**kw: Any) -> LifecycleResult:
    selected = kw["selected"]
    identity_dict = kw["identity_dict"]
    project_id = kw["project_id"]
    worktree_root = kw["worktree_root"]
    container_names = kw["container_names"]
    registry: RuntimeRegistry = kw["registry"]
    docker: di.DockerInspectResult = kw["docker"]
    dry_run = kw["dry_run"]
    reg_path = kw["reg_path"]
    cmd_runner = kw["cmd_runner"]
    catalog = kw["catalog"]
    ports = kw["ports"]

    results = []
    fail = False
    stopped: List[str] = []  # services this run stopped; replayed on a locked reload

    for svc in selected:
        cname = container_names[svc]
        # Prefer registry names
        reg_hits = registry.find(
            project_id=project_id, worktree_root=worktree_root, service=svc
        )
        names = []
        for hit in reg_hits:
            names.extend(hit.get("container_names") or [])
        if cname not in names:
            names.append(cname)

        targets_to_stop = []
        for name in names:
            match = None
            for c in docker.containers if docker.available else []:
                if c.name == name:
                    match = c
                    break
            if not match:
                results.append(
                    {
                        "service": svc,
                        "action": "skip" if dry_run else "already_stopped",
                        "reason": f"container {name} not running",
                        "container_name": name,
                        "commands": [],
                    }
                )
                continue
            labels = match.labels or {}
            if labels.get(dr.LABEL_MANAGED) != "true":
                # TO wrapper containers lack labels — allow stop only if registry knows them
                if svc == "task-orchestrator" and reg_hits:
                    targets_to_stop.append(match)
                    continue
                results.append(
                    {
                        "service": svc,
                        "action": "blocked",
                        "reason": f"refusing to stop unlabeled container {match.name}",
                        "container_name": match.name,
                        "commands": [],
                    }
                )
                fail = True
                continue
            if labels.get("dopemux.project_id") != project_id:
                results.append(
                    {
                        "service": svc,
                        "action": "blocked",
                        "reason": f"wrong project labels on {match.name}",
                        "container_name": match.name,
                        "commands": [],
                    }
                )
                fail = True
                continue
            targets_to_stop.append(match)

        for match in targets_to_stop:
            cmd = dr.docker_stop_command(match.name)
            if dry_run:
                results.append(
                    {
                        "service": svc,
                        "action": "stop",
                        "reason": "planned",
                        "container_name": match.name,
                        "commands": [dr.redact_command(cmd)],
                    }
                )
            else:
                res = dr.run_cmd(cmd, runner=cmd_runner)
                if res.exit_code != 0:
                    fail = True
                results.append(
                    {
                        "service": svc,
                        "action": "stopped" if res.exit_code == 0 else "failed",
                        "container_name": match.name,
                        "commands": [dr.redact_command(cmd)],
                        "result": res.to_dict(),
                    }
                )
                if res.exit_code == 0 and svc not in stopped:
                    stopped.append(svc)

    if not dry_run and registry.parse_status == "OK" and stopped:
        # Reload under the registry lock and apply only this run's changes, so a
        # record another start saved meanwhile survives (never save the pre-lock read).
        def _mark_stopped(fresh: RuntimeRegistry) -> None:
            for svc in stopped:
                fresh.mark_stopped(project_id=project_id, service=svc, worktree_root=worktree_root)

        if save_state_locked(RuntimeRegistry, reg_path, _mark_stopped):
            fail = True

    warnings: List[Dict[str, Any]] = []
    if not dry_run and not fail and kw.get("release_state", False):
        warnings = _release_stopped_state(
            selected=selected,
            worktree_root=worktree_root,
            full_stop=bool(kw.get("full_stop")),
            runtime_dir=Path(kw["runtime_dir"]),
        )

    return LifecycleResult(
        schema_version=SCHEMA_VERSION,
        operation="stop",
        dry_run=dry_run,
        status="PLANNED" if dry_run else ("FAIL" if fail else "PASS"),
        project_identity=identity_dict,
        services=results,
        warnings=warnings,
        registry_path=str(reg_path),
        exit_code=1 if fail and not dry_run else 0,
    )


def _release_stopped_state(
    *,
    selected: Sequence[str],
    worktree_root: str,
    full_stop: bool,
    runtime_dir: Path,
) -> List[Dict[str, Any]]:
    """After a successful ``stop`` (called under the instance lock): release leases.

    A full stop (no ``--services``) also removes the worktree's runtime dir unless
    launchers are still attached to it; a partial one keeps it. Problems become
    warnings: the containers are already stopped, so this bookkeeping never fails
    the stop.
    """
    from .reap import live_attachments  # reap imports this module

    warnings: List[Dict[str, Any]] = []

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "severity": "WARN", "message": message, "service": None})

    def release(leases: PortLeaseRegistry) -> None:
        for svc in selected:
            leases.mark_released(service=svc, worktree_root=worktree_root)

    error = save_state_locked(PortLeaseRegistry, default_lease_registry_path(), release)
    if error:
        warn("STOP_STATE_RELEASE_INCOMPLETE", f"port leases not released: {error}")
    if full_stop:
        live = live_attachments(runtime_dir)
        if live > 0:
            warn(
                "RUNTIME_DIR_KEPT_LIVE_LAUNCHERS",
                f"{live} launcher(s) still attached; kept runtime dir {runtime_dir}",
            )
            return warnings
        try:
            shutil.rmtree(runtime_dir)
        except FileNotFoundError:
            pass
        except OSError as exc:
            warn(
                "STOP_STATE_RELEASE_INCOMPLETE",
                f"runtime dir {runtime_dir} not removed: {exc}",
            )
    return warnings


def _status_result(**kw: Any) -> LifecycleResult:
    selected = kw["selected"]
    identity_dict = kw["identity_dict"]
    registry: RuntimeRegistry = kw["registry"]
    docker: di.DockerInspectResult = kw["docker"]
    doctor = kw["doctor"]
    container_names = kw["container_names"]
    ports = kw["ports"]
    project_id = kw["project_id"]
    worktree_root = kw["worktree_root"]
    catalog = kw["catalog"]
    is_free = kw["is_free"]
    reg_path = kw["reg_path"]
    warnings = kw["warnings"]

    services_out = []
    overall = "PASS"
    for svc in selected:
        reg_hits = registry.find(
            project_id=project_id, worktree_root=worktree_root, service=svc
        )
        reg_state = "missing"
        if reg_hits:
            statuses = {h.get("status") for h in reg_hits}
            if "running" in statuses:
                reg_state = "running"
            elif "stopped" in statuses:
                reg_state = "stopped"
            else:
                reg_state = str(next(iter(statuses)) or "unknown")

        cname = container_names.get(svc)
        docker_state = "missing"
        findings = []
        if docker.available and cname:
            for c in docker.containers:
                if c.name == cname or cname in c.name:
                    labels = c.labels or {}
                    if labels.get(dr.LABEL_MANAGED) != "true":
                        docker_state = "unlabeled_unknown"
                        findings.append(
                            {
                                "code": "DOCKER_CONTAINER_UNLABELED_UNKNOWN",
                                "severity": "UNKNOWN",
                                "message": f"{c.name} unlabeled",
                            }
                        )
                    elif labels.get("dopemux.project_id") != project_id:
                        docker_state = "wrong_project"
                        findings.append(
                            {
                                "code": "DOCKER_CONTAINER_WRONG_PROJECT",
                                "severity": "FAIL",
                                "message": f"{c.name} wrong project",
                            }
                        )
                    else:
                        docker_state = "running"
                    break
        elif not docker.available:
            docker_state = "unknown"

        svc_ports = _ports_for_service(svc, ports, catalog)
        probe_state = "skipped"
        listen_port = None
        if svc == "conport":
            listen_port = ports.get("CONPORT_HTTP_PORT")
        elif svc == "dope-memory":
            listen_port = ports.get("DOPE_MEMORY_PORT")
        elif svc == "task-orchestrator":
            listen_port = ports.get("TASK_ORCHESTRATOR_HTTP_PORT")
        if listen_port is not None:
            try:
                if is_free(int(listen_port)):
                    probe_state = "not_listening"
                else:
                    probe_state = "healthy" if docker_state == "running" else "unknown"
            except Exception:  # noqa: BLE001
                probe_state = "unknown"

        # overall per service
        if docker_state == "wrong_project":
            svc_overall = "FAIL"
            overall = "FAIL"
        elif docker_state == "unlabeled_unknown":
            svc_overall = "UNKNOWN"
            if overall == "PASS":
                overall = "UNKNOWN"
        elif reg_state == "running" and docker_state == "missing":
            svc_overall = "WARN"
            reg_state = "stale"
            if overall == "PASS":
                overall = "PASS_WITH_WARNINGS"
        elif docker_state == "running" and probe_state == "not_listening":
            svc_overall = "WARN"
            if overall == "PASS":
                overall = "PASS_WITH_WARNINGS"
        elif docker_state == "running":
            svc_overall = "PASS"
        else:
            svc_overall = "UNKNOWN" if docker_state == "unknown" else "WARN"
            if svc_overall == "UNKNOWN" and overall == "PASS":
                overall = "UNKNOWN"
            elif svc_overall == "WARN" and overall == "PASS":
                overall = "PASS_WITH_WARNINGS"

        services_out.append(
            {
                "service": svc,
                "desired": {
                    "container_name": cname,
                    "ports": svc_ports,
                    "urls": _urls_for_service(svc, ports),
                },
                "registry_state": reg_state,
                "docker_state": docker_state,
                "probe_state": probe_state,
                "overall": svc_overall,
                "findings": findings,
            }
        )

    exit_code = 0
    if overall == "FAIL":
        exit_code = 1
    elif overall == "UNKNOWN":
        exit_code = 2

    return LifecycleResult(
        schema_version=SCHEMA_VERSION,
        operation="status",
        dry_run=False,
        status=overall,
        project_identity=identity_dict,
        services=services_out,
        warnings=warnings,
        registry_path=str(reg_path),
        registry=registry.to_report_dict(),
        docker=docker.to_dict(),
        exit_code=exit_code,
        recommended_next_actions=[
            "dopemux mcp start --repo <path>" if overall != "PASS" else "No action required",
        ],
    )


def format_lifecycle_human(result: LifecycleResult) -> str:
    lines = [
        f"MCP {result.operation}: {result.status}"
        + (" (dry-run)" if result.dry_run else "")
    ]
    pid = result.project_identity.get("project_id") or "?"
    lines.append(f"Project: {pid}")
    for s in result.services[:10]:
        svc = s.get("service")
        action = s.get("action") or s.get("overall") or s.get("docker_state")
        lines.append(f"  • {svc}: {action}")
    if result.blocking_findings:
        lines.append(f"Blocking: {len(result.blocking_findings)}")
        for f in result.blocking_findings[:5]:
            lines.append(f"  - {f.get('code')}: {f.get('message')}")
    if result.recommended_next_actions:
        lines.append(f"Next: {result.recommended_next_actions[0]}")
    return "\n".join(lines) + "\n"
