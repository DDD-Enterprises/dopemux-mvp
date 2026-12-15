"""Installed-config doctor for runners (Wave 2B, plan Task 8; Amendment 07 T05-T08).

Read-only. For each runner in the runner table it reads the project and user
config files that runner loads and reports, by finding code, how the memory
servers are wired. For each memory server it reads the ``/health`` body through
the fetch the memory gate already uses (``mcp_commands._fetch_health``), once.

Nothing a config file contains reaches the output: a finding names a file (repo
relative, or ``~/`` relative), an entry name and a key name, never a value.
Parser errors are caught and replaced, because their messages can quote the file.
A ``/health`` field is printed only when it is one of the documented words.

Not checked here (T07): the bridge's own start-up checks (container ownership and
labels for the ports, the ``.envrc`` binding and ingestion setting,
``DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY``). They stay in ``bridge_runtime``.
"""

from __future__ import annotations

import json
import re
import shutil
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import AbstractSet, Any, Dict, List, Mapping, Optional, Tuple
from urllib.parse import urlsplit

import click
import yaml

from dopemux.auth.runners import RUNNERS, RunnerSpec
from dopemux.commands import mcp_commands
from dopemux.mcp import runner_configs
from dopemux.mcp.fleet_catalog import MCPFleetCatalogError

FINDING_CODES: Tuple[str, ...] = (
    "BRIDGE_OK",
    "DIRECT_HTTP",
    "SHARED_PRINCIPAL",
    "OWN_FILE_NO_PRINCIPAL",
    "SHADOWED_BY_SHARED",
    "OVERRIDDEN_BY_OWN",
    "MEMORY_ENTRY_MISSING",
    "DRIFT",
    "STALE_7890",
    "LITERAL_SECRET",
    "MISSING_INTERPRETER",
    "UNPARSEABLE",
    "SERVER_LOG_MODE",
    "UNVERIFIED_CALLS",
    "OUT_OF_SCOPE",
    "SERVER_UNQUALIFIED",
    "CONFIG_PATH_UNKNOWN",
    "EXPOSURE_DENIED",
)

OUT_OF_SCOPE_RUNNERS: Tuple[str, ...] = ("opencode", "agy")

NOT_CHECKED_LINE = (
    "Not checked: container ownership and labels for the ports, the .envrc binding and "
    "ingestion setting, DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY (the bridge checks these when it starts)."
)

# Words a /health field may carry that are safe to print; anything else is "unexpected".
_DOCUMENTED_WORDS = frozenset({"off", "missing", "invalid", "unconfigured", "partial"})
_SECRET_KEY = re.compile(r"token|secret|key|passw|auth|credential|bearer", re.IGNORECASE)
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
_STALE_PORT = re.compile(r":7890(?!\d)")
_HTTP_TYPES = frozenset({"http", "sse", "streamable-http", "streamablehttp"})
_SECRET_CONTAINERS = ("env", "headers", "http_headers")
_SECRET_ARG = re.compile(r"^--?[A-Za-z-]*(token|secret|key|passw|auth)[A-Za-z-]*=", re.IGNORECASE)


@dataclass(frozen=True)
class Finding:
    code: str
    runner: str
    path: Optional[str] = None
    entry: Optional[str] = None
    detail: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "runner": self.runner,
            "path": self.path,
            "entry": self.entry,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class RunnerReport:
    runner: str
    principal: Optional[str]
    findings: Tuple[Finding, ...] = ()


@dataclass(frozen=True)
class ServerAuthState:
    server: str
    status: str  # "OK", "UNKNOWN" (health unreachable or unreadable) or "SERVER_UNQUALIFIED"
    codes: Tuple[str, ...] = ()
    failing: Tuple[Tuple[str, str], ...] = ()  # (field, documented word or "unexpected")
    unverified_calls: Optional[int] = None


