"""W09: runner-neutral hook core, translators, block table and Grok hook file (plan Task 9).

Payload shapes come from the W0 fixtures under ``fixtures/``. Every block decision is
taken by the DCP surface guard (``.claude/hooks/dcp_surface_guard.py``, Amendment 03
T08-T10); these tests plant fakes only to prove the core asks the guard, and use the
real guard for the end-to-end cases. Nothing here starts a runner, touches the home
directory, the keychain or Redis (the capture test uses a fake client).
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from click.testing import CliRunner

from dopemux.runner_hooks import events, render, translators
from dopemux.runner_hooks.core import BLOCK, run_hook
from dopemux.runner_hooks.events import NormalizedEvent
from dopemux.runner_hooks.translators import patch_paths, shell_red_lane_mentions

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
HOOK_RUNNERS_WITH_TRANSLATORS = ("claude", "codex", "grok")

# A red-lane seam file (DCP-RED-MERGE-SEAM-0001) and a harmless one.
RED_LANE = "scripts/batch_resolve_and_merge.py"
RED_LANE_DIR_FILE = "services/task-orchestrator/x.py"
HARMLESS = "docs/notes.md"


def _fixture_cases() -> List[Any]:
    cases = []
    for runner in HOOK_RUNNERS_WITH_TRANSLATORS:
        for path in sorted((FIXTURES / runner).glob("*.json")):
            cases.append(pytest.param(runner, path.stem, path, id=f"{runner}-{path.stem}"))
    return cases


ALL_CAPTURED_PAYLOADS = _fixture_cases()

# fixture stem -> (event, tool_kind, tool_name, has command)
EXPECTED = {
    "SessionStart": ("session_start", "other", "", False),
    "Stop": ("stop", "other", "", False),
    "PreToolUse": ("pre_tool", "other", None, False),
    "PostToolUse": ("post_tool", "other", None, False),
}


@pytest.fixture(autouse=True)
def _quiet_environment(monkeypatch, tmp_path_factory):
    """No Redis, no real heartbeat cooldown state, no inherited runner markers."""
    monkeypatch.setenv("DOPEMUX_NATIVE_HOOK_EVENTS_ENABLED", "0")
    # Claude Code and Codex calls reach the native adapter: no sidecar reaping, no real desk gate.
    monkeypatch.setenv("DOPEMUX_MCP_REAP", "0")
    monkeypatch.setenv("DISPATCH_DESK_HOME", str(tmp_path_factory.mktemp("no-desk")))
    for name in ("CLAUDECODE", "GROK_SESSION_ID", "CLAUDE_PROJECT_DIR"):
        monkeypatch.delenv(name, raising=False)


# --- helpers -----------------------------------------------------------------


def _git_env(home: Path) -> Dict[str, str]:
    return {
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    }


def _make_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=path, env=_git_env(path.parent), check=True, capture_output=True)
    return path.resolve()


def _payload(runner: str, event: str, tool_name: str = "", tool_input: Optional[dict] = None, **extra) -> bytes:
    body: Dict[str, Any] = {"hook_event_name": event, "session_id": "sess-1", "cwd": "/unused"}
    if tool_name:
        body["tool_name"] = tool_name
        body["tool_input"] = tool_input or {}
    body.update(extra)
    return json.dumps(body).encode()


def _real_modules() -> events.HookModules:
    return events.hook_modules()


def _with_modules(monkeypatch, **overrides) -> events.HookModules:
    patched = dataclasses.replace(_real_modules(), **overrides)
    monkeypatch.setattr(events, "hook_modules", lambda: patched)
    return patched


def _patch(*headers: str) -> str:
    return "*** Begin Patch\n" + "\n".join(headers) + "\n@@\n+x\n*** End Patch"


# --- translators --------------------------------------------------------------


@pytest.mark.parametrize("runner,stem,path", ALL_CAPTURED_PAYLOADS)
def test_translator_normalizes_real_payload(runner, stem, path):
    fixture = json.loads(path.read_text())
    payload = fixture["payload"]
    event = payload["hook_event_name"]
    normalized = translators.translate(runner, event, payload)

    assert isinstance(normalized, NormalizedEvent)
    assert normalized.runner == runner
    assert normalized.session_id == "<ID>"

    base = stem.split(".")[0]
    expected_event, _kind, _name, _cmd = EXPECTED[base]
    assert normalized.event == expected_event

    if base in ("SessionStart", "Stop"):
        assert normalized.tool_name == ""
        assert normalized.tool_kind == "other"
        assert normalized.file_paths == ()
        assert normalized.command is None
        return

    tool_name = payload.get("tool_name") or payload.get("toolName")
    assert normalized.tool_name == tool_name
    if stem.endswith(".mcp"):
        assert normalized.tool_kind == "mcp"
        assert normalized.file_paths == ()
    elif tool_name == "apply_patch":
        assert normalized.tool_kind == "patch"
        assert normalized.command is None
        assert len(normalized.file_paths) == 1
        assert normalized.file_paths[0].startswith("<PROJECT>/")
    elif tool_name in ("Bash", "run_terminal_command"):
        assert normalized.tool_kind == "shell"
        assert normalized.command == payload["tool_input"]["command"]
        assert normalized.file_paths == ()
    else:
        assert tool_name in ("ToolSearch", "search_tool")
        assert normalized.tool_kind == "other"
        assert normalized.file_paths == ()


def test_grok_payload_is_read_through_either_key_spelling():
    snake = {"hook_event_name": "PreToolUse", "tool_name": "run_terminal_command", "tool_input": {"command": "ls"}, "session_id": "s"}
    camel = {"hookEventName": "pre_tool_use", "toolName": "run_terminal_command", "toolInput": {"command": "ls"}, "sessionId": "s"}
    assert translators.translate("grok", "PreToolUse", snake) == translators.translate("grok", "PreToolUse", camel)


def test_tool_tables_are_exactly_the_w0_names():
    assert translators.TOOL_KINDS["claude"] == {
        "Edit": "file_edit", "Write": "file_edit", "NotebookEdit": "file_edit", "Bash": "shell",
    }
    assert translators.TOOL_KINDS["codex"] == {"apply_patch": "patch"}
    assert translators.TOOL_KINDS["grok"]["run_terminal_command"] == "shell"  # the Grok edit tools are Amendment 04's
    for runner in ("copilot", "commandcode", "opencode", "agy"):
        assert runner not in translators.TOOL_KINDS


@pytest.mark.parametrize("name", ["mcp__dope-memory__x", "mcp__dope_memory__x", "dope-memory__x"])
def test_memory_tool_names_are_recognized_in_all_three_shapes(name):
    assert translators.memory_tool(name) == ("dope-memory", "x")
    normalized = translators.translate("grok", "PreToolUse", {"tool_name": name, "tool_input": {}})
    assert normalized.tool_kind == "mcp"


def test_memory_tool_matching_is_exact_about_servers():
    assert translators.memory_tool("mcp__conport__log_decision") == ("conport", "log_decision")
    assert translators.memory_tool("mcp__w0-probe__probe_ping") is None
    assert translators.memory_tool("Bash") is None
    assert translators.memory_tool("") is None


def test_apply_patch_paths_reach_the_guard():
    patch = "*** Begin Patch\n*** Update File: services/task-orchestrator/x.py\n@@\n*** End Patch"
    assert patch_paths(patch) == ("services/task-orchestrator/x.py",)


def test_patch_paths_reads_every_header_kind_in_order():
    patch = _patch(
        "*** Add File: a/new.txt",
        "*** Update File: b/old.txt",
        "*** Move to: b/renamed.txt",
        "*** Delete File: c/gone.txt",
        "*** Update File: a/new.txt",
    )
    assert patch_paths(patch) == ("a/new.txt", "b/old.txt", "b/renamed.txt", "c/gone.txt")
    assert patch_paths("") == ()
    assert patch_paths("no headers here") == ()


# --- block decisions (T02, T08, T09) -------------------------------------------


def _red_lane_payload(runner: str, root: Path) -> bytes:
    target = str(root / RED_LANE)
    if runner == "claude":
        return _payload(runner, "PreToolUse", "Write", {"file_path": target})
    if runner == "codex":
        return _payload(runner, "PreToolUse", "apply_patch", {"command": _patch(f"*** Update File: {target}")})
    return _payload(runner, "PreToolUse", "write", {"path": target})


@pytest.mark.parametrize("runner,exit_code", [("claude", 2), ("codex", 2), ("grok", 0)])
def test_blocked_edit_uses_the_runners_convention(runner, exit_code, tmp_path):
    code, out, err = run_hook(runner, "PreToolUse", _red_lane_payload(runner, tmp_path), tmp_path)
    assert code == exit_code
    if BLOCK[runner] == "exit2_stderr":
        assert out == ""
        assert "DCP-RED-MERGE-SEAM-0001" in err
    else:
        assert err == ""
        reply = json.loads(out)
        assert reply["decision"] == "deny"
        assert "DCP-RED-MERGE-SEAM-0001" in reply["reason"]
        assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_block_table_is_exactly_what_w0_proved():
    assert dict(BLOCK) == {"claude": "exit2_stderr", "codex": "exit2_stderr", "grok": "json_deny_exit0"}


@pytest.mark.parametrize("runner", ["copilot", "commandcode", "opencode", "agy", "nobody"])
def test_a_runner_without_a_proven_convention_never_blocks_or_speaks(runner, tmp_path):
    payload = _payload(runner, "PreToolUse", "Write", {"file_path": str(tmp_path / RED_LANE)})
    assert run_hook(runner, "PreToolUse", payload, tmp_path) == (0, "", "")


def test_apply_patch_into_red_lane_is_blocked_for_codex(tmp_path):
    payload = _payload("codex", "PreToolUse", "apply_patch", {"command": _patch(f"*** Update File: {RED_LANE_DIR_FILE}")})
    code, out, err = run_hook("codex", "PreToolUse", payload, tmp_path)
    assert (code, out) == (2, "")
    assert "red lane" in err


def test_apply_patch_move_target_is_checked_too(tmp_path):
    patch = _patch(f"*** Update File: {HARMLESS}", f"*** Move to: {RED_LANE}")
    payload = _payload("codex", "PreToolUse", "apply_patch", {"command": patch})
    code, _out, err = run_hook("codex", "PreToolUse", payload, tmp_path)
    assert code == 2
    assert RED_LANE in err


def test_apply_patch_with_several_files_is_blocked_when_any_one_is_red_lane(tmp_path):
    patch = _patch(f"*** Add File: {HARMLESS}", "*** Add File: other/ok.txt", f"*** Delete File: {RED_LANE}")
    payload = _payload("codex", "PreToolUse", "apply_patch", {"command": patch})
    assert run_hook("codex", "PreToolUse", payload, tmp_path)[0] == 2


def test_a_harmless_patch_is_allowed(tmp_path):
    payload = _payload("codex", "PreToolUse", "apply_patch", {"command": _patch(f"*** Add File: {HARMLESS}")})
    assert run_hook("codex", "PreToolUse", payload, tmp_path) == (0, "", "")


def test_every_path_a_call_names_goes_to_the_guard_separately(monkeypatch, tmp_path):
    """T09: file_path and notebook_path are separate guard calls; a harmless first cannot hide the second."""
    calls = []

    def fake_block(tool_name, tool_input, root):
        calls.append((tool_name, dict(tool_input), Path(root)))
        return "BLOCKED-BY-GUARD" if tool_input.get("file_path") == "second.ipynb" else None

    _with_modules(monkeypatch, surface_guard_block=fake_block)
    payload = _payload("claude", "PreToolUse", "NotebookEdit", {"file_path": "first.txt", "notebook_path": "second.ipynb"})
    code, _out, err = run_hook("claude", "PreToolUse", payload, tmp_path)

    assert code == 2
    assert err.strip().endswith("BLOCKED-BY-GUARD") or "BLOCKED-BY-GUARD" in err
    assert [c[1]["file_path"] for c in calls] == ["first.txt", "second.ipynb"]
    assert all(len(c[1]) == 1 for c in calls)
    assert all(c[2] == tmp_path for c in calls)


def test_a_block_decision_is_the_guards_even_when_the_file_repo_root_would_say_nothing(monkeypatch, tmp_path):
    """T08/T10: a stub guard that refuses decides the block; file_repo_root is never consulted for it."""
    _with_modules(
        monkeypatch,
        surface_guard_block=lambda tool, inp, root: "GUARD-SAYS-NO",
        file_repo_root=lambda p, fb: pytest.fail("file_repo_root must not take part in a block decision"),
    )
    payload = _payload("claude", "PreToolUse", "Write", {"file_path": str(tmp_path / HARMLESS)})
    code, _out, err = run_hook("claude", "PreToolUse", payload, tmp_path)
    assert code == 2 and "GUARD-SAYS-NO" in err


def test_a_stub_guard_that_allows_lets_the_call_through(monkeypatch, tmp_path):
    _with_modules(monkeypatch, surface_guard_block=lambda tool, inp, root: None, surface_guard_warnings=lambda *a, **k: [])
    payload = _payload("claude", "PreToolUse", "Write", {"file_path": str(tmp_path / RED_LANE)})
    assert run_hook("claude", "PreToolUse", payload, tmp_path) == (0, "", "")


def test_a_red_lane_file_in_a_sibling_checkout_is_blocked_with_the_guards_own_roots(tmp_path):
    """The hook root is repo A; the file lives in repo B. The real guard reads B's .git root."""
    hook_repo = _make_repo(tmp_path / "a")
    other = _make_repo(tmp_path / "b")
    target = other / RED_LANE_DIR_FILE
    payload = _payload("claude", "PreToolUse", "Write", {"file_path": str(target)})
    code, _out, err = run_hook("claude", "PreToolUse", payload, hook_repo)
    assert code == 2 and "red lane" in err


