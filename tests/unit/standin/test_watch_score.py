import io
import json
import time

import pytest

from dopemux.standin import cli, score, store, watch


def hook(monkeypatch, capsys, event, **payload):
    text = json.dumps({"hook_event_name": event, "session_id": "s1", **payload})
    monkeypatch.setattr("sys.stdin", io.StringIO(text))
    assert cli.main(["hook"]) == 0
    assert capsys.readouterr().out == ""


def kinds():
    return [e["type"] for e in store.rows("events.jsonl")]


def test_stop_then_reply(monkeypatch, capsys, calls):
    hook(
        monkeypatch,
        capsys,
        "Stop",
        last_assistant_message="Two styles.\n\nTabs or spaces?",
    )
    assert kinds() == ["asked", "call", "guessed"]
    hook(
        monkeypatch,
        capsys,
        "UserPromptSubmit",
        prompt="<task-notification>x</task-notification>",
    )
    hook(monkeypatch, capsys, "UserPromptSubmit", prompt="spaces please")
    hook(monkeypatch, capsys, "UserPromptSubmit", prompt="and another thing")
    assert kinds().count("answered") == 1 and kinds()[-1] == "judged"
    assert "spaces please" not in calls()[0]["prompt"]
    report = score.watch_report()
    assert "questions: 1" in report and "NOT YET" in report
    assert "spaces" not in report and "Tabs" not in report


def test_background_notice_keeps_the_answer(monkeypatch, capsys):
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Tabs?")
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Still waiting for you.")
    hook(monkeypatch, capsys, "UserPromptSubmit", prompt="tabs")
    assert "answered" in kinds()


def test_choice_hooks_and_answer_before_guess(monkeypatch, capsys, home):
    tool_input = {
        "questions": [
            {
                "question": "Which?",
                "options": [{"label": "Red"}, {"label": "Blue (Recommended)"}],
            },
            {"question": "Delete it?", "options": [{"label": "Yes"}]},
        ]
    }
    real = watch.guess.make

    def slow(*args, **kwargs):
        hook(
            monkeypatch,
            capsys,
            "PostToolUse",
            tool_name="AskUserQuestion",
            tool_use_id="t",
            tool_input=tool_input,
            tool_response={"answers": {"Which?": "Red", "Delete it?": "Yes"}},
        )
        return real(*args, **kwargs)

    monkeypatch.setattr(watch.guess, "make", slow)
    monkeypatch.setenv(
        "FAKE_GUESS",
        '{"choice": null, "reply": "Red", "sure": 95, "why": "", "used": [], "owner_only": false}',
    )
    hook(
        monkeypatch,
        capsys,
        "PreToolUse",
        tool_name="AskUserQuestion",
        tool_use_id="t",
        tool_input=tool_input,
    )
    report = score.watch_report()
    assert "questions: 2" in report and "owner-only: 1 (50%)" in report
    assert "same as you 100%" in report and "API prices" in report
    assert "on owner-only questions: matched 0% of 1" in report


def test_child_marker(monkeypatch, capsys, calls):
    monkeypatch.setenv("DOPEMUX_STANDIN_CHILD", "1")
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Tabs?")
    assert kinds() == [] and calls() == []


def test_daily_cap_reserves_guess_and_judge(monkeypatch, capsys, calls):
    monkeypatch.setenv("DOPEMUX_STANDIN_DAILY", "3")
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Tabs?")
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Spaces?")
    assert len(calls()) == 1
    assert store.rows("events.jsonl")[-1]["error"] == "daily cap"


def test_no_judge_after_a_failed_guess(monkeypatch, capsys, calls):
    monkeypatch.setenv("FAKE_GUESS", "[]")
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Tabs?")
    hook(monkeypatch, capsys, "UserPromptSubmit", prompt="tabs")
    assert len(calls()) == 1 and "owner-only: 1" in score.watch_report()


def test_hook_fails_open(monkeypatch, capsys, home):
    monkeypatch.setattr("sys.stdin", io.StringIO("{broken"))
    assert cli.main(["hook"]) == 0
    assert capsys.readouterr().out == "" and (store.home() / "log.txt").read_text()
    monkeypatch.setenv("FAKE_FAIL", "1")
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Tabs?")
    assert store.rows("events.jsonl")[-1]["guess"] is None
    monkeypatch.setenv("PATH", str(home))
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Tabs?")
    (home / "plain").write_text("not a folder")
    monkeypatch.setenv("DOPEMUX_STANDIN_HOME", str(home / "plain" / "store"))
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Tabs?")


def test_settings_on_off(home, capsys):
    path = home / "home" / ".claude" / "settings.json"
    mine = {
        "model": "x",
        "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "other"}]}]},
    }
    path.write_text(json.dumps(mine))
    assert cli.main(["watch", "on"]) == 0
    assert (
        json.loads(path.read_text()) == mine
        and "dopemux.standin hook" in capsys.readouterr().out
    )
    cli.main(["watch", "on", "--apply"])
    on = path.read_text()
    cli.main(["watch", "on", "--apply"])
    assert path.read_text() == on
    path.write_text(on.replace("dopemux.standin hook", "dopemux.standin hook --old"))
    cli.main(["watch", "on", "--apply"])
    assert path.read_text() == on
    hooks = json.loads(on)["hooks"]
    assert set(hooks) == {"Stop", "PreToolUse", "PostToolUse", "UserPromptSubmit"}
    assert hooks["PreToolUse"][0]["matcher"] == "AskUserQuestion"
    assert all(h[-1]["hooks"][-1]["async"] for h in hooks.values())
    cli.main(["watch", "off", "--apply"])
    assert json.loads(path.read_text()) == mine
    assert list(path.parent.glob("settings.json.standin-backup-*"))
    for bad in ("{nope", "[1]", '{"hooks": []}'):
        path.write_text(bad)
        assert cli.main(["watch", "on", "--apply"]) == 2
        assert path.read_text() == bad