@dataclass(frozen=True)
class DoctorReport:
    runners: Tuple[RunnerReport, ...]
    servers: Mapping[str, ServerAuthState] = field(default_factory=dict)

    def status_of(self, runner: str) -> str:
        """One word for a runner. Entries alone never make it ``OK`` while a server is not."""
        report = next(r for r in self.runners if r.runner == runner)
        if any(f.code not in ("BRIDGE_OK", "OVERRIDDEN_BY_OWN", "OUT_OF_SCOPE") for f in report.findings):
            return "ATTENTION"
        states = [s.status for s in self.servers.values()]
        if "SERVER_UNQUALIFIED" in states:
            return "SERVER_UNQUALIFIED"
        if "UNKNOWN" in states:
            return "UNKNOWN"
        return "OK"


# ---- reading ------------------------------------------------------------------------


def _read_text(path: Path) -> str:
    """The only file read in this module."""
    return path.read_text(encoding="utf-8")


def _strip_jsonc(text: str) -> str:
    """Drop ``//`` and ``/* */`` comments and trailing commas outside strings."""
    out: List[str] = []
    i, n = 0, len(text)
    in_string = False
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 1
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
            out.append(ch)
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        else:
            out.append(ch)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def _parse(text: str, fmt: str) -> Dict[str, Any]:
    if fmt == "toml":
        data = tomllib.loads(text)
    else:
        try:
            data = json.loads(text)
        except ValueError:
            data = json.loads(_strip_jsonc(text))
    if not isinstance(data, dict):
        raise ValueError("not an object")
    return data


@dataclass(frozen=True)
class _Source:
    path: Path
    fmt: str  # "json" or "toml"
    shared: bool


def _sources(spec: RunnerSpec, repo: Path, home: Path) -> List[_Source]:
    shared = [
        _Source(repo / ".mcp.json", "json", True),
        _Source(home / ".claude.json", "json", True),
    ]
    if spec.name == "claude":
        return shared
    if spec.name == "codex":
        return [
            _Source(repo / ".codex" / "config.toml", "toml", False),
            _Source(home / ".codex" / "config.toml", "toml", False),
        ]
    if spec.name == "grok":
        return [
            _Source(repo / ".grok" / "config.toml", "toml", False),
            _Source(home / ".grok" / "config.toml", "toml", False),
            *shared,
        ]
    if spec.name in mcp_commands.HOME_CONFIG_RUNNERS:
        return [_Source(mcp_commands.home_config_path(spec.name, repo, home), "json", False)]
    return []


def _servers_of(data: Dict[str, Any], fmt: str, repo: Path) -> Dict[str, Any]:
    if fmt == "toml":
        table = data.get("mcp_servers")
        return dict(table) if isinstance(table, dict) else {}
    found: Dict[str, Any] = {}
    top = data.get("mcpServers")
    if isinstance(top, dict):
        found.update(top)
    projects = data.get("projects")
    if isinstance(projects, dict):
        scoped = projects.get(str(repo))
        if isinstance(scoped, dict) and isinstance(scoped.get("mcpServers"), dict):
            found.update(scoped["mcpServers"])
    return found


def _display(path: Path, repo: Path, home: Path) -> str:
    for base, prefix in ((repo, ""), (home, "~/")):
        try:
            return prefix + path.relative_to(base).as_posix()
        except ValueError:
            continue
    return path.name


def _name(value: str) -> str:
    return value if _SAFE_NAME.match(value) else "<entry>"


# ---- entry classification -----------------------------------------------------------


def _launch_form(arg: Any) -> Tuple[bool, Optional[Path]]:
    """`(is a bridge launch string, checkout it names)`; the checkout is set only for the home-level form."""
    if arg == mcp_commands.MEMORY_BRIDGE_LAUNCH:
        return True, None
    if isinstance(arg, str):
        root = mcp_commands.global_launch_root(arg)
        if root is not None:
            return True, root
    return False, None


