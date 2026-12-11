"""W10 (plan Task 10): golden outputs of the Claude Code and Codex hook entry points.

Two entries are compared with the same golden files: ``native_hooks.main()`` (the
legacy entry) and ``runner_hooks.core.run_hook`` (what the tracked hook files start).
One reply differs by design: the core sends a red-lane block reason on stderr (its
``BLOCK`` table), where the legacy entry writes JSON on stdout; exit 2 for both. The
golden file of that case belongs to the legacy entry and a separate test pins the
core's reply. The Codex ``apply_patch`` cases exist for the core only.

Every case feeds one hook payload to an entry point and compares the exit code and
stdout with a golden file under ``golden/``. The golden files were cut from the
unchanged ``native_hooks.py`` (Step 1) and are never rewritten: the cutter below only
creates a file that does not exist yet, and refuses to touch one that does.

Cases cover the 11 Claude Code events and the 10 Codex events, the Claude-only
workflow paths (limit deny, stop block) and the Amendment 05 T07 ``Read`` cases, each
with a control in the same setup that proves the guard or advisory is live.

Nothing here starts a runner, a container, Redis or the memory services: the health
probe, the orchestrator context, the sidecar reaper and the error capture are
replaced (as is the workflow PM probe), and the activity events are switched off. Project
paths and workflow timestamps are written as ``<PROJECT>`` and ``<STAMP>``.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import pytest

from dopemux.claude import native_hooks
from dopemux.runner_hooks import events, translators
from dopemux.runner_hooks.core import run_hook
from dopemux.workflow import WorkflowKernel

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
FIXTURES = HERE / "fixtures"
GOLDEN = HERE / "golden"
CUT_ENV = "RUNNER_MEMORY_2B_CUT_GOLDEN"

RED_LANE_FILE = "services/task-orchestrator/x.py"
PROOF_FILE = "proof/T-1/PROOF.json"
SESSION = "sess-golden"

CLAUDE_EVENTS = (
    "SessionStart", "SubagentStart", "UserPromptSubmit", "PreToolUse", "PermissionRequest",
    "PostToolUse", "PostToolUseFailure", "Stop", "SubagentStop", "PreCompact", "SessionEnd",
)
CODEX_EVENTS = (
    "SessionStart", "SubagentStart", "UserPromptSubmit", "PreToolUse", "PermissionRequest",
    "PostToolUse", "Stop", "SubagentStop", "PreCompact", "SessionEnd",
)


# --- entry points ------------------------------------------------------------------


def _run_native_hooks_main(runner: str, event: str, payload: Dict[str, Any], root: Path, monkeypatch) -> Tuple[int, str]:
    """The legacy entry: ``native_hooks.main()`` with the payload on stdin."""
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out):
        try:
            native_hooks.main()
        except SystemExit as stop:
            code = stop.code if isinstance(stop.code, int) else 0
    return code, out.getvalue()


def _run_core(runner: str, event: str, payload: Dict[str, Any], root: Path, monkeypatch) -> Tuple[int, str]:
    """The entry the tracked hook files start: the shared core."""
    code, out, _err = run_hook(runner, event, json.dumps(payload).encode(), root)
    return code, out


ENTRIES: Dict[str, Callable[..., Tuple[int, str]]] = {"native_hooks": _run_native_hooks_main, "core": _run_core}
BOTH = ("native_hooks", "core")


# --- cases -------------------------------------------------------------------------


@dataclass(frozen=True)
class Case:
    runner: str
    name: str
    event: str
    build: Callable[[Path], Dict[str, Any]]
    setup: Optional[Callable[[Path], None]] = None
    entries: Tuple[str, ...] = BOTH

    @property
    def id(self) -> str:
        return f"{self.runner}-{self.name}"

    @property
    def path(self) -> Path:
        return GOLDEN / self.runner / f"{self.name}.json"


def _substitute(value: Any, root: Path) -> Any:
    if isinstance(value, str):
        return value.replace("<PROJECT>", str(root))
    if isinstance(value, list):
        return [_substitute(v, root) for v in value]
    if isinstance(value, dict):
        return {k: _substitute(v, root) for k, v in value.items()}
    return value


def _from_fixture(runner: str, stem: str) -> Callable[[Path], Dict[str, Any]]:
    def build(root: Path) -> Dict[str, Any]:
        payload = json.loads((FIXTURES / runner / f"{stem}.json").read_text())["payload"]
        payload = _substitute(payload, root)
        payload["cwd"] = str(root)
        return payload

    return build


def _bare(event: str, **extra: Any) -> Callable[[Path], Dict[str, Any]]:
    def build(root: Path) -> Dict[str, Any]:
        return {"hook_event_name": event, "session_id": SESSION, "cwd": str(root), **extra}

    return build


def _tool(event: str, tool_name: str, tool_input: Dict[str, Any], **extra: Any) -> Callable[[Path], Dict[str, Any]]:
    def build(root: Path) -> Dict[str, Any]:
        resolved = {k: (str(root / v) if k in ("file_path", "notebook_path") else v) for k, v in tool_input.items()}
        return {
            "hook_event_name": event, "session_id": SESSION, "cwd": str(root),
            "tool_name": tool_name, "tool_input": resolved, **extra,
        }

    return build


def _write_proof(root: Path) -> None:
    """A gitignored proof file: a write to it earns the proof-tracking advisory."""
    (root / ".gitignore").write_text("proof/*\n")
    target = root / PROOF_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("{}")


def _active_workflow(max_iterations: int) -> Callable[[Path], None]:
    def setup(root: Path) -> None:
        WorkflowKernel(root).create_or_resume(
            workflow_id="wf-limit" if max_iterations == 0 else "wf-golden",
            instance_id="main",
            mode="internal",
            max_iterations=max_iterations,
            max_minutes=30,
            completion_token="DONE",
        )

    return setup


def _baseline_cases() -> List[Case]:
    cases: List[Case] = []
    claude_fixtures = ("SessionStart", "PreToolUse", "PreToolUse.mcp", "PreToolUse.edit", "PreToolUse.blocked",
                       "PostToolUse", "PostToolUse.mcp", "PostToolUse.edit", "Stop")
    for stem in claude_fixtures:
        cases.append(Case("claude", stem, stem.split(".")[0], _from_fixture("claude", stem)))
    cases += [
        Case("claude", "SubagentStart", "SubagentStart", _bare("SubagentStart", agent_type="general-purpose")),
        Case("claude", "UserPromptSubmit", "UserPromptSubmit", _bare("UserPromptSubmit", prompt="hello")),
        Case("claude", "PermissionRequest", "PermissionRequest", _tool("PermissionRequest", "Read", {"file_path": "docs/a.md"})),
        Case("claude", "PostToolUseFailure", "PostToolUseFailure", _tool("PostToolUseFailure", "Bash", {"command": "false"}, error="boom")),
        Case("claude", "SubagentStop", "SubagentStop", _bare("SubagentStop")),
        Case("claude", "PreCompact", "PreCompact", _bare("PreCompact")),
        Case("claude", "SessionEnd", "SessionEnd", _bare("SessionEnd", reason="other")),
    ]
    codex_fixtures = ("SessionStart", "PreToolUse.mcp", "PreToolUse.edit", "PreToolUse.blocked",
                      "PostToolUse", "PostToolUse.edit", "Stop")
    for stem in codex_fixtures:
        cases.append(Case("codex", stem, stem.split(".")[0], _from_fixture("codex", stem)))
    cases += [
        Case("codex", "SubagentStart", "SubagentStart", _bare("SubagentStart", agent_type="general-purpose")),
        Case("codex", "UserPromptSubmit", "UserPromptSubmit", _bare("UserPromptSubmit", prompt="hello")),
        Case("codex", "PermissionRequest", "PermissionRequest", _tool("PermissionRequest", "apply_patch", {"command": "*** Begin Patch\n*** End Patch"})),
        Case("codex", "SubagentStop", "SubagentStop", _bare("SubagentStop")),
        Case("codex", "PreCompact", "PreCompact", _bare("PreCompact")),
        Case("codex", "SessionEnd", "SessionEnd", _bare("SessionEnd", reason="other")),
    ]
    return cases


def _claude_path_cases() -> List[Case]:
    """Edit and Read of guarded paths, each Read with the matching edit as its control (T07)."""
    return [
        # Control: a red-lane edit is blocked (today's reply: JSON on stdout, exit 2).
        Case("claude", "PreToolUse.edit_red_lane", "PreToolUse", _tool("PreToolUse", "Write", {"file_path": RED_LANE_FILE, "content": "x"}),
             entries=("native_hooks",)),
        # T07: a Read of the same file is allowed and says nothing.
        Case("claude", "PreToolUse.read_red_lane", "PreToolUse", _tool("PreToolUse", "Read", {"file_path": RED_LANE_FILE})),
        # Control: an edit of a contract surface earns the warning ...
        Case("claude", "PreToolUse.edit_mcp_json", "PreToolUse", _tool("PreToolUse", "Edit", {"file_path": ".mcp.json", "old_string": "a", "new_string": "b"})),
        # T07: ... and a Read of it does not.
        Case("claude", "PreToolUse.read_mcp_json", "PreToolUse", _tool("PreToolUse", "Read", {"file_path": ".mcp.json"})),
        # Control: a write to a gitignored proof file earns the proof-tracking advisory ...
        Case("claude", "PostToolUse.write_proof", "PostToolUse", _tool("PostToolUse", "Write", {"file_path": PROOF_FILE, "content": "{}"}), _write_proof),
        # T07: ... and a Read of it does not.
        Case("claude", "PostToolUse.read_proof", "PostToolUse", _tool("PostToolUse", "Read", {"file_path": PROOF_FILE}), _write_proof),
    ]


def _workflow_cases() -> List[Case]:
    """Claude-only behaviour that stays in native_hooks.py: the active-workflow paths."""
    return [
        Case("claude", "workflow.SessionStart", "SessionStart", _bare("SessionStart", source="startup"), _active_workflow(5)),
        Case("claude", "workflow.PreToolUse_limit_deny", "PreToolUse", _tool("PreToolUse", "Read", {"file_path": "docs/a.md"}), _active_workflow(0)),
        Case("claude", "workflow.PreToolUse", "PreToolUse", _tool("PreToolUse", "Bash", {"command": "ls"}), _active_workflow(5)),
        Case("claude", "workflow.Stop_block", "Stop", _bare("Stop"), _active_workflow(5)),
        Case("codex", "workflow.Stop_block", "Stop", _bare("Stop"), _active_workflow(5)),
    ]


def _patch(*headers: str) -> Dict[str, Any]:
    return {"command": "*** Begin Patch\n" + "\n".join(headers) + "\n@@\n+x\n*** End Patch"}


def _codex_patch_cases() -> List[Case]:
    """New with the move (T02, plan rows C17 and C24): Codex ``apply_patch`` edits reach the guard."""
    core = ("core",)
    return [
        # Control: a patch to ordinary files is allowed in the same setup.
        Case("codex", "PreToolUse.apply_patch_harmless", "PreToolUse",
             _tool("PreToolUse", "apply_patch", _patch("*** Add File: docs/notes.md")), entries=core),
        Case("codex", "PreToolUse.apply_patch_red_lane", "PreToolUse",
             _tool("PreToolUse", "apply_patch", _patch(f"*** Update File: {RED_LANE_FILE}")), entries=core),
        Case("codex", "PreToolUse.apply_patch_move_into_red_lane", "PreToolUse",
             _tool("PreToolUse", "apply_patch", _patch("*** Update File: docs/a.md", f"*** Move to: {RED_LANE_FILE}")),
             entries=core),
        Case("codex", "PreToolUse.apply_patch_mcp_json", "PreToolUse",
             _tool("PreToolUse", "apply_patch", _patch("*** Update File: .mcp.json")), entries=core),
        Case("codex", "PostToolUse.apply_patch_proof", "PostToolUse",
             _tool("PostToolUse", "apply_patch", _patch(f"*** Update File: {PROOF_FILE}")), _write_proof, entries=core),
    ]


CASES: List[Case] = _baseline_cases() + _claude_path_cases() + _workflow_cases() + _codex_patch_cases()


# --- harness -----------------------------------------------------------------------


def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    env = {
        "HOME": str(path.parent), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    }
    subprocess.run(["git", "init", "-q"], cwd=path, env=env, check=True, capture_output=True)
    return path.resolve()


@pytest.fixture
def hook_root(tmp_path, monkeypatch) -> Path:
    """A fresh git repo as the project, and every outside effect of a hook call replaced."""
    root = _git_repo(tmp_path / "project")
    monkeypatch.setenv("DOPEMUX_NATIVE_HOOK_EVENTS_ENABLED", "0")
    monkeypatch.setenv("DOPEMUX_MCP_REAP", "0")
    monkeypatch.setenv("DOPEMUX_WORKSPACE_ROOT", str(root))
    monkeypatch.setenv("DOPEMUX_INSTANCE_ID", "main")
    monkeypatch.setenv("DISPATCH_DESK_HOME", str(tmp_path / "no-desk"))
    for name in ("DISPATCH_DESK_TASK", "CLAUDE_PROJECT_DIR", "CLAUDECODE", "GROK_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)

    # Replaced for both the legacy entry (module-level names) and the shared core (hook_modules).
    monkeypatch.setattr(native_hooks, "emit_mcp_health", lambda *_a, **_k: "HEALTH-LINE", raising=False)
    monkeypatch.setattr(native_hooks, "emit_untracked_work_advisory", lambda *_a, **_k: "UNTRACKED-LINE", raising=False)
    monkeypatch.setattr(native_hooks, "emit_session_context", lambda _root: "ORCH-CONTEXT")
    monkeypatch.setattr(native_hooks, "_best_effort_reap", lambda **_k: None)
    monkeypatch.setattr(native_hooks, "_emit_bounded_hook_error_capture", lambda **_k: None)
    patched = dataclasses.replace(
        events.hook_modules(),
        emit_mcp_health=lambda *_a, **_k: "HEALTH-LINE",
        emit_untracked_work_advisory=lambda *_a, **_k: "UNTRACKED-LINE",
    )
    monkeypatch.setattr(events, "hook_modules", lambda: patched)
    # The PM probe is an HTTP call to a local service; its answer must not depend on the machine.
    monkeypatch.setattr(
        WorkflowKernel,
        "probe_pm_authority",
        lambda _self: {"authority": "local-mirror", "reachable": False, "url": "http://pm.invalid"},
    )
    return root


def _normalize(text: str, root: Path) -> str:
    for spelling in sorted({str(root), str(root.resolve())}, key=len, reverse=True):
        text = text.replace(spelling, "<PROJECT>")
    # A workflow's directory name starts with the second it was created.
    return re.sub(r"(\.dopemux/workflows/)\d{8}-\d{6}-", r"\1<STAMP>-", text)


def _read_golden(case: Case) -> Dict[str, Any]:
    return json.loads(case.path.read_text())


def _cut_golden(case: Case, exit_code: int, stdout: str) -> None:
    """Create the golden file of ``case``. Never rewrites one that exists."""
    assert not case.path.exists(), f"{case.path} exists; golden files are never rewritten"
    case.path.parent.mkdir(parents=True, exist_ok=True)
    body = {"case": case.id, "event": case.event, "exit_code": exit_code, "runner": case.runner, "stdout": stdout}
    case.path.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n")


def _scenarios() -> List[Any]:
    out = []
    for case in CASES:
        for entry in case.entries:
            if entry in ENTRIES:
                out.append(pytest.param(case, entry, id=f"{case.id}-{entry}"))
    return out


@pytest.mark.parametrize("case,entry", _scenarios())
def test_entry_point_output_matches_the_golden_file(case, entry, hook_root, monkeypatch):
    if case.setup:
        case.setup(hook_root)
    payload = case.build(hook_root)
    code, stdout = ENTRIES[entry](case.runner, case.event, payload, hook_root, monkeypatch)
    stdout = _normalize(stdout, hook_root)

    if not case.path.exists():
        if os.environ.get(CUT_ENV) != "1" or entry != case.entries[0]:
            pytest.fail(f"golden file missing: {case.path.relative_to(HERE)}")
        _cut_golden(case, code, stdout)
        return

    golden = _read_golden(case)
    assert (code, stdout) == (golden["exit_code"], golden["stdout"])


def test_every_claude_and_codex_event_has_a_golden_case():
    for runner, expected in (("claude", CLAUDE_EVENTS), ("codex", CODEX_EVENTS)):
        covered = {c.event for c in CASES if c.runner == runner}
        assert covered == set(expected), (runner, covered ^ set(expected))


def test_golden_files_hold_no_home_path_or_user_name():
    text = "\n".join(p.read_text() for p in GOLDEN.rglob("*.json"))
    assert text, "no golden file found"
    for needle in (str(Path.home()), "/Users/", "/home/", "@"):
        assert needle not in text, needle


# --- the red-lane blocks ----------------------------------------------------------


def _case(case_id: str) -> Case:
    return next(c for c in CASES if c.id == case_id)


def _core_reply(case: Case, root: Path) -> Tuple[int, str, str]:
    if case.setup:
        case.setup(root)
    return run_hook(case.runner, case.event, json.dumps(case.build(root)).encode(), root)


def test_core_red_lane_block_carries_the_same_reason_on_stderr(hook_root):
    """Same decision and reason as the legacy golden file; only the channel differs."""
    case = _case("claude-PreToolUse.edit_red_lane")
    golden = _read_golden(case)
    code, out, err = _core_reply(case, hook_root)
    assert (code, out) == (golden["exit_code"], "")
    assert _normalize(err, hook_root).strip() == json.loads(golden["stdout"])["systemMessage"]


@pytest.mark.parametrize("case_id", ["codex-PreToolUse.apply_patch_red_lane", "codex-PreToolUse.apply_patch_move_into_red_lane"])
def test_codex_patch_into_the_red_lane_exits_2_with_the_guards_reason(case_id, hook_root):
    code, out, err = _core_reply(_case(case_id), hook_root)
    assert (code, out) == (2, "")
    assert "DCP-RED-MERGE-SEAM-0001" in err and RED_LANE_FILE in err


# --- only edit and patch tools carry paths (Amendment 05 T06) -----------------------


@pytest.mark.parametrize("runner", ["claude", "codex", "grok"])
@pytest.mark.parametrize("tool", ["Read", "NotebookRead", "read_file", "some_new_tool", "mcp__server__tool"])
def test_a_tool_that_is_no_edit_or_patch_gets_no_paths(runner, tool):
    payload = {"tool_name": tool, "tool_input": {"file_path": "a", "notebook_path": "b", "path": "c", "command": "d"}}
    assert translators.translate(runner, "PreToolUse", payload).file_paths == ()


# --- the tracked hook files and `runner-hooks install` (T04, T05) -----------------


TRACKED = {"claude": ".claude/settings.json", "codex": ".codex/hooks.json", "grok": ".grok/hooks/dopemux.json"}


def _tracked_hooks(runner: str) -> Dict[str, Any]:
    return json.loads((REPO_ROOT / TRACKED[runner]).read_text())["hooks"]


def _commands(hooks: Dict[str, Any]) -> List[Tuple[str, str]]:
    return [(event, hook["command"]) for event, groups in hooks.items() for group in groups for hook in group["hooks"]]


@pytest.mark.parametrize("runner,names", [("claude", CLAUDE_EVENTS), ("codex", CODEX_EVENTS)])
def test_every_tracked_hook_command_starts_the_core_through_the_launcher(runner, names):
    commands = _commands(_tracked_hooks(runner))
    assert sorted(event for event, _ in commands) == sorted(names)
    for event, command in commands:
        assert command.endswith(f"-m dopemux.runner_hooks.core --runner {runner} --event {event}")
        assert 'scripts/runner/dopemux-run.sh" --fail-open --' in command
        assert "native_hooks" not in command
        assert not re.search(r"(^|[\s;&|(])dopemux(\s|$)", command), "bare dopemux on PATH"
        assert not re.search(r"(^|[\s;&|(/])python[0-9.]*(\s|$)", command), "bare python on PATH"


def _cli(*args: str):
    from click.testing import CliRunner

    from dopemux.cli import cli

    return CliRunner().invoke(cli, list(args))


@pytest.mark.parametrize("runner", ["claude", "codex", "grok"])
def test_install_output_equals_the_tracked_hook_block(runner, monkeypatch):
    monkeypatch.chdir(REPO_ROOT)
    result = _cli("runner-hooks", "install", "--runner", runner)
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"hooks": _tracked_hooks(runner)}


@pytest.fixture
def install_repo(tmp_path, monkeypatch) -> Path:
    """A temp checkout (with a launcher) as cwd and a temp HOME: --apply can reach nothing else."""
    repo = _git_repo(tmp_path / "repo")
    launcher = repo / "scripts" / "runner" / "dopemux-run.sh"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("#!/bin/sh\n")
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: home))
    monkeypatch.chdir(repo)
    return repo


@pytest.mark.parametrize("runner", ["claude", "codex", "grok"])
def test_install_without_apply_writes_nothing(runner, install_repo):
    assert _cli("runner-hooks", "install", "--runner", runner).exit_code == 0
    assert _cli("runner-hooks", "install", "--runner", runner, "--global").exit_code == 0
    assert not (install_repo / TRACKED[runner]).exists()
    assert not (Path.home() / TRACKED[runner]).exists()


@pytest.mark.parametrize("runner", ["claude", "codex", "grok"])
def test_apply_over_the_tracked_file_changes_no_byte(runner, install_repo):
    target = install_repo / TRACKED[runner]
    target.parent.mkdir(parents=True)
    before = (REPO_ROOT / TRACKED[runner]).read_bytes()
    target.write_bytes(before)
    assert _cli("runner-hooks", "install", "--runner", runner, "--apply").exit_code == 0
    assert target.read_bytes() == before
    assert list(target.parent.iterdir()) == [target]


def test_apply_replaces_the_old_dispatcher_entry_and_keeps_everything_else(install_repo):
    target = install_repo / ".claude" / "settings.json"
    target.parent.mkdir()
    old = 'sh "${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/run_native_hooks.sh"'
    target.write_text(json.dumps({
        "model": "keep-me",
        "hooks": {
            "PreToolUse": [{"hooks": [{"type": "command", "command": old}]},
                           {"matcher": "Bash", "hooks": [{"type": "command", "command": "other-tool"}]}],
            "Notification": [{"hooks": [{"type": "command", "command": "mine"}]}],
        },
    }))
    assert _cli("runner-hooks", "install", "--runner", "claude", "--apply").exit_code == 0
    written = json.loads(target.read_text())
    assert written["model"] == "keep-me"
    commands = _commands(written["hooks"])
    assert not [c for _, c in commands if "run_native_hooks.sh" in c]
    assert ("PreToolUse", "other-tool") in commands and ("Notification", "mine") in commands
    ours = [event for event, command in commands if "dopemux.runner_hooks.core" in command]
    assert sorted(ours) == sorted(CLAUDE_EVENTS)
    assert written["hooks"]["SessionEnd"][0]["hooks"][0]["timeout"] == 60
    assert target.with_name("settings.json.bak").exists()
    again = target.read_bytes()
    assert _cli("runner-hooks", "install", "--runner", "claude", "--apply").exit_code == 0
    assert target.read_bytes() == again


@pytest.mark.parametrize("content", ["{not json", "[]", '{"hooks": []}', '{"hooks": {"PreToolUse": {}}}'])
def test_apply_refuses_a_file_it_cannot_merge_into(content, install_repo):
    target = install_repo / ".claude" / "settings.json"
    target.parent.mkdir()
    target.write_text(content)
    result = _cli("runner-hooks", "install", "--runner", "claude", "--apply")
    assert result.exit_code != 0
    assert target.read_text() == content


@pytest.mark.parametrize("runner", ["claude", "codex"])
def test_apply_in_a_checkout_without_the_launcher_names_this_interpreter(runner, install_repo):
    """A command that looks for a launcher that is not there would silently run no hook."""
    (install_repo / "scripts" / "runner" / "dopemux-run.sh").unlink()
    assert _cli("runner-hooks", "install", "--runner", runner, "--apply").exit_code == 0
    commands = _commands(json.loads((install_repo / TRACKED[runner]).read_text())["hooks"])
    assert commands
    for event, command in commands:
        assert command.startswith("PYTHONSAFEPATH=1 " + shlex.quote(sys.executable) + f" -m dopemux.runner_hooks.core --runner {runner} ")


def test_global_apply_writes_under_home_with_this_interpreter(install_repo):
    assert _cli("runner-hooks", "install", "--runner", "claude", "--global", "--apply").exit_code == 0
    commands = _commands(json.loads((Path.home() / ".claude" / "settings.json").read_text())["hooks"])
    assert sorted(event for event, _ in commands) == sorted(CLAUDE_EVENTS)
    for event, command in commands:
        assert command.startswith("PYTHONSAFEPATH=1 " + shlex.quote(sys.executable) + " -m dopemux.runner_hooks.core --runner claude ")
        assert command.endswith(f"--event {event}")
    assert not (install_repo / ".claude").exists()


def test_native_hooks_register_adds_no_second_set_beside_the_core_hooks(install_repo):
    target = install_repo / ".claude" / "settings.json"
    target.parent.mkdir()
    before = (REPO_ROOT / ".claude" / "settings.json").read_bytes()
    target.write_bytes(before)
    result = _cli("native-hooks", "register")
    assert result.exit_code == 0, result.output
    assert target.read_bytes() == before


# --- the tracked command, run as the runner runs it --------------------------------


def _interpreter_for_the_launcher() -> bool:
    common = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=REPO_ROOT, capture_output=True, text=True,
    ).stdout.strip()
    candidates = [REPO_ROOT / ".venv" / "bin" / "python"]
    if common:
        candidates.append(Path(common).parent / ".venv" / "bin" / "python")
    return any(os.access(c, os.X_OK) for c in candidates)


@pytest.mark.skipif(not _interpreter_for_the_launcher(), reason="no .venv for the launcher; its hooks fail open")
@pytest.mark.parametrize("runner,start", [("claude", "checkout"), ("claude", "elsewhere"), ("codex", "checkout")])
def test_the_tracked_pre_tool_command_blocks_a_red_lane_edit(runner, start, tmp_path):
    """Through sh and the launcher. Claude's command also finds the project from outside it."""
    project = _git_repo(tmp_path / "project")
    if runner == "claude":
        tool, tool_input = "Write", {"file_path": str(project / RED_LANE_FILE)}
    else:
        tool, tool_input = "apply_patch", _patch(f"*** Update File: {RED_LANE_FILE}")
    payload = {"hook_event_name": "PreToolUse", "cwd": str(project), "tool_name": tool, "tool_input": tool_input}
    command = dict(_commands(_tracked_hooks(runner)))["PreToolUse"]
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path),
        "DOPEMUX_NATIVE_HOOK_EVENTS_ENABLED": "0", "CLAUDE_PROJECT_DIR": str(REPO_ROOT),
    }
    result = subprocess.run(
        ["sh", "-c", command], input=json.dumps(payload).encode(), capture_output=True, timeout=60, env=env,
        cwd=REPO_ROOT if start == "checkout" else tmp_path,
    )
    assert result.returncode == 2, result.stderr.decode()
    assert b"DCP-RED-MERGE-SEAM-0001" in result.stderr and result.stdout == b""


