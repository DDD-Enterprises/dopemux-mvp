"""Change-breaker judge: every verdict, every never-BLOCK rule, and the sandbox."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest

from dopemux.breaker import (
    finder,
    judge,
    materialize,
    run_test,
    runner,
    score_against_fix,
)

from .helpers import ADD_TEST, CALC, commit, git, snapshot, write

SRC = Path(__file__).resolve().parents[3] / "src"
QUOTE = "greet() always returns a friendly greeting"
CALLER = {"cli.py": "from greet import greet\n\nprint(greet())\n"}
ENTRY = {"path": "cli.py", "text": "print(greet())"}


@pytest.fixture
def make(tmp_path):
    """Build a base tree, a head tree and a candidate test."""

    def _make(base: dict, head: dict, test: str):
        write(tmp_path / "base", base)
        write(tmp_path / "head", head)
        candidate = write(tmp_path, {"candidate_test.py": test}) / "candidate_test.py"
        return tmp_path / "base", tmp_path / "head", candidate

    return _make


def run(trees, claim=None, **kwargs):
    base, head, test = trees
    kwargs.setdefault("repeats", 2)
    return judge(base, head, test, claim or {"summary": "s"}, **kwargs)


def test_regression_blocks_and_leaves_trees_untouched(make):
    trees = make(
        {"src/calc.py": CALC}, {"src/calc.py": CALC.replace("a + b", "a - b")}, ADD_TEST
    )
    before = [snapshot(t) for t in trees[:2]]
    verdict = run(trees)
    assert (verdict.verdict, verdict.kind) == ("BLOCK", "regression")
    assert verdict.receipt.blocking_nodes == ["test_add"]
    assert not verdict.needs_reading
    assert [snapshot(t) for t in trees[:2]] == before


def test_no_break(make):
    verdict = run(make({"calc.py": CALC}, {"calc.py": CALC}, ADD_TEST))
    assert verdict.verdict == "NO_BREAK"


@pytest.mark.parametrize("source", ["pr", "path"])
def test_broken_promise_needs_a_real_quote(make, source):
    head = {"greet.py": '''
            def greet():
                """greet() always returns
                a friendly greeting."""
                return "go away"
        '''}
    test = """
        def test_greet():
            from greet import greet

            assert greet() == "hello"
    """
    trees = make({"other.py": ""}, {**head, **CALLER}, test)
    claim = {"summary": "s", "file": "greet.py", "quote": QUOTE, "quote_source": source}
    claim["entry"] = ENTRY
    verdict = run(trees, claim, pr_text=f"Adds it:\n{QUOTE}" if source == "pr" else "")
    assert (verdict.verdict, verdict.kind) == ("BLOCK", "broken_promise")
    assert verdict.needs_reading


@pytest.mark.parametrize(
    "claim",
    [
        {},
        {"quote": "too short", "quote_source": "pr"},
        {"quote": QUOTE.upper(), "quote_source": "pr"},
        {"quote": QUOTE, "quote_source": "path", "file": "../outside.md"},
        {"quote": "a string that is only ordinary code", "file": "greet.py"},
    ],
)
def test_bad_quote_is_only_a_note(make, tmp_path, claim):
    write(tmp_path, {"outside.md": QUOTE})
    head = {"greet.py": 'X = "a string that is only ordinary code"\n'}
    test = """
        def test_greet():
            import greet

            assert greet.X == 1
    """
    trees = make({"other.py": ""}, head, test)
    verdict = run(trees, {"summary": "s", **claim}, pr_text=f"{QUOTE} too short")
    assert (verdict.verdict, verdict.reason) == ("NOTE", "missing_quote")


@pytest.mark.parametrize(
    "entry",
    [
        None,
        {"path": "cli.py", "text": "print(farewell())"},
        {"path": "cli.py", "text": "greet"},
        {"path": "greet.py", "text": "def greet():"},
        {"path": "tests/test_cli.py", "text": "print(greet())"},
        {"path": "greet_test.py", "text": "print(greet())"},
        {"path": "../outside.py", "text": "print(greet())"},
    ],
)
def test_promise_without_a_real_caller_is_only_a_note(make, tmp_path, entry):
    write(tmp_path, {"outside.py": "print(greet())"})
    head = {"greet.py": "def greet():\n    return 1\n", **CALLER}
    head["tests/test_cli.py"] = head["greet_test.py"] = "print(greet())\n"
    test = "def test_greet():\n    import greet\n\n    assert greet.greet() == 2\n"
    claim = {"file": "greet.py", "quote": QUOTE, "quote_source": "pr", "entry": entry}
    verdict = run(make({"other.py": ""}, head, test), claim, pr_text=QUOTE)
    assert (verdict.verdict, verdict.reason) == ("NOTE", "no_entry_point")


def test_a_script_people_run_can_be_its_own_way_in(make):
    script = "def greet():\n    return 1\n\n\nif __name__ == '__main__':\n    greet()\n"
    test = "def test_greet():\n    import greet\n\n    assert greet.greet() == 2\n"
    entry = {"path": "greet.py", "text": "if __name__ == '__main__':"}
    claim = {"file": "greet.py", "quote": QUOTE, "quote_source": "pr", "entry": entry}
    verdict = run(
        make({"other.py": ""}, {"greet.py": script}, test), claim, pr_text=QUOTE
    )
    assert (verdict.verdict, verdict.kind) == ("BLOCK", "broken_promise")
    assert "base already" not in verdict.reason


def test_block_says_when_base_failed_the_same_way(make):
    code = {"greet.py": "def greet():\n    return 1\n", **CALLER}
    test = "import greet\n\ndef test_greet():\n    assert greet.greet() == 2\n"
    claim = {"file": "greet.py", "quote": QUOTE, "quote_source": "pr", "entry": ENTRY}
    verdict = run(make(code, code, test), claim, pr_text=QUOTE)
    assert verdict.verdict == "BLOCK"
    assert verdict.reason.endswith("base already failed the same way")


def test_quote_may_come_from_another_named_file(make):
    files = {"greet.py": "def greet():\n    return 1\n", "GUIDE.md": QUOTE, **CALLER}
    test = "def test_greet():\n    import greet\n\n    assert greet.greet() == 2\n"
    claim = {"file": "greet.py", "quote": QUOTE, "quote_source": "path", "entry": ENTRY}
    trees = make({"other.py": ""}, files, test)
    assert run(trees, claim).reason == "missing_quote"
    assert run(trees, {**claim, "quote_path": "GUIDE.md"}).verdict == "BLOCK"


@pytest.mark.parametrize(
    "load",
    [
        "runpy.run_path(str(TOOL))['add']",
        "_load().add",
    ],
)
def test_code_loaded_by_path_counts_as_project_code(make, load):
    test = f"""
        import importlib.util
        import runpy
        from pathlib import Path

        TOOL = Path.cwd() / "tool.py"

        def _load():
            spec = importlib.util.spec_from_file_location("tool_x", TOOL)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module

        def test_add():
            assert {load}(1, 2) == 3
    """
    good, bad = "def add(a, b):\n    return a + b\n", "def add(a, b):\n    return 0\n"
    verdict = run(make({"tool.py": good}, {"tool.py": bad}, test))
    assert (verdict.verdict, verdict.kind) == ("BLOCK", "regression")


def test_one_quote_cannot_carry_several_claims(make):
    head = {"greet.py": "def greet():\n    return 1\n", **CALLER}
    test = """
        import greet

        def test_one():
            assert greet.greet() == 2

        def test_two():
            assert greet.greet() > 5
    """
    claim = {"file": "greet.py", "quote": QUOTE, "quote_source": "pr", "entry": ENTRY}
    verdict = run(make({"other.py": ""}, head, test), claim, pr_text=QUOTE)
    assert (verdict.verdict, verdict.reason) == ("NOTE", "several_claims")


def test_flaky(make, tmp_path):
    counter = tmp_path / "counter"
    test = f"""
        from pathlib import Path
        from calc import add

        def test_add():
            path = Path({str(counter)!r})
            n = len(path.read_text()) if path.exists() else 0
            path.write_text("x" * (n + 1))
            assert n % 2 == 0
    """
    assert run(make({"calc.py": CALC}, {"calc.py": CALC}, test)).verdict == "FLAKY"


def test_different_signatures(make, tmp_path):
    counter = tmp_path / "counter"
    head = f"""
        from pathlib import Path

        def add(a, b):
            path = Path({str(counter)!r})
            if path.exists():
                raise KeyError("second")
            path.write_text("x")
            raise ValueError("first")
    """
    verdict = run(make({"calc.py": CALC}, {"calc.py": head}, ADD_TEST))
    assert (verdict.verdict, verdict.reason) == ("NOTE", "different_signatures")


@pytest.mark.parametrize(
    "head, reason",
    [
        ("def add(:\n", "head_error"),
        ("import time\ndef add(a, b):\n    time.sleep(60)\n", "timeout"),
        ("import not_a_real_pkg\n", "environment"),
        ("def add(a, b):\n    import not_a_real_pkg\n", "environment"),
        (
            "def add(a, b):\n    try:\n        import not_a_real_pkg\n"
            "    except ImportError as e:\n        raise RuntimeError('x') from e\n",
            "environment",
        ),
    ],
)
def test_suggestive_head_failures_are_notes(make, head, reason):
    verdict = run(make({"calc.py": CALC}, {"calc.py": head}, ADD_TEST), timeout=2)
    assert (verdict.verdict, verdict.reason) == ("NOTE", reason)


OLD_API = """
    class Box:
        size = 1

    def helper(value):
        return value