def _bridge_shape(name: str, entry: Dict[str, Any]) -> Optional[List[str]]:
    """The args list when the entry runs the memory bridge for ``name``, else None."""
    args = entry.get("args")
    if entry.get("command") != "sh" or not isinstance(args, list):
        return None
    if not any(_launch_form(arg)[0] for arg in args):
        return None
    for i, arg in enumerate(args[:-1]):
        if arg == "--server" and args[i + 1] == name:
            return args
    return None


def _is_http(entry: Dict[str, Any]) -> bool:
    kind = entry.get("type")
    return (
        "url" in entry
        or "httpUrl" in entry
        or (isinstance(kind, str) and kind.lower() in _HTTP_TYPES)
    )


def _memory_finding(spec: RunnerSpec, name: str, entry: Dict[str, Any], shared: bool) -> Tuple[str, str]:
    args = _bridge_shape(name, entry)
    if args is None:
        if _is_http(entry):
            return "DIRECT_HTTP", "entry talks to the server directly, not through the bridge"
        return "DRIFT", "entry is neither the bridge command nor a direct URL"
    has_principal = "--principal" in args
    if shared and has_principal:
        return "SHARED_PRINCIPAL", "a shared file names a principal; only a runner's own file may"
    if not shared and not has_principal:
        return "OWN_FILE_NO_PRINCIPAL", "the runner's own file omits --principal"
    global_root = next((form[1] for form in map(_launch_form, args) if form[1] is not None), None)
    if global_root is not None and not (global_root / mcp_commands.MEMORY_BRIDGE_LAUNCHER_REL).is_file():
        return "DRIFT", "the launcher script the entry names does not exist"
    expected_command, expected_args = runner_configs.memory_bridge_entries(
        spec.name, shared_file=shared, global_root=global_root
    )[name]
    if entry.get("command") != expected_command or args != expected_args:
        return "DRIFT", "entry differs from what the generator renders"
    return "BRIDGE_OK", "entry matches the generator"


def _secret_keys(entry: Dict[str, Any]) -> List[str]:
    keys: List[str] = []
    for container in _SECRET_CONTAINERS:
        table = entry.get(container)
        if not isinstance(table, dict):
            continue
        for key, value in table.items():
            if (
                isinstance(key, str)
                and isinstance(value, str)
                and value
                and not value.lstrip().startswith("$")
                and _SECRET_KEY.search(key)
            ):
                keys.append(f"{container}.{_name(key)}")
    for url_key in ("url", "httpUrl"):
        url = entry.get(url_key)
        if isinstance(url, str):
            try:
                parts = urlsplit(url)
                if parts.password or parts.username:
                    keys.append(url_key)
            except ValueError:
                keys.append(url_key)
    args = entry.get("args")
    if isinstance(args, list) and any(isinstance(a, str) and _SECRET_ARG.match(a) for a in args):
        keys.append("args")
    return keys


def _mentions_stale_port(entry: Dict[str, Any]) -> bool:
    texts = [entry.get("url"), entry.get("httpUrl")]
    args = entry.get("args")
    if isinstance(args, list):
        texts += args
    return any(isinstance(t, str) and _STALE_PORT.search(t) for t in texts)


def _interpreter_missing(entry: Dict[str, Any]) -> bool:
    command = entry.get("command")
    if not isinstance(command, str) or not command:
        return False
    if "$" in command:
        return False  # unexpanded reference: not decidable here
    if "/" in command:
        return not Path(command).exists()
    return shutil.which(command) is None