# --- the shell warning, now on Claude Code and Codex too ---------------------------


def test_a_multi_line_quoted_shell_word_is_not_reported_as_a_red_lane_path(tmp_path):
    """The guard refuses any path holding a control character; a heredoc or a
    multi-line argument is not a path, and must not be echoed back as one."""
    script = 'python3 -c "import os\nprint(os.sep + \'docs/a.md\')"\nprintf \'%s\' \'one\ntwo/three\''
    assert translators.shell_red_lane_mentions(script, tmp_path) == ()
    # Control: a real red-lane word in the same command is still reported.
    assert translators.shell_red_lane_mentions(script + f" && cat {RED_LANE_FILE}", tmp_path) == (RED_LANE_FILE,)


# --- a folder named `dopemux` in the working directory must not shadow the package (Amendment 06) ---


def _shadow_dir(tmp_path: Path, name: str) -> Path:
    folder = tmp_path / name
    (folder / "dopemux").mkdir(parents=True)
    (folder / "dopemux" / "__init__.py").write_text("")
    return folder


def _hook_command_as_written(runner: str, kind: str) -> str:
    """The PreToolUse command as the tracked file or ``runner-hooks install`` writes it."""
    if kind == "pinned":
        from dopemux.cli import _runner_hook_command

        return _runner_hook_command(runner, "PreToolUse", True)
    return dict(_commands(_tracked_hooks(runner)))["PreToolUse"]  # grok's too: its file is tracked