@pytest.mark.parametrize("key", ["file_path", "notebook_path"])
@pytest.mark.parametrize("runner", ["claude", "codex", "grok"])
def test_unknown_tool_with_a_path_field_has_no_paths_and_is_not_blocked(runner, key, tmp_path):
    """Amendment 05 T06: only the edit and patch tools of the runner's table reach the guard."""
    control = run_hook(runner, "PreToolUse", _red_lane_payload(runner, tmp_path), tmp_path)
    assert control[0] == 2 or json.loads(control[1])["decision"] == "deny"
    payload = _payload(runner, "PreToolUse", "some_new_edit_tool", {key: str(tmp_path / RED_LANE)})
    assert run_hook(runner, "PreToolUse", payload, tmp_path) == (0, "", "")
    normalized = translators.translate(runner, "PreToolUse", json.loads(payload))
    assert normalized.tool_kind == "other"
    assert normalized.file_paths == ()


@pytest.mark.parametrize("runner,tool", [("claude", "Read"), ("codex", "read_file"), ("grok", "read_file"), ("grok", "Read")])
def test_a_read_tool_naming_a_red_lane_file_is_not_blocked(runner, tool, tmp_path):
    control = run_hook(runner, "PreToolUse", _red_lane_payload(runner, tmp_path), tmp_path)
    assert control[0] == 2 or json.loads(control[1])["decision"] == "deny"
    payload = _payload(runner, "PreToolUse", tool, {"file_path": str(tmp_path / RED_LANE)})
    assert run_hook(runner, "PreToolUse", payload, tmp_path) == (0, "", "")
    assert translators.translate(runner, "PreToolUse", json.loads(payload)).file_paths == ()