def _inspect_entry(
    spec: RunnerSpec,
    name: str,
    entry: Any,
    shared: bool,
    shown: str,
    overridden: bool = False,
    allowed: Optional[AbstractSet[str]] = None,
) -> List[Finding]:
    """Findings for one entry. ``overridden``: the runner's own entry of this name wins.

    An overridden memory entry is not routed, so it gets no route, stale-port or
    interpreter finding; a literal secret in it is still reported. ``allowed`` names
    the memory servers the catalog lets this runner reach (None: not known); an entry
    for any other memory server is ``EXPOSURE_DENIED`` whatever its shape.
    """
    if not isinstance(entry, dict):
        return []
    entry_name = _name(name)
    found: List[Finding] = []
    if overridden:
        override = Finding(
            "OVERRIDDEN_BY_OWN",
            spec.name,
            shown,
            entry_name,
            "the runner's own entry overrides this shared entry",
        )
        return [override, *_secret_findings(spec, entry, entry_name, shown)]
    if name in mcp_commands.MEMORY_BRIDGE_SERVERS:
        if allowed is not None and name not in allowed:
            code, detail = (
                "EXPOSURE_DENIED",
                "the catalog does not give this runner this server; regenerate to remove the entry",
            )
        else:
            code, detail = _memory_finding(spec, name, entry, shared)
        found.append(Finding(code, spec.name, shown, entry_name, detail))
    if _mentions_stale_port(entry):
        found.append(Finding("STALE_7890", spec.name, shown, entry_name, "entry points at :7890"))
    found += _secret_findings(spec, entry, entry_name, shown)
    if _interpreter_missing(entry):
        found.append(
            Finding("MISSING_INTERPRETER", spec.name, shown, entry_name, "the entry's command does not resolve")
        )
    return found


def _secret_findings(spec: RunnerSpec, entry: Dict[str, Any], entry_name: str, shown: str) -> List[Finding]:
    return [
        Finding("LITERAL_SECRET", spec.name, shown, entry_name, f"literal value under key {key}")
        for key in _secret_keys(entry)
    ]


def _expects_bridge(spec: RunnerSpec, claude_route: str) -> bool:
    """Whether the runner is expected to reach the memory servers through the bridge."""
    return spec.name != "claude" or claude_route == "bridge"


def _missing_memory_entries(
    spec: RunnerSpec, wired: set, allowed: Optional[AbstractSet[str]] = None
) -> List[Finding]:
    return [
        Finding(
            "MEMORY_ENTRY_MISSING",
            spec.name,
            None,
            name,
            "no entry for this memory server in the files this runner reads",
        )
        for name in mcp_commands.MEMORY_BRIDGE_SERVERS
        if name not in wired and (allowed is None or name in allowed)
    ]