def _red_lane_call(runner: str) -> Dict[str, Any]:
    target = str(REPO_ROOT / RED_LANE_FILE)
    if runner == "claude":
        tool, tool_input = "Write", {"file_path": target}
    elif runner == "codex":
        tool, tool_input = "apply_patch", _patch(f"*** Update File: {target}")
    else:
        tool, tool_input = "write", {"path": target}
    return {"hook_event_name": "PreToolUse", "cwd": str(REPO_ROOT), "tool_name": tool, "tool_input": tool_input}


def _run_hook_command(command: str, runner: str, cwd: Path, tmp_path: Path):
    """Run ``command`` from ``cwd``; git is pointed at this checkout so the launcher finds it from anywhere."""
    git_dir = subprocess.run(
        ["git", "rev-parse", "--absolute-git-dir"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path),
        "DOPEMUX_NATIVE_HOOK_EVENTS_ENABLED": "0", "DOPEMUX_MCP_REAP": "0",
        "CLAUDE_PROJECT_DIR": str(REPO_ROOT), "GIT_DIR": git_dir, "GIT_WORK_TREE": str(REPO_ROOT),
        "PYTHONPATH": str(REPO_ROOT / "src"),
    }
    return subprocess.run(
        ["sh", "-c", command], input=json.dumps(_red_lane_call(runner)).encode(),
        capture_output=True, timeout=120, env=env, cwd=cwd,
    )


def _assert_blocked(runner: str, result) -> None:
    if runner == "grok":
        assert result.returncode == 0, result.stderr.decode()
        assert json.loads(result.stdout)["decision"] == "deny"
    else:
        assert result.returncode == 2, (result.returncode, result.stderr.decode())
        assert b"DCP-RED-MERGE-SEAM-0001" in result.stderr and result.stdout == b""


@pytest.mark.skipif(not _interpreter_for_the_launcher(), reason="no .venv for the launcher; its hooks fail open")
@pytest.mark.parametrize("kind", ["tracked", "pinned"])
@pytest.mark.parametrize("runner", ["claude", "codex", "grok"])
def test_the_hook_command_still_blocks_when_the_cwd_holds_a_dopemux_folder(runner, kind, tmp_path):
    command = _hook_command_as_written(runner, kind)
    # Control: the same call from a clean directory is blocked, so a miss below is the shadowing.
    _assert_blocked(runner, _run_hook_command(command, runner, tmp_path, tmp_path))
    _assert_blocked(runner, _run_hook_command(command, runner, _shadow_dir(tmp_path, "shadowed"), tmp_path))