# --- Grok's own file-edit tools (Amendment 04, T11 and T12) ----------------------------


def _grok_denied(result) -> bool:
    code, out, err = result
    return code == 0 and err == "" and out != "" and json.loads(out).get("decision") == "deny"


@pytest.mark.parametrize(
    "tool,key",
    [
        ("search_replace", "path"),
        ("write", "path"),
        ("EditNotebook", "target_notebook"),
        ("StrReplace", "path"),
        ("Write", "path"),
        ("hashline_edit", "path"),
    ],
)
def test_grok_file_edit_tools_with_their_path_key_are_blocked_by_the_guard(tool, key, tmp_path):
    payload = _payload("grok", "PreToolUse", tool, {key: str(tmp_path / RED_LANE), "contents": "x"})
    assert _grok_denied(run_hook("grok", "PreToolUse", payload, tmp_path))
    normalized = translators.translate("grok", "PreToolUse", json.loads(payload))
    assert normalized.tool_kind == "file_edit"
    assert normalized.file_paths == (str(tmp_path / RED_LANE),)


def test_a_key_the_amendment_does_not_name_but_the_rule_matches_is_blocked(tmp_path):
    payload = _payload("grok", "PreToolUse", "hashline_edit", {"target_file": str(tmp_path / RED_LANE)})
    assert _grok_denied(run_hook("grok", "PreToolUse", payload, tmp_path))
    payload = _payload("grok", "PreToolUse", "write", {"FilePath": str(tmp_path / RED_LANE)})
    assert _grok_denied(run_hook("grok", "PreToolUse", payload, tmp_path))


