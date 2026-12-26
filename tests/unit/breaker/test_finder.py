"""Bug finder commands: from a reviewer's suspicions to faults fixed or answered."""

from __future__ import annotations

import json
import shlex
import sys
import textwrap

import pytest

from dopemux.breaker import finder, score_against_fix
from dopemux.breaker.cli import main

from .helpers import ADD_TEST, CALC, commit, git, write

BROKEN = CALC.replace("a + b", "a - b")
CLAIM = {"summary": "add() subtracts", "file": "calc.py"}
CLAIM["entry"] = {"path": "app.py", "text": "print(add(1, 2))"}
QUOTE = "double() returns twice the number it is given"
ANSWER = "the old behaviour was the actual mistake"


@pytest.fixture
def repo(tmp_path):
    """``main`` works; the checked-out ``feature`` branch breaks ``add``."""
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    commit(path, {"calc.py": CALC, "app.py": "from calc import add\nprint(add(1, 2))"})
    git(path, "checkout", "-qb", "feature")
    commit(path, {"calc.py": BROKEN}, "Tidy the calculator")
    return path


@pytest.fixture
def box(tmp_path):
    return tmp_path / "box"


def run(command: str, box, *args) -> int:
    return main([command, "--dir", str(box), *map(str, args)])


def start(repo, box, *args) -> int:
    return run("start", box, "--repo", repo, "--base", "main", *args)


def suspect(box, name, test=ADD_TEST, claim=CLAIM):
    write(box / "suspects" / name, {"test.py": test, "claim.json": json.dumps(claim)})
    return box / "suspects" / name


def read(path) -> dict:
    return json.loads(path.read_text())


def fix_md(box) -> str:
    return (box / "FIX.md").read_text()