def inspect_runner(
    spec: RunnerSpec,
    repo: Path,
    home: Path,
    *,
    claude_route: str = "direct",
    allowed: Optional[AbstractSet[str]] = None,
) -> RunnerReport:
    """Read-only report of how one runner's installed config wires the memory servers.

    ``claude_route`` is the catalog's ``claude_memory_route``; Claude is expected
    to hold bridge entries only when it is ``bridge``. Every other runner always is.
    ``allowed`` is the set of memory servers the catalog's ``agents:`` rows let this
    runner reach (``runner_configs.allowed_memory_servers``); None when the catalog
    could not be read, which keeps the expectation for every memory server.
    """
    findings: List[Finding] = []
    own_entries: set = set()
    shared_entries: set = set()
    wired: set = set()
    unreadable = False  # an unreadable file may hold the entry: do not call it missing
    own_unparseable = False
    loaded: List[Tuple[_Source, str, Optional[Dict[str, Any]]]] = []  # servers is None: unparseable
    try:
        sources = _sources(spec, repo, home)
    except MCPFleetCatalogError:
        # The file this runner reads cannot be named (Command Code refuses a non-ASCII
        # path). Report it for this runner alone; the message can quote the path.
        finding = Finding(
            "CONFIG_PATH_UNKNOWN",
            spec.name,
            None,
            None,
            "the config file this runner reads cannot be located",
        )
        return RunnerReport(spec.name, spec.principal, (finding,))
    for source in sources:
        shown = _display(source.path, repo, home)
        if not source.path.is_file():
            continue
        try:
            data = _parse(_read_text(source.path), source.fmt)
        except (OSError, ValueError):
            # The parser's message can quote the file; keep the path only.
            loaded.append((source, shown, None))
            unreadable = True
            own_unparseable = own_unparseable or not source.shared
            continue
        servers = _servers_of(data, source.fmt, repo)
        loaded.append((source, shown, servers))
        (shared_entries if source.shared else own_entries).update(servers)
        wired.update(n for n, e in servers.items() if isinstance(n, str) and isinstance(e, dict))
    # Grok reads its own files first and their same-named entries win over the shared
    # files'. An unparseable own file may hold any entry, so then nothing is overridden.
    overriding: set = set()
    if spec.name == "grok" and not own_unparseable:
        for source, _shown, servers in loaded:
            if servers is not None and not source.shared:
                overriding.update(n for n, e in servers.items() if isinstance(n, str) and isinstance(e, dict))
    for source, shown, servers in loaded:
        if servers is None:
            findings.append(Finding("UNPARSEABLE", spec.name, shown, None, "file could not be read as config"))
            continue
        for name, entry in servers.items():
            if isinstance(name, str):
                overridden = (
                    source.shared and name in mcp_commands.MEMORY_BRIDGE_SERVERS and name in overriding
                )
                findings += _inspect_entry(spec, name, entry, source.shared, shown, overridden, allowed)
    if spec.name == "grok":
        for name in mcp_commands.MEMORY_BRIDGE_SERVERS:
            if name in shared_entries and name not in own_entries:
                findings.append(
                    Finding(
                        "SHADOWED_BY_SHARED",
                        spec.name,
                        None,
                        name,
                        "no entry of its own: the shared file's entry would be used",
                    )
                )
    if _expects_bridge(spec, claude_route) and not unreadable:
        findings += _missing_memory_entries(spec, wired, allowed)
    return RunnerReport(spec.name, spec.principal, tuple(findings))


# ---- server state -------------------------------------------------------------------


def _word(value: Any) -> str:
    if value is None:
        return "missing"
    return value if isinstance(value, str) and value in _DOCUMENTED_WORDS else "unexpected"


def _unverified_total(calls: Any) -> int:
    """Total of ``auth_unverified_calls``: an integer, or a caller-to-count mapping.

    The servers send the mapping. Only the sum is kept: caller labels are never
    read into the result, and anything that is not a non-negative integer is ignored.
    """
    if isinstance(calls, dict):
        return sum(v for v in calls.values() if _is_count(v))
    return calls if _is_count(calls) else 0


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _qualify(server: str, body: Dict[str, Any]) -> ServerAuthState:
    failing: List[Tuple[str, str]] = []
    if body.get("auth_mode") not in ("log", "enforce"):
        failing.append(("auth_mode", _word(body.get("auth_mode"))))
    if body.get("identity_required_writes") is not True:
        failing.append(("identity_required_writes", _word(body.get("identity_required_writes"))))
    if body.get("auth_hash_file") != "ok":
        failing.append(("auth_hash_file", _word(body.get("auth_hash_file"))))
    if server == "conport" and body.get("auth_principal_column") != "ok":
        failing.append(("auth_principal_column", _word(body.get("auth_principal_column"))))
    total = _unverified_total(body.get("auth_unverified_calls"))
    unverified = total if total > 0 else None
    if failing:
        return ServerAuthState(server, "SERVER_UNQUALIFIED", ("SERVER_UNQUALIFIED",), tuple(failing), unverified)
    codes: List[str] = []
    if body.get("auth_mode") == "log":
        codes.append("SERVER_LOG_MODE")
    if unverified is not None:
        codes.append("UNVERIFIED_CALLS")
    return ServerAuthState(server, "OK", tuple(codes), (), unverified)