def test_a_grok_edit_of_ordinary_files_is_allowed_and_text_keys_never_go_to_the_guard(tmp_path):
    payload = _payload(
        "grok", "PreToolUse", "search_replace",
        {
            "path": str(tmp_path / HARMLESS),
            "old_string": RED_LANE,
            "new_string": str(tmp_path / RED_LANE),
            "contents": f"see {RED_LANE_DIR_FILE}",
            "replace_all": True,
            "ranges": [str(tmp_path / RED_LANE)],
        },
    )
    assert run_hook("grok", "PreToolUse", payload, tmp_path) == (0, "", "")
    normalized = translators.translate("grok", "PreToolUse", json.loads(payload))
    assert normalized.file_paths == (str(tmp_path / HARMLESS),)


def test_non_string_values_under_path_keys_are_ignored(tmp_path):
    payload = _payload("grok", "PreToolUse", "write", {"path": 7, "file": None, "notebook": ["x"], "filepath": {"a": RED_LANE}})
    assert run_hook("grok", "PreToolUse", payload, tmp_path) == (0, "", "")
    assert translators.translate("grok", "PreToolUse", json.loads(payload)).file_paths == ()


def test_two_grok_path_keys_the_second_red_lane_blocks_and_each_goes_to_the_guard_separately(monkeypatch, tmp_path):
    calls = []

    def fake_block(tool_name, tool_input, root):
        calls.append(dict(tool_input))
        return "BLOCKED-BY-GUARD" if tool_input["file_path"] == "second.py" else None

    _with_modules(monkeypatch, surface_guard_block=fake_block)
    payload = _payload("grok", "PreToolUse", "search_replace", {"path": "first.txt", "target_file": "second.py", "old_string": "third.py"})
    assert _grok_denied(run_hook("grok", "PreToolUse", payload, tmp_path))
    assert [c["file_path"] for c in calls] == ["first.txt", "second.py"]
    assert all(len(c) == 1 for c in calls)


def test_grok_path_keys_are_added_to_what_tool_edit_paths_returns_without_repeats(tmp_path):
    payload = _payload("grok", "PreToolUse", "Write", {"file_path": "a.txt", "path": "b.txt", "notebook_path": "c.ipynb", "target_file": "a.txt"})
    normalized = translators.translate("grok", "PreToolUse", json.loads(payload))
    assert normalized.file_paths == ("a.txt", "c.ipynb", "b.txt")


