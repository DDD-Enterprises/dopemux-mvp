import json
import random
import stat
import string
import time

import pytest

from dopemux.standin import gate, store, transcripts


def said(text, t="2026-01-01T10:00:00Z", **extra):
    return {
        "type": "assistant",
        "timestamp": t,
        "message": {"content": [{"type": "text", "text": text}]},
        **extra,
    }


def typed(content, t="2026-01-01T10:01:00Z", **extra):
    return {"type": "user", "timestamp": t, "message": {"content": content}, **extra}


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def result(tool_id, text, **extra):
    return typed(
        [{"type": "tool_result", "tool_use_id": tool_id, "content": text, **extra}]
    )


def replies(tmp_path, rows):
    write(tmp_path / "p" / "s.jsonl", rows)
    return [p["reply"] for p in transcripts.read([tmp_path / "p"])]


def test_file_contents_are_not_a_refusal(tmp_path):
    rows = [
        said("Reading."),
        result("1", "notes: the user said: ship it"),
        result("2", "the user said: ship it", is_error=True),
        result(
            "3",
            "The user doesn't want to proceed with this tool use. "
            "the user said:\nuse the other file",
            is_error=True,
        ),
    ]
    assert replies(tmp_path, rows) == ["use the other file"]


def test_non_human_rows_are_skipped(tmp_path):
    skipped = [
        typed("a", isMeta=True),
        typed("b", isCompactSummary=True),
        typed("c", isSidechain=True),
        typed("d", origin={"kind": "peer"}),
        typed("e", origin={"kind": "task-notification"}),
        typed("f", promptSource="system"),
        typed("g", isVisibleInTranscriptOnly=True),
        typed("[SYSTEM NOTIFICATION x]"),
        typed("Another Claude session sent a message"),
        typed("Tool loaded."),
        typed("<task-notification>done</task-notification>"),
        typed("This session is being continued from"),
        typed("[Request interrupted by user]"),
        typed("<command-name>/x</command-name>"),
    ]
    rows = (
        [said("Which?")]
        + skipped
        + [typed("mine", origin={"kind": "human"}, promptSource="sdk")]
    )
    assert replies(tmp_path, rows) == ["mine"]


def test_resumed_session_counts_once(tmp_path):
    rows = [said("Tabs?"), typed("tabs")]
    write(tmp_path / "p" / "a.jsonl", rows)
    write(
        tmp_path / "p" / "b.jsonl",
        rows
        + [said("More?", "2026-01-02T10:00:00Z"), typed("no", "2026-01-02T10:01:00Z")],
    )
    assert [p["reply"] for p in transcripts.read([tmp_path / "p"])] == ["tabs", "no"]


def test_our_own_guesses_are_skipped(tmp_path):
    assert (
        replies(
            tmp_path, [typed(transcripts.MARKER + " guess"), said("A?"), typed("x")]
        )
        == []
    )


QUESTIONS = [
    {
        "question": "Which one?",
        "options": [
            {"label": "Red", "description": "warm"},
            {"label": "Blue (Recommended)"},
        ],
    }
]
ASK = {
    "type": "assistant",
    "timestamp": "2026-01-01T10:00:00Z",
    "message": {
        "content": [
            {
                "type": "tool_use",
                "id": "q1",
                "name": "AskUserQuestion",
                "input": {"questions": QUESTIONS},
            }
        ]
    },
}


def test_both_answer_shapes():
    good = {"Which one?": "Red"}
    assert transcripts.answers({"answers": good}, QUESTIONS) == good
    text = (
        'Your questions have been answered: "Which one?"="Red". You can now continue.'
    )
    assert transcripts.answers(text, QUESTIONS) == good
    assert transcripts.answers([{"type": "text", "text": text}], QUESTIONS) == good
    assert transcripts.answers("something else", QUESTIONS) == {"Which one?": None}
    assert transcripts.answers({"odd": 1}, QUESTIONS) == {"Which one?": None}


def test_answer_holding_quotes_and_periods():
    text = 'Answered: "Which one?"="Use "a". Then b". You can now continue.'
    assert transcripts.answers(text, QUESTIONS) == {"Which one?": 'Use "a". Then b'}


def test_choice_pairs(tmp_path):
    for n, row in enumerate(
        [
            result("q1", '"Which one?"="Red"'),
            {**result("q1", "x"), "toolUseResult": {"answers": {"Which one?": "Red"}}},
        ]
    ):
        write(tmp_path / str(n) / "s.jsonl", [ASK, row])
        (pair,) = transcripts.read([tmp_path / str(n)])
        assert (pair["reply"], pair["kind"], pair["is_question"]) == (
            "Red",
            "choice",
            True,
        )
        assert pair["options"] == ["Red", "Blue (Recommended)"]
        assert pair["asked"] < pair["time"]
    write(tmp_path / "u" / "s.jsonl", [ASK, result("q1", "garbled")])
    counts = {}
    assert transcripts.read([tmp_path / "u"], counts) == []
    assert counts["unreadable"] == 1


def test_codex_and_scrubbing(tmp_path):
    def item(role, text, t):
        return {
            "type": "response_item",
            "timestamp": t,
            "payload": {
                "type": "message",
                "role": role,
                "content": [{"type": "input_text", "text": text}],
            },
        }

    fake = "sk-" + "a1B2c3D4" * 4
    write(
        tmp_path / "c" / "s.jsonl",
        [
            item("assistant", "Key?", "2026-01-01T00:00:00Z"),
            item("user", f"{fake} a@example.com", "2026-01-01T00:01:00Z"),
        ],
    )
    (pair,) = transcripts.read([tmp_path / "c"])
    assert pair["reply"] == "<secret> <email>"