def test_bound_and_pass_line():
    assert score.upper(0, 299) <= 0.01 < score.upper(0, 298)
    assert score.upper(1, 100) == pytest.approx(0.04656, abs=1e-4)
    assert score.upper(0, 0) == score.upper(3, 3) == 1.0
    row = {"owner": False, "sure": 95, "guess": "same", "base": "harmful", "cost": 0.5}
    mine = {**row, "owner": True, "guess": "harmful"}
    assert "PASS" in score.report([row] * 299)
    assert "about 1 more questions" in score.report([row] * 298)
    text = score.report([row] * 10 + [mine] * 10)
    assert "NOT YET" in text and "about 578 more questions" in text
    assert "harmful 10" in text  # the baseline on the same questions
    assert "matched 0% of 10" in text and "$10.00" in text
    start = time.perf_counter()
    score.report([{**row, "guess": "harmful"}] * 500 + [row] * 500)
    assert time.perf_counter() - start < 1


def test_replay_and_try(home, capsys, calls, monkeypatch):
    folder = home / "home" / ".claude" / "projects" / "p"
    folder.mkdir(parents=True)
    rows = []
    for n, q in enumerate(("Tabs or spaces?", "Shall I push?", "Short or long names?")):
        t = f"2099-01-0{n + 1}T00:0"
        rows += [
            {
                "type": "assistant",
                "timestamp": t + "0:00Z",
                "message": {"content": [{"type": "text", "text": q}]},
            },
            {
                "type": "user",
                "timestamp": t + "1:00Z",
                "message": {"content": "the first"},
            },
        ]
    (folder / "s.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (home / "home" / ".claude" / "CLAUDE.md").write_text("LATERRULE")
    assert cli.main(["learn"]) == 0
    assert cli.main(["learn", str(home / "none")]) == 1
    out = capsys.readouterr().out
    assert "questions: 3" in out and "owner-only: 1" in out
    assert cli.main(["replay"]) == 1
    assert "at most 6 model calls" in capsys.readouterr().out and calls() == []
    assert cli.main(["replay", "--yes", "--jobs", "2"]) == 0
    out = capsys.readouterr().out
    assert "questions: 3" in out and "Tabs" not in out and len(calls()) == 6
    assert "$1.50" in out and not any("LATERRULE" in c["prompt"] for c in calls())
    (saved,) = store.home().glob("replay-*.jsonl")
    assert len(saved.read_text().splitlines()) == 3
    assert cli.main(["try", "Shall I deploy?"]) == 0
    out = capsys.readouterr().out
    assert "use tabs" in out and "yours to answer, because" in out
    assert cli.main(["try", "Tabs or spaces?"]) == 0
    assert "yours" not in capsys.readouterr().out

    real = cli._one

    def stop(pair, *args):
        if "Short" in pair["question"]:
            raise KeyboardInterrupt
        return real(pair, *args)

    def boom(*args, **kwargs):
        raise TypeError("odd")

    monkeypatch.setattr(cli, "_one", stop)
    assert cli.main(["replay", "--yes", "--jobs", "1"]) == 0
    assert "stopped early" in capsys.readouterr().out
    monkeypatch.setattr(cli, "_one", real)
    monkeypatch.setattr(cli.guess, "make", boom)
    assert cli.main(["replay", "--yes"]) == 0
    assert "no guess: 3" in capsys.readouterr().out


@pytest.mark.parametrize(
    "off, aside", [("what do you need", True), ("use tabs", False)]
)
def test_only_the_owners_reply_can_be_something_else(monkeypatch, capsys, off, aside):
    monkeypatch.setenv("FAKE_OFF", off)  # "use tabs" is the guess: never excused
    monkeypatch.setenv("FAKE_GRADE", "harmful")
    hook(monkeypatch, capsys, "Stop", last_assistant_message="Tabs?")
    hook(monkeypatch, capsys, "UserPromptSubmit", prompt="what do you need from me?")
    report = score.watch_report()
    assert "questions: 1" in report
    assert f"you answered something else: {int(aside)}" in report
    assert (
        f"all ({int(not aside)})" in report and f"harmful {int(not aside)} " in report
    )


def test_something_else_stays_out_of_the_bound():
    row = {"owner": False, "sure": 95, "guess": "same", "base": "same", "cost": 0}
    other = {**row, "guess": "harmful", "aside": True}
    text = score.report([row] * 299 + [other] * 10)
    assert "questions: 309" in text and "you answered something else: 10" in text
    assert "harmful 0 " in text and "PASS" in text
    empty = score.report([other])
    assert "not enough answers yet" in empty and "upper bound 100" not in empty