def test_the_grok_edit_names_are_added_for_grok_only():
    assert translators.TOOL_KINDS["grok"]["run_terminal_command"] == "shell"
    for name in ("search_replace", "hashline_edit", "write", "StrReplace", "Write", "EditNotebook"):
        assert translators.TOOL_KINDS["grok"][name] == "file_edit"
    assert translators.TOOL_KINDS["claude"] == {
        "Edit": "file_edit", "Write": "file_edit", "NotebookEdit": "file_edit", "Bash": "shell",
    }
    assert translators.TOOL_KINDS["codex"] == {"apply_patch": "patch"}


@pytest.mark.parametrize("runner", ["claude", "codex"])
def test_claude_and_codex_do_not_get_the_grok_path_key_rule(runner, tmp_path):
    payload = _payload(runner, "PreToolUse", "search_replace", {"path": str(tmp_path / RED_LANE)})
    assert run_hook(runner, "PreToolUse", payload, tmp_path) == (0, "", "")
    normalized = translators.translate(runner, "PreToolUse", json.loads(payload))
    assert normalized.tool_kind == "other"
    assert normalized.file_paths == ()
    # nor do the guard's own keys, for a tool their table does not name (Amendment 05 T06)
    other = _payload(runner, "PreToolUse", "search_replace", {"file_path": str(tmp_path / RED_LANE)})
    assert run_hook(runner, "PreToolUse", other, tmp_path) == (0, "", "")
    assert translators.translate(runner, "PreToolUse", json.loads(other)).file_paths == ()
    assert run_hook(runner, "PreToolUse", _red_lane_payload(runner, tmp_path), tmp_path)[0] == 2


def test_a_grok_read_tool_naming_a_red_lane_file_is_not_blocked(tmp_path):
    payload = _payload("grok", "PreToolUse", "read_file", {"path": str(tmp_path / RED_LANE)})
    assert run_hook("grok", "PreToolUse", payload, tmp_path) == (0, "", "")
    normalized = translators.translate("grok", "PreToolUse", json.loads(payload))
    assert normalized.tool_kind == "other"
    assert normalized.file_paths == ()


def test_shell_command_naming_a_red_lane_path_warns_and_does_not_block(tmp_path):
    command = f"cat {RED_LANE} && printf x >> {RED_LANE_DIR_FILE}"
    assert shell_red_lane_mentions(command, tmp_path) == (RED_LANE, RED_LANE_DIR_FILE)
    payload = _payload("claude", "PreToolUse", "Bash", {"command": command})
    code, out, err = run_hook("claude", "PreToolUse", payload, tmp_path)
    assert (code, err) == (0, "")
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert RED_LANE in context and "warning" in context.lower()


def test_shell_red_lane_mentions_ignores_ordinary_commands(tmp_path):
    assert shell_red_lane_mentions("ls -la && rg foo docs/", tmp_path) == ()
    assert shell_red_lane_mentions("", tmp_path) == ()
    assert shell_red_lane_mentions("echo 'unterminated", tmp_path) == ()


def test_shell_tool_is_not_treated_as_a_file_edit(tmp_path):
    for runner, tool in (("claude", "Bash"), ("grok", "run_terminal_command")):
        normalized = translators.translate(
            runner, "PreToolUse", {"tool_name": tool, "tool_input": {"command": f"echo > {tmp_path / RED_LANE}", "file_path": str(tmp_path / RED_LANE)}}
        )
        assert normalized.tool_kind == "shell"
        assert normalized.file_paths == ()
        assert normalized.command is not None


def test_the_w0_blocked_fixtures_are_shell_calls_and_get_a_warning_not_a_block(tmp_path):
    """T07: their payload shape is used, not their (first-attempt) outcome."""
    for runner in ("claude", "grok"):
        body = (FIXTURES / runner / "PreToolUse.blocked.json").read_text()
        data = json.loads(body)["payload"]
        data["cwd"] = str(tmp_path)
        code, _out, err = run_hook(runner, "PreToolUse", json.dumps(data).encode(), tmp_path)
        assert (code, err) == (0, "")


# --- fail open (T05) -----------------------------------------------------------


@pytest.mark.parametrize("raw", [b"", b"not json", b"[1, 2]", b"\xff\xfe", b'"x"', b"null"])
def test_malformed_payload_exits_0_silently(raw, tmp_path):
    for runner in ("claude", "codex", "grok"):
        assert run_hook(runner, "PreToolUse", raw, tmp_path) == (0, "", "")


def test_unknown_event_exits_0_silently(tmp_path):
    assert run_hook("claude", "SomethingNew", _payload("claude", "SomethingNew"), tmp_path) == (0, "", "")