"""


@pytest.mark.parametrize(
    "body",
    [
        "from api import helper",
        "import api; api.helper(1)",
        "import api; api.Box().size",
        "import api; api.kept(1, 2)",
        "import api; monkeypatch.setattr(api, 'helper', None)",
    ],
)
def test_only_the_test_uses_the_old_interface(make, body):
    base = OLD_API + "\n    def kept(a, b):\n        return a\n"
    head = "class Box:\n    pass\n\ndef kept(a):\n    return a\n"
    test = f"def test_old(monkeypatch):\n    {body}\n"
    verdict = run(make({"api.py": base}, {"api.py": head}, test))
    assert (verdict.verdict, verdict.reason) == ("NOTE", "interface_changed")


@pytest.mark.parametrize("body", ["from api import helper", "import api; api.helper"])
def test_surviving_caller_of_a_removed_name_blocks(make, body):
    caller = f"def call():\n    {body}\n"
    test = "from caller import call\n\ndef test_call():\n    call()\n"
    trees = make(
        {"api.py": OLD_API, "caller.py": caller},
        {"api.py": "", "caller.py": caller},
        test,
    )
    assert run(trees).kind == "regression"


def test_returning_none_is_a_behaviour_change(make):
    test = "from api import name\n\ndef test_name():\n    name().upper()\n"
    trees = make(
        {"api.py": "def name():\n    return 'x'\n"},
        {"api.py": "def name():\n    return None\n"},
        test,
    )
    assert run(trees).kind == "regression"


def test_removed_project_module_is_not_environment(make):
    test = """
        def test_add():
            from pkg.calc import add

            assert add(2, 3) == 5
    """
    base = {"src/pkg/__init__.py": "", "src/pkg/calc.py": CALC}
    verdict = run(make(base, {"src/other.py": ""}, test))
    assert (verdict.verdict, verdict.reason) == ("NOTE", "interface_changed")


@pytest.mark.parametrize(
    "read",
    [
        "inspect.getsource(calc.add)",
        "Path(calc.__file__).read_text()",
        "open(Path(calc.__file__).with_name('ca' + 'lc.p' + 'y')).read()",
    ],
)
def test_source_text_assertion_never_blocks(make, read):
    test = f"""
        import inspect
        from pathlib import Path

        import calc

        def test_source():
            assert "a + b" in {read}
    """
    head = {"calc.py": CALC.replace("a + b", "b + a")}
    verdict = run(make({"calc.py": CALC}, head, test))
    assert (verdict.verdict, verdict.reason) == ("NOTE", "source_text_assertion")


def test_service_folder_does_not_hide_an_installed_package(make):
    base = {"services/shared/pytest_asyncio/__init__.py": "", "calc.py": CALC}
    test = """
        def test_installed():
            import calc
            import pytest_asyncio

            assert pytest_asyncio.fixture
    """
    assert run(make(base, base, test)).verdict == "NO_BREAK"


def test_service_modules_are_still_importable(make):
    base = {"services/box/box_app.py": "X = 1\n"}
    test = "import box_app\n\ndef test_x():\n    assert box_app.X == 1\n"
    assert run(make(base, base, test)).verdict == "NO_BREAK"


def test_same_import_failure_on_both_sides_is_environment(make):
    base = {"app.py": "def go():\n    import helper.gone\n", "helper/__init__.py": ""}
    test = "import app\n\ndef test_go():\n    app.go()\n"
    claim = {"summary": "s", "quote": QUOTE, "quote_source": "pr"}
    verdict = run(make(base, base, test), claim, pr_text=QUOTE)
    assert (verdict.verdict, verdict.reason) == ("NOTE", "environment")


def test_never_ran_project_code_never_blocks(make):
    test = """
        import os

        def test_fake():
            assert not os.path.exists("marker")
    """
    base = {"calc.py": CALC, "conftest.py": ""}
    verdict = run(make(base, {**base, "marker": ""}, test))
    assert (verdict.verdict, verdict.reason) == ("NOTE", "never_ran_project_code")


def test_env_is_scrubbed_and_network_recorded(make, monkeypatch):
    monkeypatch.setenv("BREAKER_SECRET", "hunter2")
    test = """
        import os

        def test_env():
            assert "BREAKER_SECRET" not in os.environ
            assert "BREAKER_OUT" not in os.environ
            assert os.environ["HOME"] != %r
    """ % os.environ.get("HOME", "")
    base, _, candidate = make({"a.py": ""}, {}, test)
    before = snapshot(base)
    (result,) = run_test(base, candidate, python=sys.executable, timeout=30, repeats=1)
    assert [n.outcome for n in result.nodes] == ["passed"]
    assert isinstance(result.isolated, bool)
    assert snapshot(base) == before


def test_timeout_kills_child_processes(make, tmp_path):
    beat = tmp_path / "beat"
    child = (
        "import time\nwhile True:\n"
        f" open({str(beat)!r}, 'a').write('x')\n time.sleep(.05)"
    )
    test = f"""
        import subprocess, sys, time

        def test_hang():
            subprocess.Popen([sys.executable, "-c", {child!r}])
            time.sleep(60)
    """
    base, _, candidate = make({"a.py": ""}, {}, test)
    (result,) = run_test(base, candidate, python=sys.executable, timeout=2, repeats=1)
    assert result.timed_out
    assert [(n.node, n.outcome) for n in result.nodes] == [("test_hang", "timeout")]
    size = beat.stat().st_size
    time.sleep(0.3)
    assert size > 0 and beat.stat().st_size == size


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    base = commit(path, {"calc.py": CALC, "proof/p.txt": "p", "docs/archive/a": "a"})
    head = commit(path, {"calc.py": CALC.replace("a + b", "a - b")})
    return path, base, head


def cli(*args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    return subprocess.run(
        [sys.executable, "-m", "dopemux.breaker", *args],
        capture_output=True,
        text=True,
        env=env,
    )


def test_materialize_exports_without_git_or_excludes(repo, tmp_path):
    path, base, _ = repo
    dest = materialize(path, base, tmp_path / "export")
    assert snapshot(dest) == ["calc.py", "docs"]


def test_cli_receipt_replays_and_scores(repo, tmp_path):
    path, base, head = repo
    write(tmp_path, {"t.py": ADD_TEST, "c.json": '{"summary": "s"}'})
    out = tmp_path / "receipt.json"
    status = git(path, "status", "--porcelain")
    done = cli(
        "judge", "--repo", str(path), "--base", base, "--head", head,
        "--test", str(tmp_path / "t.py"), "--claim", str(tmp_path / "c.json"),
        "--repeats", "2", "--out", str(out),
    )  # fmt: skip
    assert done.returncode == 10, done.stderr
    receipt = json.loads(out.read_text())
    assert (receipt["base_sha"], receipt["head_sha"]) == (base, head)
    assert out.read_text() == json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    assert git(path, "status", "--porcelain") == status

    replay = shlex.split(receipt["replay"])
    again = cli(*replay[replay.index("judge") :])
    assert again.returncode == 10, again.stderr
    assert json.loads(out.read_text())["verdict"] == receipt["verdict"]

    fixed = commit(path, {"calc.py": CALC})
    for sha, expected in ((fixed, "confirmed"), (head, "unconfirmed")):
        scored = cli("score", "--receipt", str(out), "--repo", str(path), "--fix", sha)
        assert scored.stdout.strip() == expected, scored.stderr
    tree = materialize(path, fixed, tmp_path / "fixed")
    assert score_against_fix(receipt, tree) == "confirmed"


@pytest.mark.parametrize(
    "extra", [["--python", "/no/such/python"], ["--test", "/no/such/test.py"]]
)
def test_cli_usage_and_environment_errors_exit_2(repo, tmp_path, extra):
    path, base, head = repo
    write(tmp_path, {"t.py": ADD_TEST, "c.json": '{"summary": "s"}'})
    done = cli(
        "judge", "--repo", str(path), "--base", base, "--head", head,
        "--test", str(tmp_path / "t.py"), "--claim", str(tmp_path / "c.json"), *extra,
    )  # fmt: skip
    assert done.returncode == 2, done.stdout + done.stderr


@pytest.mark.parametrize("name", ["job.yaml", "job.yml", "job.json", "job.toml"])
def test_a_promise_may_be_quoted_from_a_config_file(make, name):
    files = {"greet.py": "def greet():\n    return 1\n", name: QUOTE, **CALLER}
    test = "def test_greet():\n    import greet\n\n    assert greet.greet() == 2\n"
    claim = {"file": "greet.py", "quote": QUOTE, "quote_path": name, "entry": ENTRY}
    assert run(make({"other.py": ""}, files, test), claim).verdict == "BLOCK"


@pytest.mark.parametrize(
    "command",
    [
        '[sys.executable, "tool.py"]',
        '[sys.executable, str(Path.cwd() / "tool.py")]',
        '[sys.executable, "-m", "tool"]',
        '[sys.executable, "-m", "pkg.tool"]',
    ],
)
def test_running_project_code_as_a_command_counts(make, command):
    test = f"""
        import subprocess
        import sys
        from pathlib import Path

        def test_tool():
            done = subprocess.run({command}, capture_output=True, text=True)
            assert done.stdout.strip() == "5"
    """
    files = ("tool.py", "src/pkg/tool.py")
    base = {**dict.fromkeys(files, "print(5)\n"), "src/pkg/__init__.py": ""}
    head = {**base, **dict.fromkeys(files, "print(6)\n")}
    verdict = run(make(base, head, test))
    assert (verdict.verdict, verdict.kind) == ("BLOCK", "regression")


def test_running_only_outside_commands_is_not_running_project_code(make):
    test = """
        import os
        import subprocess
        import sys

        def test_outside():
            subprocess.run([sys.executable, "-m", "platform"], check=True)
            subprocess.run([sys.executable, "-c", "pass"], check=True)
            assert not os.path.exists("marker")
    """
    base = {"calc.py": CALC}
    verdict = run(make(base, {**base, "marker": ""}, test))
    assert (verdict.verdict, verdict.reason) == ("NOTE", "never_ran_project_code")


@pytest.mark.parametrize(
    "body, expected",
    [
        ("raise ValueError('seen ' + 'x' * turn())", ("BLOCK", "regression")),
        ("(one if turn() % 2 else two)()", ("NOTE", None)),
    ],
)
def test_only_a_differing_message_is_the_same_failure(make, tmp_path, body, expected):
    head = f"""
        from pathlib import Path

        def turn():
            path = Path({str(tmp_path / "counter")!r})
            with path.open("a") as handle:
                handle.write("x")
            return len(path.read_text())

        def one():
            raise ValueError("a")

        def two():
            raise ValueError("a")

        def add(a, b):
            {body}
    """
    verdict = run(make({"calc.py": CALC}, {"calc.py": head}, ADD_TEST))
    assert (verdict.verdict, verdict.kind) == expected


@pytest.mark.parametrize(
    "old, reason",
    [
        ("class Sms:\n    pass\n", "not_in_either_version"),
        ("class Sms:\n    def close(self):\n        return 0\n", "base_not_comparable"),
    ],
)
def test_a_missing_name_is_only_an_interface_change_if_it_worked(make, old, reason):
    test = "def test_sms():\n    from senders import Sms\n\n    assert Sms().close()\n"
    claim = {"file": "senders.py", "quote": QUOTE, "quote_source": "pr"}
    trees = make({"senders.py": old}, {"senders.py": "class Sms:\n    pass\n"}, test)
    verdict = run(trees, claim, pr_text=QUOTE)
    assert (verdict.verdict, verdict.reason) == ("NOTE", reason)


@pytest.fixture
def commands(tmp_path, monkeypatch):
    """An empty PATH to fill with fake commands."""
    (tmp_path / "bin").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    runner.network_block.cache_clear()

    def add(name, code):
        script = tmp_path / "bin" / name
        script.write_text(f"#!/bin/sh\nexit {code}\n")
        script.chmod(0o755)

    yield add
    runner.network_block.cache_clear()


def test_macos_sandbox_blocks_the_network_where_unshare_is_missing(commands):
    commands("sandbox-exec", 0)
    command = runner.network_block()
    assert command[0] == "sandbox-exec"
    assert "(deny network*)" in command[-1]


def test_a_network_block_that_does_not_work_is_not_used(commands):
    commands("unshare", 1)
    assert runner.network_block() == ()


def test_start_warns_when_tests_can_reach_the_network(tmp_path, monkeypatch):
    monkeypatch.setattr(finder, "network_block", lambda: ())
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    base = commit(repo, {"a.py": "x = 1\n"})
    head = commit(repo, {"a.py": "x = 2\n"})
    warnings = finder.start(repo, base, head, tmp_path / "work")
    assert any("network" in warning for warning in warnings)