ASSISTANT = "Tabs or spaces?"


@pytest.mark.parametrize(
    "tag",
    [
        "bash-input",
        "bash-stdout",
        "teammate-message",
        "user-memory-input",
        "subagent_notification",
        "skill",
        "channel",
        "tick",
    ],
)
def test_wrapped_text_keeps_the_question(tmp_path, tag):
    write(
        tmp_path / "p" / "s.jsonl",
        [
            said(ASSISTANT),
            typed(f"<{tag} a='1'>not mine</{tag}>"),
            said("Noted."),
            typed("tabs"),
        ],
    )
    (pair,) = transcripts.read([tmp_path / "p"])
    assert (pair["reply"], pair["question"]) == ("tabs", ASSISTANT)


def test_background_notice_keeps_the_answer(tmp_path):
    write(
        tmp_path / "p" / "s.jsonl",
        [
            said(ASSISTANT),
            typed("done", origin={"kind": "task-notification"}),
            said("The task finished."),
            typed("tabs"),
        ],
    )
    assert transcripts.read([tmp_path / "p"])[0]["question"] == ASSISTANT


def test_codex_subagent_sessions_are_skipped(tmp_path):
    meta = {
        "type": "session_meta",
        "payload": {"source": {"subagent": {"thread_spawn": {}}}},
    }
    assert replies(tmp_path, [meta, said("Which?"), typed("parent order")]) == []


def test_clarify_button_and_tool_note(tmp_path):
    lead = "The user doesn't want to proceed with this tool use. the user said:\n"
    clarify = lead + "The user wants to clarify these questions.\n  More."
    note = (
        lead + "use spaces\n\nNote: The user's next message may contain a correction."
    )
    assert replies(
        tmp_path,
        [
            said("Ok?"),
            result("1", clarify, is_error=True),
            result("2", note, is_error=True),
        ],
    ) == ["use spaces"]


def test_forked_copy_with_new_times_counts_once(tmp_path):
    for name, day in (("a", 9), ("b", 3)):
        t = f"2026-01-0{day}T00:0"
        write(
            tmp_path / "p" / f"{name}.jsonl",
            [said("Tabs?", t + "0:00Z"), typed("tabs", t + "1:00Z")],
        )
    (pair,) = transcripts.read([tmp_path / "p"])
    assert pair["time"].startswith("2026-01-03")


def test_dead_links_are_skipped(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "dead.jsonl").symlink_to(tmp_path / "gone")
    assert transcripts.read([tmp_path / "p"]) == []


def test_slash_replies():
    for text in ("/compact", "/plugin:run"):
        assert transcripts.typed({}, text) is None
    for text in ("/Users/x/style.md", "/tmp/a says spaces"):
        assert transcripts.typed({}, text)


@pytest.mark.parametrize(
    "text",
    [
        "https://hooks.slack.com/services/"
        + "T00000000/B00000000/"
        + "abcdEFGHijklMNOPqrstUVWX",
        "wJalrXUtnFEMI/K7MDENG/bPxRfiCYzEXAMPLEKEY",
        "DB_PASS=hunter22x",
        "--password hunter22x",
        "password: hunter22x",
        "MY_API_KEY = hunter22x",
    ],
)
def test_more_secrets(text):
    out = store.scrub(text)
    assert (
        "<secret>" in out
        and "hunter22x" not in out
        and "bPxRfi" not in out
        and "abcdEF" not in out
    )


def test_paths_survive_scrubbing():
    path = "src/dopemux/standin/transcripts.py and tests/unit/standin/test_reading.py"
    assert store.scrub(path) == path


BIG = {
    "base64": "".join(
        random.Random(1).choice(string.ascii_letters + string.digits)
        for _ in range(200_000)
    ),
    "jwt": "eyJ-" * 50_000,
    "dots": "a." * 100_000,
    "brackets": "[" * 200_000,
    "digits": "1 " * 100_000,
    "named": "token" * 40_000,
    "urls": "a://" * 50_000,
    "money": "1" + " " * 200_000,
    "blank": "\n " * 100_000,
}


@pytest.mark.parametrize("name", BIG)
def test_long_pastes_are_quick(name):
    for work in (
        store.scrub,
        transcripts.is_question,
        gate.owner_only,
        transcripts.said_record,
    ):
        start = time.perf_counter()
        work(BIG[name])
        assert time.perf_counter() - start < (
            3 if work is transcripts.said_record else 1
        ), work


def test_what_is_a_question():
    yes = ["Done.\n\nShall I go on?", "See https://x.test/a. Ok?"]
    no = [
        "Why? Because.\n\nDone.",
        "Run `a?b`.",
        "```\nwhy?\n```",
        "See https://x.test/?q=1",
        "Read [why?](u).",
        "Done.\n\n```\nwhy?\n\nwhy?\n```",
    ]
    assert all(transcripts.is_question(t) for t in yes)
    assert not any(transcripts.is_question(t) for t in no)


def test_store_permissions_and_parallel_appends():
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(4) as pool:
        list(pool.map(_append, range(40)))
    rows = store.rows("events.jsonl")
    assert sorted(r["n"] for r in rows) == list(range(40))
    store.replace("pairs.jsonl", [])
    assert stat.S_IMODE(store.home().stat().st_mode) == 0o700
    for name in ("events.jsonl", "pairs.jsonl"):
        assert stat.S_IMODE((store.home() / name).stat().st_mode) == 0o600


def _append(n):
    store.append("events.jsonl", {"n": n, "pad": "x" * 20000})