def read_server_auth_state(repo: Path) -> Dict[str, ServerAuthState]:
    """Each memory server's auth state from one ``/health`` fetch (T03, T05).

    An unreachable or unreadable ``/health`` is ``UNKNOWN``, never ``OK``.
    """
    states: Dict[str, ServerAuthState] = {}
    for server, port_key, _extra in mcp_commands._MEMORY_HEALTH_TARGETS:
        try:
            body = mcp_commands._fetch_health(mcp_commands._health_port(repo, port_key))
        except (mcp_commands._HealthProbeError, OSError, ValueError):
            states[server] = ServerAuthState(server, "UNKNOWN")
            continue
        states[server] = _qualify(server, body)
    return states


# ---- whole report and output --------------------------------------------------------


def _read_catalog(repo: Path) -> Optional[Dict[str, Any]]:
    """The repo's catalog, or None when it cannot be read."""
    try:
        catalog = mcp_commands._load_catalog(repo)
    except (click.ClickException, OSError, yaml.YAMLError):
        return None
    return catalog if isinstance(catalog, dict) else None


def _catalog_claude_route(repo: Path) -> str:
    """The catalog's ``claude_memory_route``; ``direct`` when the catalog cannot be read.

    An unreadable catalog only withholds the new expectation for Claude. The
    catalog problem itself is reported by the other doctor paths.
    """
    catalog = _read_catalog(repo)
    if catalog is None:
        return "direct"
    try:
        return mcp_commands._claude_memory_route(catalog)
    except click.ClickException:
        return "direct"


def run_runner_doctor(repo: Path, home: Path) -> DoctorReport:
    route = _catalog_claude_route(repo)
    catalog = _read_catalog(repo)
    reports = [
        inspect_runner(
            spec,
            repo,
            home,
            claude_route=route,
            allowed=None if catalog is None else runner_configs.allowed_memory_servers(catalog, spec.name),
        )
        for spec in RUNNERS.values()
    ]
    for name in OUT_OF_SCOPE_RUNNERS:  # named, never read
        reports.append(
            RunnerReport(
                name,
                None,
                (Finding("OUT_OF_SCOPE", name, None, None, "out of Wave 2B; no file was read"),),
            )
        )
    return DoctorReport(tuple(reports), read_server_auth_state(repo))


def _server_line(state: ServerAuthState) -> str:
    parts = [f"server {state.server}: {state.status}"]
    parts += [f"{key}={word}" for key, word in state.failing]
    parts += list(state.codes if state.status == "OK" else ())
    if state.unverified_calls is not None:
        parts.append(f"unverified_calls={state.unverified_calls}")
    return "  ".join(parts)


def format_text(report: DoctorReport) -> str:
    lines = ["Runner configs (read-only)"]
    for runner in report.runners:
        lines.append(f"{runner.runner}: {report.status_of(runner.runner) if runner.principal else 'OUT_OF_SCOPE'}")
        for f in runner.findings:
            where = " ".join(x for x in (f.path, f.entry) if x)
            lines.append(f"  {f.code}  {where}  {f.detail}".rstrip())
    lines.append("Memory servers")
    lines += [f"  {_server_line(s)}" for s in report.servers.values()]
    lines.append(NOT_CHECKED_LINE)
    return "\n".join(lines) + "\n"


def to_json_dict(report: DoctorReport) -> Dict[str, Any]:
    return {
        "schema_version": "1.0",
        "runners": [
            {
                "runner": r.runner,
                "principal": r.principal,
                "status": report.status_of(r.runner) if r.principal else "OUT_OF_SCOPE",
                "findings": [f.as_dict() for f in r.findings],
            }
            for r in report.runners
        ],
        "servers": {
            name: {
                "status": s.status,
                "codes": list(s.codes),
                "failing": [{"field": k, "value": v} for k, v in s.failing],
                "unverified_calls": s.unverified_calls,
            }
            for name, s in report.servers.items()
        },
        "bridge_startup": "NOT_CHECKED",
    }