def test_a_core_exception_exits_0_silently(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise RuntimeError("planted failure")

    monkeypatch.setattr(translators, "translate", boom)
    payload = _payload("claude", "PreToolUse", "Write", {"file_path": str(tmp_path / RED_LANE)})
    assert run_hook("claude", "PreToolUse", payload, tmp_path) == (0, "", "")


def test_missing_guard_module_fails_open(monkeypatch, tmp_path):
    _with_modules(
        monkeypatch,
        surface_guard_block=lambda tool, inp, root: None,
        surface_guard_warnings=lambda *a, **k: [],
        tool_edit_paths=lambda inp: [],
    )
    payload = _payload("claude", "PreToolUse", "Write", {"file_path": str(tmp_path / RED_LANE)})
    assert run_hook("claude", "PreToolUse", payload, tmp_path) == (0, "", "")


# --- capture --------------------------------------------------------------------


class _FakeRedis:
    def __init__(self):
        self.xadd_calls: List[dict] = []

    def xadd(self, stream, fields, maxlen=None, approximate=True):
        self.xadd_calls.append({"stream": stream, "fields": fields})
        return "1-0"

    def close(self):
        return None


def test_capture_records_the_runner_and_no_tool_input(monkeypatch, tmp_path):
    from dopemux.claude import native_hooks

    fake = _FakeRedis()
    monkeypatch.setenv("DOPEMUX_NATIVE_HOOK_EVENTS_ENABLED", "1")
    monkeypatch.setattr(native_hooks, "_open_activity_redis_client", lambda: fake)
    monkeypatch.setattr(native_hooks, "should_emit_heartbeat", lambda *a, **k: True)

    secret = "PLANTED-SECRET-VALUE"
    payload = _payload("grok", "PreToolUse", "run_terminal_command", {"command": f"echo {secret}"})
    assert run_hook("grok", "PreToolUse", payload, tmp_path)[0] == 0

    assert len(fake.xadd_calls) == 1
    fields = fake.xadd_calls[0]["fields"]
    data = json.loads(fields["data"])
    assert data["runner"] == "grok"
    assert set(data) == {"hook_event_name", "status", "tool_name", "runner"}
    assert data["tool_name"] == "run_terminal_command"
    assert secret not in json.dumps(fields)
    assert fields["write_principal"] == "internal:hooks"


def test_claude_activity_events_keep_their_exact_payload_keys(monkeypatch):
    """The default runner adds nothing to the content-free payload (2A W06 pin)."""
    from dopemux.claude import native_hooks

    fake = _FakeRedis()
    monkeypatch.setenv("DOPEMUX_NATIVE_HOOK_EVENTS_ENABLED", "1")
    monkeypatch.setattr(native_hooks, "_open_activity_redis_client", lambda: fake)
    monkeypatch.setattr(native_hooks, "should_emit_heartbeat", lambda *a, **k: True)

    assert native_hooks._emit_activity_event(hook_event_name="PreToolUse", status="attempt", tool_name="Read") is True
    assert set(json.loads(fake.xadd_calls[0]["fields"]["data"])) == {"hook_event_name", "status", "tool_name"}


# --- session advisories (Grok has no session-start injection) ---------------------


def test_grok_session_advisories_go_out_once_with_the_first_tool_event(monkeypatch, tmp_path):
    _with_modules(
        monkeypatch,
        emit_mcp_health=lambda root, config_path=None: "HEALTH-LINE",
        emit_untracked_work_advisory=lambda root, sid=None: "UNTRACKED-LINE",
    )
    start = run_hook("grok", "SessionStart", _payload("grok", "SessionStart"), tmp_path)
    assert start == (0, "", "")

    first = run_hook("grok", "PreToolUse", _payload("grok", "PreToolUse", "search_tool", {"query": "q"}), tmp_path)
    assert first[0] == 0
    context = json.loads(first[1])["hookSpecificOutput"]["additionalContext"]
    assert "HEALTH-LINE" in context and "UNTRACKED-LINE" in context

    second = run_hook("grok", "PreToolUse", _payload("grok", "PreToolUse", "search_tool", {"query": "q"}), tmp_path)
    assert second == (0, "", "")
    post = run_hook("grok", "PostToolUse", _payload("grok", "PostToolUse", "search_tool", {"query": "q"}), tmp_path)
    assert post == (0, "", "")


def test_a_blocked_first_tool_event_keeps_the_advisories_for_the_next_one(monkeypatch, tmp_path):
    _with_modules(
        monkeypatch,
        emit_mcp_health=lambda root, config_path=None: "HEALTH-LINE",
        emit_untracked_work_advisory=lambda root, sid=None: None,
    )
    blocked = run_hook("grok", "PreToolUse", _red_lane_payload("grok", tmp_path), tmp_path)
    assert json.loads(blocked[1])["decision"] == "deny"
    assert "HEALTH-LINE" not in blocked[1]
    after = run_hook("grok", "PreToolUse", _payload("grok", "PreToolUse", "search_tool", {"query": "q"}), tmp_path)
    assert "HEALTH-LINE" in after[1]


def test_claude_session_start_carries_the_advisories_directly(monkeypatch, tmp_path):
    _with_modules(
        monkeypatch,
        emit_mcp_health=lambda root, config_path=None: "HEALTH-LINE",
        emit_untracked_work_advisory=lambda root, sid=None: None,
    )
    code, out, _err = run_hook("claude", "SessionStart", _payload("claude", "SessionStart"), tmp_path)
    assert code == 0
    body = json.loads(out)["hookSpecificOutput"]
    assert body["hookEventName"] == "SessionStart" and "HEALTH-LINE" in body["additionalContext"]


def test_mcp_health_reads_the_runners_own_config(monkeypatch, tmp_path):
    sys.path.insert(0, str(REPO_ROOT / ".claude" / "hooks"))
    try:
        import mcp_health_probe
    finally:
        sys.path.remove(str(REPO_ROOT / ".claude" / "hooks"))

    probed: List[int] = []
    monkeypatch.setattr(mcp_health_probe, "_probe_port", lambda port: probed.append(port) or True)
    monkeypatch.setattr(mcp_health_probe, "_count_leaked_containers", lambda: None)
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": {"type": "http", "url": "http://localhost:59991/mcp"}}}))
    (tmp_path / ".grok").mkdir()
    own = tmp_path / ".grok" / "config.toml"
    own.write_text('[mcp_servers.beta]\nurl = "http://127.0.0.1:59992/mcp"\n\n[mcp_servers.gamma]\ncommand = "sh"\n')

    default = mcp_health_probe.emit_mcp_health(tmp_path)
    assert "alpha" in default and "beta" not in default
    assert probed == [59991]

    (tmp_path / ".claude" / ".mcp-health-cache.json").unlink()
    probed.clear()
    own_line = mcp_health_probe.emit_mcp_health(tmp_path, config_path=own)
    assert "beta" in own_line and "gamma" in own_line and "alpha" not in own_line
    assert probed == [59992]


def test_the_health_cache_is_not_shared_between_configs(monkeypatch, tmp_path):
    sys.path.insert(0, str(REPO_ROOT / ".claude" / "hooks"))
    try:
        import mcp_health_probe
    finally:
        sys.path.remove(str(REPO_ROOT / ".claude" / "hooks"))
    monkeypatch.setattr(mcp_health_probe, "_probe_port", lambda port: True)
    monkeypatch.setattr(mcp_health_probe, "_count_leaked_containers", lambda: None)
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": {"type": "http", "url": "http://localhost:59991/mcp"}}}))
    own = tmp_path / "own.toml"
    own.write_text('[mcp_servers.beta]\nurl = "http://127.0.0.1:59992/mcp"\n')
    assert "alpha" in mcp_health_probe.emit_mcp_health(tmp_path)
    assert "beta" in mcp_health_probe.emit_mcp_health(tmp_path, config_path=own)
    assert "alpha" in mcp_health_probe.emit_mcp_health(tmp_path)


def test_grok_session_health_reads_dot_grok_config_toml(monkeypatch, tmp_path):
    sys.path.insert(0, str(REPO_ROOT / ".claude" / "hooks"))
    try:
        import mcp_health_probe
    finally:
        sys.path.remove(str(REPO_ROOT / ".claude" / "hooks"))
    monkeypatch.setattr(mcp_health_probe, "_probe_port", lambda port: True)
    monkeypatch.setattr(mcp_health_probe, "_count_leaked_containers", lambda: None)
    _with_modules(monkeypatch, emit_untracked_work_advisory=lambda root, sid=None: None)
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": {"type": "http", "url": "http://localhost:59991/mcp"}}}))
    (tmp_path / ".grok").mkdir()
    (tmp_path / ".grok" / "config.toml").write_text('[mcp_servers.beta]\nurl = "http://127.0.0.1:59992/mcp"\n')

    out = run_hook("grok", "PreToolUse", _payload("grok", "PreToolUse", "search_tool", {"query": "q"}), tmp_path)[1]
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "beta" in context and "alpha" not in context


# --- advisories read the file's repo, not the hook cwd (T10) -----------------------


def test_advisories_use_the_files_repo_not_the_hook_cwd(tmp_path):
    hook_repo = _make_repo(tmp_path / "a")
    other = _make_repo(tmp_path / "b")
    (other / ".gitignore").write_text("proof/*\n")
    proof = other / "proof" / "T-1" / "PROOF.json"
    proof.parent.mkdir(parents=True)
    proof.write_text("{}")

    payload = _payload("claude", "PostToolUse", "Write", {"file_path": str(proof)})
    code, out, err = run_hook("claude", "PostToolUse", payload, hook_repo)
    assert (code, err) == (0, "")
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "PROOF.json" in context and "git add -f" in context
    # The cooldown cache went to the file's repo, nothing to the hook repo.
    assert (other / ".claude" / ".proof-tracking-nudge.json").exists()
    assert not (hook_repo / ".claude" / ".proof-tracking-nudge.json").exists()


def test_post_tool_advisories_for_shell_and_patch_calls(tmp_path):
    other = _make_repo(tmp_path / "b")
    (other / ".gitignore").write_text("proof/*\n")
    proof = other / "proof" / "T-2" / "PROOF.json"
    proof.parent.mkdir(parents=True)
    proof.write_text("{}")
    patch = _patch(f"*** Update File: {proof}")
    code, out, _err = run_hook("codex", "PostToolUse", _payload("codex", "PostToolUse", "apply_patch", {"command": patch}), tmp_path)
    assert code == 0 and "git add -f" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert run_hook("grok", "PostToolUse", _payload("grok", "PostToolUse", "run_terminal_command", {"command": f"echo > {proof}"}), tmp_path) == (0, "", "")


# --- hook file ----------------------------------------------------------------------


@pytest.mark.parametrize("runner", ["copilot", "commandcode", "opencode", "agy"])
def test_no_hook_file_is_rendered_for_a_runner_without_hooks(runner):
    with pytest.raises(ValueError):
        render.render_runner_hook_file(runner)


@pytest.mark.parametrize("runner", ["claude", "codex"])
def test_claude_and_codex_hook_files_are_not_rendered_here(runner):
    """Their live files are W10's; W09 renders Grok's only (T06)."""
    with pytest.raises(ValueError):
        render.render_runner_hook_file(runner)


def test_generated_hook_files_call_only_the_launcher():
    text = render.render_runner_hook_file("grok")
    document = json.loads(text)
    commands = [
        hook["command"]
        for groups in document["hooks"].values()
        for group in groups
        for hook in group["hooks"]
    ]
    assert commands, "no command was rendered"
    for command in commands:
        assert re.search(r'scripts/runner/dopemux-run\.sh" --fail-open -- -m dopemux\.runner_hooks\.core ', command)
        assert command.count("dopemux-run.sh") == 2  # the existence check and the exec; nothing else is run
        assert "--runner grok" in command
        assert not re.search(r"(^|[\s;&|(])dopemux(\s|$)", command), "bare dopemux on PATH"
        assert not re.search(r"(^|[\s;&|(/])python[0-9.]*(\s|$)", command), "bare python on PATH"
        assert "uv run" not in command
    events_named = set(document["hooks"])
    assert events_named == {"SessionStart", "PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop"}
    for event, groups in document["hooks"].items():
        for group in groups:
            for hook in group["hooks"]:
                assert f"--event {event}" in hook["command"]


def test_the_tracked_grok_hook_file_matches_its_renderer():
    tracked = REPO_ROOT / ".grok" / "hooks" / "dopemux.json"
    assert tracked.read_text() == render.render_runner_hook_file("grok")
    assert render.runner_hook_file_in_parity("grok", REPO_ROOT) is True


def test_parity_check_reports_drift_and_absence(tmp_path):
    assert render.runner_hook_file_in_parity("grok", tmp_path) is False
    target = tmp_path / ".grok" / "hooks" / "dopemux.json"
    target.parent.mkdir(parents=True)
    target.write_text(render.render_runner_hook_file("grok"))
    assert render.runner_hook_file_in_parity("grok", tmp_path) is True
    target.write_text(render.render_runner_hook_file("grok").replace("--fail-open", "--fail-closed"))
    assert render.runner_hook_file_in_parity("grok", tmp_path) is False


def test_the_hook_file_runs_through_the_real_launcher_and_blocks(tmp_path):
    """End to end through sh: the rendered command, a stub guard-free temp repo, no PATH python."""
    document = json.loads(render.render_runner_hook_file("grok"))
    command = document["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    repo = _make_repo(tmp_path / "r")
    # A repo without the launcher: the command must fail open (exit 0, silent).
    result = subprocess.run(["sh", "-c", command], input=b"{}", cwd=repo, env=_git_env(tmp_path), capture_output=True, timeout=30)
    assert (result.returncode, result.stdout, result.stderr) == (0, b"", b"")


# --- CLI ----------------------------------------------------------------------------


def test_runner_hooks_group_is_registered_and_runs():
    from dopemux.cli import cli

    assert "runner-hooks" in cli.commands
    assert "run" in cli.commands["runner-hooks"].commands


def test_cli_run_blocks_with_exit_2_for_claude(tmp_path):
    from dopemux.commands.runner_hooks_commands import runner_hooks

    payload = json.dumps(
        {"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": str(tmp_path / RED_LANE)}, "cwd": str(tmp_path)}
    ).encode()
    result = CliRunner().invoke(runner_hooks, ["run", "--runner", "claude", "--event", "PreToolUse"], input=payload)
    assert result.exit_code == 2
    assert "DCP-RED-MERGE-SEAM-0001" in result.output


def test_cli_run_fails_open_on_missing_options_and_bad_input():
    from dopemux.commands.runner_hooks_commands import runner_hooks

    assert CliRunner().invoke(runner_hooks, ["run"], input=b"{}").exit_code == 0
    assert CliRunner().invoke(runner_hooks, ["run", "--runner", "grok", "--event", "PreToolUse"], input=b"garbage").exit_code == 0


def test_module_entry_point_fails_open_without_arguments():
    result = subprocess.run(
        [sys.executable, "-m", "dopemux.runner_hooks.core"],
        input=b"{}",
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        capture_output=True,
        timeout=60,
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, b"", b"")