def contents(root) -> dict:
    return {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_from_suspicion_to_fixed(repo, box, capsys, monkeypatch):
    # Some machines, GitHub's among them, can't block the network and get a warning.
    monkeypatch.setattr(finder, "network_block", lambda: ("unshare",))
    assert start(repo, box) == 0
    head = git(repo, "rev-parse", "HEAD")
    assert read(box / "change.json") == {
        "schema_version": 1,
        "repo": str(repo),
        "base_sha": git(repo, "rev-parse", "main"),
        "head_sha": head,
    }
    assert (box / "PR.md").read_text().strip() == "Tidy the calculator"
    assert "a - b" in (box / "change.patch").read_text()
    assert (box / "base/calc.py").is_file() and (box / "head/calc.py").is_file()
    assert capsys.readouterr().err == ""

    folder = suspect(box, "subtracts")
    assert run("prove", box) == 10
    assert "subtracts: proven (worked before)" in capsys.readouterr().out
    receipt = read(folder / "receipt.json")
    text = fix_md(box)
    for part in ("add() subtracts", "calc.py", "app.py", "test.py", "AssertionE"):
        assert part in text
    assert receipt["replay"] in text and "recheck" in text and "answer" in text
    assert "old code failed" not in text

    # The replay command is complete: it runs as written.
    replay = shlex.split(receipt["replay"])
    assert main(replay[replay.index("judge") :]) == 10
    capsys.readouterr()
    assert run("status", box) == 10
    out = capsys.readouterr().out
    assert "tested 1, proven 1, fixed 0, answered 0, open 1" in out
    assert "- open: add() subtracts" in out and "checked at" not in out

    fixed = commit(repo, {"calc.py": CALC})
    assert run("recheck", box, "--head", "HEAD") == 0
    assert read(folder / "recheck.json") == {"head_sha": fixed, "result": "fixed"}
    assert "Nothing left to fix." in fix_md(box)
    capsys.readouterr()
    assert run("status", box) == 0
    out = capsys.readouterr().out
    assert "fixed 1, answered 0, open 0" in out and fixed[:9] in out

    assert run("recheck", box, "--head", head) == 10  # fixed ones are tested again


def test_base_is_the_merge_base(repo, box):
    fork = git(repo, "rev-parse", "main")
    git(repo, "checkout", "-q", "main")
    commit(repo, {"theirs.py": "X = 1\n"})
    git(repo, "checkout", "-q", "feature")
    assert start(repo, box) == 0
    assert read(box / "change.json")["base_sha"] == fork
    assert "theirs.py" not in (box / "change.patch").read_text()
    assert not (box / "base/theirs.py").exists()


def test_start_refuses(repo, box, tmp_path, capsys):
    before = contents(repo)
    assert start(repo, repo / "box") == 2
    assert not (repo / "box").exists()
    assert start(repo, box, "--head", "main") == 2  # nothing changed
    assert not box.exists()
    write(tmp_path, {"full/x": ""})
    assert start(repo, tmp_path / "full") == 2
    assert run("status", tmp_path / "full") == 2
    assert contents(repo) == before


def test_the_repository_is_never_written(repo, box, capsys):
    write(repo, {"notes.txt": "not committed"})
    status, before = git(repo, "status", "--porcelain"), contents(repo)
    assert start(repo, box) == 0
    assert capsys.readouterr().err.count("only committed work") == 1
    suspect(box, "subtracts")
    assert run("prove", box) == 10
    assert run("recheck", box, "--head", "HEAD") == 10
    assert run("answer", box, "--suspect", "subtracts", "--reason", ANSWER) == 0
    assert run("status", box) == 0
    assert contents(repo) == before
    assert git(repo, "status", "--porcelain") == status


def test_an_answer_closes_a_fault(repo, box, capsys):
    start(repo, box)
    folder = suspect(box, "subtracts")
    suspect(box, "fine", "def test_ok():\n    import app\n")
    assert run("prove", box) == 10

    def answer(name, reason):
        return run("answer", box, "--suspect", name, "--reason", reason)

    assert answer("subtracts", "   too short      " + " " * 30) == 2
    assert answer("fine", ANSWER) == 2  # not a proven fault
    assert answer("../subtracts", ANSWER) == 2
    assert not (folder / "answer.json").exists()
    assert answer("subtracts", ANSWER) == 0
    head = git(repo, "rev-parse", "HEAD")
    assert read(folder / "answer.json") == {"head_sha": head, "reason": ANSWER}
    assert "Nothing left to fix." in fix_md(box)

    commit(repo, {"other.py": ""})
    assert run("recheck", box, "--head", "HEAD") == 0  # the answer still stands
    assert read(folder / "recheck.json")["result"] == "still_broken"
    assert "subtracts: still_broken, answered" in capsys.readouterr().out
    assert run("status", box) == 0
    out = capsys.readouterr().out
    assert f"- answered: add() subtracts ({ANSWER})" in out
    assert "Not proven: 1. Invalid: 0." in out


def test_unused_code_is_proven_and_can_be_fixed(repo, box, tmp_path):
    wrong = "def double(n):\n    return n\n"
    commit(repo, {"extra.py": wrong})
    write(tmp_path, {"pr.md": QUOTE})
    start(repo, box, "--pr-text", tmp_path / "pr.md")
    assert (box / "PR.md").read_text() == QUOTE
    claim = {"summary": "double() does not", "file": "extra.py", "quote": QUOTE}
    test = """
        from extra import double

        def test_double():
            assert double(2) == 4, "````"
    """
    folder = suspect(box, "unused", test, claim)
    suspect(box, "subtracts")  # a regression is listed before unused code
    assert run("prove", box) == 10
    receipt = read(folder / "receipt.json")
    assert (receipt["verdict"], receipt["reason"]) == ("NOTE", "no_entry_point")
    assert receipt["blocking_nodes"] == ["test_double"]
    text = fix_md(box)
    assert text.index("add() subtracts") < text.index("double() does not")
    assert "nothing uses it yet" in text and "`````" in text

    commit(repo, {"extra.py": wrong.replace("return n", "return n * 2")})
    assert run("recheck", box, "--head", "HEAD") == 10
    assert read(folder / "recheck.json")["result"] == "fixed"
    assert score_against_fix(receipt, repo) == "unconfirmed"  # only BLOCK confirms


def test_an_invalid_suspect_does_not_stop_the_others(repo, box, capsys):
    start(repo, box)
    write(box / "suspects", {"broken/test.py": ADD_TEST, "broken/claim.json": "{"})
    write(box / "suspects", {"half/test.py": ADD_TEST})
    suspect(box, "list", claim=[1])
    suspect(box, "bad name")
    suspect(box, "subtracts")
    capsys.readouterr()
    assert run("prove", box) == 10
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 6 and lines[-1] == "Not proven: 4, see above."
    assert sum(": invalid: " in line for line in lines) == 4
    assert run("status", box) == 10
    assert "Not proven: 0. Invalid: 4." in capsys.readouterr().out


def test_recheck_runs_the_test_that_proved_it(repo, box):
    start(repo, box)
    folder = suspect(box, "subtracts")
    assert run("prove", box) == 10
    write(folder, {"test.py": "def test_add():\n    pass\n"})
    (folder / "claim.json").unlink()  # nor can a proven fault be deleted this way
    assert run("recheck", box, "--head", "HEAD") == 10
    assert read(folder / "recheck.json")["result"] == "still_broken"


def test_prove_judges_again_only_when_something_changed(repo, box):
    start(repo, box)
    folder = suspect(box, "subtracts")
    assert run("prove", box) == 10
    first = (folder / "receipt.json").stat().st_mtime_ns
    run("answer", box, "--suspect", "subtracts", "--reason", ANSWER)
    assert run("prove", box) == 0
    assert (folder / "receipt.json").stat().st_mtime_ns == first

    suspect(box, "subtracts", claim={**CLAIM, "summary": "another fault"})
    assert run("prove", box) == 10  # a new claim drops the old answer
    assert not (folder / "answer.json").exists()
    assert "another fault" in fix_md(box)


def test_each_fault_says_how_strong_it_is(repo, box, tmp_path, capsys):
    commit(repo, {"extra.py": "def double(n):\n    return n\n"})
    write(tmp_path, {"pr.md": QUOTE})
    start(repo, box, "--pr-text", tmp_path / "pr.md")
    test = "def test_double():\n    import extra\n\n    assert extra.double(2) == 4\n"
    claim = {"summary": "double() does not", "file": "extra.py", "quote": QUOTE}
    suspect(box, "unused", test, claim)
    write(repo, {"use.py": "print(1)\n"})
    suspect(box, "no-quote", test, {**claim, "quote": "nowhere to be found at all"})
    capsys.readouterr()
    assert run("prove", box) == 10
    out = capsys.readouterr().out
    assert "unused: proven (nothing uses it yet)" in out
    hint = out.split("no-quote: not proven (")[1].split(")")[0]
    assert hint.startswith("missing_quote: ") and "docstrings" in hint
    assert len(hint.split()) < 20

    promise = "read the quote first"
    text = fix_md(box)
    assert f'breaks this promise: "{QUOTE}"' in text and promise in text
    assert "- Reached through (says the reviewer): nothing uses it yet" in text

    suspect(box, "subtracts")
    assert run("prove", box) == 10
    text = fix_md(box)
    assert "- Evidence: worked before this change, fails now" in text
    assert "- Reached through (says the reviewer): app.py" in text
    capsys.readouterr()
    run("status", box)
    out = capsys.readouterr().out
    line = "Worked before and broke: 1. Rest on a promise as the reviewer reads it: 1."
    assert out.index("open 2.") < out.index(line) < out.index("- open")

    run("answer", box, "--suspect", "unused", "--reason", ANSWER)
    assert promise not in fix_md(box)


def test_status_lists_open_then_answered_then_fixed(repo, box, capsys):
    start(repo, box)
    for name in "abc":
        suspect(box, name, claim={**CLAIM, "summary": f"fault {name}"})
    run("prove", box)
    write(box / "suspects/a", {"recheck.json": '{"head_sha": "0", "result": "fixed"}'})
    run("answer", box, "--suspect", "b", "--reason", ANSWER)
    capsys.readouterr()
    run("status", box)
    lines = capsys.readouterr().out.splitlines()
    states = [line.split(":")[0] for line in lines if line.startswith("- ")]
    assert states == ["- open", "- answered", "- fixed"]


def test_prove_judges_again_when_the_settings_change(repo, box, tmp_path):
    start(repo, box)
    folder = suspect(box, "subtracts")
    other = write(tmp_path, {"py": f'#!/bin/sh\nexec {sys.executable} "$@"\n'}) / "py"
    other.chmod(0o755)
    run("prove", box)
    run("answer", box, "--suspect", "subtracts", "--reason", ANSWER)

    def judged_again(*args) -> bool:
        before = (folder / "receipt.json").stat().st_mtime_ns
        assert run("prove", box, *args) == 0  # the answer stands: same test
        return (folder / "receipt.json").stat().st_mtime_ns != before

    assert not judged_again()
    assert not judged_again("--timeout", "120")  # the default, spelled out
    assert judged_again("--timeout", "60")
    assert judged_again("--repeats", "3")
    assert judged_again("--python", other)
    assert judged_again()
    write(box, {"PR.md": "a new description"})
    assert judged_again()


def test_start_names_left_out_folders_that_the_change_touches(repo, box, capsys):
    commit(repo, {"reports/calc.py": CALC, "web/node_modules/x.js": "1"})
    assert start(repo, box) == 0
    err = capsys.readouterr().err
    assert "left out" in err and "reports, node_modules" in err
    assert "proof" not in err


def test_fix_md_points_to_the_test_and_shows_how_it_failed(repo, box):
    start(repo, box)
    fixture = "".join(f"SHARED_{n} = {n}\n" for n in range(40))
    folder = suspect(box, "subtracts", fixture + textwrap.dedent(ADD_TEST))
    run("prove", box)
    text = fix_md(box)
    assert str(folder / "test.py") in text and "SHARED_1" not in text
    failure = text.split("Failure:\n\n```\n")[1].split("\n```")[0].splitlines()
    assert 1 < len(failure) <= 12
    assert any("assert -1 == 5" in line for line in failure)
    assert read(folder / "receipt.json")["replay"] in text


def test_a_fault_keeps_its_heading_and_answer_exits_0(repo, box):
    start(repo, box)
    suspect(box, "first")
    suspect(box, "second")
    run("prove", box)
    assert "\n## second\n" in fix_md(box)
    assert run("answer", box, "--suspect", "first", "--reason", ANSWER) == 0
    assert "\n## second\n" in fix_md(box) and "## first" not in fix_md(box)
    assert run("status", box) == 10


def test_prove_with_no_suspects_is_an_error(repo, box, capsys):
    start(repo, box)
    assert run("prove", box) == 2
    assert f"no suspects in {box / 'suspects'}" in capsys.readouterr().err


def test_prove_closes_by_counting_what_it_did_not_prove(repo, box, capsys):
    start(repo, box)
    suspect(box, "fine", "def test_ok():\n    import app\n")
    capsys.readouterr()
    assert run("prove", box) == 0
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "Nothing left to fix. Not proven: 1, see above."


@pytest.mark.parametrize(
    "entry, why",
    [
        (None, None),
        ({"path": "use.py", "text": "double(123456)"}, "isn't in that file"),
        ({"path": "tests/t.py", "text": "print(double(1))"}, "is a test"),
        ({"path": "extra.py", "text": "def double(n):"}, "the changed file itself"),
        ({"path": "gone.py", "text": "print(double(1))"}, "no such file"),
    ],
)
def test_unused_code_says_why_the_entry_was_refused(repo, box, capsys, entry, why):
    caller = "from extra import double\nprint(double(1))\n"
    files = {"extra.py": "def double(n):\n    return n\n", "use.py": caller}
    commit(repo, {**files, "tests/t.py": caller})
    write(box.parent, {"pr.md": QUOTE})
    start(repo, box, "--pr-text", box.parent / "pr.md")
    test = "def test_double():\n    import extra\n\n    assert extra.double(2) == 4\n"
    claim = {"file": "extra.py", "quote": QUOTE, "entry": entry}
    suspect(box, "unused", test, claim)
    capsys.readouterr()
    run("prove", box)
    line = capsys.readouterr().out.splitlines()[0]
    if why:
        assert "nothing uses it yet: entry not accepted" in line and why in line
    else:
        assert line == "unused: proven (nothing uses it yet)"


@pytest.mark.parametrize(
    "test",
    [
        "from calk_wrong import add\n\ndef test_add():\n    add(1, 2)\n",
        "def test_add():\n    from calk_wrong import add\n",
        "def test_add():\n    from calc import calk_wrong\n",
        "from calc import calk_wrong\n\ndef test_add():\n    pass\n",
    ],
)
def test_an_import_that_fails_in_both_versions_is_shown(repo, box, capsys, test):
    start(repo, box)
    suspect(box, "typo", test)
    capsys.readouterr()
    run("prove", box)
    line = capsys.readouterr().out.splitlines()[0]
    assert line.startswith("typo: not proven (") and "calk_wrong" in line
    assert len(line.split("): ", 1)[1]) < 100


def test_a_missing_quote_says_what_does_not_count(repo, box, capsys):
    start(repo, box)
    claim = {"file": "calc.py", "quote": "nowhere to be found at all"}
    suspect(box, "s", "def test_s():\n    import calc\n\n    assert 0, calc\n", claim)
    capsys.readouterr()
    run("prove", box)
    hint = capsys.readouterr().out.split("not proven (")[1].split(")")[0]
    assert "comments and plain strings don't count" in hint and len(hint.split()) < 20
