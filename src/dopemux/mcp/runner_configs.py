"""Memory-bridge renderers for Grok and Command Code (Wave 2B, plan Task 5).

Pure functions: no file or network I/O, no keychain. The writers live elsewhere
(the gated `generate --agent-matrix --apply` for `.grok/config.toml`, Task 7 for
home-directory files). Runner-specific values come from the W0 findings and plan
rows C16-C25.

* C18: a runner's own file always passes ``--principal``; only a shared file omits it.
* C20: no Grok import switch is set; the same-named entries in ``.grok/config.toml``
  outrank the shared files.
* C22: Command Code's local-scope directory is ``@sindresorhus/slugify`` of the real
  path (Amendment 13); non-ASCII paths are refused.
* C25: no child creates ``.grok/config.toml``; parity passes while it is absent.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from dopemux.auth.runners import RUNNERS
from dopemux.commands import mcp_commands
from dopemux.mcp.fleet_catalog import (
    MCPFleetCatalogError,
    _agent_exposure,
    _line_terminator,
    _locate_marked_region,
    _toml_string,
    _toml_string_array,
)

GROK_MANAGED_BEGIN = "# BEGIN dopemux-managed mcp_servers"
GROK_MANAGED_END = "# END dopemux-managed mcp_servers"
_GROK_CONFIG = Path(".grok") / "config.toml"


def memory_bridge_entries(
    runner: str, shared_file: bool = False, *, global_root: Path | None = None
) -> dict[str, tuple[str, list[str]]]:
    """`{server: (command, args)}` for the memory servers (C18).

    ``--principal`` is passed for a runner's own file and never for a shared one.
    ``global_root`` (the dopemux checkout) renders the home-level launch string.
    Raises ``KeyError`` for a runner with no runner-table entry.
    """
    principal = None if shared_file else RUNNERS[runner].principal
    return {
        server: mcp_commands._memory_bridge_command(server, principal, global_root=global_root)
        for server in mcp_commands.MEMORY_BRIDGE_SERVERS
    }


# The bridge entry reads and writes, so only a `full` row (or a server with no `agents:`
# field, which records no restriction) gets one; the Codex in-repo write uses the same set.
_BRIDGE_EXPOSURES = (None, "full")


def _memory_server_names(catalog: dict[str, Any], runner: str) -> list[str]:
    """Memory servers the catalog lets ``runner`` reach through the bridge, in table order."""
    servers = catalog.get("servers", {})
    return [
        name
        for name in mcp_commands.MEMORY_BRIDGE_SERVERS
        if name in servers and _agent_exposure(servers[name], runner) in _BRIDGE_EXPOSURES
    ]


def allowed_memory_servers(catalog: dict[str, Any], runner: str) -> frozenset[str]:
    """Memory servers the catalog's ``agents:`` rows let ``runner`` reach (the doctor's view)."""
    return frozenset(_memory_server_names(catalog, runner))


def _set_memory_entries(
    servers: dict[str, Any], runner: str, catalog: dict[str, Any], global_root: Path | None
) -> None:
    """Set the allowed memory entries in a JSON ``mcpServers`` map and drop the denied ones.

    A memory server the catalog does not declare is left as it is.
    """
    entries = memory_bridge_entries(runner, global_root=global_root)
    allowed = _memory_server_names(catalog, runner)
    declared = catalog.get("servers", {})
    for name in mcp_commands.MEMORY_BRIDGE_SERVERS:
        if name in allowed:
            command, args = entries[name]
            servers[name] = {"command": command, "args": list(args)}
        elif name in declared:
            servers.pop(name, None)


def _grok_region(catalog: dict[str, Any], global_root: Path | None = None) -> str:
    entries = memory_bridge_entries("grok", global_root=global_root)
    lines = [
        GROK_MANAGED_BEGIN
        + " — generated from mcp_catalog.yaml by `dopemux mcp generate --agent-matrix --apply`."
        + " Do not hand-edit this section."
    ]
    for name in _memory_server_names(catalog, "grok"):
        command, args = entries[name]
        lines += [
            "",
            f"[mcp_servers.{_toml_string(name)}]",
            f"command = {_toml_string(command)}",
            f"args = {_toml_string_array(args)}",
        ]
    lines += ["", GROK_MANAGED_END]
    return "\n".join(lines)


def render_grok_managed_region(catalog: dict[str, Any], *, global_root: Path | None = None) -> str:
    """Only the dopemux-managed region of `.grok/config.toml`, as a file's text.

    For a preview: it holds nothing from the user's file, which can carry credentials.
    """
    return _grok_region(catalog, global_root) + "\n"


def _check_toml(text: str, what: str) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise MCPFleetCatalogError(f"{what} is not valid TOML ({exc}); nothing was written.") from exc


def _reject_hand_authored_memory_tables(outside_text: str, catalog: dict[str, Any]) -> None:
    declared = _check_toml(outside_text, ".grok/config.toml").get("mcp_servers", {})
    clash = sorted(set(declared) & set(mcp_commands.MEMORY_BRIDGE_SERVERS))
    if clash:
        raise MCPFleetCatalogError(
            ".grok/config.toml declares "
            + ", ".join(f"[mcp_servers.{name}]" for name in clash)
            + " outside the dopemux-managed markers; remove the hand-authored tables."
        )


def merge_grok_config_toml(
    existing_text: str, catalog: dict[str, Any], *, global_root: Path | None = None
) -> str:
    """Merge the managed memory `[mcp_servers.*]` region into `.grok/config.toml` text.

    Everything outside the markers (other servers, comments, keys) is kept verbatim.
    ``global_root`` renders the home-level launch string (for ``~/.grok/config.toml``).
    Sets no import switch (C20). Raises ``MCPFleetCatalogError`` for malformed TOML
    or a hand-authored memory table; the caller then writes nothing.
    """
    text = existing_text or ""
    _check_toml(text, ".grok/config.toml")
    newline = _line_terminator(text)
    region = _grok_region(catalog, global_root).replace("\n", newline)
    span = _locate_marked_region(text, GROK_MANAGED_BEGIN, GROK_MANAGED_END)
    if span is not None:
        start, stop = span
        _reject_hand_authored_memory_tables(text[:start] + text[stop:], catalog)
        merged = text[:start] + region + text[stop:]
        return merged if merged.endswith("\n") else merged + newline
    _reject_hand_authored_memory_tables(text, catalog)
    base = text
    while base.endswith(newline):
        base = base[: -len(newline)]
    prefix = base + newline * 2 if base else ""
    return prefix + region + newline


_JS_SPACE = r"[ \t\n\x0b\x0c\r]"  # JavaScript `\s`, ASCII part


def commandcode_slug(real_path: Path | str) -> str:
    """Local-scope directory name: ``@sindresorhus/slugify`` 2.2.1 of the real path, or ``root`` (C22, Amendment 13).

    An exact port for ASCII paths, checked against the library's own output in
    ``tests/unit/runner_memory_2b/fixtures/commandcode_slugs.json``. A non-ASCII
    path is refused: upstream transliterates it with a table this port does not carry.
    """
    text = str(real_path)
    if not text.isascii():
        raise MCPFleetCatalogError(
            f"Command Code local-scope slug is UNKNOWN for a non-ASCII path: {text!r}"
        )
    # transliterate: the `&` replacement, then `\p{Diacritic}` (ASCII part: ^ and `).
    text = text.replace("&", " and ")
    text = re.sub(r"[\^`]", "", text)
    # decamelize
    text = re.sub(r"([A-Z]{2,})([0-9]+)", r"\1 \2", text)
    text = re.sub(r"([a-z0-9]+)([A-Z]{2,})", r"\1 \2", text)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-rt-z0-9]+)", r"\1 \2", text)
    text = text.lower()
    # contractions: `don't` -> `dont`, `it's` -> `its`
    text = re.sub(rf"([a-zA-Z0-9]+)'([ts])({_JS_SPACE}|\Z)", r"\1\2\3", text)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = re.sub(r"-{2,}", "-", text)
    text = re.sub(r"^-|-\Z", "", text)
    return text or "root"


def render_commandcode_local_scope(
    existing: dict[str, Any] | None, catalog: dict[str, Any], *, global_root: Path | None = None
) -> dict[str, Any]:
    """Command Code local-scope `mcp.json` content with the memory entries set.

    Keys the generator does not own are kept; ``existing`` is not mutated. A memory
    server whose catalog row does not give Command Code ``full`` exposure is removed.
    No repo file is produced; the home write belongs to Task 7.
    """
    rendered: dict[str, Any] = dict(existing or {})
    servers = dict(rendered.get("mcpServers") or {})
    _set_memory_entries(servers, "commandcode", catalog, global_root)
    rendered["mcpServers"] = servers
    return rendered


def validate_runner_config_parity(repo_path: Path, catalog: dict[str, Any]) -> list[str]:
    """Parity of the tracked `.grok/config.toml`; passes while it is absent (C25)."""
    path = repo_path / _GROK_CONFIG
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    span = _locate_marked_region(text, GROK_MANAGED_BEGIN, GROK_MANAGED_END)
    if span is None:
        if GROK_MANAGED_BEGIN in text or GROK_MANAGED_END in text:
            return [".grok/config.toml has malformed dopemux-managed mcp_servers markers"]
        try:
            _reject_hand_authored_memory_tables(text, catalog)
        except MCPFleetCatalogError as exc:
            return [str(exc)]
        return []
    start, stop = span
    errors: list[str] = []
    try:
        expected = _grok_region(catalog, mcp_commands.memory_launch_root_for_repo(repo_path))
    except MCPFleetCatalogError:
        # No launcher to name: the region cannot be the generator's output.
        expected = None
    if text[start:stop] != expected:
        errors.append(
            ".grok/config.toml dopemux-managed mcp_servers region does not match the catalog "
            "renderer — re-run `dopemux mcp generate --agent-matrix --apply`"
        )
    try:
        _reject_hand_authored_memory_tables(text[:start] + text[stop:], catalog)
    except MCPFleetCatalogError as exc:
        errors.append(str(exc))
    return errors


def render_copilot_user_config(
    existing: dict[str, Any] | None, catalog: dict[str, Any], *, global_root: Path | None = None
) -> dict[str, Any]:
    """Copilot `~/.copilot/mcp-config.json` content with the memory entries set (plan Task 6, C21).

    Owns only the ``conport`` and ``dope-memory`` keys of ``mcpServers``; every other
    key and server is kept and ``existing`` is not mutated. A memory server whose
    catalog row does not give Copilot ``full`` exposure is removed. No tracked Copilot file
    is generated (no `.github/mcp.json`) and there is no Copilot parity check; the
    home write belongs to Task 7.
    """
    rendered: dict[str, Any] = dict(existing or {})
    servers = dict(rendered.get("mcpServers") or {})
    _set_memory_entries(servers, "copilot", catalog, global_root)
    rendered["mcpServers"] = servers
    return rendered
